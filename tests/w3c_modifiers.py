#!/usr/bin/env python3
"""Compare query results with the pinned W3C solution modifier fixtures."""

import argparse
import json
from collections import Counter
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

from lubm import run


# Entries from sparql11/bindings/manifest.ttl, sharing data-modifiers.ttl.
# Only the outer ORDER BY defines the order of the final result.
CASES = (
    ("values-order-by", True),
    ("values-offset-limit", True),
    ("values-distinct", False),
    ("values-select-star", False),
    ("values-group-order-by", True),
    ("values-subquery-offset-limit", False),
)
NS = {"r": "http://www.w3.org/2005/sparql-results#"}


def result_term(kind, value, datatype, language):
    if kind == "bnode":
        return "_:" + value
    if kind == "uri":
        return f"<{value}>"
    if kind != "literal" and kind != "typed-literal":
        raise ValueError(f"unexpected fixture term {kind}")
    text = json.dumps(value, ensure_ascii=False)
    if language:
        text += "@" + language.lower()
    elif datatype and datatype != "http://www.w3.org/2001/XMLSchema#string":
        text += "^^<" + datatype + ">"
    return text


def expected_rows(path, actual_columns=None):
    if path.suffix == ".srj":
        result = json.loads(path.read_text())
        columns = result["head"]["vars"]
        if actual_columns is not None and sorted(columns) != sorted(actual_columns):
            raise AssertionError(f"{path}: projected {actual_columns}, expected {columns}")
        rows = []
        for record in result["results"]["bindings"]:
            bindings = {k: result_term(v["type"], v["value"], v.get("datatype"), v.get("xml:lang"))
                        for k, v in record.items()}
            rows.append(tuple(bindings.get(col, "") for col in (columns if actual_columns is None else actual_columns)))
        return rows
    root = ET.parse(path).getroot()
    boolean = root.find("r:boolean", NS)
    if boolean is not None:
        if boolean.text not in {"true", "false"}:
            raise ValueError(f"{path}: invalid boolean result {boolean.text}")
        return [(boolean.text,)]
    columns = [v.attrib["name"] for v in root.findall("r:head/r:variable", NS)]
    if actual_columns is not None:
        if sorted(columns) != sorted(actual_columns):
            raise AssertionError(f"{path}: projected {actual_columns}, expected {columns}")
        columns = actual_columns
    rows = []
    for result in root.findall("r:results/r:result", NS):
        bindings = {}
        for binding in result.findall("r:binding", NS):
            term, = binding
            text = result_term(term.tag.removeprefix("{%s}" % NS["r"]), term.text or "", term.get("datatype"),
                               term.get("{http://www.w3.org/XML/1998/namespace}lang"))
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
        for name, ordered in CASES:
            expected = expected_rows(opts.suite / f"{name}.srx")
            for mode in ((), ("--memory-mib", "1")):
                proc = subprocess.run([opts.triplebit, "query", db, opts.suite / f"{name}.rq", *mode],
                                      capture_output=True, text=True)
                if proc.returncode:
                    raise AssertionError(f"{name} {mode}: {proc.stderr}")
                actual = [tuple(line.split("\t")) for line in proc.stdout.splitlines()]
                matches = actual == expected if ordered else Counter(actual) == Counter(expected)
                if not matches:
                    raise AssertionError(f"{name} {mode}: got {actual}, expected {expected}")
            print(f"{name}: passed")


if __name__ == "__main__":
    main()
