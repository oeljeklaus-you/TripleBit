"""Explicit pinned staged Python SDK plans: strict transport and real replay."""
import argparse
from contextlib import contextmanager
from email.message import Message
from hashlib import sha256
import json
from pathlib import Path
from secrets import token_urlsafe, token_hex
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch


def staged_sdk_contract():
    from triplebit_http import (Client, StagedUpdatePlan, StagedTransactionRejected,
                               StagedTransactionStateUnknown, StagedTransactionOutcomeUnknown)
    from triplebit_http import staged_transactions as stage

    bearer, token = token_urlsafe(32), token_urlsafe(32)
    plan = StagedUpdatePlan("1"*32, "1-2", ["INSERT DATA {};\n", b"INSERT DATA {}"])
    assert plan.fragments == (b"INSERT DATA {};\n", b"INSERT DATA {}")
    assert plan.script_sha256 == sha256(b"".join(plan.fragments)).hexdigest()
    assert "INSERT DATA" not in repr(plan)
    source = [b"a"]
    immutable = StagedUpdatePlan("2"*32, "1-2", source)
    source[0] = b"b"
    assert immutable.fragments == (b"a",)

    def raises(kind, call, *, code=None):
        try:
            call()
        except kind as error:
            assert bearer not in str(error) + repr(error) and token not in str(error) + repr(error)
            if code is not None:
                assert error.code == code, (error.code, code)
            return error
        raise AssertionError("expected rejection or unknown outcome")

    for args in (("1"*32, "0-0", [b"x"]), ("X"*32, "1-2", [b"x"]),
                 ("1"*32, "1-2", []), ("1"*32, "1-2", [b""]*33),
                 ("1"*32, "1-2", [b"\xff"]), ("1"*32, "1-2", ["\ud800"]),
                 ("1"*32, "1-2", [b"x"*65537]), ("1"*32, "1-2", [b"x"*65536]*17)):
        raises(ValueError, lambda: StagedUpdatePlan(*args))
    raises(ValueError, lambda: Client("http://127.0.0.1:1234").begin_staged_transaction(plan))

    def manifest(count, *, begin=False, state="staging", submitted=False):
        data = b"".join(plan.fragments[:count])
        result = {"request_id": plan.request_id, "expected_version": plan.expected_version,
                  "operations": count, "script_sha256": sha256(data).hexdigest(), "bytes": len(data),
                  "state": state, "ever_submitted": submitted, "expires_in_ms": 290000}
        if begin:
            result["token"] = token
        return result

    class Reply:
        def __init__(self, status, data=None, *, raw=None, extra=(), omit=()):
            self.status = status
            self.raw = (json.dumps(data).encode("utf-8") if data is not None else b"") if raw is None else raw
            self.headers = Message()
            fields = [("X-TripleBit-API-Version", "1"), ("Cache-Control", "no-store")]
            if status != 204:
                fields += [("Content-Type", "application/json"), ("Content-Length", str(len(self.raw)))]
            for key, value in fields:
                if key not in omit:
                    self.headers[key] = value
            for key, value in extra:
                self.headers[key] = value

        def read(self, limit):
            return self.raw[:limit]

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

    class Connection:
        def __init__(self, reply):
            self.reply = reply
            self.calls = []

        def request(self, method, path, body=None, headers=None):
            self.calls.append((method, path, body, headers))

        def getresponse(self):
            if isinstance(self.reply, Exception):
                raise self.reply
            return self.reply

        def close(self):
            pass

    client = Client("http://127.0.0.1:1234", token=bearer)

    def exchange(reply, call, *, error=None, code=None):
        connection = Connection(reply)
        with patch.object(client, "_one_shot_connection", return_value=connection) as connect:
            result = raises(error, call, code=code) if error else call()
        assert connect.call_count == len(connection.calls) == 1, "SDK retried or skipped an explicit request"
        method, path, body, headers = connection.calls[0]
        assert headers["Authorization"] == "Bearer " + bearer
        assert not path.startswith("http")
        if path != stage.ROUTE:
            assert headers[stage.TOKEN_HEADER] == token
        return result, (method, path, body, headers)

    handle, call = exchange(Reply(201, manifest(0, begin=True)), lambda: client.begin_staged_transaction(plan))
    assert call[:2] == ("POST", stage.ROUTE) and json.loads(call[2]) == {
        "request_id": plan.request_id, "expected_version": plan.expected_version}
    assert token not in repr(handle) and bearer not in repr(handle) and "INSERT DATA" not in repr(handle)
    status, call = exchange(Reply(200, manifest(1)), lambda: handle.append(0))
    assert status.operations == 1 and call[2] == plan.fragments[0] and call[3][stage.SEQUENCE_HEADER] == "0"
    _, call = exchange(Reply(200, manifest(2)), lambda: handle.append(1))
    assert call[2] == plan.fragments[1] and call[3][stage.SEQUENCE_HEADER] == "1"
    _, call = exchange(Reply(200, manifest(2)), handle.status)
    assert call[:2] == ("GET", stage.ROUTE + "/" + plan.request_id)

    # Client origin and owner are pinned locally, not inferred from mutable
    # endpoint fields. No network call when an explicit send would be unsafe.
    with patch.object(client, "_one_shot_connection") as connect:
        for endpoint in ("http://127.0.0.1:1235/v1/sparql", "https://127.0.0.1:1234/v1/sparql",
                         "http://example.invalid:1234/v1/sparql"):
            with patch.object(client, "endpoint", endpoint):
                raises(ValueError, handle.status)
        with patch.object(client, "_token", token_urlsafe(32)):
            raises(ValueError, handle.status)
        raises(ValueError, lambda: handle.append(True))
        connect.assert_not_called()

    for bad in (
            Reply(201, {**manifest(0, begin=True), "token": bearer}),
            Reply(201, {**manifest(0, begin=True), "script_sha256": "0"*64}),
            Reply(201, {**manifest(0, begin=True), "expected_version": "2-3"}),
            Reply(201, {**manifest(0, begin=True), "token": "bad"}),
            Reply(201, raw=b'{"token":"' + token.encode() + b'","token":"' + token.encode() + b'"}'),
            Reply(201, manifest(0, begin=True), extra=(("Content-Length", "0"),)),
            Reply(201, manifest(0, begin=True), omit=("Cache-Control",)),
            Reply(201, manifest(0, begin=True), extra=(("X-TripleBit-API-Version", "1"),)),
            Reply(302, {}, extra=(("Location", "http://example.invalid/" + token),)),
    ):
        error, _ = exchange(bad, lambda: client.begin_staged_transaction(plan),
                            error=StagedTransactionStateUnknown)
        assert error.request_id == plan.request_id and error.expected_version == plan.expected_version
    exchange(Reply(200, manifest(0)), lambda: handle.append(0), error=StagedTransactionStateUnknown)
    exchange(Reply(200, {**manifest(2), "token": token}), handle.status, error=StagedTransactionStateUnknown)
    error, _ = exchange(Reply(404, {"code": "not_found", "message": token}), handle.status,
                        error=StagedTransactionRejected, code="not_found")
    assert error.write_outcome is None

    # Exact connection-level busy is a pre-dispatch response, not an
    # ambiguous write. This is the sole no-cache-header exception.
    busy = {"code": "busy", "message": "service queue is full"}
    error, _ = exchange(Reply(503, busy, omit=("Cache-Control",), extra=(("Retry-After", "1"),)),
                        handle.commit, error=StagedTransactionRejected, code="busy")
    assert error.write_outcome == "not_committed"
    error, _ = exchange(Reply(409, {"code": "stale_write_catalog", "message": bearer,
                                   "write_outcome": "not_committed"}), handle.commit,
                        error=StagedTransactionRejected, code="stale_write_catalog")
    assert error.write_outcome == "not_committed"

    commit_body = {"operations": 2, "script_sha256": plan.script_sha256}
    for failed in (
            OSError(token),
            Reply(204, extra=(("Content-Length", "1"),)),
            Reply(503, {"code": token, "message": bearer, "write_outcome": "unknown"}),
            Reply(503, busy, omit=("Cache-Control",)),
            Reply(307, {}, extra=(("Location", "https://example.invalid/" + token),)),
    ):
        error, call = exchange(failed, handle.commit, error=StagedTransactionOutcomeUnknown)
        assert error.request_id == plan.request_id and error.expected_version == plan.expected_version
        assert error.script_sha256 == plan.script_sha256 and json.loads(call[2]) == commit_body
        assert error.write_outcome == "unknown"
        if isinstance(failed, OSError):
            assert error.__cause__ is None and error.__context__ is None
    # A known refusal of a later attempt cannot resolve earlier uncertainty.
    error, _ = exchange(Reply(409, {"code": "stale_write_catalog", "message": "refused",
                                   "write_outcome": "not_committed"}), handle.commit,
                        error=StagedTransactionOutcomeUnknown)
    assert error.cause_code == "stale_write_catalog"
    with patch.object(client, "_one_shot_connection") as connect:
        raises(StagedTransactionOutcomeUnknown, handle.rollback)
        connect.assert_not_called()
    # A verified 204 is accepted once for each explicit call, never cached.
    for _ in range(2):
        _, call = exchange(Reply(204), handle.commit)
        assert json.loads(call[2]) == commit_body
    exchange(Reply(204), handle.rollback)
    resumed, _ = exchange(Reply(200, manifest(2, begin=True, state="frozen", submitted=True)),
                          lambda: client.begin_staged_transaction(plan, reconcile=True))
    exchange(Reply(409, {"code": "stale_write_catalog", "message": "refused",
                         "write_outcome": "not_committed"}), resumed.commit,
             error=StagedTransactionOutcomeUnknown)
    reused, _ = exchange(Reply(200, manifest(2, begin=True, state="frozen", submitted=True)),
                         lambda: client.begin_staged_transaction(plan))
    exchange(Reply(404, {"code": "not_found", "message": "expired"}), reused.commit,
             error=StagedTransactionOutcomeUnknown)
    concurrent, _ = exchange(Reply(201, manifest(0, begin=True)), lambda: client.begin_staged_transaction(plan))
    exchange(Reply(503, {"code": "busy", "message": "transaction commit already in flight"},
                   extra=(("Retry-After", "1"),)), concurrent.commit, error=StagedTransactionOutcomeUnknown)
    print("Staged SDK pinned plan, strict framing, typed refusals/unknowns and one-shot credential confinement: PASS")


