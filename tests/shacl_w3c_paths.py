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


def list_members(rows, head, limit):
    first, rest, nil = (term(RDF, p) for p in ("first", "rest", "nil"))
    values = []
    visited = set()
    while head != nil:
        assert len(values) < limit and head not in visited, head
        visited.add(head)
        assert head.startswith("_:") and predicates(rows, head) == {first, rest}, head
        item, = objects(rows, head, first)
        values.append(item)
        head, = objects(rows, head, rest)
    assert len(values) >= 2, values
    return tuple(values)


def directed_predicate(rows, member):
    if member.startswith("<"):
        return member
    inverse = term(SH, "inversePath")
    assert member.startswith("_:") and predicates(rows, member) == {inverse}, member
    predicate, = objects(rows, member, inverse)
    assert predicate.startswith("<"), predicate
    return ("inverse", predicate)


def jena_flat_path(rows, node, kind):
    # The reference report may use nested binary paths for a flat input.
    # Flatten only the same operator; the TripleBit report must independently
    # point at the original, non-nested stored RDF path.
    alternative = term(SH, "alternativePath")

    def flatten(item, ancestors):
        if item.startswith("<"):
            return (item,)
        assert item not in ancestors and len(ancestors) < 4, item
        if predicates(rows, item) == {term(SH, "inversePath")}:
            return (directed_predicate(rows, item),)
        if kind == "sequence":
            head = item
        else:
            assert kind == "alternative" and predicates(rows, item) == {alternative}, item
            head, = objects(rows, item, alternative)
        operands = list_members(rows, head, 4)
        out = tuple(iri for part in operands for iri in flatten(part, ancestors | {item}))
        assert 2 <= len(out) <= 4, out
        return out

    return (kind, *flatten(node, set()))



def path(rows, node):
    assert node.startswith("_:"), node
    properties = predicates(rows, node)
    if properties == {term(RDF, "first"), term(RDF, "rest")}:
        return ("sequence", *(directed_predicate(rows, item) for item in list_members(rows, node, 4)))
    operator, = properties
    operand, = objects(rows, node, operator)
    if operator == term(SH, "alternativePath"):
        return ("alternative", *(directed_predicate(rows, item) for item in list_members(rows, operand, 4)))
    forms = {term(SH, f"{kind}Path"): kind for kind in ("oneOrMore", "zeroOrOne", "zeroOrMore")}
    assert operator in forms and operand.startswith("<"), (operator, operand)
    return (forms[operator], operand)


def report(rows, root, violations, read_path=path):
    assert objects(rows, root, term(SH, "conforms")) == ['"false"^^<http://www.w3.org/2001/XMLSchema#boolean>']
    results = Counter()
    for node in objects(rows, root, term(SH, "result")):
        assert objects(rows, node, term(SH, "resultSeverity")) == [term(SH, "Violation")]
        assert objects(rows, node, term(SH, "sourceConstraintComponent")) == [term(SH, "MinCountConstraintComponent")]
        assert not objects(rows, node, term(SH, "value"))
        shape, = objects(rows, node, term(SH, "sourceShape"))
        focus, = objects(rows, node, term(SH, "focusNode"))
        route, = objects(rows, node, term(SH, "resultPath"))
        results[(shape, focus, read_path(rows, route))] += 1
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


