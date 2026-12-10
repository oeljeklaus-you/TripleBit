"""Measure the sum of simultaneous worker RSS on a synthetic Linux graph."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import Event, Thread
import time
from unittest.mock import patch

from http_worker_test import PRED, ask, serving, wait_for
from triplebit_http import memory_explorer


def rss_kib(worker):
    try:
        with open(f"/proc/{worker.child.pid}/status", encoding="utf-8") as status:
            return next((int(line.split()[1]) for line in status if line.startswith("VmRSS:")), 0)
    except (FileNotFoundError, ProcessLookupError):
        return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("cli", "probe", "worker"):
        parser.add_argument(name, type=lambda value: Path(value).resolve())
    parser.add_argument("--edges", type=int, default=1_000_000)
    args = parser.parse_args()
    if not Path("/proc/self/status").exists() or args.edges < 2:
        parser.error("requires Linux /proc and at least two edges")
    children = []
    hold, response_ready, release, done = Event(), Event(), Event(), Event()

    class ObservedWorker(memory_explorer._Worker):
        def __init__(self, command):
            super().__init__(command)
            children.append(self)

        def query(self, frame, deadline, control):
            value = super().query(frame, deadline, control)
            if hold.is_set():
                response_ready.set()
                if not release.wait(max(0, deadline - time.monotonic())):
                    raise TimeoutError
            return value

    peak = [0, 0]

    def sample():
        while not done.is_set():
            readings = [rss_kib(child) for child in list(children)]
            peak[0] = max(peak[0], sum(readings))
            peak[1] = max(peak[1], sum(rss != 0 for rss in readings))
            done.wait(0.01)

    with TemporaryDirectory() as tmp:
        graph, data = (Path(tmp) / name for name in ("dataset", "input.nt"))
        with data.open("w") as file:
            file.write(f"<urn:a> <{PRED}> <urn:b> .\n<urn:b> <{PRED}> <urn:d> .\n")
            for i in range(args.edges - 2):
                file.write(f"<urn:chain:{i}> <{PRED}> <urn:chain:{i+1}> .\n")
        subprocess.run([args.probe, "seed", graph, data], check=True)
        with (patch.object(memory_explorer, "_Worker", ObservedWorker),
              serving(args.cli, graph, False, dataset=True, timeout_ms=30000,
                      memory_explorer=args.worker, memory_predicate=PRED) as base,
              ThreadPoolExecutor(max_workers=1) as pool):
            expected = None

            def initial():
                nonlocal expected
                result = ask(base)
                if result[:2] == (200, "memory"):
                    expected = result
                return expected is not None

            wait_for(initial, seconds=60)
            assert len(expected[2]["edges"]) == 2
            warm = rss_kib(children[0])
            sampler = Thread(target=sample)
            sampler.start()
            hold.set()
            pending = pool.submit(ask, base, version=expected[2]["version"])
            try:
                assert response_ready.wait(2)
                subprocess.run([args.cli, "dataset-update", graph, "-"], check=True, capture_output=True,
                               input=f"INSERT DATA {{ <urn:a> <{PRED}> <urn:d> . }}".encode())
                hold.clear()

                def switched():
                    result = ask(base)
                    return (result[:2] == (200, "memory") and len(result[2]["edges"]) == 1
                            and result[2]["version"] != expected[2]["version"])

                wait_for(switched, seconds=20)
                # Allow at least one sample after the resident switch.
                wait_for(lambda: peak[1] == 2 and peak[0] > warm)
            finally:
                hold.clear()
                release.set()
                done.set()
                sampler.join()
            assert pending.result(timeout=3) == expected
            wait_for(lambda: children[0].child.poll() is not None)
    assert peak[1] == 2
    print(json.dumps({"fixture_edges": args.edges, "sample_interval_ms": 10,
                      "warm_helper_rss_kib": warm, "peak_sum_worker_rss_kib": peak[0],
                      "peak_live_workers": peak[1]}))


if __name__ == "__main__":
    main()
