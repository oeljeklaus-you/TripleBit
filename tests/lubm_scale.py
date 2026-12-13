#!/usr/bin/env python3
"""Measure verified, warm serial joins on generated LUBM-shaped RDF (no inference)."""

import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from lubm import ONTOLOGY, TYPE, check, jena_result


def iri(suffix):
    return "<https://example.invalid/lubm-scale/" + suffix + ">"


def vocabulary(name):
    return "<" + ONTOLOGY + name + ">"


def fixture(path, departments, students):
    """Return exact expected RDF bags based on the generated relationships."""
    expected = {name: Counter() for name in ("q1", "q2", "q9", "q9-bag", "q9-distinct")}
    triples = set()
    hot = iri("d0/c0")
    for d in range(departments):
        base = f"d{d}"
        department, university = iri(base), iri(f"u{d // 4}")
        other = iri(f"u{departments}")
        triples.update(((university, f"<{TYPE}>", vocabulary("University")),
                        (other, f"<{TYPE}>", vocabulary("University")),
                        (department, f"<{TYPE}>", vocabulary("Department")),
                        (department, vocabulary("subOrganizationOf"), university)))
        teachers = [iri(base + f"/t{i}") for i in range(8)]
        courses = [iri(base + f"/c{i}") for i in range(16)]
        for n, course in enumerate(courses):
            teacher = teachers[n % len(teachers)]
            triples.update(((teacher, f"<{TYPE}>", vocabulary("Faculty")),
                            (course, f"<{TYPE}>", vocabulary("Course")),
                            (teacher, vocabulary("teacherOf"), course)))
        for j in range(students):
            student = iri(base + f"/s{j}")
            graduate = j % 4 != 3
            same_university = j % 7 != 6
            degree_school = university if same_university else other
            teacher_idx = (j // 16 + d) % len(teachers)
            teacher = teachers[teacher_idx]
            primary = j % len(courses)
            secondary = 8 if primary == 0 else 0
            triples.update(((student, f"<{TYPE}>", vocabulary("Student")),
                            (student, f"<{TYPE}>",
                             vocabulary("GraduateStudent" if graduate else "UndergraduateStudent")),
                            (student, vocabulary("memberOf"), department),
                            (student, vocabulary("undergraduateDegreeFrom"), degree_school),
                            (student, vocabulary("advisor"), teacher)))
            for course_idx in (primary, secondary):
                course = courses[course_idx]
                triples.add((student, vocabulary("takesCourse"), course))
                if graduate and course == hot:
                    expected["q1"][(student,)] += 1
                if teacher_idx == course_idx % len(teachers):
                    expected["q9"][(student, teacher, course)] += 1
                    expected["q9-bag"][(student,)] += 1
                    expected["q9-distinct"][(student,)] = 1
            if graduate and same_university:
                expected["q2"][(student, university, department)] += 1
    # Repeat an input assertion; the stored graph and analytical reference stay sets of triples.
    ordered = sorted(triples)
    with path.open("w", encoding="utf-8") as out:
        for row in ordered:
            out.write(" ".join(row) + " .\n")
        out.write(" ".join(ordered[0]) + " .\n")
    return len(triples), expected


def shapes():
    prefix = f"PREFIX ub: <{ONTOLOGY}>\n"
    affiliation = """?school a ub:University . ?department a ub:Department .
        ?student ub:undergraduateDegreeFrom ?school . ?student a ub:GraduateStudent .
        ?department ub:subOrganizationOf ?school . ?student ub:memberOf ?department"""
    teaching = """?course a ub:Course . ?teacher ub:teacherOf ?course . ?student ub:advisor ?teacher .
        ?teacher a ub:Faculty . ?student a ub:Student . ?student ub:takesCourse ?course"""
    definitions = (
        ("q1", "SELECT ?student", f"?student a ub:GraduateStudent . ?student ub:takesCourse {iri('d0/c0')}"),
        ("q2", "SELECT ?student ?school ?department", affiliation),
        ("q9", "SELECT ?student ?teacher ?course", teaching),
        ("q9-bag", "SELECT ?student", teaching),
        ("q9-distinct", "SELECT DISTINCT ?student", teaching),
    )
    for name, projection, pattern in definitions:
        yield name, prefix + projection + " WHERE { " + pattern + " }\n"


def run(*command):
    result = subprocess.run(command, capture_output=True, encoding="utf-8", timeout=180)
    if result.returncode:
        raise RuntimeError(f"{command}: {result.stderr.strip() or result.stdout[:500]}")
    return result.stdout


def measure(driver, snapshot, query, mode, budget, samples, expected, triples):
    lines = run(driver, snapshot, query, mode, str(budget), str(samples)).splitlines()
    if not lines:
        raise ValueError("empty native measurement")
    tag, actual_count, open_ns, rss = lines[0].split("\t")
    if tag != "meta" or int(actual_count) != triples or int(rss) <= 0 or int(open_ns) < 0:
        raise AssertionError("invalid snapshot count or process measurements")
    rows, times = Counter(), []
    for line in lines[1:]:
        tag, *fields = line.split("\t")
        if tag == "sample" and len(fields) == 1:
            times.append(int(fields[0]))
        elif tag == "row" and fields and all(t.startswith("<") and t.endswith(">") for t in fields):
            rows[tuple(fields)] += 1
        else:
            raise ValueError(f"invalid native measurement row: {line!r}")
    check(f"{mode} {query.stem}", rows, expected)
    if len(times) != samples or any(t < 0 for t in times):
        raise AssertionError("unexpected sample count or clock values")
    times.sort()
    return {
        "mode": mode, "samples": samples, "rows": sum(rows.values()), "open_ns": int(open_ns),
        "peak_rss_bytes": int(rss),
        **{f"p{p}_ns": times[math.ceil(p * samples / 100) - 1] for p in (50, 95, 99)},
    }


def digest(path):
    value = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("triplebit", type=Path)
    parser.add_argument("driver", type=Path)
    parser.add_argument("--departments", type=int, default=16)
    parser.add_argument("--students-per-department", type=int, default=128)
    parser.add_argument("--disk-mib", type=int, default=4)
    parser.add_argument("--samples", type=int, default=40)
    parser.add_argument("--reverse", action="store_true", help="start with disk-first instead of eager-first")
    parser.add_argument("--jena-bin", type=Path)
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    depts, students, samples = (2, 64, 3) if args.smoke else (
        args.departments, args.students_per_department, args.samples)
    if not (2 <= depts <= 64 and 32 <= students <= 1024 and 1 <= samples <= 2000 and 1 <= args.disk_mib <= 1024):
        parser.error("departments must be 2–64, students 32–1024, samples 1–2000 and disk workspace 1–1024 MiB")
    first = ("disk", "eager") if args.reverse else ("eager", "disk")
    orders = (first, first[::-1])
    cli, driver = args.triplebit.resolve(), args.driver.resolve()
    with TemporaryDirectory(prefix="triplebit-lubm-scale-") as work:
        base = Path(work)
        data, snapshot = base / "data.nt", base / "data.tb"
        triples, reference = fixture(data, depts, students)
        if not (reference["q1"] and reference["q2"] and reference["q9"] and
                sum(reference["q9-bag"].values()) > len(reference["q9-distinct"])):
            raise AssertionError("fixture must yield selective joins and genuine projected duplicates")
        started = perf_counter_ns()
        run(cli, "build", data, snapshot)
        build_ns = perf_counter_ns() - started
        before = digest(snapshot)
        if args.jena_bin:
            jena = args.jena_bin.resolve()
            tdb = base / "jena"
            tdb.mkdir()
            run(jena / "tdb2.tdbloader", "--loc", tdb, data)
        queries = []
        for name, text in shapes():
            query = base / (name + ".rq")
            query.write_text(text, encoding="utf-8")
            if args.jena_bin:
                raw = run(jena / "tdb2.tdbquery", "--loc", tdb, "--query", query, "--results=JSON")
                check(f"Jena {name}", jena_result(raw, False), reference[name])
            queries.append((name, query))
        reports = []
        for order in orders:
            report = []
            for name, query in queries:
                report.append({"shape": name, "measurements": [
                    measure(driver, snapshot, query, mode, args.disk_mib, samples, reference[name], triples)
                    for mode in order]})
            if digest(snapshot) != before:
                raise AssertionError("a read-only measurement modified the snapshot")
            reports.append({"order": order, "queries": report})
        if args.smoke:
            print("LUBM scale fixture verifies full result bags and warmed read parity on five shapes")
        else:
            print(json.dumps({
                "dataset": "synthetic LUBM-shaped asserted triples; no entailment", "triples": triples,
                "departments": depts, "students_per_department": students, "input_bytes": data.stat().st_size,
                "input_sha256": digest(data), "snapshot_bytes": snapshot.stat().st_size,
                "snapshot_sha256": before,
                "build_ns": build_ns, "disk_workspace_mib": args.disk_mib,
                "oracle": "fixture + Jena TDB2" if args.jena_bin else "fixture", "runs": reports,
            }, indent=2))


if __name__ == "__main__":
    main()
