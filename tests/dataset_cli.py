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
    print("Managed CLI default/named join, empty graph and graph replacement passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        exercise(Path(sys.argv[1]).resolve(), Path(temp) / "dataset")
