#!/usr/bin/env python3
"""Pair two CLIs on frozen managed disk LUBM-shaped joins and exact result bags."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re
import statistics
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from lubm import jena_result
from lubm_scale import fixture, shapes


def run(binary, *arguments, data=None):
    p = subprocess.run([binary, *arguments], input=data, capture_output=True, check=True, timeout=120)
    return p.stdout, p.stderr.decode()


def profile(binary, db, query):
    start = perf_counter_ns()
    output, diag = run(binary, "dataset-profile", db, query, "--graph-memory-mib", "1",
                       "--timeout-ms", "30000")
    wall = perf_counter_ns() - start
    elapsed = int(re.search(r"^query_elapsed_ns=(\d+)", diag, re.M)[1])
    join = int(re.search(r"^timing_phase=join elapsed_ns=(\d+)", diag, re.M)[1])
    scans = re.findall(r"^pattern=\d+ phase=probe opens=(\d+) actual_rows=(\d+) "
                       r"chunks=(\d+) decoded_bytes=(\d+) disk_reads=(\d+) disk_hits=(\d+)", diag, re.M)
    assert scans, diag
    counts = tuple(sum(map(int, field)) for field in zip(*scans))
    return output, {"query_ns": elapsed, "join_ns": join, "wall_ns": wall, "scan_counts": counts}


def quantiles(values):
    s = sorted(values)
    return {"p50": statistics.median(s), **{f"p{p}": s[math.ceil(p * len(s) / 100) - 1] for p in (95, 99)}}


def measure(base, bins, d, n, samples, reverse, jena):
    base.mkdir()
    db, nt, tdb = (base / name for name in ("managed", "source.nt", "tdb"))
    triples, expected = fixture(nt, d, n)
    run(bins["baseline"], "dataset-create", db)
    run(bins["baseline"], "dataset-update", db, "-", data=b"INSERT DATA {\n" + nt.read_bytes() + b"}\n")
    run(bins["baseline"], "dataset-checkpoint", db, "--memory-mib", "8")
    if jena:
        tdb.mkdir()
        run(jena / "tdb2.tdbloader", "--loc", tdb, nt)

    def digests():
        # Exclude transient locking/lease files, include immutable catalog inputs.
        return {name.name: hashlib.sha256(name.read_bytes()).hexdigest()
                for name in sorted(db.iterdir()) if name.name == "HEAD" or name.suffix in (".tb", ".txn")}

    before = digests()
    cfg = dict(triples=triples, fixture_sha256=hashlib.sha256(nt.read_bytes()).hexdigest(),
               frozen_sha256=sorted(before.values()), queries={})
    order = tuple(bins)
    if reverse:
        order = order[::-1]
    workload = [(name, text) for name, text in shapes() if name in ("q1", "q2", "q9")]
    if reverse:
        workload.reverse()
    for name, text in workload:
        query = base / (name + ".rq")
        query.write_text(text, encoding="utf-8")
        if jena:
            raw, _ = run(jena / "tdb2.tdbquery", "--loc", tdb, "--query", query, "--results=JSON")
            assert jena_result(raw, False) == expected[name], (name, "Jena")
        gold = Counter({"\t".join(row): count for row, count in expected[name].items()})
        saved = {key: [] for key in bins}
        scan_counts = None
        for i in range(samples + 6):
            for key in (order if i % 2 == 0 else order[::-1]):
                output, data = profile(bins[key], db, query)
                assert Counter(output.decode().splitlines()) == gold, (name, key)
                if scan_counts is None:
                    scan_counts = data["scan_counts"]
                assert scan_counts == data["scan_counts"], (name, key, data["scan_counts"], scan_counts)
                if i >= 6:
                    saved[key].append(data)
        cfg["queries"][name] = dict(rows=sum(gold.values()),
                                   scan_counts=dict(zip(("opens", "rows", "chunks", "decoded_bytes",
                                                         "block_reads", "block_hits"), scan_counts)),
                                   raw=saved,
                                   timings={mode: {field: quantiles(s[field] for s in values)
                                                   for field in ("query_ns", "join_ns", "wall_ns")}
                                            for mode, values in saved.items()})
    assert before == digests(), "read workload changed the frozen inputs"
    return cfg


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline", type=Path)
    p.add_argument("candidate", type=Path)
    p.add_argument("--samples", type=int, default=60)
    p.add_argument("--reverse", action="store_true")
    p.add_argument("--smoke", action="store_true")
    p.add_argument("--jena-bin", type=Path)
    a = p.parse_args()
    if not 1 <= a.samples <= 1000:
        p.error("samples must be 1..1000")
    bins = dict(baseline=a.baseline.resolve(), candidate=a.candidate.resolve())
    fixtures = [(2, 64)] if a.smoke else [(2, 64), (16, 160)]
    if a.reverse:
        fixtures.reverse()
    with TemporaryDirectory(prefix="triplebit-managed-join-counts-") as temp:
        raw = [measure(Path(temp) / f"{d}-{n}", bins, d, n, 2 if a.smoke else a.samples,
                       a.reverse, a.jena_bin.resolve() if a.jena_bin else None) for d, n in fixtures]
    print(json.dumps(dict(binary_sha256={k: hashlib.sha256(v.read_bytes()).hexdigest()
                                        for k, v in bins.items()}, workspace_mib=1, warmup_pairs=6,
                          jena_oracle=a.jena_bin is not None, reverse=a.reverse, fixtures=raw), indent=2))


if __name__ == "__main__":
    main()
