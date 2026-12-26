"""Actual managed-disk bulk TSV export, independent exact oracle and failure controls."""
import argparse
from contextlib import contextmanager
import errno
import hashlib
from http.client import HTTPConnection, HTTPSConnection
import json
import os
import ssl
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
from threading import Thread
import time
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
from triplebit_http import bulk_export
from triplebit_http.auth import AuthPolicy, Credential
from triplebit_http.server import Endpoint

MIB = 1024 * 1024
ROWS = 24_000
IRI = "urn:bulk:report"
TARGET = bulk_export.ROUTE + "?graph=" + quote(IRI, safe="")
QUERY = b"""SELECT ?subject ?value ?missing {
    ?subject <urn:p1> ?mid . ?mid <urn:p2> ?hub . ?hub <urn:payload> ?value
    OPTIONAL { ?subject <urn:note> ?missing }
}"""
SMALL = b"SELECT ?v { <urn:small> <urn:p> ?v }"
LITERAL = b'"' + b"x" * 768 + b'"'
ROLES = ("read", "write", "operator")
_SERVICES = {}


def call(binary, *args, data=None, cwd=None, output=None):
    result = subprocess.run([binary, *args], input=data, cwd=cwd, stdout=output or subprocess.PIPE,
                            stderr=subprocess.PIPE, timeout=120)
    assert result.returncode == 0, (args[0], result.returncode, result.stderr[:256])
    return result.stdout


def version(binary, db):
    return json.loads(call(binary, "dataset-list", db, "--json", "--limit", "1"))["version"]


@contextmanager
def service(binary, db, auth, **options):
    with Endpoint(binary, db, dataset=True, dataset_disk_reads=True, auth_policy=auth,
                  memory_mib=options.pop("memory_mib", 4), timeout_ms=options.pop("timeout_ms", 30000),
                  workers=4, queue_size=0, **options) as endpoint:
        thread = Thread(target=endpoint.serve_forever, kwargs={"poll_interval": 0.02})
        thread.start()
        url=f"{endpoint.scheme}://127.0.0.1:{endpoint.server_port}"
        _SERVICES[url]=endpoint
        try:
            yield endpoint, url
        finally:
            del _SERVICES[url]
            endpoint.shutdown()
            thread.join()


def headers(token, pin, **extra):
    return {"Authorization": "Bearer " + token, "Content-Type": "application/sparql-query",
            "Accept": bulk_export.MEDIA, "X-TripleBit-Expect-Version": pin, **extra}


def post(url, token, pin, body=SMALL, path=TARGET, extra=None, *, wait_cleanup=True):
    # HTTP bytes can arrive before the previous handler's finally block.
    # Synchronize independent fixture requests on actual released slots,
    # never retry a refused request or weaken the expected status.
    endpoint = _SERVICES[url]
    if wait_cleanup and endpoint._bulk_export_slot is not None:
        soon(lambda: quiet(endpoint))
    h = headers(token, pin, **(extra or {}))
    return urlopen(Request(url + path, data=body, headers=h), timeout=35)


def denied(url, token, pin, status, code, body=SMALL, path=TARGET, extra=None):
    try:
        with post(url, token, pin, body, path, extra, wait_cleanup=status != 503):
            raise AssertionError(("unexpected success", status, code))
    except HTTPError as failure:
        with failure:
            assert failure.code == status, (failure.code, failure.read())
            assert failure.headers.get("Cache-Control") == "no-store" or status == 404
            assert failure.headers.get(bulk_export.DIGEST_HEADER) is None
            assert json.load(failure)["code"] == code


def ordinary_read(url, token, query, *, selected_report=False, accept=bulk_export.MEDIA, timeout=35):
    path = "/v1/sparql"
    if selected_report:
        path += "?default-graph-uri=" + quote(IRI, safe="")
    return urlopen(Request(url + path, data=query, headers={
        "Authorization": "Bearer " + token,
        "Content-Type": "application/sparql-query",
        "Accept": accept,
    }), timeout=timeout)


