"""SHACL float/double datatype-only lexical profile, exact native/Jena oracle."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from shacl_calendar_reference import call, project, validate, RULES, term
from shacl_w3c_fixtures import compare_jena, XSD


# RDF 1.1 / XSD 1.1 float/double lexical rules, not a Python or native float parser.
VALID = ("0", "-0", "+0", "12", "1.", ".5", "-.5", "+001.000E-02",
         "1e999", "-1e-999", "INF", "-INF", "NaN", r"\t 1.2e3 \n", r"\u0031.5")
INVALID_BEFORE_INF = ("", " ", ".", "+", "-", "1e", "1e+", "1e.2", "1.2.3", "1 2")
INVALID_AFTER_INF = ("inf", "Infinity", "nan", "-NaN", "0x1p0", "1f", "１２", r"1\t2")


def fixture():
    shapes, data, expected = [], [], []
    for kind, other in (("float", "double"), ("double", "float")):
        shape = f"<urn:shape:{kind}>"
        path = f"<urn:{kind}>"
        datatype = f"<{XSD}{kind}>"
        shapes.append(f"{shape} sh:targetSubjectsOf {path}; sh:path {path}; sh:datatype {datatype} .")
        # Keep the original fixture subject indices, including +INF at
        # index 25, so the preliminary XSD 1.0 oracle is auditable.
        terms = [(term(v, kind), True) for v in VALID]
        terms += [(term(v, kind), False) for v in INVALID_BEFORE_INF]
        terms.append((term("+INF", kind), True))
        terms += [(term(v, kind), False) for v in INVALID_AFTER_INF]
        terms += [(term("1.0", other), False), (term("1.0", "decimal"), False),
                  ('"1.0"', False), ('"1.0"@en', False), ("<urn:num>", False)]
        for i, (value, conforms) in enumerate(terms):
            focus = f"<urn:item:{kind}:{i}>"
            data.append(f"{focus} {path} {value} .")
            if not conforms:
                expected.append((shape, focus, path, "datatype", value))
    node = "<urn:node>"
    literal = term("no", "float")
    shapes.append(f"{node} sh:targetNode {literal}; sh:datatype <{XSD}float> .")
    expected.append((node, literal, None, "datatype", literal))
    return "\n".join(shapes), "\n".join(data), sorted(expected)


def shacl_floating(binary, db, jena_home=None):
    shapes, data, expected = fixture()
    call(binary, db, "dataset-create")
    stale = json.loads(call(binary, db, "dataset-list", "--json").stdout)["version"]
    call(binary, db, "dataset-update", "-", body=f"""
      INSERT DATA {{
        {data}
        GRAPH <urn:archive> {{ <urn:irrelevant> <urn:float> "broken"^^<{XSD}float> }}
        GRAPH <urn:live> {{ <urn:live:item> <urn:float> "1e999"^^<{XSD}float> }}
        GRAPH {RULES} {{ {shapes} }}
      }}
    """)
    # Node literal target is intentionally checked in every graph; only
    # relationship targets from the selected graph contribute other findings.
    report = validate(binary, db, "DEFAULT", 3)
    assert project(report) == expected, (project(report), expected)
    for row in report["results"]:
        datatype = "double" if row["shape"] == "<urn:shape:double>" else "float"
        assert row["expected"] == f"<{XSD}{datatype}>"
    assert project(validate(binary, db, "<urn:live>", 3)) == [
        ("<urn:node>", term("no", "float"), None, "datatype", term("no", "float"))]
    if jena_home:
        with TemporaryDirectory() as tmp:
            shapes_path, data_path = Path(tmp) / "floating-shapes.ttl", Path(tmp) / "floating-data.ttl"
            shapes_path.write_text("@prefix sh: <http://www.w3.org/ns/shacl#> .\n" + shapes)
            data_path.write_text(data)
            compare_jena(jena_home, shapes_path, data_path, (False, expected))

    # Reinstall valid property rules only. A rejected update with an invalid
    # literal must not publish even its unrelated graph insertion.
    call(binary, db, "dataset-update", "-", body=f"""
      DELETE WHERE {{ GRAPH {RULES} {{ <urn:node> ?p ?o }} }}
    """)
    assert validate(binary, db, "<urn:live>", 0)["results"] == []
    version = json.loads(call(binary, db, "dataset-list", "--json").stdout)["version"]
    assert version != stale
    head = (db / "HEAD").read_bytes()
    rejected = call(binary, db, "dataset-update", "-", "--validate", "<urn:live>", RULES, code=3,
                    body=f'INSERT DATA {{ GRAPH <urn:live> {{ <urn:live:item> <urn:float> "nan"^^<{XSD}float> }}'
                         ' GRAPH <urn:other> { <urn:x> <urn:p> <urn:y> } }')
    assert (db / "HEAD").read_bytes() == head
    assert project(json.loads(rejected.stderr)) == [
        ("<urn:shape:float>", "<urn:live:item>", "<urn:float>", "datatype", term("nan", "float"))]
    assert validate(binary, db, "<urn:live>", 0)["results"] == []
    stale_result = call(binary, db, "dataset-validate", "<urn:live>", RULES, "--expect-version", stale, code=4)
    assert not stale_result.stdout
    call(binary, db, "dataset-update", "-", "--validate", "<urn:live>", RULES,
         body=f'INSERT DATA {{ GRAPH <urn:live> {{ <urn:live:item> <urn:float> "+INF"^^<{XSD}float> }} }}')
    assert (db / "HEAD").read_bytes() != head
    assert validate(binary, db, "<urn:live>", 0)["results"] == []
    # Exactly 16 MiB across successful datatype-only checks. The next row
    # must fail before allocating/copying its lexical form; HEAD stays pinned.
    long = term("1." + "0" * (65536 - len(term("1.", "double"))), "double")
    assert len(long) == 65536
    nodes = " ".join(f"<urn:b:{i}>" for i in range(256))
    call(binary, db, "dataset-update", "-", body=f"""
      INSERT {{ GRAPH <urn:budget> {{ ?s <urn:double> {long} }} }}
      WHERE {{ VALUES ?s {{ {nodes} }} }}
    """)
    assert validate(binary, db, "<urn:budget>", 0)["results"] == []
    head = (db / "HEAD").read_bytes()
    over = call(binary, db, "dataset-update", "-", "--validate", "<urn:budget>", RULES, code=1,
                body=f"INSERT DATA {{ GRAPH <urn:budget> {{ <urn:over> <urn:double> {long} }} "
                     "GRAPH <urn:other> { <urn:x> <urn:p> <urn:y> } }")
    assert not over.stdout and "numeric checks exceed the supported byte budget" in over.stderr
    assert (db / "HEAD").read_bytes() == head
    print(f"SHACL float/double exact lexical profile: {len(expected)} violations, graph scope, rollback and 16MiB budget")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--jena-home", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        shacl_floating(args.binary.resolve(), Path(temp) / "floating", args.jena_home)
