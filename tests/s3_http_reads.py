"""Measure fresh-server and warm SPARQL reads on the S3 citation datasets."""
import argparse
from collections import Counter
from contextlib import contextmanager
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from urllib.error import URLError
from urllib.request import ProxyHandler, Request, build_opener

from s3_imports import verified_manifest
from s3_reads import SESSIONS, WARM_READS, advise_cold, percentiles

ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def server(engine, database, executable, opener, *, writable=False, compact=False):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    env = dict(os.environ)
    if engine == "triplebit":
        env["PYTHONPATH"] = str(ROOT / "python")
        cmd = [sys.executable, "-m", "triplebit_http.server", database, "--binary", executable,
               "--workers", "1", "--memory-mib", "64", "--port", str(port)]
        if writable:
            cmd.append("--allow-update")
        ready, query = "/v1/metrics", "/v1/sparql"
    elif engine == "jena":
        cmd = ["java", "-jar", executable, "--localhost", "--ping", "--tdb2", f"--loc={database}",
               f"--port={port}", "/patents"]
        if writable:
            cmd.insert(-1, "--update")
        if compact:
            cmd.insert(-1, "--compact")
        ready, query = "/$/ping", "/patents/query"
    elif engine == "oxigraph":
        cmd = [executable, "serve" if writable else "serve-read-only", "--location", database,
               "--bind", f"127.0.0.1:{port}"]
        ready, query = "/", "/query"
    else:
        raise ValueError(engine)
    with TemporaryDirectory() as tmp, (Path(tmp) / "server.log").open("w+") as log:
        proc = subprocess.Popen(cmd, cwd=tmp, env=env, stdout=log, stderr=subprocess.STDOUT,
                                start_new_session=True)
        try:
            deadline = time.monotonic() + 90
            while proc.poll() is None and time.monotonic() < deadline:
                try:
                    with opener.open(base + ready, timeout=2) as response:
                        response.read()
                    break
                except (URLError, TimeoutError):
                    time.sleep(0.05)
            else:
                log.seek(0)
                raise RuntimeError(f"{engine} failed readiness: {log.read()[-3000:]}")
            yield base + query
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGTERM)
                try:
                    proc.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait()


def sample_http(engine, database, executable, case, repeats=WARM_READS):
    opener = build_opener(ProxyHandler({}))
    advise_cold(database)
    observations = []
    with server(engine, database, executable, opener) as url:
        for _ in range(repeats + 1):
            request = Request(url, data=case["query"].encode(), headers={
                "Content-Type": "application/sparql-query", "Accept": "application/sparql-results+json",
                "Connection": "close"})
            start = time.perf_counter_ns()
            with opener.open(request, timeout=90) as response:
                result = json.load(response)
            elapsed = time.perf_counter_ns() - start
            rows = result["results"]["bindings"]
            if result["head"]["vars"] != ["o"] or any(r["o"]["type"] != "uri" for r in rows):
                raise ValueError(f"{engine} returned the wrong projection")
            bag = Counter(f"<{r['o']['value']}>" for r in rows)
            if bag != case["bag"]:
                raise ValueError(f"{engine} returned a differing HTTP result bag")
            observations.append(elapsed)
    return observations


def benchmark(directory, executables):
    manifest = verified_manifest(directory)
    report = {"scale": manifest["scale"], "nt_sha256": manifest["nt_sha256"], "unit": "ns",
              "transport": "loopback HTTP POST, fresh connection, through JSON decode",
              "cold": "fresh service, database files advised DONTNEED before start",
              "warm": "same service immediately after first read", "engines": {}}
    for (engine, db), exe in zip([("triplebit", "snapshot.tb"), ("jena", "tdb2"),
                                   ("oxigraph", "oxigraph")], executables, strict=True):
        report["engines"][engine] = {}
        for name, case in manifest["cases"].items():
            sessions = [sample_http(engine, directory / db, exe, case) for _ in range(SESSIONS)]
            result = {"cold": percentiles([s[0] for s in sessions]),
                      "warm": percentiles([n for s in sessions for n in s[1:]])}
            report["engines"][engine][name] = {"sessions_ns": sessions, **result}
            print(json.dumps({"scale": manifest["scale"], "engine": engine, "case": name, **result}), flush=True)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("cli", type=Path)
    parser.add_argument("fuseki_jar", type=Path)
    parser.add_argument("oxigraph", type=Path)
    args = parser.parse_args()
    report = benchmark(args.directory.resolve(), [p.resolve() for p in (args.cli, args.fuseki_jar, args.oxigraph)])
    with (args.directory / "http-reads.json").open("x") as output:
        json.dump(report, output, indent=2)
        output.write("\n")
