"""Measure exact-set named-graph shortest paths through real loopback HTTP."""

import argparse
from contextlib import contextmanager
import json
import math
import os
from pathlib import Path
import platform
import selectors
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory, TemporaryFile
import time
from urllib.parse import urlencode
from urllib.request import ProxyHandler, build_opener

ROOT = Path(__file__).resolve().parents[2]
GRAPH = "urn:m3-bench:graph"
DEPENDS, OWNER = "urn:m3-bench:depends", "urn:m3-bench:owner"
START, GOAL = "urn:m3-bench:start", "urn:m3-bench:goal"
CASES = {
    "mixed": (START, GOAL, [OWNER, DEPENDS], 512, "found"),
    "disconnected": ("urn:dead:0", GOAL, [DEPENDS, OWNER], 512, "unreachable"),
    "edge_cap": ("urn:bulk:0", GOAL, [DEPENDS, OWNER], 512, "edge_limit"),
    "subset": (START, GOAL, [DEPENDS], 512, "unreachable"),
}
POLL_SECONDS = 0.025
HTTP = build_opener(ProxyHandler({}))


def prepare(cli, dataset, shape, size):
    def edge(source, predicate, target):
        return f"<{source}> <{predicate}> <{target}> .\n"

    middle = "urn:m3-bench:library"
    statements = [f"INSERT DATA {{ GRAPH <{GRAPH}> {{\n",
                  edge(START, DEPENDS, middle), edge(middle, OWNER, GOAL)]
    for prefix, count in (("dead", 62), ("bulk", size - 64)):
        for n in range(1, count + 1):
            parent = 0 if shape == "hub" and prefix == "bulk" else (n - 1) // 2
            predicate = DEPENDS if n % 2 else OWNER
            statements.append(edge(f"urn:{prefix}:{parent}", predicate, f"urn:{prefix}:{n}"))
    # A tempting shorter route in a different graph must not appear in the
    # reported answers (or in the selected graph's edge count).
    statements += ["} GRAPH <urn:m3-bench:shadow> {\n", edge(START, DEPENDS, GOAL), "}}\n"]
    subprocess.run([cli, "dataset-create", dataset], check=True, capture_output=True)
    subprocess.run([cli, "dataset-update", dataset, "-"], input="".join(statements).encode(),
                   check=True, capture_output=True)
    subprocess.run([cli, "dataset-checkpoint", dataset], check=True, capture_output=True)


@contextmanager
def service(cli, dataset, worker, budget):
    command = [sys.executable, "-u", "-m", "triplebit_http.server", str(dataset),
               "--binary", str(cli), "--dataset", "--port", "0"]
    if worker is not None:
        command += ["--memory-explorer", str(worker), "--memory-explorer-graph", GRAPH,
                    "--memory-explorer-mib", str(budget),
                    "--memory-explorer-predicate", DEPENDS,
                    "--memory-explorer-predicate", OWNER]
    env = {**os.environ, "PYTHONPATH": str(ROOT / "python")}
    launched = time.perf_counter_ns()
    with (TemporaryFile() as log,
          subprocess.Popen(command, env=env, stdout=subprocess.PIPE, stderr=log, text=True) as server):
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(server.stdout, selectors.EVENT_READ)
                if not selector.select(30):
                    raise TimeoutError("HTTP listener did not start within 30 seconds")
            url = server.stdout.readline().strip()
            if not url.startswith("http://127.0.0.1:"):
                raise RuntimeError(f"Expected a loopback listener, got {url!r}")
            yield url, server.pid, launched
        except Exception:
            log.seek(max(0, log.tell() - 4096))
            print(log.read().decode(errors="replace"), file=sys.stderr)
            raise
        finally:
            if server.poll() is None:
                server.send_signal(signal.SIGINT)
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill()


def http_path(base, name, version=None):
    source, target, predicates, cap, status = CASES[name]
    params = dict(graph=GRAPH, source=source, target=target, predicate=predicates,
                  max_edges=cap, max_hops=32, direction="out")
    if version is not None:
        params["version"] = version
    url = base + "/v1/shortest-path?" + urlencode(params, doseq=True)
    started = time.perf_counter_ns()
    with HTTP.open(url, timeout=30) as response:
        route = response.headers.get("X-TripleBit-Exploration-Backend")
        payload = json.load(response)
    ended = time.perf_counter_ns()
    if route not in ("disk", "memory") or payload["status"] != status:
        raise AssertionError((name, route, payload))
    return route, payload, (ended - started) / 1e6, ended


def check(name, actual, expected):
    # Whole payload identity includes the version token, examined edges and
    # the ordered RDF edge terms, not just whether a path was found.
    if actual != expected:
        raise AssertionError((name, actual, expected))


def helper_rss_kib(pid, executable):
    values = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdecimal():
            continue
        try:
            status = dict(line.split(":", 1) for line in (entry / "status").read_text().splitlines())
            if status["PPid"].strip() != str(pid):
                continue
            argv0 = (entry / "cmdline").read_bytes().split(b"\0", 1)[0]
            if argv0 == os.fsencode(executable):
                values.append(int(status["VmRSS"].split()[0]))
        except (FileNotFoundError, ProcessLookupError, PermissionError):
            continue
    if len(values) != 1 or values[0] <= 0:
        raise RuntimeError(f"Expected one ready local helper RSS sample, got {values}")
    return values[0]


