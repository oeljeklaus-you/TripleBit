#!/usr/bin/env python3
"""Fixed synthetic single-node read comparison, not an official BSBM score."""

import argparse
from contextlib import ExitStack
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import ProxyHandler, build_opener

from bsbm_reads import OX_SHA, COUNT_QUERY, checked_count, fetch, result, require
from lubm_scale import digest, run
from s3_http_reads import percentiles, server

NS = "urn:reference:"
CASES = {
    "point": "SELECT ?value WHERE { <urn:reference:item:42> <urn:reference:value> ?value }",
    "properties": """SELECT ?name ?value ?peer ?tag WHERE {
      <urn:reference:item:42> <urn:reference:name> ?name ;
        <urn:reference:value> ?value ; <urn:reference:peer> ?peer .
      OPTIONAL { <urn:reference:item:42> <urn:reference:tag> ?tag }
    }""",
    "three_hop": """SELECT ?target ?value WHERE {
      <urn:reference:item:42> <urn:reference:peer> ?a .
      ?a <urn:reference:peer> ?b .
      ?b <urn:reference:peer> ?target .
      ?target <urn:reference:value> ?value
    }""",
    "numeric_join": """SELECT ?other ?value WHERE {
      <urn:reference:item:42> <urn:reference:category> ?cat ;
        <urn:reference:value> ?middle .
      ?other <urn:reference:category> ?cat ; <urn:reference:value> ?value .
      FILTER (?other != <urn:reference:item:42> && ?value > (?middle - 100)
          && ?value < (?middle + 100))
    }""",
    "group_count": """SELECT ?category (COUNT(?item) AS ?n) WHERE {
      ?item <urn:reference:category> ?category
    } GROUP BY ?category""",
}


def data_file(path, items):
    triples = 0
    with path.open("w", encoding="ascii") as out:
        for i in range(items):
            subject = f"<{NS}item:{i}>"
            rows = {
                "value": f'"{i % 997}"^^<http://www.w3.org/2001/XMLSchema#integer>',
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


def compare(work, cli, ox, jena, items, samples, interleaved=False):
    source = work / "data.nt"
    expected_count = data_file(source, items)
    initial_hash = digest(source)
    stores = {"triplebit": work / "snapshot.tb", "oxigraph": work / "oxigraph"}
    tdb = work / "tdb"
    run(cli, "build", source, stores["triplebit"])
    run(ox, "load", "--location", stores["oxigraph"], "--file", source)
    run(jena / "tdb2.tdbloader", "--loc", tdb, source)

    def oracle(query, name):
        rq = work / (name + ".rq")
        rq.write_text(query)
        return json.loads(run(jena / "tdb2.tdbquery", "--loc", tdb, "--query", rq,
                              "--results=JSON"))

    checked_count(oracle(COUNT_QUERY.decode(), "count"), expected_count, "Jena")
    truth = {name: result(oracle(query, name)) for name, query in CASES.items()}
    if any(not bag[1] for bag in truth.values()):
        raise AssertionError("reference queries must return nonempty results")
    snapshot_hash = digest(stores["triplebit"])
    opener = build_opener(ProxyHandler({}))

    def measure(engine):
        exe = cli if engine == "triplebit" else ox
        with server(engine, stores[engine], exe, opener) as url:
            checked_count(fetch(opener, url, COUNT_QUERY)[0], expected_count, engine)
            timings = {}
            for name, query in CASES.items():
                times = []
                for i in range(samples + 1):
                    value, ns = fetch(opener, url, query.encode())
                    if result(value) != truth[name]:
                        raise AssertionError(f"{engine} result mismatch: {items}, {name}")
                    if i:
                        times.append(ns)
                timings[name] = times
            return timings

    batches = []
    for order in [("triplebit", "oxigraph"), ("oxigraph", "triplebit")]:
        if interleaved:
            # Both read-only servers stay alive, but every HTTP request is
            # serialized. Reverse startup order and alternate call order
            # per repetition to reduce shared-host temporal drift.
            timings = {engine: {name: [] for name in CASES} for engine in order}
            with ExitStack() as stack:
                urls = {engine: stack.enter_context(server(engine, stores[engine],
                    cli if engine == "triplebit" else ox, opener)) for engine in order}
                for engine in order:
                    checked_count(fetch(opener, urls[engine], COUNT_QUERY)[0], expected_count, engine)
                    for name, query in CASES.items():
                        if result(fetch(opener, urls[engine], query.encode())[0]) != truth[name]:
                            raise AssertionError(f"{engine} warmup mismatch: {items}, {name}")
                for i in range(samples):
                    sequence = order if i % 2 == 0 else tuple(reversed(order))
                    for name, query in CASES.items():
                        for engine in sequence:
                            value, ns = fetch(opener, urls[engine], query.encode())
                            if result(value) != truth[name]:
                                raise AssertionError(f"{engine} result mismatch: {items}, {name}")
                            timings[engine][name].append(ns)
        else:
            timings = {name: measure(name) for name in order}
        batches.append({"order": order, "latency_ns": timings,
                        "percentiles_ns": {name: {k: percentiles(v) for k, v in r.items()}
                                           for name, r in timings.items()}})
    if digest(source) != initial_hash or digest(stores["triplebit"]) != snapshot_hash:
        raise AssertionError("read-only benchmark changed input or snapshot")
    return {"items": items, "triples": expected_count, "input_sha256": initial_hash,
            "interleaved": interleaved,
            "cases": {name: {"query": query, "rows": sum(truth[name][1].values())}
                      for name, query in CASES.items()}, "runs": batches}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("triplebit", type=Path)
    parser.add_argument("oxigraph", type=Path)
    parser.add_argument("jena_bin", type=Path)
    parser.add_argument("--items", nargs="+", type=int, default=[8192, 65536])
    parser.add_argument("--samples", type=int, default=100)
    parser.add_argument("--interleaved", action="store_true",
                        help="alternate strictly serial calls to both live read-only servers")
    args = parser.parse_args()
    if min(args.items) < 1024 or not 1 <= args.samples <= 100:
        parser.error("requires at least 1024 items and 1–100 samples")
    cli, ox, jena = (p.resolve() for p in (args.triplebit, args.oxigraph, args.jena_bin))
    require(ox, OX_SHA)
    if run(ox, "--version").strip() != "oxigraph 0.5.4" or "5.4.0" not in run(jena / "riot", "--version"):
        raise ValueError("unexpected reference versions")
    for items in args.items:
        with TemporaryDirectory(prefix="triplebit-reference-read-") as tmp:
            report = compare(Path(tmp), cli, ox, jena, items, args.samples, args.interleaved)
        print(json.dumps({"dataset": "synthetic fixed reference reads",
                          "oracle": "Jena TDB2 5.4.0", "samples": args.samples,
                          "binary_sha256": digest(cli), **report}), flush=True)


if __name__ == "__main__":
    main()
