"""Compare recorded, durable mixed HTTP traffic with auto WAL maintenance off/on.

Same installed service, starting catalog and offered slots, optionally two
native binaries at the same threshold; verify every
acknowledgment and receipt after reopen. Do not retry unknown write outcomes.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import platform
import secrets
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Barrier, Event
from time import perf_counter_ns, sleep

sys.path.append(str(Path(__file__).resolve().parent))
from benchmark_managed_http_mix import EMPTY, HOT, VALUE, digest_quads, edits, graph_update, ledger_entry, measure_ms, native, point, slot_offsets
from benchmark_managed_maintenance import exact_quads, inventory
from installed_http_crash_receipts import service

NS = 1_000_000_000
BATCH = 8
ROUTE = "/v1/write-receipts"
WAL = "triplebit_managed_wal_maintenance"
MAINT = WAL + "_runs_total"
OVERLAP = "triplebit_protocol_worker_wal_overlap_duration_seconds"


def host():
    data = {"load_average": os.getloadavg(), "platform": platform.platform(),
            "affinity": sorted(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else None}
    for name in ("cpu.max", "cpu.stat", "memory.max"):
        path = Path("/sys/fs/cgroup") / name
        if path.is_file():
            data[name] = path.read_text().strip()
    return data


def run(binary, launcher, root, args):
    from triplebit_http import __file__ as wheel_module
    assert Path(wheel_module).is_relative_to(sys.prefix)
    assert launcher.parent.resolve() == (Path(sys.prefix) / "bin").resolve()
    seed = root / "seed"
    points = [point(i) for i in range(args.items)]
    noise = {}
    # Optional graph-local compound query workload, with exact proof of
    # every unrelated graph as well as the transaction witnesses.
    if args.compound_unrelated:
        points += ['<urn:mix:check> <urn:mix:quantity> "10"^^<http://www.w3.org/2001/XMLSchema#integer>',
                   '<urn:mix:check> <urn:mix:date> "2026-12-22"^^<http://www.w3.org/2001/XMLSchema#date>']
        for i in range(args.compound_unrelated):
            name = f"<urn:mix:unrelated:{i}>"
            noise[name] = [f"<urn:mix:noise:{i}:{j}> {VALUE} <urn:mix:noise-value:{j}>"
                           for j in range(args.noise_size)]

    def roster(binary, dataset):
        if not noise:
            return inventory(binary, dataset)
        view = json.loads(native(binary, "dataset-list", dataset, "--json", "--limit", "100"))
        assert set(view["graphs"]) == {None, HOT[1:-1], EMPTY[1:-1], *(g[1:-1] for g in noise)}
        assert view["next_offset"] is None
        return view["version"]

    # Large fixture proof is outside the offered-load window. Permit more
    # time for full export/verification, never replace it with sampling.
    def offline_native(binary, *command):
        if args.items <= 65536:
            return native(binary, *command)
        return subprocess.run([binary, *command], check=True,
                              stdout=subprocess.PIPE, timeout=300).stdout

    def prove(binary, dataset, rows):
        if not noise and args.items <= 65536:
            return exact_quads(binary, dataset, rows)
        observed = sorted(offline_native(binary, "dataset-export", dataset, "nquads").decode().splitlines())
        expected = sorted([f"{t} {HOT} ." for t in rows] +
                          [f"{t} {g} ." for g, triples in noise.items() for t in triples])
        assert observed == expected, "reopened RDF differs, including unrelated graphs"
        return {"quads": len(observed), "sorted_rdf_sha256": digest_quads(observed)}

    native(binary, "dataset-create", seed)
    # Keep the untimed seed update bounded for larger fixtures. Preserve
    # the original one-update setup at the historical 65,536-point limit.
    if args.items <= 65536:
        native(binary, "dataset-update", seed, "-", data=(
            f"CREATE GRAPH {HOT}; CREATE GRAPH {EMPTY}; " + graph_update("INSERT", points + edits(BATCH, 0))).encode("ascii"))
    else:
        native(binary, "dataset-update", seed, "-", data=(
            f"CREATE GRAPH {HOT}; CREATE GRAPH {EMPTY}; " + graph_update("INSERT", edits(BATCH, 0))).encode("ascii"))
        for offset in range(0, len(points), 65536):
            native(binary, "dataset-update", seed, "-", data=graph_update("INSERT", points[offset:offset + 65536]).encode("ascii"))
            native(binary, "dataset-checkpoint", seed, "--memory-mib", "64")
    for name, triples in noise.items():
        native(binary, "dataset-update", seed, "-", data=(
            f"CREATE GRAPH {name}; INSERT DATA {{ GRAPH {name} {{ " +
            " .\n".join(triples) + " . } }").encode("ascii"))
    native(binary, "dataset-checkpoint", seed, "--memory-mib", "64")
    if args.items > 65536:
        offline_native(binary, "dataset-vacuum", seed)
    if args.receipt_limit != 1024:
        native(binary, "dataset-write-receipt-limit", seed, str(args.receipt_limit))
    start_version = roster(binary, seed)
    start_proof = prove(binary, seed, points + edits(BATCH, 0))
    auth = root / "auth.json"
    token, operator = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    fd = os.open(auth, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as stream:
        json.dump({"version": 1, "tokens": [
            {"role": role, "sha256": hashlib.sha256(value.encode()).hexdigest()}
            for role, value in (("write", token), ("operator", operator))]}, stream)

    def call(port, method, path, data=None, kind=None, key=None, credential=token):
        headers = {"Authorization": f"Bearer {credential}", "Connection": "close"}
        if kind:
            headers["Content-Type"] = "application/sparql-" + kind
        if kind == "query":
            headers["Accept"] = "application/sparql-results+json"
        if key:
            headers["X-TripleBit-Write-ID"] = key
        conn = HTTPConnection("127.0.0.1", port, timeout=30)
        try:
            conn.request(method, path, data, headers)
            reply = conn.getresponse()
            body = reply.read(65537)
            assert len(body) <= 65536 and reply.getheader("X-TripleBit-API-Version") == "1"
            return reply.status, body
        finally:
            conn.close()

    def query(port, i):
        sparql = (f"SELECT ?v ?first ?last {{ GRAPH {HOT} {{ <urn:mix:point:{i}> {VALUE} ?v . "
                  f"<urn:mix:epoch:0> {VALUE} ?first . <urn:mix:epoch:{BATCH - 1}> {VALUE} ?last . ")
        if noise:
            sparql += ('<urn:mix:check> <urn:mix:quantity> ?q ; <urn:mix:date> ?date . '
                       'FILTER(?q >= 10 && ?q <= 10 && '
                       '?date >= "2026-12-01"^^<http://www.w3.org/2001/XMLSchema#date>) ')
        sparql += "} }"
        status, raw = call(port, "POST", "/v1/sparql", sparql.encode("ascii"), "query")
        if status == 503 and json.loads(raw)["code"] == "busy":
            return None
        assert status == 200, (status, raw)
        response = json.loads(raw)
        rows = response["results"]["bindings"]
        assert response["head"]["vars"] == ["v", "first", "last"] and len(rows) == 1
        row = rows[0]
        assert row["v"] == {"type": "uri", "value": f"urn:mix:value:{i}"} and row["first"] == row["last"], row
        prefix = "urn:mix:commit:"
        term = row["first"]
        assert term["type"] == "uri" and term["value"].startswith(prefix), row
        return int(term["value"][len(prefix):])

    def update(port, n):
        payload = (graph_update("DELETE", edits(BATCH, n - 1)) + "; " +
                   graph_update("INSERT", edits(BATCH, n) + [ledger_entry(n)])).encode("ascii")
        status, raw = call(port, "POST", "/v1/sparql", payload, "update", f"{n:032x}")
        if status == 204:
            assert not raw
            return "confirmed"
        if status == 503 and json.loads(raw)["code"] == "busy":
            return "busy"
        if status == 409 and json.loads(raw)["code"] == "conflict":
            assert json.loads(raw)["write_outcome"] == "not_committed", raw
            return "conflict"
        raise AssertionError((status, raw))

    def metrics(port):
        code, raw = call(port, "GET", "/v1/metrics", credential=operator)
        assert code == 200
        return {name: float(value) for line in raw.decode().splitlines()
                if line.startswith((MAINT, WAL + "_active", WAL + "_duration_seconds", OVERLAP))
                for name, value in [line.rsplit(" ", 1)]}

    def depth(binary, db):
        return json.loads(native(binary, "dataset-health", db))["wal_segments"]

    def usage(port):
        code, raw = call(port, "GET", ROUTE)
        assert code == 200
        return json.loads(raw)["used"]

    def arm(binary, db, threshold, mode):
        enabled = threshold is not None
        assert roster(binary, db) == start_version and prove(binary, db, points + edits(BATCH, 0)) == start_proof
        common = ("--workers", "4", "--memory-mib", "64", "--timeout-ms", "15000")
        if mode in ("named-scope", "named-reuse") or args.reuse_both_binaries:
            common += ("--dataset-scope-named-reads",)
        if mode == "named-reuse" or args.reuse_both_binaries:
            common += ("--dataset-reuse-named-reads",)
        maintenance = ("--dataset-auto-wal-compact-segments", str(threshold),
                       "--dataset-auto-wal-compact-interval-ms", "1000",
                       "--dataset-auto-wal-compact-timeout-ms", "5000") if enabled else ()
        if mode == "publication-retry":
            maintenance += ("--dataset-auto-wal-publication-retry-ms", str(args.compare_publication_retry_ms))
        with service(launcher, binary, db, auth, True, extra_flags=common + maintenance) as (_, port):
            assert query(port, 0) == 0 and usage(port) == 0
            depth_before, counts_before = depth(binary, db), metrics(port)
            assert depth_before == 0
            before_host = host()
            times = {}
            stop = Event()

            def start():
                times["start"] = perf_counter_ns()

            barrier = Barrier(args.readers + 1, action=start, timeout=25)

            def client(kind, index, rate):
                barrier.wait()
                n, attempted, missed, busy, conflict, lost = 0, 0, 0, 0, 0, 0
                latency, service_times, dispatch, observations = [], [], [], []
                offered = args.seconds * rate
                try:
                    for ordinal in range(offered):
                        if stop.is_set():
                            raise RuntimeError("peer aborted workload")
                        offset, expires = slot_offsets(kind, index, ordinal, rate, args.readers)
                        start_ns = times["start"]
                        scheduled = start_ns + offset
                        remaining = scheduled - perf_counter_ns()
                        if remaining > 0:
                            stop.wait(remaining / NS)
                        now = perf_counter_ns()
                        if now >= min(start_ns + expires, start_ns + args.seconds * NS):
                            missed += 1
                            continue
                        attempted += 1
                        try:
                            if kind == "write":
                                outcome = update(port, n + 1)
                                if outcome == "busy":
                                    busy += 1
                                    continue
                                if outcome == "conflict":
                                    conflict += 1
                                    continue
                                n += 1
                            else:
                                epoch = query(port, (index * 53 + ordinal * 67) % args.items)
                                if epoch is None:
                                    busy += 1
                                    continue
                                assert epoch >= n, (index, n, epoch)
                                n = epoch
                                observations.append(epoch)
                        except (OSError, HTTPException):
                            # Only a read can be safely abandoned on a lost response.
                            if kind == "write":
                                raise
                            lost += 1
                            continue
                        done = perf_counter_ns()
                        latency.append(done - scheduled)
                        service_times.append(done - now)
                        dispatch.append(now - scheduled)
                except BaseException as exc:
                    print(f"{mode} {kind} client {index}: {exc!r}", file=sys.stderr, flush=True)
                    stop.set()
                    raise
                assert offered == attempted + missed
                assert attempted == len(latency) + busy + conflict + lost
                return {"offered": offered, "attempted": attempted, "missed": missed, "busy": busy,
                        "conflict": conflict, "transport_lost": lost, "completed": len(latency),
                        "last_epoch": n, "latency_ns": latency, "service_ns": service_times,
                        "dispatch_ns": dispatch, "observations": observations}

            with ThreadPoolExecutor(max_workers=args.readers + 1) as pool:
                readers = [pool.submit(client, "read", i, args.read_rate) for i in range(args.readers)]
                writer = pool.submit(client, "write", 0, args.write_rate)
                read_results = [future.result() for future in readers]
                written = writer.result()
            last = written["last_epoch"]
            assert last == written["completed"] and last >= 2
            assert all(r["completed"] and all(0 <= e <= last for e in r["observations"]) for r in read_results)
            # Scrape before the post-window verification queries so their
            # worker calls do not enter the overlap histograms.
            counts_after = metrics(port)
            after_host = host()
            assert query(port, args.items - 1) == last and usage(port) == last
            depth_after = depth(binary, db)

        proven = prove(binary, db, points + edits(BATCH, last) + [ledger_entry(k) for k in range(1, last + 1)])
        version = roster(binary, db)
        assert json.loads(offline_native(binary, "dataset-verify", db, "--expect-version", version)) == {
            "graphs": 3 + len(noise), "scope": "dataset", "status": "verified", "version": version}
        with service(launcher, binary, db, auth, True, extra_flags=common) as (_, port):
            assert query(port, 0) == last and usage(port) == last
            for n in range(1, last + 1):
                code, raw = call(port, "GET", f"{ROUTE}/{n:032x}")
                record = json.loads(raw)
                assert (code, record["status"], record["inserted"], record["deleted"]) == (200, "committed", 9, 8)
            assert roster(binary, db) == version
        final_depth = depth(binary, db)
        if not enabled:
            assert final_depth == last

        def summarize(results):
            return {**{k: sum(r[k] for r in results)
                       for k in ("offered", "attempted", "missed", "busy", "conflict", "transport_lost", "completed")},
                    **{name: measure_ms([s for r in results for s in r[key]], fixed=True)
                       for key, name in (("latency_ns", "scheduled_to_complete"), ("service_ns", "dispatch_to_complete"),
                                         ("dispatch_ns", "scheduled_to_dispatch"))}}
        delta = {k: int(counts_after[k] - counts_before.get(k, 0)) for k in counts_after if k.startswith(MAINT)}
        assert delta.get(f'{MAINT}{{result="failed"}}', 0) == 0
        observation = None
        if WAL + "_active" in counts_before and WAL + "_active" in counts_after:
            observation = {
                "active_at_start": int(counts_before[WAL + "_active"]),
                "active_at_end": int(counts_after[WAL + "_active"]),
                "completed_attempts": int(counts_after[WAL + "_duration_seconds_count"] -
                                          counts_before[WAL + "_duration_seconds_count"]),
                "completed_elapsed_seconds": counts_after[WAL + "_duration_seconds_sum"] -
                                             counts_before[WAL + "_duration_seconds_sum"],
                "worker_partition": {k: counts_after[k] - counts_before.get(k, 0)
                                     for k in counts_after if k.startswith(OVERLAP)}}
            assert observation["completed_attempts"] == sum(delta.values())
        return {"mode": mode, "threshold": threshold, "start_version": start_version,
                "start_rdf": start_proof, "read": summarize(read_results), "write": summarize([written]),
                "maintained": delta, "depth_before": depth_before, "depth_at_end": depth_after,
                "depth_reopened": final_depth, "reopened": proven, "receipts_verified": last,
                "host_start": before_host, "host_end": after_host, "maintenance_observation": observation}

    baseline, candidate = args.baseline_threshold, args.threshold
    if args.compare_publication_retry_ms:
        baseline = candidate
        variants = ((binary, baseline, "immediate-defer"), (binary, candidate, "publication-retry"))
    elif args.compare_named_reuse:
        baseline = candidate
        variants = ((binary, baseline, "unscoped"), (binary, candidate, "named-reuse"))
    elif args.compare_named_scope:
        baseline = candidate
        variants = ((binary, baseline, "unscoped"), (binary, candidate, "named-scope"))
    elif args.baseline_binary is not None:
        baseline = candidate
        variants = ((args.baseline_binary.resolve(), baseline, "baseline-binary"),
                    (binary, candidate, "candidate-binary"))
    else:
        variants = ((binary, baseline, "off" if baseline is None else f"auto-{baseline}"),
                    (binary, candidate, "auto" if baseline is None else f"auto-{candidate}"))
    for trial, order in enumerate((variants, tuple(reversed(variants)))):
        arms = []
        for arm_binary, threshold, mode in order:
            db = root / f"{trial}-{mode}"
            shutil.copytree(seed, db)
            result = arm(arm_binary, db, threshold, mode)
            arms.append(result)
            print(json.dumps({"type": "arm", "trial": trial, **result}, sort_keys=True), flush=True)
            shutil.rmtree(db)
        matched = all(a["read"]["offered"] == a["read"]["completed"] and
                      a["write"]["offered"] == a["write"]["completed"] for a in arms)
        same = arms[0]["reopened"] == arms[1]["reopened"]
        print(json.dumps({"type": "pair", "trial": trial, "matched": matched and same,
                          "all_offered_completed": matched, "same_reopened_rdf": same}, sort_keys=True), flush=True)
    print(json.dumps({"type": "final", "binary_sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
                      "items": args.items, "compound_unrelated": len(noise), "noise_size": args.noise_size if noise else 0, "seconds": args.seconds, "readers": args.readers,
                      "read_rate": args.read_rate, "write_rate": args.write_rate, "trials": 2,
                      "receipt_limit": args.receipt_limit,
                      "baseline_threshold": baseline, "threshold": candidate,
                      "compare_named_reuse": args.compare_named_reuse,
                      "compare_named_scope": args.compare_named_scope,
                      "compare_publication_retry_ms": args.compare_publication_retry_ms,
                      "reuse_both_binaries": args.reuse_both_binaries,
                      "baseline_binary_sha256": hashlib.sha256(variants[0][0].read_bytes()).hexdigest()}, sort_keys=True), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary", type=Path)
    p.add_argument("launcher", type=Path)
    p.add_argument("--items", type=int, default=65536)
    p.add_argument("--seconds", type=int, default=60)
    p.add_argument("--readers", type=int, default=2)
    p.add_argument("--read-rate", type=int, default=6)
    p.add_argument("--write-rate", type=int, default=2)
    p.add_argument("--receipt-limit", type=int, choices=(1024,4096), default=1024)
    p.add_argument("--threshold", type=int, default=8, help="candidate automatic-compaction WAL threshold")
    p.add_argument("--baseline-threshold", type=int, help="compare two enabled thresholds instead of off/on")
    p.add_argument("--baseline-binary", type=Path, help="compare an older native binary at the candidate threshold")
    p.add_argument("--compare-publication-retry-ms", type=int,
                   help="compare immediate maintenance deferral against bounded retry at the same WAL threshold")
    p.add_argument("--compare-named-reuse", action="store_true",
                   help="compare unscoped reads vs opt-in scoped named replay reuse at the same WAL threshold")
    p.add_argument("--compare-named-scope", action="store_true",
                   help="compare unscoped reads vs scoped named reads without replay reuse")
    p.add_argument("--reuse-both-binaries", action="store_true",
                   help="enable identical named scope and replay reuse for both compared native binaries")
    p.add_argument("--compound-unrelated", type=int, default=0,
                   help="compound scalar-filter queries and N unrelated named graphs")
    p.add_argument("--noise-size", type=int, default=1024, help="triples per unrelated graph")
    a = p.parse_args()
    if not 0 <= a.compound_unrelated <= 64 or not 1 <= a.noise_size <= 1024:
        p.error("bounded unrelated graph fixture: 0..64 graphs, 1..1024 triples")
    if a.compare_publication_retry_ms is not None and (
            not 1 <= a.compare_publication_retry_ms <= 1000 or a.compare_named_reuse or a.compare_named_scope or
            a.baseline_binary is not None or a.baseline_threshold is not None or a.reuse_both_binaries):
        p.error("publication retry comparison requires 1..1000 ms and no other comparison mode")
    if a.compound_unrelated and not (a.compare_named_scope or a.compare_named_reuse):
        p.error("compound workload requires a named scope/reuse comparison")
    if a.compare_named_reuse and a.compare_named_scope:
        p.error("select only one configuration comparison")
    if (a.compare_named_reuse or a.compare_named_scope) and (a.baseline_binary is not None or a.baseline_threshold is not None):
        p.error("named configuration comparison uses the same binary and threshold")
    if a.reuse_both_binaries and a.baseline_binary is None:
        p.error("reuse-both-binaries requires --baseline-binary")
    if a.baseline_binary is not None and a.baseline_threshold is not None:
        p.error("binary comparison uses the same threshold; omit --baseline-threshold")
    if not 2 <= a.threshold <= 4096 or (a.baseline_threshold is not None and
            (not 2 <= a.baseline_threshold <= 4096 or a.baseline_threshold == a.threshold)):
        p.error("thresholds must be distinct in 2..4096 (or omit baseline to compare off/on)")
    if not (64 <= a.items <= 1000000 and 5 <= a.seconds <= 60 and 1 <= a.readers <= 4 and
            1 <= a.read_rate <= 20 and 1 <= a.write_rate <= 20 and
            a.seconds * a.write_rate <= a.receipt_limit):
        p.error("bounded synthetic fixture only")
    with TemporaryDirectory(prefix="triplebit-recorded-wal-mix-") as tmp:
        run(a.binary.resolve(), a.launcher.absolute(), Path(tmp), a)