def statistics(samples):
    if not samples:
        return None
    ordered = sorted(samples)
    return {f"p{p}_ms": round(ordered[math.ceil(len(ordered) * p / 100) - 1], 3)
            for p in (50, 95, 99)}


def run(cli, dataset, worker, budget, samples, expected):
    with service(cli, dataset, worker, budget) as (url, pid, launched):
        route, payload, elapsed, ended = http_path(url, "mixed")
        if "mixed" not in expected:
            if route != "disk" or [(edge["predicate"], edge["neighbor"], edge["graph"])
                                   for edge in payload["edges"]] != [
                                       (f"<{DEPENDS}>", "<urn:m3-bench:library>", f"<{GRAPH}>"),
                                       (f"<{OWNER}>", f"<{GOAL}>", f"<{GRAPH}>")]:
                raise AssertionError(payload)
            expected["mixed"] = payload
        check("first mixed", payload, expected["mixed"])
        first = dict(route=route, request_ms=round(elapsed, 3),
                     start_to_response_ms=round((ended - launched) / 1e6, 3))
        version = payload["version"]
        readiness, rss, pre_ready_disk = None, None, 0
        if worker is not None:
            while route != "memory":
                if (ended - launched) / 1e9 >= 45:
                    raise TimeoutError("No resident response within the readiness window")
                pre_ready_disk += 1
                time.sleep(POLL_SECONDS)
                route, payload, _, ended = http_path(url, "mixed", version)
                check("readiness", payload, expected["mixed"])
            readiness = round((ended - launched) / 1e6, 3)
            rss = helper_rss_kib(pid, worker)
        elif route != "disk":
            raise AssertionError(f"Disk-only server reported {route}")

        for name in CASES:
            route, payload, _, _ = http_path(url, name, version)
            if name not in expected:
                if route != "disk":
                    raise AssertionError("Reference must be collected on disk")
                expected[name] = payload
            check(name, payload, expected[name])
        if expected["disconnected"]["examined_edges"] != 62 or expected["edge_cap"]["examined_edges"] != 512:
            raise AssertionError("Unexpected edge counts in the disconnected or capped fixture")

        readings = {name: {"disk": [], "memory": []} for name in CASES}
        for _ in range(samples):
            for name in CASES:
                route, payload, elapsed, _ = http_path(url, name, version)
                check(name, payload, expected[name])
                if route != "disk" and (worker is None or name == "subset"):
                    raise AssertionError((name, route))
                readings[name][route].append(round(elapsed, 3))
        if worker is not None:
            if any(not readings[name]["memory"] for name in CASES if name != "subset"):
                raise AssertionError("An eligible steady-state case never used the resident route")
        return dict(mode="resident" if worker else "disk", version=version, first=first,
                    start_to_first_memory_ms=readiness, pre_ready_disk_count=pre_ready_disk,
                    ready_helper_rss_kib=rss,
                    cases={name: dict(examined=expected[name]["examined_edges"],
                                      status=expected[name]["status"],
                                      memory_percent=round(100 * len(by_route["memory"]) / samples, 2),
                                      percentiles={k: statistics(v) for k, v in by_route.items()},
                                      samples_ms=by_route) for name, by_route in readings.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cli", type=lambda p: Path(p).resolve(strict=True))
    parser.add_argument("worker", type=lambda p: Path(p).resolve(strict=True))
    parser.add_argument("--edges", type=int, default=64_000, help="selected graph size per shape")
    parser.add_argument("--samples", type=int, default=128, help="serial requests per case per process")
    parser.add_argument("--budget-mib", type=int, default=16, help="worker index-array budget")
    args = parser.parse_args()
    if not Path("/proc/self/task").is_dir() or args.edges < 600 or args.samples < 1 or args.budget_mib < 1:
        parser.error("requires Linux /proc, at least 600 edges, and positive samples and budget")
    cpuinfo = Path("/proc/cpuinfo").read_text().splitlines()
    cpu = next((line.split(":", 1)[1].strip() for line in cpuinfo if line.startswith("model name")), None)
    print(json.dumps(dict(platform=platform.platform(), cpu=cpu, python=platform.python_version(),
                          visible_cpus=len(os.sched_getaffinity(0)), edges_per_selected_graph=args.edges,
                          samples_per_case=args.samples, budget_mib=args.budget_mib,
                          readiness_poll_ms=POLL_SECONDS * 1000)), flush=True)
    with TemporaryDirectory(prefix="triplebit-shapes-") as directory:
        for shape in ("binary_tree", "hub"):
            dataset = Path(directory) / shape
            prepare(args.cli, dataset, shape, args.edges)
            expected = {}
            for n, worker in enumerate((None, args.worker, args.worker, None), 1):
                result = run(args.cli, dataset, worker, args.budget_mib, args.samples, expected)
                print(json.dumps(dict(shape=shape, run=n, **result), separators=(",", ":")), flush=True)


if __name__ == "__main__":
    main()
