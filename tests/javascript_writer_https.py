"""Verified Node recorded/guarded/bound writers and receipt readers on real TLS services."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from http.client import HTTPSConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import socket
import ssl
import subprocess
import sys
import tempfile
from threading import Event, Thread
from time import monotonic, sleep

from http_tls import credentials, entry, generate_certificate, serve
from sdk_https import synthetic_peer, wrong_hostname_certificate

ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def wire_peer(cert, key, *, upstream=None, trust=None, response=None):
    """Capture exactly one request. Return invalid framing or drop actual native acknowledgement."""
    visits = []
    replies = []

    class Peer(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            data = self.rfile.read(int(self.headers["Content-Length"]))
            headers = {k: self.headers[k] for k in (
                "Authorization", "Accept", "Content-Type", "X-TripleBit-Write-ID",
                "X-TripleBit-Write-Expect-Version") if k in self.headers}
            # The fixture checks the exact method/route/body/ID/pin but never logs the credential.
            visits.append((self.path, data, headers.get("X-TripleBit-Write-ID"),
                           headers.get("X-TripleBit-Write-Expect-Version")))
            if upstream is not None:
                conn = HTTPSConnection("127.0.0.1", upstream, timeout=15, context=trust)
                try:
                    conn.request("POST", self.path, body=data, headers=headers)
                    reply = conn.getresponse()
                    payload = reply.read()
                    replies.append((reply.status, payload))
                    assert reply.status in (200, 204)
                    if reply.status == 200:
                        result = json.loads(payload)
                        assert result["status"] == "committed" and result["request_id"] == headers["X-TripleBit-Write-ID"]
                    else:
                        assert not payload
                finally:
                    conn.close()
                # Actual native commit acknowledged here; client observes no reply.
                self.close_connection = True
                self.connection.shutdown(socket.SHUT_RDWR)
            else:
                self.connection.sendall(response)
                self.close_connection = True

    service = ThreadingHTTPServer(("127.0.0.1", 0), Peer)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    service.socket = context.wrap_socket(service.socket, server_side=True)
    thread = Thread(target=service.serve_forever, kwargs={"poll_interval": 0.02})
    thread.start()
    try:
        yield service.server_port, visits, replies
    finally:
        service.shutdown()
        thread.join()
        service.server_close()


def check(binary):
    from triplebit_http import Client
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.server import Endpoint
    from triplebit_http.transport_tls import local_tls_context

    binary = Path(binary).resolve()
    with tempfile.TemporaryDirectory(prefix="tb-node-writer-tls-") as temp:
        root = Path(temp)
        cert, key = generate_certificate(root, "local")
        wrong_cert, wrong_key = wrong_hostname_certificate(root)
        trust = ssl.create_default_context(cafile=str(cert))
        tokens = {role: secrets.token_urlsafe(32) for role in ("read", "write", "monitor", "bound")}
        config = root / "auth.json"
        credentials(config, [entry(role, tokens[role], role) for role in ("read", "write")] +
                    [entry("receipt_monitor", tokens["monitor"], "monitor")])
        db = root / "dataset"

        def cli(*args, data=None):
            return subprocess.check_output([binary, *args], input=data, timeout=20)

        cli("dataset-create", db)
        cli("dataset-update", db, "-", data=b'''INSERT DATA {
          <urn:focus> <urn:p> <urn:old> .
          GRAPH <urn:rules> { <urn:r> <http://www.w3.org/ns/shacl#targetNode> <urn:focus> ;
            <http://www.w3.org/ns/shacl#property> <urn:pr> .
          <urn:pr> <http://www.w3.org/ns/shacl#path> <urn:p> ;
            <http://www.w3.org/ns/shacl#minCount> 1 }
          GRAPH <urn:bound> { <urn:base> <urn:p> <urn:o> }
          GRAPH <urn:other> { <urn:other> <urn:p> <urn:decoy> }
        }''')
        with synthetic_peer() as (trap_port, trap_visits):
            trap = f"http://127.0.0.1:{trap_port}"
            poisoned = {name: trap for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY",
                                                 "http_proxy", "https_proxy", "all_proxy")}
            poisoned.update(NO_PROXY="", no_proxy="", NODE_USE_ENV_PROXY="1", NODE_TLS_REJECT_UNAUTHORIZED="0")

            def node(mode, port, version="1-2", operation="", *, ca=cert, default_trust=False):
                env = {**os.environ, **poisoned,
                       **{"TB_SYNTHETIC_" + role.upper(): token for role, token in tokens.items()}}
                env.pop("NODE_EXTRA_CA_CERTS", None)
                if default_trust:
                    env["NODE_EXTRA_CA_CERTS"] = str(ca)
                subprocess.run(["node", ROOT / "tests/javascript_writer_https.mjs", mode,
                                str(port), str(ca), version, operation], env=env, check=True, timeout=25)

            def version(dataset=db):
                return json.loads(cli("dataset-list", dataset, "--json"))["version"]

            tls = ("--tls-certificate", cert, "--tls-private-key", key)
            profile = ("--dataset", "--allow-update", "--dataset-coordinate-writes", "--dataset-write-receipts",
                       "--dataset-guarded-write-address-space-mib", "128", "--auth-config", config, *tls)
            with serve(binary, db, *profile) as port:
                node("live", port)
                node("default", port, default_trust=True)
                read_client = Client(f"https://127.0.0.1:{port}", token=tokens["read"], tls=True, ca_file=cert)
                created_rdf = b'<urn:node-tls-create> <urn:p> "once" .\n'
                before = set(read_client.list_graphs().graphs)
                node("create", port)
                after = set(read_client.list_graphs().graphs)
                assigned, = after - before
                assert read_client.get_graph(assigned) == created_rdf.decode()
                before = after
                node("create-default", port, default_trust=True)
                after = set(read_client.list_graphs().graphs)
                assigned, = after - before
                assert read_client.get_graph(assigned) == created_rdf.decode()
                before = after
                with synthetic_peer(cert, key, upstream=port, trust=trust) as (drop, seen):
                    node("create-lost", drop)
                    assert seen == [("/v1/data", "POST", created_rdf, None)]
                after = set(read_client.list_graphs().graphs)
                assigned, = after - before
                assert read_client.get_graph(assigned) == created_rdf.decode()
                assert before <= after
                header = (db / "HEAD").read_bytes()
                node("create-untrusted", port)
                assert (db / "HEAD").read_bytes() == header
                print("Node HTTPS generated creation: exact assigned graph and one committed lost acknowledgement PASS")
                header = (db / "HEAD").read_bytes()
                node("untrusted", port)
                node("malformed-ca", port)
                assert (db / "HEAD").read_bytes() == header
                for operation, route, request_id, body in (
                    ("ordinary", "/v1/sparql", "d" * 32, 'INSERT DATA { <urn:node-tls> <urn:p> "lost" }'),
                    ("fenced", "/v1/recorded-sparql", "7" * 32, 'INSERT DATA { <urn:node-tls> <urn:p> "lost fenced" }'),
                    ("guarded", "/v1/guarded-recorded-sparql?data=DEFAULT&shapes=urn%3Arules", "e" * 32,
                     'INSERT DATA { <urn:focus> <urn:p> "lost guarded" }'),
                ):
                    original = version()
                    with wire_peer(cert, key, upstream=port, trust=trust) as (drop, seen, replies):
                        node("lost", drop, original, operation)
                        assert seen == [(route, body.encode(), request_id, None if operation == "ordinary" else original)]
                        assert len(replies) == 1 and replies[0][0] == (200 if operation == "guarded" else 204)
                    head = (db / "HEAD").read_bytes()
                    node("recover", port, original, operation)
                    assert (db / "HEAD").read_bytes() == head
                data = cli("dataset-export", db, "nquads")
                for term in (b'"ordinary"', b'"fenced"', b'"guarded"', b'"lost"', b'"lost fenced"', b'"lost guarded"'):
                    assert data.count(term) == 1, term

            with synthetic_peer(cert, key, redirect=trap) as (redirect, seen):
                node("redirect", redirect)
                node("create-redirect", redirect)
                assert len(seen) == 5
                assert seen[-1] == ("/v1/data", "POST", created_rdf, None)
            with synthetic_peer(wrong_cert, wrong_key) as (wrong, seen):
                node("wrong", wrong, ca=wrong_cert)
                node("create-wrong", wrong, ca=wrong_cert)
                assert not seen, "wrong IP SAN accepted before HTTP dispatch"
            for wire in (
                b"HTTP/1.1 201 Created\r\nX-TripleBit-API-Version: 1\r\nContent-Length: 0\r\nLocation: https://external.invalid/\r\n\r\n",
                b"HTTP/1.1 201 Created\r\nX-TripleBit-API-Version: 1\r\nContent-Length: 0\r\nLocation: urn:uuid:00000000-0000-4000-8000-000000000000\r\nLocation: urn:uuid:00000000-0000-4000-8000-000000000001\r\n\r\n",
                b"HTTP/1.1 201 Created\r\nX-TripleBit-API-Version: 1\r\nContent-Length: 1\r\nLocation: urn:uuid:00000000-0000-4000-8000-000000000000\r\n\r\nx",
            ):
                with wire_peer(cert, key, response=wire) as (port, seen, _):
                    node("create-malformed", port)
                    assert seen == [("/v1/data", created_rdf, None, None)]
            for mode, length in (("oversized", 4097), ("append-oversized", 8193)):
                wire = (b"HTTP/1.1 503 Busy\r\nX-TripleBit-API-Version: 1\r\nContent-Type: application/json\r\n"
                        + f"Content-Length: {length}\r\n\r\n".encode())
                with wire_peer(cert, key, response=wire) as (port, seen, _):
                    node(mode, port)
                    assert len(seen) == 1

            # Actual TLS 1.2-only Endpoint: admitted encrypted refusal is not
            # ambiguous transport loss before handshake. Hold a real read.
            busy_db = root / "busy"
            cli("dataset-create", busy_db)
            entered, release = Event(), Event()

            class Held(Endpoint):
                def _execute(self, update, body, output, control, **kwargs):
                    if body.startswith(b"# hold node tls"):
                        entered.set()
                        assert release.wait(20)
                    return super()._execute(update, body, output, control, **kwargs)

            def until(predicate):
                end = monotonic() + 5
                while not predicate():
                    assert monotonic() < end
                    sleep(0.01)

            context = local_tls_context(cert, key, authenticated=True)
            context.maximum_version = ssl.TLSVersion.TLSv1_2
            with Held(binary, busy_db, dataset=True, updates=True, workers=1, queue_size=0,
                      auth_policy=AuthPolicy.load(config), dataset_coordinate_writes=True,
                      dataset_write_receipts=True, tls_context=context) as service:
                thread = Thread(target=service.serve_forever, kwargs={"poll_interval": 0.02})
                thread.start()
                port = service.server_port
                read = Client(f"https://127.0.0.1:{port}", token=tokens["read"], tls=True, ca_file=cert)
                original = version(busy_db)
                header = (busy_db / "HEAD").read_bytes()
                sockets = []
                try:
                    with ThreadPoolExecutor(max_workers=1) as callers:
                        held = callers.submit(read.query, "# hold node tls\nASK {}")
                        try:
                            assert entered.wait(5)
                            until(lambda: service._slots._value == 2)
                            rejected = service.metrics.rejected_connections
                            node("create-busy", port)
                            until(lambda: service._slots._value == 2)
                            assert service.metrics.rejected_connections == rejected + 1
                            rejected = service.metrics.rejected_connections
                            node("busy", port, original)
                            until(lambda: service._slots._value == 2)
                            assert service.metrics.rejected_connections == rejected + 1
                            sockets = [socket.create_connection(("127.0.0.1", port), timeout=3) for _ in range(2)]
                            until(lambda: service._slots._value == 0)
                            node("closed", port, original)
                            assert service.metrics.rejected_connections == rejected + 2
                            assert (busy_db / "HEAD").read_bytes() == header
                        finally:
                            for sock in sockets:
                                sock.close()
                            release.set()
                        assert held.result(timeout=10) is True
                    until(lambda: service._slots._value == 3)
                    node("retry", port, original)
                    assert cli("dataset-export", busy_db, "nquads") == b'<urn:busy> <urn:p> "once" .\n'
                finally:
                    service.shutdown()
                    thread.join()

            bound_config = root / "bound.json"
            credentials(bound_config, [entry("write", tokens["bound"], "bound", graph_iri="urn:bound")], version=5)
            bound_profile = ("--dataset", "--allow-update", "--auth-config", bound_config, *tls)
            with serve(binary, db, *bound_profile, "--auth-audit-log", root / "append.jsonl") as port:
                before = (db / "HEAD").read_bytes()
                node("create-bound-denied", port)
                assert (db / "HEAD").read_bytes() == before
                node("append", port)
            original = version()
            with serve(binary, db, *bound_profile, "--auth-audit-log", root / "recorded-append.jsonl",
                       "--dataset-recorded-append-address-space-mib", "128") as port:
                with wire_peer(cert, key, upstream=port, trust=trust) as (drop, seen, replies):
                    node("lost", drop, original, "bound")
                    assert seen == [("/v1/recorded-append-graph", b'<urn:bound> <urn:p> "lost bound" .\n',
                                     "f" * 32, original)]
                    assert len(replies) == 1 and replies[0][0] == 200
                header = (db / "HEAD").read_bytes()
                node("recover", port, original, "bound")
                assert (db / "HEAD").read_bytes() == header
            data = cli("dataset-export", db, "nquads")
            assert data.count(b'<urn:bound> <urn:p> "bound" <urn:bound> .') == 1
            assert data.count(b'<urn:bound> <urn:p> "lost bound" <urn:bound> .') == 1
            assert b'<urn:other> <urn:p> <urn:decoy> <urn:other> .' in data
            assert not trap_visits
            print("Node HTTPS writers/receipts: native exact replay, auth, verified trust and one-attempt transport PASS")


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "python"))
    check(sys.argv[1])
