#!/usr/bin/env python3
"""Compare a subset of LUBM query shapes over the same explicit RDF triples."""

import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


ONTOLOGY = "http://swat.cse.lehigh.edu/onto/univ-bench.owl#"
TYPE = "http://www.w3.org/1999/02/22-rdf-syntax-ns#type"
UNIVERSITY = "http://www.University0.edu"
DEPARTMENT = "http://www.Department0.University0.edu"
COURSE = DEPARTMENT + "/GraduateCourse0"
ALICE = DEPARTMENT + "/GraduateStudent0"
BOB = DEPARTMENT + "/GraduateStudent1"
CAROL = DEPARTMENT + "/UndergraduateStudent0"
ADVISOR = DEPARTMENT + "/Professor0"
SECOND_COURSE = DEPARTMENT + "/GraduateCourse1"
OTHER_UNIVERSITY = "http://www.University1.edu"
OTHER_ADVISOR = DEPARTMENT + "/Professor1"


def fixture(path, ontology):
    triples = [
        (ALICE, TYPE, ontology + "GraduateStudent"),
        (BOB, TYPE, ontology + "GraduateStudent"),
        (CAROL, TYPE, ontology + "UndergraduateStudent"),
        (ALICE, TYPE, ontology + "Student"),
        (BOB, TYPE, ontology + "Student"),
        (ADVISOR, TYPE, ontology + "Faculty"),
        (OTHER_ADVISOR, TYPE, ontology + "Faculty"),
        (COURSE, TYPE, ontology + "Course"),
        (SECOND_COURSE, TYPE, ontology + "Course"),
        (DEPARTMENT, TYPE, ontology + "Department"),
        (UNIVERSITY, TYPE, ontology + "University"),
        (OTHER_UNIVERSITY, TYPE, ontology + "University"),
    ]
    for subject, predicate, obj in [
        (ALICE, "takesCourse", COURSE), (ALICE, "takesCourse", SECOND_COURSE),
        (BOB, "takesCourse", COURSE), (ALICE, "memberOf", DEPARTMENT),
        (BOB, "memberOf", DEPARTMENT), (DEPARTMENT, "subOrganizationOf", UNIVERSITY),
        (ALICE, "undergraduateDegreeFrom", UNIVERSITY),
        (BOB, "undergraduateDegreeFrom", OTHER_UNIVERSITY),
        (ALICE, "advisor", ADVISOR), (BOB, "advisor", OTHER_ADVISOR),
        (ADVISOR, "teacherOf", COURSE), (ADVISOR, "teacherOf", SECOND_COURSE),
    ]:
        triples.append((subject, ontology + predicate, obj))
    triples.append(triples[0])  # Re-importing a triple must not multiply results.
    path.write_text("".join(f"<{s}> <{p}> <{o}> .\n" for s, p, o in triples), encoding="utf-8")


def queries():
    course_membership = f"?student a ub:GraduateStudent . ?student ub:takesCourse <{COURSE}>"
    affiliation = """?school a ub:University .
        ?department a ub:Department .
        ?student ub:undergraduateDegreeFrom ?school .
        ?student a ub:GraduateStudent .
        ?department ub:subOrganizationOf ?school .
        ?student ub:memberOf ?department"""
    teaching = """?course a ub:Course .
        ?teacher ub:teacherOf ?course .
        ?student ub:advisor ?teacher .
        ?teacher a ub:Faculty .
        ?student a ub:Student .
        ?student ub:takesCourse ?course"""
    yield "q1", "SELECT ?student", course_membership, [(ALICE,), (BOB,)]
    yield "q2", "SELECT ?student ?school ?department", affiliation, [(ALICE, UNIVERSITY, DEPARTMENT)]
    yield "q9", "SELECT ?student ?teacher ?course", teaching, [
        (ALICE, ADVISOR, COURSE), (ALICE, ADVISOR, SECOND_COURSE),
    ]
    yield "q14", "SELECT ?student", "?student a ub:UndergraduateStudent", [(CAROL,)]
    yield "q9-bag", "SELECT ?student", teaching, [(ALICE,), (ALICE,)]
    yield "q9-distinct", "SELECT DISTINCT ?student", teaching, [(ALICE,)]
    yield "q2-ask-hit", "ASK", affiliation, True
    yield "q1-ask-miss", "ASK", course_membership.replace(COURSE, COURSE + "-missing"), False


