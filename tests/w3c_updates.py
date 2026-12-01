#!/usr/bin/env python3
"""Run selected W3C UpdateEvaluationTest fixtures and compare reopened datasets."""

import argparse
import re
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


# Evaluation manifests listed by the SPARQL 1.1 Update conformance requirement.
# The other two required manifests are checked by w3c_syntax.py.
SUITES = {"add": 8, "basic-update": 13, "clear": 4, "copy": 6, "delete-data": 6,
          "delete-insert": 17, "delete-where": 6, "delete": 19, "drop": 4, "move": 6,
          "update-silent": 13}


def datasets(block):
    result = {}
    default = re.findall(r"ut:data\s+<([^>]+)>", block)
    if default:
        [result["default"]] = default
    for graph in re.findall(r"ut:graphData\s*\[([^\]]+)\]", block):
        file = re.search(r"ut:graph\s+<([^>]+)>", graph)[1]
        name = re.search(r'rdfs:label\s+"([^"]+)"', graph)[1]
        if name in result:
            raise ValueError(f"duplicate graph in fixture: {name}")
        result[name] = file
    if block.count("ut:graphData") != len(result) - len(default):
        raise ValueError("unrecognized named graph description")
    return result


def cases(directory):
    manifest = (directory / "manifest.ttl").read_text()
    entries = re.search(r"mf:entries\s*\((.*?)\)", manifest, re.S)[1].split()
    blocks = re.split(r"(?m)^(:[\w-]+)\s+(?:a|rdf:type)\s+mf:(\w+)\s*;", manifest)[1:]
    by_id = {blocks[i]: (blocks[i + 1], blocks[i + 2]) for i in range(0, len(blocks), 3)}
    if len(entries) != SUITES[directory.name] or set(entries) != by_id.keys():
        raise ValueError(f"unexpected manifest entries in {directory}")
    for entry in entries:
        kind, block = by_id[entry]
        if kind == "NegativeSyntaxTest11":
            request = re.search(r"mf:action\s+<([^>]+)>", block)[1]
            yield entry[1:], request, None, None
        elif kind == "UpdateEvaluationTest":
            action, result = block.split("mf:action", 1)[1].split("mf:result")
            request = re.search(r"ut:request\s+<([^>]+)>", action)[1]
            if re.search(r"ut:result\s+(?!ut:success\b)\S+", result):
                raise ValueError(f"unsupported request status in {entry}")
            yield entry[1:], request, datasets(action), datasets(result)
        else:
            raise ValueError(f"unexpected manifest test type {kind}")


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
    with TemporaryDirectory(prefix="triplebit-w3c-update-") as directory:
        for group in SUITES:
            source = args.suite / group
            converted = (args.converted or Path(directory)) / group
            if args.riot:
                converted.mkdir()
            for entry, request, inputs, outputs in cases(source):
                if inputs is None:
                    proc = subprocess.run([args.engine, "--w3c-syntax", source / request], capture_output=True, text=True)
                    if proc.returncode != 1 or not proc.stderr.startswith("line "):
                        raise AssertionError(f"{request}: expected a parser rejection, got {proc.returncode}: {proc.stderr}")
                    print(f"{group}#{entry}: rejected as required", flush=True)
                    continue
                before = {g: graph_file(n, source, converted, args.riot) for g, n in inputs.items()}
                after = {g: graph_file(n, source, converted, args.riot) for g, n in outputs.items()}
                command = [args.engine, "--w3c-update", source / request,
                           before.pop("default", "-"), after.pop("default", "-")]
                for graph in sorted(before.keys() | after.keys()):
                    command.extend([f"<{graph}>", before.get(graph, "-"), after.get(graph, "-")])
                subprocess.run(command, check=True)
                print(f"{group}#{entry}: passed", flush=True)


if __name__ == "__main__":
    main()
