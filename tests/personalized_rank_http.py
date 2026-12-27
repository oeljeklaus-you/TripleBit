#!/usr/bin/env python3
"""Authenticated opt-in local rank: real native CLI, strict route and SDK."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import fcntl
import hashlib
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import math
import os
import ssl
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch
from threading import Thread
from urllib.parse import urlsplit
from urllib.error import URLError

from http_service import serving, expect_error
from triplebit_http import Client
from triplebit_http.auth import AuthPolicy, Credential
from triplebit_http.auth_audit import AuthorizationAudit
from triplebit_http.personalized_rank import rank_request, RANK_ROUTE
from triplebit_http.server import Endpoint

cli = Path(sys.argv[1]).resolve()
tokens = {r: secrets.token_urlsafe(32) for r in ("read", "write", "operator", "receipt_monitor")}
policy = AuthPolicy(2, tuple((hashlib.sha256(token.encode()).digest(), Credential(role, role))
                             for role, token in tokens.items()))
opts = dict(dataset=True, dataset_disk_reads=True)
parameters = dict(predicates=["urn:q", "urn:p"], max_hops=1, iterations=1)
rank = rank_request("urn:A", **parameters)
route = RANK_ROUTE + "?" + rank.query()


def call(url, target=route, role="read", method="GET", extra=()):
    loc = urlsplit(url)
    conn = HTTPConnection(loc.hostname, loc.port, timeout=10)
    try:
        conn.putrequest(method, target)
        if role is not None:
            conn.putheader("Authorization", "Bearer " + tokens[role])
        for name, value in extra:
            conn.putheader(name, value)
        conn.endheaders()
        with conn.getresponse() as response:
            raw = response.read()
            data = json.loads(raw) if raw else None
            assert response.getheader("Cache-Control") == "no-store", (target, response.status)
            return response.status, data
    finally:
        conn.close()


def fail(url, expected, **kwargs):
    status, data = call(url, **kwargs)
    assert status == expected[0] and data["code"] == expected[1], (kwargs, status, data)
    assert "ranks" not in data


def run(*args, data=None):
    return subprocess.run([str(cli), *map(str, args)], input=data, text=True,
                          capture_output=True, timeout=45, check=True).stdout


def reject_start(db, **options):
    try:
        with Endpoint(cli, db, dataset_personalized_rank=True, **options):
            raise AssertionError("unsafe rank startup accepted")
    except ValueError as err:
        assert "personalized rank" in str(err), str(err)


def request(client, **extra):
    return client.personalized_rank("urn:A", **(parameters | extra))



@contextmanager
def wire_response(status, body, headers, tls=None):
    """A local hostile/malformed peer, not a fabricated native success."""
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(status)
            for name, value in headers:
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args):
            pass

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        if tls is not None:
            cert, key = tls
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(cert, key)
            server.socket = context.wrap_socket(server.socket, server_side=True)
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
        thread.start()
        try:
            if tls is None:
                yield Client(f"http://127.0.0.1:{server.server_port}", token=tokens["read"])
            else:
                yield Client(f"https://127.0.0.1:{server.server_port}", token=tokens["read"], tls=True, ca_file=cert)
        finally:
            server.shutdown()
            thread.join()


def verify_wire_framing(expected, tls=None):
    body = json.dumps(expected).encode()
    headers = [("Content-Type", "application/json"), ("X-TripleBit-API-Version", "1"),
               ("Content-Length", str(len(body))), ("Cache-Control", "no-store")]
    for invalid in (headers + [headers[0]], headers + [headers[1]], headers + [headers[2]],
                    headers[:-1], headers[:2] + headers[3:], headers + [("Transfer-Encoding", "identity")],
                    headers + [("Content-Encoding", "identity")], headers + [("Location", "/not-allowed")],
                    headers[:2] + [("Content-Length", str(len(body) + 1))] + headers[3:]):
        with wire_response(200, body, invalid, tls) as peer:
            expect_error(lambda: request(peer), 200, "response_format")
    # Strict rank result validation also applies to TLS peer payloads with
    # otherwise correct framing; do not accept partial/out-of-scope scores.
    for malformed in (
            b'{"status":"complete","status":"complete"}',
            json.dumps(expected | {"graph": "<urn:other>"}).encode(),
            json.dumps(expected | {"status": "edge_limit"}).encode(),
            json.dumps(expected | {"total_mass": float("nan")}).encode()):
        fields = headers[:2] + [("Content-Length", str(len(malformed)))] + headers[-1:]
        with wire_response(200, malformed, fields, tls) as peer:
            expect_error(lambda: request(peer), 200, "response_format")
    # Only the known pre-auth connection busy format may lack cache-control.
    busy = b'{"code":"busy","message":"queue full"}'
    error_headers = headers[:2] + [("Content-Length", str(len(busy)))]
    with wire_response(503, busy, error_headers, tls) as peer:
        expect_error(lambda: request(peer), 503, "busy")
    with wire_response(503, busy, error_headers + [error_headers[2]], tls) as peer:
        expect_error(lambda: request(peer), 503, "response_format")
    forbidden = json.dumps({"code": "forbidden", "message": tokens["read"]}).encode()
    error_headers = headers[:2] + [("Content-Length", str(len(forbidden)))]
    with wire_response(403, forbidden, error_headers, tls) as peer:
        expect_error(lambda: request(peer), 403, "response_format")
    for extra in (("Content-Encoding", "identity"), ("Location", "/not-allowed")):
        with wire_response(403, forbidden, error_headers + headers[-1:] + [extra], tls) as peer:
            expect_error(lambda: request(peer), 403, "response_format")
    with wire_response(403, forbidden, error_headers + headers[-1:], tls) as peer:
        from triplebit_http import ServiceError
        try:
            request(peer)
        except ServiceError as error:
            assert (error.status, error.code) == (403, "forbidden")
            assert tokens["read"] not in str(error)
        else:
            raise AssertionError("missing safe rank error")


def contents(db):
    return {str(p.relative_to(db)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in db.rglob("*") if p.is_file()}


def verify_https(db, directory, expected, report, config):
    """Qualify the existing authenticated TLS transport; no new server route."""
    from http_tls import generate_certificate
    from sdk_https import synthetic_peer, wrong_hostname_certificate
    from triplebit_http.transport_tls import local_tls_context
    root = Path(directory)
    cert, key = generate_certificate(root, "rank")
    wrong_cert, wrong_key = wrong_hostname_certificate(root)
    verify_wire_framing(expected, (cert, key))
    with synthetic_peer() as (trap_port, visits):
        trap = f"http://127.0.0.1:{trap_port}"
        poisoned = {name: trap for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY",
                                           "http_proxy", "https_proxy", "all_proxy")}
        poisoned.update(NO_PROXY="", no_proxy="")
        def secure(port, role="read", ca=cert):
            return Client(f"https://127.0.0.1:{port}", token=tokens[role], tls=True, ca_file=ca, timeout=8)

        def transport_refused(client):
            try:
                request(client)
            except URLError as error:
                assert isinstance(error.reason, ssl.SSLCertVerificationError)
                assert all(token not in str(error) for token in tokens.values())
            else:
                raise AssertionError("unverified rank TLS accepted")

        @contextmanager
        def serve_tls(**options):
            with serving(cli, db, **options,
                         tls_context=local_tls_context(cert, key, authenticated=True)) as address:
                # The shared serving fixture returns its numeric socket address.
                yield urlsplit(address).port

        with patch.dict(os.environ, poisoned):
            with synthetic_peer(wrong_cert, wrong_key) as (port, wrong_visits):
                transport_refused(secure(port, ca=wrong_cert))
                assert not wrong_visits
            with synthetic_peer(cert, key, redirect=f"https://127.0.0.1:{trap_port}/forbidden") as (port, redirected):
                expect_error(lambda: request(secure(port)), 307, "redirect_refused")
                assert len(redirected) == 1 and redirected[0][:2] == (route, "GET")
            before = contents(db)
            tls_journal = root / "rank-tls-audit.jsonl"
            with AuthorizationAudit(tls_journal, version=2) as audit, serve_tls(
                    updates=False, **config, auth_audit=audit, workers=1, timeout_ms=3000) as port:
                read, operator = secure(port), secure(port, "operator")
                transport_refused(secure(port, ca=None))
                for bad in (f"http://127.0.0.1:{port}", f"https://localhost:{port}",
                            f"https://127.0.0.2:{port}", "https://127.0.0.1", "https://127.0.0.1:65536"):
                    try:
                        Client(bad, token=tokens["read"], tls=True, ca_file=cert)
                    except ValueError:
                        pass
                    else:
                        raise AssertionError("incorrect rank TLS origin accepted")
                original = read.endpoint
                for bad in (f"http://127.0.0.1:{port}/v1/sparql", f"https://127.0.0.1:{trap_port}/v1/sparql",
                            original + "?wrong=true"):
                    read.endpoint = bad
                    try:
                        request(read)
                    except ValueError:
                        pass
                    else:
                        raise AssertionError("rank endpoint mutation accepted")
                read.endpoint = original
                assert request(read) == report == request(operator, version=report.version)
                for invalid in ("bad id", "../rank", "x" * 65):
                    try:
                        request(read, query_id=invalid)
                    except ValueError:
                        pass
                    else:
                        raise AssertionError("invalid TLS rank query identifier accepted")
                with patch.dict(os.environ, {"SSL_CERT_FILE": str(cert)}):
                    assert request(secure(port, ca=None)) == report  # standard runtime trust
                for role in ("write", "receipt_monitor"):
                    expect_error(lambda: request(secure(port, role)), 403, "forbidden")
                assert {row.iri for row in request(read, graph="urn:named").ranks} == {"<urn:A>", "<urn:N>"}
                for limits, state in ((dict(max_edges=4), "edge_limit"), (dict(max_nodes=2), "node_limit")):
                    bounded = request(read, **limits)
                    assert bounded.status == state and not bounded.ranks and bounded.iterations == bounded.total_mass == 0
                expect_error(lambda: request(read, graph="urn:missing"), 404, "graph_not_found")
                with (db / "READERS").open("rb") as lock, ThreadPoolExecutor(max_workers=1) as pool:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    pending = pool.submit(expect_error, lambda: request(read, query_id="rank-tls-cancel"),
                                          409, "query_cancelled")
                    deadline = time.monotonic() + 2
                    while not any(q.id == "rank-tls-cancel" and q.state == "running" for q in operator.list_queries()):
                        assert time.monotonic() < deadline, "rank TLS native child not admitted"
                        time.sleep(.01)
                    expect_error(lambda: request(read, query_id="rank-tls-cancel"), 409, "duplicate_query")
                    operator.cancel("rank-tls-cancel")
                    pending.result(timeout=5)
                    expect_error(lambda: request(read), 504, "timeout")
                assert request(read) == report and not operator.list_queries()
            assert contents(db) == before
            audit_log = tls_journal.read_text()
            assert all(token not in audit_log for token in tokens.values()) and "urn:A" not in audit_log
            assert any(json.loads(line)["reason"] == "rank_read_required" for line in audit_log.splitlines())
            # Disabled and graph-scoped profiles stay denied on the same verified transport.
            with serve_tls(updates=False, **opts, auth_policy=policy) as port:
                expect_error(lambda: request(secure(port)), 404, "not_found")
            for version, role in ((3, "read"), (4, "read"), (5, "write")):
                scoped = AuthPolicy(version, ((hashlib.sha256(tokens[role].encode()).digest(),
                                               Credential(role, role, "urn:named")),))
                reject_start(db, **opts, auth_policy=scoped,
                             tls_context=local_tls_context(cert, key, authenticated=True))
                with AuthorizationAudit(root / f"rank-tls-scoped-{version}.jsonl", version=2) as audit, serve_tls(
                        updates=version == 5, dataset=True, auth_policy=scoped, auth_audit=audit) as port:
                    expect_error(lambda: request(secure(port, role)), 403, "forbidden")
            assert contents(db) == before
            assert not visits, "rank used process proxy or followed redirect"
    print("Verified Python rank HTTPS: native parity, strict framing, roles, bounds, cancel/duplicate/timeout and no credential leak")
    return cert, key


with tempfile.TemporaryDirectory(prefix="tb-http-rank-") as directory:
    db = Path(directory) / "data"
    run("dataset-create", db)
    run("dataset-update", db, "-", data="""INSERT DATA {
        <urn:A> <urn:p> <urn:B> . <urn:A> <urn:q> <urn:B> .
        <urn:A> <urn:p> <urn:C> . <urn:A> <urn:p> <urn:A> .
        <urn:A> <urn:p> "leaf" . <urn:A> <urn:skip> <urn:X> .
        <urn:B> <urn:p> <urn:C> .
        GRAPH <urn:named> { <urn:A> <urn:p> <urn:N> . }
    }""")
    reject_start(db, **opts)
    reject_start(db, dataset=True, dataset_disk_reads=False, auth_policy=policy)
    reject_start(db, **opts, auth_policy=AuthPolicy(2, (policy.credentials[1],)))
    for version in (3, 4, 5):
        reject_start(db, **opts, auth_policy=AuthPolicy(version, ()))
    expected = json.loads(run("dataset-personalized-rank", db, *rank.native_args()))
    reject_start(db, **opts, auth_policy=policy, fixed_catalog_version=expected["version"])
    verify_wire_framing(expected)

    with serving(cli, db, False, **opts) as url:
        fail(url, (404, "not_found"), role=None)
        try:
            request(Client(url))
            raise AssertionError("unauthenticated SDK accepted rank")
        except ValueError:
            pass
    with serving(cli, db, False, **opts, auth_policy=policy) as url:
        fail(url, (404, "not_found"))
    for profile, role in ((3, "read"), (4, "read"), (5, "write")):
        scoped = AuthPolicy(profile, ((hashlib.sha256(tokens[role].encode()).digest(),
                                       Credential(role, role, "urn:named")),))
        with AuthorizationAudit(Path(directory) / f"scoped-{profile}.jsonl", version=2) as audit, serving(
                cli, db, profile == 5, dataset=True, auth_policy=scoped, auth_audit=audit) as url:
            fail(url, (403, "forbidden"), role=role)
    before = contents(db)

    class Captured(Endpoint):
        count = 0
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            services.append(self)

        def _managed_read(self, command, *args, **kwargs):
            if command == "dataset-personalized-rank":
                self.count += 1
            return super()._managed_read(command, *args, **kwargs)

    services = []
    config = opts | dict(auth_policy=policy, dataset_personalized_rank=True)
    journal = Path(directory) / "rank-audit.jsonl"
    workers, queue_size = 1, 16
    with AuthorizationAudit(journal, version=2) as audit, serving(
            cli, db, False, endpoint=Captured, **config, auth_audit=audit,
            workers=workers, queue_size=queue_size, timeout_ms=3000) as url:
        service = services[-1]
        read, op = (Client(url, token=tokens[r], timeout=8) for r in ("read", "operator"))
        count = service.count
        fail(url, (401, "unauthenticated"), role=None)
        for role in ("write", "receipt_monitor"):
            fail(url, (403, "forbidden"), role=role)
        for suffix in ("&seed=urn%3AA", "&all_graphs=true", "&max_hops=9",
                       "&max_edges=1001", "&graph=", "&version=%FF", "&graph=%ZZ", "&top_k=33"):
            fail(url, (400, "rank_parameters"), target=route + suffix)
        for header in ((("Content-Length", "1"),), (("Transfer-Encoding", "chunked"),),
                       (("Expect", "100-continue"),), (("X-TripleBit-Query-ID", "bad id"),),
                       (("X-TripleBit-Query-ID", "one"), ("X-TripleBit-Query-ID", "two"))):
            code = "query_id" if header[0][0] == "X-TripleBit-Query-ID" else "rank_parameters"
            fail(url, (400, code), extra=header)
        for method in ("POST", "PATCH", "DELETE"):
            fail(url, (404, "not_found"), method=method)
        fail(url, (404, "not_found"), target=url + route)
        assert service.count == count
        status, actual = call(url)
        assert status == 200 and actual == expected
        report = request(read)
        assert report.version == expected["version"] and report.status == "complete"
        assert [row.iri for row in report.ranks] == ["<urn:B>", "<urn:A>", "<urn:C>"]
        assert all(math.isclose(row.score, score, abs_tol=1e-12)
                   for row, score in zip(report.ranks, (0.425, 0.3625, 0.2125)))
        assert request(op, version=report.version) == report
        assert {row.iri for row in request(read, graph="urn:named").ranks} == {"<urn:A>", "<urn:N>"}
        for limit, state in ((dict(max_edges=4), "edge_limit"), (dict(max_nodes=2), "node_limit")):
            result = request(read, **limit)
            assert result.status == state and result.ranks == () and result.iterations == result.total_mass == 0

        for malformed in (b"{}", b'{"status":"complete","status":"complete"}',
                          json.dumps(expected | {"graph": "<urn:other>"}).encode(),
                          json.dumps(expected | {"total_mass": float("nan")}).encode(),
                          json.dumps(expected | {"status": "edge_limit"}).encode()):
            with patch.object(service, "_managed_read", return_value=malformed):
                fail(url, (500, "engine_error"))
            with patch.object(read, "_request", return_value=("application/json", malformed.decode())):
                expect_error(lambda: request(read), 200, "response_format")
        # Receipt of the preceding HTTP response does not guarantee the handler
        # has returned its execution permit yet. Acquire the entire configured
        # capacity, including any permit still held during response cleanup.
        count = 0
        try:
            for _ in range(workers + queue_size):
                assert service.admission.acquire(timeout=2), "rank admission permit not returned"
                count += 1
            dispatched = service.count
            expect_error(lambda: request(read), 503, "busy")
            assert service.count == dispatched, "busy rank reached native dispatch"
        finally:
            for _ in range(count):
                service.admission.release()
        # Real blocked read; cancellation/timeout release admission and native child.
        with (db / "READERS").open("rb") as pin, ThreadPoolExecutor(max_workers=1) as pool:
            fcntl.flock(pin, fcntl.LOCK_EX | fcntl.LOCK_NB)
            pending = pool.submit(expect_error, lambda: request(read, query_id="rank-cancel"),
                                  409, "query_cancelled")
            deadline = time.monotonic() + 2
            while not any(q.id == "rank-cancel" and q.state == "running" for q in op.list_queries()):
                assert time.monotonic() < deadline, "rank child not admitted"
                time.sleep(0.01)
            expect_error(lambda: request(read, query_id="rank-cancel"), 409, "duplicate_query")
            op.cancel("rank-cancel")
            pending.result(timeout=5)
            expect_error(lambda: request(read), 504, "timeout")
        assert request(read) == report and not op.list_queries()
    assert contents(db) == before, "rank changed database bytes"
    log = journal.read_text()
    assert all(token not in log for token in tokens.values()) and "urn:A" not in log
    assert any(json.loads(line)["reason"] == "rank_read_required" for line in log.splitlines())

    tls = verify_https(db, directory, expected, report, config) if sys.platform.startswith("linux") else None
    run("dataset-update", db, "-", data="INSERT DATA { <urn:A> <urn:p> <urn:new> . }")
    with serving(cli, db, False, **config) as url:
        read = Client(url, token=tokens["read"])
        expect_error(lambda: request(read, version=expected["version"]), 409, "stale_dataset")
        updated = request(read)
        assert updated.version != expected["version"] and updated.discovered_nodes == 4
        expect_error(lambda: request(read, graph="urn:missing"), 404, "graph_not_found")
    if tls is not None:
        from triplebit_http.transport_tls import local_tls_context
        cert, key = tls
        before = contents(db)
        with serving(cli, db, False, **config,
                     tls_context=local_tls_context(cert, key, authenticated=True)) as url:
            read = Client("https://" + urlsplit(url).netloc, token=tokens["read"], tls=True, ca_file=cert)
            expect_error(lambda: request(read, version=expected["version"]), 409, "stale_dataset")
            assert request(read) == updated
        assert contents(db) == before
    print("Authenticated local personalized rank: exact native scope/scores, authorization, caps, stale, busy, cancel, timeout and immutable reads verified")
