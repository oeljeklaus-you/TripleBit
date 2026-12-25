"""Kill an installed loopback HTTP service after confirmed writes; verify recovery."""
import argparse
from contextlib import contextmanager
import hashlib
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import secrets
import selectors
import signal
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import sleep
from urllib.parse import urlsplit

# CI uses -I so that the product imports are from the isolated wheel.
sys.path.append(str(Path(__file__).resolve().parent))
from benchmark_managed_http_mix import EMPTY, HOT, edits, graph_update, ledger_entry, native, point
from benchmark_managed_maintenance import exact_quads, inventory


@contextmanager
def service(launcher, binary, dataset, auth, bounded, *, extra_flags=()):
    flags = (["--dataset-bounded-data-writes"] if bounded else []) + list(extra_flags)
    with TemporaryDirectory() as work, (Path(work) / "service.log").open("w+b") as log:
        with subprocess.Popen(
            [launcher, dataset, "--binary", binary, "--port", "0", "--dataset", "--dataset-disk-reads",
             "--dataset-coordinate-writes", "--dataset-write-receipts", "--allow-update", "--auth-config", auth, *flags],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=log, text=True, start_new_session=True,
        ) as child:
            try:
                with selectors.DefaultSelector() as selector:
                    selector.register(child.stdout, selectors.EVENT_READ)
                    assert selector.select(25), "installed service did not start"
                url = child.stdout.readline().strip()
                if not url.startswith("http://127.0.0.1:"):
                    log.seek(0)
                    raise AssertionError((url, log.read().decode(errors="replace")))
                yield child, urlsplit(url).port
            finally:
                if child.poll() is None:
                    os.killpg(child.pid, signal.SIGTERM)
                    try:
                        child.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        os.killpg(child.pid, signal.SIGKILL)
                        child.wait(timeout=10)


def read_receipt_with_busy_retry(call, pause=sleep, note=None):
    """Retry only explicit, pre-dispatch busy GET replies, never writes."""
    for attempt in range(4):
        status, body = call()
        if (status != 503 or not isinstance(body, dict) or
                body.get("code") != "busy" or attempt == 3):
            return status, body
        if note is not None:
            note(attempt + 1)
        # Both service busy paths advertise Retry-After: 1.
        pause(1)


def replay_confirmed_with_busy_retry(send, key, payload, acknowledged, observed, pause=sleep, note=None):
    """Retry an already acknowledged, independently reobserved exact replay only.

    Connection and writer admission both refuse before native dispatch.
    Do not treat an arbitrary 503, a lost reply, or a changed payload as busy.
    """
    assert key in acknowledged and acknowledged[key] == payload, "expected the exact acknowledged payload"
    assert observed.get("request_id") == key and observed.get("status") == "committed", "expected a committed receipt"
    for attempt in range(4):
        result = send(key, payload)
        status, body, retry_after, api_version = result
        if (status != 503 or not isinstance(body, dict) or set(body) != {"code", "message"}
                or body["code"] != "busy" or body["message"] not in ("service queue is full", "write queue is full")
                or retry_after != ("1",) or api_version != ("1",) or attempt == 3):
            return result
        if note is not None:
            note(attempt + 1, result)
        pause(1)


def verify_confirmed_replay_retry_policy():
    key, payload = "a" * 32, b"original"
    acknowledged = {key: payload}
    observed = {"request_id": key, "status": "committed"}
    busy = (503, {"code": "busy", "message": "service queue is full"}, ("1",), ("1",))
    writer_busy = (503, {"code": "busy", "message": "write queue is full"}, ("1",), ("1",))
    success = (204, None, (), ("1",))
    failures = (
        (503, {"code": "engine_unavailable"}, ("1",), ("1",)),
        (503, {**busy[1], "write_outcome": "unknown"}, ("1",), ("1",)),
        (503, busy[1], (), ("1",)), (503, busy[1], ("1", "1"), ("1",)),
        (503, busy[1], ("120",), ("1",)), (503, busy[1], ("1",), ("2",)),
        (503, {"code": "busy", "message": "unexpected refusal"}, ("1",), ("1",)),
        (409, {"code": "write_request_mismatch"}, (), ("1",)),
        (504, {"code": "timeout"}, (), ("1",)),
        (500, {"code": "engine_error"}, (), ("1",)),
    )
    def replay(responses):
        replies, waits, sends = iter(responses), [], []
        def send(actual_key, actual_payload):
            sends.append((actual_key, actual_payload))
            reply = next(replies)
            if isinstance(reply, Exception):
                raise reply
            return reply
        result = replay_confirmed_with_busy_retry(send, key, payload, acknowledged, observed, waits.append)
        assert sends == [(key, payload)] * (1 + len(waits)), sends
        return result, waits
    assert replay((busy, writer_busy, success)) == (success, [1, 1])
    assert replay((busy,) * 4) == (busy, [1, 1, 1])
    for failure in failures:
        assert replay((failure,)) == (failure, [])
        assert replay((busy, failure)) == (failure, [1])
    try:
        replay((busy, ConnectionError("transport lost")))
        raise AssertionError("transport loss was swallowed")
    except ConnectionError:
        pass
    def unexpected_send(*_):
        raise RuntimeError("unconfirmed or changed write attempted")
    for k, p, known, receipt in (
        (key, payload, {}, observed), (key, payload + b" ", acknowledged, observed),
        (key, payload, acknowledged, {**observed, "status": "not_observed"}),
        (key, payload, acknowledged, {**observed, "request_id": "b" * 32}),
    ):
        try:
            replay_confirmed_with_busy_retry(unexpected_send, k, p, known, receipt)
        except AssertionError:
            continue
        raise AssertionError("unconfirmed or changed write accepted")


