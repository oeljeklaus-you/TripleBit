"""Bounded SHACL1.0 sh:or leaf-disjunction, independent report oracle."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from shacl_calendar_reference import call, project, validate, RULES, term
from shacl_w3c_fixtures import compare_jena, XSD

RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
RDFS = "http://www.w3.org/2000/01/rdf-schema#"
STRING = f"<{XSD}string>"


def rdf_list(head, members):
    """Deterministic named list cells keep the native expected term exact."""
    return "\n".join(
        f"<{head if i == 0 else head + ':' + str(i)}> "
        f"<{RDF}first> {member}; <{RDF}rest> "
        f"<{head + ':' + str(i+1) if i + 1 < len(members) else RDF + 'nil'}> ."
        for i, member in enumerate(members)
    )


def fixture():
    # W3C §4.6.3 addresses: typed class resource OR xsd:string literal.
    # Add independent controls for shared reference lists, conjunctions,
    # node targets, four branches, deactivated branch and absent paths.
    shapes = f"""
      <urn:stringLeaf> sh:datatype {STRING} .
      <urn:addressLeaf> a sh:NodeShape; sh:class <urn:Address> .
      <urn:iriLeaf> sh:nodeKind sh:IRI .
      <urn:langLeaf> sh:datatype <{RDF}langString> .
      <urn:approvedLeaf> sh:class <urn:Address>, <urn:Approved>; sh:nodeKind sh:IRI .
      <urn:disabledLeaf> sh:datatype <{XSD}integer>; sh:deactivated true .
      <urn:addressRule> sh:targetNode <urn:person>, <urn:missing>; sh:path <urn:address>;
         sh:or <urn:addressOr>; sh:message "Address expected" .
      <urn:directRule> sh:targetNode "direct", <urn:typed>, <urn:bad>, {term('3', 'integer')};
         sh:or <urn:addressOr> .
      <urn:approvedRule> sh:targetNode <urn:person>; sh:path <urn:address>;
         sh:or <urn:approvedOr> .
      <urn:fourRule> sh:targetNode <urn:person>; sh:path <urn:address>;
         sh:or <urn:fourOr> .
      <urn:overlapRule> sh:targetNode <urn:person>; sh:path <urn:address>;
         sh:or <urn:overlapOr> .
      <urn:disabledRule> sh:targetNode <urn:person>; sh:path <urn:address>;
         sh:or <urn:disabledOr> .
      {rdf_list('urn:addressOr', ['<urn:stringLeaf>', '<urn:addressLeaf>'])}
      {rdf_list('urn:approvedOr', ['<urn:stringLeaf>', '<urn:approvedLeaf>'])}
      {rdf_list('urn:fourOr', ['<urn:stringLeaf>', '<urn:addressLeaf>', '<urn:iriLeaf>', '<urn:langLeaf>'])}
      {rdf_list('urn:overlapOr', ['<urn:addressLeaf>', '<urn:iriLeaf>'])}
      {rdf_list('urn:disabledOr', ['<urn:stringLeaf>', '<urn:disabledLeaf>'])}
    """
    data = f"""
      <urn:person> <urn:address> "street", <urn:typed>, <urn:subtyped>, <urn:bad>,
         <urn:unapproved>, "bonjour"@fr, {term('3','integer')} .
      <urn:typed> a <urn:Address>, <urn:Approved> .
      <urn:subtyped> a <urn:StreetAddress>, <urn:Approved> .
      <urn:StreetAddress> <{RDFS}subClassOf> <urn:Address> .
      <urn:bad> a <urn:Other> .
      <urn:unapproved> a <urn:Address> .
    """
    invalid_addr = ["<urn:bad>", '"bonjour"@fr', term("3", "integer")]
    inv_approved = invalid_addr + ["<urn:unapproved>"]
    exp = [
        *[("<urn:addressRule>", "<urn:person>", "<urn:address>", "or", v) for v in invalid_addr],
        *[("<urn:approvedRule>", "<urn:person>", "<urn:address>", "or", v) for v in inv_approved],
        ("<urn:fourRule>", "<urn:person>", "<urn:address>", "or", term("3", "integer")),
        *[("<urn:overlapRule>", "<urn:person>", "<urn:address>", "or", v)
          for v in ('"street"', '"bonjour"@fr', term("3", "integer"))],
        ("<urn:directRule>", "<urn:bad>", None, "or", "<urn:bad>"),
        ("<urn:directRule>", term("3", "integer"), None, "or", term("3", "integer")),
    ]
    return shapes, data, sorted(exp)


def shacl_or(binary, db, jena_home=None):
    shapes, data, expected = fixture()
    call(binary, db, "dataset-create")
    stale = json.loads(call(binary, db, "dataset-list", "--json").stdout)["version"]
    call(binary, db, "dataset-update", "-", body=f"""
      INSERT DATA {{
        {data}
        GRAPH <urn:archive> {{ <urn:bad> a <urn:Address>, <urn:Approved> . }}
        GRAPH {RULES} {{ {shapes} }}
        GRAPH <urn:blankData> {{
          <urn:blankFocus> <urn:address> _:badValue, _:goodValue .
          _:goodValue a <urn:Address> .
        }}
        GRAPH <urn:blankRules> {{
          <urn:blankRule> sh:targetNode <urn:blankFocus>; sh:path <urn:address>;
             sh:or ([ sh:datatype {STRING} ] [ sh:class <urn:Address> ]) .
        }}
        GRAPH <urn:live> {{ <urn:item> <urn:address> "street" . }}
        GRAPH <urn:liveRules> {{
          <urn:liveRule> sh:targetNode <urn:item>; sh:path <urn:address>; sh:or <urn:liveOr> .
          <urn:stringLeaf> sh:datatype {STRING} .
          <urn:addressLeaf> sh:class <urn:Address> .
          {rdf_list('urn:liveOr', ['<urn:stringLeaf>', '<urn:addressLeaf>'])}
        }}
      }}
    """)
    report = validate(binary, db, "DEFAULT", 3)
    assert project(report) == expected, (project(report), expected)
    heads = {
        "<urn:addressRule>": "<urn:addressOr>", "<urn:directRule>": "<urn:addressOr>",
        "<urn:approvedRule>": "<urn:approvedOr>", "<urn:fourRule>": "<urn:fourOr>",
        "<urn:overlapRule>": "<urn:overlapOr>",
    }
    for row in report["results"]:
        assert row["expected"] == heads[row["shape"]], row
        assert row.get("messages", []) == (['"Address expected"'] if row["shape"] == "<urn:addressRule>" else [])
        assert row["constraint"] == "or"  # no leaf findings
    if jena_home:
        with TemporaryDirectory() as tmp:
            shapes_path, data_path = Path(tmp) / "or-shapes.ttl", Path(tmp) / "or-data.ttl"
            shapes_path.write_text("@prefix sh: <http://www.w3.org/ns/shacl#> .\n" + shapes)
            data_path.write_text(data)
            compare_jena(jena_home, shapes_path, data_path, (False, expected))

    # A real anonymous RDF list/anonymous branch profile; expected head
    # and offending blank data value are original graph-scoped RDF terms.
    blank = json.loads(call(binary, db, "dataset-validate", "<urn:blankData>", "<urn:blankRules>", code=3).stdout)
    blank_disk = json.loads(call(binary, db, "dataset-validate", "<urn:blankData>", "<urn:blankRules>",
                                 "--graph-memory-mib", "8", code=3).stdout)
    assert blank == blank_disk and len(blank["results"]) == 1
    list_head = call(binary, db, "dataset-query", "-", "--graph", "<urn:blankRules>",
                     body="SELECT ?head WHERE { <urn:blankRule> sh:or ?head }").stdout.strip()
    bad_blank = call(binary, db, "dataset-query", "-", "--graph", "<urn:blankData>",
                     body="SELECT ?v WHERE { <urn:blankFocus> <urn:address> ?v FILTER NOT EXISTS { ?v a <urn:Address> } }").stdout.strip()
    assert list_head.startswith("_:") and bad_blank.startswith("_:")
    assert blank["results"] == [{"shape": "<urn:blankRule>", "focus": "<urn:blankFocus>",
                                 "path": "<urn:address>", "constraint": "or",
                                 "value": bad_blank, "expected": list_head}]

    def validate_live(code=0):
        a = json.loads(call(binary, db, "dataset-validate", "<urn:live>", "<urn:liveRules>", code=code).stdout)
        b = json.loads(call(binary, db, "dataset-validate", "<urn:live>", "<urn:liveRules>",
                            "--graph-memory-mib", "8", code=code).stdout)
        assert a == b and a["conforms"] == (code == 0)
        return a
    assert validate_live()["results"] == []
    # Guarded rollback checks only the selected data graph, not archive.
    head = (db / "HEAD").read_bytes()
    invalid = "<urn:bad>"  # has a valid Address type only in archived graph
    rejected = call(binary, db, "dataset-update", "-", "--validate", "<urn:live>", "<urn:liveRules>", code=3,
                    body=f"INSERT DATA {{ GRAPH <urn:live> {{ <urn:item> <urn:address> {invalid} }} "
                         "GRAPH <urn:other> { <urn:x> <urn:p> <urn:y> } }")
    assert (db / "HEAD").read_bytes() == head
    assert project(json.loads(rejected.stderr)) == [
        ("<urn:liveRule>", "<urn:item>", "<urn:address>", "or", invalid)]
    assert validate_live()["results"] == []
    pinned = call(binary, db, "dataset-validate", "<urn:live>", "<urn:liveRules>",
                  "--expect-version", stale, code=4)
    assert not pinned.stdout
    call(binary, db, "dataset-update", "-", "--validate", "<urn:live>", "<urn:liveRules>",
         body="INSERT DATA { GRAPH <urn:live> { <urn:item> <urn:address> <urn:ok> . "
              "<urn:ok> a <urn:Address> } }")
    assert (db / "HEAD").read_bytes() != head and validate_live()["results"] == []

    # Explicitly reject structural/profile exclusions. In particular,
    # deactivation cannot hide a malformed/unimplemented branch.
    common = f"<urn:a> sh:datatype {STRING} . <urn:b> sh:nodeKind sh:IRI ."
    rule = "<urn:badRule> sh:targetNode <urn:item>; sh:or <urn:list> ."
    good_list = rdf_list("urn:list", ["<urn:a>", "<urn:b>"])
    bad = [
        rule + common + rdf_list("urn:list", ["<urn:a>"]),
        rule + common + rdf_list("urn:list", ["<urn:a>", "<urn:a>"]),
        rule + common + rdf_list("urn:list", ["<urn:a>", "<urn:missingShape>"]),
        rule + common + rdf_list("urn:list", ["<urn:a>", '"literal"']),
        rule + common + f"<urn:list> <{RDF}first> <urn:a>; <{RDF}rest> <urn:list> .",
        rule + common + f"<urn:list> <{RDF}first> <urn:a> .",
        rule + common + good_list + " <urn:b> sh:targetNode <urn:item> .",
        rule + common + good_list + " <urn:b> sh:path <urn:p> .",
        rule + common + good_list + " <urn:b> sh:hasValue <urn:v> .",
        rule + common + good_list + " <urn:b> sh:minLength 1; sh:deactivated true .",
        rule + common + good_list + " <urn:b> sh:or <urn:list> .",
        rule + common + good_list + " <urn:badRule> sh:deactivated true . <urn:b> sh:minLength 1 .",
        rule + common + good_list + " <urn:badRule> sh:or <urn:otherList> .",
        f"<urn:badRule> sh:targetNode <urn:item>; sh:or <{RDF}nil> .",
        rule + common + "<urn:c> sh:class <urn:C> . <urn:d> sh:class <urn:D> . <urn:e> sh:class <urn:E> ."
        + rdf_list("urn:list", ["<urn:a>", "<urn:b>", "<urn:c>", "<urn:d>", "<urn:e>"]),
    ]
    call(binary, db, "dataset-update", "-", body="CREATE GRAPH <urn:badRules>")
    for i, invalid_shapes in enumerate(bad):
        call(binary, db, "dataset-update", "-", body=f"CLEAR GRAPH <urn:badRules>; "
             f"INSERT DATA {{ GRAPH <urn:badRules> {{ {invalid_shapes} }} }}")
        result = call(binary, db, "dataset-validate", "<urn:live>", "<urn:badRules>", code=1)
        assert not result.stdout and "unsupported or invalid SHACL shapes" in result.stderr, (i, result.stderr)
    head = (db / "HEAD").read_bytes()
    refused = call(binary, db, "dataset-update", "-", "--validate", "<urn:live>", "<urn:badRules>", code=1,
                   body="INSERT DATA { GRAPH <urn:other> { <urn:x> <urn:p> <urn:y> } }")
    assert not refused.stdout and (db / "HEAD").read_bytes() == head

    # 128 successful 64KiB values × two leaf checks = exactly 16MiB.
    # The last focus is lexically after all others. Increase only that
    # value by one byte: branch 1 conforms but branch 2 exceeds budget,
    # and the guard MUST fail rather than short-circuit the disjunction.
    long = '"' + "x" * 65534 + '"'
    longer = '"' + "x" * 65535 + '"'
    assert len(long) == 65536 and len(longer) == 65537
    nodes = " ".join(f"<urn:b:{i}>" for i in range(127)) + " <urn:zz>"
    call(binary, db, "dataset-update", "-", body=f"""
      INSERT DATA {{ GRAPH <urn:budgetRules> {{
        <urn:budgetRule> sh:targetSubjectsOf <urn:budget>; sh:path <urn:budget>; sh:or <urn:budgetOr> .
        <urn:literalLeaf> sh:nodeKind sh:Literal . <urn:budgetString> sh:datatype {STRING} .
        {rdf_list('urn:budgetOr', ['<urn:literalLeaf>', '<urn:budgetString>'])}
      }} }};
      INSERT {{ GRAPH <urn:budget> {{ ?s <urn:budget> {long} }} }}
      WHERE {{ VALUES ?s {{ {nodes} }} }}
    """)
    for memory in ([], ["--graph-memory-mib", "8"]):
        ok = json.loads(call(binary, db, "dataset-validate", "<urn:budget>", "<urn:budgetRules>", *memory).stdout)
        assert ok["conforms"] and not ok["results"]
    head = (db / "HEAD").read_bytes()
    before = call(binary, db, "dataset-update", "-", "--validate", "<urn:budget>", "<urn:budgetRules>", code=1,
                  body=f"DELETE DATA {{ GRAPH <urn:budget> {{ <urn:zz> <urn:budget> {long} }} }}; "
                       f"INSERT DATA {{ GRAPH <urn:budget> {{ <urn:zz> <urn:budget> {longer} }} "
                       "GRAPH <urn:other> { <urn:x> <urn:p> <urn:y> } }")
    assert not before.stdout and "numeric checks exceed the supported byte budget" in before.stderr
    assert (db / "HEAD").read_bytes() == head
    print(f"SHACL sh:or: {len(expected)} exact findings, {len(bad)} invalid profiles, graph scope, guard and all-branch lexical budget")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--jena-home", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        shacl_or(args.binary.resolve(), Path(temp) / "or", args.jena_home)
