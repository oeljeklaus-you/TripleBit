#!/usr/bin/env python3
"""Measure phases using the explicit diagnostic patch, not a stock CLI."""
import collections
import json
from pathlib import Path
import subprocess
import sys
import time

binary, seeds, logs = (Path(arg).resolve() for arg in sys.argv[1:4])
logs.mkdir(parents=True, exist_ok=True)
for points in (65536, 1000000):
    seed = seeds / f"seed-{points}"
    head = (seed / "HEAD").read_bytes()
    logfile = logs / f"{points}.stderr"
    samples = []
    with logfile.open("wb") as log:
        proc = subprocess.Popen(
            [str(binary), "dataset-protocol-worker", str(seed), "--scope-default-reads",
             "--memory-mib", "64", "--graph-memory-mib", "64", "--timeout-ms", "15000"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log)
        try:
            for i in range(1020):
                idx = (i * 997) % points if i % 2 else i % 32
                body = f"SELECT ?o WHERE {{ <urn:p:{idx}> <urn:pred> ?o }}".encode()
                start = time.perf_counter_ns()
                proc.stdin.write(b"Q " + str(len(body)).encode() + b"\n" + body)
                proc.stdin.flush()
                header = proc.stdout.readline().split()
                assert len(header) == 6 and header[0] == b"OK", header
                response = proc.stdout.read(int(header[-1]))
                elapsed = time.perf_counter_ns() - start
                assert response.decode().splitlines() == ["?o", f"<urn:v:{idx}>"], response
                if i >= 20:
                    samples.append(elapsed)
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=15) == 0
    assert (seed / "HEAD").read_bytes() == head
    phases, details = [], []
    counters = collections.defaultdict(list)
    for line in logfile.read_text().splitlines():
        if line.startswith("POINT_DETAIL "):
            _, label, value = line.split()
            counters[label].append(int(value))
        elif line.startswith("POINT_PHASE "):
            phases.append(list(map(int, line.split()[1:])))
            details.append({k: {"calls": len(v), "sum_ns": sum(v)} for k, v in counters.items()})
            counters.clear()
    assert len(phases) == 1020 and all(len(row) == 5 for row in phases)
    print(json.dumps(dict(points=points, client_samples_ns=samples, phase_samples_ns=phases[20:],
        columns=["total_ns", "parse_ns", "preopen_ns", "open_ns", "query_ns"],
        detail_aggregate=details[20:], exact=1000)), flush=True)
