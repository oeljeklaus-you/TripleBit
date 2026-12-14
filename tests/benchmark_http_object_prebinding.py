#!/usr/bin/env python3
"""Measure exact-IRI object prebinding via serial loopback HTTP, without writes."""
import argparse
from collections import Counter
from contextlib import ExitStack
from hashlib import sha256
from http.client import HTTPConnection
import json
import math
from pathlib import Path
import platform
import re
import subprocess
from statistics import median
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from urllib.parse import urlencode, urlsplit

from benchmark_object_prebinding import fixture, rdf_bag
from benchmark_predicate_binding import checked, scan_stats
from http_service import serving


MEDIA = "application/sparql-results+json"
MEMORY_MIB = 1
WARMUP = 4


def http(connection, method, target, body=None, headers=None):
    start = perf_counter_ns()
    connection.request(method, target, body, headers or {})
    reply = connection.getresponse()
    data = reply.read()
    elapsed = perf_counter_ns() - start
    if reply.status != 200:
        raise RuntimeError(f"{method} {target.split('?')[0]} returned HTTP {reply.status}: {data[:350]!r}")
    return elapsed, reply.getheader("Content-Type", "").split(";", 1)[0], data


def query(connection, verb, statement):
    text = statement.encode()
    if verb == "GET":
        uri = "/v1/sparql?" + urlencode({"query": statement})
        duration, media, data = http(connection, verb, uri, headers={"Accept": MEDIA})
    else:
        duration, media, data = http(connection, verb, "/v1/sparql", text,
                                     {"Accept": MEDIA, "Content-Type": "application/sparql-query"})
    assert media == MEDIA, media
    return duration, data


def metrics(connection):
    _, _, data = http(connection, "GET", "/v1/metrics")
    values = dict(line.rsplit(" ", 1) for line in data.decode("ascii").splitlines()
                  if line and not line.startswith("#"))
    return {f"{stage}_{suffix}": float(values[
        f'triplebit_protocol_worker_{stage}_seconds_{suffix}{{operation="read"}}'])
            for stage in ("duration", "queue") for suffix in ("count", "sum")}


def summary(times):
    ordered = sorted(times)
    def percentile(p):
        return ordered[math.ceil(p * len(ordered)) - 1]
    return dict(p50_ns=median(ordered), p95_ns=percentile(0.95), p99_ns=percentile(0.99))


def benchmark_case(connections, statement, expected, pairs, reverse, verb, select):
    samples = {role: [] for role in connections}
    stages = {}
    order = ("after", "before") if reverse else ("before", "after")
    for i in range(pairs + WARMUP):
        if i == WARMUP:
            baseline = {role: metrics(conn) for role, conn in connections.items()}
        pair = order if i % 2 == 0 else order[::-1]
        for role in pair:
            duration, body = query(connections[role], verb, statement)
            actual = rdf_bag(body) if select else json.loads(body)["boolean"]
            assert type(actual) is type(expected) and actual == expected, (verb, role, actual)
            if i >= WARMUP:
                samples[role].append(duration)
    for role, connection in connections.items():
        after = metrics(connection)
        delta = {key: after[key] - baseline[role][key] for key in after}
        assert delta["duration_count"] == delta["queue_count"] == pairs, delta
        stages[role] = delta
    return dict(samples_ns=samples, stats={role: summary(times) for role, times in samples.items()},
                worker_metric_delta=stages)


def query_forms(role):
    group = ("{ ?s <urn:group> <urn:chosen> . ?s <urn:tag> ?tag . ?s <urn:link> ?target . "
             f"FILTER(sameTerm(?target, <urn:{role}>)) }}\n")
    return "SELECT ?tag ?target WHERE " + group, "ASK WHERE " + group


def connection(stack, cli, db):
    url = stack.enter_context(serving(cli, db, False, dataset=True, dataset_disk_reads=True,
                                      workers=1, queue_size=1, timeout_ms=15000))
    endpoint = urlsplit(url)
    assert endpoint.hostname == "127.0.0.1" and endpoint.port is not None
    conn = HTTPConnection(endpoint.hostname, endpoint.port, timeout=20)
    stack.callback(conn.close)
    return conn


