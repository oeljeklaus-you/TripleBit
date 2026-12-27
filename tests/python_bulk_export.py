"""Verified Python export: fake transport refusal matrix plus exact installed real fixture."""
import argparse
import errno
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import socket
import ssl
import subprocess
import sys
import tempfile
from threading import Event, Thread
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
TOKEN = "A" * 43
PIN = "765-32"
SMALL = '?s\t?v\n<urn:a>\t"北京"@zh\n<urn:b>\t\n'.encode()


def response(body=SMALL, status=200, extra=(), remove=(), length=None, digest=None):
    fields = [("Connection", "close"), ("X-TripleBit-API-Version", "1"),
              ("Content-Length", str(len(body) if length is None else length)),
              ("Content-Type", "text/tab-separated-values; charset=utf-8" if status == 200 else "application/json"),
              ("Cache-Control", "no-store")]
    if status == 200:
        fields.extend([("X-TripleBit-Dataset-Version", PIN),
                       ("X-TripleBit-Result-SHA256", digest or sha256(body).hexdigest())])
    fields = [(k, v) for k, v in fields if k not in remove] + list(extra)
    return (f"HTTP/1.0 {status} fixture\r\n" + "".join(f"{k}: {v}\r\n" for k, v in fields)
            + "\r\n").encode() + body


@contextmanager
def peer(payload, *, trickle=False, tls=None):
    """One accepted request only; checked request bytes retained in memory."""
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    listener.settimeout(5)
    stop = Event()
    requests, errors = [], []

    def run():
        try:
            conn, _ = listener.accept()
            with conn:
                if tls is not None:
                    conn = tls.wrap_socket(conn, server_side=True)
                with conn:
                    conn.settimeout(5)
                    data = bytearray()
                    while b"\r\n\r\n" not in data:
                        piece = conn.recv(4096)
                        if not piece:
                            return
                        data.extend(piece)
                    header, body = bytes(data).split(b"\r\n\r\n", 1)
                    count = int(next(line.split(b":", 1)[1] for line in header.split(b"\r\n")
                                     if line.lower().startswith(b"content-length:")))
                    while len(body) < count:
                        piece = conn.recv(count - len(body))
                        if not piece:
                            return
                        body += piece
                    requests.append((header, body))
                    if trickle:
                        prefix, rest = (payload.split(b"\r\n\r\n", 1) if trickle == "body" else (b"", payload))
                        if prefix:
                            conn.sendall(prefix + b"\r\n\r\n")
                        for b in rest:
                            if stop.is_set():
                                break
                            conn.sendall(bytes([b]))
                            stop.wait(0.03)
                    else:
                        conn.sendall(payload)
        except (BrokenPipeError, ConnectionResetError, ssl.SSLError):
            # Expected legal refusal/disconnect controls.
            pass
        except Exception as exc:
            errors.append(type(exc).__name__)

    worker = Thread(target=run)
    worker.start()
    try:
        yield listener.getsockname()[1], requests
    finally:
        stop.set()
        worker.join(6)
        listener.close()
        assert not worker.is_alive() and not errors, errors


