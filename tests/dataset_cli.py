"""Check the public CLI against a catalog containing default, named and empty graphs."""
from pathlib import Path
import subprocess
import sys
import tempfile


def exercise(binary, root):
    def call(command, sparql=None, *options, check=True):
        args = [binary, command, root]
        if sparql is not None:
            args.append("-")
        return subprocess.run(args + list(options), input=sparql, capture_output=True, text=True, check=check)

    call("dataset-create")
    call("dataset-update", """
        CREATE GRAPH <urn:empty>;
        INSERT DATA {
          <urn:root> <urn:left> <urn:a> .
          GRAPH <urn:one> { <urn:a> <urn:p> <urn:b> }
          GRAPH <urn:two> { <urn:b> <urn:q> <urn:c> }
        }""")
    query = """SELECT ?end WHERE {
        <urn:root> <urn:left> ?a .
        GRAPH <urn:one> { ?a <urn:p> ?b }
        GRAPH <urn:two> { ?b <urn:q> ?end }
    }"""
    assert call("dataset-query", query, "--threads", "2").stdout == "<urn:c>\n"
    assert call("dataset-create", check=False).returncode != 0
    assert call("dataset-query", "SELECT ?g { GRAPH ?g {} } ORDER BY ?g").stdout.splitlines() == [
        "<urn:empty>", "<urn:one>", "<urn:two>"]
    call("dataset-update", "CLEAR GRAPH <urn:two>; INSERT DATA { GRAPH <urn:two> { <urn:b> <urn:q> <urn:d> } }")
    assert call("dataset-query", query).stdout == "<urn:d>\n"
    assert call("dataset-query", "ASK { GRAPH <urn:one> { <urn:a> <urn:p> <urn:b> } }").stdout == "true\n"
    default = "<urn:root> <urn:left> <urn:a> ."
    assert call("dataset-export", None, "turtle").stdout.splitlines() == [default]
    quads = call("dataset-export", None, "nquads").stdout.splitlines()
    assert set(quads) == {default, "<urn:a> <urn:p> <urn:b> <urn:one> .", "<urn:b> <urn:q> <urn:d> <urn:two> ."}
    trig = call("dataset-export", None, "trig").stdout
    assert "<urn:empty> {\n}\n" in trig and "<urn:one> {\n<urn:a> <urn:p> <urn:b> .\n}\n" in trig
    call("dataset-update", 'INSERT DATA { _:shared <urn:title> "北京"@zh . GRAPH <urn:one> { _:shared <urn:age> 1 } }')
    quads = call("dataset-export", None, "nquads").stdout.splitlines()
    shared = [line.split(" ", 1)[0] for line in quads if line.startswith("_:")]
    assert len(shared) == 2 and len(set(shared)) == 1
    assert any('"北京"@zh' in line for line in quads)
    assert call("dataset-export", None, "unsupported", check=False).returncode != 0
    print("Managed CLI default/named join, empty graph and graph replacement passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        exercise(Path(sys.argv[1]).resolve(), Path(temp) / "dataset")
