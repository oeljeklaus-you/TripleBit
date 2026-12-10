"""Compare explicitly scoped HTTP reads on the same synthetic managed dataset.

The current Python service is shared by both arms. Pass two CLI binaries.
This measures serial warm loopback latency, including graph acquisition and WAL.
Exploration spawns the CLI per request; SPARQL uses a warm worker.
"""
import argparse
import json
import math
from pathlib import Path
from statistics import median
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from http_service import serving

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))


def fixture(binary, dataset):
    graphs = [f"urn:other:{i}" for i in range(64)] + ["urn:target"]
    subprocess.run([binary, "dataset-create", dataset], check=True, stdout=subprocess.DEVNULL)
    subprocess.run([binary, "dataset-update", dataset, "-"], check=True, stdout=subprocess.DEVNULL,
                   input=";\n".join(f"CREATE GRAPH <{g}>" for g in graphs).encode())
    triples = [
        f"GRAPH <{graph}> {{ " + " ".join(f"<urn:s{i}> <urn:p> <urn:o{i}> ." for i in range(128)) + " }"
        for graph in graphs[:-1]
    ]
    triples += ["GRAPH <urn:target> { <urn:start> <urn:p> <urn:goal> . }"]
    subprocess.run([binary, "dataset-update", dataset, "-"], check=True, stdout=subprocess.DEVNULL,
                   input=("INSERT DATA {\n" + "\n".join(triples) + "\n}").encode())
    assert len(list(dataset.glob("delta-*.txn"))) == len(graphs)
    return len(graphs) + 1


def fetch(base, query, mode):
    if mode == "exploration":
        req = base + "/v1/neighbors?" + urlencode(query)
    else:
        req = Request(base + "/v1/sparql?" + urlencode(query),
                      data=b"SELECT ?o { <urn:start> <urn:p> ?o }",
                      headers={"Content-Type": "application/sparql-query",
                               "Accept": "application/sparql-results+json"})
    with urlopen(req, timeout=15) as result:
        return json.load(result)


def compare(original, candidate, rounds, count, mode):
    with tempfile.TemporaryDirectory() as temp:
        dataset = Path(temp) / "db"
        names = fixture(original, dataset)
        head = (dataset / "HEAD").read_bytes()
        config = {"dataset": True, "workers": 1, "dataset_disk_reads": mode == "sparql-disk"}
        with (patch("triplebit_http.server.Handler.log_message"),
              serving(original, dataset, False, **config) as before,
              serving(candidate, dataset, False, **config) as after):
            query = ({"graph": "urn:target", "node": "urn:start"} if mode == "exploration"
                     else {"default-graph-uri": "urn:target"})
            wanted = fetch(before, query, mode)
            if mode == "exploration":
                assert len(wanted["edges"]) == 1 and wanted["edges"][0]["neighbor"] == "<urn:goal>"
                query["version"] = wanted["version"]
                all_graphs = {"scope": "all", "node": "urn:start", "version": wanted["version"]}
                assert fetch(before, all_graphs, mode) == fetch(after, all_graphs, mode)
            else:
                assert wanted["results"]["bindings"] == [{"o": {"type": "uri", "value": "urn:goal"}}]
                assert fetch(before, {}, mode) == fetch(after, {}, mode)
            for server in (before, after):
                for _ in range(4):
                    assert fetch(server, query, mode) == wanted
            for run in range(rounds):
                sample = {"before": [], "after": []}
                pair = (("before", before), ("after", after))
                for i in range(count):
                    for label, server in pair if (run + i) % 2 == 0 else reversed(pair):
                        start = time.perf_counter_ns()
                        actual = fetch(server, query, mode)
                        sample[label].append((time.perf_counter_ns() - start) / 1e6)
                        assert actual == wanted

                def stats(values):
                    return {"p50_ms": round(median(values), 3),
                            "p95_ms": round(sorted(values)[math.ceil(0.95 * len(values)) - 1], 3)}

                print(json.dumps({"mode": mode, "round": run + 1, "samples_per_arm": count, "graphs": names,
                                  "wal_segments": names - 1, "exact_result_parity": True,
                                  **{k: stats(v) for k, v in sample.items()}}))
        assert (dataset / "HEAD").read_bytes() == head


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--mode", choices=("exploration", "sparql-eager", "sparql-disk"), default="exploration")
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--count", type=int, default=40)
    args = parser.parse_args()
    if args.rounds < 1 or args.count < 20:
        parser.error("require at least one round and 20 samples per arm")
    compare(str(args.before.resolve()), str(args.after.resolve()), args.rounds, args.count, args.mode)
