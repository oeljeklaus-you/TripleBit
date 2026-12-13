#!/usr/bin/env python3
"""Measure a BSBM Explore read-only slice through loopback HTTP."""

import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from urllib.request import ProxyHandler, Request, build_opener
from zipfile import ZipFile

from lubm_scale import digest, run
from s3_http_reads import percentiles, server


ARCHIVE_SHA = "40f5e59baadec3af0014b7647989d3e0fc0476af25e84a4bc9d7f8cd81520aaa"
OX_SHA = "439261bc61c033e3c7621ce7d6071ac4679541eb8024fff0ae310cd72fb46fa2"
INST = "http://www4.wiwiss.fu-berlin.de/bizer/bsbm/v01/instances/"
XSD = "http://www.w3.org/2001/XMLSchema#"
RDF_LANG = "http://www.w3.org/1999/02/22-rdf-syntax-ns#langString"
IDS = (1, 2, 8, 11)
Q5 = (5,)
PRODUCT_BY_QUERY = {5: 42, 8: 9}
FIXTURES = {
    100: (40377, "47f3d504d7600d665da07cc475514a5e46240f5f1c1ac97fb22bd1a6c0fdf748", 11, 416, 418),
    1000: (374911, "6f19f6aeba949d0869434b582c8c9ee503b5c7de90b5ec80fae0a1bb0612912f", 89, 2719, 2721),
}
ORDER_KEY = {1: "label", 5: "productLabel", 8: "reviewDate"}
MEDIA = "application/sparql-results+json"
COUNT_QUERY = b"SELECT (COUNT(*) AS ?count) WHERE { ?s ?p ?o }"


def require(path, sha):
    if digest(path) != sha:
        raise ValueError(f"SHA-256 mismatch: {path}")


def fetch(opener, url, query):
    request = Request(url, data=query, headers={
        "Content-Type": "application/sparql-query", "Accept": MEDIA, "Connection": "close"})
    started = perf_counter_ns()
    with opener.open(request, timeout=60) as response:
        if response.status != 200 or response.headers.get_content_type() != MEDIA:
            raise ValueError("invalid SPARQL Results JSON response")
        payload = response.read(2097153)
        if len(payload) > 2097152:
            raise ValueError("oversized result in benchmark")
        value = json.loads(payload)
    return value, perf_counter_ns() - started


def term(value):
    if value is None:
        return None
    kind, lexical = value["type"], value["value"]
    lang = value.get("xml:lang", "").lower()
    if kind == "uri":
        return kind, lexical
    if kind not in ("literal", "typed-literal"):
        raise ValueError(f"unexpected BSBM result term kind: {kind}")
    datatype = value.get("datatype", RDF_LANG if lang else XSD + "string")
    if lang and datatype != RDF_LANG:
        raise ValueError("language tag conflicts with datatype")
    return "literal", lexical, datatype, lang


def result(value, order_key=None):
    columns = tuple(value["head"]["vars"])
    if not columns or len(set(columns)) != len(columns):
        raise ValueError("invalid SELECT projection")
    rows = value["results"]["bindings"]
    if any(set(row) - set(columns) for row in rows):
        raise ValueError("binding outside SELECT projection")
    materialized = [tuple(term(row.get(column)) for column in columns) for row in rows]
    if order_key:
        # Within equal ORDER BY keys, row order is intentionally unspecified.
        order = tuple(row[columns.index(order_key)] for row in materialized)
        if any(key is None for key in order):
            raise ValueError("unbound ordering key in selected BSBM case")
    else:
        order = None
    return columns, Counter(materialized), order


def checked_count(value, expected, engine):
    bag = Counter({(("literal", str(expected), XSD + "integer", ""),): 1})
    if result(value)[:2] != (("count",), bag):
        raise ValueError(f"{engine} imported triple count differs from frozen source")


def prepare(source, scale_dir, count, templates):
    data_count, expected_sha, ptype, feature1, feature2 = FIXTURES[count]
    scale_dir.mkdir()
    for file in ("givennames.txt", "titlewords.txt"):
        shutil.copyfile(source / file, scale_dir / file)
    cp = os.pathsep.join(str(source / name) for name in ("bsbm.jar", "ssj.jar"))
    subprocess.run(["java", "-Duser.timezone=UTC", "-Dfile.encoding=UTF-8", "-Xmx256m",
                    "-cp", cp, "benchmark.generator.Generator", "-pc", str(count),
                    "-fc", "-s", "nt", "-fn", "dataset", "-dir", "td_data"],
                   cwd=scale_dir, env={**os.environ, "LC_ALL": "C", "TZ": "UTC"},
                   check=True, capture_output=True, timeout=120)
    data = scale_dir / "dataset.nt"
    require(data, expected_sha)
    with data.open("rb") as stream:
        if sum(1 for _ in stream) != data_count:
            raise ValueError(f"unexpected triple count at {count} products")
    values = {
        "ProductType": f"<{INST}ProductType{ptype}>",
        "ProductFeature1": f"<{INST}ProductFeature{feature1}>",
        "ProductFeature2": f"<{INST}ProductFeature{feature2}>",
        "x": "500",
        "OfferXYZ": f"<{INST}dataFromVendor1/Offer1>",
    }
    queries = {}
    for query_id in templates:
        product = PRODUCT_BY_QUERY.get(query_id, 1)
        bindings = {**values, "ProductXYZ": f"<{INST}dataFromProducer1/Product{product}>"}
        text = re.sub(r"%([A-Za-z0-9]+)%", lambda match: bindings[match[1]], templates[query_id])
        query = scale_dir / f"q{query_id}.rq"
        query.write_text(text, encoding="utf-8")
        queries[query_id] = query
    return data, queries


