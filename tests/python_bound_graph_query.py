"""Native-backed Python v4 graph-query credential SDK qualification."""
import argparse
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import ssl
import subprocess
import tempfile
from threading import Thread
from unittest.mock import patch

from http_tls import credentials, entry, generate_certificate, serve
from sdk_https import synthetic_peer, wrong_hostname_certificate
from triplebit_http import Client, ServiceError

RESULTS = "application/sparql-results+json; charset=utf-8"
TSV = "text/tab-separated-values; charset=utf-8"


def refused(call, *, status=None, code=None):
    try:
        call()
    except ServiceError as error:
        if status is not None:
            assert error.status == status, (error.status, error.code)
        if code is not None:
            assert error.code == code, (error.status, error.code)
        return error
    raise AssertionError("bound graph query unexpectedly succeeded")


def invalid(call, expected=ValueError):
    try:
        call()
    except expected:
        return
    raise AssertionError("invalid bound graph request unexpectedly succeeded")


@contextmanager
def reply_peer(status, headers, body, cert=None, key=None):
    visits = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            request = self.rfile.read(int(self.headers["Content-Length"]))
            visits.append((self.command, self.path, request, self.headers.get("Authorization")))
            self.send_response_only(status)
            for key, value in headers:
                self.send_header(key, value)
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    if cert is not None:
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(cert, key)
        server.socket = tls.wrap_socket(server.socket, server_side=True)
    thread = Thread(target=server.serve_forever, kwargs={"poll_interval": .02})
    thread.start()
    try:
        yield server.server_port, visits
    finally:
        server.shutdown()
        thread.join(timeout=5)
        assert not thread.is_alive()
        server.server_close()


def peer_headers(media, body, *, length=None, cache=True):
    return [("X-TripleBit-API-Version", "1"), ("Content-Type", media),
            ("Content-Length", str(len(body) if length is None else length))] + (
            [("Cache-Control", "no-store")] if cache else [])