def negotiated_result_limit(endpoint, url, token):
    # Every row has the same 768-byte lexical value (no ordering reliance)
    # and there are 48,000 available witnesses in the existing report
    # graph. The explicit LIMIT produces exactly 21,000 projected rows.
    # Compute both wire lengths from the independent literal and fixed
    # result grammar, not from the encoder being tested.
    rows = 21000
    query = b"""SELECT ?value {
        ?subject <urn:p1> ?mid . ?mid <urn:p2> ?hub . ?hub <urn:payload> ?value
    } LIMIT """
    tsv_head = b"?value\n"
    tsv_row = LITERAL + b"\n"
    xml_head = (b'<?xml version="1.0" encoding="UTF-8"?>'
                b'<sparql xmlns="http://www.w3.org/2005/sparql-results#">'
                b'<head><variable name="value"/></head><results>')
    xml_row = (b'<result><binding name="value"><literal>' + LITERAL[1:-1] +
               b'</literal></binding></result>')
    xml_tail = b'</results></sparql>'
    tsv_size = len(tsv_head) + rows * len(tsv_row)
    xml_size = len(xml_head) + rows * len(xml_row) + len(xml_tail)
    assert (tsv_size, xml_size) == (16191007, 17556158)
    assert tsv_size < 16 * MIB < xml_size

    # Real negotiated ordinary TSV: the first/native result spool is
    # below the original cap and exactly matches every expected row.
    soon(lambda: quiet(endpoint))
    with ordinary_read(url, token, query + str(rows).encode("ascii"), selected_report=True) as reply:
        assert reply.status == 200 and reply.headers.get_content_type() == bulk_export.MEDIA
        assert reply.headers.get_all("Content-Length") == [str(tsv_size)]
        assert reply.headers.get(bulk_export.DIGEST_HEADER) is None
        assert reply.readline() == tsv_head
        received = 0
        for row in reply:
            assert row == tsv_row
            received += 1
            assert received <= rows
        assert received == rows

    # A small actual request verifies the independent XML row grammar and
    # negotiation; the same larger query exceeds only the second spool.
    xml = "application/sparql-results+xml"
    soon(lambda: quiet(endpoint))
    with ordinary_read(url, token, query + b"2", selected_report=True, accept=xml) as reply:
        assert reply.status == 200 and reply.headers.get_content_type() == xml
        assert reply.read() == xml_head + xml_row * 2 + xml_tail

    soon(lambda: quiet(endpoint))
    try:
        with ordinary_read(url, token, query + str(rows).encode("ascii"),
                           selected_report=True, accept=xml):
            raise AssertionError("negotiated XML widened the original 16 MiB result cap")
    except HTTPError as error:
        with error:
            assert error.code == 413
            assert error.headers.get_content_type() == "application/json"
            assert error.headers["Cache-Control"] == "no-store"
            assert error.headers.get(bulk_export.DIGEST_HEADER) is None
            # A typed, complete small error body, never a successful XML
            # prefix or a partial TSV response.
            raw = error.read(4096)
            assert len(raw) == int(error.headers["Content-Length"]) < 4096
            assert error.read() == b""
            assert json.loads(raw)["code"] == "result_too_large"
    soon(lambda: quiet(endpoint))
    with ordinary_read(url, token, SMALL) as reply:
        assert reply.status == 200 and reply.read() == b'?v\n"default"\n'
    soon(lambda: quiet(endpoint))
    print(f"Ordinary TSV {tsv_size} bytes exact, negotiated XML {xml_size} bytes refused at second spool")


def checked_download(response, destination, pin):
    # Client-side validation before consumption; intentionally no retry or
    # destination publication. A dropped connection or mismatch fails.
    assert response.status == 200 and response.headers["Content-Type"] == bulk_export.MEDIA + "; charset=utf-8"
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["X-TripleBit-Dataset-Version"] == pin
    expected = int(response.headers["Content-Length"])
    digest = hashlib.sha256()
    actual = 0
    with destination.open("wb") as output:
        while True:
            piece = response.read(65536)
            if not piece:
                break
            actual += len(piece)
            assert actual <= expected
            output.write(piece)
            digest.update(piece)
    assert actual == expected and digest.hexdigest() == response.headers[bulk_export.DIGEST_HEADER]
    return actual, digest.hexdigest()