def synthetic_min_counts(cli, jena, work, name, data, shapes, ignored, want, kind):
    d, s = work / f"{name}-data.ttl", work / f"{name}-shapes.ttl"
    d.write_text(data, encoding="utf-8")
    s.write_text(f"@prefix sh: <{SH}> .\n" + shapes, encoding="utf-8")
    actual = parse(run("java", "--class-path", str(jena / "lib" / "*"),
                       Path(__file__).with_name("ShaclReference.java"), s, d, timeout=45))
    root, = [subject for subject, p, _ in actual if p == term(SH, "conforms")]
    assert report(actual, root, len(want), read_path=lambda rows, route: jena_flat_path(rows, route, kind)) == want
    dataset = work / name
    run(cli, "dataset-create", dataset)
    run(cli, "dataset-update", dataset, "-", stdin=(
        f"PREFIX sh: <{SH}> INSERT DATA {{ GRAPH {DATA} {{ {data} }} "
        f"GRAPH {SHAPES} {{ {shapes} }} GRAPH <urn:ignored> {{ {ignored} }} }}"
    ))
    before_head = (dataset / "HEAD").read_bytes()
    before_rdf = run(cli, "dataset-export", dataset, "nquads")
    saved = parse(before_rdf, SHAPES)
    for flags in ((), ("--graph-memory-mib", "1")):
        output = json.loads(run(cli, "dataset-validate", dataset, DATA, SHAPES, *flags, code=3))
        assert not output["conforms"]
        observed = Counter()
        for item in output["results"]:
            route, = objects(saved, item["shape"], term(SH, "path"))
            assert (item["constraint"], item["path"], item["count"], item["bound"]) == ("minCount", route, 1, 2)
            observed[(item["shape"], item["focus"], path(saved, route))] += 1
        assert observed == want
        assert (dataset / "HEAD").read_bytes() == before_head
        assert run(cli, "dataset-export", dataset, "nquads") == before_rdf


def bounded_flat_sequences(cli, jena, work):
    data = """
    <urn:a> <urn:p> <urn:b>, <urn:b2> .
    <urn:b> <urn:q> <urn:c> .
    <urn:b2> <urn:q> <urn:c> .
    <urn:c> <urn:loop> <urn:c>; <urn:r> "terminal" .
    """
    shapes = """
    <urn:rule3> sh:targetNode <urn:a>; sh:path (<urn:p> <urn:q> <urn:r>); sh:minCount 2 .
    <urn:rule4> sh:targetNode <urn:a>; sh:path (<urn:p> <urn:q> <urn:loop> <urn:r>); sh:minCount 2 .
    """
    want = Counter({
        ("<urn:rule3>", "<urn:a>", ("sequence", "<urn:p>", "<urn:q>", "<urn:r>")): 1,
        ("<urn:rule4>", "<urn:a>", ("sequence", "<urn:p>", "<urn:q>", "<urn:loop>", "<urn:r>")): 1,
    })
    synthetic_min_counts(cli, jena, work, "flat-sequences", data, shapes,
                         '<urn:c> <urn:r> "ignored" .', want, "sequence")
    print("Synthetic flat SHACL paths of three and four predicates agree with Jena and both TripleBit readers")


def bounded_flat_alternatives(cli, jena, work):
    data = """
    <urn:a> <urn:p> "shared"; <urn:q> "shared"; <urn:r> "shared" .
    <urn:b> <urn:s> <urn:last> .
    """
    shapes = """
    <urn:alt3> sh:targetNode <urn:a>;
        sh:path [sh:alternativePath (<urn:p> <urn:q> <urn:r>)]; sh:minCount 2 .
    <urn:alt4> sh:targetNode <urn:b>;
        sh:path [sh:alternativePath (<urn:p> <urn:q> <urn:r> <urn:s>)]; sh:minCount 2 .
    """
    want = Counter({
        ("<urn:alt3>", "<urn:a>", ("alternative", "<urn:p>", "<urn:q>", "<urn:r>")): 1,
        ("<urn:alt4>", "<urn:b>", ("alternative", "<urn:p>", "<urn:q>", "<urn:r>", "<urn:s>")): 1,
    })
    synthetic_min_counts(cli, jena, work, "flat-alternatives", data, shapes,
                         '<urn:a> <urn:r> "ignored" . <urn:b> <urn:s> <urn:ignored> .', want, "alternative")
    print("Synthetic flat SHACL alternatives with three and four predicates agree with Jena and both TripleBit readers")



