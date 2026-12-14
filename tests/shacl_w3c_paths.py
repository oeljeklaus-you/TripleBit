"""Compare pinned W3C SHACL path reports with Jena and TripleBit."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from w3c_graph_results import quad


FIXTURES = {
    "path-sequence-001.ttl": "65ec5292201c6d6c60966e5a94f09164abb37c87",
    "path-alternative-001.ttl": "ea2676478e01e974341d93f18c8ae13d8671ebb6",
    "path-oneOrMore-001.ttl": "97d4e0301475c61a49e14bf9229efd7447f416d7",
}

ZERO_LENGTH_FIXTURES = {
    "path-zeroOrOne-001.ttl": "2e4e34f51ae9a3d8dccda0307aab1d098bd1dade",
    "path-zeroOrMore-001.ttl": "834ab9f13dee0414779a9ede76479f93bdd6d3df",
}

SH = "http://www.w3.org/ns/shacl#"
RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
MF_RESULT = "<http://www.w3.org/2001/sw/DataAccess/tests/test-manifest#result>"
DATA = "<urn:triplebit:w3c:data>"
SHAPES = "<urn:triplebit:w3c:shapes>"


def term(ns, local):
    return f"<{ns}{local}>"


def run(*argv, code=0, stdin=None, timeout=30):
    result = subprocess.run(argv, input=stdin, capture_output=True, encoding="utf-8", timeout=timeout)
    assert result.returncode == code, (argv, result.returncode, result.stdout, result.stderr)
    return result.stdout


def parse(text, graph=None):
    rows = [quad(line) for line in text.splitlines()]
    return {(subject, predicate, obj) for subject, predicate, obj, name in rows if name == graph}


def objects(rows, subject, predicate):
    return [obj for s, p, obj in rows if s == subject and p == predicate]


def predicates(rows, subject):
    return {p for s, p, _ in rows if s == subject}


def pair(rows, head):
    first, rest, nil = (term(RDF, p) for p in ("first", "rest", "nil"))
    values = []
    for _ in range(2):
        assert head.startswith("_:") and predicates(rows, head) == {first, rest}, head
        item, = objects(rows, head, first)
        assert item.startswith("<"), item
        values.append(item)
        head, = objects(rows, head, rest)
    assert head == nil, head
    return tuple(values)


def path(rows, node):
    assert node.startswith("_:"), node
    properties = predicates(rows, node)
    if properties == {term(RDF, "first"), term(RDF, "rest")}:
        return ("sequence", *pair(rows, node))
    operator, = properties
    operand, = objects(rows, node, operator)
    if operator == term(SH, "alternativePath"):
        return ("alternative", *pair(rows, operand))
    forms = {term(SH, f"{kind}Path"): kind for kind in ("oneOrMore", "zeroOrOne", "zeroOrMore")}
    assert operator in forms and operand.startswith("<"), (operator, operand)
    return (forms[operator], operand)


def report(rows, root, violations):
    assert objects(rows, root, term(SH, "conforms")) == ['"false"^^<http://www.w3.org/2001/XMLSchema#boolean>']
    results = Counter()
    for node in objects(rows, root, term(SH, "result")):
        assert objects(rows, node, term(SH, "resultSeverity")) == [term(SH, "Violation")]
        assert objects(rows, node, term(SH, "sourceConstraintComponent")) == [term(SH, "MinCountConstraintComponent")]
        assert not objects(rows, node, term(SH, "value"))
        shape, = objects(rows, node, term(SH, "sourceShape"))
        focus, = objects(rows, node, term(SH, "focusNode"))
        route, = objects(rows, node, term(SH, "resultPath"))
        results[(shape, focus, path(rows, route))] += 1
    assert len(results) == sum(results.values()) == violations, results
    return results


def split_scope(rows, shape):
    # A single named shape in each pinned fixture. Only its anonymous
    # path/list definitions belong to the separate shapes graph.
    pending, seen = [shape], set()
    while pending:
        node = pending.pop()
        if node in seen:
            continue
        seen.add(node)
        pending.extend(obj for s, _, obj in rows if s == node and obj.startswith("_:"))
    data = {row for row in rows if row[0] not in seen}
    assert data and not any(t.startswith("_:") for row in data for t in row), data
    return data, rows - data


def fixture(cli, jena, file, digest, work, violations=2):
    source = file.read_bytes()
    assert hashlib.sha1(f"blob {len(source)}\0".encode() + source).hexdigest() == digest, file
    riot = jena / "bin" / "riot"
    original = parse(run(riot, "--output=nt", file))
    root, = [obj for _, predicate, obj in original if predicate == MF_RESULT]
    want = report(original, root, violations)
    shape, = {row[0] for row in want}

    raw_jena = run("java", "--class-path", str(jena / "lib" / "*"),
                   Path(__file__).with_name("ShaclReference.java"), file, file, timeout=45)
    jena_rows = parse(raw_jena)
    jena_root, = [s for s, p, _ in jena_rows if p == term(SH, "conforms")]
    assert report(jena_rows, jena_root, violations) == want, file

    data_only, separator, _ = source.decode().partition("\n<>\n")
    assert separator, file
    scoped = work / "scope.ttl"
    scoped.write_text(data_only + "\n", encoding="utf-8")
    data, shapes = split_scope(parse(run(riot, "--output=nt", scoped)), shape)
    expected_route, = objects(shapes, shape, term(SH, "path"))
    assert {path(shapes, expected_route)} == {row[2] for row in want}, file

    def triples(rows):
        return "\n".join(f"{s} {p} {o} ." for s, p, o in sorted(rows))

    db = work / file.stem
    run(cli, "dataset-create", db)
    run(cli, "dataset-update", db, "-", stdin=(
        f"INSERT DATA {{ GRAPH {DATA} {{ {triples(data)} }} GRAPH {SHAPES} {{ {triples(shapes)} }} }}"
    ))
    head = (db / "HEAD").read_bytes()
    original_rdf = run(cli, "dataset-export", db, "nquads")
    saved_shapes = parse(original_rdf, SHAPES)
    original_route, = objects(saved_shapes, shape, term(SH, "path"))
    for flags in ((), ("--graph-memory-mib", "1")):
        actual = json.loads(run(cli, "dataset-validate", db, DATA, SHAPES, *flags, code=3))
        assert actual["conforms"] is False, actual
        got = Counter()
        for result in actual["results"]:
            assert result["path"] == original_route, result
            assert result["constraint"] == "minCount" and "value" not in result, result
            got[(result["shape"], result["focus"], path(saved_shapes, result["path"]))] += 1
        assert got == want, (file, flags, got, want)
        assert (db / "HEAD").read_bytes() == head
        assert run(cli, "dataset-export", db, "nquads") == original_rdf
    label = "violation" if violations == 1 else "violations"
    print(f"{file.name}: manifest, Jena and both TripleBit readers agree on {violations} {label} and exact path structure")


def main():
    if not __debug__:
        raise SystemExit("This comparison must run with Python assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("fixtures", type=Path)
    parser.add_argument("--jena-home", required=True, type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="triplebit-shacl-w3c-paths-") as tmp:
        for name, digest in FIXTURES.items():
            fixture(args.binary.resolve(), args.jena_home.resolve(), (args.fixtures / name).resolve(),
                    digest, Path(tmp))
        print("Three pinned W3C SHACL path reports match Jena and TripleBit with exact path structure")
        for name, digest in ZERO_LENGTH_FIXTURES.items():
            fixture(args.binary.resolve(), args.jena_home.resolve(), (args.fixtures / name).resolve(),
                    digest, Path(tmp), violations=1)


if __name__ == "__main__":
    main()
