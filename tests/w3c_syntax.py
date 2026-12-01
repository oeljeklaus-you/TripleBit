#!/usr/bin/env python3
"""Check every query/update parser verdict against three pinned W3C manifests."""

import argparse
from pathlib import Path
import re
import subprocess


SUITES = {"syntax-query": 97, "syntax-update-1": 54, "syntax-update-2": 1}

# Pinned entries where the current parser verdict differs from the manifest.
# A change in either direction must update the conformance inventory.
GAPS = {
    "syntax-select-expr-02.rq", "syntax-select-expr-04.rq",
    "syn-pname-05.rq", "syn-pname-06.rq", "syn-pname-07.rq", "syn-pname-08.rq", "syn-pname-09.rq",
    "syn-bad-pname-05.rq", "syn-bad-pname-06.rq", "syn-bad-pname-07.rq",
    "syn-pp-in-collection.rq", "syn-group-by-values-scope-01.rq", "syn-group-by-values-scope-02.rq",
    "syntax-update-01.ru", "syntax-update-02.ru", "syntax-update-03.ru", "syntax-update-04.ru",
    "syntax-update-37.ru", "syntax-update-38.ru", "syntax-update-39.ru", "syntax-update-40.ru",
    "syntax-update-53.ru", "syntax-update-54.ru",
}


def entries(manifest):
    # Each entry in these pinned manifests has a single file action and type.
    parts = re.split(r"(?m)^\s*:[\w-]+\s+(?=(?:a|rdf:type|mf:name)\s)", manifest.read_text())
    for block in parts[1:]:
        kind = re.search(r"(?:rdf:type|\ba)\s+mf:(Positive|Negative)(?:Update)?SyntaxTest11\b", block)
        action = re.search(r"mf:action\s+<([^>]+)>", block)
        if not kind or not action:
            raise ValueError(f"unrecognized syntax test in {manifest}")
        yield action[1], kind[1] == "Positive"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("engine", type=Path)
    parser.add_argument("suite", type=Path)
    args = parser.parse_args()
    pending = set()
    for group, expected_count in SUITES.items():
        directory = args.suite / group
        cases = list(entries(directory / "manifest.ttl"))
        if len(cases) != expected_count:
            raise ValueError(f"{group}: found {len(cases)} of {expected_count} entries")
        passes = 0
        for filename, positive in cases:
            result = subprocess.run([args.engine, "--w3c-syntax", directory / filename],
                                    capture_output=True, text=True)
            if result.returncode and (result.returncode != 1 or not result.stderr.startswith("line ")):
                raise AssertionError(f"{filename}: {result.returncode}: {result.stderr}")
            conforms = (result.returncode == 0) == positive
            if conforms == (filename in GAPS):
                raise AssertionError(f"{filename}: unexpected parser verdict {result.returncode}: {result.stderr}")
            if conforms:
                passes += 1
            else:
                pending.add(filename)
        print(f"{group}: {passes}/{len(cases)} match the upstream parser verdicts")
    if pending != GAPS:
        raise AssertionError(f"unexercised conformance gaps: {GAPS - pending}")


if __name__ == "__main__":
    main()