def file_digest(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while data := stream.read(65536):
            digest.update(data)
    return digest.hexdigest()


def verify_large(path):
    seen = bytearray(ROWS)
    with path.open("rb") as result:
        assert result.readline() == b"?subject\t?value\t?missing\n"
        for record in result:
            subject, value, missing = record.removesuffix(b"\n").split(b"\t")
            row = int(subject.removeprefix(b"<urn:row:")[:-1])
            assert 0 <= row < ROWS and subject == f"<urn:row:{row:05d}>".encode()
            assert value == LITERAL and missing == (b'"known"' if row == 0 else b"")
            seen[row] += 1
            assert seen[row] <= 2
    assert all(x == 2 for x in seen)


def build_fixture(binary, root):
    db = root / "managed"
    call(binary, "dataset-create", db)
    call(binary, "dataset-update", db, "-", data=b"""CREATE GRAPH <urn:bulk:report>; CREATE GRAPH <urn:bulk:empty>;
        INSERT DATA { <urn:small> <urn:p> "default" . GRAPH <urn:bulk:report> { <urn:small> <urn:p> "report" } }""")
    source = root / "large.nt"
    with source.open("wb") as f:
        for row in range(ROWS):
            for mid in (1, 2):
                f.write(f"<urn:row:{row:05d}> <urn:p1> <urn:mid:{mid}> .\n".encode())
        f.write(b"<urn:mid:1> <urn:p2> <urn:hub> .\n<urn:mid:2> <urn:p2> <urn:hub> .\n")
        f.write(b"<urn:hub> <urn:payload> " + LITERAL + b" .\n")
        f.write(b'<urn:row:00000> <urn:note> "known" .\n')
    call(binary, "dataset-transaction", db, "-", "--graph-memory-mib", "4",
         data=b"BEGIN GRAPH EDITS\nINSERT <urn:bulk:report> large.nt\nCOMMIT\n", cwd=root)
    call(binary, "dataset-checkpoint", db, "--memory-mib", "4")
    return db


def soon(predicate, budget=20):
    deadline = time.monotonic() + budget
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.02)
    raise AssertionError("operation failed to reach deterministic observation")


def request_active(endpoint, identifier):
    return any(item["id"] == identifier for item in endpoint.list_queries())


def raw_request(endpoint, token, pin, body, identifier):
    soon(lambda: quiet(endpoint))
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(35)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
    s.connect(("127.0.0.1", endpoint.server_port))
    h = headers(token, pin, **{"X-TripleBit-Query-ID": identifier})
    text = f"POST {TARGET} HTTP/1.1\r\nHost: 127.0.0.1:{endpoint.server_port}\r\n"
    text += "".join(f"{name}: {value}\r\n" for name, value in h.items())
    text += f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n"
    s.sendall(text.encode("ascii") + body)
    return s


def cancel(url, token, query_id):
    req = Request(url + "/v1/queries/" + query_id, method="DELETE",
                  headers={"Authorization": "Bearer " + token})
    with urlopen(req, timeout=5) as reply:
        assert reply.status == 204


def quiet(endpoint):
    # One extra export slot plus shared query registration must be released.
    if endpoint.list_queries():
        return False
    if not endpoint._bulk_export_slot.acquire(blocking=False):
        return False
    endpoint._bulk_export_slot.release()
    # The fixture config has exactly four shared permits and no queue.
    # Verify all were returned, not just the independent export slot.
    acquired=0
    try:
        for _ in range(4):
            if not endpoint.admission.acquire(blocking=False):
                return False
            acquired+=1
        return True
    finally:
        for _ in range(acquired):
            endpoint.admission.release()


