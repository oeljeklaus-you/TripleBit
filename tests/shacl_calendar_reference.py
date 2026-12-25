"""Exact SHACL calendar range/datatype checks; optional independent Jena reference."""
import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from shacl_w3c_fixtures import compare_jena, XSD

PREFIX = "PREFIX sh: <http://www.w3.org/ns/shacl#> "
RULES = "<urn:rules>"


def term(value, kind="dateTime"):
    return f'"{value}"^^<{XSD}{kind}>'


def call(binary, db, command, *args, body=None, code=0):
    result = subprocess.run([binary, command, db, *args], input=PREFIX + body if body else None,
                            capture_output=True, text=True, timeout=45)
    assert result.returncode == code, (command, args, result.returncode, result.stderr)
    return result


def project(report):
    return sorted((r["shape"], r["focus"], r["path"], r["constraint"], r["value"])
                  for r in report["results"])


def validate(binary, db, data, code):
    eager = json.loads(call(binary, db, "dataset-validate", data, RULES, code=code).stdout)
    disk = json.loads(call(binary, db, "dataset-validate", data, RULES,
                           "--graph-memory-mib", "8", code=code).stdout)
    assert eager == disk and eager["conforms"] == (code == 0)
    return eager


def shacl_calendar(binary, db, jena_home=None):
    low = term("2026-12-25T00:00:00Z")
    high = term("2026-12-26T00:00:00Z")
    before = term("2026-12-24T23:59:59Z")
    after = term("2026-12-26T00:00:01Z")
    equal_offset = term("2026-12-25T08:00:00+08:00")
    equal_max = term("2026-12-25T19:00:00-05:00")
    shapes = f"""
      <urn:window> sh:targetNode <urn:item>; sh:path <urn:p>;
          sh:datatype <{XSD}dateTime>; sh:minInclusive {low}; sh:maxExclusive {high} .
      <urn:strict> sh:targetObjectsOf <urn:q>; sh:minExclusive {low}; sh:maxInclusive {high} .
      <urn:missing> sh:targetNode <urn:missing-item>; sh:path <urn:p>; sh:minInclusive {low} .
    """
    data = f"""
      <urn:item> <urn:p> {before}, {equal_offset}, {equal_max}, {after} .
      <urn:linked> <urn:q> {equal_offset}, {equal_max}, {after} .
    """
    call(binary, db, "dataset-create")
    call(binary, db, "dataset-update", "-", body=f"INSERT DATA {{ {data} GRAPH {RULES} {{ {shapes} }} }}")
    report = validate(binary, db, "DEFAULT", 3)
    expected = sorted([
        ("<urn:window>", "<urn:item>", "<urn:p>", "minInclusive", before),
        ("<urn:window>", "<urn:item>", "<urn:p>", "maxExclusive", equal_max),
        ("<urn:window>", "<urn:item>", "<urn:p>", "maxExclusive", after),
        ("<urn:strict>", equal_offset, None, "minExclusive", equal_offset),
        ("<urn:strict>", after, None, "maxInclusive", after),
    ])
    assert project(report) == expected, report
    for result in report["results"]:
        assert result["expected"] == (low if result["constraint"].startswith("min") else high)
    if jena_home:
        # Independent engine only for comparable, valid zoned calendar values.
        with TemporaryDirectory() as tmp:
            shapes_path = Path(tmp) / "calendar-shapes.ttl"
            data_path = Path(tmp) / "calendar-data.ttl"
            shapes_path.write_text("@prefix sh: <http://www.w3.org/ns/shacl#> .\n" + shapes)
            data_path.write_text(data)
            compare_jena(jena_home, shapes_path, data_path, (False, expected))

    # Exact fractional precision, lexical failure, unzoned mismatch, datatype
    # identity and date extension are explicit local-profile assertions.
    bound = term("2026-12-25T00:00:00.12345678901234567890Z")
    less = term("2026-12-25T00:00:00.12345678901234567889Z")
    equal = term("2026-12-25T08:00:00.123456789012345678900+08:00")
    leap = term("2024-02-29T24:00:00Z")
    invalid = term("2026-02-29T00:00:00Z")
    invalid_zone = term("2026-12-25T00:00:00+14:01")
    unzoned = term("2026-12-25T00:00:00.12345678901234567890")
    stamp = term("2026-12-25T00:00:00.12345678901234567890Z", "dateTimeStamp")
    date = term("2026-12-25", "date")
    plain = '"2026-12-25T00:00:00Z"'
    year0 = term("0000-12-25T00:00:00Z")
    yearmax = term("9999-12-31T23:59:59Z")
    bad = (invalid, invalid_zone, year0, unzoned, date, plain)
    call(binary, db, "dataset-update", "-", body=f"""
      CLEAR GRAPH {RULES}; INSERT DATA {{
        GRAPH <urn:live> {{
          <urn:item> <urn:p> {', '.join((less, equal, leap, stamp, yearmax, *bad))} .
          <urn:d> <urn:date> {term("2026-12-24", "date")}, {date}, {term("2026-12-26", "date")} .
          <urn:u> <urn:time> {term("2026-12-25T00:00:00")}, {term("2026-12-24T23:59:59")} .
        }}
        GRAPH {RULES} {{
          <urn:fraction> sh:targetNode <urn:item>; sh:path <urn:p>;
             sh:minInclusive {bound}; sh:datatype <{XSD}dateTime> .
          <urn:date> sh:targetNode <urn:d>; sh:path <urn:date>;
             sh:minInclusive {date}; sh:datatype <{XSD}date> .
          <urn:local> sh:targetNode <urn:u>; sh:path <urn:time>;
             sh:minInclusive {term("2026-12-25T00:00:00")} .
        }}
      }}
    """)
    report = validate(binary, db, "<urn:live>", 3)
    exact = [
        *(("<urn:fraction>", "<urn:item>", "<urn:p>", "minInclusive", v)
          for v in (less, leap, *bad)),
        *(("<urn:fraction>", "<urn:item>", "<urn:p>", "datatype", v)
          for v in (invalid, invalid_zone, year0, date, plain, stamp)),
        ("<urn:date>", "<urn:d>", "<urn:date>", "minInclusive", term("2026-12-24", "date")),
        ("<urn:local>", "<urn:u>", "<urn:time>", "minInclusive", term("2026-12-24T23:59:59")),
    ]
    assert project(report) == sorted(exact), report
    # Repair exactly the violations; then reject invalid guard atomically.
    call(binary, db, "dataset-update", "-", body=f"""
      CLEAR GRAPH <urn:live>; INSERT DATA {{ GRAPH <urn:live> {{
        <urn:item> <urn:p> {equal}, {yearmax} .
        <urn:d> <urn:date> {date} .
        <urn:u> <urn:time> {term("2026-12-25T00:00:00")} .
      }} }}
    """)
    assert validate(binary, db, "<urn:live>", 0)["results"] == []
    head = (db / "HEAD").read_bytes()
    failed = call(binary, db, "dataset-update", "-", "--validate", "<urn:live>", RULES, code=3,
                  body=f"INSERT DATA {{ GRAPH <urn:live> {{ <urn:item> <urn:p> {less} }} "
                       "GRAPH <urn:other> { <urn:a> <urn:b> <urn:c> } }")
    assert (db / "HEAD").read_bytes() == head
    guard_report = json.loads(failed.stderr)
    assert not guard_report["conforms"] and project(guard_report) == [
        ("<urn:fraction>", "<urn:item>", "<urn:p>", "minInclusive", less)]
    assert guard_report["results"][0]["expected"] == bound
    assert validate(binary, db, "<urn:live>", 0)["results"] == []
    for invalid_bound in (invalid, invalid_zone, year0, stamp, plain):
        call(binary, db, "dataset-update", "-", body=f"CLEAR GRAPH {RULES}; "
             f"INSERT DATA {{ GRAPH {RULES} {{ <urn:r> sh:minInclusive {invalid_bound} }} }}")
        malformed = call(binary, db, "dataset-validate", "<urn:live>", RULES, code=1)
        assert not malformed.stdout and "valid xsd:dateTime/xsd:date literal" in malformed.stderr

    # 256 successful 64KiB lexical checks = exactly 16MiB. 257th must abort,
    # including a datatype-only rule (not merely range failure/report bytes).
    short = term("2026-12-25T00:00:00.")
    long = term("2026-12-25T00:00:00." + "0" * (65536 - len(short) - 1) + "Z")
    assert len(long) == 65536
    nodes = " ".join(f"<urn:budget:{i}>" for i in range(256))
    call(binary, db, "dataset-update", "-", body=f"""
      CLEAR GRAPH {RULES}; INSERT DATA {{ GRAPH {RULES} {{
        <urn:r> sh:targetSubjectsOf <urn:budget>; sh:path <urn:budget>; sh:datatype <{XSD}dateTime>
      }} }};
      INSERT {{ GRAPH <urn:budget> {{ ?s <urn:budget> {long} }} }} WHERE {{ VALUES ?s {{ {nodes} }} }}
    """)
    assert validate(binary, db, "<urn:budget>", 0)["results"] == []
    head = (db / "HEAD").read_bytes()
    over = call(binary, db, "dataset-update", "-", "--validate", "<urn:budget>", RULES, code=1,
                body=f"INSERT DATA {{ GRAPH <urn:budget> {{ <urn:overflow> <urn:budget> {long} }} "
                     "GRAPH <urn:other> { <urn:a> <urn:b> <urn:c> } }")
    assert not over.stdout and "numeric checks exceed the supported byte budget" in over.stderr
    assert (db / "HEAD").read_bytes() == head
    # A calendar range charges its bound as well, so the same 256 values
    # exceed the shared budget. With 255 values the checks all pass.
    call(binary, db, "dataset-update", "-", body=f"CLEAR GRAPH {RULES}; "
         f"INSERT DATA {{ GRAPH {RULES} {{ <urn:r> sh:targetSubjectsOf <urn:budget>; "
         f"sh:path <urn:budget>; sh:minInclusive {low} }} }}")
    overflow = call(binary, db, "dataset-validate", "<urn:budget>", RULES, code=1)
    assert not overflow.stdout and "numeric checks exceed the supported byte budget" in overflow.stderr
    call(binary, db, "dataset-update", "-", body=f"DELETE DATA {{ GRAPH <urn:budget> "
         f"{{ <urn:budget:255> <urn:budget> {long} }} }}")
    assert validate(binary, db, "<urn:budget>", 0)["results"] == []
    print("SHACL calendar constraint exact local profile, guarded rollback and range/datatype lexical budgets")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--jena-home", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as work:
        shacl_calendar(args.binary.resolve(), Path(work) / "calendar", args.jena_home)
