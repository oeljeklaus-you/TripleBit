"""Exercise an installed durable HTTP service with concurrent reads, WAL maintenance and lost write replies.

Synthetic catalogs only. A lost reply is deliberately left unread before killing
the entire service process group; recovery checks the recorded write key and
replays the exact body once, whether or not the first request committed.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
from http.client import HTTPConnection, HTTPException, HTTPResponse, IncompleteRead
import json
import os
from pathlib import Path
import secrets
import signal
import socket
import sys
from tempfile import TemporaryDirectory
from threading import Event
import time

sys.path.append(str(Path(__file__).resolve().parent))
from benchmark_managed_http_mix import EMPTY, HOT, VALUE, edits, graph_update, ledger_entry, measure_ms, native, point
from benchmark_managed_maintenance import exact_quads, inventory
from installed_http_crash_receipts import service

BATCH = 8
ROUTE = "/v1/write-receipts"


def read_bounded_reply(reply):
    # HTTPResponse.read(amt) can return a short body on EOF without raising
    # IncompleteRead, unlike read() with a declared Content-Length. During
    # the deliberately killed process group this is transport loss, not
    # a complete-but-malformed SPARQL JSON response.
    expected = reply.length
    if (expected is not None and expected > 65536) or reply.getheader("X-TripleBit-API-Version") != "1":
        raise AssertionError("unexpected HTTP result bound or version")
    body = reply.read(65537)
    if len(body) > 65536:
        raise AssertionError("unexpected HTTP result bound")
    if expected is not None and len(body) != expected:
        raise IncompleteRead(body, expected - len(body))
    return body


def tagged_receipt_reply(reply):
    # A chunked HTTPResponse can ignore Content-Length when reading. The
    # explicit busy contract has one Content-Length and no transfer coding;
    # refuse ambiguous framing before consuming or retrying the response.
    if reply.status == 503 and (reply.chunked or
                                reply.headers.get_all("Transfer-Encoding") is not None):
        raise AssertionError("unexpected receipt refusal transfer framing")
    raw = read_bounded_reply(reply)
    headers = tuple(tuple(reply.headers.get_all(name) or ()) for name in (
        "Retry-After", "X-TripleBit-API-Version", "Cache-Control",
        "Content-Type", "Connection", "Content-Length"))
    return reply.status, raw, headers


def retry_receipt_get(send, path, pause=time.sleep, note=None, clock=time.monotonic):
    """Bound only typed pre-dispatch refusal of the same read-only receipt GET.

    A completed reply is observable before the server releases its admission
    or connection slot. Post-crash sequential receipt verification can still
    encounter that explicit busy contract. Never retry a mutation, transport
    failure, ambiguous response, or another status; retain caller assertions.
    """
    key = path[len(ROUTE) + 1:] if path.startswith(ROUTE + "/") else ""
    if path != ROUTE and not (len(key) == 32 and all(c in "0123456789abcdef" for c in key)):
        raise ValueError("expected a receipt usage or exact receipt key GET")
    # Keep the original 15-second request allowance for the complete read
    # sequence, rather than granting a new full budget to every retry.
    deadline = clock() + 15
    last = None
    for attempt in range(4):
        remaining = deadline - clock()
        if remaining <= 0:
            if last is not None:
                return last  # A wait consumed the remaining time; no retry sent.
            raise TimeoutError("receipt GET exhausted its request allowance")
        status, raw, headers = send("GET", path, remaining)
        if status != 503:
            if clock() >= deadline:
                raise TimeoutError("receipt GET exceeded its request allowance")
            return status, raw
        if headers != (("1",), ("1",), ("no-store",), ("application/json",),
                       ("close",), (str(len(raw)),)):
            return status, raw
        # Keep the top-level JSON pairs so duplicate or extra members cannot
        # be interpreted as an exact pre-dispatch refusal. Accept both server
        # JSON spellings (handler and connection-level refusal).
        body = json.loads(raw, object_pairs_hook=lambda pairs: pairs)
        exact = [("code", "busy"), ("message", "service queue is full")]
        if body not in (exact, exact[::-1]):
            return status, raw
        last = (status, raw)
        action = ("exhausted" if attempt == 3 else
                  "deadline" if clock() + 1 >= deadline else "retry")
        if note is not None:
            note(attempt + 1, action)
        if action != "retry":
            return last
        pause(1)


def verify_receipt_get_retry_policy():
    keyed = ROUTE + "/" + "7" * 32
    compact = b'{"code":"busy","message":"service queue is full"}'
    spaced = b'{"code": "busy", "message": "service queue is full"}'

    def parse_frame(wire):
        # Exercise the actual HTTP parser and bounded body/framing reader,
        # not only synthetic response tags. No service/native process needed.
        receiver, sender = socket.socketpair()
        with receiver, sender:
            sender.sendall(wire)
            sender.shutdown(socket.SHUT_WR)
            with HTTPResponse(receiver) as reply:
                reply.begin()
                return tagged_receipt_reply(reply)

    def frame(status, raw):
        return parse_frame(f"HTTP/1.0 {status} Fixture\r\n".encode("ascii") +
                           b"Connection: close\r\nContent-Type: application/json\r\n"
                           b"X-TripleBit-API-Version: 1\r\nCache-Control: no-store\r\n" +
                           (b"Retry-After: 1\r\n" if status == 503 else b"") +
                           f"Content-Length: {len(raw)}\r\n\r\n".encode("ascii") + raw)

    busy, handler_busy = frame(503, compact), frame(503, spaced)
    usage = frame(200, b'{"used":20}')
    receipt = frame(200, b'{"status":"committed","inserted":9,"deleted":8}')

    def exercise(path, responses):
        offered, waits, notes, budgets = [], [], [], []
        replies = iter(responses)
        elapsed = 0
        def send(method, actual_path, timeout):
            offered.append((method, actual_path))
            budgets.append(timeout)
            reply = next(replies)
            if isinstance(reply, Exception):
                raise reply
            return reply
        def pause(delay):
            nonlocal elapsed
            waits.append(delay)
            elapsed += delay
        try:
            result = retry_receipt_get(send, path, pause, lambda count, action: notes.append((count, action)),
                                       lambda: elapsed)
        finally:
            assert offered == [("GET", path)] * len(offered), offered
            assert len(offered) == len(waits) + 1 and budgets == list(range(15, 15 - len(offered), -1))
            retry_notes = [(i, "retry") for i in range(1, len(waits) + 1)]
            assert notes == retry_notes or (len(waits) == 3 and notes == retry_notes + [(4, "exhausted")]), notes
        return result, waits

    assert exercise(ROUTE, (busy, handler_busy, usage)) == (usage[:2], [1, 1])
    assert exercise(keyed, (handler_busy, receipt)) == (receipt[:2], [1])
    assert exercise(ROUTE, (busy,) * 4) == (busy[:2], [1, 1, 1])
    for status, raw in ((404, b'{"code":"receipt_not_observed"}'),
                        (503, b'{"code":"engine_unavailable"}'),
                        (503, b'{"code":"busy","message":"write queue is full"}'),
                        (503, b'{"code":"busy","message":"service queue is full","write_outcome":"unknown"}'),
                        (503, b'{"code":"busy","code":"busy","message":"service queue is full"}'),
                        (504, b'{"code":"timeout"}'), (500, b'{"code":"engine_error"}')):
        response = frame(status, raw)
        assert exercise(keyed, (response,)) == (response[:2], [])
    # Actual HTTPResponse parsing, not fabricated tags: a valid decoded
    # busy body with numeric matching Content-Length is still ambiguous
    # when Transfer-Encoding is present. No retry may follow these frames.
    header = (b"HTTP/1.1 503 Fixture\r\nConnection: close\r\n"
              b"Content-Type: application/json\r\nX-TripleBit-API-Version: 1\r\n"
              b"Cache-Control: no-store\r\nRetry-After: 1\r\n")
    declared = f"Content-Length: {len(compact)}\r\n".encode("ascii")
    chunked = f"{len(compact):x}\r\n".encode("ascii") + compact + b"\r\n0\r\n\r\n"
    for framing, wire_body in (
        (b"Transfer-Encoding: chunked\r\n" + declared, chunked),
        (b"Transfer-Encoding: chunked\r\n", chunked),
        (b"Transfer-Encoding: identity\r\n" + declared, compact),
        (b"Transfer-Encoding:\r\n" + declared, compact),
    ):
        offered = []
        def ambiguous_send(method, path, timeout):
            offered.append((method, path))
            return parse_frame(header + framing + b"\r\n" + wire_body)
        try:
            retry_receipt_get(ambiguous_send, ROUTE,
                              lambda _: (_ for _ in ()).throw(AssertionError("unexpected retry wait")))
        except AssertionError as error:
            assert str(error) == "unexpected receipt refusal transfer framing", error
        else:
            raise AssertionError("ambiguous receipt refusal framing accepted")
        assert offered == [("GET", ROUTE)], offered
    # Missing, duplicated or changed contract headers each fail closed.
    for i in range(len(busy[2])):
        for replacement in ((), busy[2][i] * 2, ("invalid",)):
            tags = busy[2][:i] + (replacement,) + busy[2][i+1:]
            response = busy[:2] + (tags,)
            assert exercise(ROUTE, (response,)) == (response[:2], [])
    try:
        exercise(ROUTE, (frame(503, b"not-json"),))
        raise AssertionError("malformed busy JSON accepted")
    except json.JSONDecodeError:
        pass
    for failure in (ConnectionError("transport lost"), IncompleteRead(b"", 24)):
        try:
            exercise(keyed, (busy, failure))
            raise AssertionError("transport failure swallowed")
        except (ConnectionError, IncompleteRead):
            pass
    # Nearly exhausted per-read deadline: record the exact busy refusal but
    # do not wait or dispatch another GET. Same original total allowance.
    elapsed, offered, notes = 0, [], []
    def slow_send(method, path, timeout):
        nonlocal elapsed
        offered.append((method, path, timeout))
        elapsed = 14.5
        return busy
    def forbidden_pause(_):
        raise AssertionError("wait beyond receipt GET allowance")
    assert retry_receipt_get(slow_send, ROUTE, forbidden_pause,
                             lambda n, action: notes.append((n, action)), lambda: elapsed) == busy[:2]
    assert offered == [("GET", ROUTE, 15)] and notes == [(1, "deadline")]
    elapsed, offered, notes = 0, [], []
    def overslept(_):
        nonlocal elapsed
        elapsed = 16
    def immediate_send(method, path, timeout):
        offered.append((method, path, timeout))
        return busy
    assert retry_receipt_get(immediate_send, keyed, overslept,
                             lambda n, action: notes.append((n, action)), lambda: elapsed) == busy[:2]
    assert offered == [("GET", keyed, 15)] and notes == [(1, "retry")]
    def unexpected_send(*_):
        raise AssertionError("non-receipt GET sent")
    for path in ("/v1/sparql", ROUTE + "?limit=1", ROUTE + "/BAD"):
        try:
            retry_receipt_get(unexpected_send, path)
            raise AssertionError("unexpected retry route accepted")
        except ValueError:
            pass


def check_bounded_reply():
    # Deterministic real stream EOF after a complete response header. This
    # matches a peer killed between headers and body, even when Python's
    # bounded read returns b"" rather than raising on the short body itself.
    def read(body, declared):
        receiver, sender = socket.socketpair()
        with receiver, sender:
            sender.sendall(b"HTTP/1.1 200 OK\r\nX-TripleBit-API-Version: 1\r\n" +
                           f"Content-Length: {declared}\r\nConnection: close\r\n\r\n".encode("ascii") + body)
            sender.shutdown(socket.SHUT_WR)
            with HTTPResponse(receiver) as reply:
                reply.begin()
                return read_bounded_reply(reply)
    for part in (b"", b'{"results":'):
        try:
            read(part, 24)
        except IncompleteRead as error:
            assert error.partial == part and error.expected == 24 - len(part), error
        else:
            raise AssertionError("truncated success response accepted")
    assert read(b'{"ok":true}', 11) == b'{"ok":true}'
    # A fully framed invalid JSON body must remain a test failure, not a
    # transport interruption even if the crash event is active.
    try:
        json.loads(read(b"not-json", 8))
    except json.JSONDecodeError:
        pass
    else:
        raise AssertionError("complete malformed JSON unexpectedly accepted")
    try:
        read(b"", 65537)
    except AssertionError as error:
        assert "bound" in str(error)
    else:
        raise AssertionError("oversized declared response accepted")


def run(binary, launcher, root, items, seconds, rounds, rate, multi_graph=False):
    from triplebit_http import __file__ as wheel_module

    assert Path(wheel_module).is_relative_to(sys.prefix), wheel_module
    assert launcher.parent.resolve() == (Path(sys.prefix) / "bin").resolve(), launcher
    dataset = root / "dataset"
    points = [point(i) for i in range(items)]
    native(binary, "dataset-create", dataset)
    def data_update(verb, hot, mirror):
        if not multi_graph:
            return graph_update(verb, hot)
        return verb + " DATA { " + " ".join(
            f"GRAPH {graph} {{ " + " .\n".join(rows) + " . }"
            for graph,rows in ((HOT,hot),(EMPTY,mirror))) + " }"

    def exact_proof(db, n):
        rows = points + edits(BATCH,n) + [ledger_entry(k) for k in range(1,n+1)]
        if not multi_graph:
            return exact_quads(binary,db,rows)
        actual = sorted(native(binary,"dataset-export",db,"nquads").decode().splitlines())
        wanted = sorted([f"{triple} {HOT} ." for triple in rows] +
                        [f"{triple} {EMPTY} ." for triple in points + edits(BATCH,n)])
        assert actual == wanted, "reopened multi-graph RDF differs from acknowledged ledger"
        return {"quads":len(actual),"sorted_rdf_sha256":hashlib.sha256(("\n".join(actual)+"\n").encode()).hexdigest()}

    setup = f"CREATE GRAPH {HOT}; CREATE GRAPH {EMPTY}; " + data_update("INSERT", points + edits(BATCH, 0),
                                                                           points + edits(BATCH,0))
    native(binary, "dataset-update", dataset, "-", data=setup.encode("ascii"))
    native(binary, "dataset-checkpoint", dataset, "--memory-mib", "64")
    auth = root / "auth.json"
    token = secrets.token_urlsafe(32)
    operator = secrets.token_urlsafe(32)
    fd = os.open(auth, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as fh:
        json.dump({"version": 1, "tokens": [{"role": role, "sha256": hashlib.sha256(value.encode()).hexdigest()}
                                            for role, value in (("write", token), ("operator", operator))]}, fh)
    flags = ("--dataset-auto-wal-compact-segments", "8",
             "--dataset-auto-wal-compact-interval-ms", "1000",
             "--dataset-auto-wal-compact-timeout-ms", "5000")
    if multi_graph:
        flags += ("--dataset-auto-wal-max-graphs-per-pass","1","--dataset-auto-wal-rotate-graphs",
                  "--dataset-auto-wal-publication-retry-ms","1000","--dataset-auto-wal-allow-budget-skip")

    def connection(port, method, path, data=None, kind=None, key=None, *, credential=token, timeout=15):
        headers = {"Authorization": f"Bearer {credential}", "Connection": "close"}
        if kind:
            headers["Content-Type"] = "application/sparql-" + kind
        if kind == "query":
            headers["Accept"] = "application/sparql-results+json"
        if key:
            headers["X-TripleBit-Write-ID"] = key
        conn = HTTPConnection("127.0.0.1", port, timeout=timeout)
        try:
            conn.request(method, path, data, headers)
            return conn
        except BaseException:
            conn.close()
            raise

    def call(port, method, path, data=None, kind=None, key=None, *, credential=token, tagged=False, timeout=15):
        conn = connection(port, method, path, data, kind, key, credential=credential, timeout=timeout)
        try:
            reply = conn.getresponse()
            if tagged:
                return tagged_receipt_reply(reply)
            return reply.status, read_bounded_reply(reply)
        finally:
            conn.close()

    def receipt_get(port, path):
        return retry_receipt_get(
            lambda method, target, timeout: call(port, method, target, tagged=True, timeout=timeout), path,
            note=lambda count, action: print(
                f"Receipt GET {path} returned typed busy before dispatch; observation {count} ({action})",
                file=sys.stderr, flush=True))

    def receipt(port, n):
        status, raw = receipt_get(port, f"{ROUTE}/{n:032x}")
        body = json.loads(raw)
        if status == 200:
            expected = ("committed",17,16) if multi_graph else ("committed",9,8)
            assert (body["status"], body["inserted"], body["deleted"]) == expected, body
        else:
            assert status == 404 and body["code"] == "receipt_not_observed", (status, body)
        return status, body

    def query(port, i):
        vars_ = ["v","first","last"]
        sparql = (f"SELECT ?v ?first ?last {{ GRAPH {HOT} {{ <urn:mix:point:{i}> {VALUE} ?v . "
                  f"<urn:mix:epoch:0> {VALUE} ?first . <urn:mix:epoch:{BATCH - 1}> {VALUE} ?last . }} }}")
        if multi_graph:
            vars_ += ["mirrorPoint","mirrorFirst","mirrorLast"]
            sparql = (f"SELECT ?v ?first ?last ?mirrorPoint ?mirrorFirst ?mirrorLast {{ GRAPH {HOT} {{ "
                      f"<urn:mix:point:{i}> {VALUE} ?v . <urn:mix:epoch:0> {VALUE} ?first . "
                      f"<urn:mix:epoch:{BATCH-1}> {VALUE} ?last . }} GRAPH {EMPTY} {{ "
                      f"<urn:mix:point:{i}> {VALUE} ?mirrorPoint . <urn:mix:epoch:0> {VALUE} ?mirrorFirst . "
                      f"<urn:mix:epoch:{BATCH-1}> {VALUE} ?mirrorLast . }} }}")
        status, raw = call(port, "POST", "/v1/sparql", sparql.encode("ascii"), "query")
        if status == 503 and json.loads(raw)["code"] == "busy":
            return None
        assert status == 200, (status, raw)
        response = json.loads(raw)
        rows = response["results"]["bindings"]
        assert response["head"]["vars"] == vars_ and len(rows) == 1, response
        row = rows[0]
        assert row["v"] == {"type": "uri", "value": f"urn:mix:value:{i}"} and row["first"] == row["last"], row
        if multi_graph:
            assert row["v"] == row["mirrorPoint"] and row["first"] == row["mirrorFirst"] == row["mirrorLast"], row
        prefix = "urn:mix:commit:"
        term = row["first"]
        assert term["type"] == "uri" and term["value"].startswith(prefix), row
        return int(term["value"][len(prefix):])

    def payload(n):
        return (data_update("DELETE", edits(BATCH,n-1), edits(BATCH,n-1)) + "; " +
                data_update("INSERT", edits(BATCH,n)+[ledger_entry(n)], edits(BATCH,n))).encode("ascii")

    def update(port, n):
        return call(port, "POST", "/v1/sparql", payload(n), "update", f"{n:032x}")

    def metrics(port):
        status, raw = call(port, "GET", "/v1/metrics", credential=operator)
        assert status == 200, (status, raw[:300])
        return {line.rsplit(" ", 1)[0]: float(line.rsplit(" ", 1)[1])
                for line in raw.decode().splitlines() if line and not line.startswith("#")}

    n = 0
    observed_rounds = []
    for round_id in range(1, rounds + 1):
        start_n = n
        read_stop = Event()
        crash_started = Event()

        with service(launcher, binary, dataset, auth, True, extra_flags=flags) as (child, port):
            assert query(port, 0) == n

            def reader(index):
                last = start_n
                count, busy, lost = 0, 0, 0
                times = []
                while not read_stop.is_set():
                    begin = time.perf_counter_ns()
                    try:
                        epoch = query(port, (index * 53 + count * 67) % items)
                    except (OSError, HTTPException):
                        if not crash_started.is_set():
                            raise
                        lost += 1
                        break
                    if epoch is None:
                        busy += 1
                    else:
                        assert epoch >= last, (index, last, epoch)
                        last = epoch
                        count += 1
                        times.append(time.perf_counter_ns() - begin)
                    read_stop.wait(.08)
                return {"reads": count, "busy": busy, "transport_lost_at_crash": lost,
                        "last_epoch": last, "latency": measure_ms(times, fixed=True)}

            with ThreadPoolExecutor(max_workers=2) as pool:
                futures = [pool.submit(reader, index) for index in range(2)]
                start = time.monotonic()
                deadline = start + seconds
                acknowledged = 0
                timings = []
                deferrals = 0
                try:
                    while time.monotonic() < deadline:
                        if any(f.done() for f in futures):
                            for f in futures:
                                if f.done():
                                    f.result()
                            raise AssertionError("reader exited before crash")
                        begin = time.perf_counter_ns()
                        status, raw = update(port, n + 1)
                        if status == 409 and json.loads(raw).get("code") == "conflict":
                            # Compaction changed the catalog before commit. Only
                            # retry a rejection carrying the explicit no-commit proof.
                            assert json.loads(raw).get("write_outcome") == "not_committed", raw
                            deferrals += 1
                        else:
                            assert status == 204 and not raw, (status, raw)
                            n += 1
                            acknowledged += 1
                            timings.append(time.perf_counter_ns() - begin)
                        delay = 1 / rate - (time.perf_counter_ns() - begin) / 1e9
                        if delay > 0:
                            time.sleep(min(delay, max(0, deadline - time.monotonic())))
                    assert acknowledged >= 2
                    stats = metrics(port)
                    # Send one additional recorded update but intentionally never
                    # consume its HTTP response. Kill while readers remain active.
                    uncertain = n + 1
                    pending = connection(port, "POST", "/v1/sparql", payload(uncertain), "update", f"{uncertain:032x}")
                    try:
                        time.sleep((0, .02, .20)[(round_id - 1) % 3])
                        crash_started.set()
                        os.killpg(child.pid, signal.SIGKILL)
                        assert child.wait(timeout=10) == -signal.SIGKILL
                    finally:
                        pending.close()
                finally:
                    read_stop.set()
                reads = [f.result(timeout=20) for f in futures]
        for r in reads:
            assert r["reads"] > 0 and r["last_epoch"] <= uncertain, r
        # No old service process can publish after this point. Resolve the
        # unanswered request before advancing the ledger or recreating a key.
        before = inventory(binary, dataset)
        with service(launcher, binary, dataset, auth, True) as (_, port):
            status, _ = receipt(port, uncertain)
            was_committed = status == 200
            assert query(port, items - 1) == (uncertain if was_committed else n)
            assert update(port, uncertain) == (204, b"")
            assert receipt(port, uncertain)[0] == 200
            assert query(port, items - 1) == uncertain
            status2, raw = receipt_get(port, ROUTE)
            assert status2 == 200 and json.loads(raw)["used"] == uncertain, raw
            # Replay even the previous confirmed key, with its original body.
            assert update(port, n) == (204, b"")
            assert receipt(port, n)[0] == 200
        n = uncertain
        after = inventory(binary, dataset)
        assert not was_committed or before == after, "replay of committed key changed catalog"
        proof = exact_proof(dataset,n)
        assert json.loads(native(binary, "dataset-verify", dataset, "--expect-version", after)) == {
            "graphs": 3, "scope": "dataset", "status": "verified", "version": after}
        counters = {k: int(v) for k, v in stats.items() if k.startswith("triplebit_managed_wal_maintenance_runs_total")}
        assert counters.get('triplebit_managed_wal_maintenance_runs_total{result="failed"}', -1) == 0, counters
        assert counters.get('triplebit_managed_wal_maintenance_runs_total{result="timeout"}', -1) == 0, counters
        record = {"round": round_id, "acknowledged": acknowledged, "unanswered_committed": was_committed,
                  "last_epoch": n, "readers": reads, "write_latency": measure_ms(timings, fixed=True),
                  "confirmed_precommit_conflicts": deferrals, "maintenance": counters, **proof}
        observed_rounds.append(record)
        print(json.dumps(record, sort_keys=True), flush=True)

    backup, restored = root / "backup", root / "restored"
    native(binary, "dataset-backup", dataset, backup)
    native(binary, "dataset-restore", backup, restored)
    restored_proof = exact_proof(restored,n)
    with service(launcher, binary, restored, auth, True) as (_, port):
        assert query(port, items - 1) == n
        for k in range(1, n + 1):
            assert receipt(port, k)[0] == 200
        status, raw = receipt_get(port, ROUTE)
        assert status == 200 and json.loads(raw)["used"] == n, raw
    if seconds >= 30:
        assert sum(r["maintenance"].get('triplebit_managed_wal_maintenance_runs_total{result="compacted"}', 0)
                   for r in observed_rounds) > 0, "no maintenance publication observed"
    print(json.dumps({"format": "triplebit-installed-mixed-crash-soak-v1",
                      "binary_sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
                      "items": items, "seconds_per_round": seconds, "rounds": rounds,
                      "rate": rate, "recorded_batches": n, "multi_graph":multi_graph,
                      "confirmed_reads": sum(r["reads"] for round in observed_rounds for r in round["readers"]),
                      "restored": restored_proof}, sort_keys=True), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("launcher", type=Path)
    parser.add_argument("--items", type=int, default=32768)
    parser.add_argument("--seconds", type=int, default=40)
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--rate", type=int, default=2)
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--multi-graph", action="store_true", help="mirror each epoch atomically into a second graph and rotate WAL maintenance")
    a = parser.parse_args()
    if a.smoke:
        a.items, a.seconds, a.rounds, a.rate = 64, 5, 2, 2
    if not (64 <= a.items <= 100000 and 3 <= a.seconds <= 120 and 2 <= a.rounds <= 5 and
            1 <= a.rate <= 4 and a.seconds * a.rounds * a.rate + a.rounds < 4096):
        parser.error("bounded synthetic workload only")
    if a.multi_graph and a.seconds*a.rounds*a.rate+a.rounds >= 1024:
        parser.error("multi-graph soak must fit the default recorded receipt capacity")
    check_bounded_reply()
    verify_receipt_get_retry_policy()
    with TemporaryDirectory(prefix="triplebit-mixed-crash-soak-") as tmp:
        run(a.binary.resolve(), a.launcher.absolute(), Path(tmp), a.items, a.seconds, a.rounds, a.rate, a.multi_graph)
