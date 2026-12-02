"""Measure verified HTTP point reads overlapping a TripleBit WAL checkpoint."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import math
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import time
from urllib.request import ProxyHandler, build_opener

from s3_http_reads import server
from s3_imports import verified_manifest
from s3_mutations import post
from s3_patents import patent


def checkpoint(cli, db):
    begin = time.perf_counter_ns()
    subprocess.run([cli, "checkpoint", db], check=True, timeout=1200)
    return begin, time.perf_counter_ns()


def exercise(directory, cli, manifest, work, deletions=4096):
    db = work / "active.tb"
    shutil.copy2(directory / "snapshot.tb", db)
    probe_subject = patent(manifest["anchor"]).encode()
    change = work / "delete.nt"
    count = 0
    with (directory / "graph.nt").open("rb") as nt, change.open("xb") as out:
        for line in nt:
            if line.split(b" ", 1)[0] == probe_subject:
                continue
            out.write(line)
            count += 1
            if count == deletions:
                break
    if count != deletions:
        raise ValueError("not enough edges outside the probe subject")
    subprocess.run([cli, "delete", db, change, "--memory-mib", "64"], check=True)
    wal = Path(str(db) + ".wal")
    if not any(wal.glob("*.txn")):
        raise AssertionError("checkpoint requires a live committed WAL")
    case = manifest["cases"]["point"]
    opener = build_opener(ProxyHandler({}))
    samples = []
    with server("triplebit", db, cli, opener) as url, ThreadPoolExecutor(max_workers=1) as pool:
        def read():
            start = time.perf_counter_ns()
            data = json.loads(post(opener, url, "query", case["query"]))
            end = time.perf_counter_ns()
            rows = data["results"]["bindings"]
            if (data["head"]["vars"] != ["o"] or any(r["o"]["type"] != "uri" for r in rows)
                    or Counter("<" + r["o"]["value"] + ">" for r in rows) != case["bag"]):
                raise AssertionError("inconsistent checkpoint read")
            return start, end

        for _ in range(3):
            read()
        future = pool.submit(checkpoint, cli, db)
        while not future.done():
            samples.append(read())
        begin, end = future.result()
        read()
    overlapping = [[a - begin, b - a] for a, b in samples if a < end and b > begin]
    if not overlapping:
        raise ValueError("no overlapping reads for p99")
    verified = int(subprocess.check_output([cli, "verify", db], text=True).split()[1])
    if verified != manifest["scale"] - count or any(wal.glob("*.txn")):
        raise AssertionError("checkpointed contents or WAL reclamation differ")
    durations = sorted(row[1] for row in overlapping)
    return {"engine": "triplebit", "scale": manifest["scale"], "nt_sha256": manifest["nt_sha256"],
            "query": case["query"], "deleted": count, "verified_rows": verified, "checkpoint_ns": end - begin,
            "overlap_samples": len(durations), "read_p99_ns": durations[math.ceil(.99 * len(durations)) - 1],
            "request_start_offset_and_duration_ns": overlapping}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("cli", type=Path)
    args = parser.parse_args()
    directory = args.directory.resolve()
    with TemporaryDirectory(dir=directory) as tmp:
        result = exercise(directory, args.cli.resolve(), verified_manifest(directory), Path(tmp))
    with (directory / "checkpoint.json").open("x") as output:
        json.dump(result, output)
        output.write("\n")
    print(json.dumps({k: v for k, v in result.items() if k != "request_start_offset_and_duration_ns"}))
