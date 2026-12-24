"""Compare bounded acyclic nested sh:property checks with Apache Jena."""
import argparse
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from shacl_w3c_fixtures import project_jena_report
from shacl_w3c_paths import run

PREFIX = "PREFIX sh: <http://www.w3.org/ns/shacl#> "
RULES = """
<urn:order> sh:targetNode <urn:po> ; sh:property <urn:shipment> .
<urn:shipment> sh:path <urn:hasShipment> ; sh:property <urn:container> .
<urn:container> sh:path <urn:hasContainer> ; sh:property <urn:bl> ;
    sh:minCount 1 .
<urn:bl> sh:path <urn:bill> ; sh:minCount 1 ; sh:severity sh:Warning .
<urn:directRoot> sh:targetNode <urn:directPo> ; sh:property <urn:direct> .
<urn:direct> a sh:PropertyShape ; sh:path <urn:hasShipment> ; sh:property <urn:directCI> .
<urn:directCI> sh:path <urn:invoice> ; sh:minCount 1 .
<urn:disabledRoot> sh:targetNode <urn:ignored> ; sh:property <urn:disabled> .
<urn:disabled> a sh:PropertyShape ; sh:path <urn:hasShipment> ;
    sh:property <urn:directCI> ; sh:deactivated true .
<urn:emptyRoot> sh:targetNode <urn:absent> ; sh:property <urn:no-values> .
<urn:no-values> a sh:PropertyShape ; sh:path <urn:hasShipment> ;
    sh:property <urn:directCI> .
"""
DATA = """
<urn:po> <urn:hasShipment> <urn:batch> .
<urn:batch> <urn:hasContainer> <urn:container1> .
<urn:directPo> <urn:hasShipment> <urn:directBatch> .
<urn:ignored> <urn:hasShipment> <urn:ignoredBatch> .
"""
MISSING = [("<urn:bl>", "<urn:container1>", "<urn:bill>", "minCount", None),
           ("<urn:directCI>", "<urn:directBatch>", "<urn:invoice>", "minCount", None)]
FIX = "<urn:container1> <urn:bill> <urn:BOL> . <urn:directBatch> <urn:invoice> <urn:CI> ."
CASES = {"missing": (DATA, MISSING), "fixed": (DATA + FIX, []),
         "missing-parent-value": (DATA.replace("<urn:batch> <urn:hasContainer> <urn:container1> .", ""),
            [("<urn:container>", "<urn:batch>", "<urn:hasContainer>", "minCount", None), MISSING[1]])}

def check_budget(binary, root):
    """Nested work counts against the same 4096 distinct focus-check cap."""
    db = root / "budget"
    run(binary, "dataset-create", db)
    rules = """
      <urn:root> sh:targetNode <urn:hub> ; sh:property <urn:outer> .
      <urn:outer> sh:path <urn:edge> ; sh:property <urn:inner> .
      <urn:inner> sh:path <urn:required> ; sh:minCount 0 .
    """
    edges = " ".join(f"<urn:hub> <urn:edge> <urn:child:{i}> ." for i in range(4095))
    run(binary, "dataset-update", db, "-", stdin=PREFIX + "INSERT DATA { " + edges +
        " GRAPH <urn:rules> { " + rules + " } }")
    for reader in ((), ("--graph-memory-mib", "1")):
        assert json.loads(run(binary, "dataset-validate", db, "DEFAULT", "<urn:rules>", *reader))["conforms"]
    before = run(binary, "dataset-export", db, "nquads")
    head = (db / "HEAD").read_bytes()
    result = subprocess.run([binary, "dataset-update", db, "-", "--validate", "DEFAULT", "<urn:rules>"],
        input="INSERT DATA { <urn:hub> <urn:edge> <urn:overflow> }", text=True, capture_output=True, timeout=30)
    assert result.returncode == 1 and "SHACL property checks exceed the supported budget" in result.stderr, result
    assert (db / "HEAD").read_bytes() == head and run(binary, "dataset-export", db, "nquads") == before
    print("nested budget: 4096 distinct checks accepted; overflow guard rejected without publication")




def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("jena_home", type=Path)
    args = parser.parse_args()
    binary, home = args.binary.resolve(), args.jena_home.resolve()
    with TemporaryDirectory(prefix="triplebit-shacl-nested-property-") as work:
        root = Path(work)
        shapes = root / "shapes.ttl"
        shapes.write_text("@prefix sh: <http://www.w3.org/ns/shacl#> .\n" + RULES)
        for name, (data, expected) in CASES.items():
            fixture = root / (name + ".ttl")
            fixture.write_text(data)
            want = (not expected, sorted(expected))
            reference = subprocess.run(["java", "--class-path", str(home / "lib" / "*"),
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

        # The SHACL 1.0 PropertyConstraintComponent validates each value
        # node of the parent property shape. Jena 5.4.0 differs for directly
        # targeted nested property shapes (it reports the original focus).
        # Preserve the discrepancy explicitly, not a false agreement claim.
        direct_rules = """
        <urn:outer> a sh:PropertyShape ; sh:targetNode <urn:po>, <urn:absent> ;
            sh:path <urn:hasShipment> ; sh:property <urn:inner> .
        <urn:inner> sh:path <urn:invoice> ; sh:minCount 1 .
        """
        direct_data = "<urn:po> <urn:hasShipment> <urn:batch> ."
        shapes.write_text("@prefix sh: <http://www.w3.org/ns/shacl#> .\n" + direct_rules)
        fixture = root / "direct-root.ttl"
        fixture.write_text(direct_data)
        reference = subprocess.run(["java", "--class-path", str(home / "lib" / "*"),
            Path(__file__).with_name("ShaclReference.java"), shapes, fixture],
            text=True, capture_output=True, timeout=45)
        assert reference.returncode == 0, reference.stderr
        jena_want = (False, sorted(("<urn:inner>", focus, "<urn:invoice>", "minCount", None)
                                   for focus in ("<urn:po>", "<urn:absent>")))
        assert project_jena_report(reference.stdout) == jena_want, reference.stdout
        db = root / "direct-root"
        run(binary, "dataset-create", db)
        run(binary, "dataset-update", db, "-", stdin=PREFIX + "INSERT DATA { " + direct_data +
            " GRAPH <urn:rules> { " + direct_rules + " } }")
        for reader in ((), ("--graph-memory-mib", "1")):
            got = json.loads(run(binary, "dataset-validate", db, "DEFAULT", "<urn:rules>", *reader, code=3))
            rows = [(r["shape"], r["focus"], r["path"], r["constraint"], r.get("value")) for r in got["results"]]
            assert not got["conforms"] and rows == [("<urn:inner>", "<urn:batch>", "<urn:invoice>", "minCount", None)], got
        run(binary, "dataset-update", db, "-", stdin="INSERT DATA { <urn:batch> <urn:invoice> <urn:CI> }")
        assert json.loads(run(binary, "dataset-validate", db, "DEFAULT", "<urn:rules>"))["conforms"]
        print("direct-root: SHACL 1.0 value-node semantics verified; Jena 5.4.0 reports original foci instead")
        check_budget(binary, root)


if __name__ == "__main__":
    main()
