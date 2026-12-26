"""Deterministic native operator admission and terminal-send lifecycle test."""
import hashlib
import json
from pathlib import Path
import secrets
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from threading import Event
from unittest.mock import patch
from urllib.parse import urlencode, urlsplit

from http_service import serving


def check(binary, root):
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.server import Endpoint, Handler

    root.mkdir()
    db = root / "db"
    subprocess.run([binary, "dataset-create", db], check=True)
    version = lambda: json.loads(subprocess.check_output([binary, "dataset-list", db, "--json"]))["version"]
    stale = version()
    subprocess.run([binary, "dataset-update", db, "-"], input=b"INSERT DATA { <urn:s> <urn:p> <urn:o> }", check=True)
    pin = version()
    frozen = {p.name: p.read_bytes() for p in db.iterdir() if p.is_file()}
    tokens = {role: secrets.token_urlsafe(32) for role in ("operator", "read")}
    cfg = root / "auth.json"
    cfg.write_text(json.dumps({"version": 1, "tokens": [
        {"role": role, "sha256": hashlib.sha256(token.encode()).hexdigest()} for role, token in tokens.items()]}))
    cfg.chmod(0o600)

    info = "/v1/maintenance/info?"
    verify = "/v1/maintenance/verify?"
    def path(route, version):
        fields = {"version": version}
        if route == info:
            fields["graph"] = "DEFAULT"
        return route + urlencode(fields)

    def request(url, target, ident, role="operator"):
        c = HTTPConnection("127.0.0.1", urlsplit(url).port, timeout=12)
        try:
            c.request("GET", target, headers={"Authorization": "Bearer " + tokens[role],
                      "X-TripleBit-Query-ID": ident})
            res = c.getresponse()
            assert res.getheader("Cache-Control") == "no-store"
            assert res.getheader("X-TripleBit-API-Version") == "1"
            return res.status, res.getheader("Retry-After"), json.loads(res.read())
        finally:
            c.close()

    def expected(route):
        if route == info:
            return {"scope": "single_graph", "graph": None, "version": pin, "triples": 1, "wal_segments": 1}
        return {"status": "verified", "scope": "dataset", "version": pin, "graphs": 1}

    routes = [(info, info)]
    opts = dict(dataset=True, auth_policy=AuthPolicy.load(cfg), workers=1, queue_size=0)
    if sys.platform.startswith("linux"):
        # Full verification is intentionally Linux-only; real graph info is
        # still exercised on Darwin. Cross-route probes share the same lease.
        opts["dataset_verify_address_space_mib"] = 256
        routes.extend(((verify, info), (info, verify), (verify, verify)))

    for first_route, second_route in routes:
        for first_status, first_version in ((200, pin), (409, stale)):
            native_entered, permit_native = Event(), Event()
            send_entered, permit_send = Event(), Event()

            class PausedExecution(Endpoint):
                def _managed_read(self, command, args, started, body=None, query_id=None, **kw):
                    if query_id == "first":
                        native_entered.set()
                        assert permit_native.wait(8), "first execution gate did not open"
                    return super()._managed_read(command, args, started, body, query_id, **kw)

            original_reply = Handler.reply
            def pause_reply(handler, status, *args, **kw):
                if handler.headers.get("X-TripleBit-Query-ID") == "first":
                    assert status == first_status
                    send_entered.set()
                    assert permit_send.wait(8), "first terminal send gate did not open"
                return original_reply(handler, status, *args, **kw)

            with patch.object(Handler, "reply", pause_reply), serving(
                    binary, db, False, endpoint=PausedExecution, **opts) as url:
                with ThreadPoolExecutor(max_workers=1) as calls:
                    first = calls.submit(request, url, path(first_route, first_version), "first")
                    try:
                        assert native_entered.wait(8)
                        busy = request(url, path(second_route, pin), "busy-probe")
                        assert busy[:2] == (503, "1") and busy[2]["code"] == "busy", busy
                        permit_native.set()
                        assert send_entered.wait(8) and not first.done()
                        # First actual native command has returned (or raised a
                        # typed refusal). Its HTTP terminal response has not
                        # yet started. The queue0 execution slot must be free.
                        second = request(url, path(second_route, pin), "next")
                        assert second == (200, None, expected(second_route)), second
                    finally:
                        permit_native.set()
                        permit_send.set()
                    actual = first.result(timeout=12)
                    if first_status == 200:
                        assert actual == (200, None, expected(first_route)), actual
                    else:
                        assert actual[:2] == (409, None) and actual[2]["code"] == "stale_dataset", actual
                denied = request(url, path(second_route, pin), "denied", role="read")
                assert denied[:2] == (403, None) and denied[2]["code"] == "forbidden", denied
            assert {p.name: p.read_bytes() for p in db.iterdir() if p.is_file()} == frozen
    print("Operator read leases: active queue0 refusal, post-native paused success/error send, exact receipts and unchanged catalog")