def test_controls(binary, db, root, policy, token, pin):
    # Strict opt-in startup; no graph-scoped, anonymous/fixed, eager or
    # service-base endpoint can enable the capability.
    scoped = AuthPolicy(4, ((hashlib.sha256(token["read"].encode()).digest(),
                            Credential("read", "scope", IRI)),))
    base = dict(dataset=True, dataset_disk_reads=True, auth_policy=policy, dataset_bulk_export_mib=64)
    for override in ({"auth_policy": None}, {"auth_policy": scoped}, {"dataset_disk_reads": False},
                     {"dataset": False}, {"dataset_bulk_export_mib": 65},
                     {"dataset_bulk_export_mib": True}, {"fixed_catalog_version": pin},
                     {"service_base": "urn:base:"}):
        try:
            with Endpoint(binary, db, **(base | override)):
                raise AssertionError("unsafe bulk startup")
        except ValueError:
            pass
    with service(binary, db, policy) as (_, url):
        denied(url, token["read"], pin, 404, "not_found")
    with service(binary, db, policy, dataset_bulk_export_mib=1) as (endpoint, url):
        denied(url, token["read"], pin, 413, "result_too_large", QUERY)
        with post(url, token["read"], pin) as response:
            assert response.read() == b'?v\n"report"\n'
        soon(lambda: quiet(endpoint))
    with service(binary, db, policy, dataset_bulk_export_mib=64, memory_mib=1) as (endpoint, url):
        # At least 70 live cursor reservations at 16 KiB each force the
        # native exact algebra workspace diagnostic before scans.
        wide=("SELECT ?v { VALUES ?v { <urn:small> } " +
              " ".join(f"?v <urn:p> ?o{i} ." for i in range(70)) + " } ORDER BY ?v").encode()
        denied(url, token["read"], pin, 422, "memory_budget", wide,
               path=bulk_export.ROUTE + "?default")
        with post(url, token["read"], pin) as reply:
            assert reply.read() == b'?v\n"report"\n'
        soon(lambda: quiet(endpoint))
    # Fault injection after bytes have been produced: a native wrapper can
    # simulate late nonzero exit and a child that ignores SIGTERM. It delegates
    # --help and all other commands to the actual binary; no fake success.
    marker = root / "wrapper-started"
    wrapper = root / "late-child"
    wrapper.write_text("#!" + sys.executable + "\n" + f"""
import os, signal, sys, time
binary = {str(binary)!r}
if len(sys.argv) > 3 and sys.argv[1] == "dataset-bulk-tsv-query":
    data = sys.stdin.buffer.read()
    sys.stdout.buffer.write(b'?v\\n"partial"\\n'); sys.stdout.buffer.flush()
    if b"hold" in data:
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        with open({str(marker)!r}, "w") as f: f.write(str(os.getpid()))
        time.sleep(30)
    sys.exit(1)
os.execv(binary, [binary, *sys.argv[1:]])
""")
    wrapper.chmod(0o700)
    with service(wrapper, db, policy, dataset_bulk_export_mib=64, timeout_ms=2000) as (endpoint, url):
        denied(url, token["read"], pin, 500, "engine_error")
        with raw_request(endpoint, token["read"], pin, b"SELECT ?hold {}", "hold") as client:
            soon(lambda: marker.exists() and request_active(endpoint, "hold"), 2)
            denied(url, token["read"], pin, 503, "busy")
            cancel(url, token["operator"], "hold")
            reply = b""
            while b"\r\n" not in reply:
                piece = client.recv(4096)
                assert piece
                reply += piece
            assert b"409" in reply.split(b"\r\n", 1)[0] and b"200 OK" not in reply
        soon(lambda: quiet(endpoint))
        pid = int(marker.read_text())
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            pass
        else:
            raise AssertionError("cancelled bulk child was not reaped")
        marker.unlink()
        with raw_request(endpoint, token["read"], pin, b"SELECT ?hold {}", "disconnect") as client:
            soon(lambda: marker.exists() and request_active(endpoint, "disconnect"), 2)
        soon(lambda: quiet(endpoint), 4)
        # Deadline rather than explicit cancellation: child ignores TERM.
        marker.unlink()
        denied(url, token["read"], pin, 504, "timeout", b"SELECT ?hold {}")
        soon(lambda: quiet(endpoint), 4)
    # Actual child plus injected spool write failure. The input stays valid;
    # failure is exclusively on the first output chunk.
    original = bulk_export._write_exact
    with service(binary, db, policy, dataset_bulk_export_mib=64) as (endpoint, url):
        for fault in (errno.ENOSPC, getattr(errno, "EDQUOT", errno.ENOSPC)):
            def full(output, data, deadline):
                if data.startswith(b"?v\n"):
                    raise OSError(fault, "synthetic server-side spool fault")
                original(output, data, deadline)
            with patch.object(bulk_export, "_write_exact", side_effect=full):
                denied(url, token["read"], pin, 507, "export_storage")
        with post(url, token["operator"], pin) as response:
            assert response.read() == b'?v\n"report"\n'
        soon(lambda: quiet(endpoint))


