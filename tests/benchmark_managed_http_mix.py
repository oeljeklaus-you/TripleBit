"""Compare two durable managed HTTP write paths under the same synthetic point-read load."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
from http.client import HTTPConnection
import json
import math
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Barrier, Event, Thread
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]
HOT, EMPTY = "<urn:mix:hot>", "<urn:mix:registered-empty>"
VALUE = "<urn:mix:value>"
NS = 1_000_000_000


def native(binary, *args, data=None):
    return subprocess.run([binary, *args], input=data, check=True,
                          stdout=subprocess.PIPE, timeout=60).stdout


def point(i):
    return f"<urn:mix:point:{i}> {VALUE} <urn:mix:value:{i}>"


def edits(batch, epoch):
    return [f"<urn:mix:epoch:{i}> {VALUE} <urn:mix:commit:{epoch}>" for i in range(batch)]


def graph_update(verb, triples):
    return verb + " DATA { GRAPH " + HOT + " { " + " .\n".join(triples) + " . } }"


def measure_ms(samples, *, fixed=False):
    if not samples:
        return None
    ordered = sorted(samples)
    minimum = {50: 2, 95: 100, 99: 1000}
    return {f"p{p}_ms": (round(ordered[math.ceil(len(ordered) * p / 100) - 1] / 1e6, 3)
                         if not fixed or len(ordered) >= minimum[p] else None)
            for p in (50, 95, 99)}


def digest_quads(lines):
    return hashlib.sha256(("\n".join(lines) + "\n").encode()).hexdigest()


def slot_offsets(kind, index, ordinal, rate, readers):
    if kind == "write":
        # Half a write interval after the first read; a single serial writer.
        numerator, denominator, stride = 2 * ordinal + 1, 2 * rate, 2
    else:
        # Stagger readers evenly across one per-client interval.
        numerator, denominator, stride = ordinal * readers + index, rate * readers, readers
    return numerator * NS // denominator, (numerator + stride) * NS // denominator


@contextmanager
def loopback(binary, dataset, bounded, options, *, updates=True):
    from triplebit_http.server import Endpoint

    with Endpoint(binary, dataset, updates=updates, dataset=True, dataset_disk_reads=True,
                       dataset_bounded_data_writes=updates and bounded, memory_mib=64,
                       workers=options.workers, queue_size=options.queue, timeout_ms=15000) as endpoint:
        # Request logging can dominate small loopback samples. Suppress only this
        # fixture's access log, symmetrically for both profiles.
        class QuietHandler(endpoint.RequestHandlerClass):
            def log_message(self, format, *args):
                pass

        endpoint.RequestHandlerClass = QuietHandler
        thread = Thread(target=endpoint.serve_forever, kwargs={"poll_interval": 0.02})
        thread.start()
        try:
            if endpoint.server_address[0] != "127.0.0.1":
                raise RuntimeError("benchmark must remain on numeric loopback")
            yield endpoint.server_port
        finally:
            endpoint.shutdown()
            thread.join()


class Busy(Exception):
    """The server refused this request before execution."""


class ReadTransportLoss(Exception):
    """The connection closed without a confirmed query response."""


def http(port, operation, sparql):
    connection = HTTPConnection("127.0.0.1", port, timeout=20)
    try:
        connection.request("POST", "/v1/sparql", sparql.encode("ascii"), {
            "Content-Type": "application/sparql-" + operation,
            "Accept": "application/sparql-results+json",
            "Connection": "close",
        })
        response = connection.getresponse()
        content = response.read(64 * 1024 + 1)
        if response.getheader("X-TripleBit-API-Version") != "1" or len(content) > 64 * 1024:
            raise RuntimeError("unexpected HTTP protocol or result size")
        if response.status == 503 and json.loads(content).get("code") == "busy":
            raise Busy()
        if operation == "update":
            if response.status != 204 or content:
                raise RuntimeError(f"update not acknowledged: HTTP {response.status}, {content[:200]!r}")
            return None
        if response.status != 200 or response.getheader("Content-Type", "").split(";")[0] != "application/sparql-results+json":
            raise RuntimeError(f"query response differs: HTTP {response.status}, {content[:200]!r}")
        return json.loads(content)
    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError) as error:
        # Some peers close while the client is still sending the request.
        # A missing query response is not a proven busy refusal or a sample.
        # A missing update response leaves durability unknown: abort, never retry.
        if operation == "query":
            raise ReadTransportLoss() from error
        raise
    finally:
        connection.close()


def read(port, i, batch):
    query = (f"SELECT ?v ?first ?last {{ GRAPH {HOT} {{ <urn:mix:point:{i}> {VALUE} ?v . "
             f"<urn:mix:epoch:0> {VALUE} ?first . <urn:mix:epoch:{batch - 1}> {VALUE} ?last . }} }}")
    result = http(port, "query", query)
    prefix = "urn:mix:commit:"
    rows = result["results"]["bindings"]
    if result["head"]["vars"] != ["v", "first", "last"] or len(rows) != 1:
        raise AssertionError("point query did not return exactly one snapshot")
    row = rows[0]
    if row.get("v") != {"type": "uri", "value": f"urn:mix:value:{i}"} or row.get("first") != row.get("last"):
        raise AssertionError("wrong stable point or torn transaction")
    epoch = row.get("first", {}).get("value", "")
    if row["first"]["type"] != "uri" or not epoch.startswith(prefix) or not epoch[len(prefix):].isdigit():
        raise AssertionError("invalid commit witness")
    return int(epoch[len(prefix):])


def phase(port, options, *, writable):
    start = {}
    cancelled = Event()
    fixed = options.reads_per_client_second is not None
    span = round(options.seconds * NS)

    def begin_window():
        start["ns"] = perf_counter_ns()
        start["deadline"] = start["ns"] + span

    sync = Barrier(options.readers + int(writable), action=begin_window, timeout=25)

    def work(kind, index):
        samples, service, dispatch = [], [], []
        busy, attempts, observed, missed, ordinal, transport_loss = 0, 0, 0, 0, 0, 0
        rate = options.reads_per_client_second if kind == "read" else options.writes_per_second
        offered = span * rate // NS if fixed else None
        sync.wait()
        try:
            while not cancelled.is_set():
                if fixed:
                    if ordinal == offered:
                        break
                    due, expiry = slot_offsets(kind, index, ordinal, rate, options.readers)
                    scheduled = start["ns"] + due
                    expires = min(start["deadline"], start["ns"] + expiry)
                    while (remaining := scheduled - perf_counter_ns()) > 0:
                        if cancelled.wait(remaining / NS):
                            break
                    if cancelled.is_set():
                        break
                    attempt_started = perf_counter_ns()
                    slot = ordinal
                    ordinal += 1
                    if attempt_started >= expires:
                        # Never send a catch-up burst or silently count an
                        # unavailable client slot as a fast request.
                        missed += 1
                        continue
                else:
                    attempt_started = perf_counter_ns()
                    if attempts >= 2 and attempt_started >= start["deadline"]:
                        break
                    slot, scheduled = attempts, attempt_started
                attempts += 1
                try:
                    if kind == "read":
                        n = (index * 37 + slot * 53) % options.items
                        seen = read(port, n, options.batch)
                        if seen < observed or (not writable and seen != 0):
                            raise AssertionError("reader moved backward or saw a read-only phase write")
                        observed = seen
                    else:
                        k = len(samples)
                        update = (graph_update("DELETE", edits(options.batch, k)) + ";\n" +
                                  graph_update("INSERT", edits(options.batch, k + 1)))
                        # No retry: use the last acknowledged epoch even if
                        # the server explicitly refuses an unexecuted request.
                        http(port, "update", update)
                except Busy:
                    busy += 1
                    continue
                except ReadTransportLoss:
                    if kind != "read":
                        raise
                    transport_loss += 1
                    continue
                completed = perf_counter_ns()
                samples.append(completed - scheduled)
                if fixed:
                    service.append(completed - attempt_started)
                    dispatch.append(attempt_started - scheduled)
        except BaseException:
            cancelled.set()
            raise
        if not cancelled.is_set() and (attempts != len(samples) + busy + transport_loss
                                       or (fixed and attempts + missed != offered)):
            raise AssertionError("workload did not account for every attempt or fixed slot")
        return samples, busy, attempts, observed, perf_counter_ns(), missed, service, dispatch, transport_loss

    n = options.readers + int(writable)
    with ThreadPoolExecutor(max_workers=n) as pool:
        reads = [pool.submit(work, "read", i) for i in range(options.readers)]
        writer = pool.submit(work, "write", 0) if writable else None
        outcomes = [job.result() for job in reads]
        written = writer.result() if writer else ([], 0, 0, 0, start["ns"], 0, [], [], 0)
    if fixed:
        while (remaining := start["deadline"] - perf_counter_ns()) > 0:
            cancelled.wait(remaining / NS)
    if any(not result[0] for result in outcomes):
        raise AssertionError("a read client never completed")
    if writable and len(written[0]) < 2:
        raise AssertionError("mixed phase did not acknowledge two transactions")
    acknowledgments = len(written[0])
    read_samples = [sample for row in outcomes for sample in row[0]]
    top = max(x[3] for x in outcomes)
    if top > acknowledgments:
        raise AssertionError("reader observed an unacknowledged final commit")
    last_completed = max(written[4], *(x[4] for x in outcomes))
    elapsed = (max(last_completed, start["deadline"]) - start["ns"]) / NS if fixed else (last_completed - start["ns"]) / NS
    result = {
        "wall_seconds": round(elapsed, 6),
        "read": {"attempts": sum(x[2] for x in outcomes), "completed": len(read_samples),
                 "busy": sum(x[1] for x in outcomes), "transport_loss": sum(x[8] for x in outcomes),
                 "latency": measure_ms(read_samples, fixed=fixed),
                 "per_second": round(len(read_samples) / elapsed, 3),
                 "highest_observed_commit": top},
        "write": {"attempts": written[2], "commits": acknowledgments, "busy": written[1],
                  "latency": measure_ms(written[0], fixed=fixed),
                  "commits_per_second": round(acknowledgments / elapsed, 3),
                  "inserted_triples_per_second": round(acknowledgments * options.batch / elapsed, 3),
                  "deleted_triples_per_second": round(acknowledgments * options.batch / elapsed, 3)},
    }
    if fixed:
        for kind, rows, rate in (
            ("read", outcomes, options.reads_per_client_second * options.readers),
            ("write", [written], options.writes_per_second if writable else 0),
        ):
            group = result[kind]
            group["offered_per_second"] = rate
            group["missed_before_dispatch"] = sum(row[5] for row in rows)
            group["offered"] = group["attempts"] + group["missed_before_dispatch"]
            group["dispatch_to_completion"] = measure_ms([n for row in rows for n in row[6]], fixed=True)
            group["scheduled_to_dispatch"] = measure_ms([n for row in rows for n in row[7]], fixed=True)
        result["drain_ms"] = round(max(0, last_completed - start["deadline"]) / 1e6, 3)
    return result


def run_profile(binary, work, name, options):
    db = work / name
    native(binary, "dataset-create", db)
    static = [point(i) for i in range(options.items)]
    init = f"CREATE GRAPH {HOT}; CREATE GRAPH {EMPTY}; " + graph_update("INSERT", static + edits(options.batch, 0))
    native(binary, "dataset-update", db, "-", data=init.encode("ascii"))
    # Materialize a common checkpointed starting position without inherited bootstrap WAL.
    native(binary, "dataset-checkpoint", db)
    before = json.loads(native(binary, "dataset-list", db, "--json"))
    initial_wal = json.loads(native(binary, "dataset-health", db))["wal_segments"]
    if initial_wal != 0:
        raise AssertionError("benchmark did not begin with a clean checkpoint")
    fixed = options.reads_per_client_second is not None
    if fixed:
        starting = sorted(native(binary, "dataset-export", db, "nquads").decode("utf-8").splitlines())
        if starting != sorted(f"{row} {HOT} ." for row in static + edits(options.batch, 0)):
            raise AssertionError("unexpected starting RDF")
    with loopback(binary, db, name == "bounded", options) as port:
        # Keep update-capable worker allocation constant between the read-only workload and
        # the mixed workload. The first query is not part of either latency distribution.
        if read(port, 0, options.batch) != 0:
            raise AssertionError("unexpected fixture version")
        idle = phase(port, options, writable=False)
        mixed = phase(port, options, writable=True)
        last = mixed["write"]["commits"]
        if read(port, 0, options.batch) != last:
            raise AssertionError("last acknowledged write is not visible before restart")
    # This is a graceful service stop, not a power-loss simulation. A new native
    # process verifies the full catalog and the exact set of recovered quads.
    current = json.loads(native(binary, "dataset-list", db, "--json"))
    version = current["version"]
    recovered_wal = json.loads(native(binary, "dataset-health", db))["wal_segments"]
    if (before["version"] == version or set(current["graphs"]) != {None, HOT[1:-1], EMPTY[1:-1]}
            or current["next_offset"] is not None):
        raise AssertionError("committed catalog version or graph roster is wrong")
    receipt = json.loads(native(binary, "dataset-verify", db, "--expect-version", version))
    if receipt != {"graphs": 3, "scope": "dataset", "status": "verified", "version": version}:
        raise AssertionError("whole catalog did not verify")
    with loopback(binary, db, False, options, updates=False) as restarted:
        if read(restarted, options.items - 1, options.batch) != last:
            raise AssertionError("restart lost an acknowledged commit")
    actual = sorted(native(binary, "dataset-export", db, "nquads").decode("utf-8").splitlines())
    expected = sorted(f"{line} {HOT} ." for line in static + edits(options.batch, last))
    if actual != expected:
        raise AssertionError("reopened quads differ from acknowledged synthetic edits")
    verified = {"quads": len(actual), "commits": last, "starting_wal_segments": initial_wal,
                "reopened_wal_segments": recovered_wal, "sorted_rdf_sha256": digest_quads(actual)}
    if fixed:
        verified["starting_rdf_sha256"] = digest_quads(starting)
    return {"idle": idle, "mixed": mixed, "verified": verified}


def compare_fixed(profiles):
    standard, bounded = (profiles[name] for name in ("standard", "bounded"))
    left, right = standard["verified"], bounded["verified"]
    equal_start = all(left[key] == right[key] for key in ("starting_rdf_sha256", "starting_wal_segments"))
    if not equal_start:
        raise AssertionError("fixed profiles must share starting RDF and WAL depth")
    same_offered, no_losses = True, True
    for phase_name in ("idle", "mixed"):
        for kind, completed in (("read", "completed"), ("write", "commits")):
            a, b = standard[phase_name][kind], bounded[phase_name][kind]
            same_offered &= a["offered"] == b["offered"] and a["offered_per_second"] == b["offered_per_second"]
            no_losses &= all(group["offered"] == group[completed] for group in (a, b))
    if not same_offered:
        raise AssertionError("fixed profiles did not offer the same requests")
    equal_end = all(left[key] == right[key] for key in ("sorted_rdf_sha256", "reopened_wal_segments"))
    return {"same_offered": same_offered, "same_starting_rdf_and_wal": equal_start,
            "all_offered_completed": no_losses, "same_recovered_rdf_and_wal": equal_end,
            "matched_load": no_losses and equal_end}


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("binary", type=Path)
    p.add_argument("--seconds", type=float, default=15.0, help="per measurement phase and profile")
    p.add_argument("--items", type=int, default=4096, help="static points in the managed named graph")
    p.add_argument("--batch", type=int, default=8, help="triples replaced in each transaction")
    p.add_argument("--readers", type=int, default=4)
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--queue", type=int, default=16)
    p.add_argument("--reverse", action="store_true", help="measure the bounded profile before standard")
    p.add_argument("--smoke", action="store_true", help="tiny real loopback correctness run, not a performance result")
    p.add_argument("--reads-per-client-second", type=int, help="fixed offered reads per second per reader")
    p.add_argument("--writes-per-second", type=int, help="fixed offered durable write batches per second")
    options = p.parse_args()
    fixed = options.reads_per_client_second is not None
    if fixed != (options.writes_per_second is not None):
        p.error("set both fixed offered rates, or leave both unset")
    if options.smoke:
        options.seconds, options.items, options.batch, options.readers, options.workers = .25, 32, 4, 2, 4
        if fixed:
            options.seconds = .75
    if (not 0.2 <= options.seconds <= 60 or not 1 <= options.items <= 65_536
            or not 2 <= options.batch <= 64 or not 1 <= options.readers <= 16
            or not 2 <= options.workers <= 16 or not 0 <= options.queue <= 64):
        p.error("bounded fixture requires seconds 0.2..60, items 1..65536, batch 2..64, readers 1..16, workers 2..16, queue 0..64")
    if fixed and (not 1 <= options.reads_per_client_second <= 250 or not 1 <= options.writes_per_second <= 100
                  or round(options.seconds * NS) * min(options.reads_per_client_second, options.writes_per_second) < 2 * NS):
        p.error("fixed rates must be 1..250 reads per client and 1..100 writes, with at least two slots per active client")
    binary = options.binary.resolve(strict=True)
    sys.path.insert(0, str(ROOT / "python"))
    profiles = ("bounded", "standard") if options.reverse else ("standard", "bounded")
    report = {"format": "triplebit-managed-http-mix-v1", "scope": "single_host_synthetic_loopback",
              "smoke": options.smoke, "profile_order": profiles, "seconds_per_phase": options.seconds,
              "static_points": options.items, "triples_replaced_per_commit": options.batch,
              "readers": options.readers, "mixed_writers": 1, "workers": options.workers,
              "queue": options.queue, "reader": "managed_disk", "platform": platform.platform(),
              "python": platform.python_version(), "cli_sha256": hashlib.sha256(binary.read_bytes()).hexdigest()}
    with TemporaryDirectory(prefix="triplebit-managed-http-mix-") as directory:
        report["profiles"] = {name: run_profile(binary, Path(directory), name, options) for name in profiles}
    if fixed:
        report["format"] = "triplebit-managed-http-fixed-load-v1"
        report["latency_clock"] = "scheduled_slot_to_successful_response"
        report["reads_per_client_second"] = options.reads_per_client_second
        report["writes_per_second"] = options.writes_per_second
        report["comparison"] = compare_fixed(report["profiles"])
        print("Fixed offered HTTP load checked: scheduled slots, refusal accounting, checkpoint and recovered RDF",
              file=sys.stderr)
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()
