#!/usr/bin/env python3
"""Compare global or grouped aggregate kernels with their scalar baseline."""

import argparse
from pathlib import Path
import re
from statistics import median
import subprocess
from tempfile import TemporaryDirectory

from benchmark_disk import measure


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scalar", type=Path)
    parser.add_argument("batched", type=Path)
    parser.add_argument("--rows", type=int, default=100000)
    parser.add_argument("--grouped", action="store_true", help="group input by its 128 object keys")
    parser.add_argument("--numeric", action="store_true", help="measure integer SUM, AVG and COUNT")
    parser.add_argument("--expression", action="store_true", help="measure SUM of a squared term column")
    parser.add_argument("--terms", action="store_true", help="measure mixed MIN, MAX, SAMPLE and DISTINCT counts")
    args = parser.parse_args()
    if args.terms and (args.numeric or args.expression):
        parser.error("choose one aggregate workload")
    if args.expression:
        args.numeric = True
    if args.rows < 1:
        parser.error("--rows must be positive")
    with TemporaryDirectory() as name:
        work = Path(name)
        nt, db, query, result = (work / n for n in ("counts.nt", "counts.tb", "counts.rq", "out"))
        def number(n, kind="integer"):
            return f'"{n}"^^<http://www.w3.org/2001/XMLSchema#{kind}>'

        def obj(i):
            if args.terms:
                return f"<o{i:03d}>"
            return number(i - 64) if args.numeric else f"<o{i}>"

        with nt.open("w") as f:
            for i in range(args.rows):
                f.write(f"<s{i}> <p> {obj(i % 128)} .\n")
        subprocess.run([args.scalar.resolve(), "build", nt, db], check=True, capture_output=True)
        counts = "(COUNT(*) AS ?n) (COUNT(?o) AS ?bound) (COUNT(?missing) AS ?unbound)"
        if args.numeric:
            expr = "?o * ?o" if args.expression else "?o"
            counts = f"(SUM({expr}) AS ?sum) (AVG(2) AS ?avg) (COUNT(?o) AS ?n)"

        if args.terms:
            counts = '(MIN(?o) AS ?lo) (MAX(?o) AS ?hi) (SAMPLE("one") AS ?sample) (COUNT(DISTINCT ?o) AS ?n)'

        def expected_counts(n, total, lo, hi):
            if args.terms:
                return "\t".join((obj(lo), obj(hi), '"one"', number(hi - lo + 1)))
            if args.numeric:
                return "\t".join((number(total), number("2.0", "decimal"), number(n)))
            return "\t".join(number(v) for v in (n, n, 0))

        sizes = [1 + (args.rows - i - 1) // 128 for i in range(min(128, args.rows))]
        power = 2 if args.expression else 1
        totals = [(i - 64) ** power * n for i, n in enumerate(sizes)]
        if args.grouped:
            query.write_text(f"SELECT ?o {counts} {{ ?s <p> ?o }} GROUP BY ?o")
            expected = sorted(obj(i) + "\t" + expected_counts(n, totals[i], i, i) for i, n in enumerate(sizes))
        else:
            query.write_text(f"SELECT {counts} {{ ?s <p> ?o }}")
            sizes = [args.rows]
            expected = [expected_counts(args.rows, sum(totals), 0, min(128, args.rows) - 1)]
        print("reader\tkernel\trows_per_s\tpeak_RSS_MiB\tbatches\tgroup_spill_bytes")
        for mode, flags in (("eager", []), ("disk", ["--memory-mib", "1"])):
            for kernel, cli in (("scalar", args.scalar), ("batched", args.batched)):
                times, memory = [], []
                for _ in range(5):
                    _, rss, _, _, _, ns = measure([str(cli.resolve()), "profile", str(db), str(query), *flags], result)
                    if sorted(result.read_text().splitlines()) != expected or not ns:
                        raise AssertionError((mode, kernel, result.read_text()))
                    profile = result.with_suffix(".stderr").read_text()
                    spill = int(re.search(r"\bgroup_spill_bytes=(\d+)", profile)[1])
                    label = "term_batches" if args.terms else "numeric_batches" if args.numeric else "count_batches"
                    count = re.search(rf"\b{label}=(\d+)", profile)
                    batches = int(count[1]) if count else 0
                    target = sum((n + 63) // 64 for n in sizes) if mode == "disk" else (args.rows + 63) // 64
                    if args.expression and kernel == "batched" and f"integer_expression_rows={args.rows} " not in profile.replace("\n", " "):
                        raise AssertionError(profile)
                    # The eager metadata index reads exact existing counts
                    # without decoding triple batches. Keep the original
                    # expectation for all other aggregate and disk paths.
                    metadata = "operator=eager-index-count" in profile
                    if metadata:
                        if mode != "eager" or args.grouped or args.numeric or args.terms:
                            raise AssertionError(profile)
                        target = 0
                    if batches != (target if kernel == "batched" else 0):
                        raise AssertionError(profile)
                    times.append(ns)
                    memory.append(rss)
                print(f"{mode}\t{kernel}\t{args.rows * 1e9 / median(times):.0f}\t{max(memory):.2f}\t{batches}\t{spill}", flush=True)


if __name__ == "__main__":
    main()
