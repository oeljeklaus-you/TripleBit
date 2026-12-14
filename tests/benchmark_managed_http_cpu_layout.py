#!/usr/bin/env python3
"""Compare local managed HTTP worker CPU placement without changing the service."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
from shutil import copytree
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Barrier, Lock, get_ident
from time import monotonic
from zipfile import ZipFile

import benchmark_managed_http_mix as mix
from benchmark_managed_maintenance import exact_quads, inventory
from benchmark_managed_wal_mixed import make_seed, manifest, sha, wal_segments


def topology(cpus):
    if not sys.platform.startswith("linux") or not hasattr(os, "sched_getaffinity"):
        raise ValueError("this opt-in probe requires Linux affinity and procfs")
    if len(set(cpus)) != 3 or not set(cpus) <= os.sched_getaffinity(0):
        raise ValueError("choose three distinct, available read, write and control CPUs")
    result = {}
    for record in Path("/proc/cpuinfo").read_text().split("\n\n"):
        row = dict(tuple(p.strip() for p in line.split(":", 1))
                   for line in record.splitlines() if ":" in line)
        if row.get("processor", "").isdigit() and int(row["processor"]) in cpus:
            index = int(row["processor"])
            for key in ("physical id", "core id"):
                if key not in row:
                    sysfs = "physical_package_id" if key == "physical id" else "core_id"
                    try:
                        row[key] = Path(f"/sys/devices/system/cpu/cpu{index}/topology/{sysfs}").read_text().strip()
                    except OSError as error:
                        raise ValueError("could not confirm Linux CPU topology") from error
            result[index] = [row["physical id"], row["core id"]]
    if len(result) != 3 or len(set(map(tuple, result.values()))) != 3:
        raise ValueError("these CPUs are not reported as three separate guest cores")
    return result


def capacity(read_cpu, write_cpu, latch):
    # Short preflight only; never part of a measured database window.
    code = """import json, os, sys, time
from pathlib import Path
os.sched_setaffinity(0, {int(sys.argv[1])})
while not Path(sys.argv[2]).exists():
    time.sleep(.002)
start = time.monotonic()
cpu = time.process_time()
while time.monotonic() - start < 1.25:
    pass