def staged_sdk_real(binary, directory, *, tls):
    from triplebit_http import (Client, StagedUpdatePlan, StagedTransactionRejected,
                               StagedTransactionStateUnknown, StagedTransactionOutcomeUnknown)
    from triplebit_http.auth import AuthPolicy, Credential
    from triplebit_http.server import Endpoint, Handler
    from triplebit_http import staged_transactions as stage
    from triplebit_http.transport_tls import local_tls_context
    from http_tls import generate_certificate

    root = directory / ("staged-sdk-tls" if tls else "staged-sdk-http")
    root.mkdir(mode=0o700)
    database = root / "dataset"
    subprocess.run([binary, "dataset-create", database], check=True, stdout=subprocess.DEVNULL, timeout=15)
    owner, other, reader = (token_urlsafe(32) for _ in range(3))
    policy = AuthPolicy(2, tuple((sha256(token.encode()).digest(), Credential(role, principal))
                                 for token, role, principal in ((owner, "write", "alpha"),
                                                                (other, "write", "beta"),
                                                                (reader, "read", "reader"))))
    cert = None
    tls_context = None
    if tls:
        cert, key = generate_certificate(root, "staged-sdk")
        tls_context = local_tls_context(cert, key, authenticated=True)

    class CountingEndpoint(Endpoint):
        calls = 0

        def execute(self, update, body, output, query_id=None, **kwargs):
            if kwargs.get("receipt_opcode") == b"T":
                self.calls += 1
            return super().execute(update, body, output, query_id, **kwargs)

    @contextmanager
    def serve():
        with CountingEndpoint(binary, database, dataset=True, updates=True,
                              dataset_coordinate_writes=True, dataset_write_receipts=True,
                              dataset_staged_transactions=True, auth_policy=policy,
                              tls_context=tls_context, workers=2, queue_size=2) as service:
            thread = Thread(target=service.serve_forever, kwargs={"poll_interval": 0.02})
            thread.start()
            try:
                url = f"{'https' if tls else 'http'}://127.0.0.1:{service.server_port}"
                yield service, url
            finally:
                service.shutdown()
                thread.join(timeout=5)
                assert not thread.is_alive()

    def client(url, token=owner):
        return Client(url, token=token, tls=tls, ca_file=cert)

    def usage():
        return json.loads(subprocess.check_output([binary, "dataset-write-receipts", database], timeout=15))

    def reject(kind, invoke):
        try:
            invoke()
        except kind as error:
            assert all(secret not in str(error) + repr(error) for secret in (owner, other, reader))
            return error
        raise AssertionError("missing staged SDK rejection")

    original = usage()["version"]
    plan = StagedUpdatePlan(token_hex(16), original, [
        b'INSERT DATA { <urn:sdk-a> <urn:p> "staged" };\n',
        b'INSERT DATA { GRAPH <urn:sdk-g> { <urn:sdk-b> <urn:p> "staged" } }'])
    item = stage.ROUTE + "/" + plan.request_id
    head = database / "HEAD"
    previous_reply = Handler.reply

    def drop_path(path, status):
        seen = []

        def drop(handler, code, *args, **kwargs):
            if code == status and handler.path == path:
                seen.append(True)
                handler.close_connection = True  # actual reply intentionally lost
                return
            return previous_reply(handler, code, *args, **kwargs)
        return seen, drop

    with serve() as (service, url):
        c = client(url)
        if tls:
            untrusted = Client(url, token=owner, tls=True)
            reject(StagedTransactionStateUnknown, lambda: untrusted.begin_staged_transaction(plan))
            assert service.calls == usage()["used"] == 0
        tx = c.begin_staged_transaction(plan)
        assert tx.status().operations == 0
        seen, drop = drop_path(item + "/operations", 200)
        with patch.object(Handler, "reply", drop):
            error = reject(StagedTransactionStateUnknown, lambda: tx.append(0))
        assert len(seen) == 1 and error.sequence == 0
        assert tx.status().operations == 1 and tx.append(0).operations == 1
        wrong_plan = StagedUpdatePlan(plan.request_id, original, [b"INSERT DATA {}", plan.fragments[1]])
        reject(StagedTransactionStateUnknown, lambda: c.begin_staged_transaction(wrong_plan))
        other_tx = client(url, other).begin_staged_transaction(plan)
        original_token = other_tx._session_token
        with patch.object(other_tx, "_session_token", tx._session_token):
            error = reject(StagedTransactionRejected, other_tx.status)
            assert (error.status, error.code) == (404, "not_found")
        assert other_tx._session_token == original_token
        other_tx.rollback()
        reject(StagedTransactionRejected, lambda: client(url, reader).begin_staged_transaction(plan))
        assert tx.append(1).operations == 2
        assert not c.query('ASK { <urn:sdk-a> <urn:p> "staged" }')
        seen, drop = drop_path(item + "/commit", 204)
        with patch.object(Handler, "reply", drop):
            error = reject(StagedTransactionOutcomeUnknown, tx.commit)
        assert len(seen) == 1 and service.calls == 1 and error.request_id == plan.request_id
        assert error.expected_version == original and error.script_sha256 == plan.script_sha256
        assert error.write_outcome == "unknown"
        assert usage()["used"] == 1
        assert c.query('ASK { <urn:sdk-a> <urn:p> "staged" }')
        assert c.query('ASK { GRAPH <urn:sdk-g> { <urn:sdk-b> <urn:p> "staged" } }')
        committed = head.read_bytes()
        reject(StagedTransactionOutcomeUnknown, tx.rollback)
        assert service.calls == 1

    # The caller explicitly chooses the new verifying/local Client and the
    # original immutable plan. No SDK background recovery or version refresh.
    with serve() as (service, url):
        c = client(url)
        resumed = c.begin_staged_transaction(plan, reconcile=True)
        for sequence in range(len(plan.fragments)):
            resumed.append(sequence)
        resumed.commit()
        assert service.calls == 1 and head.read_bytes() == committed and usage()["used"] == 1
        resumed.commit()
        assert service.calls == 2 and head.read_bytes() == committed and usage()["used"] == 1

        fresh_stale = StagedUpdatePlan(token_hex(16), original, [b"INSERT DATA { <urn:stale> <urn:p> <urn:o> }"])
        stale = c.begin_staged_transaction(fresh_stale)
        stale.append(0)
        error = reject(StagedTransactionRejected, stale.commit)
        assert (error.status, error.code, error.write_outcome) == (409, "stale_write_catalog", "not_committed")
        prior_uncertain = StagedUpdatePlan(token_hex(16), original, fresh_stale.fragments)
        uncertain = c.begin_staged_transaction(prior_uncertain, reconcile=True)
        uncertain.append(0)
        error = reject(StagedTransactionOutcomeUnknown, uncertain.commit)
        assert error.cause_code == "stale_write_catalog" and error.write_outcome == "unknown"
        assert head.read_bytes() == committed and usage()["used"] == 1
    subprocess.run([binary, "dataset-verify", database], check=True, stdout=subprocess.DEVNULL, timeout=15)
    print(f"Staged SDK real {'verified HTTPS' if tls else 'HTTP'}: lost append and commit ACK, exact original-fence restage, isolation: PASS")


def staged_sdk(binary, directory):
    staged_sdk_contract()
    staged_sdk_real(binary, directory, tls=False)
    if sys.platform.startswith("linux"):
        staged_sdk_real(binary, directory, tls=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("binary", type=Path)
    parser.add_argument("--python-root", type=Path, default=Path(__file__).resolve().parents[1] / "python")
    args = parser.parse_args()
    sys.path.insert(0, str(args.python_root.resolve()))
    with TemporaryDirectory() as temp:
        staged_sdk(args.binary.resolve(), Path(temp))
