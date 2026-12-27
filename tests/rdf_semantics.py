#!/usr/bin/env python3
"""Check RDF term identity, OPTIONAL, and SPARQL Update against explicit answers and Jena."""

import argparse
from collections import Counter
import json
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


def jena_boolean_bag(output):
    """Strict independent typed boolean/IRI/unbound fixture parser."""
    result = json.loads(output)
    columns = result["head"]["vars"]
    assert len(columns) == len(set(columns))
    def rdf(term):
        if term is None:
            return ""
        if term["type"] == "uri":
            return f"<{term['value']}>"
        assert term["type"] in ("literal", "typed-literal") and term["datatype"] == "http://www.w3.org/2001/XMLSchema#boolean"
        assert term["value"] in ("true", "false")
        return f'"{term["value"]}"^^<{term["datatype"]}>'
    return Counter(tuple(rdf(row.get(col)) for col in columns) for row in result["results"]["bindings"])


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
                actual = jena_boolean_bag(reference.stdout) if label.startswith(("bind-exists-", "bind-not-exists", "select-exists-", "select-not-exists")) else jena_result(reference.stdout, ask)
                if label == "select-not-exists-trailing-values" and actual != expected:
                    # Pinned Jena 5.4.0 evaluates this expression before the
                    # trailing VALUES mapping; W3C algebra §18.2.4.3–.4 joins
                    # VALUES first. Preserve the exact observed mismatch,
                    # not a comparator relaxation for any other case.
                    false = '"false"^^<http://www.w3.org/2001/XMLSchema#boolean>'
                    check("Known Jena trailing VALUES divergence", actual,
                          Counter({("<urn:a>",false):1,("<urn:b>",false):1}))
                    print(label + ": Jena known divergence (both false); native uses independent W3C oracle")
                else:
                    check("Jena " + label, actual, expected)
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
        boolean_true = '"true"^^<http://www.w3.org/2001/XMLSchema#boolean>'
        boolean_false = '"false"^^<http://www.w3.org/2001/XMLSchema#boolean>'
        query("bind-exists-typed-bag",
              'SELECT * { VALUES ?s { ex:a ex:a ex:b UNDEF } BIND(EXISTS { ?s ex:p ex:b } AS ?has) }',
              Counter({("<urn:a>", boolean_true): 2, ("<urn:b>", boolean_false): 1, ("", boolean_true): 1}))
        query("bind-not-exists",
              'SELECT ?s ?has { ?s ex:p ?o BIND(NOT EXISTS { ?o ex:label ?local } AS ?has) }',
              Counter({("<urn:a>", boolean_false): 1, ("<urn:b>", boolean_true): 1}))
        query("bind-exists-nested",
              'SELECT ?s ?has { ?s ex:p ?o BIND(EXISTS { ?o ex:label ?local FILTER EXISTS { ?s ex:p ?o } } AS ?has) }',
              Counter({("<urn:a>", boolean_true): 1, ("<urn:b>", boolean_false): 1}))
        query("bind-exists-short-circuit",
              'SELECT ?has { BIND(IF(false, EXISTS { ?x ?y ?z }, true) AS ?has) }',
              Counter({(boolean_true,): 1}))
        query("select-exists-typed-bag",
              'SELECT ?s (EXISTS { ?s ex:p ex:b } AS ?has) ?local { VALUES ?s { ex:a ex:a ex:b UNDEF } }',
              Counter({("<urn:a>", boolean_true, ""): 2, ("<urn:b>", boolean_false, ""): 1, ("", boolean_true, ""): 1}))
        query("select-not-exists-trailing-values",
              'SELECT ?s (NOT EXISTS { ?s ex:p ex:b } AS ?has) {} VALUES ?s { ex:a ex:b }',
              Counter({("<urn:a>", boolean_false):1, ("<urn:b>", boolean_true):1}))
        query("select-exists-distinct-order-slice",
              'SELECT DISTINCT ?s (EXISTS { ?s ex:p ex:b } AS ?has) { VALUES ?s { ex:a ex:a ex:b } } ORDER BY DESC(?has) ?s LIMIT 1 OFFSET 1',
              Counter({("<urn:b>",boolean_false):1}))
        query("select-exists-nested-subquery",
              'SELECT ?s ?has { { SELECT ?s (EXISTS { ?s ex:p ex:b } AS ?has) { VALUES ?s { ex:a ex:b } } } }',
              Counter({("<urn:a>",boolean_true):1,("<urn:b>",boolean_false):1}))
        query("select-exists-short-circuit",
              'SELECT (true || EXISTS { ?x ?y ?z } AS ?has) {}',
              Counter({(boolean_true,):1}))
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
        # Same default/named assertions in two readers and Jena. The
        # earlier standalone default fixture already includes the p triples.
        named_nt, named_tb = work / "named.nt", work / "named.tb"
        named_nt.write_text('<urn:a> <urn:p> <urn:b> .\n<urn:b> <urn:p> <urn:c> .\n<urn:b> <urn:q> <urn:tag> .\n')
        run(cli, "build", named_nt, named_tb)
        if jena:
            dataset = work / "named.trig"
            dataset.write_text('{ <urn:a> <urn:p> <urn:b> . <urn:b> <urn:p> <urn:c> . }\n'
                               '<urn:g> { ' + named_nt.read_text() + ' }')
            tdb_named = work / "tdb-named"
            tdb_named.mkdir()
            run(jena / "tdb2.tdbloader", "--loc", tdb_named, dataset)
        for label,text,truth in (
            ("bind-exists-named-active",
             "SELECT ?s ?has { GRAPH ex:g { ?s ex:p ?o BIND(EXISTS { ?s ex:q ?local } AS ?has) } }",
             Counter({("<urn:a>", boolean_false):1, ("<urn:b>", boolean_true):1})),
            ("bind-exists-explicit-graph",
             "SELECT ?s ?has { ?s ex:p ?o BIND(EXISTS { GRAPH ex:g { ?s ex:q ?local } } AS ?has) }",
             Counter({("<urn:a>", boolean_false):1, ("<urn:b>", boolean_true):1})),
            ("select-exists-root-active",
             "SELECT ?s (EXISTS { ?s ex:q ?local } AS ?has) { GRAPH ex:g { ?s ex:p ?o } }",
             Counter({("<urn:a>", boolean_false):1, ("<urn:b>", boolean_false):1})),
            ("select-exists-explicit-graph",
             "SELECT ?s (EXISTS { GRAPH ex:g { ?s ex:q ?local } } AS ?has) { ?s ex:p ?o }",
             Counter({("<urn:a>", boolean_false):1, ("<urn:b>", boolean_true):1})),
            ("select-exists-named-subquery-active",
             "SELECT ?s ?has { GRAPH ex:g { { SELECT ?s (EXISTS { ?s ex:q ?local } AS ?has) { ?s ex:p ?o } } } }",
             Counter({("<urn:a>",boolean_false):1,("<urn:b>",boolean_true):1})),
            ("bind-exists-variable-active",
             "SELECT ?g ?s ?has { GRAPH ?g { ?s ex:p ?o BIND(EXISTS { ?s ex:q ?local } AS ?has) } }",
             Counter({("<urn:g>", "<urn:a>", boolean_false):1, ("<urn:g>", "<urn:b>", boolean_true):1})),
        ):
            query_path=work/"named-query.rq"
            query_path.write_text(PREFIX+text)
            if jena:
                reference=run(jena/"tdb2.tdbquery","--loc",tdb_named,"--query",query_path,"--results=JSON")
                check("Jena "+label,jena_boolean_bag(reference.stdout),truth)
            for mode in ((),("--memory-mib","1")):
                actual=run(cli,"query",db,query_path,"--named-graph","<urn:g>",named_tb,*mode)
                check(label,triplebit_result(actual.stdout,False),truth)
            print(label+": passed")



    from order_exists_semantics import qualify
    qualify(cli, jena)

    from having_exists_semantics import qualify as qualify_having
    qualify_having(cli, jena)

    from grouped_select_exists_semantics import qualify as qualify_grouped_projection
    qualify_grouped_projection(cli, jena)

    from grouped_order_exists_semantics import qualify as qualify_grouped_order
    qualify_grouped_order(cli, jena)

    from conditional_aggregate_exists_semantics import qualify as qualify_conditional_aggregate
    qualify_conditional_aggregate(cli, jena)

    from conditional_distinct_aggregate_exists_semantics import qualify as qualify_conditional_distinct
    qualify_conditional_distinct(cli, jena)

    from conditional_arithmetic_exists_semantics import qualify as qualify_conditional_arithmetic
    qualify_conditional_arithmetic(cli, jena)

    from group_key_exists_semantics import qualify as qualify_group_key_exists
    qualify_group_key_exists(cli, jena)

    from multiple_group_key_exists_semantics import qualify as qualify_multiple_group_keys
    qualify_multiple_group_keys(cli, jena)

    from sum_error_semantics import qualify as qualify_sum_errors
    qualify_sum_errors(cli, jena)


if __name__ == "__main__":
    main()