class Fake(unittest.TestCase):
    def setUp(self):
        from triplebit_http import Client, ServiceError
        from triplebit_http import verified_bulk_export as bulk
        self.Client, self.ServiceError, self.bulk = Client, ServiceError, bulk
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.patch = patch.object(tempfile, "tempdir", self.temp.name)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def client(self, port, timeout=5, **kw):
        return self.Client("http://127.0.0.1:" + str(port), token=TOKEN, timeout=timeout, **kw)

    def assert_clean(self):
        self.assertEqual(list(Path(self.temp.name).iterdir()), [])

    def reject(self, payload, code, **options):
        with peer(payload, **options) as (port, requests):
            with self.assertRaises(self.ServiceError) as ex:
                self.client(port, timeout=.2 if options.get("trickle") else 5).export_default_query_tsv(
                    "SELECT ?s ?v {}", version=PIN)
            self.assertEqual(ex.exception.code, code)
            self.assertNotIn(TOKEN, str(ex.exception))
            self.assertLessEqual(len(requests), 1)
        self.assert_clean()

    def test_valid_read_only_one_shot(self):
        with peer(response()) as (port, requests):
            with self.client(port).export_named_query_tsv(
                    "urn:r:%2F+&name#北京", "SELECT ?s ?v {}", version=PIN, query_id="pinned") as result:
                self.assertEqual((result.dataset_version, result.byte_count, result.sha256),
                                 (PIN, len(SMALL), sha256(SMALL).hexdigest()))
                stream = result.open_stream()
                self.assertFalse(stream.writable())
                with self.assertRaises(OSError):
                    os.write(stream.fileno(), b"x")
                self.assertEqual(stream.read(), SMALL)
                with self.assertRaises(ValueError):
                    result.open_stream()
                self.assert_clean()
            self.assertTrue(stream.closed)
            result.close()
            self.assertEqual(len(requests), 1)
            header, body = requests[0]
            self.assertIn(b"POST /v1/export-query?graph=urn%3Ar%3A%252F%2B%26name%23%E5%8C%97%E4%BA%AC ", header)
            self.assertIn(b"X-TripleBit-Query-ID: pinned", header)
            self.assertEqual(body, b"SELECT ?s ?v {}")
        self.assert_clean()

    def test_header_and_transport_refusals(self):
        cases = [
            (response(extra=[("Content-Length", str(len(SMALL)))]), "response_format"),
            (response(extra=[("X-TripleBit-API-Version", "1")]), "response_format"),
            (response(remove=["X-TripleBit-API-Version"], extra=[("X-TripleBit-API-Version", "2")]), "version_mismatch"),
            (response(remove=["X-TripleBit-Dataset-Version"], extra=[("X-TripleBit-Dataset-Version", "1-1")]), "version_mismatch"),
            (response(extra=[("Transfer-Encoding", "chunked")]), "response_format"),
            (response(extra=[("Content-Encoding", "gzip")]), "response_format"),
            (response(extra=[("Location", "http://elsewhere")]), "response_format"),
            (response(extra=[("Content-Range", "bytes 0-1/2")]), "response_format"),
            (response(status=302), "redirect_refused"),
            (response(length=67108865), "response_too_large"),
            (response(length=len(SMALL)+1), "response_format"),
            (response() + b"x", "response_format"),
            (response(digest="0"*64), "digest_mismatch"),
            (response(SMALL[:-1]), "response_format"),
            (response(b"?v\n\xff\n"), "response_format"),
            (response(b"?s\t?v\n<urn:a>\n"), "response_format"),
            (response(b"?v\t?v\n1\t2\n"), "response_format"),
            (response(b"?v\n1\0\n"), "response_format"),
        ]
        for payload, code in cases:
            with self.subTest(code=code):
                self.reject(payload, code)
        self.reject(response(), "timeout", trickle=True)
        self.reject(response(), "timeout", trickle="body")

    def test_known_error_and_sanitization(self):
        for status, code in ((409, "stale_dataset"), (403, "forbidden"), (413, "result_too_large"),
                             (507, "export_storage"), (503, "busy")):
            payload = json.dumps({"code": code, "message": TOKEN}).encode()
            self.reject(response(payload, status, extra=[("Retry-After", "1")] if code == "busy" else []), code)
        self.reject(response(b'{"code":"stale_dataset","code":"stale_dataset","message":"x"}', 409),
                    "response_format")

    def test_spool_failures_and_interrupt(self):
        with patch.object(self.bulk.tempfile, "mkdtemp", side_effect=PermissionError(TOKEN)):
            self.reject(response(), "export_storage")
        with patch.object(self.bulk._TSV, "feed", side_effect=KeyboardInterrupt):
            with peer(response()) as (port, _):
                with self.assertRaises(KeyboardInterrupt):
                    self.client(port).export_default_query_tsv("SELECT ?v {}", version=PIN)
        self.assert_clean()
        original = self.bulk._PrivateSpool.__enter__
        class Full:
            def __init__(self, output):
                self.output = output
            def write(self, data):
                raise OSError(errno.ENOSPC, TOKEN)
            def close(self):
                self.output.close()
        def enter(spool):
            answer = original(spool)
            spool.output = Full(spool.output)
            return answer
        with patch.object(self.bulk._PrivateSpool, "__enter__", enter):
            self.reject(response(), "export_storage")

    @unittest.skipUnless(sys.platform.startswith("linux"), "local TLS test requires Linux/OpenSSL")
    def test_tls_wrong_identity(self):
        root = Path(self.temp.name)
        cert, key = root / "wrong.crt", root / "wrong.key"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                        "-keyout", str(key), "-out", str(cert), "-days", "1",
                        "-subj", "/CN=127.0.0.2", "-addext", "subjectAltName=IP:127.0.0.2"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, timeout=20)
        key.chmod(0o600)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(cert, key)
        with peer(response(), tls=ctx) as (port, requests):
            c = self.Client(f"https://127.0.0.1:{port}", token=TOKEN, tls=True, ca_file=cert)
            with self.assertRaises(self.ServiceError) as ex:
                c.export_default_query_tsv("SELECT ?v {}", version=PIN)
            self.assertEqual(ex.exception.code, "transport_error")
            self.assertFalse(requests)
        cert.unlink()
        key.unlink()
        self.assert_clean()

    def test_invalid_local_inputs(self):
        c = self.client(12345)
        for method, args, kwargs in (
            (c.export_default_query_tsv, ("SELECT ?v {}",), {"version": "latest"}),
            (c.export_default_query_tsv, ("\ud800",), {"version": PIN}),
            (c.export_default_query_tsv, ("x"*65537,), {"version": PIN}),
            (c.export_default_query_tsv, ("SELECT ?v {}",), {"version": PIN, "query_id": "bad\n"}),
            (c.export_named_query_tsv, ("urn:bad<", "SELECT ?v {}"), {"version": PIN}),
            (c.export_named_query_tsv, (None, "SELECT ?v {}"), {"version": PIN}),
        ):
            with self.assertRaises(ValueError):
                method(*args, **kwargs)
        c.endpoint = "http://127.0.0.1:12346/v1/sparql"
        with self.assertRaises(ValueError):
            c.export_default_query_tsv("SELECT ?v {}", version=PIN)
        with self.assertRaises(ValueError):
            self.Client("http://127.0.0.1:12345").export_default_query_tsv("SELECT ?v {}", version=PIN)

    def test_utf8_across_chunk_boundary(self):
        # Feed deliberately split UTF-8 and row/header boundaries.
        v = self.bulk._TSV()
        for b in SMALL:
            v.feed(bytes([b]))
        v.feed(b"", final=True)