def run(args, root):
    source, db, tdb = (root / name for name in ("fixture.nt", "managed", "jena"))
    expected, triples = fixture(source, args.subjects)
    before = args.before
    checked(before, "dataset-create", db)
    checked(before, "dataset-update", db, "-", data=b"INSERT DATA {\n" + source.read_bytes() + b"}\n")
    checked(before, "dataset-checkpoint", db, "--memory-mib", "8")
    checked(args.jena_bin / "tdb2.tdbloader", "--loc", tdb, source)
    receipt = checked(before, "dataset-verify", db, "--with-version")
    paths = ("rare", "hot", "missing")
    expected["missing"] = Counter()
    for role in paths:
        select, ask = query_forms(role)
        for operation, statement in (("select", select), ("ask", ask)):
            q = root / f"{role}.{operation}.rq"
            q.write_text(statement, encoding="utf-8")
            oracle = checked(args.jena_bin / "tdb2.tdbquery", "--loc", tdb, "--query", q, "--results=JSON")
            if operation == "select":
                assert rdf_bag(oracle) == expected[role], role
            else:
                assert json.loads(oracle)["boolean"] is bool(expected[role]), role
    order = ("after", "before") if args.reverse else ("before", "after")
    native_profiles = {}
    for role in ("rare", "hot"):
        want = Counter({f"<{tag}>\t<{target}>": n for (tag, target), n in expected[role].items()})
        native_profiles[role] = {}
        for name in order:
            out = subprocess.run([getattr(args, name), "dataset-profile", db, root / f"{role}.select.rq",
                                  "--graph-memory-mib", str(MEMORY_MIB), "--timeout-ms", "15000"],
                                 text=True, capture_output=True, check=True, timeout=25)
            assert Counter(out.stdout.splitlines()) == want, (role, name)
            marker = re.search(r"\bfilter_index_bindings=(\d+)\b", out.stderr)
            assert marker and int(marker[1]) == (name == "after"), (role, name, out.stderr)
            native_profiles[role][name] = dict(filter_index_bindings=int(marker[1]), **scan_stats(out.stderr))
    cases = {}
    with ExitStack() as stack:
        connections = {role: connection(stack, getattr(args, role), db) for role in order}
        # Rotate both workload order and the first binary; every observed response is checked.
        sizes = ("hot", "rare") if args.reverse else ("rare", "hot")
        for role in sizes:
            select, ask = query_forms(role)
            cases[role] = {"rows": sum(expected[role].values()),
                           "get_select": benchmark_case(connections, select, expected[role], args.pairs,
                                                        args.reverse, "GET", True),
                           "post_ask": benchmark_case(connections, ask, bool(expected[role]), args.pairs,
                                                      args.reverse, "POST", False)}
        for conn in connections.values():
            select, ask = query_forms("missing")
            assert rdf_bag(query(conn, "GET", select)[1]) == expected["missing"]
            assert json.loads(query(conn, "POST", ask)[1])["boolean"] is False
    if args.current:
        with ExitStack() as stack:
            conn = connection(stack, args.current, db)
            for role in paths:
                select, ask = query_forms(role)
                assert rdf_bag(query(conn, "GET", select)[1]) == expected[role]
                assert json.loads(query(conn, "POST", ask)[1])["boolean"] is bool(expected[role])
    for cli in (args.before, args.after, args.current):
        if cli:
            assert checked(cli, "dataset-verify", db, "--with-version") == receipt
    return dict(subjects=args.subjects, triples=triples, checkpoint_unchanged=True, current_smoke=bool(args.current),
                fixture_sha256=sha256(source.read_bytes()).hexdigest(), native_profiles=native_profiles, cases=cases)


def main():
    if not __debug__:
        raise SystemExit("Run with Python assertions enabled")
    p = argparse.ArgumentParser(description=__doc__)
    for role in ("before", "after"):
        p.add_argument(role, type=Path)
    p.add_argument("--current", type=Path)
    p.add_argument("--jena-bin", type=Path, required=True)
    p.add_argument("--work-dir", type=Path, default=Path.cwd())
    p.add_argument("--subjects", type=int, default=8192)
    p.add_argument("--pairs", type=int, default=30)
    p.add_argument("--reverse", action="store_true")
    args = p.parse_args()
    if not 512 <= args.subjects <= 16384 or not 1 <= args.pairs <= 100:
        p.error("use 512–16384 subjects and 1–100 measured pairs")
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "python"))
    with TemporaryDirectory(dir=args.work_dir, prefix="triplebit-http-object-prebinding-") as temp:
        result = run(args, Path(temp))
    print(json.dumps(dict(platform=platform.platform(), memory_mib=MEMORY_MIB, workers=1,
                          warmup_pairs=WARMUP, measured_pairs=args.pairs, reverse=args.reverse,
                          binaries={k: sha256(getattr(args, k).read_bytes()).hexdigest()
                                    for k in ("before", "after", "current") if getattr(args, k)},
                          **result), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
