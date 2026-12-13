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


def measure_ms(samples):
    if not samples:
        return None
    ordered = sorted(samples)
    return {f"p{p}_ms": round(ordered[math.ceil(len(ordered) * p / 100) - 1] / 1e6, 3)
            for p in (50, 95, 99)}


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

    def begin_window():
        start["ns"] = perf_counter_ns()
        start["deadline"] = start["ns"] + int(options.seconds * NS)

    sync = Barrier(options.readers + int(writable), action=begin_window, timeout=25)

    def work(kind, index):
        samples, busy, attempts, observed = [], 0, 0, 0
        sync.wait()
        try:
            while not cancelled.is_set() and (attempts < 2 or perf_counter_ns() < start["deadline"]):
                attempt_started = perf_counter_ns()
                attempts += 1
                try:
                    if kind == "read":
                        n = (index * 37 + (attempts - 1) * 53) % options.items
                        seen = read(port, n, options.batch)
                        if seen < observed or (not writable and seen != 0):
                            raise AssertionError("reader moved backward or saw a read-only phase write")
                        observed = seen
                    else:
                        k = len(samples)
                        update = (graph_update("DELETE", edits(options.batch, k)) + ";\n" +
                                  graph_update("INSERT", edits(options.batch, k + 1)))
                        # Both profiles submit one identical durable graph update per request.
                        http(port, "update", update)
                except Busy:
                    busy += 1
                    continue
                samples.append(perf_counter_ns() - attempt_started)
        except BaseException:
            cancelled.set()
            raise
        return samples, busy, attempts, observed, perf_counter_ns()

    n = options.readers + int(writable)
    with ThreadPoolExecutor(max_workers=n) as pool:
        reads = [pool.submit(work, "read", i) for i in range(options.readers)]
        writer = pool.submit(work, "write", 0) if writable else None
        outcomes = [job.result() for job in reads]
        written = writer.result() if writer else ([], 0, 0, 0, start["ns"])
    if any(not result[0] for result in outcomes):
        raise AssertionError("a read client never completed")
    if writable and len(written[0]) < 2:
        raise AssertionError("mixed phase did not acknowledge two transactions")
    acknowledgments = len(written[0])
    read_samples = [x for group, _, _, _, _ in outcomes for x in group]
    top = max(x[3] for x in outcomes)
    if top > acknowledgments:
        raise AssertionError("reader observed an unacknowledged final commit")
    elapsed = (max(written[4], *(x[4] for x in outcomes)) - start["ns"]) / NS
    return {
        "wall_seconds": round(elapsed, 6),
        "read": {"attempts": sum(x[2] for x in outcomes), "completed": len(read_samples),
                 "busy": sum(x[1] for x in outcomes), "latency": measure_ms(read_samples),
                 "per_second": round(len(read_samples) / elapsed, 3),
                 "highest_observed_commit": top},
        "write": {"attempts": written[2], "commits": acknowledgments, "busy": written[1],
                  "latency": measure_ms(written[0]),
                  "commits_per_second": round(acknowledgments / elapsed, 3),
                  "inserted_triples_per_second": round(acknowledgments * options.batch / elapsed, 3),
                  "deleted_triples_per_second": round(acknowledgments * options.batch / elapsed, 3)},
    }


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
    return {"idle": idle, "mixed": mixed, "verified": {"quads": len(actual), "commits": last,
            "starting_wal_segments": initial_wal, "reopened_wal_segments": recovered_wal,
            "sorted_rdf_sha256": hashlib.sha256(("\n".join(actual) + "\n").encode()).hexdigest()}}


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
    options = p.parse_args()
    if options.smoke:
        options.seconds, options.items, options.batch, options.readers, options.workers = .25, 32, 4, 2, 4
    if (not 0.2 <= options.seconds <= 60 or not 1 <= options.items <= 65_536
            or not 2 <= options.batch <= 64 or not 1 <= options.readers <= 16
            or not 2 <= options.workers <= 16 or not 0 <= options.queue <= 64):
        p.error("bounded fixture requires seconds 0.2..60, items 1..65536, batch 2..64, readers 1..16, workers 2..16, queue 0..64")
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
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()
