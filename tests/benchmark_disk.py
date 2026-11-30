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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("triplebit", type=Path)
    parser.add_argument("--rows", type=int, default=240_000)
    parser.add_argument("--memory-mib", type=int, default=8)
    args = parser.parse_args()
    if args.rows < 2 or args.memory_mib < 1:
        parser.error("--rows must be at least 2 and --memory-mib must be positive")
    cli = str(args.triplebit.resolve())
    with TemporaryDirectory(prefix="triplebit-disk-bench-") as directory:
        work = Path(directory)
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
