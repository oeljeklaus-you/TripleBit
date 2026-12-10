#!/usr/bin/env python3
"""Measure Linux managed maintenance on identical, independently checked RDF fixtures."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import stat
import subprocess
import tempfile
import time

DEFAULT = "DEFAULT"
NAMED = "<urn:maintenance:other>"
EMPTY = "<urn:maintenance:empty>"
BLOCK_BYTES = 512  # Linux st_blocks units.
SAMPLE_NS = 5_000_000


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def call(cli, *args, stdin=None, stdout=None, env=None):
    result = subprocess.run(
        [cli, *args], input=stdin, text=True, timeout=300,
        stdout=subprocess.PIPE if stdout is None else stdout, stderr=subprocess.PIPE, env=env,
    )
    require(result.returncode == 0, result.stderr)
    return result.stdout


def footprint(paths, child=None, limited=None):
    """Sample allocated regular-file blocks, including in-scope unlinked child fds."""
    seen = {}

    def count(path):
        try:
            status = path.stat()
        except FileNotFoundError:  # Atomic rename or unlink during a scan.
            return
        if stat.S_ISREG(status.st_mode):
            seen[(status.st_dev, status.st_ino)] = status.st_blocks * BLOCK_BYTES

    for root in paths:
        for directory, _, files in os.walk(root):
            for name in files:
                count(Path(directory) / name)
    if child is not None:
        try:
            with os.scandir(f"/proc/{child}/fd") as descriptors:
                for fd in descriptors:
                    try:
                        target = Path(os.readlink(fd.path).removesuffix(" (deleted)"))
                        if target.is_absolute() and any(target.is_relative_to(root) for root in paths):
                            count(Path(fd.path))
                    except (FileNotFoundError, ProcessLookupError):
                        continue
                    except PermissionError:
                        limited.add("open_file_descriptors")
        except (FileNotFoundError, ProcessLookupError):
            pass
        except PermissionError:
            limited.add("open_file_descriptors")
    return sum(seen.values())


def cli_rss_high_water(pid, cli, limited):
    # A short-lived child can exit between the exe check and the status read.
    try:
        if Path(f"/proc/{pid}/exe").readlink() == cli:
            for line in Path(f"/proc/{pid}/status").read_text().splitlines():
                if line.startswith("VmHWM:"):
                    return int(line.split()[1])
    except (FileNotFoundError, ProcessLookupError):
        pass
    except PermissionError:
        limited.add("vmhwm")
    return 0


def measure(cli, db, scratch, variant, workspace, env):
    args = [cli, "dataset-checkpoint", db]
    if variant == "wal-only":
        args.append("--wal-only")
    args.extend(("--memory-mib", str(workspace)))
    paths = (db, scratch)
    initial = footprint(paths)
    peak = initial
    cli_rss = 0
    samples = 0
    limited = set()
    with tempfile.TemporaryFile(mode="w+") as out, tempfile.TemporaryFile(mode="w+") as err:
        start = time.monotonic_ns()
        with subprocess.Popen(args, stdout=out, stderr=err, env=env) as process:
            try:
                while True:
                    peak = max(peak, footprint(paths, process.pid, limited))
                    cli_rss = max(cli_rss, cli_rss_high_water(process.pid, cli, limited))
                    samples += 1
                    pid, status, usage = os.wait4(process.pid, os.WNOHANG)
                    if pid:
                        process.returncode = os.waitstatus_to_exitcode(status)
                        break
                    if time.monotonic_ns() - start > 300_000_000_000:
                        raise TimeoutError(f"{variant} did not finish within 300 seconds")
                    time.sleep(SAMPLE_NS / 1e9)
            finally:
                if process.returncode is None:
                    process.kill()  # Only our private fixture subprocess.
                    process.wait()
        wall_ns = time.monotonic_ns() - start
        err.seek(0)
        require(process.returncode == 0, f"{variant}: {err.read()}")
        out.seek(0)
        message = out.read()
        expected = "compacted WAL" if variant == "wal-only" else "checkpointed"
        require(message == f"{expected}\t2 graphs\n", f"unexpected checkpoint response: {message!r}")
    after = footprint(paths)
    peak = max(peak, after)
    require(not any(scratch.iterdir()), f"{variant} left named work files")
    return {
        "wall_ns": wall_ns,
        "wait4_peak_rss_kib": usage.ru_maxrss,
        "sampled_cli_vmhwm_kib": cli_rss or None,
        # Restrictions weaken the sample, not the independent reopen checks.
        "procfs_permission_limited": sorted(limited),
        "allocated_bytes_before": initial,
        "allocated_bytes_sampled_peak": peak,
        "additional_allocated_bytes_sampled": peak - initial,
        "allocated_bytes_after": after,
        "polls": samples,
    }


def base_line(edge):
    return f"<urn:maintenance:s:{edge:08}> <urn:maintenance:edge> <urn:maintenance:o:{edge % 4093:04}> .\n"


def change_lines(round_no, width):
    return [
        f'<urn:maintenance:edit:{i:04}> <urn:maintenance:value> "round-{round_no:04}"@en .\n'
        for i in range(width)
    ]


def graph_edits(cli, db, env, *items):
    script = ["BEGIN GRAPH EDITS"]
    for op, file in items:
        script.extend(f"{op} {scope} {file}" for scope in (DEFAULT, NAMED))
    script.append("COMMIT")
    # Relative fixture filenames, so paths containing spaces do not enter the grammar.
    result = subprocess.run(
        [cli, "dataset-transaction", db, "-", "--graph-memory-mib", "4"],
        input="\n".join(script) + "\n", cwd=db.parent, env=env, text=True,
        capture_output=True, timeout=300,
    )
    require(result.returncode == 0, result.stderr)


def sorted_digest(path, scratch):
    with tempfile.TemporaryFile(dir=scratch) as output:
        subprocess.run(
            ["sort", "-S", "32M", "-T", scratch, path], env={**os.environ, "LC_ALL": "C"},
            stdout=output, check=True, timeout=300,
        )
        output.seek(0)
        return hashlib.file_digest(output, "sha256").hexdigest()


def oracle(path, edges, width, updates):
    # Expected RDF is generated independently of the CLI, including the deleted base prefix.
    with path.open("w", encoding="utf-8") as out:
        def both(line):
            out.write(line)
            out.write(line.removesuffix(" .\n") + f" {NAMED} .\n")
        for edge in range(width, edges):
            both(base_line(edge))
        for line in change_lines(updates, width):
            both(line)


def compare(cli, home, edges, width, updates, workspace):
    seed = home / "seed"
    setup = home / "setup"
    setup.mkdir()
    env = {**os.environ, "TMPDIR": str(setup), "LC_ALL": "C"}
    with (home / "base.nt").open("w", encoding="utf-8") as base:
        base.writelines(base_line(i) for i in range(edges))
    (home / "deleted.nt").write_text("".join(base_line(i) for i in range(width)), encoding="utf-8")
    call(cli, "dataset-create", seed, env=env)
    call(cli, "dataset-update", seed, "-", stdin=f"CREATE GRAPH {NAMED}; CREATE GRAPH {EMPTY}", env=env)
    graph_edits(cli, seed, env, ("INSERT", "base.nt"))
    call(cli, "dataset-checkpoint", seed, "--memory-mib", str(workspace), env=env)
    call(cli, "dataset-vacuum", seed, env=env)
    for i in range(1, updates + 1):
        previous = home / ("even.nt" if i % 2 else "odd.nt")
        new = home / ("odd.nt" if i % 2 else "even.nt")
        new.write_text("".join(change_lines(i, width)), encoding="utf-8")
        graph_edits(cli, seed, env, ("DELETE", "deleted.nt" if i == 1 else previous.name), ("INSERT", new.name))

    expected_file = home / "expected.nq"
    oracle(expected_file, edges, width, updates)
    expected = sorted_digest(expected_file, setup)
    before = json.loads(call(cli, "dataset-health", seed, env=env))
    require(before["wal_segments"] == 2 * updates, f"unexpected seed WAL: {before}")
    bases = {file.name: digest(file) for file in seed.glob("graph-*.tb")}
    result = []
    for variant in ("wal-only", "full"):
        db = home / variant
        shutil.copytree(seed, db)
        scratch = home / f"scratch-{variant}"
        scratch.mkdir()
        bench_env = {**env, "TMPDIR": str(scratch)}
        require(digest(db / "HEAD") == digest(seed / "HEAD"), "input catalogs differ")
        metrics = measure(cli, db, scratch, variant, workspace, bench_env)
        health = json.loads(call(cli, "dataset-health", db, env=env))
        require(health["wal_segments"] == (2 if variant == "wal-only" else 0), f"unexpected WAL after {variant}")
        if variant == "wal-only":
            require({f.name: digest(f) for f in db.glob("graph-*.tb")} == bases, "WAL-only rewrote a base")
        for vacuum in (False, True):
            if vacuum:
                call(cli, "dataset-vacuum", db, env=env)
            require(call(cli, "dataset-verify", db, env=env) == "verified\t3 graphs\n", "verification failed")
            require(call(cli, "dataset-list", db, env=env).splitlines() == [DEFAULT, EMPTY, NAMED],
                    "graph inventory differs (including the empty graph)")
            export = home / "actual.nq"
            with export.open("w", encoding="utf-8") as output:
                call(cli, "dataset-export", db, "nquads", stdout=output, env=env)
            require(sorted_digest(export, setup) == expected, f"{variant} RDF differs (vacuum={vacuum})")
        result.append({"variant": variant, "wal_segments": health["wal_segments"],
                       "allocated_db_bytes_after_vacuum": footprint((db,)), **metrics})
    return {"wal_segments_before": before["wal_segments"], "expected_nquads_sha256": expected, "results": result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cli", type=Path)
    parser.add_argument("--edges-per-graph", type=int, default=250_000)
    parser.add_argument("--edits-per-graph", type=int, default=64)
    parser.add_argument("--commits", type=int, default=32)
    parser.add_argument("--workspace-mib", type=int, default=4)
    args = parser.parse_args()
    if platform.system() != "Linux" or not Path("/proc/self/fd").is_dir():
        parser.error("requires Linux wait4 and procfs")
    if not (1 <= args.edits_per_graph < args.edges_per_graph and args.commits >= 2 and args.workspace_mib >= 1):
        parser.error("expected 0 < edits < edges, at least 2 commits, and at least 1 MiB workspace")
    cli = args.cli.resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="triplebit-maintenance-") as home:
        evidence = compare(cli, Path(home), args.edges_per_graph, args.edits_per_graph, args.commits, args.workspace_mib)
    print(json.dumps({"platform": platform.platform(), "cli_sha256": digest(cli),
                      "edges_per_graph": args.edges_per_graph, "edits_per_graph": args.edits_per_graph,
                      "commits": args.commits, "workspace_mib_per_graph": args.workspace_mib,
                      "minimum_sample_ns": SAMPLE_NS, **evidence}, indent=2))


if __name__ == "__main__":
    main()
