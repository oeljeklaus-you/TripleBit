"""Opt-in verified Python and Node SDK HTTPS against actual native managed data."""
import argparse
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor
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
from unittest.mock import patch
from urllib.error import URLError

from http_tls import credentials, entry, generate_certificate, serve

ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def synthetic_peer(cert=None, key=None, *, upstream=None, trust=None, redirect=None):
    """One disposable peer: count actual requests, then redirect or drop native ack."""
    visits = []

    class Peer(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def handle_request(self):
            data = self.rfile.read(int(self.headers.get("Content-Length", "0")))
            visits.append((self.path, self.command, data, self.headers.get("X-TripleBit-Write-ID")))
            if redirect is not None:
                self.send_response(307)
                self.send_header("Location", redirect)
                self.send_header("X-TripleBit-API-Version", "1")
                self.send_header("Content-Length", "0")
                self.end_headers()
            elif upstream is not None:
                conn = HTTPSConnection("127.0.0.1", upstream, context=trust, timeout=10)
                try:
                    headers = {k: self.headers[k] for k in (
                        "Authorization", "Content-Type", "X-TripleBit-Write-ID",
                        "X-TripleBit-Write-Expect-Version") if k in self.headers}
                    conn.request(self.command, self.path, body=data, headers=headers)
                    reply = conn.getresponse()
                    assert reply.status in (201, 204), reply.status
                    assert reply.read() == b""
                finally:
                    conn.close()
                # Native commit already acknowledged to this fixture, not to
                # the SDK. No subsequent HTTP bytes can imply success.
                self.close_connection = True
                self.connection.shutdown(socket.SHUT_RDWR)
            else:
                self.send_error(502)

        do_GET = do_POST = do_CONNECT = handle_request

    service = ThreadingHTTPServer(("127.0.0.1", 0), Peer)
    if cert is not None:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key)
        service.socket = context.wrap_socket(service.socket, server_side=True)
    thread = Thread(target=service.serve_forever, kwargs={"poll_interval": 0.02})
    thread.start()
    try:
        yield service.server_port, visits
    finally:
        service.shutdown()
        thread.join()
        service.server_close()


