"""Packaged Java SDK verified TLS against native data and adversarial local peers."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
from shutil import which
import secrets
import socket
from socketserver import BaseRequestHandler, ThreadingTCPServer
import ssl
import subprocess
import sys
import tempfile
from threading import Event, Thread
from time import monotonic, sleep
from concurrent.futures import ThreadPoolExecutor

from http_tls import credentials, entry, generate_certificate, serve
from sdk_https import synthetic_peer, wrong_hostname_certificate

ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def silent_peer(marker):
    seen = []

    class Silent(BaseRequestHandler):
        def handle(self):
            seen.append(1)
            self.request.settimeout(8)
            try:
                data = self.request.recv(65536)
                if data:
                    marker.touch()
                while data:
                    data = self.request.recv(65536)
            except OSError:
                pass

    service = ThreadingTCPServer(("127.0.0.1", 0), Silent)
    thread = Thread(target=service.serve_forever, kwargs={"poll_interval": 0.02})
    thread.start()
    try:
        yield service.server_address[1], seen
    finally:
        service.shutdown()
        thread.join()
        service.server_close()


@contextmanager
def fake_framing(cert, key, response):
    seen = []

    class Peer(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            seen.append((self.path, self.rfile.read(int(self.headers["Content-Length"]))))
            self.connection.sendall(response)
            self.close_connection = True

    service = ThreadingHTTPServer(("127.0.0.1", 0), Peer)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    service.socket = context.wrap_socket(service.socket, server_side=True)
    thread = Thread(target=service.serve_forever, kwargs={"poll_interval": 0.02})
    thread.start()
    try:
        yield service.server_port, seen
    finally:
        service.shutdown()
        thread.join()
        service.server_close()


def check(binary, classpath):
    from triplebit_http import Client
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.server import Endpoint
    from triplebit_http.transport_tls import local_tls_context

    binary = Path(binary).resolve()
    with tempfile.TemporaryDirectory(prefix="triplebit-java-https-") as temp:
        root = Path(temp)
        cert, key = generate_certificate(root, "local")
        wrong_cert, wrong_key = wrong_hostname_certificate(root)
        trust = ssl.create_default_context(cafile=str(cert))
        truststore = root / "local.p12"
        subprocess.run(["keytool", "-importcert", "-noprompt", "-alias", "fixture", "-file", cert,
                        "-keystore", truststore, "-storetype", "PKCS12", "-storepass", "synthetic-fixture"],
                       check=True, timeout=20, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        classes = root / "fixtures"
        classes.mkdir()
        compiler = ["javac"] if which("javac") else ["java", "-m", "jdk.compiler/com.sun.tools.javac.Main"]
        subprocess.run([*compiler, "-cp", classpath, "-d", str(classes),
                        str(ROOT / "sdk/java/src/test/fixtures/InstalledTls.java")], check=True, timeout=30)
        cp = os.pathsep.join((str(classes), classpath))
        tokens = {role: secrets.token_urlsafe(32) for role in ("read", "write", "operator")}
        config = root / "auth.json"
        credentials(config, [entry(role, token, role) for role, token in tokens.items()])
        db = root / "dataset"

        def cli(*args, data=None):
            return subprocess.check_output([binary, *args], input=data, timeout=20)

        cli("dataset-create", db)
        cli("dataset-update", db, "-", data=b'''INSERT DATA {
          <urn:default> <urn:p> "default" .
          <urn:focus> <urn:p> <urn:old> .
          GRAPH <urn:orders> { <urn:start> <urn:step> <urn:middle> . <urn:middle> <urn:step> <urn:goal> }
          GRAPH <urn:other> { <urn:start> <urn:step> <urn:wrong> }
          GRAPH <urn:rules> { <urn:r> <http://www.w3.org/ns/shacl#targetNode> <urn:focus> ;
            <http://www.w3.org/ns/shacl#property> <urn:pr> .
          <urn:pr> <http://www.w3.org/ns/shacl#path> <urn:p> ;
            <http://www.w3.org/ns/shacl#minCount> 1 }
        }''')
        with synthetic_peer() as (trap_port, trap_visits):
            trap = f"http://127.0.0.1:{trap_port}"
            env = {**os.environ, **{"TB_SYNTHETIC_" + role.upper(): token for role, token in tokens.items()}}

            def url(port):
                return f"https://127.0.0.1:{port}"

            def java(mode, port, *args, ca=cert, default_trust=False):
                flags = ["-Djdk.httpclient.enableAllMethodRetry=true",
                         "-Djdk.internal.httpclient.disableHostnameVerification=true",
                         "-Dhttp.proxyHost=127.0.0.1", f"-Dhttp.proxyPort={trap_port}",
                         "-Dhttps.proxyHost=127.0.0.1", f"-Dhttps.proxyPort={trap_port}", "-Dhttp.nonProxyHosts="]
                if default_trust:
                    flags += [f"-Djavax.net.ssl.trustStore={truststore}", "-Djavax.net.ssl.trustStoreType=PKCS12",
                              "-Djavax.net.ssl.trustStorePassword=synthetic-fixture"]
                subprocess.run(["java", *flags, "-cp", cp, "InstalledTls", mode, url(port), str(ca), *map(str, args)],
                               check=True, env=env, timeout=30)

            profile = ("--dataset", "--allow-update", "--dataset-coordinate-writes", "--dataset-write-receipts",
                       "--dataset-guarded-write-address-space-mib", "128", "--auth-config", config,
                       "--tls-certificate", cert, "--tls-private-key", key)
            with serve(binary, db, *profile) as port:
                java("live", port)
                java("default", port, default_trust=True)
                java("untrusted", port)
                for operation, expected_route in (("ordinary", "/v1/sparql"),
                                                   ("fenced", "/v1/recorded-sparql"),
                                                   ("create", "/v1/data")):
                    with synthetic_peer(cert, key, upstream=port, trust=trust) as (drop, seen):
                        java("lost", port, url(drop), operation)
                        assert len(seen) == 1 and seen[0][0] == expected_route
                assert cli("dataset-export", db, "nquads").count(b'"lost acknowledgement"') == 2
                assert cli("dataset-export", db, "nquads").count(b"<urn:lost-create>") == 1
            with synthetic_peer(cert, key, redirect=trap) as (redirect, seen):
                java("redirect", redirect)
                assert len(seen) == 2
            with synthetic_peer(wrong_cert, wrong_key) as (wrong, seen):
                java("wrong", wrong, ca=wrong_cert)
                assert not seen

            # Real TCP connections which never send a TLS handshake reply.
            for mode in ("timeout", "interrupt"):
                marker = root / (mode + ".marker")
                with silent_peer(marker) as (port, seen):
                    java(mode, port, *([marker] if mode == "interrupt" else []))
                    assert seen == [1]
            # Complete TLS record carrying invalid HTTP framing; no large allocation or retry.
            for mode, wire in (
                ("oversized", b"HTTP/1.1 503 Busy\r\nX-TripleBit-API-Version: 1\r\nContent-Type: application/json\r\nContent-Length: 9000\r\n\r\n"),
                ("extra", b"HTTP/1.1 204 No Content\r\nX-TripleBit-API-Version: 1\r\nContent-Length: 0\r\n\r\nextra"),
            ):
                with fake_framing(cert, key, wire) as (port, seen):
                    java(mode, port)
                    assert len(seen) == 1

            # TLS 1.2-only real service: hold a native read after admission,
            # then exercise definite encrypted busy and pre-handshake loss.
            entered, release = Event(), Event()

            class Held(Endpoint):
                def _execute(self, update, body, output, control, **options):
                    if body.startswith(b"# hold java tls"):
                        entered.set()
                        assert release.wait(30)
                    return super()._execute(update, body, output, control, **options)

            def until(predicate):
                deadline = monotonic() + 5
                while not predicate():
                    assert monotonic() < deadline
                    sleep(0.01)

            busy_db = root / "busy"
            cli("dataset-create", busy_db)
            context = local_tls_context(cert, key, authenticated=True)
            context.maximum_version = ssl.TLSVersion.TLSv1_2
            with Held(binary, busy_db, dataset=True, updates=True, workers=1, queue_size=0,
                      dataset_coordinate_writes=True, dataset_write_receipts=True,
                      auth_policy=AuthPolicy.load(config), tls_context=context) as service:
                thread = Thread(target=service.serve_forever, kwargs={"poll_interval": 0.02})
                thread.start()
                port = service.server_port
                read = Client(url(port), token=tokens["read"], tls=True, ca_file=cert)
                write = Client(url(port), token=tokens["write"], tls=True, ca_file=cert)
                sockets = []
                try:
                    version = write.write_receipt_usage().version
                    until(lambda: service._slots._value == 3)
                    before = (busy_db / "HEAD").read_bytes()
                    with ThreadPoolExecutor(max_workers=1) as callers:
                        held = callers.submit(read.query, "# hold java tls\nASK {}")
                        try:
                            assert entered.wait(5)
                            until(lambda: service._slots._value == 2)
                            rejected = service.metrics.rejected_connections
                            java("busy", port, version)
                            until(lambda: service._slots._value == 2)
                            assert service.metrics.rejected_connections == rejected + 1
                            sockets = [socket.create_connection(("127.0.0.1", port), timeout=3) for _ in range(2)]
                            until(lambda: service._slots._value == 0)
                            java("closed", port, version)
                            assert service.metrics.rejected_connections == rejected + 2
                            assert (busy_db / "HEAD").read_bytes() == before
                        finally:
                            for sock in sockets:
                                sock.close()
                            release.set()
                        assert held.result(timeout=10) is True
                    until(lambda: service._slots._value == 3)
                    assert write.write_receipt("c" * 32) is None
                    java("tls12", port, version)
                    assert write.write_receipt("c" * 32).inserted == 1
                finally:
                    service.shutdown()
                    thread.join()
            # Scope-bound append and graph-export with unchanged real auth rules.
            scoped = root / "scoped.json"
            credentials(scoped, [entry("write", tokens["write"], "bound", graph_iri="urn:orders")], version=5)
            args = ("--dataset", "--allow-update", "--auth-config", scoped,
                    "--tls-certificate", cert, "--tls-private-key", key)
            with serve(binary, db, *args, "--auth-audit-log", root / "append.jsonl") as port:
                java("append", port)
            version = json.loads(cli("dataset-list", db, "--json"))["version"]
            with serve(binary, db, *args, "--auth-audit-log", root / "recorded-append.jsonl",
                       "--dataset-recorded-append-address-space-mib", "128") as port:
                java("recorded-append", port, version)
            credentials(scoped, [entry("read", tokens["read"], "bound", graph_iri="urn:orders")], version=3)
            with serve(binary, db, "--dataset", "--auth-config", scoped,
                       "--tls-certificate", cert, "--tls-private-key", key) as port:
                java("export", port)
            assert not trap_visits
            print("Java packaged SDK TLS transport, native mutations, scope and no hidden retries: PASS")


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "python"))
    check(sys.argv[1], sys.argv[2])