print(json.dumps([list(os.sched_getaffinity(0)), time.process_time() - cpu]))
"""
    args = lambda cpu: [sys.executable, "-c", code, str(cpu), str(latch)]
    with subprocess.Popen(args(read_cpu), stdout=subprocess.PIPE) as reader:
        with subprocess.Popen(args(write_cpu), stdout=subprocess.PIPE) as writer:
            start = monotonic()
            latch.touch()
            try:
                read, write = [json.loads(p.communicate(timeout=8)[0]) for p in (reader, writer)]
            finally:
                for child in (reader, writer):
                    if child.poll() is None:
                        child.kill()
            elapsed = monotonic() - start
            if (reader.returncode or writer.returncode or read[0] != [read_cpu] or write[0] != [write_cpu]
                    or (read[1] + write[1]) / elapsed < 1.5):
                raise ValueError("preflight did not demonstrate simultaneous CPU capacity")
    return {"elapsed_s": elapsed, "child_cpu_s": [read[1], write[1]]}


def release_identity(options, server):
    with ZipFile(options.wheel) as wheel:
        names = [name for name in wheel.namelist()
                 if name.startswith("triplebit_http/") and name.endswith(".py")]
        root = Path(server.__file__).resolve().parent.parent
        if not names or any((root / name).read_bytes() != wheel.read(name) for name in names):
            raise ValueError("install the matching Python release wheel before running this probe")
    binary = sha(options.binary)
    if options.binary_sha256 and binary != options.binary_sha256.lower():
        raise ValueError("native release binary digest does not match")
    return {"binary_sha256": binary, "wheel_sha256": sha(options.wheel),
            "python_release": version("triplebit-http"), "adapter_sha256": sha(Path(server.__file__)),
            "checked_python_sources": len(names)}


def child_state(pid):
    # /proc/<pid>/stat fields start with field 3 after the command's closing paren.
    stat = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
    return {"cpu": sorted(os.sched_getaffinity(pid)), "last_cpu": int(stat[36]),
            "cpu_ticks": int(stat[11]) + int(stat[12])}


def dist(values):
    total = [round(value * 1_000_000_000) for value in values]
    return {"samples": len(total), "latency": mix.measure_ms(total, fixed=True),
            "max_ms": round(max(total) / 1e6, 4) if total else None}


def full_load(measured, seconds, reads_per_second, mixed):
    expected = range(1, seconds + 1) if mixed else range(0)
    read, write = measured["read"], measured["write"]
    return (read["completed"] == read["offered"] == reads_per_second * seconds
            and write["commits"] == write["offered"] == len(expected)
            and write["acknowledged_epochs"] == list(expected)
            and all(not group.get(k, 0) for group in (read, write)
                    for k in ("missed_before_dispatch", "busy", "transport_loss", "conflicts")))


def profile(server, label, seed, db, start_manifest, options, points):
    mixed = label != "idle"
    read_cpu, write_cpu, _ = options.cpus
    placement = {False: read_cpu, True: write_cpu if label == "split" else read_cpu}
    copytree(seed, db)
    if manifest(db) != start_manifest:
        raise AssertionError("starting catalog copies differ")
    original = server.Endpoint
    captured, holders, audit = [], [], {}
    guard = Lock()
    warm_readers = Barrier(options.readers, timeout=15)

    class PlacedEndpoint(original):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            holders.append(self)
            self.warming = True
            self.measuring = False
            record = self.metrics.protocol_worker_stats

            def capture(update, queued, service):
                record(update, queued, service)
                if self.measuring:
                    with guard:
                        captured.append((bool(update), queued, service, monotonic()))
            self.metrics.protocol_worker_stats = capture

        def _dispatch(self, update, body, output, control, scoped, queued_at):
            wanted = {placement[bool(update)]}
            parent = os.sched_getaffinity(0)
            if self.warming and not update:
                warm_readers.wait()
            try:
                # The executor thread's native child inherits its affinity.
                os.sched_setaffinity(0, wanted)
                result = super()._dispatch(update, body, output, control, scoped, queued_at)
                with self._child_lock:
                    child = self._children[get_ident()]
                state = child_state(child.pid)
                if state["cpu"] != sorted(wanted) or state["last_cpu"] not in wanted:
                    raise AssertionError("native worker did not remain on the assigned CPU")
                with guard:
                    record = {"role": "write" if update else "read", "cpu": state["cpu"]}
                    if audit.setdefault(child.pid, record) != record:
                        raise AssertionError("a measured worker switched roles or CPUs")
                return result
            finally:
                os.sched_setaffinity(0, parent)

        def engine_states(self):
            with self._child_lock:
                return {p.pid: child_state(p.pid) for p in self._children.values()}

    binary = options.binary
    base = exact_quads(binary, db, points + mix.edits(options.batch, 0))
    before = inventory(binary, db)
    if wal_segments(binary, db) != options.depth:
        raise AssertionError("starting WAL must match the requested depth")
    server.Endpoint = PlacedEndpoint
    try:
        with mix.loopback(binary, db, True, options) as port:
            read = lambda index: mix.read(port, index, options.batch, named_read=True)
            with ThreadPoolExecutor(max_workers=options.readers) as pool:
                if list(pool.map(read, range(options.readers))) != [0] * options.readers:
                    raise AssertionError("did not start at the seed epoch")
            endpoint = holders[0]
            endpoint.warming = False
            if mixed:
                mix.http(port, "update", mix.graph_update(
                    "DELETE", ["<urn:probe:absent> <urn:probe:p> <urn:probe:o>"]))
            if inventory(binary, db) != before or wal_segments(binary, db) != options.depth:
                raise AssertionError("warming unexpectedly published a write")
            first = endpoint.engine_states()
            endpoint.measuring = True
            # Empty maintenance plan enables receipts, not checkpoints.
            measured = mix.phase(port, options, writable=mixed, maintenance_plan=())
            endpoint.measuring = False
            final = endpoint.engine_states()
            if first.keys() != final.keys() or set(final) != set(audit):
                raise AssertionError("native workers changed mid-window")
            epochs = measured["write"]["acknowledged_epochs"]
            last = epochs[-1] if epochs else 0
            if read(11) != last:
                raise AssertionError("acknowledged epoch was not visible when the window ended")
            for pid in final:
                audit[pid]["cpu_ticks"] = final[pid]["cpu_ticks"] - first[pid]["cpu_ticks"]
    finally:
        server.Endpoint = original

    head = inventory(binary, db)
    receipt = json.loads(mix.native(binary, "dataset-verify", db, "--expect-version", head))
    if receipt != {"graphs": 3, "scope": "dataset", "status": "verified", "version": head}:
        raise AssertionError("reopened graph roster/index verification failed")
    if ((head != before) != bool(epochs) or wal_segments(binary, db) != options.depth + len(epochs)
            or (not mixed and manifest(db) != start_manifest)):
        raise AssertionError("catalog/WAL does not match acknowledged updates")
    with mix.loopback(binary, db, True, options, updates=False) as port:
        if mix.read(port, options.items - 1, options.batch, named_read=True) != last:
            raise AssertionError("fresh read-only endpoint did not see last acknowledged write")
    reopened = exact_quads(binary, db, points + mix.edits(options.batch, last) + [
        mix.ledger_entry(x) for x in epochs
    ])
    # Preserve a counterexample, but don't compare latency at unequal completion.
    matched = full_load(measured, options.seconds,
                        options.readers * options.reads_per_client_second, mixed)
    if not captured:
        raise AssertionError("no worker measurements")
    ends = min(end - queued - service for _, queued, service, end in captured)
    samples = [(writing, queue, service, end - ends) for writing, queue, service, end in captured]
    write_windows = [(end - service, end) for writing, _, service, end in samples if writing]
    stages = {}
    for group in ("read", "write", "read_overlaps_write", "read_without_overlap"):
        rows = [(q, s) for w, q, s, end in samples if (
            w if group == "write" else not w if group == "read" else
            not w and any(end > a and end - s < b for a, b in write_windows) == (group == "read_overlaps_write")
        )]
        stages[group] = {"worker_queue": dist([q for q, _ in rows]),
                         "worker_service": dist([s for _, s in rows])}
    if matched and (stages["read"]["worker_service"]["samples"] != measured["read"]["completed"]
                    or stages["write"]["worker_service"]["samples"] != len(epochs)):
        raise AssertionError("missing worker observations at equal load")
    return {"placement": {"read": placement[False], "write": placement[True]}, "complete_load": matched,
            "seed_rdf": base, "reopened_rdf": reopened, "ending_wal": options.depth + len(epochs),
            "measured": measured, "stages": stages, "worker_audit": audit,
            "worker_samples_write_queue_s_service_s_end_s": samples}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--binary-sha256", help="expected digest from the matching release")
    parser.add_argument("--cpus", nargs=3, metavar=("READ", "WRITE", "CONTROL"), required=True, type=int)
    parser.add_argument("--smoke", action="store_true", help="small correctness-only run, not timing evidence")
    options = parser.parse_args()
    try:
        cpu_topology = topology(options.cpus)
        options.binary = options.binary.resolve(strict=True)
        options.wheel = options.wheel.resolve(strict=True)
        from triplebit_http import server
        release = release_identity(options, server)
        with TemporaryDirectory(prefix="triplebit-cpu-placement-") as tmp:
            root = Path(tmp)
            preflight = capacity(*options.cpus[:2], root / "go")
            parent_mask = os.sched_getaffinity(0)
            try:
                os.sched_setaffinity(0, {options.cpus[2]})
                options.items, options.depth, options.seconds = (64, 8, 4) if options.smoke else (16384, 512, 30)
                options.readers, options.workers, options.queue, options.batch = 3, 4, 16, 8
                options.reads_per_client_second, options.writes_per_second = 2, 1
                options.named_read = True
                points = [mix.point(i) for i in range(options.items)]
                seed = root / "seed"
                make_seed(options.binary, seed, points, options)
                initial = manifest(seed)
                orders = [("idle", "shared", "split"), ("split", "shared", "idle")]
                if options.smoke:
                    orders = orders[:1]
                output = {"format": "triplebit-cpu-placement-v1", "smoke": options.smoke, "release": release,
                          "cpu_ids_read_write_control": options.cpus, "guest_package_core_ids": cpu_topology,
                          "capacity_preflight": preflight, "seconds_per_case": options.seconds,
                          "worker_ticks_per_second": os.sysconf("SC_CLK_TCK"), "starting_wal": options.depth,
                          "static_points": options.items, "seed_byte_manifest_sha256": hashlib.sha256(
                              json.dumps(initial, sort_keys=True).encode()).hexdigest(), "rounds": []}
                for i, order in enumerate(orders):
                    results = {}
                    for label in order:
                        db = root / f"{i}-{label}"
                        results[label] = profile(server, label, seed, db, initial, options, points)
                        if manifest(seed) != initial:
                            raise AssertionError("untouched synthetic seed changed")
                    output["rounds"].append({"order": order, "profiles": results})
                arms = [q for trial in output["rounds"] for q in trial["profiles"].values()]
                full = all(q["complete_load"] for q in arms)
                if full:
                    mixed_rdf = [r["profiles"][name]["reopened_rdf"]
                                 for r in output["rounds"] for name in ("shared", "split")]
                    if any(x != mixed_rdf[0] for x in mixed_rdf):
                        raise AssertionError("matched workload did not reopen as the same RDF")
                output["matched_load"] = full
                print(json.dumps(output, sort_keys=True, allow_nan=False), flush=True)
                return 0 if full else 1
            finally:
                os.sched_setaffinity(0, parent_mask)
    except (ValueError, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
