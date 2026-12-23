"""Compare installed service metrics before and after managed metadata observation.

One native binary and exact synthetic catalog. Authenticated operator scrapes
and independent read requests, no writes, no audit and no default flag changes.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import secrets
import selectors
import subprocess
import sys
import tempfile
from time import perf_counter_ns, sleep
from urllib.parse import urlsplit

from benchmark_managed_http_mix import native, measure_ms


def hashes(root):
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file()}


def run(binary, base_package, candidate_package, root, graphs, samples, repeats, throttle_comparison=False):
    db = root / "dataset"
    native(binary, "dataset-create", db)
    names = [f"<urn:metrics:g:{i}>" for i in range(graphs)]
    native(binary, "dataset-update", db, "-", data=(
        "; ".join(f"CREATE GRAPH {g}" for g in names) +
        "; INSERT DATA { <urn:marker> <urn:predicate> <urn:value> }").encode())
    native(binary, "dataset-update", db, "-", data=(
        "INSERT DATA { " + " ".join(f"GRAPH {g} {{ <urn:s> <urn:p> <urn:o> }}" for g in names) +
        " }").encode())
    proof = json.loads(native(binary, "dataset-health", db))
    assert proof["status"] == "ready" and proof["named_graphs"] == graphs
    assert proof["wal_segments"] > 0
    before = hashes(db)
    operator = secrets.token_urlsafe(32)
    reader = secrets.token_urlsafe(32)
    config = root / "auth.json"
    fd = os.open(config, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as stream:
        json.dump({"version": 1, "tokens": [
            {"role": role, "sha256": hashlib.sha256(secret.encode()).hexdigest()}
            for role, secret in (("operator", operator), ("read", reader))]}, stream)

    def arm(mode, package, trial):
        log = root / f"{trial}-{mode}.log"
        env = {**os.environ, "PYTHONPATH": str(package)}
        with log.open("wb") as errors, subprocess.Popen(
            [sys.executable, "-m", "triplebit_http.server", str(db), "--binary", str(binary),
             "--port", "0", "--dataset", "--dataset-disk-reads", "--workers", "4",
             "--auth-config", str(config)], env=env, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=errors, text=True) as child:
            try:
                with selectors.DefaultSelector() as selector:
                    selector.register(child.stdout, selectors.EVENT_READ)
                    assert selector.select(15), "service start timed out"
                url = child.stdout.readline().strip()
                assert url.startswith("http://127.0.0.1:"), url
                port = urlsplit(url).port

                def call(route, token, payload=None):
                    c = HTTPConnection("127.0.0.1", port, timeout=10)
                    headers = {"Authorization": "Bearer "+token}
                    if payload is not None:
                        headers.update({"Content-Type": "application/sparql-query",
                                        "Accept": "application/sparql-results+json"})
                    try:
                        start = perf_counter_ns()
                        c.request("POST" if payload is not None else "GET", route, payload, headers)
                        r = c.getresponse()
                        body = r.read(65537)
                        elapsed = perf_counter_ns()-start
                        assert r.status == 200 and len(body) <= 65536, (r.status, route)
                        return body, elapsed
                    finally:
                        c.close()

                def scrape():
                    body, elapsed = call("/v1/metrics", operator)
                    values = {name: int(value) for line in body.decode().splitlines()
                              if line.startswith(("triplebit_managed_catalog_enabled ",
                                                  "triplebit_managed_metadata_observed ", "triplebit_managed_metadata_throttled ",
                                                  "triplebit_managed_graphs ",
                                                  "triplebit_managed_named_graphs ",
                                                  "triplebit_managed_wal_segments "))
                              for name, value in [line.split()]}
                    if mode == "candidate" or throttle_comparison:
                        assert values["triplebit_managed_catalog_enabled"] == 1
                        observed = values["triplebit_managed_metadata_observed"]
                        assert observed in (0, 1)
                        if observed:
                            assert values["triplebit_managed_graphs"] == proof["graphs"]
                            assert values["triplebit_managed_named_graphs"] == proof["named_graphs"]
                            assert values["triplebit_managed_wal_segments"] == proof["wal_segments"]
                        else:
                            assert not any(k in values for k in ("triplebit_managed_graphs",
                                "triplebit_managed_named_graphs", "triplebit_managed_wal_segments"))
                        if throttle_comparison and mode == "candidate":
                            assert values["triplebit_managed_metadata_throttled"] in (0,1)
                            assert not (observed and values["triplebit_managed_metadata_throttled"])
                    else:
                        assert not values
                        observed = None
                    return elapsed, observed, values.get("triplebit_managed_metadata_throttled")

                def read():
                    body, elapsed = call("/v1/sparql", reader,
                        b"ASK { <urn:marker> <urn:predicate> <urn:value> }")
                    assert json.loads(body)["boolean"] is True
                    return elapsed

                for _ in range(4):
                    read();scrape()
                if throttle_comparison:
                    sleep(1.05)
                serial = [scrape() for _ in range(samples)]
                if (mode == "candidate" and not throttle_comparison) or (mode == "baseline" and throttle_comparison):
                    assert all(observed == 1 for _, observed, _ in serial)
                if throttle_comparison and mode == "candidate":
                    assert any(observed == 1 for _, observed, _ in serial)
                    sleep(1.05)
                concurrent, queries = [], []
                # Simultaneous bursts: four scrapes and one correct independent read.
                with ThreadPoolExecutor(max_workers=5) as pool:
                    for _ in range(samples//4):
                        tasks = [pool.submit(scrape) for _ in range(4)]
                        query = pool.submit(read)
                        concurrent.extend(t.result() for t in tasks)
                        queries.append(query.result())
                return {"trial": trial, "mode": mode, "named_graphs": graphs,
                        "wal_segments": proof["wal_segments"],
                        "serial": measure_ms([t for t,_,_ in serial], fixed=True),
                        "concurrent": measure_ms([t for t,_,_ in concurrent], fixed=True),
                        "query": measure_ms(queries, fixed=True),
                        "serial_samples":len(serial),"concurrent_samples":len(concurrent),
                        "query_samples":len(queries),
                        "serial_observed":sum(o==1 for _,o,_ in serial) if mode=="candidate" or throttle_comparison else None,
                        "concurrent_observed":sum(o==1 for _,o,_ in concurrent) if mode=="candidate" or throttle_comparison else None,
                        "serial_throttled":sum(t==1 for _,_,t in serial) if throttle_comparison and mode=="candidate" else None,
                        "concurrent_throttled":sum(t==1 for _,_,t in concurrent) if throttle_comparison and mode=="candidate" else None}
            finally:
                child.terminate()
                child.wait(timeout=10)

    for trial in range(repeats):
        modes = (("baseline", base_package), ("candidate", candidate_package))
        if trial%2:
            modes = tuple(reversed(modes))
        for mode, package in modes:
            row=arm(mode,package,trial)
            assert hashes(db)==before, "read-only metrics workload mutated catalog"
            print(json.dumps(row), flush=True)


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary",type=Path)
    p.add_argument("baseline_package",type=Path)
    p.add_argument("candidate_package",type=Path)
    p.add_argument("--graphs",type=int,default=64)
    p.add_argument("--samples",type=int,default=400)
    p.add_argument("--repeats",type=int,default=2)
    p.add_argument("--throttle-comparison", action="store_true",
                   help="baseline already has managed probes; candidate rate limits them")
    a=p.parse_args()
    if not (1<=a.graphs<=128 and 100<=a.samples<=1000 and a.samples%4==0 and 1<=a.repeats<=3):
        p.error("bounded graph/read fixture only")
    with tempfile.TemporaryDirectory(prefix="tb-managed-metrics-") as tmp:
        run(a.binary.resolve(),a.baseline_package.resolve(),a.candidate_package.resolve(),
            Path(tmp),a.graphs,a.samples,a.repeats,a.throttle_comparison)