def wrong_hostname_certificate(root):
    config = root / "wrong.cnf"
    config.write_text("[req]\nprompt=no\ndistinguished_name=dn\nx509_extensions=ext\n"
                      "[dn]\nCN=127.0.0.2\n[ext]\nsubjectAltName=IP:127.0.0.2\n")
    cert, key = root / "wrong.crt", root / "wrong.key"
    subprocess.run(["openssl", "req", "-x509", "-nodes", "-newkey", "rsa:2048",
                    "-days", "1", "-config", config, "-out", cert, "-keyout", key],
                   check=True, timeout=20, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    key.chmod(0o600)
    return cert, key


def raises(call, expected, *, code=None):
    try:
        call()
    except expected as error:
        if code is not None:
            assert error.code == code, error
        return error
    raise AssertionError("missing expected exception")


def check_tls_busy(binary, db, config, cert, key, reader, writer):
    """Readable encrypted admission rejection differs from transport loss.

    Hold a genuine native read at its execution boundary, after admission.
    All error responses still come from the actual Endpoint handlers.
    """
    from triplebit_http import Client, ServiceError, WriteOutcomeUnknown
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.server import Endpoint
    from triplebit_http.transport_tls import local_tls_context

    entered, release = Event(), Event()

    class HeldEndpoint(Endpoint):
        def _execute(self, update, body, output, control, **options):
            if body.startswith(b"# tls busy hold"):
                assert not update
                entered.set()
                assert release.wait(20), "held read not released"
            return super()._execute(update, body, output, control, **options)

    def until(predicate):
        deadline = monotonic() + 5
        while not predicate():
            assert monotonic() < deadline, "TLS admission state did not settle"
            sleep(0.01)

    with HeldEndpoint(binary, db, dataset=True, updates=True, workers=1, queue_size=0,
                      dataset_coordinate_writes=True, dataset_write_receipts=True,
                      auth_policy=AuthPolicy.load(config),
                      tls_context=local_tls_context(cert, key, authenticated=True)) as service:
        thread = Thread(target=service.serve_forever, kwargs={"poll_interval": 0.02})
        thread.start()
        origin = f"https://127.0.0.1:{service.server_port}"
        read = Client(origin, token=reader, tls=True, ca_file=cert)
        write = Client(origin, token=writer, tls=True, ca_file=cert)
        body = 'INSERT DATA { <urn:busy> <urn:p> "explicit retry only" }'
        lost_body = 'INSERT DATA { <urn:prehandshake> <urn:p> "never dispatched" }'
        busy_id, lost_id = "e" * 32, "f" * 32
        held_sockets = []
        try:
            version = write.write_receipt_usage().version
            until(lambda: service._slots._value == 3)
            head = (db / "HEAD").read_bytes()
            with ThreadPoolExecutor(max_workers=1) as calls:
                pending = calls.submit(read.query, "# tls busy hold\nASK {}")
                try:
                    assert entered.wait(5)
                    until(lambda: service._slots._value == 2)
                    rejected = service.metrics.rejected_connections
                    error = raises(lambda: write.update_recorded_at(
                        body, request_id=busy_id, expected_version=version), ServiceError, code="busy")
                    # The second connection completed TLS and obtained a
                    # framed API 503; do not convert this to write unknown.
                    assert type(error) is ServiceError and error.status == 503
                    until(lambda: service._slots._value == 2)
                    assert service.metrics.rejected_connections == rejected + 1
                    assert (db / "HEAD").read_bytes() == head

                    # Exhaust only the remaining transport slots with peers
                    # that never complete a TLS handshake. No plaintext 503
                    # can be read by the next recorded-write attempt.
                    held_sockets = [socket.create_connection(("127.0.0.1", service.server_port), timeout=3)
                                    for _ in range(2)]
                    until(lambda: service._slots._value == 0)
                    error = raises(lambda: write.update_recorded_at(
                        lost_body, request_id=lost_id, expected_version=version), WriteOutcomeUnknown)
                    assert error.request_id == lost_id
                    assert service.metrics.rejected_connections == rejected + 2
                    assert (db / "HEAD").read_bytes() == head
                finally:
                    for sock in held_sockets:
                        sock.close()
                    release.set()
                assert pending.result(timeout=10) is True
            until(lambda: service._slots._value == 3)
            assert write.write_receipt(busy_id) is None and write.write_receipt(lost_id) is None
            assert (db / "HEAD").read_bytes() == head
            # Explicit same-ID/original-pin retry of the known busy refusal
            # succeeds once after the held request is released.
            write.update_recorded_at(body, request_id=busy_id, expected_version=version)
            assert write.write_receipt(busy_id) is not None
            committed_head = (db / "HEAD").read_bytes()
            write.update_recorded_at(body, request_id=busy_id, expected_version=version)
            assert (db / "HEAD").read_bytes() == committed_head
            assert read.query('ASK { <urn:busy> <urn:p> "explicit retry only" }') is True
            assert read.query("ASK { <urn:prehandshake> ?p ?o }") is False
        finally:
            service.shutdown()
            thread.join(timeout=5)
            assert not thread.is_alive()
    print("TLS actual encrypted 503/busy vs pre-handshake transport unknown; no auto retry and exact receipt replay: PASS")


def check(binary, *, node=False):
    from triplebit_http import Client, GraphCreationOutcomeUnknown, ServiceError, WriteOutcomeUnknown

    binary = Path(binary).resolve()
    with tempfile.TemporaryDirectory(prefix="tb-sdk-tls-") as tmp:
        root = Path(tmp)
        cert, key = generate_certificate(root, "local")
        wrong_cert, wrong_key = wrong_hostname_certificate(root)
        trust = ssl.create_default_context(cafile=str(cert))
        reader, writer, operator = (secrets.token_urlsafe(32) for _ in range(3))
        config = root / "auth.json"
        credentials(config, [entry(role, token, role) for role, token in (
            ("read", reader), ("write", writer), ("operator", operator))])
        db = root / "dataset"

        def cli(*args, data=None):
            return subprocess.check_output([binary, *args], input=data, timeout=20)

        cli("dataset-create", db)
        cli("dataset-update", db, "-", data=b'''INSERT DATA {
          <urn:default> <urn:p> "default" .
          GRAPH <urn:orders> { <urn:start> <urn:step> <urn:middle> . <urn:middle> <urn:step> <urn:goal> }
          GRAPH <urn:other> { <urn:start> <urn:step> <urn:wrong> }
        }''')
        busy_db = root / "busy-dataset"
        cli("dataset-create", busy_db)
        check_tls_busy(binary, busy_db, config, cert, key, reader, writer)
        with synthetic_peer() as (trap_port, trap_visits):
            trap = f"http://127.0.0.1:{trap_port}"
            poisoned = {name: trap for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY",
                                                 "http_proxy", "https_proxy", "all_proxy")}
            poisoned.update(NO_PROXY="", no_proxy="", NODE_USE_ENV_PROXY="1",
                            NODE_TLS_REJECT_UNAUTHORIZED="0", TB_SYNTHETIC_TOKEN=reader)

            def node_call(mode, port, ca=cert, *, default_trust=False):
                if not node:
                    return None
                env = {**os.environ, **poisoned}
                env.pop("NODE_EXTRA_CA_CERTS", None)
                if default_trust:
                    env["NODE_EXTRA_CA_CERTS"] = str(ca)
                return subprocess.check_output(["node", ROOT / "tests/javascript_sdk_https.mjs",
                                                mode, str(port), str(ca)], env=env, text=True, timeout=25)

            def secure(port, token=reader, ca_file=cert):
                return Client(f"https://127.0.0.1:{port}", token=token, tls=True, ca_file=ca_file)

            with patch.dict(os.environ, poisoned):
                # Exactly selected scheme/authority and no trust override without TLS.
                for base in ("http://127.0.0.1:7878", "https://localhost:7878",
                             "https://127.0.0.2:7878", "https://127.0.0.1",
                             "https://127.0.0.1:7878/path", "https://127.0.0.1:65536"):
                    raises(lambda: Client(base, token=reader, tls=True, ca_file=cert), ValueError)
                raises(lambda: Client("https://127.0.0.1:7878", tls=True), ValueError)
                raises(lambda: Client("https://127.0.0.1:7878", token=reader), ValueError)
                raises(lambda: Client(trap, token=reader, ca_file=cert), ValueError)
                with serve(binary, db, "--dataset", "--allow-update", "--dataset-coordinate-writes",
                           "--dataset-write-receipts", "--auth-config", config,
                           "--tls-certificate", cert, "--tls-private-key", key) as port:
                    read, write = secure(port), secure(port, writer)
                    page = read.list_graphs()
                    assert page.graphs == (None, "urn:orders", "urn:other")
                    expected_graph = "<urn:middle> <urn:step> <urn:goal> .\n<urn:start> <urn:step> <urn:middle> .\n"
                    actual_graph = read.get_graph("urn:orders", version=page.version)
                    assert sorted(actual_graph.splitlines()) == expected_graph.splitlines()
                    assert read.query("ASK { <urn:default> <urn:p> \"default\" }") is True
                    plan = read.explain("SELECT ?s WHERE { ?s <urn:p> ?o }")
                    assert plan.strip()
                    route = read.shortest_path("urn:start", "urn:goal", graph="urn:orders",
                                               predicates=("urn:step",), version=page.version)
                    assert route.status == "found" and len(route.edges) == 2
                    assert len(read.neighborhood("urn:start", graph="urn:orders",
                                                 predicates=("urn:step",), version=page.version).edges) == 2
                    if node:
                        observed = json.loads(node_call("live", port))
                        assert observed == {"graph": actual_graph, "plan": plan, "version": page.version,
                                            "graphs": list(page.graphs), "hops": 2}
                        node_call("default", port, default_trust=True)
                        node_call("untrusted", port)
                    with patch.dict(os.environ, {"SSL_CERT_FILE": str(cert)}):
                        assert secure(port, ca_file=None).query("ASK {}") is True
                    raises(lambda: secure(port, ca_file=wrong_cert).query("ASK {}"), URLError)
                    original = read.endpoint
                    for changed in (original.replace("https:", "http:"), trap + "/v1/sparql"):
                        read.endpoint = changed
                        raises(lambda: read.query("ASK {}"), ValueError)
                        raises(lambda: read.explain("ASK {}"), ValueError)
                    read.endpoint = original
                    raises(lambda: read.update('INSERT DATA { <urn:denied> <urn:p> "x" }'), ServiceError,
                           code="forbidden")

                    # Real native recorded write commits behind a transport that drops
                    # its acknowledgement. A later same-ID replay must not advance HEAD.
                    version = write.write_receipt_usage().version
                    body = 'INSERT DATA { <urn:lost> <urn:p> "once" }'
                    receipt_id = "c" * 32
                    with synthetic_peer(cert, key, upstream=port, trust=trust) as (drop, seen):
                        error = raises(lambda: secure(drop, writer).update_recorded_at(
                            body, request_id=receipt_id, expected_version=version), WriteOutcomeUnknown)
                        assert error.request_id == receipt_id
                        assert seen == [("/v1/recorded-sparql", "POST", body.encode(), receipt_id)]
                    head = (db / "HEAD").read_bytes()
                    assert write.write_receipt(receipt_id) is not None
                    write.update_recorded_at(body, request_id=receipt_id, expected_version=version)
                    assert (db / "HEAD").read_bytes() == head
                    assert read.query('ASK { <urn:lost> <urn:p> "once" }') is True

                    # Direct one-shot creation uses HTTPSConnection, never
                    # repeats a non-idempotent POST after a committed lost ack.
                    before = set(read.list_graphs().graphs)
                    rdf = b'<urn:created> <urn:p> "once" .\n'
                    with synthetic_peer(cert, key, upstream=port, trust=trust) as (drop, seen):
                        raises(lambda: secure(drop, writer).create_graph(rdf), GraphCreationOutcomeUnknown)
                        assert seen == [("/v1/data", "POST", rdf, None)]
                    after = set(read.list_graphs().graphs)
                    assigned, = after - before
                    assert read.get_graph(assigned) == rdf.decode()
                    assert "urn:orders" in after
                    print("Python HTTPS real native reads, original-pin replay and lost graph-create acknowledgement: PASS")

                with synthetic_peer(cert, key, redirect=trap) as (redirect, seen):
                    c = secure(redirect)
                    raises(lambda: c.query("ASK {}"), ServiceError, code="redirect_refused")
                    raises(lambda: c.explain("ASK {}"), ServiceError, code="http_status")
                    if node:
                        node_call("redirect", redirect)
                    assert len(seen) == 2 + (6 if node else 0)
                with synthetic_peer(wrong_cert, wrong_key) as (wrong, seen):
                    raises(lambda: secure(wrong, ca_file=wrong_cert).query("ASK {}"), URLError)
                    if node:
                        node_call("wrong", wrong, wrong_cert)
                    assert not seen, "wrong IP SAN must fail before HTTP request"

                # Exercise both direct scoped append modes and export through
                # the same Python TLS transport, not a broadened credential.
                bounded = root / "bounded.json"
                credentials(bounded, [entry("write", writer, "bound", graph_iri="urn:orders")], version=5)
                with serve(binary, db, "--dataset", "--allow-update", "--auth-config", bounded,
                           "--auth-audit-log", root / "append-audit.jsonl",
                           "--tls-certificate", cert, "--tls-private-key", key) as port:
                    scoped = secure(port, writer)
                    assert scoped.append_bound_graph('<urn:extra> <urn:p> "bound" .\n') == 1
                    raises(lambda: scoped.query("ASK {}"), ServiceError, code="forbidden")
                version = json.loads(cli("dataset-list", db, "--json"))["version"]
                with serve(binary, db, "--dataset", "--allow-update", "--auth-config", bounded,
                           "--auth-audit-log", root / "recorded-append-audit.jsonl",
                           "--dataset-recorded-append-address-space-mib", "128",
                           "--tls-certificate", cert, "--tls-private-key", key) as port:
                    scoped = secure(port, writer)
                    rdf = '<urn:receipt> <urn:p> "bound-receipt" .\n'
                    kwargs = {"request_id": "d" * 32, "expected_version": version}
                    receipt = scoped.append_bound_graph_recorded_at(rdf, **kwargs)
                    assert receipt.inserted == 1
                    head = (db / "HEAD").read_bytes()
                    assert scoped.append_bound_graph_recorded_at(rdf, **kwargs) == receipt
                    assert (db / "HEAD").read_bytes() == head
                export = root / "export.json"
                credentials(export, [entry("read", reader, "bound", graph_iri="urn:orders")], version=3)
                with serve(binary, db, "--dataset", "--auth-config", export,
                           "--tls-certificate", cert, "--tls-private-key", key) as port:
                    turtle = secure(port).export_bound_graph()
                    assert "bound-receipt" in turtle and '"bound"' in turtle and "urn:wrong" not in turtle
                    raises(lambda: secure(port).query("ASK {}"), ServiceError, code="forbidden")
                assert not trap_visits, "SDK used proxy or followed insecure redirect"
                print("HTTPS trust/hostname, credential origin pin, proxy/redirect refusals and bound append/export: PASS")
                if node:
                    print("Node authenticated reader HTTPS exact native results and no plaintext fallback: PASS")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("binary", type=Path)
    parser.add_argument("--node", action="store_true")
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT / "python"))
    check(args.binary, node=args.node)