def check_wire(root, cert, key, wrong, wrong_key, token):
    good = b'{"head":{},"boolean":true}\n'
    tsv = b'?x\t?y\n"line\\nnext"@en\t\n'
    poison = ("peer-private-" + token).encode()
    error_body = json.dumps({"code": "scoped_query", "message": poison.decode()}).encode()
    unknown_body = json.dumps({"code": poison.decode(), "message": poison.decode()}).encode()
    busy_body = b'{"code":"busy","message":"queue full"}'
    malformed = [
        (200, peer_headers(RESULTS, good) + [("X-TripleBit-API-Version", "1")], good, "version_mismatch", "ask"),
        (200, peer_headers(RESULTS, good) + [("Content-Length", str(len(good)))], good, "response_format", "ask"),
        (200, peer_headers(RESULTS, good) + [("Transfer-Encoding", "chunked")], good, "response_format", "ask"),
        (200, peer_headers(RESULTS, good) + [("Content-Encoding", "gzip")], good, "response_format", "ask"),
        (200, peer_headers(RESULTS, good) + [("X-TripleBit-Dataset-Version", "1-2")], good, "response_format", "ask"),
        (200, peer_headers(RESULTS, good, cache=False), good, "response_format", "ask"),
        (200, peer_headers(RESULTS, good, length=len(good)+3), good, "response_format", "ask"),
        (200, peer_headers(RESULTS, good, length=1024*1024+1), b"", "response_too_large", "ask"),
        (200, peer_headers(RESULTS, b'{"head":{},"boolean":false,"boolean":true}'), b'{"head":{},"boolean":false,"boolean":true}', "response_format", "ask"),
        (200, peer_headers(RESULTS, b'{"head":{},"boolean":1}'), b'{"head":{},"boolean":1}', "response_format", "ask"),
        (200, peer_headers(RESULTS, b'{"head":{},"boolean":true,"results":{}}'), b'{"head":{},"boolean":true,"results":{}}', "response_format", "ask"),
        (200, peer_headers(RESULTS, b'\xff'), b'\xff', "response_format", "ask"),
        (200, peer_headers(TSV, b'?a\t?b\n<x>\n'), b'?a\t?b\n<x>\n', "response_format", "select"),
        (200, peer_headers(TSV, b'?a\n<x>'), b'?a\n<x>', "response_format", "select"),
        (200, peer_headers(TSV, good), good, "response_format", "ask"),
        (400, peer_headers("application/json", error_body), error_body, "scoped_query", "ask"),
        (400, peer_headers("application/json", unknown_body), unknown_body, "http_status", "ask"),
        (503, peer_headers("application/json", busy_body, cache=False), busy_body, "busy", "ask"),
        (503, peer_headers("application/json", b'{"code":"graph_unavailable","message":"private"}', cache=False), b'{"code":"graph_unavailable","message":"private"}', "response_format", "ask"),
    ]
    count = 0
    for tls in (False, True):
        options = {"tls": True, "ca_file": cert} if tls else {}
        scheme = "https" if tls else "http"
        crt, pkey = (cert, key) if tls else (None, None)
        for status, headers, body, code, method in malformed:
            with reply_peer(status, headers, body, crt, pkey) as (port, visits):
                client = Client(f"{scheme}://127.0.0.1:{port}", token=token, **options)
                call = (lambda: client.ask_bound_graph("ASK {}")) if method == "ask" else (
                    lambda: client.select_bound_graph_tsv("SELECT ?a ?b WHERE {}"))
                error = refused(call, status=status, code=code)
                assert token not in str(error) and poison.decode() not in str(error)
                assert len(visits) == 1 and visits[0][0:2] == ("POST", "/v1/query-graph")
                assert visits[0][3] == "Bearer " + token
                count += 1
        with reply_peer(200, peer_headers(TSV, tsv), tsv, crt, pkey) as (port, visits):
            client = Client(f"{scheme}://127.0.0.1:{port}", token=token, **options)
            assert client.select_bound_graph_tsv("SELECT ?x ?y WHERE {}") == tsv.decode()
            assert len(visits) == 1
        with synthetic_peer() as (other, other_visits):
            target = f"http://127.0.0.1:{other}/redirect"
            headers = peer_headers("application/json", b"") + [("Location", target)]
            with reply_peer(307, headers, b"", crt, pkey) as (port, visits):
                client = Client(f"{scheme}://127.0.0.1:{port}", token=token, **options)
                refused(lambda: client.ask_bound_graph("ASK {}"), status=307, code="redirect_refused")
                assert len(visits) == 1 and not other_visits
            # A configured environment proxy cannot see a direct credential request.
            with reply_peer(200, peer_headers(RESULTS, good), good, crt, pkey) as (port, visits):
                with patch.dict("os.environ", {"http_proxy": target, "https_proxy": target,
                                              "HTTP_PROXY": target, "HTTPS_PROXY": target,
                                              "NO_PROXY": "", "no_proxy": ""}):
                    client = Client(f"{scheme}://127.0.0.1:{port}", token=token, **options)
                    assert client.ask_bound_graph("ASK {}") is True
                assert len(visits) == 1 and not other_visits
    for served_cert, served_key, trust in ((cert, key, wrong), (wrong, wrong_key, wrong)):
        with reply_peer(200, peer_headers(RESULTS, good), good, served_cert, served_key) as (port, visits):
            client = Client(f"https://127.0.0.1:{port}", token=token, tls=True, ca_file=trust)
            refused(lambda: client.ask_bound_graph("ASK {}"), code="transport")
            assert not visits
    print(f"{count} malformed/typed HTTP(S) peer cases; TLS trust, redirect and proxy isolation passed")


