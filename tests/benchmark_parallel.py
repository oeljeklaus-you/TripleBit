#!/usr/bin/env python3
"""Compare one and four concurrent queries on fixed uniform and skewed RDF graphs."""

import argparse
from collections import Counter
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from benchmark_disk import measure


def fixture(cli, base, rows, skew):
    name = "skew" if skew else "uniform"
    db = base / (name + ".tb")
    source, expected = base / "graph.nt", base / "expected.tsv"
    counts = Counter()
    with source.open("w") as f:
        for i in range(rows):
            key = (0 if i % 10 else 1 + (i // 10) % 15) if skew else i % 16
            subject = f"<s{i}>"
            obj = subject if i % 7 == 0 else "<hub>" if skew else f"<o{i}>"
            f.write(f"{subject} <p{key}> {obj} .\n")
            if subject == obj:
                counts[key] += 1
    def integer(n):
        return f'"{n}"^^<http://www.w3.org/2001/XMLSchema#integer>'

    expected.write_text("".join(f"<p{k}>\t{integer(n)}\t{integer(0)}\n" for k, n in counts.items()))
    subprocess.run([cli, "build", source, db], check=True, capture_output=True)
    return name, db, expected


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cli", type=Path)
    p.add_argument("driver", type=Path)
    p.add_argument("--rows", type=int, default=131072)
    p.add_argument("--rounds", type=int, default=5)
    args = p.parse_args()
    if args.rows < 32768 or args.rounds < 1:
        p.error("use at least 32768 rows and one round")
    with TemporaryDirectory() as directory:
        base = Path(directory)
        query = base / "group.rq"
        query.write_text("SELECT ?p (COUNT(*) AS ?n) (COUNT(?missing) AS ?u) "
                         "{ ?s ?p ?o FILTER(sameTerm(?s,?o)) } GROUP BY ?p")
        print("data\treader\trequested\tclients\tmin_workers\tmax_workers\tpeak_workspace_B\tqueries_per_s\tp95_ms\tpeak_RSS_MiB")
        for skew in (False, True):
            name, db, expected = fixture(args.cli.resolve(), base, args.rows, skew)
            matrix = [(w, c, 0) for w in (1, 2, 4, 8) for c in (1, 4)]
            matrix += [(8, 1, 1), (8, 4, 1)]
            for workers, clients, budget in matrix:
                out = base / "result"
                _, rss, *_ = measure([str(args.driver.resolve()), str(db), str(query), str(expected),
                                      str(workers), str(clients), str(args.rounds), str(budget)], out)
                reader = "bounded" if budget else "eager"
                print(f"{name}\t{reader}\t{workers}\t{clients}\t{out.read_text().strip()}\t{rss:.2f}", flush=True)


if __name__ == "__main__":
    main()
