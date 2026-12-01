#!/usr/bin/env python3
"""Check RDF term identity, OPTIONAL, and SPARQL Update against explicit answers and Jena."""

import argparse
from collections import Counter
from pathlib import Path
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("triplebit", type=Path)
    parser.add_argument("--jena-bin", type=Path)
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
        request = work / "request.ru"
        request.write_text(PREFIX + UPDATE, encoding="utf-8")
        run(cli, "sparql-update", db, request)
        if jena:
            run(jena / "tdb2.tdbupdate", "--loc", tdb, f"--update={request}")
        query("update-deleted-alias", 'ASK { ex:a ex:label "hello" }', False)
        query("update-installed-new-term", 'ASK { ex:a ex:label "bye"^^xsd:string }', True)


if __name__ == "__main__":
    main()