def compare(work, archive, cli, ox, jena, samples, query_ids=IDS):
    require(archive, ARCHIVE_SHA)
    require(ox, OX_SHA)
    if run(ox, "--version").strip() != "oxigraph 0.5.4" or "5.4.0" not in run(jena / "riot", "--version"):
        raise ValueError("expected Oxigraph 0.5.4 and Apache Jena 5.4.0")
    with ZipFile(archive) as bundle:
        for name in ("givennames.txt", "titlewords.txt", "lib/bsbm.jar", "lib/ssj.jar"):
            (work / Path(name).name).write_bytes(bundle.read("bsbmtools-0.2/" + name))
        templates = {n: bundle.read(f"bsbmtools-0.2/queries/explore/query{n}.txt").decode()
                     for n in query_ids}
    reports = []
    opener = build_opener(ProxyHandler({}))
    for scale, spec in FIXTURES.items():
        base = work / str(scale)
        data, queries = prepare(work, base, scale, templates)
        db = {"triplebit": base / "snapshot.tb", "oxigraph": base / "oxigraph"}
        tdb = base / "jena"
        run(cli, "build", data, db["triplebit"])
        run(ox, "load", "--location", db["oxigraph"], "--file", data)
        run(jena / "tdb2.tdbloader", "--loc", tdb, data)

        def jena_query(path):
            return json.loads(run(jena / "tdb2.tdbquery", "--loc", tdb, "--query", path, "--results=JSON"))

        count_query = base / "count.rq"
        count_query.write_bytes(COUNT_QUERY + b"\n")
        checked_count(jena_query(count_query), spec[0], "Jena")
        truth = {n: result(jena_query(q), ORDER_KEY.get(n)) for n, q in queries.items()}
        if any(not item[1] for item in truth.values()):
            raise ValueError("expected a non-empty oracle for each query")

        def session(engine, repeats):
            exe = cli if engine == "triplebit" else ox
            with server(engine, db[engine], exe, opener) as url:
                value, _ = fetch(opener, url, COUNT_QUERY)
                checked_count(value, spec[0], engine)
                timings = {}
                for n, path in queries.items():
                    body = path.read_bytes()
                    observed = []
                    for i in range(repeats + 1):
                        response, ns = fetch(opener, url, body)
                        if result(response, ORDER_KEY.get(n)) != truth[n]:
                            raise ValueError(f"{engine} {scale} products Q{n}, bag or ORDER BY keys differ")
                        if i:
                            observed.append(ns)
                    timings[n] = observed
                return timings

        # Both engines must match the external oracle before collecting samples.
        before = digest(db["triplebit"])
        session("triplebit", 0)
        session("oxigraph", 0)
        batches = []
        for order in (("triplebit", "oxigraph"), ("oxigraph", "triplebit")):
            comparisons = {name: session(name, samples) for name in order}
            batches.append({"order": order, "latency_ns": comparisons,
                            "percentiles_ns": {name: {n: percentiles(times) for n, times in r.items()}
                                               for name, r in comparisons.items()}})
        if digest(db["triplebit"]) != before or digest(data) != spec[1]:
            raise ValueError("read-only test changed the input or TripleBit snapshot")
        reports.append({"products": scale, "triples": spec[0], "input_sha256": spec[1],
                        "input_bytes": data.stat().st_size, "snapshot_bytes": db["triplebit"].stat().st_size,
                        "cases": {n: {"rows": sum(truth[n][1].values()), "query_sha256": digest(path)}
                                  for n, path in queries.items()}, "runs": batches})
    return reports


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="verified BSBM Tools v0.2 release ZIP")
    parser.add_argument("--triplebit", type=Path, required=True)
    parser.add_argument("--oxigraph", type=Path, required=True, help="official Linux x86-64 CLI 0.5.4")
    parser.add_argument("--jena-bin", type=Path, required=True)
    parser.add_argument("--samples", type=int, default=20)
    parser.add_argument("--query5-only", action="store_true",
                        help="use original similar-products Q5 with Product42 instead of the default four queries")
    args = parser.parse_args()
    if not 1 <= args.samples <= 100:
        parser.error("samples must be 1–100 per mode order")
    with TemporaryDirectory(prefix="triplebit-bsbm-") as temp:
        reports = compare(Path(temp), args.archive.resolve(), args.triplebit.resolve(),
                          args.oxigraph.resolve(), args.jena_bin.resolve(), args.samples,
                          Q5 if args.query5_only else IDS)
    print(json.dumps({"dataset": "BSBM Tools v0.2, POST SELECT-only Explore subset, generator -fc",
                      "oracle": "Jena TDB2 5.4.0 from identical data",
                      "samples_per_engine_order": args.samples, "scales": reports}, indent=2))


if __name__ == "__main__":
    main()
