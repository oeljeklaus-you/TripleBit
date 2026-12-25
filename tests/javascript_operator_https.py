"""Verified Node operator HTTPS: native inspection, exact cancellation and adversarial peers."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
import os
from pathlib import Path
from secrets import token_urlsafe
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event, Thread
from time import monotonic, sleep
from unittest.mock import patch

from http_tls import credentials, entry, generate_certificate
from sdk_https import synthetic_peer, wrong_hostname_certificate

ROOT = Path(__file__).resolve().parents[1]


def check(binary):
    from triplebit_http import Client, ServiceError
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.server import CancellableRead, Endpoint, Handler
    from triplebit_http.transport_tls import local_tls_context

    binary = Path(binary).resolve()
    with TemporaryDirectory(prefix="tb-node-operator-tls-") as temp:
        root = Path(temp)
        cert, key = generate_certificate(root, "local")
        wrong_cert, wrong_key = wrong_hostname_certificate(root)
        tokens = {role: token_urlsafe(32) for role in ("operator", "read", "write", "receipt_monitor")}
        auth = root / "auth.json"
        credentials(auth, [entry(role, token, role.replace("_", "-")) for role, token in tokens.items()])
        policy = AuthPolicy.load(auth)
        with synthetic_peer() as (trap_port, visits):
            trap = f"http://127.0.0.1:{trap_port}"
            env = {**os.environ, **{name: trap for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY",
                                                           "http_proxy", "https_proxy", "all_proxy")},
                   "NODE_USE_ENV_PROXY": "1", "NO_PROXY": "", "no_proxy": "",
                   "NODE_TLS_REJECT_UNAUTHORIZED": "0",
                   **{"TB_SYNTHETIC_" + role.upper(): token for role, token in tokens.items()}}
            env.pop("NODE_EXTRA_CA_CERTS", None)

            def node(mode, port=0, ca=cert, version="1-2", stale="2-3", *, environment=env):
                subprocess.run(["node", ROOT / "tests/javascript_operator_https.mjs", mode, str(port),
                                str(ca), version, stale, str(key)], env=environment, check=True, timeout=45)

            node("wire")
            with synthetic_peer(wrong_cert, wrong_key) as (port, wrong_visits):
                node("wrong", port, wrong_cert)
                assert not wrong_visits

            def cli(*args, data=None):
                return subprocess.check_output([binary, *args], input=data, timeout=30)

            @contextmanager
            def service(database, auth_policy=policy, **kwargs):
                with Endpoint(binary, database, auth_policy=auth_policy,
                              tls_context=local_tls_context(cert, key, authenticated=True), **kwargs) as server:
                    thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
                    thread.start()
                    try:
                        yield server
                    finally:
                        server.shutdown()
                        thread.join(timeout=10)
                        assert not thread.is_alive()

            def client(server, role):
                return Client(f"https://127.0.0.1:{server.server_port}", token=tokens[role],
                              tls=True, ca_file=cert)

            db = root / "managed"
            cli("dataset-create", db)
            version = lambda: json.loads(cli("dataset-list", db, "--json"))["version"]
            stale = version()
            cli("dataset-update", db, "-", data=b"""INSERT DATA {
              GRAPH <urn:data> {
                <urn:focus> a <urn:child> .
                <urn:focus> <urn:required> "present" .
              }
              GRAPH <urn:schema> {
                <urn:child> <http://www.w3.org/2000/01/rdf-schema#subClassOf> <urn:parent> .
              }
              GRAPH <urn:rules> {
                <urn:shape> a <http://www.w3.org/ns/shacl#NodeShape> ;
                  <http://www.w3.org/ns/shacl#targetNode> <urn:focus> ;
                  <http://www.w3.org/ns/shacl#property> <urn:property> .
                <urn:property> <http://www.w3.org/ns/shacl#path> <urn:required> ;
                  <http://www.w3.org/ns/shacl#minCount> 1 .
              }
            }""")
            options = dict(dataset=True, updates=True, dataset_coordinate_writes=True, dataset_write_receipts=True,
                           dataset_verify_address_space_mib=256, dataset_update_preview_address_space_mib=256)
            with service(db, **options) as server:
                client(server, "write").update_recorded("INSERT DATA { <urn:receipt> <urn:p> <urn:o> }",
                                                       request_id=f"{1:032x}")
            pin = version()
            before = {p.name: p.read_bytes() for p in db.iterdir() if p.is_file()}
            with service(db, **options) as server:
                node("untrusted", server.server_port, "-")
                node("managed", server.server_port, cert, pin, stale)
            assert {p.name: p.read_bytes() for p in db.iterdir() if p.is_file()} == before

            # Existing bound-profile tokens never become operator credentials.
            for profile in (3, 4):
                scoped = root / f"scope-{profile}.json"
                credentials(scoped, [entry("read", tokens["operator"], "scoped", graph_iri="urn:data")], version=profile)
                with service(db, auth_policy=AuthPolicy.load(scoped), dataset=True) as server:
                    node("scoped", server.server_port, cert, pin, stale)
            assert {p.name: p.read_bytes() for p in db.iterdir() if p.is_file()} == before

            # Genuine cancellation of one queued and one native running query.
            snapshot = root / "queries.tb"
            cli("build", "-", snapshot, data="".join(f"<s{i}> <p> <o> .\n" for i in range(2000)).encode())
            old = snapshot.read_bytes()
            attached = Event()
            attach, reply = CancellableRead.attach, Handler.reply
            cancelled, attempts = [], []
            def observe(control, child):
                attach(control, child)
                attached.set()

            def drop_long(handler, status, *args, **kwargs):
                if (handler.command == "DELETE" and handler.path in ("/v1/queries/long", "/v1/queries/pending")
                        and handler.headers.get("Authorization") == "Bearer " + tokens["operator"]):
                    attempts.append((handler.path, status))
                if handler.command == "DELETE" and handler.path == "/v1/queries/long" and status == 204:
                    cancelled.append(handler.path)
                    # Endpoint.cancel has already signalled the native operation.
                    handler.close_connection = True
                    return
                return reply(handler, status, *args, **kwargs)

            with patch.object(CancellableRead, "attach", observe), patch.object(Handler, "reply", drop_long):
                with service(snapshot, workers=1, queue_size=1, timeout_ms=30000) as server:
                    reader, operator = client(server, "read"), client(server, "operator")
                    slow = "SELECT (COUNT(*) AS ?n) { ?s <p> ?x . ?t <p> ?y . ?u <p> ?z }"
                    with ThreadPoolExecutor(max_workers=2) as calls:
                        running = calls.submit(reader.query, slow, query_id="long")
                        assert attached.wait(5)
                        pending = calls.submit(reader.query, "ASK {}", query_id="pending")
                        deadline = monotonic() + 5
                        while len(operator.list_queries()) != 2:
                            assert monotonic() < deadline
                            sleep(.01)
                        node("control", server.server_port)
                        for future in (running, pending):
                            try:
                                future.result(timeout=10)
                            except ServiceError as error:
                                assert (error.status, error.code) == (409, "query_cancelled")
                            else:
                                raise AssertionError("native query should have been cancelled")
                    assert not operator.list_queries() and reader.query("ASK {}")
                    assert cancelled == ["/v1/queries/long"]
                    assert attempts == [("/v1/queries/pending", 204), ("/v1/queries/long", 204)], attempts
            assert snapshot.read_bytes() == old
            assert not visits, "operator client used a proxy or followed a redirect"
            print("Node verified TLS operator native inspection, exact cancellation with lost ACK, scope and no-write proof: PASS")


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "python"))
    check(sys.argv[1])
