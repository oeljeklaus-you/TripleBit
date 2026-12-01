#!/usr/bin/env python3
"""Evaluate the pinned W3C subquery manifest over its default and named graphs."""

import argparse
from collections import Counter
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from lubm import run
from w3c_modifiers import expected_rows


# Query number, default graph, named graphs; graph names are their document IRIs.
CASES = [
    (1, None, ("sq01.rdf",)), (2, None, ("sq01.rdf",)), (3, None, ("sq01.rdf",)),
    (4, "sq04.rdf", ("sq01.rdf",)), (5, None, ("sq05.rdf",)), (6, "sq05.rdf", ()),
    (7, None, ("sq05.rdf",)), (8, "sq08.rdf", ()), (9, "sq09.rdf", ()), (10, "sq10.rdf", ()),
    (11, "sq11.ttl", ()), (12, "sq12.ttl", ()), (13, "sq13.ttl", ()), (14, "sq14.ttl", ()),
    (15, None, ("sq15-g1.ttl", "sq15-g2.ttl")), (16, None, ("sq16-g1.ttl", "sq16-g2.ttl", "sq16-g3.ttl")),
]
BASE = "https://w3c.github.io/rdf-tests/sparql/sparql11/subquery/"
GRAPH_RESULTS = {12: "sq12_out.ttl", 14: "sq14-out.ttl"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cli", type=Path)
    parser.add_argument("suite", type=Path)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--riot", type=Path)
    modes.add_argument("--converted", type=Path, help="N-Triples converted with the manifest document IRIs as base")
    opts = parser.parse_args()
    with TemporaryDirectory(prefix="triplebit-w3c-subquery-") as temp:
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
                    subprocess.run([opts.riot, "--base=" + BASE + name, "--syntax=" + syntax,
                                    "--output=nt", "-"], stdin=src, stdout=out, check=True)
            return converted

        def snapshot(name):
            nt = triples(name)
            db = work / (nt.stem + ".tb")
            if not db.exists():
                run(opts.cli, "build", nt, db)
            return db

        for number, default, named in CASES:
            name = f"sq{number:02}"
            graph_args = []
            for document in named:
                graph_args.extend(("--named-graph", "<" + BASE + document + ">", snapshot(document)))
            if number in GRAPH_RESULTS:
                # The two CONSTRUCT reference graphs contain no blank nodes.
                expected = triples(GRAPH_RESULTS[number]).read_text().splitlines()
            else:
                expected = expected_rows(opts.suite / (name + ".srx"))
            for mode in ((), ("--memory-mib", "1")):
                out = run(opts.cli, "query", snapshot(default), opts.suite / (name + ".rq"), *graph_args, *mode)
                rows = out.stdout.splitlines()
                if number not in GRAPH_RESULTS:
                    rows = [tuple(line.split("\t")) for line in rows]
                matches = rows == expected if number in (11, 13) else Counter(rows) == Counter(expected)
                if not matches:
                    raise AssertionError(f"{name} {mode}: {rows}, expected {expected}")
            print(name + ": passed")


if __name__ == "__main__":
    main()