def actual_file_limit(binary, db, pin):
    # Isolated test subprocess only: hard file-size cap on real writes
    # to the anonymous spool, never on the caller's environment.
    import resource
    import signal
    resource.setrlimit(resource.RLIMIT_FSIZE, (1024, 1024))
    signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
    token=secrets.token_urlsafe(32)
    policy=AuthPolicy(1, ((hashlib.sha256(token.encode()).digest(), Credential("read")),))
    # Two rows each include the 768-byte literal; input and native pipe
    # remain smaller/independent of the regular-file limit. No sorting.
    bounded = QUERY + b" LIMIT 2"
    with service(binary, db, policy, dataset_bulk_export_mib=64) as (endpoint, url):
        denied(url, token, pin, 507, "export_storage", bounded)
        soon(lambda: quiet(endpoint))
        with post(url, token, pin) as reply:
            assert reply.read() == b'?v\n"report"\n'

def actual_crc(binary, root, policy, token):
    db = root / "corrupt-fixture"
    call(binary, "dataset-create", db)
    call(binary, "dataset-update", db, "-", data=b"""CREATE GRAPH <urn:bulk:report>;
        INSERT DATA { <urn:small> <urn:p> "unique-bulk-crc-marker" .
         GRAPH <urn:bulk:report> { <urn:small> <urn:p> "report" } }""")
    call(binary, "dataset-checkpoint", db, "--memory-mib", "4")
    marker = b"unique-bulk-crc-marker"
    found = [(p,p.read_bytes()) for p in db.glob("graph-*.tb") if marker in p.read_bytes()]
    assert len(found) == 1
    path, data = found[0]
    offset = data.index(marker)
    assert data.find(marker, offset+1) == -1
    path.write_bytes(data[:offset] + bytes([data[offset] ^ 1]) + data[offset+1:])
    pin = version(binary, db)
    with service(binary, db, policy, dataset_bulk_export_mib=64) as (endpoint, url):
        denied(url, token["read"], pin, 500, "engine_error", path=bulk_export.ROUTE + "?default")
        # Scope opens only the requested named physical graph, even with
        # corrupt unrelated default data. It neither hides nor opens data
        # outside the explicit selected scope.
        with post(url, token["read"], pin) as reply:
            assert reply.read() == b'?v\n"report"\n'
        soon(lambda: quiet(endpoint))