def run(*command):
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8")
    if result.returncode:
        raise RuntimeError(f"{command}: {result.stderr.strip() or result.stdout.strip()}")
    return result


def jena_result(output, ask):
    result = json.loads(output)
    if ask:
        return result["boolean"]
    rows = Counter()
    for binding in result["results"]["bindings"]:
        row = [binding.get(var) for var in result["head"]["vars"]]
        if any(term and term["type"] != "uri" for term in row):
            raise ValueError("fixture projections must contain only IRIs or unbound variables")
        rows[tuple(f"<{term['value']}>" if term else "" for term in row)] += 1
    return rows


def triplebit_result(output, ask):
    if ask:
        value = output.strip()
        if value not in {"true", "false"}:
            raise ValueError(f"invalid ASK output: {output!r}")
        return value == "true"
    return Counter(tuple(line.split("\t")) for line in output.splitlines())


def check(label, actual, expected):
    if actual != expected:
        if isinstance(actual, Counter):
            raise AssertionError(f"{label}: extra={list((actual - expected).items())[:5]}, "
                                 f"missing={list((expected - actual).items())[:5]}")
        raise AssertionError(f"{label}: got {actual}, expected {expected}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("triplebit", type=Path)
    parser.add_argument("--jena-bin", type=Path, help="directory containing the TDB2 commands")
    parser.add_argument("--data", type=Path, help="LUBM data already converted to N-Triples")
    parser.add_argument("--ontology", default=ONTOLOGY, help="LUBM vocabulary namespace including #")
    args = parser.parse_args()
    if args.data and not args.jena_bin:
        parser.error("--data requires --jena-bin to compute reference results")
    jena = args.jena_bin.resolve() if args.jena_bin else None

    with TemporaryDirectory(prefix="triplebit-lubm-") as temp:
        work = Path(temp)
        data = args.data or work / "fixture.nt"
        if not args.data:
            fixture(data, args.ontology)
        cli = args.triplebit.resolve()
        snapshot = work / "triplebit.tb"
        tdb = work / "tdb2"
        run(cli, "build", data, snapshot)
        if jena:
            tdb.mkdir()
            run(jena / "tdb2.tdbloader", "--loc", tdb, data)

        for name, form, pattern, expected in queries():
            query = work / f"{name}.rq"
            query.write_text(f"PREFIX ub: <{args.ontology}>\n{form} WHERE {{ {pattern} }}\n", encoding="utf-8")
            ask = form == "ASK"
            if not ask:
                expected = Counter(tuple(f"<{uri}>" for uri in row) for row in expected)
            if jena:
                oracle = run(jena / "tdb2.tdbquery", "--loc", tdb, "--query", query, "--results=JSON")
                result = jena_result(oracle.stdout, ask)
                if not args.data:
                    check(f"Jena fixture {name}", result, expected)
                expected = result
            ordinary = run(cli, "query", snapshot, query)
            check(name, triplebit_result(ordinary.stdout, ask), expected)
            disk = run(cli, "query", snapshot, query, "--memory-mib", "1")
            check(f"disk {name}", triplebit_result(disk.stdout, ask), expected)
            profiled = run(cli, "profile", snapshot, query, "--threads", "8")
            check(f"profile {name}", triplebit_result(profiled.stdout, ask), expected)
            if "actual_workers=" not in profiled.stderr or "output_rows=" not in profiled.stderr:
                raise AssertionError(f"profile {name}: missing counters on stderr")
            plan = run(cli, "explain", snapshot, query, "--threads", "8")
            if not plan.stdout.startswith("strategy=") or plan.stderr:
                raise AssertionError(f"explain {name}: expected only a plan on stdout")
            print(f"{name}: passed")
    print("Reference: " + ("Apache Jena TDB2" if jena else "explicit fixture answers"))


if __name__ == "__main__":
    main()
