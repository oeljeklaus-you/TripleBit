#!/usr/bin/env python3
"""Check star, chain and cycle plans and result bags against a nested-loop reference."""

import argparse
from collections import Counter
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory


SHAPES = {
    "star": [("x", "p", "y"), ("x", "tag", "t")],
    "chain": [("x", "p", "y"), ("y", "q", "z")],
    "cycle": [("x", "p", "y"), ("y", "q", "z"), ("z", "r", "x")],
}


def fixture(skew):
    edges = {p: set() for p in ("p", "q", "r", "tag")}
    for i in range(24):
        x, y, z, t = (f"<{prefix}{i}>" for prefix in "xyzt")
        edges["p"].add((x, y))
        edges["q"].add((y, z))
        edges["r"].add((z, x))
        edges["tag"].add((x, t))
        if skew:
            edges["p"].update({("<hot>", y), (x, "<y0>")})
            edges["tag"].add(("<hot>", t))
            edges["q"].add(("<y0>", z))
    return edges


def bindings(edges, patterns):
    rows = [{}]
    for s, p, o in patterns:
        rows = [dict(row, **{s: a, o: b}) for row in rows for a, b in edges[p]
                if row.get(s, a) == a and row.get(o, b) == b]
    return rows


def check(cli, base, skew):
    edges = fixture(skew)
    path = base / ("skew.tb" if skew else "uniform.tb")
    data = "".join(f"{a} <{p}> {b} .\n" for p, pairs in edges.items() for a, b in sorted(pairs))
    subprocess.run([cli, "build", "-", path], input=data, text=True, check=True, capture_output=True)
    for analyzed in (False, True):
        if analyzed:
            subprocess.run([cli, "analyze", path], check=True, capture_output=True)
        for name, patterns in SHAPES.items():
            # Repeated projected values force a bag comparison.
            columns = ("x", "t" if name == "star" else "z")
            query = "SELECT " + " ".join("?" + c for c in columns) + " { " + " . ".join(
                f"?{s} <{p}> ?{o}" for s, p, o in patterns) + " }"
            expected = Counter(tuple(row[c] for c in columns) for row in bindings(edges, patterns))
            for mode, flags in (("eager", []), ("disk", ["--memory-mib", "1"])):
                run = subprocess.run([cli, "profile", path, "-", *flags], input=query,
                                     capture_output=True, text=True, check=True)
                result = Counter(tuple(row.split("\t")) for row in run.stdout.splitlines())
                if expected != result:
                    raise AssertionError((name, skew, analyzed, mode, expected - result, result - expected))
                pair = re.search(r"join_patterns=(\d+),(\d+) estimated_join_rows=(\d+)", run.stderr)
                if bool(pair) != analyzed:
                    raise AssertionError(run.stderr)
                if not pair:
                    continue
                first, second, estimate = map(int, pair.groups())
                actual = len(bindings(edges, [patterns[first - 1], patterns[second - 1]]))
                strategy = re.search(r"actual_strategy=(\S+)", run.stderr)[1]
                if estimate != actual:
                    raise AssertionError((name, mode, "join estimate", estimate, actual))
                print(f"{path.stem} {name} {mode} {strategy} pair={first},{second} "
                      f"estimated={estimate} observed={actual} output={sum(result.values())}")


def check_algorithm(cli, base):
    path = base / "fanout.tb"
    n = 2100
    data = "".join(f"<hub> <p> <v{i}> .\n<s{i}> <q> <r> .\n" for i in range(n))
    data += "<hub> <q> <r> .\n"
    subprocess.run([cli, "build", "-", path], input=data, text=True, check=True, capture_output=True)
    expected = Counter(f"<v{i}>" for i in range(n))
    for strategy in ("merge-join", "indexed-join"):
        if strategy == "indexed-join":
            subprocess.run([cli, "analyze", path], check=True, capture_output=True)
        run = subprocess.run([cli, "profile", path, "-"], input="SELECT ?v { ?s <p> ?v . ?s <q> ?r }",
                             capture_output=True, text=True, check=True)
        if f"actual_strategy={strategy} " not in run.stderr or Counter(run.stdout.splitlines()) != expected:
            raise AssertionError(run.stderr)
        if strategy == "merge-join":
            if f"merge_streamed_rows={n} " not in run.stderr or "phase=probe" in run.stderr:
                raise AssertionError("oversized hub should reuse its buffered peer: " + run.stderr)
    print(f"fanout star changed from streaming merge to indexed probes, observed={n}")


