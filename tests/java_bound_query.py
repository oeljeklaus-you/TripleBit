"""Packaged Java credential-bound graph-query parity, exact HTTP(S) bytes and TLS trust."""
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
from threading import Thread
from time import sleep

from http_tls import credentials, entry, generate_certificate
from sdk_https import synthetic_peer, wrong_hostname_certificate

ROOT = Path(__file__).resolve().parents[1]
ASK = b"ASK { <urn:a> <urn:p> <urn:b> }"
SELECT = b"SELECT ?s (EXISTS { ?s <urn:p> <urn:b> } AS ?has) ?local { VALUES ?s { <urn:a> <urn:a> <urn:b> UNDEF } }"
ASK_MEDIA = "application/sparql-results+json"
TSV_MEDIA = "text/tab-separated-values"
BOOL = b"<http://www.w3.org/2001/XMLSchema#boolean>"
TSV = (b'?s\t?has\t?local\n<urn:a>\t"true"^^' + BOOL + b'\t\n<urn:a>\t"true"^^' + BOOL
       + b'\t\n<urn:b>\t"false"^^' + BOOL + b'\t\n\t"true"^^' + BOOL + b'\t\n')


@contextmanager
def wire_peer(responses, tls=None, *, delay=0):
    visits = []
    class Peer(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
            visits.append((self.path, self.headers.get("Authorization"),
                           self.headers.get("Content-Type"), self.headers.get("Accept"), body))
            index = len(visits) - 1
            if delay:
                sleep(delay)
            if index < len(responses) and responses[index] is not None:
                try:
                    self.connection.sendall(responses[index])
                except OSError:
                    pass
            self.close_connection = True
    service = ThreadingHTTPServer(("127.0.0.1", 0), Peer)
    if tls is not None:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(*tls)
        service.socket = context.wrap_socket(service.socket, server_side=True)
    thread = Thread(target=service.serve_forever, kwargs={"poll_interval": .02})
    thread.start()
    try:
        yield service.server_port, visits
    finally:
        service.shutdown()
        thread.join()
        service.server_close()


def response(status, body, media="application/json", *, extra=(), omit=()):
    headers = ["X-TripleBit-API-Version: 1", "Cache-Control: no-store",
               f"Content-Type: {media}", f"Content-Length: {len(body)}", "Connection: close"]
    headers = [x for x in headers if x.split(":", 1)[0] not in omit]
    return "\r\n".join([f"HTTP/1.1 {status} Test", *headers, *extra, "", ""]).encode() + body


def check(binary, classpath):
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.auth_audit import AuthorizationAudit
    from triplebit_http.server import Endpoint
    from triplebit_http.transport_tls import local_tls_context

    binary = Path(binary).resolve()
    with TemporaryDirectory(prefix="tb-java-bound-query-") as temp:
        root = Path(temp)
        tokens = {key: token_urlsafe(32) for key in ("alpha", "beta", "empty", "absent", "large", "invalid")}
        env = {**os.environ, **{"TB_SYNTHETIC_" + key.upper(): token for key, token in tokens.items()}}
        classes = root / "classes"
        classes.mkdir()
        compiler = ["javac"] if which("javac") else ["java", "-m", "jdk.compiler/com.sun.tools.javac.Main"]
        subprocess.run([*compiler, "-cp", classpath, "-d", str(classes),
                        str(ROOT / "sdk/java/src/test/fixtures/InstalledBoundQuery.java")], check=True, timeout=45)
        classpath = os.pathsep.join((str(classes), classpath))
        tls_available = sys.platform.startswith("linux")
        if tls_available:
            cert, key = generate_certificate(root, "local")
            wrong_cert, wrong_key = wrong_hostname_certificate(root)
        with synthetic_peer() as (trap_port, trap_visits):
            flags = ["-Djdk.httpclient.enableAllMethodRetry=true",
                     "-Djdk.internal.httpclient.disableHostnameVerification=true",
                     "-Dhttp.nonProxyHosts=", "-Dhttps.nonProxyHosts=",
                     "-Dhttp.proxyHost=127.0.0.1", f"-Dhttp.proxyPort={trap_port}",
                     "-Dhttps.proxyHost=127.0.0.1", f"-Dhttps.proxyPort={trap_port}"]
            def java(mode, port, tls=False, ca="-"):
                subprocess.run(["java", *flags, "-cp", classpath, "InstalledBoundQuery", mode,
                                f"{'https' if tls else 'http'}://127.0.0.1:{port}", str(ca)],
                               env=env, check=True, timeout=60)

            secret = tokens["alpha"].encode()
            ask_media = ASK_MEDIA + "; charset=utf-8"
            tsv_media = TSV_MEDIA + "; charset=utf-8"
            good = b'{"head":{},"boolean":true}'
            busy = b'{"code":"busy","message":"service queue is full"}'
            frames = [
                response(200, good, ask_media), response(200, b'{"head":{},"boolean":false}', ask_media),
                response(200, TSV, tsv_media),
                response(403, b'{"code":"forbidden","message":"' + secret + b'"}'),
                response(503, busy, extra=("Retry-After: 1",), omit=("Cache-Control",)),
                # Fifteen malformed ASK responses, exact one network attempt each.
                response(200, b'{"head":{},"boolean":"true"}', ask_media),
                response(200, b'{"head":{},"boolean":true,"boolean":true}', ask_media),
                response(200, b'{"head":{},"boolean":true,"results":{}}', ask_media),
                response(200, b'{"head":{},"boolean":true}\xff', ask_media),
                response(200, good, "application/json"),
                response(200, good, ask_media, extra=("Content-Length: 1",)),
                response(200, good, ask_media, extra=("X-TripleBit-API-Version: 1",)),
                response(200, good, ask_media, extra=("Content-Encoding: identity",)),
                response(200, good, ask_media, extra=("Transfer-Encoding: chunked",)),
                response(200, good, ask_media, extra=("Location: /not-allowed",)),
                response(200, good, ask_media, extra=("X-TripleBit-Dataset-Version: 1-2",)),
                response(200, good, ask_media, omit=("Cache-Control",)),
                response(200, good, ask_media, omit=("Content-Length",)),
                response(200, good, ask_media, omit=("Content-Length",), extra=("Content-Length: 1048577",)),
                response(200, good, ask_media, omit=("Content-Length",), extra=(f"Content-Length: {len(good)+1}",)),
                # Four malformed TSV responses.
                response(200, b'?s\t?has\n<urn:s>\n', tsv_media),
                response(200, b'not-a-header\n', tsv_media),
                response(200, b'?s\n\xff\n', tsv_media),
                response(200, b'?s\n<urn:s>', tsv_media),
                response(307, b'{}', extra=(f"Location: https://127.0.0.1:{trap_port}/x",)),
                response(500, b'{"code":"' + secret + b'","message":"unrecognized"}'),
                None,
            ]
            def assert_wire(visits):
                expected = []
                for i in range(len(frames)):
                    select = i == 2 or 20 <= i < 24
                    expected.append(("/v1/query-graph", "Bearer " + tokens["alpha"],
                                     "application/sparql-query", TSV_MEDIA if select else ASK_MEDIA,
                                     SELECT if select else ASK))
                assert visits == expected
            for tls in (False, True) if tls_available else (False,):
                with wire_peer(frames, (cert, key) if tls else None) as (port, visits):
                    java("wire", port, tls, cert if tls else "-")
                    assert_wire(visits)
            if tls_available:
                with synthetic_peer(wrong_cert, wrong_key) as (port, visits):
                    java("unknown", port, True, wrong_cert)
                    assert not visits
                with synthetic_peer(cert, key) as (port, visits):
                    java("unknown", port, True)
                    assert not visits
                with wire_peer([response(200, good, ask_media)], (cert, key), delay=6) as (port, visits):
                    java("timeout", port, True, cert)
                    assert len(visits) == 1

            def cli(*args, data=None):
                return subprocess.check_output([binary, *args], input=data, timeout=45)

            @contextmanager
            def service(db, policy, tls, **options):
                context = local_tls_context(cert, key, authenticated=True) if tls else None
                with Endpoint(binary, db, dataset=True, auth_policy=policy, tls_context=context, **options) as server:
                    thread = Thread(target=server.serve_forever, kwargs={"poll_interval": .02})
                    thread.start()
                    try:
                        yield server.server_port
                    finally:
                        server.shutdown()
                        thread.join(timeout=10)
                        assert not thread.is_alive()

            db = root / "managed"
            cli("dataset-create", db)
            cli("dataset-update", db, "-", data="""CREATE GRAPH <urn:empty>; INSERT DATA {
                <urn:default> <urn:p> "default-marker" .
                GRAPH <urn:alpha> { <urn:a> <urn:p> <urn:b> . <urn:a> <urn:label> "轴Ω\\nnew" }
                GRAPH <urn:beta> { <urn:only-beta> <urn:p> "beta-marker" }
            }""".encode())
            cli("dataset-update", db, "-", data=("INSERT DATA { GRAPH <urn:large> {\n" +
                "".join(f'<urn:row:{i}> <urn:p> "{i}-{"x"*240}" .\n' for i in range(4800)) +
                "\n} }").encode())
            before = {p.name: p.read_bytes() for p in db.iterdir() if p.is_file()}
            config = root / "v4.json"
            credentials(config, [entry("read", tokens[key], f"reader-{key}", graph_iri="urn:"+key)
                                 for key in ("alpha", "beta", "empty", "absent", "large")], version=4)
            policy = AuthPolicy.load(config)
            for tls in (False, True) if tls_available else (False,):
                auditfile = root / f"query-{tls}.jsonl"
                with AuthorizationAudit(auditfile, version=2) as audit, service(db, policy, tls, auth_audit=audit) as port:
                    java("live", port, tls, cert if tls else "-")
                audit_text = auditfile.read_text()
                assert all(token not in audit_text for token in tokens.values())
                assert "urn:alpha" not in audit_text and "urn:beta" not in audit_text and "beta-marker" not in audit_text
                assert {p.name: p.read_bytes() for p in db.iterdir() if p.is_file()} == before
                # The fixed route stays unavailable for every other profile, even when trusted.
                for version in (1, 2, 3, 5):
                    cfg = root / f"v{version}.json"
                    role = "write" if version == 5 else "read"
                    row = entry(role, tokens["alpha"], "other-role", **({"graph_iri": "urn:alpha"} if version >= 3 else {}))
                    if version == 1:
                        row.pop("principal_id")
                    credentials(cfg, [row], version=version)
                    with AuthorizationAudit(root / f"other-{version}-{tls}.jsonl", version=2) as audit, service(
                            db, AuthPolicy.load(cfg), tls, updates=version == 5,
                            **({"auth_audit": audit} if version >= 2 else {})) as port:
                        java(f"v{version}", port, tls, cert if tls else "-")
                assert {p.name: p.read_bytes() for p in db.iterdir() if p.is_file()} == before
            assert not trap_visits
            print("Packaged Java bound graph ASK/TSV: actual scoped HTTP(S), exact typed/lexical rows, role separation, bounded malformed-wire refusal and no data mutation: PASS")


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "python"))
    check(sys.argv[1], sys.argv[2])