def verify_receipt_retry_policy():
    busy = (503, {"code": "busy", "message": "service queue is full"})
    committed = (200, {"status": "committed"})
    failures = ((404, {"code": "write_receipt_not_observed"}),
                (503, {"code": "engine_unavailable"}), (500, {"code": "engine_error"}))
    def replay(responses):
        replies=iter(responses)
        waits=[]
        result=read_receipt_with_busy_retry(lambda: next(replies), waits.append)
        return result, waits
    assert replay((busy,busy,committed)) == (committed,[1,1])
    assert replay((busy,)*4) == (busy,[1,1,1])
    for failure in failures:
        assert replay((failure,)) == (failure,[])
        assert replay((busy,failure)) == (failure,[1])
    def broken():
        raise ConnectionError("transport lost")
    try:
        read_receipt_with_busy_retry(broken)
        raise AssertionError("transport loss was swallowed")
    except ConnectionError:
        pass


def rehearse(binary, launcher, root, items, bounded):
    from triplebit_http import __file__ as wheel_module

    assert Path(wheel_module).is_relative_to(sys.prefix), wheel_module
    assert launcher.parent.resolve() == (Path(sys.prefix) / "bin").resolve(), launcher
    dataset = root / "dataset"
    points = [point(i) for i in range(items)]
    native(binary, "dataset-create", dataset)
    setup = f"CREATE GRAPH {HOT}; CREATE GRAPH {EMPTY}; " + graph_update("INSERT", points + edits(8, 0))
    native(binary, "dataset-update", dataset, "-", data=setup.encode("ascii"))
    native(binary, "dataset-checkpoint", dataset, "--memory-mib", "64")
    auth = root / "auth.json"
    token = secrets.token_urlsafe(32)
    fd = os.open(auth, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as fh:
        json.dump({"version": 1, "tokens": [{"role": "write", "sha256": hashlib.sha256(token.encode()).hexdigest()}]}, fh)

    def call(port, method, path, data=None, key=None, *, tagged=False):
        headers = {"Authorization": f"Bearer {token}"}
        if key is not None:
            headers.update({"Content-Type": "application/sparql-update", "X-TripleBit-Write-ID": key})
        conn = HTTPConnection("127.0.0.1", port, timeout=30)
        try:
            conn.request(method, path, body=data, headers=headers)
            reply = conn.getresponse()
            body = reply.read()
            result = reply.status, json.loads(body) if body else None
            if tagged:
                return (*result, tuple(reply.headers.get_all("Retry-After") or ()),
                        tuple(reply.headers.get_all("X-TripleBit-API-Version") or ()))
            return result
        finally:
            conn.close()

    receipts = {}
    route = "/v1/write-receipts"
    for round_id in range(1, 4):
        with service(launcher, binary, dataset, auth, bounded) as (child, port):
            for batch in range(12 * (round_id - 1) + 1, 12 * round_id + 1):
                update = graph_update("DELETE", edits(8, batch - 1)) + "; " + graph_update(
                    "INSERT", edits(8, batch) + [ledger_entry(batch)])
                if bounded and batch == 12:
                    # Explicit WHERE is ineligible for bounded DATA, but the recorded mode still handles it.
                    update = (f"DELETE {{ GRAPH {HOT} {{ " + " . ".join(edits(8, batch - 1))
                              + f" . }} }} INSERT {{ GRAPH {HOT} {{ "
                              + " . ".join(edits(8, batch) + [ledger_entry(batch)])
                              + " . } } WHERE {}")
                payload, key = update.encode("ascii"), f"{batch:032x}"
                result = call(port, "POST", "/v1/sparql", payload, key)
                assert result == (204, None), ("fresh write", round_id, batch, result)
                receipts[key] = payload
            os.killpg(child.pid, signal.SIGKILL)
            assert child.wait(timeout=10) == -signal.SIGKILL
        version = inventory(binary, dataset)
        proof = exact_quads(binary, dataset, points + edits(8, batch) + [ledger_entry(i) for i in range(1, batch + 1)])
        listed = {}
        cursor = None
        while True:
            continuation = ("--after", cursor) if cursor is not None else ()
            page = json.loads(native(binary, "dataset-write-receipt-list", dataset,
                                     "--limit", "5", "--expect-version", version, *continuation))
            assert page["scope"] == "active_receipts" and page["receipt_usage"]["used"] == batch
            assert page["receipt_usage"]["version"] == version
            for row in page["receipts"]:
                assert row["request_id"] not in listed
                listed[row["request_id"]] = row
            cursor = page["next_after"]
            if cursor is None:
                break
            assert cursor == page["receipts"][-1]["request_id"]
        assert list(listed) == sorted(receipts)
        with service(launcher, binary, dataset, auth, bounded) as (_, port):
            for rid in receipts:
                status, receipt = read_receipt_with_busy_retry(
                    lambda: call(port, "GET", f"{route}/{rid}"),
                    note=lambda attempt: print(
                        f"Receipt GET {rid} returned busy before dispatch; retry {attempt}", file=sys.stderr, flush=True))
                assert status == 200, (rid, status, receipt)
                assert (receipt["status"], receipt["inserted"], receipt["deleted"]) == ("committed", 9, 8), receipt
                assert receipt == listed[rid], (receipt, listed[rid])
            assert rid == key  # Last acknowledged request is independently reobserved above.
            result = replay_confirmed_with_busy_retry(
                lambda rid, original: call(port, "POST", "/v1/sparql", original, rid, tagged=True),
                key, payload, receipts, receipt,
                note=lambda attempt, reply: print(
                    f"Confirmed replay {key} refused before dispatch; retry {attempt}: {reply}",
                    file=sys.stderr, flush=True))
            assert result == (204, None, (), ("1",)), ("confirmed replay", round_id, key, result)
            status, error = call(port, "POST", "/v1/sparql", payload + b" ", key)
            assert status == 409 and error["code"] == "write_request_mismatch", (status, error)
            status, usage = read_receipt_with_busy_retry(
                lambda: call(port, "GET", route),
                note=lambda attempt: print(
                    f"Receipt usage GET returned busy before dispatch; retry {attempt}", file=sys.stderr, flush=True))
            assert status == 200 and usage["used"] == batch and usage["version"] == version, usage
        assert inventory(binary, dataset) == version
        print(json.dumps({"crash_round": round_id, "acknowledged_batches": batch, "version": version, **proof}), flush=True)

    # Exercise an actual admission refusal, not just fake response objects.
    # A fresh installed listener with one worker, no queue and two control
    # slots admits three incomplete, harmless GET headers. The exact, already
    # confirmed replay must be refused before dispatch, then succeed unchanged.
    head = (dataset / "HEAD").read_bytes()
    refused = []
    with service(launcher, binary, dataset, auth, bounded,
                 extra_flags=("--workers", "1", "--queue-size", "0", "--request-header-timeout-ms", "5000")) as (_, port):
        held = []
        def release(delay):
            while held:
                held.pop().close()
            sleep(delay)
        try:
            for _ in range(3):
                connection = socket.create_connection(("127.0.0.1", port), timeout=3)
                held.append(connection)
                connection.sendall(b"GET /v1/live HTTP/1.1\r\n")
            result = replay_confirmed_with_busy_retry(
                lambda rid, original: call(port, "POST", "/v1/sparql", original, rid, tagged=True),
                key, payload, receipts, receipt, pause=release,
                note=lambda _, reply: refused.append(reply))
            assert refused and refused[0] == (503, {"code": "busy", "message": "service queue is full"}, ("1",), ("1",)), refused
            assert result == (204, None, (), ("1",)), ("saturated confirmed replay", result)
        finally:
            while held:
                held.pop().close()
    assert (dataset / "HEAD").read_bytes() == head and inventory(binary, dataset) == version
    assert json.loads(native(binary, "dataset-write-receipt", dataset, key)) == listed[key]
    assert exact_quads(binary, dataset, points + edits(8, batch) + [ledger_entry(i) for i in range(1, batch + 1)]) == proof
    print("Confirmed replay survived a real pre-dispatch 503; exact catalog, receipt and RDF unchanged", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("launcher", type=Path)
    parser.add_argument("items", type=int)
    parser.add_argument("--bounded", action="store_true", help="also enable bounded DATA writes")
    args = parser.parse_args()
    verify_receipt_retry_policy()
    verify_confirmed_replay_retry_policy()
    if not 64 <= args.items <= 500000:
        parser.error("items must be 64..500000")
    with TemporaryDirectory(prefix="triplebit-installed-crash-") as directory:
        rehearse(args.binary.resolve(), args.launcher.absolute(), Path(directory), args.items, args.bounded)
