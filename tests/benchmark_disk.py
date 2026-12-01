#!/usr/bin/env python3
"""Measure disk queries and check their output against the eager reader."""

import argparse
import hashlib
import os
from pathlib import Path
import platform
import re
import subprocess
from tempfile import TemporaryDirectory
import time


def drop_file_cache(path):
    with path.open("rb") as file:
        os.posix_fadvise(file.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)


def digest(path):
    result = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(65536), b""):
            result.update(block)
    return result.hexdigest()


def measure(command, output):
    errors = output.with_suffix(".stderr")
    start = time.monotonic()
    with output.open("wb") as file, errors.open("wb") as error:
        actions = [(os.POSIX_SPAWN_DUP2, file.fileno(), 1), (os.POSIX_SPAWN_DUP2, error.fileno(), 2)]
        pid = os.posix_spawn(command[0], command, os.environ, file_actions=actions)
        _, status, usage = os.wait4(pid, 0)
    elapsed = time.monotonic() - start
    diagnostics = errors.read_text()
    if status != 0:
        raise RuntimeError(f"{command} exited with status {os.waitstatus_to_exitcode(status)}: {diagnostics}")
    rss = usage.ru_maxrss / (2**20 if platform.system() == "Darwin" else 1024)
    reads = sum(map(int, re.findall(r"disk_reads=(\d+)", diagnostics)))
    hits = sum(map(int, re.findall(r"disk_hits=(\d+)", diagnostics)))
    return elapsed, rss, reads, hits


def benchmark_wal(cli, work, many_terms=False):
    work.mkdir()
    source, changes, query = (work / name for name in ("wal-base.nt", "wal-delta.nt", "wal.rq"))
    if many_terms:
        rows = 50_000
        base_rows = 1
        source.write_text("<urn:seed> <urn:p> <urn:hub> .\n")
        expected = []
        with changes.open("w") as file:
            for i in range(rows):
                subject, obj = f"<urn:s{i}>", f"<urn:o{i}>"
                file.write(f"{subject} <urn:q> {obj} .\n")
                expected.append(f"{subject}\t{obj}")
        query.write_text("SELECT ?s ?o { ?s <urn:q> ?o }")
    else:
        rows = base_rows = 3000
        obj = "<urn:" + "x" * 512 + ">"
        expected = [f"<urn:n{i}>" for i in range(rows)]
        for path, predicate in ((source, "<urn:p>"), (changes, "<urn:q>")):
            path.write_text("".join(f"{subject} {predicate} {obj} .\n" for subject in expected))
        query.write_text(f"SELECT ?s {{ ?s <urn:q> {obj} }}")
    expected.sort()
    print(f"WAL input={changes.stat().st_size} bytes, workspace=1 MiB, effective inserts={rows}")
    print("operation\tcache\tseconds\tpeak_RSS_MiB")
    modes = ["warm"]
    if hasattr(os, "posix_fadvise") and hasattr(os, "POSIX_FADV_DONTNEED"):
        modes.insert(0, "eviction-advised")
    for mode in modes:
        db = work / f"wal-{mode}.tb"
        wal = Path(str(db) + ".wal")
        output = work / "wal-result"
        subprocess.run([cli, "build", source, db], check=True)
        before = digest(db)
        for stage, command in (
            ("commit", ["insert", db, changes]),
            ("reopen", ["query", db, query]),
            ("checkpoint", ["checkpoint", db]),
        ):
            inputs = [db, changes] if stage == "commit" else [db, *wal.iterdir()]
            for path in inputs:
                if mode == "eviction-advised":
                    with path.open("rb") as file:
                        os.fsync(file.fileno())
                    drop_file_cache(path)
                else:
                    digest(path)  # Bring the same files into the page cache.
            elapsed, rss, _, _ = measure([cli, *map(str, command), "--memory-mib", "1"], output)
            print(f"{stage}\t{mode}\t{elapsed:.3f}\t{rss:.2f}", flush=True)
            if stage == "commit":
                segments = list(wal.glob("*.txn"))
                if len(segments) != 1 or segments[0].stat().st_size <= 2**20 or digest(db) != before:
                    raise AssertionError("expected one WAL segment above budget and an unchanged base")
            if stage == "reopen" and sorted(output.read_text().splitlines()) != expected:
                raise AssertionError("bounded replay returned different subjects or multiplicities")
        result = subprocess.check_output([cli, "query", db, query], text=True)
        verified = subprocess.check_output([cli, "verify", db], text=True)
        if sorted(result.splitlines()) != expected or verified.strip() != f"verified\t{base_rows + rows} triples":
            raise AssertionError("checkpointed snapshot differs from the committed graph")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("triplebit", type=Path)
    parser.add_argument("--rows", type=int, default=240_000)
    parser.add_argument("--memory-mib", type=int, default=8)
    parser.add_argument("--wal-only", action="store_true", help="run only the oversized WAL benchmarks")
    args = parser.parse_args()
    if args.rows < 2 or args.memory_mib < 1:
        parser.error("--rows must be at least 2 and --memory-mib must be positive")
    cli = str(args.triplebit.resolve())
    with TemporaryDirectory(prefix="triplebit-disk-bench-") as directory:
        work = Path(directory)
        benchmark_wal(cli, work / "repeated-terms")
        benchmark_wal(cli, work / "distinct-terms", many_terms=True)
        if args.wal_only:
            return
        source, snapshot = work / "graph.nt", work / "graph.tb"
        with source.open("w") as file:
            for i in range(args.rows):
                file.write(f"<http://example.org/node/{i}> <urn:edge> <http://example.org/node/{i + 1}> .\n")
        subprocess.run([cli, "build", source, snapshot], check=True)
        size = snapshot.stat().st_size
        budget = args.memory_mib * 1024 * 1024
        if size <= budget:
            raise RuntimeError("snapshot does not exceed the configured budget")
        print(f"snapshot={size / 2**20:.2f} MiB budget={args.memory_mib} MiB rows={args.rows}")
        samples = {
            "open": None,
            "point": "SELECT ?o { <http://example.org/node/17> <urn:edge> ?o }",
            "two-hop": "SELECT ?o { <http://example.org/node/17> <urn:edge> ?x . ?x <urn:edge> ?o }",
            "scan": "SELECT ?s { ?s <urn:edge> ?o }",
        }
        cold = hasattr(os, "posix_fadvise") and hasattr(os, "POSIX_FADV_DONTNEED")
        print("operation\treader\tcache\tseconds\tpeak_RSS_MiB\tchunk_reads\tchunk_hits")
        for name, sparql in samples.items():
            if sparql is None:
                command = [cli, "info", str(snapshot)]
            else:
                query = work / "query.rq"
                query.write_text(sparql)
                command = [cli, "profile", str(snapshot), str(query)]
            output = work / "result"
            for mode in ("eager", "disk"):
                options = [] if mode == "eager" else ["--memory-mib", str(args.memory_mib)]
                for cache in (("eviction-advised", "warm") if cold else ("warm",)):
                    if cache == "eviction-advised":
                        drop_file_cache(snapshot)
                    elapsed, rss, reads, hits = measure(command + options, output)
                    if mode == "eager":
                        expected = digest(output)
                    elif digest(output) != expected:
                        raise AssertionError(f"{name}: disk output differs from eager output")
                    print(f"{name}\t{mode}\t{cache}\t{elapsed:.3f}\t{rss:.2f}\t{reads}\t{hits}", flush=True)


if __name__ == "__main__":
    main()