def bounded_mixed_sequences(cli, jena, work):
    data = """
    <urn:a> <urn:p> "literal bridge" .
    <urn:b> <urn:q> "literal bridge"; <urn:loop> <urn:hub>; <urn:r> "value" .
    <urn:hub> <urn:r> "value" .
    """
    shapes = """
    <urn:rule2> sh:targetNode <urn:a>;
        sh:path (<urn:p> [sh:inversePath <urn:q>]); sh:minCount 2 .
    <urn:rule3> sh:targetNode <urn:a>;
        sh:path (<urn:p> [sh:inversePath <urn:q>] <urn:r>); sh:minCount 2 .
    <urn:rule4> sh:targetNode <urn:a>;
        sh:path (<urn:p> [sh:inversePath <urn:q>] <urn:loop> <urn:r>); sh:minCount 2 .
    """
    prefix = ("sequence", "<urn:p>", ("inverse", "<urn:q>"))
    want = Counter({
        ("<urn:rule2>", "<urn:a>", prefix): 1,
        ("<urn:rule3>", "<urn:a>", (*prefix, "<urn:r>")): 1,
        ("<urn:rule4>", "<urn:a>", (*prefix, "<urn:loop>", "<urn:r>")): 1,
    })
    synthetic_min_counts(cli, jena, work, "mixed-sequences", data, shapes,
                         '<urn:c> <urn:q> "literal bridge"; <urn:r> "ignored" .', want, "sequence")
    print("Bounded SHACL mixed-direction sequences agree with Jena in both TripleBit readers")


def bounded_mixed_alternatives(cli, jena, work):
    data = """
    <urn:a> <urn:p> <urn:v>; <urn:q> <urn:v>; <urn:signal> "literal focus" .
    <urn:v> <urn:reverse> <urn:a>, "literal focus"; <urn:alsoReverse> <urn:a> .
    """
    shapes = """
    <urn:alt2> sh:targetNode <urn:a>;
        sh:path [sh:alternativePath (<urn:p> [sh:inversePath <urn:reverse>])]; sh:minCount 2 .
    <urn:alt3> sh:targetNode <urn:a>;
        sh:path [sh:alternativePath (<urn:p> <urn:q> [sh:inversePath <urn:reverse>])]; sh:minCount 2 .
    <urn:alt4> sh:targetNode <urn:a>;
        sh:path [sh:alternativePath (<urn:p> <urn:q> [sh:inversePath <urn:reverse>]
                                   [sh:inversePath <urn:alsoReverse>])]; sh:minCount 2 .
    <urn:altLiteral> sh:targetObjectsOf <urn:signal>;
        sh:path [sh:alternativePath (<urn:p> [sh:inversePath <urn:reverse>])]; sh:minCount 2 .
    """
    step = ("inverse", "<urn:reverse>")
    want = Counter({
        ("<urn:alt2>", "<urn:a>", ("alternative", "<urn:p>", step)): 1,
        ("<urn:alt3>", "<urn:a>", ("alternative", "<urn:p>", "<urn:q>", step)): 1,
        ("<urn:alt4>", "<urn:a>", ("alternative", "<urn:p>", "<urn:q>", step, ("inverse", "<urn:alsoReverse>"))): 1,
        ("<urn:altLiteral>", '"literal focus"', ("alternative", "<urn:p>", step)): 1,
    })
    synthetic_min_counts(cli, jena, work, "mixed-alternatives", data, shapes,
                         '<urn:foreign> <urn:reverse> <urn:a>, "literal focus" .', want, "alternative")
    print("Bounded SHACL alternatives with inverse branches agree with Jena in both TripleBit readers")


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
        bounded_flat_sequences(args.binary.resolve(), args.jena_home.resolve(), Path(tmp))
        bounded_flat_alternatives(args.binary.resolve(), args.jena_home.resolve(), Path(tmp))
        bounded_mixed_sequences(args.binary.resolve(), args.jena_home.resolve(), Path(tmp))
        bounded_mixed_alternatives(args.binary.resolve(), args.jena_home.resolve(), Path(tmp))


if __name__ == "__main__":
    main()
