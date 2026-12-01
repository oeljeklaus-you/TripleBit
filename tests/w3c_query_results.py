#!/usr/bin/env python3
"""Compare query results with the pinned subquery, EXISTS and negation manifests."""

import argparse
from collections import Counter
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from lubm import run
from w3c_modifiers import expected_rows


SUITES = {"subquery": 16, "exists": 6, "negation": 12, "reduced": 2}
ORDERED = {"sq11.rq", "sq13.rq"}


def cases(directory):
    manifest = (directory / "manifest.ttl").read_text()
    blocks = re.split(r"(?m)^[ \t]*:[\w-]+\s+(?:a|rdf:type)\s+mf:QueryEvaluationTest", manifest)[1:]
    if len(blocks) != SUITES[directory.name]:
        raise ValueError(f"unexpected manifest entries in {directory}")
    for block in blocks:
        query = re.search(r"qt:query\s+<([^>]+)>", block)[1]
        result = re.search(r"mf:result\s+<([^>]+)>", block)[1]
        default = re.search(r"qt:data\s+<([^>]+)>", block)
        named = re.findall(r"qt:graphData\s+<([^>]+)>", block)
        yield query, result, default[1] if default else None, named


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
            converted = (opts.converted or work) / Path(name).with_suffix(".nt")
            if opts.riot and not converted.exists():
                syntax = "rdfxml" if name.endswith(".rdf") else "turtle"
                with (opts.suite / name).open("rb") as src, converted.open("wb") as out:
                    subprocess.run([opts.riot, "--base=" + base + name, "--syntax=" + syntax,
                                    "--output=nt", "-"], stdin=src, stdout=out, check=True)
            return converted

        def snapshot(name):
            nt = triples(name)
            db = work / (nt.stem + ".tb")
            if not db.exists():
                run(opts.cli, "build", nt, db)
            return db

        for name, result, default, named in cases(suite):
            graph_args = []
            for document in named:
                graph_args.extend(("--named-graph", "<" + base + document + ">", snapshot(document)))
            graph_result = result.endswith(".ttl")
            # Relative terms in a manifest query resolve against its document IRI.
            query = work / name
            query.write_text(f"BASE <{base}{name}>\n" + (suite / name).read_text())
            if graph_result:
                # The two CONSTRUCT reference graphs contain no blank nodes.
                expected = triples(result).read_text().splitlines()
            else:
                columns = run(opts.cli.with_name("triplebit_tests"), "--w3c-columns", query).stdout.splitlines()
                expected = expected_rows(suite / result, columns)
            for mode in ((), ("--memory-mib", "1")):
                out = run(opts.cli, "query", snapshot(default), query, *graph_args, *mode)
                rows = out.stdout.splitlines()
                if not graph_result:
                    rows = [tuple(line.split("\t")) for line in rows]
                if suite.name == "reduced":
                    # mf:LaxCardinality permits any multiplicity from one to the input count.
                    got, maximum = Counter(rows), Counter(expected)
                    matches = got.keys() == maximum.keys() and all(n <= maximum[row] for row, n in got.items())
                else:
                    matches = rows == expected if name in ORDERED else Counter(rows) == Counter(expected)
                if not matches:
                    raise AssertionError(f"{name} {mode}: {rows}, expected {expected}")
            print(name + ": passed")


if __name__ == "__main__":
    main()
