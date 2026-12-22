#!/usr/bin/env python3
"""Matched native read diagnostic: cache cost on equivalent named/default graphs."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import shutil
import statistics
import subprocess
import tempfile
import time

from benchmark_managed_http_mix import HOT, VALUE, graph_update, native, point


def cpu(pid):
    fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
    return (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")


def call(worker, query):
    payload = query.encode()
    start = time.perf_counter_ns()
    worker.stdin.write(b"Q " + str(len(payload)).encode() + b"\n" + payload)
    worker.stdin.flush()
    header = worker.stdout.readline().split()
    if len(header) != 6 or header[0] != b"OK":
        raise RuntimeError(f"native query failed: {header!r}")
    result = worker.stdout.read(int(header[-1]))
    return result, time.perf_counter_ns() - start


def snapshot(db):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in db.iterdir() if p.is_file()}


def ms(values, pct):
    return round(sorted(values)[math.ceil(len(values)*pct/100) - 1]/1e6, 3)


def run(binary, items, batch, samples, repeats, named_cache=False):
    depths = (0, 8, 32, 64)
    profiles = {
        "default_scoped": ["--scope-default-reads"],
        "default_cached": ["--scope-default-reads", "--reuse-default-reads"],
        "named_scoped": ["--scope-named-reads"],
    }
    if named_cache:
        profiles["named_cached"] = ["--scope-named-reads", "--reuse-named-reads"]
    with tempfile.TemporaryDirectory(prefix="tb-cache-diagnostic-") as tmp:
        root = Path(tmp)
        live = root / "live"
        native(binary, "dataset-create", live)
        points = [point(i) for i in range(items)]

        def toggles(value):
            return [f"<urn:mix:toggle:{i}> {VALUE} <urn:mix:epoch:{value}>" for i in range(batch)]

        def both(verb, triples):
            default = verb + " DATA { " + " .\n".join(triples) + " . }"
            return default + "; " + graph_update(verb, triples)

        native(binary, "dataset-update", live, "-", data=(f"CREATE GRAPH {HOT}; " + both("INSERT", points + toggles("a"))).encode())
        native(binary, "dataset-checkpoint", live, "--memory-mib", "64")
        expected = sorted([row + " ." for row in points + toggles("a")] +
                          [row + f" {HOT} ." for row in points + toggles("a")])
        wanted_digest = hashlib.sha256(("\n".join(expected)+"\n").encode()).hexdigest()
        fixtures = {}
        for depth in range(65):
            if depth:
                previous, current = ("a","b") if depth % 2 else ("b","a")
                update = both("DELETE", toggles(previous)) + "; " + both("INSERT", toggles(current))
                native(binary, "dataset-update", live, "-", data=update.encode())
            if depth not in depths:
                continue
            frozen = root / str(depth)
            shutil.copytree(live, frozen)
            graphs = json.loads(native(binary, "dataset-list", frozen, "--json"))
            assert set(graphs["graphs"]) == {None, HOT[1:-1]}
            health = json.loads(native(binary, "dataset-health", frozen))
            assert health["wal_segments"] == depth * 2, health
            observed = sorted(native(binary, "dataset-export", frozen, "nquads").decode().splitlines())
            assert observed == expected
            fixtures[depth] = (frozen, snapshot(frozen), graphs["version"])
            print(json.dumps({"fixture": depth, "total_wal_segments": depth*2,
                              "quads": len(observed), "rdf": wanted_digest,
                              "version": graphs["version"]}), flush=True)
        rows = []
        for repetition in range(repeats):
            for depth in (depths if repetition % 2 == 0 else reversed(depths)):
                frozen, manifest, version = fixtures[depth]
                order = list(profiles)
                if repetition % 2:
                    order.reverse()
                for profile in order:
                    worker = subprocess.Popen([binary, "dataset-protocol-worker", frozen,
                                               *profiles[profile], "--memory-mib", "64",
                                               "--graph-memory-mib", "64", "--timeout-ms", "15000"],
                                              stdin=subprocess.PIPE, stdout=subprocess.PIPE)
                    try:
                        values = []
                        before = cpu(worker.pid)
                        for i in range(samples + 12):
                            idx = i * 997 % items
                            where = f"<urn:mix:point:{idx}> {VALUE} ?v . <urn:mix:toggle:0> {VALUE} ?epoch"
                            if profile.startswith("named_"):
                                where = f"GRAPH {HOT} {{ {where} }}"
                            result, elapsed = call(worker, f"SELECT ?v ?epoch {{ {where} }}")
                            assert result == f"?v\t?epoch\n<urn:mix:value:{idx}>\t<urn:mix:epoch:a>\n".encode(), result
                            if i >= 12:
                                values.append(elapsed)
                            elif i == 11:
                                before = cpu(worker.pid)
                        delta = cpu(worker.pid) - before
                    finally:
                        worker.stdin.close()
                        assert worker.wait(timeout=15) == 0
                    assert snapshot(frozen) == manifest
                    row = dict(repetition=repetition, depth=depth, profile=profile, samples=samples,
                               p50_ms=ms(values,50), p95_ms=ms(values,95), worker_cpu_s=round(delta,3),
                               version=version)
                    print(json.dumps(row), flush=True)
                    rows.append(row)
        print(json.dumps({"metadata": {"binary_sha256": hashlib.sha256(Path(binary).read_bytes()).hexdigest(),
                        "host": platform.machine(), "affinity": sorted(os.sched_getaffinity(0)), "items": items,
                        "batch": batch, "samples": samples, "repeats": repeats, "rdf": wanted_digest},
                        "summary": {str(depth): {mode: {key: statistics.median(row[key] for row in rows if
                                  row["depth"] == depth and row["profile"] == mode)
                                  for key in ("p50_ms","p95_ms","worker_cpu_s")} for mode in profiles}
                                    for depth in depths}}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("binary", type=Path)
    parser.add_argument("--items", type=int, default=16384)
    parser.add_argument("--batch", type=int, default=32)
    parser.add_argument("--samples", type=int, default=120)
    parser.add_argument("--repeats", type=int, default=2)
    parser.add_argument("--named-cache", action="store_true")
    args = parser.parse_args()
    if args.items < 1 or args.batch < 1 or args.samples < 100 or args.repeats < 2:
        parser.error("positive fixture and at least 100 samples, 2 repeats")
    run(args.binary.resolve(), args.items, args.batch, args.samples, args.repeats, args.named_cache)