def actual_tls(binary, root, db, token, pin):
    from http_tls import generate_certificate
    from triplebit_http.transport_tls import local_tls_context
    cert, key = generate_certificate(root, "bulk-local")
    trust = ssl.create_default_context(cafile=str(cert))
    policy = AuthPolicy(2, tuple((hashlib.sha256(token[role].encode()).digest(),
                                 Credential(role, f"bulk-{role}")) for role in ROLES))
    from triplebit_http.auth_audit import AuthorizationAudit
    with AuthorizationAudit(root / "bulk-audit.jsonl", version=2) as audit:
        with service(binary, db, policy, dataset_bulk_export_mib=64,
                     tls_context=local_tls_context(cert, key, authenticated=True), auth_audit=audit) as (endpoint, _):
            for role, status in (("read",200),("operator",200),("write",403)):
                soon(lambda: quiet(endpoint))
                connection = HTTPSConnection("127.0.0.1", endpoint.server_port, context=trust, timeout=5)
                try:
                    connection.request("POST", TARGET, SMALL, headers(token[role],pin))
                    with connection.getresponse() as reply:
                        actual = reply.read()
                        assert reply.status == status
                        if status == 200:
                            assert actual == b'?v\n"report"\n'
                            assert reply.headers[bulk_export.DIGEST_HEADER] == hashlib.sha256(actual).hexdigest()
                        else:
                            assert json.loads(actual)["code"] == "forbidden"
                            assert reply.headers.get(bulk_export.DIGEST_HEADER) is None
                finally:
                    connection.close()
    # The audit vocabulary must include the new role denial; credentials
    # and query text never appear in these fixed records.
    records=[json.loads(line) for line in (root/"bulk-audit.jsonl").read_text().splitlines()]
    assert any(record["reason"]=="bulk_export_read_required" for record in records)
    assert all(not any(value in json.dumps(record) for value in token.values()) for record in records)

