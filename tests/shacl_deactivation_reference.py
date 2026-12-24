"""Check the explicit SHACL 1.0 deactivation slice against Apache Jena."""
import argparse
import json
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from shacl_w3c_fixtures import project_jena_report, TERM, SH, XSD
from shacl_w3c_paths import run

PREFIX = "PREFIX sh: <http://www.w3.org/ns/shacl#>\n"
RULES = """
<urn:disabled-parent> a sh:NodeShape ; sh:targetNode <urn:missing> ;
  sh:deactivated true ; sh:class <urn:MissingClass> ; sh:property <urn:active-child> ; sh:message "Disabled parent" ; sh:severity sh:Info .
<urn:active-child> sh:path <urn:must> ; sh:targetNode <urn:independent> ;
  sh:deactivated false ; sh:minCount 1 ; sh:name "Required"@en, "必填"@zh ;
  sh:description "A value must really exist" ; sh:order 1.5 ; sh:defaultValue <urn:present> ;
  sh:message "Required"@en, "必填"@zh ; sh:severity sh:Warning .
<urn:closed-rule> sh:targetNode <urn:closed> ; sh:closed true ; sh:property <urn:disabled-child> ;
  sh:message "Unexpected property" ; sh:severity <urn:custom:severity> .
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
            reference = subprocess.run(["java", "--class-path", str(jena_home / "lib" / "*"),
                Path(__file__).with_name("ShaclReference.java"), shapes, fixture],
                text=True, capture_output=True, timeout=45)
            assert reference.returncode == 0, reference.stderr
            assert project_jena_report(reference.stdout) == want
            fields = {}
            pred = re.compile(rf'^({TERM})\s+<{re.escape(SH)}(sourceShape|resultMessage|resultSeverity)>\s+({TERM})\s+\.', re.M)
            for subject, predicate, term in pred.findall(reference.stdout):
                fields.setdefault(subject, {}).setdefault(predicate, []).append(term.removesuffix(f'^^<{XSD}string>'))
            messages = {r["sourceShape"][0]: sorted(r.get("resultMessage", []))
                        for r in fields.values() if "sourceShape" in r}
            expected_messages = {"<urn:active-child>": ['"Required"@en', '"必填"@zh'],
                                 "<urn:closed-rule>": ['"Unexpected property"']}
            assert messages == {shape: expected_messages[shape] for shape, *_ in expected}
            severities = {r["sourceShape"][0]: r["resultSeverity"][0]
                          for r in fields.values() if "sourceShape" in r}
            assert severities == {shape: {"<urn:active-child>": f"<{SH}Warning>",
                 "<urn:closed-rule>": "<urn:custom:severity>"}[shape] for shape, *_ in expected}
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
                assert {r["shape"]: r["messages"] for r in got["results"]} == messages, (name, reader, got)
                assert {r["shape"]: r["severity"] for r in got["results"]} == severities, (name, reader, got)
            print(f"{name}: eager and disk readers agree with Jena on findings, explicit messages and severity")


if __name__ == "__main__":
    main()