def check_filter(cli, base):
    path = base / "filter.tb"
    n = 150
    edges = "".join(f"<hub> <p> <o{i}> . <s{i}> <q> <o{i}> .\n" for i in range(n))
    edges += '<rare> <p> <o0> . <rare> <p> "word"@en .\n'
    subprocess.run([cli, "build", "-", path], input=edges, text=True, check=True, capture_output=True)
    cases = [
        ("selective", "SELECT ?s ?o { ?s <p> ?o FILTER(sameTerm(<rare>, ?s)) }",
         ["<rare>\t<o0>", '<rare>\t"word"@en'], 1),
        ("object", 'SELECT ?s { ?s <p> ?o FILTER(sameTerm(?o, "word"@EN)) }', ["<rare>"], 1),
        ("join", "SELECT ?v { ?s <p> ?v . ?q <q> ?v FILTER(sameTerm(?s,<rare>)) }", ["<o0>"], 1),
        ("hot", "SELECT ?s { ?s <p> ?o FILTER(sameTerm(?s,<hub>)) }", ["<hub>"] * n, 0),
        ("unbound", "SELECT ?s { VALUES ?s { <absent> } OPTIONAL { ?s <q> ?x } FILTER(sameTerm(?x,<o0>)) }", [], 0),
        ("optional", "SELECT ?s { VALUES ?s { <rare> <absent> } OPTIONAL { ?s <p> ?x FILTER(sameTerm(?s,<rare>)) } }",
         ["<rare>", "<rare>", "<absent>"], 0),
        ("union", "SELECT ?s { { ?s <p> <o0> } UNION { VALUES ?x { <t> } } FILTER(sameTerm(?s,<rare>)) }",
         ["<rare>"], 0),
    ]
    for analyzed in (False, True):
        if analyzed:
            subprocess.run([cli, "analyze", path], check=True, capture_output=True)
        for name, query, expected, probes in cases:
            for flags in ([], ["--memory-mib", "1"]):
                run = subprocess.run([cli, "profile", path, "-", *flags], input=query,
                                     capture_output=True, text=True, check=True)
                count = int(re.search(r"filter_index_bindings=(\d+)", run.stderr)[1])
                if Counter(run.stdout.splitlines()) != Counter(expected) or count != (probes if analyzed else 0):
                    raise AssertionError((name, analyzed, flags, count, run.stderr, run.stdout))
                if name == "selective":
                    evaluated = int(re.search(r"filter_evaluations=(\d+)", run.stderr)[1])
                    if evaluated != (2 if analyzed else n + 2):
                        raise AssertionError((name, evaluated))
    print("filter placement: 7 cases in both readers, selective filter evaluations 152 -> 2")


def check_optional_reuse(cli, base):
    path, other = base / "optional.tb", base / "other-graph.tb"
    data = ("<urn:fixed> <urn:p> <urn:a> .\n"
            "<urn:fixed> <urn:p> <urn:b> .\n"
            "<urn:empty> <urn:q> <urn:d> .\n" +
            "".join(f"<urn:large> <urn:p> <urn:o{i}> .\n" for i in range(9)))
    for destination, triples in (
        (path, data), (other, "<urn:fixed> <urn:p> <urn:c> .\n"),
    ):
        subprocess.run([cli, "build", "-", destination], input=triples,
                       text=True, check=True, capture_output=True)

    def profile(query, expected, *, flags=(), scan_opens=None):
        run = subprocess.run([cli, "profile", path, "-", "--memory-mib", "1", *flags],
                             input=query, capture_output=True, text=True, check=True)
        actual = Counter(run.stdout.splitlines())
        c = re.search(r"algebra_scan_opens=(\d+)", run.stderr)
        if actual != Counter(expected) or (scan_opens is not None and (not c or int(c[1]) != scan_opens)):
            raise AssertionError((query, actual, run.stderr))

    # Reuse complete small scans and misses, but apply each outer filter to
    # every left row and preserve both duplicate bindings and unbound results.
    profile("SELECT ?k ?v { VALUES ?k { <urn:a> <urn:a> <urn:z> } "
            "OPTIONAL { <urn:fixed> <urn:p> ?v FILTER(?k = ?v) } }",
            ["<urn:a>\t<urn:a>"] * 2 + ["<urn:z>\t"], scan_opens=1)
    profile("SELECT ?k ?v { VALUES ?k { <urn:a> <urn:a> <urn:a> } "
            "OPTIONAL { <urn:empty> <urn:p> ?v } }",
            ["<urn:a>\t"] * 3, scan_opens=1)
    profile("SELECT ?v { VALUES ?k { <urn:a> <urn:a> <urn:a> } "
            "OPTIONAL { <urn:fixed> <urn:p> ?v } }",
            ["<urn:a>", "<urn:b>"] * 3, scan_opens=1)
    profile("SELECT ?v { VALUES ?v { UNDEF <urn:b> UNDEF <urn:z> } "
            "OPTIONAL { <urn:fixed> <urn:p> ?v } }",
            ["<urn:a>", "<urn:b>"] * 2 + ["<urn:b>", "<urn:z>"])
    profile("SELECT ?v { VALUES ?k { <urn:a> <urn:a> <urn:a> } "
            "OPTIONAL { <urn:large> <urn:p> ?v } }",
            [f"<urn:o{i}>" for i in range(9)] * 3, scan_opens=3)
    # The same syntactic probe occurs in two graphs with colliding local ID
    # ranges, and must not share a cached result across graph identities.
    profile("SELECT ?g ?v { GRAPH ?g { VALUES ?k { <urn:a> <urn:a> } "
            "OPTIONAL { <urn:fixed> <urn:p> ?v } } }",
            ["<urn:first>\t<urn:a>", "<urn:first>\t<urn:b>", "<urn:second>\t<urn:c>"] * 2,
            flags=("--named-graph", "<urn:first>", path, "--named-graph", "<urn:second>", other), scan_opens=2)

    probes = " ".join(f"OPTIONAL {{ <urn:empty> <urn:p> ?o{i} }}" for i in range(9))
    profile(f"SELECT ?k {{ VALUES ?k {{ <urn:a> <urn:a> <urn:a> }} {probes} }}",
            ["<urn:a>"] * 3, scan_opens=11)
    profile("SELECT ?v { VALUES ?k { <urn:a> <urn:a> <urn:a> } "
            "OPTIONAL { <urn:fixed> <urn:p> ?v } } LIMIT 1", ["<urn:a>"])
    print("small disk OPTIONAL: exact bags, bound/missing, capacity, and graph isolation")