def real(binary, installed):
    # Import installed package before test helper can add the repo to sys.path.
    import triplebit_http
    from triplebit_http import Client, ServiceError
    from triplebit_http.auth import AuthPolicy, Credential
    from triplebit_http.transport_tls import local_tls_context
    if installed:
        assert not Path(triplebit_http.__file__).resolve().is_relative_to(ROOT / "python"), triplebit_http.__file__
    from bulk_tsv_export import (build_fixture, call, version, service, ordinary_read, soon, quiet,
                                 IRI, ROWS, LITERAL, file_digest, request_active, cancel)
    from http_tls import generate_certificate
    if installed:
        assert all(not Path(m.__file__).resolve().is_relative_to(ROOT / "python")
                   for n, m in sys.modules.items() if n.startswith("triplebit_http") and getattr(m, "__file__", None))
    from secrets import token_urlsafe
    from urllib.error import HTTPError
    binary = Path(binary).resolve()
    query = b"SELECT ?value { ?subject <urn:p1> ?mid . ?mid <urn:p2> ?hub . ?hub <urn:payload> ?value }"
    with tempfile.TemporaryDirectory(prefix="tb-python-bulk-") as temp:
        root = Path(temp)
        db = build_fixture(binary, root)
        pin = version(binary, db)
        head = (db / "HEAD").read_bytes()
        record = LITERAL + b"\n"
        rows = ROWS * 2
        expected_bytes = len(b"?value\n") + len(record)*rows
        digest = sha256(b"?value\n")
        for _ in range(rows):
            digest.update(record)
        expected_sha = digest.hexdigest()
        assert 16*1024**2 < expected_bytes < 40*1024**2
        native = root / "native.tsv"
        with native.open("wb") as output:
            call(binary, "dataset-bulk-tsv-query", db, "-", "--graph", "<"+IRI+">",
                 "--expect-version", pin, "--graph-memory-mib", "4", "--timeout-ms", "30000",
                 data=query, output=output)
        assert native.stat().st_size == expected_bytes and file_digest(native) == expected_sha
        read_token, write_token, operator_token = (token_urlsafe(32) for _ in range(3))
        policy = AuthPolicy(1, ((sha256(read_token.encode()).digest(), Credential("read")),
                                (sha256(write_token.encode()).digest(), Credential("write")),
                                (sha256(operator_token.encode()).digest(), Credential("operator"))))
        with service(binary, db, policy, dataset_bulk_export_mib=64) as (endpoint, url):
            try:
                with ordinary_read(url, read_token, query, selected_report=True):
                    raise AssertionError("ordinary result exceeded existing cap")
            except HTTPError as refused:
                with refused:
                    assert refused.code == 413 and json.load(refused)["code"] == "result_too_large"
            soon(lambda: quiet(endpoint))
            client = Client(url, token=read_token)
            with client.export_named_query_tsv(IRI, query.decode(), version=pin) as result:
                assert (result.byte_count, result.sha256, result.dataset_version) == (expected_bytes, expected_sha, pin)
                stream = result.open_stream()
                assert stream.readline() == b"?value\n"
                count = 0
                for line in stream:
                    assert line == record
                    count += 1
                assert count == rows
            assert stream.closed
            soon(lambda: quiet(endpoint))
            for c, fn, status, code in (
                (client, lambda c: c.export_named_query_tsv(IRI, query.decode(), version="0-0"), 409, "stale_dataset"),
                (Client(url, token=write_token), lambda c: c.export_default_query_tsv("SELECT ?v {}", version=pin), 403, "forbidden"),
            ):
                try:
                    with fn(c):
                        raise AssertionError("unexpected bulk success")
                except ServiceError as error:
                    assert (error.status, error.code) == (status, code), (error.status, error.code)
                soon(lambda: quiet(endpoint))
        # Real exact default/named tiny fixture in the same test, including TLS.
        small_db = root / "small-db"
        call(binary, "dataset-create", small_db)
        call(binary, "dataset-update", small_db, "-", data=b'INSERT DATA { <urn:a> <urn:p> "default" . GRAPH <urn:g> { <urn:a> <urn:p> "named" . } }')
        small_pin = version(binary, small_db)
        small_head = (small_db / "HEAD").read_bytes()
        use_tls = sys.platform.startswith("linux")
        cert, key = generate_certificate(root, "local") if use_tls else (None, None)
        for tls in (False, True) if use_tls else (False,):
            ctx = local_tls_context(cert, key, authenticated=True) if tls else None
            with service(binary, small_db, policy, dataset_bulk_export_mib=64, tls_context=ctx) as (endpoint, url):
                c = Client(url, token=read_token, tls=tls, ca_file=str(cert) if tls else None)
                for named, expected in ((False, b'?v\n"default"\n'), (True, b'?v\n"named"\n')):
                    result = (c.export_named_query_tsv("urn:g", "SELECT ?v { <urn:a> <urn:p> ?v }", version=small_pin)
                              if named else c.export_default_query_tsv("SELECT ?v { <urn:a> <urn:p> ?v }", version=small_pin))
                    with result:
                        assert result.open_stream().read() == expected
                    soon(lambda: quiet(endpoint))
                if tls:
                    try:
                        Client(url, token=read_token, tls=True).export_default_query_tsv("SELECT ?v {}", version=small_pin)
                        raise AssertionError("untrusted CA unexpectedly accepted")
                    except ServiceError as error:
                        assert error.code == "transport_error"
        # Deterministically hold a native child after partial output; this
        # is a fault-control wrapper, not a substitute for the real large
        # result above. User-side timeout disconnect and explicit operator
        # cancellation must both reap the child and return the export slot.
        marker = root / "started-child"
        wrapper = root / "hold-child"
        wrapper.write_text("#!" + sys.executable + "\n" + f"""
import os, sys, signal, time
if len(sys.argv) > 3 and sys.argv[1] == 'dataset-bulk-tsv-query':
    sys.stdin.buffer.read()
    sys.stdout.buffer.write(b'?v\\n"partial"\\n'); sys.stdout.buffer.flush()
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    with open({str(marker)!r}, "w") as f: f.write(str(os.getpid()))
    time.sleep(30)
    sys.exit(1)
os.execv({str(binary)!r}, [{str(binary)!r}, *sys.argv[1:]])
""")
        wrapper.chmod(0o700)
        with service(wrapper, small_db, policy, dataset_bulk_export_mib=64, timeout_ms=20000) as (endpoint, url):
            for identifier, explicit in (("python-cancel", True), ("python-disconnect", False)):
                failures = []
                def run():
                    try:
                        with Client(url, token=read_token, timeout=12 if explicit else 6).export_default_query_tsv(
                                "SELECT ?v {}", version=small_pin, query_id=identifier):
                            failures.append("false success")
                    except ServiceError as error:
                        failures.append((error.status, error.code))
                thread = Thread(target=run)
                thread.start()
                try:
                    soon(lambda: marker.exists() and request_active(endpoint, identifier), 4)
                    if explicit:
                        cancel(url, operator_token, identifier)
                    thread.join(15)
                    assert not thread.is_alive()
                    assert failures == ([(409, "query_cancelled")] if explicit else [(0, "timeout")]), failures
                    soon(lambda: quiet(endpoint), 5)
                    pid = int(marker.read_text())
                    try:
                        os.kill(pid, 0)
                    except ProcessLookupError:
                        pass
                    else:
                        raise AssertionError("bulk child was not reaped")
                finally:
                    thread.join(15)
                marker.unlink()
        assert (db / "HEAD").read_bytes() == head and version(binary, db) == pin
        assert (small_db / "HEAD").read_bytes() == small_head and version(binary, small_db) == small_pin
        print(f"Real Python verified bulk exact rows={rows}, bytes={expected_bytes}, sha256={expected_sha}; ordinary413 and pinned HEAD unchanged")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--binary")
    parser.add_argument("--installed", action="store_true")
    args = parser.parse_args()
    if not args.installed:
        sys.path.insert(0, str(ROOT / "python"))
    else:
        import triplebit_http
        assert not Path(triplebit_http.__file__).resolve().is_relative_to(ROOT / "python")
        sys.path.insert(0, str(ROOT / "tests"))
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Fake)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        sys.exit(1)
    if args.binary:
        real(args.binary, args.installed)
