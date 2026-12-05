#!/usr/bin/env python3
"""Compare disk-backed HTTP reads on a fixed committed managed WAL."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

from http_service import serving
from l3_managed_overlap import hash_file, measures, other, predicate, reopen, row, subject, value


def exercise(source, baseline, candidate, work):
    from triplebit_http import Client

    work.mkdir(parents=True)
    manifest = json.loads((source / "manifest.json").read_text())
    case = manifest["cases"]["point"]
    data = source / "graph.nt"
    assert hash_file(data) == manifest["nt_sha256"]
    db = work / "store"
    shutil.copytree(source / "managed-seed", db)
    count = 600
    old, new = (work / name for name in ("old.nt", "new.nt"))
    for n in range(count + 1):
        old.write_text(row(n - 1))
        new.write_text(row(n))
        deletes = f"DELETE DEFAULT old.nt\nDELETE {other} old.nt\n" if n else ""
        script = f"BEGIN GRAPH EDITS\n{deletes}INSERT DEFAULT new.nt\nINSERT {other} new.nt\nCOMMIT\n"
        result = subprocess.run([baseline, "dataset-transaction", db, "-", "--graph-memory-mib", "4"],
                                input=script, text=True, cwd=work, capture_output=True, timeout=15)
        assert result.returncode == 0 and f"deleted {2 if n else 0}, inserted 2 triples" in result.stderr, result
    head = hash_file(db / "HEAD")
    pattern = case["query"].replace("SELECT ?o", "SELECT ?o ?a ?b").rsplit("}", 1)[0]
    query = f"{pattern}. {subject} {predicate} ?a . GRAPH {other} {{ {subject} {predicate} ?b }} }}"

    def read(url):
        client = Client(url, timeout=60)
        samples = []
        for _ in range(64):
            begin = time.perf_counter_ns()
            result = client.query(query)
            samples.append(time.perf_counter_ns() - begin)
            assert Counter(o for o, _, _ in result.rows) == case["bag"], result.rows
            assert all(a == b == value(count) for _, a, b in result.rows), result.rows
            time.sleep(.006)
        return samples

    runs = []
    for name, cli in (("base", baseline), ("candidate", candidate), ("candidate", candidate), ("base", baseline)):
        with serving(cli, db, False, dataset=True, workers=2, queue_size=4, timeout_ms=60000,
                     dataset_disk_reads=True) as url:
            with ThreadPoolExecutor(max_workers=2) as pool:
                samples = list(pool.map(read, (url, url)))
        assert hash_file(db / "HEAD") == head
        stats = measures([dict(duration_ns=x) for stream in samples for x in stream])
        runs.append(dict(mode=name, samples_ns=samples, stats=stats, cli_sha256=hash_file(cli)))
    digest = reopen(candidate, work, db, data, count)
    result = dict(scale=manifest["scale"], commits=count, head_sha256=head, reopened_sha256=digest, runs=runs)
    (work / "samples.json").write_text(json.dumps(result) + "\n")
    shutil.rmtree(db)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("fixtures", "baseline_cli", "candidate_cli", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--scales", type=int, nargs="+", default=[1_000_000, 10_000_000])
    args = parser.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
    for scale in args.scales:
        exercise(args.fixtures.resolve() / f"scale-{scale}", args.baseline_cli.resolve(strict=True),
                 args.candidate_cli.resolve(strict=True), args.output.resolve() / str(scale))
