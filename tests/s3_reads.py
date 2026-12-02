"""Measure exact-scale engine query latency in fresh and reused readers on Linux."""
import argparse
from collections import Counter
import json
import math
import os
from pathlib import Path
import subprocess
import sys

from s3_imports import verified_manifest

SESSIONS = 20
WARM_READS = 5


def advise_cold(db):
    files = [db] if db.is_file() else [p for p in db.rglob("*") if p.is_file()]
    if not files:
        raise ValueError(f"no database files at {db}")
    for path in files:
        with path.open("rb") as f:
            os.fsync(f.fileno())
            os.posix_fadvise(f.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)


def sample(command, db, rq, bag, warm_reads):
    advise_cold(db)
    result = subprocess.run([*command, db, rq, str(warm_reads + 1)], check=True,
                            stdout=subprocess.PIPE, text=True, timeout=180)
    times = []
    for line in result.stdout.splitlines():
        duration, *iris = line.split("\t")
        if Counter(iris) != bag or int(duration) <= 0:
            raise ValueError(f"invalid duration or differing result bag for {rq.name}")
        times.append(int(duration))
    if len(times) != warm_reads + 1:
        raise ValueError(f"missing samples for {rq.name}")
    return times


def percentiles(values):
    ordered = sorted(values)
    return {f"p{p}_ns": ordered[math.ceil(p * len(values) / 100) - 1] for p in (50, 95)}


def benchmark(directory, binary, classpath):
    manifest = verified_manifest(directory)
    engines = {
        "triplebit": ([binary], directory / "snapshot.tb"),
        "jena": (["java", "-cp", classpath, "S3Read"], directory / "tdb2"),
        "oxigraph": ([sys.executable, Path(__file__).with_name("s3_ox_read.py")], directory / "oxigraph"),
    }
    report = {"scale": manifest["scale"], "nt_sha256": manifest["nt_sha256"], "unit": "ns",
              "cold": "fresh engine, database files advised DONTNEED before open",
              "warm": "same open engine immediately after first read", "engines": {}}
    for engine, (command, db) in engines.items():
        report["engines"][engine] = {}
        for name, case in manifest["cases"].items():
            rq = directory / f"{name}.rq"
            if rq.read_text() != case["query"]:
                raise ValueError(f"query differs from verified manifest: {rq}")
            sessions = [sample(command, db, rq, case["bag"], WARM_READS) for _ in range(SESSIONS)]
            result = {"cold": percentiles([s[0] for s in sessions]),
                      "warm": percentiles([t for s in sessions for t in s[1:]])}
            report["engines"][engine][name] = {"sessions_ns": sessions, **result}
            print(json.dumps({"scale": manifest["scale"], "engine": engine, "case": name, **result}), flush=True)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("binary", type=Path)
    parser.add_argument("jena_classpath")
    args = parser.parse_args()
    report = benchmark(args.directory.resolve(), args.binary.resolve(), args.jena_classpath)
    with (args.directory / "engine-reads.json").open("x") as output:
        json.dump(report, output, indent=2)
        output.write("\n")
