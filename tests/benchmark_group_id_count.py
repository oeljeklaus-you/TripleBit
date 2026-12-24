#!/usr/bin/env python3
"""Compare previous and candidate native reads on one frozen snapshot."""

import argparse
from contextlib import ExitStack
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import ProxyHandler, build_opener

from benchmark_reference_reads import CASES, data_file
from bsbm_reads import COUNT_QUERY, checked_count, fetch, result
from lubm_scale import digest, run
from s3_http_reads import percentiles, server


def compare(work, binaries, jena, items, samples, case="group_count", anchors=None, interleaved=False):
    source = work / "source.nt"
    count = data_file(source, items)
    snap = work / "source.tb"
    run(binaries["baseline"], "build", source, snap)
    snapshot_hash = digest(snap)
    tdb = work / "tdb"
    run(jena / "tdb2.tdbloader", "--loc", tdb, source)
    if anchors is None:
        queries = {case: CASES[case], "point": CASES["point"]}
    else:
        queries = {f"numeric_join_{anchor}": CASES["numeric_join"].replace(
            "<urn:reference:item:42>", f"<urn:reference:item:{anchor}>") for anchor in anchors}
        queries["point"] = CASES["point"]
    expected = {}
    for key, query in {"count": COUNT_QUERY.decode(), **queries}.items():
        rq = work / (key + ".rq")
        rq.write_text(query)
        value = json.loads(run(jena / "tdb2.tdbquery", "--loc", tdb, "--query", rq,
                               "--results=JSON"))
        if key == "count":
            checked_count(value, count, "Jena")
        else:
            expected[key] = result(value)
    opener = build_opener(ProxyHandler({}))
    reports = []
    for order in [("baseline", "candidate"), ("candidate", "baseline")]:
        raw = {}
        if interleaved:
            # Both servers read the same immutable snapshot; requests remain
            # strictly serial. Alternate which binary is first per repetition
            # and reverse startup order in the second run to reduce drift.
            raw = {name: {key: [] for key in queries} for name in order}
            with ExitStack() as stack:
                urls = {name: stack.enter_context(server("triplebit", snap, binaries[name], opener))
                        for name in order}
                for name in order:
                    checked_count(fetch(opener, urls[name], COUNT_QUERY)[0], count, name)
                    for key, query in queries.items():
                        assert result(fetch(opener, urls[name], query.encode())[0]) == expected[key]
                for i in range(samples):
                    sequence = order if i % 2 == 0 else tuple(reversed(order))
                    for key, query in queries.items():
                        for name in sequence:
                            value, ns = fetch(opener, urls[name], query.encode())
                            if result(value) != expected[key]:
                                raise AssertionError(f"{name} differs from Jena: {key}")
                            raw[name][key].append(ns)
        else:
            for name in order:
                raw[name] = {}
                with server("triplebit", snap, binaries[name], opener) as url:
                    checked_count(fetch(opener, url, COUNT_QUERY)[0], count, name)
                    for key, query in queries.items():
                        times = []
                        for i in range(samples + 1):
                            value, ns = fetch(opener, url, query.encode())
                            if result(value) != expected[key]:
                                raise AssertionError(f"{name} differs from Jena: {key}")
                            if i:
                                times.append(ns)
                        raw[name][key] = times
        reports.append({"order": order, "latency_ns": raw, "percentiles_ns": {
            name: {key: percentiles(values) for key, values in cases.items()}
            for name, cases in raw.items()}})
    if digest(snap) != snapshot_hash:
        raise AssertionError("read-only test modified the snapshot")
    return {"items": items, "triples": count, "source_sha256": digest(source),
            "snapshot_sha256": snapshot_hash, "binary_sha256": {k: digest(v) for k, v in binaries.items()},
            "affinity": sorted(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else None,
            "cases": {k: {"query": v, "rows": sum(expected[k][1].values())} for k, v in queries.items()},
            "samples_per_arm": samples, "interleaved": interleaved, "runs": reports}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("jena_bin", type=Path)
    parser.add_argument("--items", type=int, default=65536)
    parser.add_argument("--samples", type=int, default=100)
    parser.add_argument("--case", choices=("group_count", "numeric_join"), default="group_count")
    parser.add_argument("--anchors", nargs="+", type=int,
                        help="held-out anchor item IDs for numeric_join; exact bags checked separately")
    parser.add_argument("--interleaved", action="store_true", help="alternate serial calls to two live read-only servers")
    args = parser.parse_args()
    if args.items < 1024 or not 1 <= args.samples <= 100:
        parser.error("requires at least 1024 items and 1–100 samples")
    if args.anchors is not None and (args.case != "numeric_join" or len(args.anchors) > 8 or
            len(set(args.anchors)) != len(args.anchors) or any(not 0 <= a < args.items for a in args.anchors)):
        parser.error("anchors require numeric_join and 1–8 distinct item IDs in the input range")
    jena = args.jena_bin.resolve()
    if "5.4.0" not in run(jena / "riot", "--version"):
        raise ValueError("expected Jena 5.4.0")
    with TemporaryDirectory(prefix="triplebit-group-count-") as temp:
        report = compare(Path(temp), {"baseline": args.baseline.resolve(),
                                     "candidate": args.candidate.resolve()},
                         jena, args.items, args.samples, args.case, args.anchors, args.interleaved)
    print(json.dumps(report))


if __name__ == "__main__":
    main()
