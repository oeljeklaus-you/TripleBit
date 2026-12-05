"""Compare raw CLI edit paths with a fixed concurrent HTTP-read horizon."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import time
from urllib.request import ProxyHandler, build_opener

from l3_checkpoint_concurrency import hash_file, insertion, verify_reopen
from s3_checkpoint import point_read, sample_deletions
from s3_http_reads import server
from s3_imports import verified_manifest

WRITES = 40
BATCH = 64
WINDOW = 8_000_000_000


def statistics(samples):
    values = sorted(end - start for start, end in samples)
    if not values:
        raise AssertionError("no read samples in window")
    return {"count": len(values), "p95_ns": values[math.ceil(.95 * len(values)) - 1],
            "p99_ns": values[math.ceil(.99 * len(values)) - 1], "max_ns": values[-1],
            "over_100ms": sum(v > 100_000_000 for v in values)}


def exercise(cli, directory, manifest, work, paced=False):
    source = directory / "graph.nt"
    if hash_file(source) != manifest["nt_sha256"]:
        raise AssertionError("fixture input changed")
    db = work / "active.tb"
    shutil.copyfile(directory / "snapshot.tb", db)
    population = manifest["scale"]
    deleted = sample_deletions(directory, manifest, work, min(4096, population - 1))
    subprocess.run([cli, "delete", db, deleted, "--memory-mib", "64"], check=True, timeout=120)
    case = manifest["cases"]["point"]
    opener = build_opener(ProxyHandler({}))
    clock = time.perf_counter_ns
    with server("triplebit", db, cli, opener) as url, ThreadPoolExecutor(max_workers=1) as pool:
        for _ in range(3):
            point_read(opener, url, case)
        start = clock()

        def write():
            observations = []
            for i in range(WRITES):
                payload = b"".join(insertion(i, j) for j in range(BATCH))
                begin = clock()
                result = subprocess.run([cli, "insert", db, "-", "--memory-mib", "64"],
                                        input=payload, capture_output=True, check=True, timeout=120)
                end = clock()
                if result.stderr != f"inserted {BATCH} triples\n".encode():
                    raise AssertionError(result.stderr)
                observations.append((begin, end))
            return observations

        future = pool.submit(write)
        reads = []
        if paced:
            # Schedule the same 160 requests regardless of completions. A
            # single client catches up after a slow response instead of
            # discarding scheduled requests or opening a parallel queue.
            for i in range(160):
                requested = start + i * 50_000_000
                if (delay := requested - clock()) > 0:
                    time.sleep(delay / 1e9)
                begin = clock()
                point_read(opener, url, case)
                reads.append((begin, clock()))
        else:
            while (begin := clock()) < start + WINDOW:
                point_read(opener, url, case)
                reads.append((begin, clock()))
        writes = future.result()
    count = {"writer_acknowledged_commits": len(writes), "writer_triples_per_commit": BATCH}
    overlaps = [(a,b) for a,b in reads if any(a < y and b > x for x,y in writes)]
    offsets = lambda samples: [[a - start, b - a] for a, b in samples]
    pacing = {"requested_reads": 160, "read_period_ns": 50_000_000} if paced else {}
    return {**count, **pacing, "source_sha256": manifest["nt_sha256"], "binary_sha256": hash_file(cli),
            "rows": population, "window_ns": WINDOW, "read_window": statistics(reads),
            "read_during_write": statistics(overlaps), "write_latency": statistics(writes),
            "writes_per_s": len(writes) * 1e9 / (writes[-1][1] - writes[0][0]),
            "read_start_offset_and_duration_ns": offsets(reads),
            "write_start_offset_and_duration_ns": offsets(writes),
            "recovery": verify_reopen(cli, db, source, deleted, work, count)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cli", type=Path)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--paced", action="store_true", help="run exactly 160 reads at 50 ms nominal spacing")
    args = parser.parse_args()
    with TemporaryDirectory(dir=args.dataset) as tmp:
        data = exercise(args.cli.resolve(), args.dataset.resolve(), verified_manifest(args.dataset), Path(tmp), args.paced)
    args.output.write_text(json.dumps(data) + "\n")
