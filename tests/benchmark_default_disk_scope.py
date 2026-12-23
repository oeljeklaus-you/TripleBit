"""Paired managed HTTP reads on the same committed synthetic disk dataset."""
import argparse
import hashlib
import http.client
import json
import math
import subprocess
import tempfile
import time
from contextlib import ExitStack
from pathlib import Path
from urllib.parse import urlsplit

from http_service import serving


QUERIES = {
    "point": ("SELECT ?v { <urn:start> <urn:p> ?v }", b"?v\n<urn:point>\n"),
    "three_hop": ("""SELECT ?v { <urn:start> <urn:next> ?a .
        ?a <urn:next> ?b . ?b <urn:next> ?v }""", b"?v\n<urn:end>\n"),
}
FILTERED = {
    "exact_filter": ("""SELECT ?tag { ?s <urn:link> ?target .
        ?s <urn:tag> ?tag . FILTER(sameTerm(?target, <urn:match>)) }""",
        b"?tag\n<urn:duplicate>\n<urn:duplicate>\n"),
}



def integer(n):
    return f'"{n}"^^<http://www.w3.org/2001/XMLSchema#integer>'


COUNTS = {
    "count_all": ("SELECT (COUNT(*) AS ?n) { ?s <urn:tag> ?tag }",
        f"?n\n{integer(3)}\n".encode("ascii")),
    "count_distinct": ("SELECT (COUNT(DISTINCT ?tag) AS ?n) { ?s <urn:tag> ?tag }",
        f"?n\n{integer(2)}\n".encode("ascii")),
    "joined_grouped_count": (
        "SELECT ?tag (COUNT(DISTINCT ?s) AS ?n) { ?s <urn:link> ?target . ?s <urn:tag> ?tag } "
        "GROUP BY ?tag ORDER BY DESC(?n) ?tag LIMIT 2",
        f"?tag\t?n\n<urn:duplicate>\t{integer(2)}\n<urn:ignored>\t{integer(1)}\n".encode("ascii")),
}


def percentiles(samples):
    values = sorted(samples)
    return {f"p{p}_ms": round(values[math.ceil(p * len(values) / 100) - 1] / 1e6, 4)
            for p in (50, 95, 99)}


def query(connection, text, expected):
    start = time.perf_counter_ns()
    connection.request("POST", "/v1/sparql", text.encode(), {
        "Content-Type": "application/sparql-query", "Accept": "text/tab-separated-values"})
    response = connection.getresponse()
    body = response.read()
    assert (response.status, body) == (200, expected), (response.status, body)
    return time.perf_counter_ns() - start


def measure(binary, db, named_graphs, iterations, exact_filter=False, reverse=False, counts=False):
    def cli(*args, input=None):
        subprocess.run([binary, *args], input=input, check=True, stdout=subprocess.DEVNULL)

    cli("dataset-create", db)
    data = """<urn:start> <urn:p> <urn:point> .
        <urn:start> <urn:next> <urn:a> . <urn:a> <urn:next> <urn:b> .
        <urn:b> <urn:next> <urn:end> ."""
    queries = COUNTS if counts else FILTERED if exact_filter else QUERIES
    if exact_filter or counts:
        data += """<urn:a> <urn:link> <urn:match>; <urn:tag> <urn:duplicate> .
            <urn:b> <urn:link> <urn:match>; <urn:tag> <urn:duplicate> .
            <urn:c> <urn:link> <urn:other>; <urn:tag> <urn:ignored> ."""
    data += "".join(f"GRAPH <urn:benchmark:noise:{i}> {{ <urn:noise:{i}> <urn:p> <urn:other> }}"
                    for i in range(named_graphs))
    cli("dataset-update", db, "-", input=("INSERT DATA {" + data + "}").encode())
    head = (db / "HEAD").read_bytes()
    modes = ("scoped", "standard") if reverse else ("standard", "scoped")
    results = {mode: {key: [] for key in queries} for mode in modes}
    with ExitStack() as resources:
        connections = {}
        for mode in results:
            url = urlsplit(resources.enter_context(serving(
                binary, db, False, dataset=True, dataset_disk_reads=True, workers=1,
                dataset_scope_default_reads=mode == "scoped")))
            connection = http.client.HTTPConnection(url.hostname, url.port, timeout=10)
            resources.callback(connection.close)
            connections[mode] = connection
        for connection in connections.values():
            for _ in range(20):
                for text, expected in queries.values():
                    query(connection, text, expected)
        # Alternate the order of each request pair to reduce warmup/host drift.
        for i in range(iterations):
            pair = modes[::-1] if i % 2 else modes
            for key, (text, expected) in queries.items():
                for mode in pair:
                    results[mode][key].append(query(connections[mode], text, expected))
    assert head == (db / "HEAD").read_bytes(), "READ benchmark changed the catalog"
    return {
        "named_graphs": named_graphs, "requests_per_mode_and_shape": iterations,
        "first_mode": modes[0], "dataset_head_sha256": hashlib.sha256(head).hexdigest(),
        **({"samples_ns": results} if exact_filter else {}),
        "binary_sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
        "latencies": {mode: {shape: percentiles(values) for shape, values in shapes.items()}
                      for mode, shapes in results.items()},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--named-graphs", type=int, default=128)
    parser.add_argument("--iterations", type=int, default=150)
    profile = parser.add_mutually_exclusive_group()
    profile.add_argument("--exact-filter", action="store_true", help="measure a single eligible sameTerm filter")
    profile.add_argument("--counts", action="store_true", help="measure eligible filter-free COUNT and grouped COUNT")
    parser.add_argument("--reverse", action="store_true", help="start paired reads with the scoped worker")
    args = parser.parse_args()
    if not 0 <= args.named_graphs <= 512 or not 1 <= args.iterations <= 1000:
        parser.error("expected 0..512 unrelated graphs and 1..1000 iterations")
    with tempfile.TemporaryDirectory() as temp:
        print(json.dumps(measure(args.binary.resolve(), Path(temp) / "dataset",
                                 args.named_graphs, args.iterations, args.exact_filter, args.reverse, args.counts),
                         sort_keys=True))
