#!/usr/bin/env python3
"""Compare the same read query with two native binaries and a Jena oracle."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import ProxyHandler, build_opener

from benchmark_reference_reads import CASES as REFERENCE_CASES, NS, data_file
from bsbm_reads import COUNT_QUERY, checked_count, fetch, result
from lubm_scale import digest, run
from s3_http_reads import percentiles, server

# Same fixture and exact oracle as the mandatory JOIN benchmark, but exercise
# a repeatedly bound OPTIONAL subject with both matched and absent tags.
CASES = {**REFERENCE_CASES, "optional_bound": (
    "SELECT ?s ?tag WHERE { VALUES ?cat { <" + NS + "group:0> <" + NS + "group:1> } "
    "?s <" + NS + "category> ?cat . OPTIONAL { ?s <" + NS + "tag> ?tag } }"
)}


def fixture(path, items, repeated):
    if not repeated:
        return data_file(path, items)
    # Identical graph shape, but each category has 16 repeatedly used
    # integer objects separated by 100. The seed's strict range admits
    # exactly its own value, not the neighbouring boundary value.
    triples = 0
    with path.open("w", encoding="ascii") as out:
        for i in range(items):
            subject = f"<{NS}item:{i}>"
            rows = {
                "value": f'"{((i // 64) % 16) * 100}"^^<http://www.w3.org/2001/XMLSchema#integer>',
                "name": f'"item {i}"',
                "category": f"<{NS}group:{i % 64}>",
                "peer": f"<{NS}item:{(i + 1) % items}>",
            }
            if i % 2 == 0:
                rows["tag"] = f"<{NS}tag:{i % 13}>"
            for key, value in rows.items():
                out.write(f"{subject} <{NS}{key}> {value} .\n")
                triples += 1
    return triples


def compare(work, baseline, candidate, jena, items, samples, repeated, case="numeric_join"):
    source = work / "data.nt"
    expected_count = fixture(source, items, repeated)
    initial_hash = digest(source)
    snapshot = work / "snapshot.tb"
    tdb = work / "tdb"
    run(baseline, "build", source, snapshot)
    run(jena / "tdb2.tdbloader", "--loc", tdb, source)

    def oracle(query, name):
        rq = work / (name + ".rq")
        rq.write_text(query, encoding="ascii")
        return json.loads(run(jena / "tdb2.tdbquery", "--loc", tdb, "--query", rq, "--results=JSON"))

    checked_count(oracle(COUNT_QUERY.decode(), "count"), expected_count, "Jena")
    query = CASES[case]
    truth = result(oracle(query, "range"))
    assert truth[1], "empty benchmark result"
    expected_rows = sum(truth[1].values())
    snapshot_hash = digest(snapshot)
    opener = build_opener(ProxyHandler({}))
    binaries = {"baseline": baseline, "candidate": candidate}

    def measure(which):
        timings = []
        with server("triplebit", snapshot, binaries[which], opener) as url:
            checked_count(fetch(opener, url, COUNT_QUERY)[0], expected_count, which)
            for i in range(samples + 1):
                value, ns = fetch(opener, url, query.encode())
                if result(value) != truth:
                    raise AssertionError(f"RDF result bag differs: {which} repeated={repeated}")
                if i:
                    timings.append(ns)
        return timings

    pairs = []
    for order in [("baseline", "candidate"), ("candidate", "baseline")]:
        timings = {name: measure(name) for name in order}
        pairs.append({"order": order, "latency_ns": timings,
                      "percentiles_ns": {name: percentiles(v) for name, v in timings.items()}})
    assert digest(source) == initial_hash and digest(snapshot) == snapshot_hash
    return {"fixture": "repeated-16" if repeated else "distributed-997", "items": items,
            "triples": expected_count, "expected_rows": expected_rows,
            "input_sha256": initial_hash, "snapshot_sha256": snapshot_hash,
            "case": case, "query": query, "samples": samples, "pairs": pairs,
            "binary_sha256": {name: digest(exe) for name, exe in binaries.items()}}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline", type=Path)
    p.add_argument("candidate", type=Path)
    p.add_argument("jena_bin", type=Path)
    p.add_argument("--items", type=int, default=65536)
    p.add_argument("--samples", type=int, default=100)
    p.add_argument("--fixture", choices=("both", "repeated-16", "distributed-997"), default="both")
    p.add_argument("--case", choices=tuple(CASES), default="numeric_join")
    a = p.parse_args()
    if not (1024 <= a.items <= 222222 and 1 <= a.samples <= 100):
        p.error("bounded synthetic fixture only")
    baseline, candidate, jena = (v.resolve() for v in (a.baseline, a.candidate, a.jena_bin))
    if "5.4.0" not in run(jena / "riot", "--version"):
        raise ValueError("unexpected reference version")
    for repeated in (True, False):
        if a.fixture not in ("both", "repeated-16" if repeated else "distributed-997"):
            continue
        with TemporaryDirectory(prefix="triplebit-range-guard-cache-") as tmp:
            report = compare(Path(tmp), baseline, candidate, jena, a.items, a.samples, repeated, a.case)
        print(json.dumps(report, sort_keys=True), flush=True)
