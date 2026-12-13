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


def measure(binary, db, named_graphs, iterations):
    def cli(*args, input=None):
        subprocess.run([binary, *args], input=input, check=True, stdout=subprocess.DEVNULL)

    cli("dataset-create", db)
    data = """<urn:start> <urn:p> <urn:point> .
        <urn:start> <urn:next> <urn:a> . <urn:a> <urn:next> <urn:b> .
        <urn:b> <urn:next> <urn:end> ."""
    data += "".join(f"GRAPH <urn:benchmark:noise:{i}> {{ <urn:noise:{i}> <urn:p> <urn:other> }}"
                    for i in range(named_graphs))
    cli("dataset-update", db, "-", input=("INSERT DATA {" + data + "}").encode())
    head = (db / "HEAD").read_bytes()
    results = {mode: {key: [] for key in QUERIES} for mode in ("standard", "scoped")}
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
                for text, expected in QUERIES.values():
                    query(connection, text, expected)
        # Alternate the order of each request pair to reduce warmup/host drift.
        for i in range(iterations):
            modes = ("scoped", "standard") if i % 2 else ("standard", "scoped")
            for key, (text, expected) in QUERIES.items():
                for mode in modes:
                    results[mode][key].append(query(connections[mode], text, expected))
    assert head == (db / "HEAD").read_bytes(), "READ benchmark changed the catalog"
    return {
        "named_graphs": named_graphs, "requests_per_mode_and_shape": iterations,
        "dataset_head_sha256": hashlib.sha256(head).hexdigest(),
        "latencies": {mode: {shape: percentiles(values) for shape, values in shapes.items()}
                      for mode, shapes in results.items()},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--named-graphs", type=int, default=128)
    parser.add_argument("--iterations", type=int, default=150)
    args = parser.parse_args()
    if not 0 <= args.named_graphs <= 512 or not 1 <= args.iterations <= 1000:
        parser.error("expected 0..512 unrelated graphs and 1..1000 iterations")
    with tempfile.TemporaryDirectory() as temp:
        print(json.dumps(measure(args.binary.resolve(), Path(temp) / "dataset",
                                 args.named_graphs, args.iterations), sort_keys=True))
