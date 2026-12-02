"""Run every entry in the pinned SPARQL 1.1 CSV/TSV and JSON result manifests."""
import argparse
import csv
from io import StringIO
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.parse import unquote, urlsplit
from urllib.request import Request, urlopen

import rdflib
from rdflib import Graph, Namespace, RDF

from http_service import serving

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
from triplebit_http.results import binding

MF = Namespace("http://www.w3.org/2001/sw/DataAccess/tests/test-manifest#")
QT = Namespace("http://www.w3.org/2001/sw/DataAccess/tests/test-query#")
XSD = "http://www.w3.org/2001/XMLSchema#"
MEDIA = {"csv": "text/csv", "tsv": "text/tab-separated-values",
         "json": "application/sparql-results+json"}
SUITES = {"csv-tsv-res": 7, "json-res": 4}


def local(relative, root):
    uri = urlsplit(str(relative))
    assert uri.scheme == "file" and not uri.netloc, str(relative)
    path = Path(unquote(uri.path)).resolve(strict=True)
    assert path.is_relative_to(root), path
    return path


def relabel(values, label):
    # Blank node labels are scoped to a result, and ORDER BY is present in
    # each manifest SELECT. Keep repeated labels equal and distinct apart.
    ids = {}
    for value in values:
        yield ids.setdefault(value, len(ids)) if label(value) else value


def tsv_cell(text):
    if not text:
        return None
    # Expected TSV uses Turtle numeric shorthand; the engine emits legal
    # explicitly typed forms. Normalize exponent marker spelling only.
    if re.fullmatch(r"[+-]?\d+", text):
        obj = {"type": "literal", "value": text, "datatype": XSD + "integer"}
    elif re.fullmatch(r"[+-]?\d*\.\d+", text):
        obj = {"type": "literal", "value": text, "datatype": XSD + "decimal"}
    elif re.fullmatch(r"[+-]?(?:\d+\.?\d*|\.\d+)[eE][+-]?\d+", text):
        obj = {"type": "literal", "value": text, "datatype": XSD + "double"}
    else:
        obj = binding(text)
    if obj.get("datatype") == XSD + "double":
        obj["value"] = obj["value"].replace("E", "e")
    return obj


def normalize(payload, fmt):
    text = payload.decode("utf-8")
    if fmt == "csv":
        rows = list(csv.reader(StringIO(text, newline="")))
        head, *rows = rows
        assert all(len(row) == len(head) for row in rows)
        labels = iter(relabel((cell for row in rows for cell in row), lambda x: x.startswith("_:")))
        return head, [tuple(next(labels) for _ in head) for row in rows]
    if fmt == "tsv":
        head, *rows = text.removesuffix("\n").split("\n")
        header_fields = head.split("\t")
        assert all(field.startswith("?") for field in header_fields)
        head = [field[1:] for field in header_fields]
        cells = [row.split("\t") for row in rows]
        assert all(len(row) == len(head) for row in cells)
        bindings = [{name: obj for name, field in zip(head, row) if (obj := tsv_cell(field)) is not None}
                    for row in cells]
    else:
        result = json.loads(text)
        if "boolean" in result:
            assert result["head"] == {} and isinstance(result["boolean"], bool)
            return result["boolean"]
        head, bindings = result["head"]["vars"], result["results"]["bindings"]
    blank_nodes = {}
    for solution in bindings:
        assert set(solution).issubset(head), solution
        for name in head:
            obj = solution.get(name)
            if obj and obj["type"] == "bnode":
                obj["value"] = blank_nodes.setdefault(obj["value"], len(blank_nodes))
    return head, bindings


def cases(root):
    for directory, size in SUITES.items():
        suite = (root / directory).resolve()
        graph = Graph().parse(suite / "manifest.ttl", format="turtle")
        manifest = graph.value(predicate=RDF.type, object=MF.Manifest, any=False)
        entries = list(graph.items(graph.value(manifest, MF.entries, any=False)))
        assert len(entries) == size, (directory, len(entries))
        for entry in entries:
            action = graph.value(entry, MF.action, any=False)
            yield str(entry).rsplit("#", 1)[1], local(graph.value(action, QT.query, any=False), suite), \
                local(graph.value(action, QT.data, any=False), suite), local(graph.value(entry, MF.result, any=False), suite)


def check(binary, root):
    rdflib.NORMALIZE_LITERALS = False
    with tempfile.TemporaryDirectory() as tmp:
        for name, query, dataset, result in cases(root):
            db = Path(tmp) / f"{name}.tb"
            triples = Graph().parse(dataset, format="turtle").serialize(format="nt", encoding="utf-8")
            subprocess.run([binary, "build", "-", db, "--memory-mib", "1"], input=triples,
                           capture_output=True, check=True, timeout=30)
            fmt = "json" if result.suffix == ".srj" else result.suffix[1:]
            wanted = normalize(result.read_bytes(), fmt)
            with serving(binary, db, False) as url:
                req = Request(url + "/v1/sparql", data=query.read_bytes(),
                              headers={"Content-Type": "application/sparql-query", "Accept": MEDIA[fmt]})
                with urlopen(req, timeout=10) as response:
                    assert response.headers.get_content_type() == MEDIA[fmt], name
                    http = response.read()
            cli = subprocess.check_output([binary, "query", db, query, "--format", fmt,
                                           "--memory-mib", "1"], timeout=10)
            assert http == cli, (name, cli, http)
            assert normalize(cli, fmt) == wanted, (name, normalize(cli, fmt), wanted)
            if fmt == "csv":
                assert b"\r\n" in cli and b"\n" not in cli.replace(b"\r\n", b""), name
            print(f"{name}: CLI and HTTP passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("binary", type=Path)
    parser.add_argument("sparql11_root", type=Path)
    args = parser.parse_args()
    check(args.binary.resolve(), args.sparql11_root.resolve())
