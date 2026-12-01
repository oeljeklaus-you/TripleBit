#!/usr/bin/env python3
"""Compare query bindings, result graphs and syntax verdicts with selected pinned W3C manifests."""

import argparse
from collections import Counter
from decimal import Decimal
from pathlib import Path
import re
import struct
import subprocess
from tempfile import TemporaryDirectory

from lubm import run
from w3c_modifiers import expected_rows
from w3c_graph_results import equivalent_blank_bindings, equivalent_graphs, graph_rows, quad, result_set


SUITES = {"subquery": 16, "exists": 6, "negation": 12, "reduced": 2,
          "functions": 76, "aggregates": 47, "bindings": 30, "construct": 7, "cast": 6, "bind": 10, "project-expression": 7, "grouping": 6, "property-path": 33}
ORDERED = {"sq11.rq", "sq13.rq", "projexp04.rq", "pp14.rq", "pp37.rq", "values-order-by.rq", "values-offset-limit.rq", "values-group-order-by.rq"}


# IDs in the pinned functions manifest whose built-ins still need implementation.
PENDING_FUNCTIONS = {
    "md5-01", "md5-02", "sha1-01", "sha1-02", "sha256-01", "sha256-02", "sha384-01",
    "sha384-02", "sha512-01", "sha512-02", "hours", "minutes", "seconds", "year", "month", "day",
    "timezone", "tz", "bnode01", "bnode02", "now01", "rand01", "iri01", "iri02",
    "replace01", "replace02", "replace03", "replace-case-insensitive", "uuid01", "uuid02", "struuid01",
}


def cases(directory):
    manifest = (directory / "manifest.ttl").read_text()
    entries = re.findall(r":[\w-]+", re.search(r"mf:entries\s*\((.*?)\)", manifest, re.S)[1])
    blocks = re.split(r"(?m)^[ \t]*(:[\w-]+)\s+(?:a|rdf:type)\s+mf:(\w+)\s*;", manifest)[1:]
    by_id = {blocks[i]: (blocks[i + 1], blocks[i + 2]) for i in range(0, len(blocks), 3)}
    if len(entries) != SUITES[directory.name] or set(entries) != by_id.keys():
        raise ValueError(f"unexpected manifest entries in {directory}")
    if directory.name == "functions" and not {":" + entry for entry in PENDING_FUNCTIONS} <= set(entries):
        raise ValueError("pending function entry is absent from pinned manifest")
    for entry in entries:
        if directory.name == "functions" and entry[1:] in PENDING_FUNCTIONS:
            print(f"{entry[1:]}: pending")
            continue
        kind, block = by_id[entry]
        if kind == "NegativeSyntaxTest11":
            query = re.search(r"mf:action\s+<([^>]+)>", block)[1]
            yield query, None, None, []
            continue
        if kind != "QueryEvaluationTest":
            raise ValueError(f"unsupported fixture type {kind}")
        query = re.search(r"qt:query\s+<([^>]+)>", block)[1]
        result = re.search(r"mf:result\s+<([^>]+)>", block)[1]
        default = re.search(r"qt:data\s+<([^>]+)>", block)
        named = re.findall(r"qt:graphData\s+<([^>]+)>", block)
        yield query, result, default[1] if default else None, named


