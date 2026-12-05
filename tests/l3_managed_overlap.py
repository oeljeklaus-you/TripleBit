#!/usr/bin/env python3
"""Isolated L3 managed check: pinned S3 graph, real checkpoint and atomic two-graph writes."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from threading import Event
import time

clock = time.perf_counter_ns
predicate = "<urn:measure:version>"
subject = "<urn:measure:marker>"
other = "<urn:other>"


def value(i):
    return f"<urn:measure:v:{i}>"


def row(i):
    return f"{subject} {predicate} {value(i)} .\n"


def hash_file(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def measures(samples):
    by_delay = sorted(s["duration_ns"] for s in samples)
    if not by_delay:
        return {}
    return {"count": len(by_delay), "p95_ns": by_delay[(95 * len(by_delay) + 99) // 100 - 1],
            "p99_ns": by_delay[(99 * len(by_delay) + 99) // 100 - 1], "max_ns": by_delay[-1]}


def measure(args, scale, mode):
    from http_service import serving, with_busy_retry
    from triplebit_http import Client

    source = args.root / f"scale-{scale}"
    manifest = json.loads((source / "manifest.json").read_text())
    data = source / "graph.nt"
    digest = hash_file(data)
    assert digest == manifest["nt_sha256"]
    work = args.output / (f"{scale}-{mode}-" + args.read_backend)
    work.mkdir()
    db = work / "store"
    shutil.copytree(source / "managed-seed", db)
    flags = ["--graph-memory-mib", "4"] if mode == "bounded" else []

    def edit(script, selected=flags):
        return subprocess.run([args.cli, "dataset-transaction", db, "-", *selected], input=script,
                              cwd=work, text=True, capture_output=True, timeout=120)
    old = work / "old.nt"
    new = work / "new.nt"
    new.write_text(row(0))
    setup = edit(f"BEGIN GRAPH EDITS\nINSERT DEFAULT new.nt\nINSERT {other} new.nt\nCOMMIT\n",
                 ["--graph-memory-mib", "4"])
    assert setup.returncode == 0 and "inserted 2 triples" in setup.stderr, setup

    case = manifest["cases"]["point"]
    query = case["query"].replace("SELECT ?o", "SELECT ?o ?a ?b").rsplit("}", 1)[0]
    query += f". {subject} {predicate} ?a . GRAPH {other} {{ {subject} {predicate} ?b }} }}"
    ready = [Event(), Event()]
    maintenance, checkpoint_finished, finished = Event(), Event(), Event()
    publication_boundary = Event()
    epoch = clock()

    def read(url, idx):
        client = Client(url, timeout=60)
        samples = []
        while len(samples) < args.reads or (not (finished.is_set() and checkpoint_finished.is_set())
                                            and len(samples) < args.reads * 40):
            begin = clock() - epoch
            ready[idx].set()
            result, retries = with_busy_retry(lambda: client.query(query))
            assert Counter(o for o, _, _ in result.rows) == case["bag"], result
            bounds = {(a, b) for _, a, b in result.rows}
            assert len(bounds) == 1
            a, b = next(iter(bounds))
            assert a == b and a.startswith("<urn:measure:v:"), bounds
            version = int(a.removesuffix(">").rsplit(":", 1)[1])
            assert not samples or version >= samples[-1]["version"], samples
            samples.append({"start_ns": begin, "duration_ns": clock() - epoch - begin,
                            "version": version, "busy_retries": retries})
            if not (finished.is_set() and checkpoint_finished.is_set()):
                time.sleep(0.1)
        # Keep one post-commit read, even when the overlap sample limit was reached.
        assert finished.wait(120), "writer never finished"
        begin = clock() - epoch
        final, retries = with_busy_retry(lambda: client.query(query))
        assert Counter(o for o, _, _ in final.rows) == case["bag"]
        assert {(a, b) for _, a, b in final.rows} == {(value(args.commits), value(args.commits))}
        samples.append({"start_ns": begin, "duration_ns": clock() - epoch - begin,
                        "version": args.commits, "busy_retries": retries})
        return samples

    def checkpoint():
        for event in ready:
            assert event.wait(30), "readers did not start"
        begin = clock() - epoch
        timing_flag = ["--timing"] if args.checkpoint_timing else []
        if args.no_locked_rebuild:
            timing_flag.append("--no-locked-rebuild")
        with subprocess.Popen([args.cli, "dataset-checkpoint", db, "--memory-mib", "64", "--progress", *timing_flag],
                              text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as task:
            samples = []
            for line in task.stderr:
                stage = json.loads(line)
                samples.append({"offset_ns": clock() - epoch, **stage})
                if stage["phase"] == "started":
                    maintenance.set()
                if stage["phase"] == "waiting_to_publish":
                    publication_boundary.set()
            output = task.stdout.read()
            status = task.wait(timeout=5)
            assert status == 0 or (args.no_locked_rebuild and status == 75), (status, samples, output)
        end = clock() - epoch
        outcome = {"start_ns": begin, "end_ns": end, "stages": samples}
        if args.checkpoint_timing:
            report = json.loads(output)
            deferred = status == 75
            assert report["compacted_graphs"] == (0 if deferred else 2)
            assert report.get("deferred", False) == deferred
            if deferred:
                assert samples[-1]["phase"] == "deferred"
                assert all(not a["locked_rebuild"] and a["install_ns"] == a["catalog_publish_ns"] == 0
                           for a in report["attempts"])
            assert len(report["attempts"]) == 1 + sum(x["phase"] in {"restaging", "retrying"} for x in samples)
            outcome["timing"] = report
        else:
            assert output == "checkpointed\t2 graphs\n", (samples, output)
        checkpoint_finished.set()
        return outcome

    def write():
        try:
            assert maintenance.wait(60), "checkpoint never acquired the writer lock"
            samples = []
            for ordinal in range(1, args.commits + 1):
                if ordinal == args.gate_ordinal:
                    assert publication_boundary.wait(90), "checkpoint never finished staging"
                old.write_text(row(ordinal - 1))
                new.write_text(row(ordinal))
                for attempt in range(1, 4):
                    begin = clock() - epoch
                    p = edit(f"BEGIN GRAPH EDITS\nDELETE DEFAULT old.nt\nDELETE {other} old.nt\n"
                             f"INSERT DEFAULT new.nt\nINSERT {other} new.nt\nCOMMIT\n")
                    end = clock() - epoch
                    conflict = "dataset transaction conflict: edited graph changed" in p.stderr
                    samples.append({"version": ordinal, "attempt": attempt, "start_ns": begin,
                                    "duration_ns": end - begin, "status": "conflict" if conflict else "committed"})
                    if not p.returncode:
                        assert p.stderr == "committed: deleted 2, inserted 2 triples\n", p
                        break
                    assert conflict and attempt < 3, p
            return samples
        finally:
            finished.set()

    with serving(args.cli, db, False, dataset=True, workers=2, queue_size=4, timeout_ms=60000,
                 dataset_disk_reads=args.read_backend == "disk") as url:
        with ThreadPoolExecutor(max_workers=4) as pool:
            cp, wr = pool.submit(checkpoint), pool.submit(write)
            rd = [pool.submit(read, url, idx) for idx in range(2)]
            obs = cp.result(timeout=180)
            writes = wr.result(timeout=360)
            readers = [f.result(timeout=360) for f in rd]
    mid = next(x["offset_ns"] for x in obs["stages"] if x["phase"] == "started")
    end = obs["end_ns"]

    def overlap(sample):
        return sample["start_ns"] < end and sample["start_ns"] + sample["duration_ns"] > mid

    reads = [sample for samples in readers for sample in samples]
    assert any(map(overlap, reads)) and any(map(overlap, writes)), (obs, reads, writes)
    assert sum(w["status"] == "committed" for w in writes) == args.commits
    # Save samples before the untimed export so unfinished verification is explicit.
    result = {"mode": mode, "read_backend": args.read_backend, "input_edges": scale, "nt_sha256": digest, "cli_sha256": hash_file(args.cli),
              "platform": platform.platform(), "readers": readers, "writer_attempts": writes, "checkpoint": obs,
              "read": measures(reads), "read_overlap": measures([r for r in reads if overlap(r)]),
              "write": measures(writes), "write_overlap": measures([w for w in writes if overlap(w)]),
              "acknowledged_edits_per_sec": args.commits * 4e9 /
              (writes[-1]["start_ns"] + writes[-1]["duration_ns"] - writes[0]["start_ns"])}
    initial_staging_end = next(x["offset_ns"] for x in obs["stages"] if x["phase"] == "waiting_to_publish")
    result["first_stage_ns"] = initial_staging_end - mid
    result["optimistic_restages"] = sum(x["phase"] == "restaging" for x in obs["stages"])
    result["checkpoint_retries"] = sum(x["phase"] == "retrying" for x in obs["stages"])
    result["commits_during_first_stage"] = sum(
        w["status"] == "committed" and mid <= w["start_ns"] + w["duration_ns"] <= initial_staging_end
        for w in writes)
    if args.gate_ordinal:
        assert result["commits_during_first_stage"] == args.gate_ordinal - 1, result
        result["after_gate_attempts"] = [w for w in writes if w["version"] >= args.gate_ordinal]
    result_path = work / "samples.json"
    result_path.write_text(json.dumps(result, indent=2) + "\n")
    result["reopened_sha256"] = reopen(args.cli, work, db, data, args.commits)
    if obs.get("timing", {}).get("deferred"):
        retry = subprocess.run([args.cli, "dataset-checkpoint", db, "--memory-mib", "64", "--timing",
                                "--no-locked-rebuild"], capture_output=True, text=True, check=True, timeout=120)
        report = json.loads(retry.stdout)
        assert not report["deferred"] and report["compacted_graphs"] == 2, report
        assert reopen(args.cli, work, db, data, args.commits) == result["reopened_sha256"]
        result["retry"] = report
    result_path.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: result[k] for k in ("mode", "read_backend", "input_edges", "read", "write",
                                            "acknowledged_edits_per_sec", "reopened_sha256")}), flush=True)


def reopen(cli, work, db, data, version):
    expected = work / "expected.nq"
    with expected.open("wb") as output, data.open("rb") as original:
        shutil.copyfileobj(original, output)
        output.write(row(version).encode())
        output.write((row(version).removesuffix(" .\n") + f" {other} .\n").encode())
    captured = work / "captured.nq"
    with captured.open("wb") as output:
        subprocess.run([cli, "dataset-export", db, "nquads"], stdout=output, check=True, timeout=180)

    def sorted_digest(path):
        with subprocess.Popen(["sort", "--buffer-size=128M", "-T", work, path],
                              env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"}, stdout=subprocess.PIPE) as sort:
            sha = hashlib.file_digest(sort.stdout, "sha256").hexdigest()
            assert sort.wait(timeout=60) == 0
            path.unlink()
            return sha

    target, actual = sorted_digest(expected), sorted_digest(captured)
    assert target == actual, (target, actual)
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("repo", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--commits", type=int, default=12)
    parser.add_argument("--gate-ordinal", type=int, default=0,
                        help="hold this transaction until the checkpoint reaches waiting_to_publish")
    parser.add_argument("--reads", type=int, default=8, help="minimum per client")
    parser.add_argument("--scales", type=int, nargs="+", default=[1000000, 10000000])
    parser.add_argument("--read-backend", choices=("eager", "disk"), default="disk")
    parser.add_argument("--no-locked-rebuild", action="store_true",
                        help="test deferral and quiet retry; implies --checkpoint-timing")
    parser.add_argument("--checkpoint-timing", action="store_true", help="collect phase timings on supported builds")
    parser.add_argument("--write-modes", choices=("eager", "bounded"), nargs="+", default=["bounded"])
    args = parser.parse_args()
    if args.no_locked_rebuild:
        args.checkpoint_timing = True
    if args.gate_ordinal and not 2 <= args.gate_ordinal <= args.commits:
        parser.error("--gate-ordinal must be between 2 and --commits")
    args.cli = (args.repo / "build/triplebit").resolve(strict=True)
    sys.path[:0] = [str(args.repo / "python"), str(args.repo / "tests")]
    args.output.mkdir()
    for scale in args.scales:
        for mode in args.write_modes:
            measure(args, scale, mode)
