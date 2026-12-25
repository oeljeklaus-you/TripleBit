"""Packaged Java one-shot verified TLS query cancellation, including dropped actual acknowledgement."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
from secrets import token_urlsafe
from shutil import which
import ssl
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event, Thread
from time import monotonic, sleep
from unittest.mock import patch

from http_tls import credentials, entry, generate_certificate
from sdk_https import synthetic_peer, wrong_hostname_certificate

ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def wire_peer(cert, key, responses, *, delay=0, marker=None):
    seen = []
    class Peer(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass
        def do_DELETE(self):
            seen.append((self.path, self.headers.get("Authorization"), self.headers.get("Cache-Control")))
            index = len(seen) - 1
            if marker is not None:
                marker.touch()
            if delay:
                sleep(delay)
            if index < len(responses) and responses[index] is not None:
                try:
                    self.connection.sendall(responses[index])
                except OSError:
                    pass
            self.close_connection = True
    service = ThreadingHTTPServer(("127.0.0.1", 0), Peer)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    service.socket = context.wrap_socket(service.socket, server_side=True)
    thread = Thread(target=service.serve_forever, kwargs={"poll_interval": .02})
    thread.start()
    try:
        yield service.server_port, seen
    finally:
        service.shutdown()
        thread.join()
        service.server_close()


def response(status, body=b"", *, extra=(), omit=()):
    headers = ["X-TripleBit-API-Version: 1", "Cache-Control: no-store", "Connection: close"]
    if status != 204:
        headers.extend(("Content-Type: application/json", f"Content-Length: {len(body)}"))
    headers = [x for x in headers if x.split(":", 1)[0] not in omit]
    return "\r\n".join([f"HTTP/1.1 {status} Test", *headers, *extra, "", ""]).encode() + body


def check(binary, classpath):
    from triplebit_http import Client, ServiceError
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.server import CancellableRead, Endpoint, Handler
    from triplebit_http.transport_tls import local_tls_context

    binary = Path(binary).resolve()
    with TemporaryDirectory(prefix="tb-java-cancel-tls-") as temp:
        root = Path(temp)
        cert, key = generate_certificate(root, "local")
        wrong_cert, wrong_key = wrong_hostname_certificate(root)
        tokens = {role: token_urlsafe(32) for role in ("operator", "read", "write")}
        auth = root / "auth.json"
        credentials(auth, [entry(role, token, role) for role, token in tokens.items()])
        policy = AuthPolicy.load(auth)
        classes = root / "classes"
        classes.mkdir()
        compiler = ["javac"] if which("javac") else ["java", "-m", "jdk.compiler/com.sun.tools.javac.Main"]
        subprocess.run([*compiler, "-cp", classpath, "-d", str(classes),
                        str(ROOT / "sdk/java/src/test/fixtures/InstalledCancellation.java")], check=True, timeout=45)
        classpath = os.pathsep.join((str(classes), classpath))
        with synthetic_peer() as (trap_port, trap_visits):
            env = {**os.environ, **{"TB_SYNTHETIC_" + role.upper(): token for role, token in tokens.items()}}
            flags = ["-Djdk.httpclient.enableAllMethodRetry=true",
                     "-Djdk.internal.httpclient.disableHostnameVerification=true",
                     "-Dhttp.nonProxyHosts=", "-Dhttps.nonProxyHosts=",
                     "-Dhttp.proxyHost=127.0.0.1", f"-Dhttp.proxyPort={trap_port}",
                     "-Dhttps.proxyHost=127.0.0.1", f"-Dhttps.proxyPort={trap_port}"]
            def java(mode, port, ca=cert, *extra):
                subprocess.run(["java", *flags, "-cp", classpath, "InstalledCancellation", mode,
                                f"https://127.0.0.1:{port}", str(ca), *map(str, extra)],
                               env=env, check=True, timeout=50)

            secret = tokens["operator"].encode()
            busy = b'{"code":"busy","message":"service queue is full"}'
            frames = [
                response(204),
                response(204, extra=("Content-Length: 0",)),
                response(404, b'{"code":"unknown_query","message":"' + secret + b'"}'),
                response(401, b'{"code":"unauthenticated","message":"' + secret + b'"}'),
                response(403, b'{"code":"forbidden","message":"' + secret + b'"}'),
                response(503, busy, extra=("Retry-After: 1",), omit=("Cache-Control",)),
                None,  # dropped acknowledgement
                response(204, omit=("Cache-Control",)),
                response(204, extra=("Cache-Control: no-store",)),
                response(204, extra=("Content-Length: 1",)),
                response(204, extra=("Content-Length: 0", "Content-Length: 0")),
                response(204, extra=("Content-Type: application/json",)),
                response(204, extra=("Transfer-Encoding: chunked",)),
                response(204, extra=("Content-Encoding: gzip",)),
                response(204, extra=(f"Location: https://127.0.0.1:{trap_port}/x",)),
                response(204, extra=("X-TripleBit-API-Version: 1",)),
                response(204, b"BAD"),
                response(404, b'{"code":"unknown_query","code":"unknown_query","message":"gone"}'),
                response(404, b'{"code":"unknown_query"}'),
                response(404, b'{"code":"unknown_query","message":"gone","extra":true}'),
                response(503, busy, omit=("Cache-Control",)),  # no Retry-After
                response(307, b'{}', extra=(f"Location: https://127.0.0.1:{trap_port}/x",)),
                response(500, b'{"code":"' + secret + b'","message":"unconfirmed"}'),
            ]
            with wire_peer(cert, key, frames) as (port, seen):
                java("wire", port)
                assert seen == [("/v1/queries/a", "Bearer " + tokens["operator"], "no-cache")] * len(frames)
            with wire_peer(cert, key, [response(204)], delay=6) as (port, seen):
                java("timeout", port)
                assert len(seen) == 1
            marker = root / "interrupt-dispatched"
            with wire_peer(cert, key, [response(204)], delay=6, marker=marker) as (port, seen):
                java("interrupt", port, cert, marker)
                assert len(seen) == 1 and marker.exists()
            with synthetic_peer(wrong_cert, wrong_key) as (port, wrong_visits):
                java("unknown", port, wrong_cert)
                assert not wrong_visits

            @contextmanager
            def service(database, auth_policy=policy, **kwargs):
                with Endpoint(binary, database, auth_policy=auth_policy,
                              tls_context=local_tls_context(cert, key, authenticated=True), **kwargs) as server:
                    thread = Thread(target=server.serve_forever, kwargs={"poll_interval": .02})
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

            def cli(*args, data=None):
                return subprocess.check_output([binary, *args], input=data, timeout=30)

            db = root / "managed"
            cli("dataset-create", db)
            cli("dataset-update", db, "-", data=b"INSERT DATA { GRAPH <urn:data> { <urn:s> <urn:p> <urn:o> } }")
            before = {p.name: p.read_bytes() for p in db.iterdir() if p.is_file()}
            for profile in (3, 4):
                scoped = root / f"scope-{profile}.json"
                credentials(scoped, [entry("read", tokens["operator"], "scoped", graph_iri="urn:data")], version=profile)
                with service(db, auth_policy=AuthPolicy.load(scoped), dataset=True) as server:
                    java("scoped", server.server_port)
            assert {p.name: p.read_bytes() for p in db.iterdir() if p.is_file()} == before

            snapshot = root / "queries.tb"
            cli("build", "-", snapshot, data="".join(f"<s{i}> <p> <o> .\n" for i in range(2000)).encode())
            old = snapshot.read_bytes()
            attached = Event()
            attach, reply = CancellableRead.attach, Handler.reply
            attempts = []
            def observe(control, child):
                attach(control, child)
                attached.set()

            def drop_long(handler, status, *args, **kwargs):
                if (handler.command == "DELETE" and handler.path.startswith("/v1/queries/")
                        and handler.headers.get("Authorization") == "Bearer " + tokens["operator"]):
                    attempts.append((handler.path, status))
                    if handler.path == "/v1/queries/long" and status == 204:
                        handler.close_connection = True
                        return
                return reply(handler, status, *args, **kwargs)

            with patch.object(CancellableRead, "attach", observe), patch.object(Handler, "reply", drop_long):
                with service(snapshot, workers=1, queue_size=1, timeout_ms=30000) as server:
                    java("unknown", server.server_port, "-")  # unknown trust never dispatches
                    assert not attempts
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
                        java("control", server.server_port)
                        for future in (running, pending):
                            try:
                                future.result(timeout=10)
                            except ServiceError as error:
                                assert (error.status, error.code) == (409, "query_cancelled")
                            else:
                                raise AssertionError("native query should have been cancelled")
                    assert not operator.list_queries() and reader.query("ASK {}")
                    assert attempts == [("/v1/queries/pending", 204), ("/v1/queries/long", 204)], attempts
            assert snapshot.read_bytes() == old
            assert not trap_visits
            print("Packaged Java verified TLS cancellation: strict wire, isolated roles, one DELETE per actual cancelled read and lost ACK: PASS")


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "python"))
    check(sys.argv[1], sys.argv[2])