def numeric_value(term):
    # The upstream cast-decimal result also canonicalizes four input bindings.
    # Keep datatype identity and compare numeric cells in that type’s value space.
    match = re.fullmatch(r'"([^"]+)"\^\^<http://www.w3.org/2001/XMLSchema#(integer|decimal|float|double)>', term)
    if not match:
        return term
    lexical, kind = match.groups()
    if kind in {"integer", "decimal"}:
        return kind, Decimal(lexical)
    value = float(lexical)
    if value != value:
        return kind, "NaN"
    if kind == "float":
        value = struct.unpack("!f", struct.pack("!f", value))[0]
    return kind, value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cli", type=Path)
    parser.add_argument("suite", type=Path)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--riot", type=Path)
    modes.add_argument("--converted", type=Path, help="N-Triples converted with the manifest document IRIs as base")
    opts = parser.parse_args()
    suite = opts.suite.resolve()
    version = "sparql10" if suite.name == "reduced" else "sparql11"
    base = f"https://w3c.github.io/rdf-tests/sparql/{version}/{suite.name}/"
    with TemporaryDirectory(prefix="triplebit-w3c-query-") as temp:
        work = Path(temp)
        empty = work / "empty.nt"
        empty.touch()

        def triples(name):
            if name is None:
                return empty
            quads = name.endswith(".trig")
            converted = (opts.converted or work) / Path(name).with_suffix(".nq" if quads else ".nt")
            if opts.riot and not converted.exists():
                syntax = "trig" if quads else "rdfxml" if name.endswith(".rdf") else "turtle"
                with (opts.suite / name).open("rb") as src, converted.open("wb") as out:
                    subprocess.run([opts.riot, "--base=" + base + name, "--syntax=" + syntax,
                                    "--output=nq" if quads else "--output=nt", "-"], stdin=src, stdout=out, check=True)
            return converted

        def snapshot(nt):
            db = work / (nt.name + ".tb")
            if not db.exists():
                run(opts.cli, "build", nt, db)
            return db

        def dataset(default, named):
            graphs = {"<" + base + doc + ">": triples(doc) for doc in named}
            nt = triples(default)
            if nt.suffix == ".nq":
                # Split converted N-Quads while preserving literals containing spaces.
                parts = {}
                for line in nt.read_text().splitlines():
                    s, p, o, graph = quad(line)
                    parts.setdefault(graph or "", []).append(f"{s} {p} {o} .")
                nt = empty
                for i, (name, lines) in enumerate(parts.items()):
                    path = work / f"{default}.{i}.nt"
                    path.write_text("\n".join(lines) + "\n")
                    if name:
                        graphs[name] = path
                    else:
                        nt = path
            flags = []
            for name, path in graphs.items():
                flags.extend(("--named-graph", name, snapshot(path)))
            return snapshot(nt), flags

        for name, result, default, named in cases(suite):
            if result is None:
                proc = subprocess.run([opts.cli.with_name("triplebit_tests"), "--w3c-syntax", suite / name],
                                      capture_output=True, text=True)
                if proc.returncode != 1 or not proc.stderr.startswith("line "):
                    raise AssertionError(f"{name}: expected a parser rejection, got {proc.returncode}: {proc.stderr}")
                print(name + ": rejected as required")
                continue
            active, graph_args = dataset(default, named)
            query = work / name
            query.write_text(f"BASE <{base}{name}>\n" + (suite / name).read_text())
            graph_result = result.endswith(".ttl")
            result_graph = graph_rows(triples(result).read_text().splitlines()) if graph_result else None
            if graph_result and result in {"graph.ttl", "graph-no-var.ttl", "agg-empty-group-count-graph.ttl"}:
                graph_result = False
            if not graph_result:
                columns = run(opts.cli.with_name("triplebit_tests"), "--w3c-columns", query).stdout.splitlines()
                expected = result_set(result_graph, columns) if result_graph is not None else expected_rows(suite / result, columns)
            for mode in ((), ("--memory-mib", "1")):
                out = run(opts.cli, "query", active, query, *graph_args, *mode)
                rows = out.stdout.splitlines()
                if graph_result:
                    if not equivalent_graphs(graph_rows(rows), result_graph):
                        raise AssertionError(f"{name} {mode}: result graphs differ")
                    continue
                rows = [() if not columns and line == "" else tuple(line.split("\t")) for line in rows]
                reference = expected
                if suite.name in {"cast", "aggregates", "functions"}:
                    def numeric_result(record):
                        return tuple(numeric_value(term) for term in record)
                    rows = [numeric_result(row) for row in rows]
                    reference = [numeric_result(row) for row in expected]
                if suite.name == "reduced":
                    # mf:LaxCardinality permits any multiplicity from one to the input count.
                    got, maximum = Counter(rows), Counter(expected)
                    matches = got.keys() == maximum.keys() and all(n <= maximum[row] for row, n in got.items())
                elif any(isinstance(v, str) and v.startswith("_:") for row in reference for v in row):
                    matches = equivalent_blank_bindings(rows, reference)
                else:
                    matches = rows == reference if name in ORDERED else Counter(rows) == Counter(reference)
                if not matches:
                    raise AssertionError(f"{name} {mode}: {rows}, expected {expected}")
            print(name + ": passed")


if __name__ == "__main__":
    main()