def check_language_filter_placement(cli, base):
    path = base / "language-optional.tb"
    data = """
<urn:a> <urn:text> "first"@en .
<urn:b> <urn:text> "second"@en-US .
<urn:c> <urn:text> "third"@fr .
<urn:d> <urn:text> <urn:nonliteral> .
<urn:a> <urn:marker> <urn:m1> .
<urn:a> <urn:marker> <urn:m2> .
<urn:b> <urn:marker> <urn:m1> .
<urn:c> <urn:marker> <urn:m1> .
<urn:d> <urn:marker> <urn:m1> .
<urn:a> <urn:rating> "one"@en .
<urn:a> <urn:rating> "two"@fr .
<urn:c> <urn:rating> "three"@en .
<urn:d> <urn:rating> "four"@en .
"""
    subprocess.run([cli, "build", "-", path], input=data, text=True, check=True, capture_output=True)
    required = "?s <urn:text> ?text . ?s <urn:marker> ?m . "
    opt = "OPTIONAL { ?s <urn:rating> ?r } "
    predicate = 'FILTER(langMatches(lang(?text), "EN"))'
    cases = [
        # The mandatory rows produce duplicates, and b survives fall-back with
        # an unbound rating. The French and IRI text must stop before Optional.
        ("required text", required + opt + predicate,
         ['<urn:a>\t"one"@en', '<urn:a>\t"two"@fr'] * 2 + ['<urn:b>\t'], 4),
        # A term bound only at the OPTIONAL cannot be tested early.
        ("optional rating", required + opt + 'FILTER(langMatches(lang(?r), "en"))',
         ['<urn:a>\t"one"@en'] * 2 + ['<urn:c>\t"three"@en','<urn:d>\t"four"@en'], 6),
        # Ordinary group-level filtering must leave an inner LeftJoin condition untouched.
        ("inner predicate", required + 'OPTIONAL { ?s <urn:rating> ?r FILTER(langMatches(lang(?r), "en")) } ' + predicate,
         ['<urn:a>\t"one"@en'] * 2 + ['<urn:b>\t'], 4),
        ("multiple filters", required + opt + predicate + " FILTER(BOUND(?r))",
         ['<urn:a>\t"one"@en', '<urn:a>\t"two"@fr'] * 2, 6),
        ("mandatory type error", required + opt + 'FILTER(langMatches(lang(?s), "en"))', [], 0),
        # Sharing the required text variable in the optional triple must only
        # match the existing value, not bind it to a rating or create copies.
        ("shared required term", required + "OPTIONAL { ?s <urn:rating> ?text } " + predicate,
         ['<urn:a>\t', '<urn:a>\t', '<urn:b>\t'], 0),
    ]
    for name, group, answers, matches in cases:
        query = "SELECT ?s ?r { " + group + " }"
        for flags in ([], ["--memory-mib", "1"]):
            run = subprocess.run([cli, "profile", path, "-", *flags], input=query, text=True,
                                 capture_output=True, check=True)
            if Counter(run.stdout.splitlines()) != Counter(answers):
                raise AssertionError((name, flags, run.stdout, answers))
            observed = re.search(r"optional_matches=(\d+)", run.stderr)
            expected = 6 if name in ("required text", "mandatory type error") and not flags else matches
            if not observed or int(observed[1]) != expected:
                raise AssertionError((name, flags, expected, run.stderr))
    print("required language filter: preserves bags, unbound, and fallback in both readers")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cli", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as work:
        for skew in (False, True):
            check(args.cli, Path(work), skew)
        check_algorithm(args.cli, Path(work))
        check_filter(args.cli, Path(work))
        check_optional_reuse(args.cli, Path(work))
        check_language_filter_placement(args.cli, Path(work))


if __name__ == "__main__":
    main()
