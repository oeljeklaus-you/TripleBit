"""Compare explicit RDFS class/SHACL shape dual declarations with Jena."""
import argparse
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from shacl_w3c_fixtures import project_jena_report
from shacl_w3c_paths import run

PREFIX = "PREFIX sh: <http://www.w3.org/ns/shacl#> PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#> "
RULES = """
<urn:Order> a rdfs:Class, sh:NodeShape ;
    sh:targetNode <urn:direct> ; sh:property <urn:required> .
<urn:required> sh:path <urn:reference> ; sh:minCount 1 .
<urn:Batch> a sh:PropertyShape, rdfs:Class ; sh:path <urn:quantity> ; sh:minCount 1 .
<urn:Disabled> a sh:NodeShape, rdfs:Class ; sh:deactivated true ;
    sh:property <urn:required> .
"""
DATA = """
<urn:SpecialOrder> rdfs:subClassOf <urn:Order> .
<urn:direct> a <urn:Order> ; <urn:reference> <urn:value> .
<urn:child> a <urn:SpecialOrder>, <urn:Order> .
<urn:batch> a <urn:Batch> .
<urn:disabled> a <urn:Disabled> .
<urn:other> a <urn:SomethingElse> .
"""
MISSING = [("<urn:required>", "<urn:child>", "<urn:reference>", "minCount", None),
           ("<urn:Batch>", "<urn:batch>", "<urn:quantity>", "minCount", None)]
FIX = "<urn:child> <urn:reference> <urn:value> . <urn:batch> <urn:quantity> 2 ."
CASES = {"missing": (DATA, MISSING), "fixed": (DATA + FIX, [])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("jena_home", type=Path)
    args = parser.parse_args()
    binary, jena_home = args.binary.resolve(), args.jena_home.resolve()
    with TemporaryDirectory(prefix="triplebit-shacl-implicit-class-") as work:
        root = Path(work)
        ttl_prefix = "@prefix sh: <http://www.w3.org/ns/shacl#> .\n@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
        shapes = root / "shapes.ttl"
        shapes.write_text(ttl_prefix + RULES)
        for name, (data, expected) in CASES.items():
            fixture = root / (name + ".ttl")
            fixture.write_text(ttl_prefix + data)
            want = (not expected, sorted(expected))
            reference = subprocess.run(["java", "--class-path", str(jena_home / "lib" / "*"),
                Path(__file__).with_name("ShaclReference.java"), shapes, fixture],
                text=True, capture_output=True, timeout=45)
            assert reference.returncode == 0, reference.stderr
            assert project_jena_report(reference.stdout) == want, reference.stdout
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
            print(f"{name}: eager and disk readers agree with Jena ({len(expected)} violations)")


if __name__ == "__main__":
    main()
