"""Measure one WAL checkpoint under overlapping HTTP reads and CLI commits."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from threading import Event
import time
from urllib.request import ProxyHandler, build_opener

from s3_checkpoint import point_read, sample_deletions
from s3_http_reads import server
from s3_imports import verified_manifest
from s3_mutations import sorted_digest
from s3_patents import CITES, patent


def hash_file(path):
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def fixture(root, rows, cli):
    root.mkdir()
    data = root / "graph.nt"
    with data.open("w", encoding="utf-8") as output:
        for i in range(1, rows + 1):
            output.write(f"{patent(i)} {CITES} {patent(i + 1)} .\n")
    subprocess.run([cli, "build", data, root / "snapshot.tb"], check=True, timeout=120)
    return {"scale": rows, "nt_sha256": hash_file(data), "anchor": rows,
            "cases": {"point": {"query": f"SELECT ?o WHERE {{ {patent(rows)} {CITES} ?o }}",
                                "bag": {patent(rows + 1): 1}}}}


def insertion(batch, index):
    # Disjoint namespace: each commit produces a durable, countable delta.
    return f"<urn:l3:batch:{batch}:{index}> <urn:l3:write> <urn:l3:committed> .\n".encode()


def raw_overlap(cli, db, url, case, batch, max_commits, pin_inputs=False):
    started, stop = Event(), Event()
    clock = time.perf_counter_ns
    opener = build_opener(ProxyHandler({}))
    for _ in range(3):
        point_read(opener, url, case)

    def checkpoint():
        begin = clock()
        started.set()
        command = [cli, "checkpoint", db, "--timing"]
        if pin_inputs:
            command.append("--pin-inputs")
        raw = subprocess.check_output(command, timeout=1200)
        return begin, clock(), json.loads(raw), command[4:]

    def writer():
        if not started.wait(10):
            raise TimeoutError("checkpoint did not start")
        samples = []
        for sequence in range(max_commits):
            # A first writer attempt is part of the workload, even if the
            # checkpoint finishes before that commit obtains the writer lock.
            if sequence and stop.is_set():
                break
            batch_bytes = b"".join(insertion(sequence, edge) for edge in range(batch))
            begin = clock()
            completed = subprocess.run([cli, "insert", db, "-", "--memory-mib", "64"],
                                       input=batch_bytes, capture_output=True, check=True, timeout=1200)
            end = clock()
            if completed.stderr != f"inserted {batch} triples\n".encode():
                raise AssertionError(completed.stderr)
            samples.append((begin, end))
        return samples

    reads = []
    with ThreadPoolExecutor(max_workers=2) as workers:
        write_job = workers.submit(writer)
        checkpoint_job = workers.submit(checkpoint)
        if not started.wait(10):
            raise TimeoutError("checkpoint did not start")
        try:
            # At least one read probe makes absence of overlap explicit.
            while not reads or not checkpoint_job.done():
                begin = clock()
                point_read(opener, url, case)
                reads.append((begin, clock()))
        finally:
            stop.set()
        begin, end, timing, checkpoint_flags = checkpoint_job.result()
        writes = write_job.result()

    clipped_reads = [(a, b) for a, b in reads if a < end and b > begin]
    overlap_writes = [(a, b) for a, b in writes if a < end and b > begin]
    if not timing["wrote_snapshot"] or not clipped_reads or not overlap_writes:
        raise RuntimeError("no measured read/write overlap with a real checkpoint")
    ordered = sorted(b - a for a, b in clipped_reads)

    def percentile(values, percent):
        return values[(percent * len(values) + 99) // 100 - 1]

    def offsets(samples):
        return [[a - begin, b - a] for a, b in samples]

    return {"checkpoint_wall_ns": end - begin, "checkpoint_timing": timing,
            "checkpoint_flags": checkpoint_flags,
            "read_overlap_count": len(clipped_reads),
            "read_p95_ns": percentile(ordered, 95), "read_p99_ns": percentile(ordered, 99),
            "read_max_ns": ordered[-1], "reads_over_100ms": sum(delay > 100_000_000 for delay in ordered),
            "read_start_offset_and_duration_ns": offsets(reads),
            "writer_start_offset_and_duration_ns": offsets(writes),
            "writer_overlap_count": len(overlap_writes),
            "writer_commits_inside_checkpoint": sum(begin <= b <= end for _, b in writes),
            "writer_acknowledged_commits": len(writes),
            "writer_triples_per_commit": batch,
            "writer_triples_per_second": len(writes) * batch * 10**9 / (writes[-1][1] - writes[0][0])}


def verify_reopen(cli, db, source, deleted, work, measurements):
    expected_tsv = work / "expected.tsv"
    actual_tsv = work / "reopened.tsv"
    omitted = set(deleted.read_bytes().splitlines())

    def row(line):
        return b"\t".join(line.rstrip(b"\n").removesuffix(b" .").split(b" ")) + b"\n"

    with source.open("rb") as nt, expected_tsv.open("xb") as expected:
        for line in nt:
            if line.rstrip(b"\n") not in omitted:
                expected.write(row(line))
        for sequence in range(measurements["writer_acknowledged_commits"]):
            for i in range(measurements["writer_triples_per_commit"]):
                expected.write(row(insertion(sequence, i)))
    want = sorted_digest(expected_tsv, work)
    expected_tsv.unlink()
    query = work / "reopened.rq"
    query.write_text("SELECT ?s ?p ?o WHERE { ?s ?p ?o }", encoding="utf-8")
    with actual_tsv.open("xb") as actual:
        subprocess.run([cli, "query", db, query, "--memory-mib", "64"], stdout=actual,
                       check=True, timeout=1200)
    got = sorted_digest(actual_tsv, work)
    if got != want:
        raise AssertionError(f"reopened snapshot/WAL contents differ: {got} vs {want}")
    return {"expected": want, "observed": got}


def exercise(cli, directory, manifest, work, batch=64, max_commits=128, pin_inputs=False):
    source = directory / "graph.nt"
    digest = hash_file(source)
    if digest != manifest["nt_sha256"]:
        raise ValueError("fixture RDF hash differs from the pinned manifest")
    db = work / "active.tb"
    shutil.copy2(directory / "snapshot.tb", db)
    deleted = sample_deletions(directory, manifest, work, min(4096, manifest["scale"] - 1))
    subprocess.run([cli, "delete", db, deleted, "--memory-mib", "64"], check=True, timeout=1200)
    if not any(Path(str(db) + ".wal").glob("*.txn")):
        raise AssertionError("checkpoint requires an existing committed WAL")
    opener = build_opener(ProxyHandler({}))
    with server("triplebit", db, cli, opener) as url:
        result = raw_overlap(cli, db, url, manifest["cases"]["point"], batch, max_commits, pin_inputs)
        point_read(opener, url, manifest["cases"]["point"])
    evidence = verify_reopen(cli, db, source, deleted, work, result)
    return {**result, "mode": "standalone_v5", "read_transport": "HTTP",
            "write_transport": "separate CLI process", "binary_sha256": hash_file(cli),
            "platform": platform.platform(), "machine": platform.machine(),
            "cpu_count": os.cpu_count(), "scale": manifest["scale"], "nt_sha256": digest,
            "filesystem": subprocess.check_output(["stat", "-f", "-c", "%T", str(work)],
                                                  text=True, timeout=10).strip(),
            "max_writer_commits": max_commits,
            "initial_wal_deletes": min(4096, manifest["scale"] - 1),
            "point_read": manifest["cases"]["point"],
            "recovery": evidence}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cli", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--dataset-dir", type=Path, help="verified S3 fixture directory")
    source.add_argument("--fixture-rows", type=int, metavar="10000..250000")
    parser.add_argument("--write-batch", type=int, default=64, metavar="1..1024")
    parser.add_argument("--max-commits", type=int, default=128, metavar="1..4096")
    parser.add_argument("--pin-inputs", action="store_true", help="exercise the optional pin preparation path")
    args = parser.parse_args()
    for flag, value, minimum, maximum in (
        ("--fixture-rows", args.fixture_rows, 10000, 250000),
        ("--write-batch", args.write_batch, 1, 1024),
        ("--max-commits", args.max_commits, 1, 4096),
    ):
        if value is not None and not minimum <= value <= maximum:
            parser.error(f"{flag} expects {minimum}..{maximum}")
    cli = args.cli.resolve()
    base = args.dataset_dir.resolve() if args.dataset_dir else None
    with tempfile.TemporaryDirectory(dir=base) as tmp:
        root = Path(tmp)
        if base:
            manifest = verified_manifest(base)
        else:
            base = root / "fixture"
            manifest = fixture(base, args.fixture_rows, cli)
        work = root / "active"
        work.mkdir()
        report = exercise(cli, base, manifest, work, args.write_batch, args.max_commits, args.pin_inputs)
    if report["checkpoint_flags"] != (["--pin-inputs"] if args.pin_inputs else []):
        raise RuntimeError("benchmark launch did not exercise requested checkpoint flags")
    report["input_kind"] = "synthetic_smoke" if args.fixture_rows is not None else "s3_pinned"
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(report, output)
        output.write("\n")
    print(json.dumps({k: v for k, v in report.items() if not k.endswith("offset_and_duration_ns")}))
