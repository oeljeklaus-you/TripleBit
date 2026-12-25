"""Bounded staged transaction state machine and real loopback native commits."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
import select
from pathlib import Path
from secrets import token_urlsafe
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event, Lock
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from urllib.parse import urlencode, urlsplit
from http.client import HTTPConnection, RemoteDisconnected
from unittest.mock import patch

from http_service import serving


def registry_checks():
    from triplebit_http import staged_transactions as stage

    def error(call, status, code):
        try:
            call()
        except stage.SessionError as exc:
            assert (exc.status, exc.code) == (status, code), (exc.status, exc.code)
        else:
            raise AssertionError("missing registry rejection")

    for invalid in ("0-0", "01-2", "1-02", "18446744073709551616-1", "1-1\n", 1):
        assert not stage.valid_version(invalid)
    assert stage.valid_version("0-1") and stage.valid_version("18446744073709551615-0")
    for bad in (b'{"request_id":"a","request_id":"b","expected_version":"1-2"}',
                b'{"request_id":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","expected_version":"0-0"}'):
        error(lambda: stage.parse_json(bad, "begin"), 400, "transaction_parameters")
    error(lambda: stage.parse_json(b'{"operations":true,"script_sha256":"' + b"a"*64 + b'"}',
                                  "commit"), 400, "transaction_parameters")
    now = [10.0]
    registry = stage.Registry(clock=lambda: now[0])
    key = "a"*32
    created, session = registry.begin("one", key, "1-2")
    token = session["token"]
    assert created and registry.begin("one", key, "1-2")[1]["token"] == token
    error(lambda: registry.begin("one", key, "2-3"), 409, "transaction_conflict")
    error(lambda: registry.inspect("two", key, token), 404, "not_found")
    error(lambda: registry.inspect("one", key, "x"*43), 404, "not_found")
    error(lambda: registry.append("one", key, token, 1, b"abc"), 409, "transaction_conflict")
    error(lambda: registry.append("one", key, token, 0, b"\xff"), 400, "encoding")
    payload = b"INSERT DATA {};"
    assert registry.append("one", key, token, 0, payload)["bytes"] == len(payload)
    assert registry.append("one", key, token, 0, payload)["bytes"] == len(payload)
    error(lambda: registry.append("one", key, token, 0, b"other"), 409, "transaction_conflict")
    error(lambda: registry.lease("one", key, token, 1, "0"*64), 409, "transaction_manifest")
    digest = sha256(payload).hexdigest()
    lease = registry.lease("one", key, token, 1, digest)
    assert lease.frame()[-len(payload):] == payload
    error(lambda: registry.append("one", key, token, 1, b"other"), 409, "transaction_conflict")
    error(lambda: registry.lease("one", key, token, 1, digest), 503, "busy")
    error(lambda: registry.rollback("one", key, token), 409, "transaction_conflict")
    registry.release(lease)  # no submit: safe rollback after admission refusal
    registry.rollback("one", key, token)
    error(lambda: registry.inspect("one", key, token), 404, "not_found")
    _, session = registry.begin("one", key, "1-2")
    token = session["token"]
    registry.append("one", key, token, 0, payload)
    resumed = registry.lease("one", key, token, 1, digest)
    assert (resumed.request_id, resumed.digest, resumed.script) == (lease.request_id, lease.digest, lease.script)
    assert registry.submitted(resumed) is False
    registry.release(resumed)
    error(lambda: registry.rollback("one", key, token), 409, "transaction_conflict")
    replay = registry.lease("one", key, token, 1, digest)
    assert registry.submitted(replay) is True
    # Expired in-flight work is never evicted or replaced.
    now[0] += stage.TTL_SECONDS
    error(lambda: registry.inspect("one", key, token), 404, "not_found")
    error(lambda: registry.begin("one", key, "1-2"), 409, "transaction_conflict")
    registry.release(replay)
    _, fresh = registry.begin("one", key, "1-2")
    assert fresh["token"] != token
    registry.rollback("one", key, fresh["token"])

    # Exact per-owner and global registry caps. No lifetime extension on retry.
    for owner in range(8):
        for index in range(8):
            registry.begin(f"owner{owner}", f"{index:032x}", "1-2")
        error(lambda: registry.begin(f"owner{owner}", "f"*32, "1-2"), 503, "transaction_capacity")
    error(lambda: registry.begin("owner0", "f"*32, "1-2"), 503, "transaction_capacity")
    error(lambda: registry.begin("other", key, "1-2"), 503, "transaction_capacity")
    now[0] += stage.TTL_SECONDS
    assert registry.begin("other", key, "1-2")[0]

    registry = stage.Registry()
    chunk = b"x"*stage.MAX_CHUNK_BYTES
    for index in range(8):
        ident = f"{index:032x}"
        _, session = registry.begin("one", ident, "1-2")
        token = session["token"]
        for seq in range(stage.MAX_SCRIPT_BYTES // len(chunk)):
            registry.append("one", ident, token, seq, chunk)
        error(lambda: registry.append("one", ident, token, 16, b"x"), 413, "transaction_capacity")
    _, session = registry.begin("two", key, "1-2")
    error(lambda: registry.append("two", key, session["token"], 0, b"x"), 413, "transaction_capacity")
    registry = stage.Registry()
    _, session = registry.begin("one", key, "1-2")
    token = session["token"]
    for seq in range(stage.MAX_CHUNKS):
        registry.append("one", key, token, seq, b"x")
    error(lambda: registry.append("one", key, token, stage.MAX_CHUNKS, b"x"), 413, "transaction_capacity")
    print("Staged registry: exact bytes, identity, manifest, lease, expiry, rollback, all quotas passed")


def staged_transactions_http(binary, directory):
    from triplebit_http.auth import AuthPolicy, Credential
    from triplebit_http.server import Endpoint, Handler, Problem
    from triplebit_http import staged_transactions as stage

    db = directory / "staged-transaction-db"
    subprocess.run([binary, "dataset-create", db], check=True, timeout=15)
    a, b, read = token_urlsafe(32), token_urlsafe(32), token_urlsafe(32)
    policy = AuthPolicy(2, tuple((sha256(token.encode()).digest(), Credential(role, principal))
                               for token, role, principal in ((a, "write", "alpha"), (b, "write", "beta"),
                                                              (read, "read", "reader"))))
    options = dict(dataset=True, dataset_coordinate_writes=True, dataset_write_receipts=True,
                   auth_policy=policy, dataset_staged_transactions=True, workers=2, queue_size=2, timeout_ms=5000)
    head = db / "HEAD"
    lifecycle_endpoint = None

    def usage():
        return json.loads(subprocess.check_output([binary, "dataset-write-receipts", db], timeout=15))

    def call(url, method, path, data=None, auth=a, token=None, media=None, extra=None, expected=200,
             *, delivered=None, retry_after=None):
        headers = {"Authorization": "Bearer " + auth}
        if token is not None:
            headers[stage.TOKEN_HEADER] = token
        if media:
            headers["Content-Type"] = media
        if extra:
            headers.update(extra)

        def decode(response):
            assert response.status == expected, (response.status, expected, path, response.read())
            assert response.headers.get("Cache-Control") == "no-store"
            if retry_after is not None:
                assert response.headers.get_all("Retry-After") == [retry_after]
            raw = response.read()
            if expected == 204:
                assert not raw
                return None
            return json.loads(raw)

        # Only the queue=0 mixed partial-body fixture uses this barrier.
        # It associates the actual client connection's address with the
        # server handler completion, rather than guessing from elapsed time
        # or retrying a request whose admission was refused.
        if lifecycle_endpoint is not None:
            connection = HTTPConnection("127.0.0.1", urlsplit(url).port, timeout=15)
            try:
                connection.connect()
                completed = lifecycle_endpoint.watch(connection.sock.getsockname())
                connection.request(method, path, body=data, headers=headers)
                with connection.getresponse() as response:
                    result = decode(response)
                if delivered is not None:
                    delivered.set()
            finally:
                connection.close()
            assert completed.wait(5), "exact HTTP handler did not complete"
            return result
        try:
            response = urlopen(Request(url + path, data=data, headers=headers, method=method), timeout=15)
        except HTTPError as exc:
            response = exc
        with response:
            return decode(response)

    def raw_request(url, method, path, headers, expected):
        # Deliberately malformed headers; no body is sent for rejected requests.
        connection = HTTPConnection("127.0.0.1", urlsplit(url).port, timeout=5)
        try:
            connection.putrequest(method, path)
            connection.putheader("Authorization", "Bearer " + a)
            for key, value in headers:
                connection.putheader(key, value)
            connection.endheaders()
            with connection.getresponse() as response:
                assert response.status == expected, response.status
                assert response.getheader("Cache-Control") == "no-store"
                response.read()
        finally:
            connection.close()

    def begin(url, ident, version, auth=a, expected=201):
        return call(url, "POST", stage.ROUTE,
                    json.dumps({"request_id": ident, "expected_version": version}).encode(),
                    auth, media="application/json", expected=expected)

    def item(ident, action=""):
        return stage.ROUTE + "/" + ident + ("/" + action if action else "")

    def append(url, ident, token, seq, chunk, auth=a, expected=200, *, retry_after=None):
        return call(url, "POST", item(ident, "operations"), chunk, auth, token,
                    "application/sparql-update", {stage.SEQUENCE_HEADER: str(seq)}, expected,
                    retry_after=retry_after)

    def commit(url, ident, token, chunks, auth=a, expected=204):
        return call(url, "POST", item(ident, "commit"),
                    json.dumps({"operations": len(chunks), "script_sha256": sha256(b"".join(chunks)).hexdigest()}).encode(),
                    auth, token, "application/json", expected=expected)

    def ask(url, query, auth=a, *, delivered=None):
        result = call(url, "GET", "/v1/sparql?" + urlencode({"query": query}), auth=auth, delivered=delivered)
        return result["boolean"]

    # Feature off and startup incompatibilities fail closed.
    with serving(binary, db, True, **{**options, "dataset_staged_transactions": False}) as url:
        call(url, "POST", stage.ROUTE, b"{}", media="application/json", expected=404)
    for bad in ({"auth_policy": None}, {"auth_policy": AuthPolicy(1, policy.credentials)},
                {"dataset_write_receipts": False}, {"dataset_coordinate_writes": False},
                {"service_base": "http://example.invalid/"}):
        try:
            Endpoint(binary, db, updates=True, **{**options, **bad})
        except ValueError:
            pass
        else:
            raise AssertionError("invalid staged transaction mode was accepted")

    # A single native/query slot must remain available while an authenticated
    # staged BEGIN or APPEND is still receiving its bounded request body.
    # Observe the real read_body entry/exit, not a guessed timing race.
    class LifecycleEndpoint(Endpoint):
        def __init__(self, *args, **kwargs):
            self._completion_lock = Lock()
            self._completion_events = {}
            super().__init__(*args, **kwargs)
            nonlocal lifecycle_endpoint
            lifecycle_endpoint = self

        def watch(self, address):
            # Register before sending any request bytes. A connection with
            # no headers cannot complete a normal HTTP handler first.
            with self._completion_lock:
                assert address not in self._completion_events
                event = Event()
                self._completion_events[address] = event
                return event

        def _handle_connection(self, request, address):
            try:
                return super()._handle_connection(request, address)
            finally:
                # The original hook has already completed request shutdown
                # and released the connection slot. Handler finally blocks,
                # including general admission release, have also run.
                with self._completion_lock:
                    event = self._completion_events.pop(address, None)
                if event is not None:
                    event.set()

    with serving(binary, db, True, LifecycleEndpoint,
                 **{**options, "workers": 1, "queue_size": 0, "timeout_ms": 1500}) as url:
        version = usage()["version"]
        original_read = Handler.read_body

        def partial(path, payload, media, extra, independent):
            entered, finished = Event(), Event()

            def observe(handler, *args, **kwargs):
                if handler.headers.get("X-Test-Partial-Body") != "yes":
                    return original_read(handler, *args, **kwargs)
                entered.set()
                try:
                    return original_read(handler, *args, **kwargs)
                finally:
                    finished.set()

            connection = HTTPConnection("127.0.0.1", urlsplit(url).port, timeout=5)
            try:
                connection.connect()
                completed = lifecycle_endpoint.watch(connection.sock.getsockname())
                with patch.object(Handler, "read_body", observe):
                    connection.putrequest("POST", path)
                    connection.putheader("Authorization", "Bearer " + a)
                    connection.putheader("Content-Type", media)
                    connection.putheader("Content-Length", str(len(payload)))
                    connection.putheader("X-Test-Partial-Body", "yes")
                    for key, value in extra.items():
                        connection.putheader(key, value)
                    connection.endheaders()
                    connection.send(payload[:1])
                    assert entered.wait(5), "staged body reader did not start"
                    assert ask(url, "ASK {}"), "independent query failed while body was incomplete"
                    independent()
                    assert not finished.is_set(), "independent work did not finish before staged body timeout"
                    with connection.getresponse() as response:
                        assert response.status == 504, response.status
                        assert response.getheader("Cache-Control") == "no-store"
                        assert json.loads(response.read())["code"] == "timeout"
                    assert finished.is_set()
            finally:
                connection.close()
            assert completed.wait(5), "partial-body handler did not complete"

        slow_begin_id = "c"*32
        other_id = "d"*32
        manifest = json.dumps({"request_id": slow_begin_id, "expected_version": version}).encode()

        def independent_begin():
            other = begin(url, other_id, version)["token"]
            call(url, "DELETE", item(other_id), token=other, expected=204)

        partial(stage.ROUTE, manifest, "application/json", {}, independent_begin)
        # A new 201, not duplicate 200, proves the incomplete begin did not
        # create a session. The admission slot is usable immediately.
        token = begin(url, slow_begin_id, version)["token"]
        update = b"INSERT DATA { <urn:partial> <urn:p> <urn:o> }"
        before = head.read_bytes()

        def independent_append():
            assert call(url, "GET", item(slow_begin_id), token=token)["operations"] == 0
            independent_begin()

        partial(item(slow_begin_id, "operations"), update, "application/sparql-update",
                {stage.TOKEN_HEADER: token, stage.SEQUENCE_HEADER: "0"}, independent_append)
        state = call(url, "GET", item(slow_begin_id), token=token)
        assert state["operations"] == state["bytes"] == 0 and not state["ever_submitted"]
        assert head.read_bytes() == before

        # A complete ASK response can become visible before its admitted
        # handler finishes. Reproduce that real boundary without changing
        # production admission or assuming the client can immediately win
        # the single slot. The precise completion barrier then makes the
        # subsequent positive assertion deterministic on all platforms.
        query = "ASK { <urn:partial> <urn:p> <urn:o> }"
        original_execute = Handler.sparql_execute
        sent, delivered, release = Event(), Event(), Event()

        def pause_after_send(handler, *args, **kwargs):
            status = original_execute(handler, *args, **kwargs)
            if handler.path == "/v1/sparql?" + urlencode({"query": query}):
                sent.set()
                assert release.wait(5), "test did not release completed ASK handler"
            return status

        with ThreadPoolExecutor(max_workers=1) as callers:
            with patch.object(Handler, "sparql_execute", pause_after_send):
                pending = callers.submit(ask, url, query, delivered=delivered)
                try:
                    assert sent.wait(5) and delivered.wait(5), "ASK reply was not consumed"
                    assert not pending.done(), "ASK handler unexpectedly completed before release"
                    refused = append(url, slow_begin_id, token, 0, update, expected=503, retry_after="1")
                    assert refused == {"code": "busy", "message": "service queue is full"}
                    untouched = call(url, "GET", item(slow_begin_id), token=token)
                    assert untouched["operations"] == untouched["bytes"] == 0
                    assert not untouched["ever_submitted"] and head.read_bytes() == before
                finally:
                    release.set()
                # call() has awaited this ASK connection's actual handler
                # completion before the future resolves.
                assert not pending.result(timeout=5)
        assert append(url, slow_begin_id, token, 0, update)["bytes"] == len(update)
        call(url, "DELETE", item(slow_begin_id), token=token, expected=204)
        assert ask(url, "ASK {}")
        with lifecycle_endpoint._completion_lock:
            assert not lifecycle_endpoint._completion_events
    lifecycle_endpoint = None
    print("Staged partial BEGIN/APPEND: independent progress, exact post-reply busy boundary and handler cleanup passed")

    ident = "1"*32
    original = usage()["version"]
    before_archive = directory / "staged-precommit-backup"
    after_archive = directory / "staged-postcommit-backup"
    subprocess.run([binary, "dataset-backup", db, before_archive], check=True, timeout=15)
    chunks = [b"INSERT DATA { <urn:a> <urn:p> <urn:o> };\n",
              b"INSERT DATA { GRAPH <urn:g> { <urn:b> <urn:p> <urn:o> } }"]
    held, release = Event(), Event()

    class HeldEndpoint(Endpoint):
        def execute(self, update, body, output, query_id=None, **kw):
            if kw.get("receipt_opcode") == b"T" and held.is_set() is False:
                held.set()
                assert release.wait(10)
            return super().execute(update, body, output, query_id, **kw)

    with serving(binary, db, True, HeldEndpoint, **options) as url:
        token = begin(url, ident, original)["token"]
        assert begin(url, ident, original, expected=200)["token"] == token
        call(url, "GET", item(ident), auth=b, token=token, expected=404)
        call(url, "GET", item(ident), token="x"*43, expected=404)
        call(url, "GET", item(ident), auth=read, token=token, expected=403)
        other = begin(url, ident, original, b)["token"]
        assert other != token
        call(url, "DELETE", item(ident), auth=b, token=other, expected=204)
        call(url, "GET", item(ident)+"?extra=1", token=token, expected=404)
        raw_request(url, "GET", item(ident), [(stage.TOKEN_HEADER, token), (stage.TOKEN_HEADER, token)], 404)
        raw_request(url, "DELETE", item(ident), [(stage.TOKEN_HEADER, token), ("Content-Length", "1")], 400)
        raw_request(url, "POST", item(ident, "operations"),
                    [(stage.TOKEN_HEADER, token), (stage.SEQUENCE_HEADER, "0"),
                     ("Content-Type", "application/sparql-update"), ("Content-Length", "0"),
                     ("Content-Length", "0")], 411)
        for header in ("Transfer-Encoding", "Content-Encoding", "Expect", "X-TripleBit-Write-Expect-Version"):
            raw_request(url, "POST", item(ident, "operations"),
                        [(stage.TOKEN_HEADER, token), (stage.SEQUENCE_HEADER, "0"),
                         ("Content-Type", "application/sparql-update"), (header, "invalid")], 400)
        raw_request(url, "PUT", item(ident), [(stage.TOKEN_HEADER, token)], 404)
        raw_request(url, "POST", item(ident, "operations"),
                    [(stage.TOKEN_HEADER, token), (stage.SEQUENCE_HEADER, "0"),
                     ("Content-Type", "application/sparql-update; charset=utf-8; charset=utf-8"),
                     ("Content-Length", "0")], 400)
        assert call(url, "GET", item(ident), token=token)["operations"] == 0
        call(url, "POST", "/v1/sparql", b"INSERT DATA { <urn:misdirected> <urn:p> <urn:o> }",
             token=token, media="application/sparql-update", extra={stage.SEQUENCE_HEADER: "0"}, expected=400)
        assert not ask(url, "ASK { <urn:misdirected> <urn:p> <urn:o> }")
        append(url, ident, token, 1, chunks[1], expected=409)
        first = append(url, ident, token, 0, chunks[0])
        assert append(url, ident, token, 0, chunks[0])["bytes"] == first["bytes"]
        append(url, ident, token, 0, b"other", expected=409)
        append(url, ident, token, 1, chunks[1])
        assert not ask(url, "ASK { <urn:a> <urn:p> <urn:o> }")
        before = head.read_bytes()
        commit(url, ident, token, [b"other"], expected=409)
        assert head.read_bytes() == before
        with ThreadPoolExecutor(max_workers=1) as executor:
            committing = executor.submit(commit, url, ident, token, chunks)
            try:
                assert held.wait(5)
                assert call(url, "GET", item(ident), token=token)["state"] == "committing"
                commit(url, ident, token, chunks, expected=503)
                call(url, "DELETE", item(ident), token=token, expected=409)
                assert head.read_bytes() == before
            finally:
                release.set()
            committing.result(timeout=15)
        assert ask(url, "ASK { <urn:a> <urn:p> <urn:o> }")
        assert ask(url, "ASK { GRAPH <urn:g> { <urn:b> <urn:p> <urn:o> } }")
        assert usage()["used"] == 1
        committed = head.read_bytes()
        commit(url, ident, token, chunks)  # no second receipt or HEAD change
        assert head.read_bytes() == committed and usage()["used"] == 1
        call(url, "DELETE", item(ident), token=token, expected=409)

    subprocess.run([binary, "dataset-backup", db, after_archive], check=True, timeout=15)
    # Restored catalogs are distinct identities. Only a retained matching
    # native receipt can prove replay, not a previous HTTP success.
    for archive, name, retained in ((before_archive, "staged-restore-before", False),
                                    (after_archive, "staged-restore-after", True)):
        restored = directory / name
        subprocess.run([binary, "dataset-restore", archive, restored], check=True, timeout=15)
        saved_head = (restored / "HEAD").read_bytes()
        with serving(binary, restored, True, **options) as url:
            replay_token = begin(url, ident, original)["token"]
            for index, chunk in enumerate(chunks):
                append(url, ident, replay_token, index, chunk)
            result = commit(url, ident, replay_token, chunks, expected=204 if retained else 409)
            if not retained:
                assert result["code"] == "stale_write_catalog"
            assert (restored / "HEAD").read_bytes() == saved_head
            assert ask(url, "ASK { <urn:a> <urn:p> <urn:o> }") == retained
        subprocess.run([binary, "dataset-verify", restored], check=True, timeout=15)

    # Restart restaging is deterministic for the owner, version, id and script.
    # Drop the response to an actual committed native T update, then restart.
    lost_id = "2"*32
    lost_version = usage()["version"]
    lost_chunks = [b"INSERT DATA { <urn:lost> <urn:p> <urn:o> }"]
    original_reply = Handler.reply

    def drop_reply(self, status, *args, **kwargs):
        if status == 204 and self.path == item(lost_id, "commit"):
            self.close_connection = True
            return
        return original_reply(self, status, *args, **kwargs)

    with serving(binary, db, True, **options) as url:
        token = begin(url, lost_id, lost_version)["token"]
        append(url, lost_id, token, 0, lost_chunks[0])
        with patch.object(Handler, "reply", drop_reply):
            try:
                commit(url, lost_id, token, lost_chunks)
            except RemoteDisconnected:
                pass
            else:
                raise AssertionError("commit reply was not lost")
        assert ask(url, "ASK { <urn:lost> <urn:p> <urn:o> }")
        lost_head = head.read_bytes()
        assert usage()["used"] == 2

    with serving(binary, db, True, **options) as url:
        call(url, "GET", item(lost_id), token=token, expected=404)
        new_token = begin(url, lost_id, lost_version)["token"]
        assert new_token != token
        append(url, lost_id, new_token, 0, lost_chunks[0])
        commit(url, lost_id, new_token, lost_chunks)
        assert head.read_bytes() == lost_head and usage()["used"] == 2

        invalid_id = "3"*32
        version = usage()["version"]
        invalid = [b"INSERT DATA { <urn:invalid> <urn:p> <urn:o> };\n", b"INSERT DATA {"]
        bad_token = begin(url, invalid_id, version)["token"]
        for i, chunk in enumerate(invalid):
            append(url, invalid_id, bad_token, i, chunk)
        before = head.read_bytes()
        result = commit(url, invalid_id, bad_token, invalid, expected=400)
        assert result["code"] == "invalid_sparql"
        assert head.read_bytes() == before and not ask(url, "ASK { <urn:invalid> <urn:p> <urn:o> }")
        call(url, "DELETE", item(invalid_id), token=bad_token, expected=409)

        stale_id = "4"*32
        stale_chunks = [b"INSERT DATA { <urn:stale> <urn:p> <urn:o> }"]
        stale_token = begin(url, stale_id, version)["token"]
        append(url, stale_id, stale_token, 0, stale_chunks[0])
        call(url, "POST", "/v1/sparql", b"INSERT DATA { <urn:external> <urn:p> <urn:o> }",
             media="application/sparql-update", expected=204)
        before = head.read_bytes()
        result = commit(url, stale_id, stale_token, stale_chunks, expected=409)
        assert result["code"] == "stale_write_catalog" and result["write_outcome"] == "not_committed"
        assert head.read_bytes() == before and not ask(url, "ASK { <urn:stale> <urn:p> <urn:o> }")

        # A direct write that deliberately occupies the derived native ID
        # must not be accepted as a digest-verified staged replay.
        collision_id = "5"*32
        version = usage()["version"]
        native_id = stage._framed_hash(b"TripleBit:staged-transaction-id:v1",
                                      b"alpha", collision_id.encode())[:32]
        call(url, "POST", "/v1/recorded-sparql", b"INSERT DATA { <urn:collision> <urn:p> <urn:o> }",
             media="application/sparql-update",
             extra={"X-TripleBit-Write-ID": native_id, "X-TripleBit-Write-Expect-Version": version}, expected=204)
        colliding = [b"INSERT DATA { <urn:wrong> <urn:p> <urn:o> }"]
        col_token = begin(url, collision_id, version)["token"]
        append(url, collision_id, col_token, 0, colliding[0])
        before = head.read_bytes()
        result = commit(url, collision_id, col_token, colliding, expected=409)
        assert result["code"] == "write_request_mismatch" and native_id not in json.dumps(result)
        assert head.read_bytes() == before and not ask(url, "ASK { <urn:wrong> <urn:p> <urn:o> }")
        assert usage()["used"] == 3

        rollback_id = "6"*32
        token = begin(url, rollback_id, usage()["version"])["token"]
        append(url, rollback_id, token, 0, b"INSERT DATA { <urn:rollback> <urn:p> <urn:o> }")
        call(url, "DELETE", item(rollback_id), token=token, expected=204)
        call(url, "GET", item(rollback_id), token=token, expected=404)
        assert not ask(url, "ASK { <urn:rollback> <urn:p> <urn:o> }")

        # Inject only a typed pre-dispatch admission refusal. It freezes the
        # manifest but must not consume an irreversible submission.
        busy_id = "7"*32
        busy_chunks = [b"INSERT DATA { <urn:busy> <urn:p> <urn:o> }"]
        token = begin(url, busy_id, usage()["version"])["token"]
        append(url, busy_id, token, 0, busy_chunks[0])
        with patch.object(Endpoint, "admit_writer", side_effect=Problem(503, "busy", "write queue is full")):
            commit(url, busy_id, token, busy_chunks, expected=503)
        state = call(url, "GET", item(busy_id), token=token)
        assert state["state"] == "frozen" and not state["ever_submitted"]
        call(url, "DELETE", item(busy_id), token=token, expected=204)
        assert not ask(url, "ASK { <urn:busy> <urn:p> <urn:o> }")

        # A native publication completed but its caller received an uncertain
        # transport response. This is not a retry of fresh work: exact T must
        # recover the already committed digest without another publication.
        uncertain_id = "8"*32
        uncertain_chunks = [b"INSERT DATA { <urn:uncertain> <urn:p> <urn:o> }"]
        token = begin(url, uncertain_id, usage()["version"])["token"]
        append(url, uncertain_id, token, 0, uncertain_chunks[0])
        original_execute = Endpoint.execute

        def after_native(self, update, body, output, *args, **kwargs):
            result = original_execute(self, update, body, output, *args, **kwargs)
            if kwargs.get("receipt_opcode") == b"T":
                raise Problem(500, "engine_error", "private-native-error")
            return result

        with patch.object(Endpoint, "execute", after_native):
            error = commit(url, uncertain_id, token, uncertain_chunks, expected=503)
        assert error["write_outcome"] == "unknown" and "private-native-error" not in json.dumps(error)
        assert usage()["used"] == 4 and ask(url, "ASK { <urn:uncertain> <urn:p> <urn:o> }")
        prior = head.read_bytes()
        call(url, "DELETE", item(uncertain_id), token=token, expected=409)
        commit(url, uncertain_id, token, uncertain_chunks)
        assert usage()["used"] == 4 and head.read_bytes() == prior

        # A later stale refusal cannot prove an earlier ambiguous submit did
        # not publish. Simulate failure before dispatch and then change HEAD.
        unknown_id = "9"*32
        unknown_chunks = [b"INSERT DATA { <urn:unknown> <urn:p> <urn:o> }"]
        token = begin(url, unknown_id, usage()["version"])["token"]
        append(url, unknown_id, token, 0, unknown_chunks[0])
        with patch.object(Endpoint, "execute", side_effect=Problem(500, "engine_error", "private-native-error")):
            assert commit(url, unknown_id, token, unknown_chunks, expected=503)["write_outcome"] == "unknown"
        call(url, "POST", "/v1/sparql", b"INSERT DATA { <urn:later> <urn:p> <urn:o> }",
             media="application/sparql-update", expected=204)
        before = head.read_bytes()
        error = commit(url, unknown_id, token, unknown_chunks, expected=409)
        assert error["code"] == "stale_write_catalog" and error["write_outcome"] == "unknown"
        assert head.read_bytes() == before and not ask(url, "ASK { <urn:unknown> <urn:p> <urn:o> }")

        # Two simultaneously staged sessions share the original version.
        # Once one commits, the other cannot silently rebase its update.
        concurrent_version = usage()["version"]
        winner_id, loser_id = "a"*32, "b"*32
        winner = [b"INSERT DATA { <urn:winning> <urn:p> <urn:o> }"]
        loser = [b"INSERT DATA { <urn:losing> <urn:p> <urn:o> }"]
        winner_token = begin(url, winner_id, concurrent_version)["token"]
        loser_token = begin(url, loser_id, concurrent_version)["token"]
        append(url, winner_id, winner_token, 0, winner[0])
        append(url, loser_id, loser_token, 0, loser[0])
        commit(url, winner_id, winner_token, winner)
        before = head.read_bytes()
        assert commit(url, loser_id, loser_token, loser, expected=409)["code"] == "stale_write_catalog"
        assert head.read_bytes() == before and usage()["used"] == 5
        assert ask(url, "ASK { <urn:winning> <urn:p> <urn:o> }")
        assert not ask(url, "ASK { <urn:losing> <urn:p> <urn:o> }")

    # CLI validation without a listener: explicitly requiring staged mode must
    # not silently degrade to an unauthenticated/default service.
    invalid_cli = subprocess.run([sys.executable, "-m", "triplebit_http.server", str(db),
                                  "--binary", str(binary), "--dataset", "--dataset-staged-transactions"],
                                 capture_output=True, timeout=10,
                                 env={**os.environ, "PYTHONPATH": str(Path(sys.path[0]).resolve())})
    assert invalid_cli.returncode == 2 and b"staged transactions require" in invalid_cli.stderr
    # The actual module entry point must also enable the feature when all
    # named-auth and native recorded prerequisites are present.
    authfile = directory / "staged-auth.json"
    fd = os.open(authfile, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as output:
        json.dump({"version": 2, "tokens": [
            {"role": "write", "principal_id": "alpha", "sha256": sha256(a.encode()).hexdigest()}]}, output)
    cli = subprocess.Popen([sys.executable, "-m", "triplebit_http.server", str(db),
                            "--binary", str(binary), "--port", "0", "--dataset", "--allow-update",
                            "--dataset-coordinate-writes", "--dataset-write-receipts",
                            "--dataset-staged-transactions", "--auth-config", str(authfile)],
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                           env={**os.environ, "PYTHONPATH": str(Path(sys.path[0]).resolve())})
    try:
        assert select.select([cli.stdout], [], [], 10)[0], "CLI failed to announce listener"
        url = cli.stdout.readline().strip()
        assert url.startswith("http://127.0.0.1:")
        ident = "f"*32
        token = begin(url, ident, usage()["version"])["token"]
        call(url, "DELETE", item(ident), token=token, expected=204)
    finally:
        cli.terminate()
        try:
            cli.wait(timeout=5)
        except subprocess.TimeoutExpired:
            cli.kill()
            cli.wait(timeout=5)
        cli.stdout.close()
    subprocess.run([binary, "dataset-verify", db], check=True, timeout=15)
    print("Staged HTTP: native multi-graph atomicity, lease exclusion, stale/mismatch, lost reply/restart and rollback verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("binary", type=Path)
    parser.add_argument("--python-root", type=Path, default=Path(__file__).resolve().parents[1] / "python")
    args = parser.parse_args()
    sys.path.insert(0, str(args.python_root.resolve()))
    registry_checks()
    with TemporaryDirectory() as temp:
        staged_transactions_http(args.binary.resolve(), Path(temp))
