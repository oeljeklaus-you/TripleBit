"""Check the explicit SHACL 1.0 deactivation slice against Apache Jena."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from shacl_w3c_fixtures import compare_jena
from shacl_w3c_paths import run

PREFIX = "PREFIX sh: <http://www.w3.org/ns/shacl#>\n"
RULES = """
<urn:disabled-parent> a sh:NodeShape ; sh:targetNode <urn:missing> ;
  sh:deactivated true ; sh:class <urn:MissingClass> ; sh:property <urn:active-child> .
<urn:active-child> sh:path <urn:must> ; sh:targetNode <urn:independent> ;
  sh:deactivated false ; sh:minCount 1 ; sh:name "Required"@en, "必填"@zh ;
  sh:description "A value must really exist" ; sh:order 1.5 ; sh:defaultValue <urn:present> .
<urn:closed-rule> sh:targetNode <urn:closed> ; sh:closed true ; sh:property <urn:disabled-child> .
<urn:disabled-child> sh:path <urn:allowed> ; sh:targetNode <urn:missing> ;
  sh:deactivated true ; sh:minCount 2 .
"""
BASE = "<urn:closed> <urn:allowed> <urn:value> .\n"
MISSING = ("<urn:active-child>", "<urn:independent>", "<urn:must>", "minCount", None)
CLOSED = ("<urn:closed-rule>", "<urn:closed>", "<urn:unexpected>", "closed", "<urn:bad>")
CASES = {
    "conforming": (BASE + "<urn:independent> <urn:must> <urn:present> .\n", []),
    "independent-target": (BASE, [MISSING]),
    "closed-parent": (BASE + "<urn:closed> <urn:unexpected> <urn:bad> .\n", [MISSING, CLOSED]),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("jena_home", type=Path)
    args = parser.parse_args()
    binary, jena_home = args.binary.resolve(), args.jena_home.resolve()
    with TemporaryDirectory(prefix="triplebit-shacl-deactivated-") as work:
        root = Path(work)
        shapes = root / "shapes.ttl"
        shapes.write_text("@prefix sh: <http://www.w3.org/ns/shacl#> .\n" + RULES)
        for name, (data, expected) in CASES.items():
            fixture = root / (name + ".ttl")
            fixture.write_text(data)
            want = (not expected, sorted(expected))
            compare_jena(jena_home, shapes, fixture, want)
            db = root / name
            run(binary, "dataset-create", db)
            run(binary, "dataset-update", db, "-", stdin=PREFIX + "INSERT DATA { " + data +
                " GRAPH <urn:rules> { " + RULES + " } }")
            for reader in ((), ("--graph-memory-mib", "1")):
                got = json.loads(run(binary, "dataset-validate", db, "DEFAULT", "<urn:rules>", *reader,
                                     code=0 if not expected else 3))
                rows = sorted((r["shape"], r["focus"], r["path"], r["constraint"], r.get("value"))
                              for r in got["results"])
                assert (got["conforms"], rows) == want, (name, reader, got)
            print(f"{name}: eager and disk reader agree with the reference")


if __name__ == "__main__":
    main()
