#!/usr/bin/env python3
"""Same-fixture full checkpoint with four writers and two HTTP readers."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import file_digest
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from threading import Event
import time

from http_service import serving, with_busy_retry
from l3_managed_overlap import hash_file, measures

GRAPHS = ("DEFAULT", "DEFAULT", "<urn:other>", "<urn:aux>")
TXNS = 120
QUERY = """SELECT ?a ?b ?c ?d WHERE {
  <urn:test:w:0> <urn:test:p> ?a .
  <urn:test:w:1> <urn:test:p> ?b .
  GRAPH <urn:other> { <urn:test:w:2> <urn:test:p> ?c }
  GRAPH <urn:aux> { <urn:test:w:3> <urn:test:p> ?d }
}"""


def term(lane, version):
    return f"<urn:test:v:{lane}:{version}>"


def row(lane, version):
    return f"<urn:test:w:{lane}> <urn:test:p> {term(lane, version)} .\n"


def exercise(cli, fixture, work):
    from triplebit_http import Client

    work.mkdir(parents=True)
    data = fixture / "graph.nt"
    manifest = json.loads((fixture / "manifest.json").read_text())
    assert hash_file(data) == manifest["nt_sha256"]
    db = work / "store"
    shutil.copytree(fixture / "managed-seed", db)

    def command(*args, script=None):
        return subprocess.run([cli, *args], input=script, text=True, cwd=work,
                              capture_output=True, timeout=90)

    result = command("dataset-update", db, "-", script="CREATE GRAPH <urn:aux>")
    assert result.returncode == 0, result
    for lane, graph in enumerate(GRAPHS):
        (work / f"new{lane}.nt").write_text(row(lane, 0))
        result = command("dataset-transaction", db, "-", "--graph-memory-mib", "4",
                         script=f"BEGIN GRAPH EDITS\nINSERT {graph} new{lane}.nt\nCOMMIT\n")
        assert result.returncode == 0 and result.stderr == "committed: deleted 0, inserted 1 triples\n", result

    start, stop = Event(), Event()
    ready = [Event(), Event()]
    epoch = time.perf_counter_ns()

    def timestamp():
        return time.perf_counter_ns() - epoch

    def writer(lane):
        assert start.wait(20)
        graph = GRAPHS[lane]
        samples = []
        for version in range(1, TXNS + 1):
            (work / f"old{lane}.nt").write_text(row(lane, version - 1))
            (work / f"new{lane}.nt").write_text(row(lane, version))
            script = f"BEGIN GRAPH EDITS\nDELETE {graph} old{lane}.nt\nINSERT {graph} new{lane}.nt\nCOMMIT\n"
            submitted = timestamp()
            for attempt in range(50):
                t = timestamp()
                result = command("dataset-transaction", db, "-", "--graph-memory-mib", "4", script=script)
                end = timestamp()
                sample = dict(n=version, attempt=attempt, start_ns=t, duration_ns=end - t)
                if result.returncode == 0:
                    assert result.stderr == "committed: deleted 1, inserted 1 triples\n", result
                    samples.append(dict(sample, status="ok", unit_start=submitted, unit_ns=end - submitted))
                    break
                assert "transaction conflict: edited graph changed after begin" in result.stderr, result
                samples.append(dict(sample, status="conflict"))
                time.sleep(.002 + ((lane + version + attempt) % 7) * .0007)
            else:
                raise RuntimeError(f"lane {lane} exceeded conflict retry cap at version {version}")
        return samples

    def reader(url, i):
        client = Client(url, timeout=60)
        samples, previous = [], [0] * 4

        def poll():
            t = timestamp()
            result, retries = with_busy_retry(lambda: client.query(QUERY))
            e = timestamp() - t
            assert len(result.rows) == 1, result.rows
            versions = [int(v.removesuffix(">").rsplit(":", 1)[1]) for v in result.rows[0]]
            assert len(versions) == 4
            assert all(actual == term(lane, v) and previous[lane] <= v <= TXNS
                       for lane, (actual, v) in enumerate(zip(result.rows[0], versions)))
            previous[:] = versions
            samples.append(dict(start_ns=t, duration_ns=e, versions=versions, busy_retries=retries))

        poll()
        ready[i].set()
        assert start.wait(20)
        while not stop.wait(.075):
            poll()
        poll()
        assert previous == [TXNS] * 4
        return samples

    def checkpoint():
        assert start.wait(20)
        time.sleep(.35)  # natural overlap, no publication gate
        t = timestamp()
        result = command("dataset-checkpoint", db, "--timing", "--progress", "--memory-mib", "64")
        elapsed = timestamp() - t
        assert result.returncode == 0, result
        return dict(start_ns=t, duration_ns=elapsed, full=json.loads(result.stdout),
                    progress=[json.loads(line) for line in result.stderr.splitlines()])

    with serving(cli, db, False, dataset=True, workers=2, queue_size=4, timeout_ms=60000,
                 dataset_disk_reads=True) as url:
        with ThreadPoolExecutor(max_workers=7) as pool:
            rr = [pool.submit(reader, url, i) for i in range(2)]
            ww = [pool.submit(writer, i) for i in range(4)]
            mm = pool.submit(checkpoint)
            assert all(e.wait(20) for e in ready)
            begin = timestamp()
            start.set()
            try:
                writers = [job.result(timeout=220) for job in ww]
                writer_wall = timestamp() - begin
                maintenance = mm.result(timeout=100)
            finally:
                stop.set()
            readers = [job.result(timeout=90) for job in rr]

    acks = [entry for lane in writers for entry in lane if entry["status"] == "ok"]
    assert len(acks) == 4 * TXNS
    expected, observed = (work / name for name in ("expected.nq", "observed.nq"))
    with expected.open("wb") as out, data.open("rb") as inp:
        shutil.copyfileobj(inp, out)
        for lane, graph in enumerate(GRAPHS):
            nt = row(lane, TXNS)
            out.write((nt if graph == "DEFAULT" else nt.removesuffix(" .\n") + f" {graph} .\n").encode())
    with observed.open("wb") as out:
        subprocess.run([cli, "dataset-export", db, "nquads"], stdout=out, check=True, timeout=180)

    def sorted_digest(path):
        with subprocess.Popen(["sort", "--buffer-size=128M", "-T", work, path],
                              env={**os.environ, "LC_ALL": "C"}, stdout=subprocess.PIPE) as proc:
            digest = file_digest(proc.stdout, "sha256").hexdigest()
            assert proc.wait(timeout=90) == 0
        path.unlink()
        return digest

    digest = sorted_digest(expected)
    assert sorted_digest(observed) == digest
    report = dict(maintenance=maintenance, writer_wall_ns=writer_wall, writer_samples=writers,
                  writer_ack=measures([dict(duration_ns=v["unit_ns"]) for v in acks]),
                  reader_samples=readers, cli_sha256=hash_file(cli), reopened_sha256=digest)
    (work / "samples.json").write_text(json.dumps(report, separators=(",", ":")) + "\n")
    shutil.rmtree(db)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixtures", type=Path)
    parser.add_argument("cli", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("scales", type=int, nargs="*", default=[1_000_000, 10_000_000])
    args = parser.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
    for scale in args.scales:
        exercise(args.cli.resolve(), args.fixtures.resolve() / f"scale-{scale}",
                 args.output.resolve() / str(scale))