def check_native(binary, root, cert, key):
    db = root / "dataset"
    a, b, missing, outsider = (secrets.token_urlsafe(32) for _ in range(4))
    config = root / "bound-query.json"
    credentials(config, [entry("read", a, "left", graph_iri="urn:left"),
                         entry("read", b, "right", graph_iri="urn:right"),
                         entry("read", missing, "absent", graph_iri="urn:absent")], version=4)

    def cli(*args, data=None):
        return subprocess.check_output([binary, *map(str, args)], input=data, timeout=12)

    cli("dataset-create", db)
    cli("dataset-update", db, "-", data=b'''INSERT DATA {
      <urn:private-default> <urn:p> "not in either graph" .
      GRAPH <urn:left> { <urn:one> <urn:p> "escaped\\tvalue"@en . <urn:two> <urn:p> "two" . }
      GRAPH <urn:right> { <urn:secret> <urn:p> "right only" . }
    }''')
    before = (db / "HEAD").read_bytes()
    exact_rdf = cli("dataset-export", db, "nquads")
    query = """SELECT ?s ?v ?unbound (EXISTS { ?s <urn:p> ?v } AS ?present) WHERE {
          ?s <urn:p> ?v . VALUES ?dup { 1 2 }
        } ORDER BY ?s ?dup"""
    expected = cli("dataset-bound-graph-query", db, "urn:left", "--graph-memory-mib", 64,
                   "--timeout-ms", 10000, data=query.encode()).split(b"\n", 1)[1].decode()
    assert expected.count('"true"^^<http://www.w3.org/2001/XMLSchema#boolean>') == 4
    assert expected.startswith("?s\t?v\t?unbound\t?present\n")
    assert "\t\t" in expected and '"escaped\\tvalue"@en' in expected
    for tls in (False, True):
        scheme = "https" if tls else "http"
        opts = {"tls": True, "ca_file": cert} if tls else {}
        flags = ["--tls-certificate", cert, "--tls-private-key", key] if tls else []
        with serve(binary, db, "--dataset", "--auth-config", config, *flags, scheme=scheme) as port:
            origin = f"{scheme}://127.0.0.1:{port}"
            left, right = Client(origin, token=a, **opts), Client(origin, token=b, **opts)
            assert left.select_bound_graph_tsv(query) == expected
            assert left.ask_bound_graph("ASK { <urn:one> ?p ?v }") is True
            assert left.ask_bound_graph("ASK { <urn:secret> ?p ?v }") is False
            assert left.ask_bound_graph("ASK { <urn:private-default> ?p ?v }") is False
            assert right.ask_bound_graph("ASK { <urn:secret> ?p ?v }") is True
            assert right.ask_bound_graph("ASK { <urn:one> ?p ?v }") is False
            assert left.select_bound_graph_tsv("SELECT ?s { GRAPH <urn:right> { ?s ?p ?v } }") == "?s\n"
            assert left.select_bound_graph_tsv("SELECT * WHERE {}") == "\n\n"
            for bad in ("SELECT ?s FROM <urn:right> { ?s ?p ?v }",
                        "SELECT ?s FROM NAMED <urn:right> { ?s ?p ?v }",
                        "CONSTRUCT { ?s ?p ?v } WHERE { ?s ?p ?v }",
                        "INSERT DATA { <urn:new> <urn:p> <urn:v> }"):
                refused(lambda bad=bad: left.select_bound_graph_tsv(bad), status=400, code="scoped_query")
            refused(lambda: left.ask_bound_graph("SELECT ?s { ?s ?p ?v }"), status=200, code="response_format")
            refused(lambda: left.select_bound_graph_tsv("ASK {}"), status=200, code="response_format")
            refused(lambda: Client(origin, token=outsider, **opts).ask_bound_graph("ASK {}"), status=401, code="unauthenticated")
            refused(lambda: Client(origin, token=missing, **opts).ask_bound_graph("ASK {}"), status=503, code="graph_unavailable")
            refused(lambda: left.query("ASK {}"), status=403, code="forbidden")
            refused(left.export_bound_graph, status=403, code="forbidden")
            refused(left.list_graphs, status=403, code="forbidden")
            invalid(lambda: left.ask_bound_graph("ASK {}", graph="urn:right"), TypeError)
            invalid(lambda: left.ask_bound_graph("ASK {}" + "é"*32768))
            invalid(lambda: left.ask_bound_graph("ASK {} #\ud800"))
            if not tls:
                invalid(lambda: Client(origin).ask_bound_graph("ASK {}"))
            left.endpoint = origin + "/v1/query-graph"
            invalid(lambda: left.ask_bound_graph("ASK {}"))
        assert (db / "HEAD").read_bytes() == before
        assert cli("dataset-export", db, "nquads") == exact_rdf
    print("Native HTTP and verified HTTPS: exact scoped TSV, ASK, duplicates/unbound, disjoint graphs, denials, immutable RDF and HEAD passed")


def check(binary):
    with tempfile.TemporaryDirectory(prefix="tb-python-bound-graph-") as tmp:
        root = Path(tmp)
        cert, key = generate_certificate(root, "local")
        wrong, wrong_key = wrong_hostname_certificate(root)
        check_native(Path(binary).resolve(), root, cert, key)
        check_wire(root, cert, key, wrong, wrong_key, secrets.token_urlsafe(32))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    args = parser.parse_args()
    check(args.binary)
