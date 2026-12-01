#!/usr/bin/env python3
"""Compare query results with the pinned W3C solution modifier fixtures."""

import argparse
from collections import Counter
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

from lubm import run


# Entries from sparql11/bindings/manifest.ttl, sharing data-modifiers.ttl.
# Only the outer ORDER BY defines the order of the final result.
CASES = (
    ("values-order-by", True, None),
    ("values-offset-limit", True, None),
    ("values-distinct", False, None),
    ("values-select-star", False, None),
    ("values-group-order-by", True, "unsupported expression function LCASE"),
    ("values-subquery-offset-limit", False, "expected an RDF term, got SELECT"),
)
NS = {"r": "http://www.w3.org/2005/sparql-results#"}


def expected_rows(path):
    root = ET.parse(path).getroot()
    columns = [v.attrib["name"] for v in root.findall("r:head/r:variable", NS)]
    rows = []
    for result in root.findall("r:results/r:result", NS):
        bindings = {}
        for binding in result.findall("r:binding", NS):
            term, = binding
            if term.tag == "{%s}uri" % NS["r"]:
                text = f"<{term.text}>"
            elif term.tag == "{%s}literal" % NS["r"] and term.get("datatype") == "http://www.w3.org/2001/XMLSchema#integer":
                text = f'\"{term.text}\"^^<{term.attrib["datatype"]}>'
            else:
                raise ValueError(f"{path}: unexpected fixture term {term.tag} {term.attrib}")
            bindings[binding.attrib["name"]] = text
        rows.append(tuple(bindings.get(col, "") for col in columns))
    return rows


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("triplebit", type=Path)
    args.add_argument("suite", type=Path, help="W3C sparql11/bindings directory")
    args.add_argument("data", type=Path, help="data-modifiers.ttl converted to N-Triples")
    opts = args.parse_args()
    with TemporaryDirectory(prefix="triplebit-w3c-") as temp:
        db = Path(temp) / "data.tb"
        run(opts.triplebit, "build", opts.data, db)
        for name, ordered, gap in CASES:
            expected = expected_rows(opts.suite / f"{name}.srx")
            for mode in ((), ("--memory-mib", "1")):
                proc = subprocess.run([opts.triplebit, "query", db, opts.suite / f"{name}.rq", *mode],
                                      capture_output=True, text=True)
                if proc.returncode:
                    if gap and proc.returncode == 1 and not proc.stdout and gap in proc.stderr:
                        continue
                    raise AssertionError(f"{name} {mode}: {proc.stderr}")
                actual = [tuple(line.split("\t")) for line in proc.stdout.splitlines()]
                matches = actual == expected if ordered else Counter(actual) == Counter(expected)
                if not matches:
                    raise AssertionError(f"{name} {mode}: got {actual}, expected {expected}")
                if gap:
                    raise AssertionError(f"{name} {mode} now passes. Update the recorded conformance gap.")
            print(f"{name}: " + (f"pending ({gap})" if gap else "passed"))


if __name__ == "__main__":
    main()
