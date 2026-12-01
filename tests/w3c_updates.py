#!/usr/bin/env python3
"""Run selected W3C UpdateEvaluationTest fixtures and compare reopened datasets."""

import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


def graph_file(name, source, converted, riot):
    path = converted / Path(name).with_suffix(".nt")
    if riot and not path.exists():
        with path.open("wb") as output:
            subprocess.run([riot, "--output=nt", source / name], stdout=output, check=True)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("engine", type=Path)
    parser.add_argument("suite", type=Path, help="sparql11 directory in the pinned W3C checkout")
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--riot", type=Path, help="convert upstream Turtle using Jena RIOT")
    modes.add_argument("--converted", type=Path, help="preconverted N-Triples in matching suite directories")
    args = parser.parse_args()
    cases = json.loads(Path(__file__).with_name("w3c-updates.json").read_text())
    with TemporaryDirectory(prefix="triplebit-w3c-update-") as directory:
        for group, entries in cases.items():
            source = args.suite / group
            converted = (args.converted or Path(directory)) / group
            if args.riot:
                converted.mkdir()
            for case in entries:
                before = {g: graph_file(n, source, converted, args.riot) for g, n in case["before"].items()}
                after = {g: graph_file(n, source, converted, args.riot) for g, n in case["after"].items()}
                command = [args.engine, "--w3c-update", source / case["request"],
                           before.pop("default", "-"), after.pop("default", "-")]
                for graph in sorted(before.keys() | after.keys()):
                    command.extend([f"<http://example.org/{graph}>", before.get(graph, "-"), after.get(graph, "-")])
                subprocess.run(command, check=True)
                print(f"{group}#{case['id']}: passed", flush=True)


if __name__ == "__main__":
    main()