def check(binary, root):
    db = build_fixture(binary, root)
    token = {role: secrets.token_urlsafe(32) for role in ROLES}
    policy = AuthPolicy(1, tuple((hashlib.sha256(token[role].encode()).digest(), Credential(role)) for role in ROLES))
    pin = version(binary, db)
    query = root / "query.rq"
    query.write_bytes(QUERY)
    cli = root / "cli.tsv"
    with cli.open("wb") as output:
        call(binary, "dataset-query", db, query, "--graph", "<" + IRI + ">",
             "--expect-version", pin, "--graph-memory-mib", "4", "--format", "tsv", output=output)
    verify_large(cli)
    assert 32 * MIB < cli.stat().st_size < 64 * MIB
    head = (db / "HEAD").read_bytes()
    with service(binary, db, policy, dataset_bulk_export_mib=64) as (endpoint, url):
        target = root / "download.tsv"
        with post(url, token["read"], pin, QUERY) as reply:
            size, digest = checked_download(reply, target, pin)
        assert size == cli.stat().st_size and digest == file_digest(cli)
        verify_large(target)
        # Interactive cap remains unchanged with the export opt-in.
        ordinary = Request(url + "/v1/sparql", data=QUERY, headers={
            "Authorization": "Bearer " + token["read"], "Content-Type": "application/sparql-query",
            "Accept": bulk_export.MEDIA})
        ordinary = Request(url + "/v1/sparql?default-graph-uri=" + quote(IRI,safe=""),
                           data=QUERY, headers=dict(ordinary.header_items()))
        try:
            with urlopen(ordinary, timeout=35):
                raise AssertionError("interactive 16MiB cap was widened")
        except HTTPError as error:
            assert error.code == 413 and json.load(error)["code"] == "result_too_large"
        negotiated_result_limit(endpoint, url, token["read"])
        with post(url, token["operator"], pin, path=bulk_export.ROUTE + "?default") as response:
            assert response.read() == b'?v\n"default"\n'
        with post(url, token["read"], pin, path=bulk_export.ROUTE + "?graph=urn%3Abulk%3Aempty") as response:
            assert response.read() == b"?v\n"
        # Native AST restriction must reject graph access in all clause forms.
        for text in (b"ASK {}", b"CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }", b"DELETE WHERE { ?s ?p ?o }",
                     b"SELECT ?s FROM <urn:bulk:report> WHERE {?s ?p ?o}",
                     b"SELECT ?s FROM NAMED <urn:bulk:report> WHERE {?s ?p ?o}",
                     b"SELECT ?s { GRAPH ?g {?s ?p ?o} }",
                     b"SELECT ?s { OPTIONAL { GRAPH <urn:bulk:report> {?s ?p ?o} } }",
                     b"SELECT ?s { { SELECT ?s FROM <urn:bulk:report> WHERE {?s ?p ?o} } }",
                     b"SELECT ?s { ?s ?p ?o FILTER(EXISTS {GRAPH <urn:bulk:report> {?s ?p ?o}}) }",
                     b"SELECT ?s ?f { ?s ?p ?o BIND(EXISTS {GRAPH <urn:bulk:report> {?s ?p ?o}} AS ?f) }",
                     b"SELECT (EXISTS {GRAPH <urn:bulk:report> {?s ?p ?o}} AS ?f) {}",
                     b"SELECT ?f (COUNT(*) AS ?n) {} GROUP BY (EXISTS {GRAPH <urn:bulk:report> {?s ?p ?o}} AS ?f)",
                     b"SELECT ?s { ?s ?p ?o } ORDER BY EXISTS {GRAPH <urn:bulk:report> {?s ?p ?o}}",
                     b"SELECT (SUM(IF(EXISTS {GRAPH <urn:bulk:report> {?s ?p ?o}},1,0)) AS ?n) {}",
                     b"SELECT (COUNT(*) AS ?n) {} HAVING (EXISTS {GRAPH <urn:bulk:report> {?s ?p ?o}})",
                     b"SELECT ?s { SERVICE <https://example.invalid> {?s ?p ?o} }", b"SELECT {"):
            denied(url, token["read"], pin, 400, "invalid_sparql", text)
        # Graph keywords in a literal/comment do not trigger a textual ban.
        with post(url, token["read"], pin, b'SELECT ?f { BIND("GRAPH FROM SERVICE" AS ?f) } # GRAPH') as reply:
            assert reply.read() == b'?f\n"GRAPH FROM SERVICE"\n'
        denied(url, token["read"], pin, 400, "graph_target", path=bulk_export.ROUTE + "?graph=urn%ZZ")
        denied(url, token["read"], pin, 404, "graph_not_found", path=bulk_export.ROUTE + "?graph=urn%3Amissing")
        denied(url, token["write"], pin, 403, "forbidden")
        denied(url, "a" * 43, pin, 401, "unauthenticated")
        denied(url, token["read"], pin, 400, "dataset_version", extra={"X-TripleBit-Expect-Version": ""})
        denied(url, token["read"], pin, 406, "accept", extra={"Accept": "text/csv"})
        soon(lambda: quiet(endpoint))
        conn = HTTPConnection("127.0.0.1", endpoint.server_port, timeout=5)
        conn.putrequest("POST", TARGET)
        for k,v in headers(token["read"], pin).items():
            conn.putheader(k,v)
        conn.putheader("X-TripleBit-Expect-Version", pin)
        conn.putheader("Content-Length", str(len(SMALL)))
        conn.endheaders(SMALL)
        with conn.getresponse() as duplicate:
            assert duplicate.status == 400 and json.load(duplicate)["code"] == "dataset_version"
        conn.close()
        assert (db / "HEAD").read_bytes() == head
        soon(lambda: quiet(endpoint))
    test_controls(binary, db, root, policy, token, pin)
    # Do not inherit the parent's regular log file: the child's deliberately
    # tiny RLIMIT_FSIZE applies to every regular-file write, including logs.
    # Pipes preserve the full diagnostics without weakening the spool limit.
    file_limit = subprocess.run([sys.executable, str(Path(__file__).resolve()), str(binary),
                    "--fsize-control", str(db), pin], capture_output=True, timeout=60)
    assert file_limit.returncode == 0, (file_limit.returncode, file_limit.stdout, file_limit.stderr)
    print("Actual RLIMIT_FSIZE spool refusal and next export passed")
    # Slow consumer: complete headers, then stop consuming the large body.
    # A second export is refused until the original deadline/connection
    # cleanup; the next request can proceed. No timing score is inferred.
    with service(binary, db, policy, dataset_bulk_export_mib=64, timeout_ms=15000) as (endpoint, url):
        with raw_request(endpoint, token["read"], pin, QUERY, "slow") as client:
            wire = b""
            while b"\r\n\r\n" not in wire:
                piece = client.recv(4096)
                assert piece
                wire += piece
            assert wire.startswith(b"HTTP/1.0 200 ")
            # Bulk owns only its own slot and one shared permit. Do not
            # wait for quiet() here: an ordinary authenticated SELECT
            # must finish while the slow bulk response is still active.
            assert request_active(endpoint, "slow")
            with ordinary_read(url, token["read"], SMALL, timeout=5) as reply:
                assert reply.status == 200 and reply.read() == b'?v\n"default"\n'
            assert request_active(endpoint, "slow")
            denied(url, token["read"], pin, 503, "busy")
            soon(lambda: quiet(endpoint), 20)
            # Under the same original deadline, a slow socket receives only
            # a prefix; integrity+length verification cannot accept it.
            received = len(wire.split(b"\r\n\r\n",1)[1])
            client.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1024 * 1024)
            client.settimeout(3)
            try:
                while piece := client.recv(65536):
                    received += len(piece)
            except (TimeoutError, ConnectionResetError):
                pass
            assert received < size
        with post(url, token["read"], pin) as reply:
            assert reply.read() == b'?v\n"report"\n'
    # After header commitment, operator cancel aborts the transport;
    # there is no second 409 status appended to a successful TSV header.
    with service(binary, db, policy, dataset_bulk_export_mib=64, timeout_ms=15000) as (endpoint, url):
        with raw_request(endpoint, token["read"], pin, QUERY, "send-cancel") as client:
            wire=b""
            while b"\r\n\r\n" not in wire:
                piece=client.recv(4096);assert piece;wire+=piece
            assert wire.startswith(b"HTTP/1.0 200 ")
            cancel(url, token["operator"], "send-cancel")
            soon(lambda: quiet(endpoint), 20)
            client.settimeout(3)
            received=len(wire.split(b"\r\n\r\n",1)[1])
            try:
                while piece := client.recv(65536):
                    assert b"HTTP/1.0 409" not in piece
                    received+=len(piece)
            except (TimeoutError, ConnectionResetError):
                pass
            assert received<size
        with post(url, token["read"], pin) as reply:
            assert reply.read()==b'?v\n"report"\n'
    actual_crc(binary, root, policy, token)
    if sys.platform.startswith("linux"):
        actual_tls(binary, root, db, token, pin)
    with service(binary, db, policy, dataset_bulk_export_mib=64) as (_, url):
        with post(url, token["read"], pin) as old:
            # Successful headers identify the complete frozen spool, not a
            # future edition. Change the selected graph before consuming it.
            call(binary, "dataset-update", db, "-", data=b'''DELETE DATA { GRAPH <urn:bulk:report> { <urn:small> <urn:p> "report" } };
                INSERT DATA { GRAPH <urn:bulk:report> { <urn:small> <urn:p> "fresh" } }''')
            fresh = version(binary, db)
            assert fresh != pin
            assert old.headers["X-TripleBit-Dataset-Version"] == pin and old.read() == b'?v\n"report"\n'
        denied(url, token["read"], pin, 409, "stale_dataset")
        with post(url, token["read"], fresh) as reply:
            assert reply.read() == b'?v\n"fresh"\n'
    print(f"Exact managed bulk TSV {ROWS*2} rows, {size} bytes; CLI digest matches; scope, cap, admission, cancellation and fault gates")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--fsize-control", nargs=2, metavar=("DATASET", "VERSION"))
    args = parser.parse_args()
    if args.fsize_control:
        actual_file_limit(args.binary.resolve(strict=True), Path(args.fsize_control[0]), args.fsize_control[1])
    else:
        with tempfile.TemporaryDirectory(prefix="triplebit-bulk-tsv-") as tmp:
            check(args.binary.resolve(strict=True), Path(tmp))
