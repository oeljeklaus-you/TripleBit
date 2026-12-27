"""Exact string-to-IRI percent-escape error propagation, eager/disk/managed."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from urllib.request import Request, build_opener, ProxyHandler

from http_service import serving

NS = "http://www.w3.org/2001/XMLSchema#"
DATA = b"<urn:fixture:s> <urn:fixture:p> <urn:fixture:o> .\n"
# Exact reference-first query independently compared with Jena TDB2 5.4.0.
REFERENCE = '''BASE <http://example.test/a/> SELECT ?n ?i ?u ?b ?c WHERE { VALUES (?n ?raw) { (1 "urn:gsp:lossless:percent:%2F") (2 "urn:gsp:lossless:percent:/") (3 "urn:gsp:lossless:alias:%ZZ") (4 "urn:gsp:lossless:alias:%") (5 "urn:gsp:lossless:alias:%2") (6 "p/%ZZ") (7 "p/%") (8 "p/%2") (9 "%2e/g") (10 "https://example.test/café#北") (11 "#part%2F") (12 <urn:gsp:lossless:percent:%2F>) } BIND(IRI(?raw) AS ?i) BIND(URI(?raw) AS ?u) BIND(BOUND(?i) AS ?b) BIND(COALESCE(?u,<urn:gsp:unbound>) AS ?c) } ORDER BY ?n
'''
REFERENCE_VALID = {
    1: "urn:gsp:lossless:percent:%2F", 2: "urn:gsp:lossless:percent:/",
    9: "http://example.test/a/%2e/g", 10: "https://example.test/café#北",
    11: "http://example.test/a/#part%2F", 12: "urn:gsp:lossless:percent:%2F",
}
# Adjacent triplets, mixed hex case, overlapping invalid %, non-ASCII hex
# lookalike, and percent introduced by a SPARQL string Unicode escape.
ADJACENT = r'''BASE <http://example.test/a/> SELECT ?n ?i ?u ?b ?c WHERE {
 VALUES (?n ?raw) {
  (1 "urn:gsp:adjacent:%25%2F") (2 "urn:gsp:adjacent:%25%2f")
  (3 "urn:gsp:adjacent:%2%F") (4 "urn:gsp:adjacent:%2G")
  (5 "urn:gsp:adjacent:%Ａ2") (6 "urn:gsp:adjacent:\u0025ZZ")
  (7 "p/%25%2F") (8 "urn:gsp:adjacent:\u00252F")
 }
 BIND(IRI(?raw) AS ?i) BIND(URI(?raw) AS ?u)
 BIND(BOUND(?i) AS ?b) BIND(COALESCE(?u,<urn:gsp:unbound>) AS ?c)
} ORDER BY ?n
'''
ADJACENT_VALID = {
    1: "urn:gsp:adjacent:%25%2F", 2: "urn:gsp:adjacent:%25%2f",
    7: "http://example.test/a/p/%25%2F", 8: "urn:gsp:adjacent:%2F",
}
CASES = ((REFERENCE, 12, REFERENCE_VALID), (ADJACENT, 8, ADJACENT_VALID))


def expected_rows(count, valid):
    def uri(value):
        return {"type": "uri", "value": value}

    def literal(value, datatype):
        return {"type": "literal", "value": str(value), "datatype": NS + datatype}

    rows = []
    for n in range(1, count + 1):
        row = {
            "n": literal(n, "integer"),
            "b": literal("true" if n in valid else "false", "boolean"),
            "c": uri(valid.get(n, "urn:gsp:unbound")),
        }
        if n in valid:
            row.update(i=uri(valid[n]), u=uri(valid[n]))
        rows.append(row)
    return rows


def exact(raw, count, valid):
    result = json.loads(raw.decode("utf-8", "strict"))
    assert result["head"]["vars"] == ["n", "i", "u", "b", "c"]
    assert result["results"]["bindings"] == expected_rows(count, valid), result


def inventory(catalog):
    return {str(p.relative_to(catalog)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in catalog.rglob("*") if p.is_file()}


def qualify(binary):
    with TemporaryDirectory(prefix="triplebit-iri-percent-") as temp:
        root = Path(temp)
        snapshot, catalog = root / "data.tb", root / "catalog"
        fixture = root / "data.nt"
        fixture.write_bytes(DATA)
        subprocess.run([binary, "build", fixture, snapshot], check=True, capture_output=True, timeout=15)
        before = hashlib.sha256(snapshot.read_bytes()).digest()
        for options in ([], ["--memory-mib", "1"]):
            for query, count, valid in CASES:
                raw = subprocess.run(
                    [binary, "query", snapshot, "-", "--format", "json", *options],
                    input=query.encode("utf-8"), capture_output=True, check=True, timeout=15
                ).stdout
                exact(raw, count, valid)
            assert hashlib.sha256(snapshot.read_bytes()).digest() == before

        subprocess.run([binary, "dataset-create", catalog], capture_output=True, check=True, timeout=15)
        before = inventory(catalog)
        assert "HEAD" in before
        with serving(str(binary), catalog, False, dataset=True, dataset_disk_reads=True) as url:
            opener = build_opener(ProxyHandler({}))
            for query, count, valid in CASES:
                req = Request(url + "/v1/sparql", data=query.encode("utf-8"), headers={
                    "Content-Type": "application/sparql-query",
                    "Accept": "application/sparql-results+json",
                }, method="POST")
                with opener.open(req, timeout=15) as response:
                    assert response.status == 200
                    assert response.headers.get_content_type() == "application/sparql-results+json"
                    raw = response.read(1_048_577)
                    assert len(raw) <= 1_048_576
                    exact(raw, count, valid)
        assert inventory(catalog) == before
    print("IRI percent lexical: 20 exact typed rows each, eager/disk/managed HTTP")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    qualify(parser.parse_args().binary.resolve())
