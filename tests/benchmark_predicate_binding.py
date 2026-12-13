#!/usr/bin/env python3
"""Compare constant and variable predicate joins with identical result bags."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import platform
import re
from statistics import median
import subprocess
from tempfile import TemporaryDirectory

from benchmark_disk import measure

PREDICATES = {"hot": "<urn:rel:p0>", "rare": "<urn:rel:p7>"}
SCOPE = "<urn:rel:group> <urn:group:chosen>"


def fixture(path, subjects):
    bags = {role: Counter() for role in PREDICATES}
    with path.open("w", encoding="utf-8", newline="\n") as output:
        for i in range(subjects):
            s, o = f"<urn:s:{i}>", f"<urn:o:{i % 11}>"
            chosen = i % 16 == 0
            group = "chosen" if chosen else "other"
            rare = 1 + i % 15
            output.write(f"{s} <urn:rel:group> <urn:group:{group}> .\n"
                         f"{s} {PREDICATES['hot']} {o} .\n"
                         f"{s} <urn:rel:p{rare}> {o} .\n")
            if chosen:
                bags["hot"][o[1:-1]] += 1
                if rare == 7:
                    bags["rare"][o[1:-1]] += 1
    return bags


def checked(*argv, data=None):
    return subprocess.check_output(argv, input=data, stderr=subprocess.PIPE, timeout=90)


def result(raw):
    value = json.loads(raw)
    assert value["head"]["vars"] == ["o"]
    assert all(set(row) == {"o"} and row["o"]["type"] == "uri" for row in value["results"]["bindings"])
    return Counter(row["o"]["value"] for row in value["results"]["bindings"])


def scan_stats(diagnostics):
    strategy = re.search(r"actual_strategy=(\S+)", diagnostics)
    if not strategy:
        raise RuntimeError("Missing executed query strategy")
    algebra = re.search(r"^algebra_scan_opens=(\d+) algebra_scan_rows=(\d+)", diagnostics, re.MULTILINE)
    phases = re.findall(r"^pattern=\d+ phase=\S+ opens=(\d+) actual_rows=(\d+)", diagnostics, re.MULTILINE)
    if algebra and not phases:
        opens, rows = map(int, algebra.groups())
    elif phases and not algebra:
        opens, rows = (sum(map(int, column)) for column in zip(*phases))
    else:
        raise RuntimeError("Expected exactly one native scan accounting path")
    if opens < 1 or rows < 1:
        raise RuntimeError("Missing scan work")
    return dict(strategy=strategy[1], scan_opens=opens, scan_rows=rows)


def summarize(samples):
    times = sorted(s["query_ns"] for s in samples)
    return dict(p50_ns=median(times),
                p95_ns=times[math.ceil(.95 * len(times)) - 1],
                p99_ns=times[math.ceil(.99 * len(times)) - 1],
                peak_child_rss_mib=max(s["rss_mib"] for s in samples),
                strategies=sorted({s["strategy"] for s in samples}),
                scan_opens=sorted({s["scan_opens"] for s in samples}),
                scan_rows=sorted({s["scan_rows"] for s in samples}),
                cache_block_reads=sorted({s["cache_block_reads"] for s in samples}))


def run(cli, jena, root, subjects, repeats):
    db, tdb, source = root / "managed", root / "tdb", root / "fixture.nt"
    expected = fixture(source, subjects)
    checked(cli, "dataset-create", db)
    checked(cli, "dataset-update", db, "-", data=b"INSERT DATA {\n" + source.read_bytes() + b"}\n")
    checked(cli, "dataset-checkpoint", db, "--memory-mib", "8")
    checked(jena / "tdb2.tdbloader", "--loc", tdb, source)
    head = checked(cli, "dataset-verify", db, "--with-version")
    cases = {}
    for role, predicate in PREDICATES.items():
        queries = {}
        for shape, edge in (("constant", predicate), ("variable", "?edge")):
            filt = f" FILTER(sameTerm(?edge, {predicate}))" if shape == "variable" else ""
            sparql = f"SELECT ?o WHERE {{ ?s {SCOPE} . ?s {edge} ?o .{filt} }}\n"
            query = root / f"{role}-{shape}.rq"
            query.write_text(sparql, encoding="utf-8")
            jena_result = checked(jena / "tdb2.tdbquery", "--loc", tdb, "--query", query, "--results=JSON")
            eager = checked(cli, "dataset-query", db, query, "--format", "json")
            assert result(jena_result) == expected[role] and result(eager) == expected[role], (role, shape)
            queries[shape] = query

        samples = {shape: [] for shape in queries}
        output = root / "answer.tsv"
        wanted = Counter({f"<{term}>": count for term, count in expected[role].items()})
        for i in range(repeats + 4):
            order = ("constant", "variable") if i % 2 == 0 else ("variable", "constant")
            for shape in order:
                command = [cli, "dataset-profile", db, queries[shape], "--graph-memory-mib", "1",
                           "--timeout-ms", "15000"]
                wall_s, rss, blocks, _, _, native_ns = measure(list(map(str, command)), output)
                observed = Counter(output.read_text(encoding="utf-8").splitlines())
                assert native_ns > 0 and observed == wanted, (role, shape)
                diagnostic = output.with_suffix(".stderr").read_text()
                data = dict(query_ns=native_ns, wall_ns=round(wall_s * 1e9),
                            rss_mib=rss, cache_block_reads=blocks, **scan_stats(diagnostic))
                if i >= 4:
                    samples[shape].append(data)
        cases[role] = dict(rows=sum(expected[role].values()), queries={
            shape: dict(sparql=queries[shape].read_text(), samples=values, **summarize(values))
            for shape, values in samples.items()})

    assert checked(cli, "dataset-verify", db, "--with-version") == head
    return dict(subjects=subjects, triples=3 * subjects,
                fixture_sha256=hashlib.sha256(source.read_bytes()).hexdigest(), cases=cases)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cli", type=Path)
    parser.add_argument("--jena-bin", type=Path, required=True)
    parser.add_argument("--subjects", nargs="+", type=int, default=[4096, 16384])
    parser.add_argument("--samples", type=int, default=20)
    parser.add_argument("--work-dir", type=Path, default=Path.cwd())
    args = parser.parse_args()
    if any(not 256 <= n <= 131072 for n in args.subjects) or not 1 <= args.samples <= 100:
        parser.error("use 256–131072 subjects and 1–100 samples")
    cli, jena = args.cli.resolve(strict=True), args.jena_bin.resolve(strict=True)
    runs = []
    with TemporaryDirectory(dir=args.work_dir, prefix="triplebit-predicate-binding-") as tmp:
        for n in args.subjects:
            with TemporaryDirectory(dir=tmp) as path:
                runs.append(run(cli, jena, Path(path), n, args.samples))
    print(json.dumps(dict(platform=platform.platform(), binary_sha256=hashlib.sha256(cli.read_bytes()).hexdigest(),
                          warmup_pairs=4, profile_workspace_mib=1, runs=runs), indent=2))
