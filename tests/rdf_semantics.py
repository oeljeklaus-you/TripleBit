#!/usr/bin/env python3
"""Check RDF term identity, OPTIONAL, and SPARQL Update against explicit answers and Jena."""

import argparse
from collections import Counter
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from lubm import check, jena_result, run, triplebit_result


PREFIX = "PREFIX ex: <urn:> PREFIX xsd: <http://www.w3.org/2001/XMLSchema#> "
DATA = r'''
<urn:a> <urn:label> "hello" .
<urn:a> <urn:label> "hello"^^<http://www.w3.org/2001/XMLSchema#string> .
<urn:a> <urn:label> "h\u0065llo" .
<urn:b> <urn:label> "bonjour"@FR .
<urn:a> <urn:p> <urn:b> .
<urn:b> <urn:p> <urn:c> .
'''
UPDATE = 'DELETE DATA { ex:a ex:label "hello"^^xsd:string }; INSERT DATA { ex:a ex:label "bye" }'


def w3c_syntax(cli, db, fixtures):
    # PositiveSyntaxTest11 and NegativeSyntaxTest11 entries from the W3C
    # syntax-query manifest at the revision pinned in CI.
    positive = ([f"syntax-BINDscope{i}.rq" for i in range(1, 6)] +
                [f"syntax-{op}-0{i}.rq" for op in ("exists", "not-exists") for i in range(1, 4)] +
                ["syntax-minus-01.rq"])
    negative = ([f"syntax-BINDscope{i}.rq" for i in range(6, 9)] +
                ["syn-bad-values-too-few.rq", "syn-bad-values-too-many.rq"])
    for name in positive + negative:
        path = fixtures / name
        if not path.is_file():
            raise FileNotFoundError(path)
        evaluations = []
        for mode in ((), ("--memory-mib", "1")):
            result = subprocess.run([cli, "query", db, path, *mode], capture_output=True, text=True)
            if name in positive:
                if result.returncode:
                    raise AssertionError(f"{name}: {result.stderr}")
                evaluations.append(triplebit_result(result.stdout, False))
            else:
                if result.returncode != 1 or result.stdout or not result.stderr.startswith("triplebit: line "):
                    raise AssertionError(f"{name}: expected a syntax error, got {result}")
                evaluations.append(result.stderr)
        if evaluations[0] != evaluations[1]:
            raise AssertionError(f"{name}: eager and bounded results differ: {evaluations}")
        print(f"W3C {name}: passed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("triplebit", type=Path)
    parser.add_argument("--jena-bin", type=Path)
    parser.add_argument("--w3c-syntax", type=Path, help="sparql/sparql11/syntax-query from w3c/rdf-tests")
    args = parser.parse_args()
    cli = args.triplebit.resolve()
    jena = args.jena_bin.resolve() if args.jena_bin else None
    with TemporaryDirectory(prefix="triplebit-rdf-") as temp:
        work = Path(temp)
        data, db, tdb = work / "data.nt", work / "graph.tb", work / "tdb"
        data.write_text(DATA, encoding="utf-8")
        run(cli, "build", data, db)
        if jena:
            tdb.mkdir()
            run(jena / "tdb2.tdbloader", "--loc", tdb, data)

        def query(label, text, expected):
            query_path = work / "query.rq"
            query_path.write_text(PREFIX + text, encoding="utf-8")
            ask = text.startswith("ASK")
            if jena:
                reference = run(jena / "tdb2.tdbquery", "--loc", tdb, "--query", query_path, "--results=JSON")
                check("Jena " + label, jena_result(reference.stdout, ask), expected)
            for mode in ((), ("--memory-mib", "1")):
                result = run(cli, "query", db, query_path, *mode)
                check(label, triplebit_result(result.stdout, ask), expected)
            print(f"{label}: passed")

        query("simple-literal-identity", 'ASK { ex:a ex:label "hello"^^xsd:string }', True)
        query("language-case", 'ASK { ex:b ex:label "bonjour"@fr }', True)
        query("bag-with-aliases", 'SELECT ?s { ?s ex:label ?o }', Counter({("<urn:a>",): 1, ("<urn:b>",): 1}))
        query("term-identity-join",
              'SELECT ?b { ex:a ex:p ?b . ex:a ex:label ?v FILTER(sameTerm(?v, "hello"^^xsd:string)) }',
              Counter({("<urn:b>",): 1}))
        query("left-join", 'SELECT ?s ?o { ?s ex:p ?m OPTIONAL { ?m ex:p ?o } }',
              Counter({("<urn:a>", "<urn:c>"): 1, ("<urn:b>", ""): 1}))
        query("correlated-exists", 'SELECT ?s { ?s ex:p ?o FILTER EXISTS { ?o ex:label ?label } }',
              Counter({("<urn:a>",): 1}))
        query("correlated-not-exists", 'SELECT ?s { ?s ex:p ?o FILTER NOT EXISTS { ?o ex:label ?label } }',
              Counter({("<urn:b>",): 1}))
        query("union-bag",
              'SELECT ?s { { ?s ex:p ?o } UNION { ?s ex:p ?o } }',
              Counter({("<urn:a>",): 2, ("<urn:b>",): 2}))
        query("bind-error-unbound",
              'SELECT ?s ?v { ?s ex:p ?o BIND((1 / 0) AS ?v) }',
              Counter({("<urn:a>", ""): 1, ("<urn:b>", ""): 1}))
        query("filter-error-drops-row",
              'SELECT ?s { ?s ex:p ?o FILTER((1 / 0) > 0) }', Counter())
        if args.w3c_syntax:
            w3c_syntax(cli, db, args.w3c_syntax)
        request = work / "request.ru"
        request.write_text(PREFIX + UPDATE, encoding="utf-8")
        run(cli, "sparql-update", db, request)
        if jena:
            run(jena / "tdb2.tdbupdate", "--loc", tdb, f"--update={request}")
        query("update-deleted-alias", 'ASK { ex:a ex:label "hello" }', False)
        query("update-installed-new-term", 'ASK { ex:a ex:label "bye"^^xsd:string }', True)


if __name__ == "__main__":
    main()
