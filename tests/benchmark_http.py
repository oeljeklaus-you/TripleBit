"""Check HTTP snapshot consistency and measure 16 readers during continuous commits."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
from threading import Barrier, Event
import time

from http_service import serving, with_busy_retry

ROOT = Path(__file__).resolve().parents[1]


def percentiles(latencies):
    samples = sorted(latencies)
    return {f"p{p}_ms": round(samples[math.ceil(len(samples) * p / 100) - 1] * 1000, 3)
            for p in (95, 99)}


def measure(binary, db, items, rounds):
    from triplebit_http import Client
    readers = 16
    start = Barrier(readers + 1, timeout=30)
    done = Event()
    expected = {f"<urn:item{i}>" for i in range(items)}
    query = "SELECT ?s ?a ?b { ?s <urn:kind> <urn:item> . <urn:left> <urn:v> ?a . <urn:right> <urn:v> ?b }"
    with serving(binary, db, True, workers=8, queue_size=32) as url:
        def read():
            client = Client(url)
            latencies = []
            retries = 0
            start.wait()
            for _ in range(rounds):
                t = time.monotonic()
                result, busy = with_busy_retry(lambda: client.query(query))
                retries += busy
                latencies.append(time.monotonic() - t)
                versions = {(a, b) for _, a, b in result.rows}
                assert len(versions) == 1 and all(a == b for a, b in versions), "mixed snapshot"
                assert len(result.rows) == items and {s for s, _, _ in result.rows} == expected
            return latencies, retries

        def write():
            client = Client(url)
            commits = []
            retries = visibility_retries = 0
            start.wait()
            begin = time.monotonic()
            while not done.is_set() or not commits:
                prior = len(commits)
                old, new = (f"<urn:v{i}>" for i in (prior, prior + 1))
                t = time.monotonic()
                _, busy = with_busy_retry(lambda: client.update(
                    f"DELETE DATA {{ <urn:left> <urn:v> {old} . <urn:right> <urn:v> {old} }}; "
                    f"INSERT DATA {{ <urn:left> <urn:v> {new} . <urn:right> <urn:v> {new} }}"))
                retries += busy
                commits.append(time.monotonic() - t)
                visible, busy = with_busy_retry(lambda: client.query(
                    f"ASK {{ <urn:left> <urn:v> {new} . <urn:right> <urn:v> {new} }}"))
                visibility_retries += busy
                assert visible
            return commits, time.monotonic() - begin, retries, visibility_retries

        with ThreadPoolExecutor(max_workers=readers + 1) as callers:
            writer = callers.submit(write)
            tasks = [callers.submit(read) for _ in range(readers)]
            try:
                reads = [task.result() for task in tasks]
            finally:
                done.set()
            writes, duration, write_retries, visibility_retries = writer.result()
    times = [elapsed for latencies, _ in reads for elapsed in latencies]
    return {"busy_retries": {"read": sum(retries for _, retries in reads), "write": write_retries,
                             "visibility": visibility_retries},
            "clients": readers, "writers": 1, "workers": 8, "reads": len(times), "commits": len(writes),
            "write_commits_per_second_including_visibility_check": round(len(writes) / duration, 3),
            "read": percentiles(times), "write": percentiles(writes), "rows_per_read": items,
            "platform": platform.platform(), "python": platform.python_version()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--items", type=int, default=256)
    parser.add_argument("--rounds", type=int, default=40)
    args = parser.parse_args()
    if min(args.items, args.rounds) < 1:
        parser.error("items and rounds must be positive")
    sys.path.insert(0, str(ROOT / "python"))
    with tempfile.TemporaryDirectory() as temp:
        db = Path(temp) / "mixed.tb"
        initial = "".join(f"<urn:item{i}> <urn:kind> <urn:item> .\n" for i in range(args.items))
        initial += "<urn:left> <urn:v> <urn:v0> .\n<urn:right> <urn:v> <urn:v0> .\n"
        subprocess.run([args.binary.resolve(), "build", "-", db], input=initial.encode(), check=True)
        print(json.dumps(measure(args.binary.resolve(), db, args.items, args.rounds), sort_keys=True))
