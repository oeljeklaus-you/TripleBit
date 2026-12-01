"""Round-trip RDF documents through the importer and native dataset exporter."""
from collections import Counter
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def exercise(binary, directory):
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(ROOT / "python"), os.environ.get("PYTHONPATH", "")]))
    def cli(*args, data=None):
        return subprocess.run([binary, *args], input=data, text=True, check=True, capture_output=True).stdout

    def load(db, fmt, text, check=True):
        return subprocess.run([sys.executable, "-m", "triplebit_http.rdf_import", db, fmt, "-", "--binary", binary,
                               "--base", "https://example.org/base/"], env=env, input=text, text=True,
                              capture_output=True, check=check)

    def dump(db):
        query = "SELECT ?g ?s ?p ?o { { ?s ?p ?o } UNION { GRAPH ?g { ?s ?p ?o } } }"
        rows = [line.split("\t") for line in cli("dataset-query", db, "-", data=query).splitlines()]
        labels = {value for row in rows for value in row if value.startswith("_:")}
        assert len(labels) == 1
        return Counter(tuple("_:blank" if value in labels else value for value in row) for row in rows)

    original = directory / "original"
    cli("dataset-create", original)
    trig = r"""
        @prefix ex: <urn:test:> .
        @prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
        _:shared ex:label "北京\n地铁"@zh .
        <relative> ex:also _:shared .
        GRAPH ex:named { _:shared ex:number "001"^^xsd:integer ; ex:label "alpha" . }
        ex:empty {}
        <urn:x-rdflib:default> { ex:q ex:r ex:s . }
    """
    load(original, "trig", trig)
    expected = dump(original)
    assert sum(expected.values()) == 5
    assert ("", "<https://example.org/base/relative>", "<urn:test:also>", "_:blank") in expected
    assert any(row[-1] == '"001"^^<http://www.w3.org/2001/XMLSchema#integer>' for row in expected)
    names = "SELECT ?g { GRAPH ?g {} } ORDER BY ?g"
    assert "<urn:test:empty>" in cli("dataset-query", original, "-", data=names)
    for fmt in ("trig", "nquads", "turtle"):
        copy = directory / fmt
        cli("dataset-create", copy)
        load(copy, fmt, cli("dataset-export", original, fmt))
        actual = dump(copy)
        assert actual == (Counter({row: n for row, n in expected.items() if not row[0]}) if fmt == "turtle" else expected)
        result = cli("dataset-query", copy, "-", data=names)
        assert ("<urn:test:empty>" in result) == (fmt == "trig")
    assert load(original, "trig", trig + " !", check=False).returncode != 0
    assert dump(original) == expected
    print("Turtle, N-Quads and TriG round trips, shared blank identity, empty graphs and atomic failure passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        exercise(Path(sys.argv[1]).resolve(), Path(temp))
