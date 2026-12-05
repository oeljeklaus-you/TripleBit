"""Fixed-size concurrent transaction workload and equal HTTP read window in A/B."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from threading import Barrier
import time
from urllib.request import ProxyHandler, build_opener

from l3_checkpoint_concurrency import hash_file, insertion, verify_reopen
from l3_standalone_edit import statistics
from s3_checkpoint import point_read, sample_deletions
from s3_http_reads import server
from s3_imports import verified_manifest


def exercise(cli, src, work, horizon_seconds):
    manifest = verified_manifest(src)
    source = src / "graph.nt"
    assert hash_file(source) == manifest["nt_sha256"]
    db = work / "active.tb"
    shutil.copyfile(src / "snapshot.tb", db)
    deleted = sample_deletions(src, manifest, work, 4096)
    subprocess.run([cli, "delete", db, deleted, "--memory-mib", "64"], check=True, timeout=120)
    case = manifest["cases"]["point"]
    opener = build_opener(ProxyHandler({}))
    clock = time.perf_counter_ns
    gate = Barrier(3, timeout=10)
    checkpoint_flags = ["--pin-inputs", "--timing"]

    def check():
        gate.wait()
        begin = clock()
        result = subprocess.check_output([cli, "checkpoint", db, *checkpoint_flags], timeout=1200)
        return begin, clock(), json.loads(result)

    def write():
        events = []
        gate.wait()
        for sequence in range(40):
            payload = b"".join(insertion(sequence, i) for i in range(64))
            begin = clock()
            result = subprocess.run([cli, "insert", db, "-", "--memory-mib", "64"],
                                    input=payload, capture_output=True, check=True, timeout=1200)
            end = clock()
            assert result.stderr == b"inserted 64 triples\n", result.stderr
            events.append((begin, end))
        return events

    with server("triplebit", db, cli, opener) as url, ThreadPoolExecutor(max_workers=2) as pool:
        for _ in range(3):
            point_read(opener, url, case)
        checkpoint, writer = pool.submit(check), pool.submit(write)
        start = clock()
        gate.wait()
        reads = []
        while (begin := clock()) < start + horizon_seconds * 10**9:
            point_read(opener, url, case)
            reads.append((begin, clock()))
        first, last, timing = checkpoint.result()
        writes = writer.result()
    count = {"writer_acknowledged_commits": len(writes), "writer_triples_per_commit": 64}
    checkpoint_overlap = [(a, b) for a, b in reads if a < last and b > first]
    simultaneous = [(a, b) for a, b in checkpoint_overlap if any(a < y and b > x for x, y in writes)]
    assert timing["wrote_snapshot"] and simultaneous
    offsets = lambda samples: [[a - start, b - a] for a, b in samples]
    return {**count, "scale": manifest["scale"], "read_window_s": horizon_seconds,
            "checkpoint_flags": checkpoint_flags, "checkpoint_start_offset_and_duration_ns": offsets([(first,last)])[0],
            "checkpoint_phases": timing, "binary_sha256": hash_file(cli),
            "read_window": statistics(reads), "read_during_checkpoint": statistics(checkpoint_overlap),
            "reads_during_both": statistics(simultaneous), "write_latency": statistics(writes),
            "writer_commits_inside_checkpoint": sum(first <= end <= last for _, end in writes),
            "read_start_offset_and_duration_ns": offsets(reads),
            "writer_start_offset_and_duration_ns": offsets(writes),
            "recovery": verify_reopen(cli, db, source, deleted, work, count)}


p = argparse.ArgumentParser(description=__doc__)
p.add_argument("cli", type=Path)
p.add_argument("dataset", type=Path)
p.add_argument("output", type=Path)
p.add_argument("--horizon", type=int, required=True)
a = p.parse_args()
with TemporaryDirectory(dir=a.dataset) as tmp:
    result = exercise(a.cli.resolve(), a.dataset.resolve(), Path(tmp), a.horizon)
a.output.write_text(json.dumps(result)+"\n")
