"""Bounded SHACL xsd:dateTimeStamp lexical profile and exact Jena reference."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from shacl_calendar_reference import call, project, validate, RULES, term
from shacl_w3c_fixtures import compare_jena, XSD


SHAPE = "<urn:stampRule>"
PATH = "<urn:stamp>"
TYPE = f"<{XSD}dateTimeStamp>"
# Independent XSD 1.1 lexical expectations within the documented bounded
# years; no datetime library or engine numeric conversion is used.
VALID = (
    "0001-01-01T00:00:00Z", "9999-12-31T24:00:00Z",
    "2000-02-29T23:59:59.123456789012345678901Z",
    "2024-02-29T24:00:00.000+14:00", "2026-12-24T00:00:00-14:00",
    "2026-12-25T00:00:00+05:30", "2026-12-25T00:00:00-00:00",
    "2026-12-25T00:00:00+00:00", r"\t 2026-12-25T00:00:00Z \n",
    r"\u0032026-12-25T00:00:00Z",
)
INVALID = (
    "", "2026-12-25T00:00:00", "2023-02-29T00:00:00Z",
    "1900-02-29T00:00:00Z", "2024-04-31T00:00:00Z",
    "2024-00-01T00:00:00Z", "2024-13-01T00:00:00Z",
    "2024-12-00T00:00:00Z", "2024-12-32T00:00:00Z",
    "2024-02-29T24:01:00Z", "2024-02-29T24:00:00.001Z",
    "2024-02-29T23:59:60Z", "2024-02-29T00:00:00+14:01",
    "2024-02-29T00:00:00-14:01", "2024-02-29T00:00:00+00:60",
    "2024-02-29T00:00:00+15:00", "2024-02-29T00:00:00+1:00",
    "2024-02-29t00:00:00Z", "2024-02-29T00:00:00z",
    "2024-02-29T00:00:00.Z", "2024-02-29T00:00:00 Z",
    "2024-2-29T00:00:00Z", "2024-02-29T0:00:00Z",
)
# These are valid XSD 1.1 years but deliberately outside TripleBit's
# existing bounded-calendar profile, not claimed to be ill-typed XSD.
WIDE = ("0000-02-29T00:00:00Z", "-0004-02-29T00:00:00Z",
        "10000-01-01T00:00:00Z", "100000000000000000000-01-01T00:00:00Z")


def stamp(value):
    return term(value, "dateTimeStamp")


def fixture():
    shapes = f"{SHAPE} sh:targetSubjectsOf {PATH}; sh:path {PATH}; sh:datatype {TYPE} ."
    terms = [(stamp(v), True) for v in VALID] + [(stamp(v), False) for v in INVALID]
    terms += [(term("2026-12-25T00:00:00Z"), False), (term("2026-12-25", "date"), False),
              ('"2026-12-25T00:00:00Z"', False), ('"2026-12-25T00:00:00Z"@en', False),
              ("<urn:timestamp>", False)]
    data, expected = [], []
    for i, (value, conforms) in enumerate(terms):
        focus = f"<urn:stamp:item:{i}>"
        data.append(f"{focus} {PATH} {value} .")
        if not conforms:
            expected.append((SHAPE, focus, PATH, "datatype", value))
    return shapes, "\n".join(data), sorted(expected)


def shacl_timestamp(binary, db, jena_home=None):
    shapes, data, expected = fixture()
    # Jena 5.4.0 aborts while reading the valid 21-digit fractional
    # lexical. Keep its original anchor in native testing, and use a
    # separately identified comparable fixture with the 3-digit form.
    assert data.count("123456789012345678901") == 1
    reference_data = data.replace("123456789012345678901", "123")
    wide = "\n".join(f"<urn:wide:{i}> {PATH} {stamp(value)} ." for i, value in enumerate(WIDE))
    expected_wide = sorted((SHAPE, f"<urn:wide:{i}>", PATH, "datatype", stamp(value))
                           for i, value in enumerate(WIDE))
    call(binary, db, "dataset-create")
    stale = json.loads(call(binary, db, "dataset-list", "--json").stdout)["version"]
    call(binary, db, "dataset-update", "-", body=f"""
      INSERT DATA {{
        {data}
        GRAPH <urn:outside> {{ {wide} }}
        GRAPH <urn:reference> {{ {reference_data} }}
        GRAPH <urn:live> {{ <urn:item> {PATH} {stamp(VALID[0])} }}
        GRAPH {RULES} {{ {shapes} }}
      }}
    """)
    report = validate(binary, db, "DEFAULT", 3)
    assert project(report) == expected, (project(report), expected)
    assert all(row["expected"] == TYPE for row in report["results"])
    assert project(validate(binary, db, "<urn:outside>", 3)) == expected_wide
    assert project(validate(binary, db, "<urn:reference>", 3)) == expected
    assert validate(binary, db, "<urn:live>", 0)["results"] == []
    if jena_home:
        with TemporaryDirectory() as tmp:
            shapes_path, data_path = Path(tmp) / "stamp-shapes.ttl", Path(tmp) / "stamp-data.ttl"
            shapes_path.write_text("@prefix sh: <http://www.w3.org/ns/shacl#> .\n" + shapes)
            data_path.write_text(reference_data)
            compare_jena(jena_home, shapes_path, data_path, (False, expected))

    # Direct node-level literal target exact identity and value/path report.
    invalid = stamp("2026-12-25T00:00:00")  # missing explicit zone
    call(binary, db, "dataset-update", "-", body=f"""
      INSERT DATA {{ GRAPH <urn:nodeRules> {{
        <urn:direct> sh:targetNode {invalid}; sh:datatype {TYPE} .
      }} }}
    """)
    direct = json.loads(call(binary, db, "dataset-validate", "<urn:live>", "<urn:nodeRules>", code=3).stdout)
    direct_disk = json.loads(call(binary, db, "dataset-validate", "<urn:live>", "<urn:nodeRules>",
                                  "--graph-memory-mib", "8", code=3).stdout)
    assert direct == direct_disk and project(direct) == [("<urn:direct>", invalid, None, "datatype", invalid)]
    assert direct["results"][0]["expected"] == TYPE
    if jena_home:
        with TemporaryDirectory() as tmp:
            shapes_path, data_path = Path(tmp) / "stamp-direct-shapes.ttl", Path(tmp) / "stamp-direct-data.ttl"
            shapes_path.write_text("@prefix sh: <http://www.w3.org/ns/shacl#> .\n"
                                   f"<urn:direct> sh:targetNode {invalid}; sh:datatype {TYPE} .")
            data_path.write_text("")
            compare_jena(jena_home, shapes_path, data_path,
                         (False, [("<urn:direct>", invalid, None, "datatype", invalid)]))
    head = (db / "HEAD").read_bytes()
    rejected = call(binary, db, "dataset-update", "-", "--validate", "<urn:live>", RULES, code=3,
                    body=f"INSERT DATA {{ GRAPH <urn:live> {{ <urn:item> {PATH} {invalid} }} "
                         "GRAPH <urn:other> { <urn:x> <urn:p> <urn:y> } }")
    assert (db / "HEAD").read_bytes() == head
    assert project(json.loads(rejected.stderr)) == [(SHAPE, "<urn:item>", PATH, "datatype", invalid)]
    assert validate(binary, db, "<urn:live>", 0)["results"] == []
    stale_result = call(binary, db, "dataset-validate", "<urn:live>", RULES, "--expect-version", stale, code=4)
    assert not stale_result.stdout
    call(binary, db, "dataset-update", "-", "--validate", "<urn:live>", RULES,
         body=f"INSERT DATA {{ GRAPH <urn:live> {{ <urn:item> {PATH} {stamp(VALID[3])} }} }}")
    assert (db / "HEAD").read_bytes() != head
    assert validate(binary, db, "<urn:live>", 0)["results"] == []

    # 256 successful 64 KiB lexical checks consume exactly the shared
    # 16 MiB calendar/numeric/float budget, 257th refuses publication.
    long = stamp("2026-12-25T00:00:00." +
                 "0" * (65536 - len(stamp("2026-12-25T00:00:00.Z"))) + "Z")
    assert len(long) == 65536
    nodes = " ".join(f"<urn:b:{i}>" for i in range(256))
    call(binary, db, "dataset-update", "-", body=f"""
      INSERT {{ GRAPH <urn:budget> {{ ?s {PATH} {long} }} }}
      WHERE {{ VALUES ?s {{ {nodes} }} }}
    """)
    assert validate(binary, db, "<urn:budget>", 0)["results"] == []
    head = (db / "HEAD").read_bytes()
    over = call(binary, db, "dataset-update", "-", "--validate", "<urn:budget>", RULES, code=1,
                body=f"INSERT DATA {{ GRAPH <urn:budget> {{ <urn:over> {PATH} {long} }} "
                     "GRAPH <urn:other> { <urn:x> <urn:p> <urn:y> } }")
    assert not over.stdout and "numeric checks exceed the supported byte budget" in over.stderr
    assert (db / "HEAD").read_bytes() == head
    print(f"SHACL dateTimeStamp: {len(expected)} comparable findings, {len(WIDE)} out-of-profile years, "
          "direct literal target, graph scope, rollback and 16MiB budget")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--jena-home", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        shacl_timestamp(args.binary.resolve(), Path(temp) / "timestamp", args.jena_home)
