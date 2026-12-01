#!/usr/bin/env python3
"""Compare eligible serial join kernels on the same analyzed graph and query."""

import argparse
from collections import Counter
import math
from pathlib import Path
import re
from statistics import median
import subprocess
from tempfile import TemporaryDirectory

from benchmark_disk import measure
from optimizer import SHAPES, bindings, fixture


def build(cli, db, data):
    subprocess.run([cli, "build", "-", db], input=data, text=True, check=True, capture_output=True)
    subprocess.run([cli, "analyze", db], check=True, capture_output=True)


def compare(cli, work, db, shape, query, expected, merge, repeats):
    source = work / "join.rq"
    output = work / "result"
    source.write_text(query)
    for method in ("indexed", "candidate", "merge"):
        command = [cli, "profile", str(db), str(source), "--join", method]
        if method == "merge" and not merge:
            rejected = subprocess.run(command, capture_output=True, text=True)
            if rejected.returncode == 0 or "ordered endpoint" not in rejected.stderr:
                raise AssertionError("expected rejection of ineligible ordered merge")
            continue
        elapsed_ms, rss = [], []
        for _ in range(repeats):
            _, peak, _, _, _, ns = measure(command, output)
            observed = Counter(output.read_text().splitlines())
            if observed != expected:
                raise AssertionError((shape, method, expected - observed, observed - expected))
            stats = output.with_suffix(".stderr").read_text()
            strategy = {"indexed": "indexed-join", "merge": "merge-join",
                        "candidate": "indexed-join-with-reduction"}[method]
            if f"actual_strategy={strategy} " not in stats or not ns:
                raise AssertionError(stats)
            intermediates = sum(map(int, re.findall(r"intermediate_rows=(\d+)", stats)))
            spill = sum(map(int, re.findall(r"\b\w*spill_bytes=(\d+)", stats)))
            rss.append(peak)
            elapsed_ms.append(ns / 1e6)
        p95 = sorted(elapsed_ms)[math.ceil(0.95 * repeats) - 1]
        print(f"{shape}\t{method}\t{sum(expected.values())}\t{intermediates}\t{spill}\t{max(rss):.2f}"
              f"\t{median(elapsed_ms):.3f}\t{p95:.3f}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cli", type=Path)
    parser.add_argument("--repeats", type=int, default=7)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be positive")
    cli = str(args.cli.resolve())
    print("workload\tmethod\trows\tintermediates\tspill_bytes\tpeak_RSS_MiB\tmedian_ms\tp95_ms")
    with TemporaryDirectory() as name:
        work = Path(name)
        for skew in (False, True):
            graph = "skew" if skew else "uniform"
            db = work / (graph + ".tb")
            edges = fixture(skew)
            build(cli, db, "".join(f"{s} <{p}> {o} .\n" for p, pairs in edges.items() for s, o in sorted(pairs)))
            for shape, patterns in SHAPES.items():
                columns = ("x", "t" if shape == "star" else "z")
                expected = Counter("\t".join(row[c] for c in columns) for row in bindings(edges, patterns))
                where = " . ".join(f"?{s} <{p}> ?{o}" for s, p, o in patterns)
                query = f"SELECT ?{columns[0]} ?{columns[1]} {{ {where} }}"
                compare(cli, work, db, graph + "-" + shape, query, expected, shape != "cycle", args.repeats)
        db = work / "fanout.tb"
        count = 2200
        data = "".join(f"<h> <p> <v{i}> . <v{i}> <q> <h> .\n" for i in range(count))
        build(cli, db, data + "<h> <tag> <keep> .")
        expected = Counter(f"<v{i}>" for i in range(count))
        for shape, where in (("fanout-star", "?h <p> ?v . ?h <tag> ?t"),
                             ("fanout-cycle", "?h <p> ?v . ?v <q> ?h")):
            compare(cli, work, db, shape, f"SELECT ?v {{ {where} }}", expected, True, args.repeats)


if __name__ == "__main__":
    main()
