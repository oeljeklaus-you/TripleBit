"""Zero-length sequences must respect the graph-node domain of fresh paths.

SPARQL 1.1 sections 18.2.2.4 (sequence translation) and 18.4 (path
evaluation) define independent endpoints and a subject/object graph-node
set. Compare explicit typed bags, and equivalent expanded patterns where
applicable, over native managed memory/disk and both actual HTTP modes.
"""
from contextlib import ExitStack
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.request import Request, urlopen

from http_service import serving


def uri(value):
    return {"type": "uri", "value": "urn:" + value}


def rows(name, *values):
    return [{name: uri(value)} for value in values]


def bag(bindings):
    return sorted(json.dumps(row, sort_keys=True) for row in bindings)


def normalize(document):
    if "boolean" in document:
        return document["boolean"]
    return bag(document["results"]["bindings"])


CASES = [
    ("absent forward", "SELECT ?o { <urn:abs> <urn:p>*/<urn:q>* ?o }",
     "SELECT ?o { <urn:abs> <urn:p>* ?mid . ?mid <urn:q>* ?o }", []),
    ("absent reverse", "SELECT ?s { ?s <urn:p>*/<urn:q>* <urn:abs> }",
     "SELECT ?s { ?s <urn:p>* ?mid . ?mid <urn:q>* <urn:abs> }", []),
    ("fixed ends", "ASK { <urn:abs> <urn:p>*/<urn:q>* <urn:abs> }",
     "ASK { <urn:abs> <urn:p>* ?mid . ?mid <urn:q>* <urn:abs> }", True),
    ("different fixed ends", "ASK { <urn:abs> <urn:p>*/<urn:q>* <urn:missing> }",
     "ASK { <urn:abs> <urn:p>* ?mid . ?mid <urn:q>* <urn:missing> }", False),
    ("three fixed-end segments", "ASK { <urn:abs> <urn:p>*/<urn:q>*/<urn:r>* <urn:abs> }",
     "ASK { <urn:abs> <urn:p>* ?m1 . ?m1 <urn:q>* ?m2 . ?m2 <urn:r>* <urn:abs> }", False),
    ("single fixed star", "SELECT ?o { <urn:abs> <urn:p>* ?o }", None, rows("o", "abs")),
    ("predicate-only term", "SELECT ?o { <urn:p> <urn:p>*/<urn:q>* ?o }",
     "SELECT ?o { <urn:p> <urn:p>* ?mid . ?mid <urn:q>* ?o }", []),
    ("present node", "SELECT ?o { <urn:a> <urn:p>*/<urn:q>* ?o }",
     "SELECT ?o { <urn:a> <urn:p>* ?mid . ?mid <urn:q>* ?o }", rows("o", "a", "b")),
    ("graph-local absence", "SELECT ?o { GRAPH <urn:g> { <urn:abs> <urn:p>*/<urn:q>* ?o } }",
     "SELECT ?o { GRAPH <urn:g> { <urn:abs> <urn:p>* ?mid . ?mid <urn:q>* ?o } }", []),
    ("graph-local presence", "SELECT ?o { GRAPH <urn:other> { <urn:abs> <urn:p>*/<urn:q>* ?o } }",
     "SELECT ?o { GRAPH <urn:other> { <urn:abs> <urn:p>* ?mid . ?mid <urn:q>* ?o } }",
     rows("o", "abs", "b")),
    ("nested inverse", "SELECT ?o { <urn:abs> ^(<urn:p>*/<urn:q>*) ?o }",
     "SELECT ?o { ?o <urn:p>* ?mid . ?mid <urn:q>* <urn:abs> }", []),
    ("alternative sequence", "SELECT ?o { <urn:abs> ((<urn:p>*/<urn:q>*)|<urn:r>*) ?o }",
     "SELECT ?o { { <urn:abs> <urn:p>* ?mid . ?mid <urn:q>* ?o } UNION { <urn:abs> <urn:r>* ?o } }",
     rows("o", "abs")),
    ("outer optional", "SELECT ?o { <urn:abs> (<urn:p>*/<urn:q>*)? ?o }", None, rows("o", "abs")),
    ("outer star", "SELECT ?o { <urn:abs> (<urn:p>*/<urn:q>*)* ?o }", None, rows("o", "abs")),
    ("outer plus", "SELECT ?o { <urn:abs> (<urn:p>*/<urn:q>*)+ ?o }", None, []),
    ("outer plus viable alternative", "SELECT ?o { <urn:abs> ((<urn:p>*/<urn:q>*)|<urn:r>*)+ ?o }",
     None, rows("o", "abs")),
    ("optional duplicate and unbound",
     "SELECT ?n ?o { VALUES ?n { <urn:a> <urn:a> UNDEF } OPTIONAL { <urn:abs> <urn:p>*/<urn:q>* ?o } }",
     "SELECT ?n ?o { VALUES ?n { <urn:a> <urn:a> UNDEF } OPTIONAL { <urn:abs> <urn:p>* ?mid . ?mid <urn:q>* ?o } }",
     rows("n", "a", "a") + [{}]),
    ("values duplicate and undef",
     "SELECT ?s ?o { VALUES ?s { <urn:a> <urn:a> <urn:abs> UNDEF } ?s <urn:p>*/<urn:q>* ?o }",
     "SELECT ?s ?o { VALUES ?s { <urn:a> <urn:a> <urn:abs> UNDEF } ?s <urn:p>* ?mid . ?mid <urn:q>* ?o }",
     [{"s": uri("a"), "o": uri(v)} for v in ("a", "b")] * 3 + [{"s": uri("b"), "o": uri("b")}]),
    ("nullable alternative bag", "SELECT ?o { <urn:abs> (<urn:p>*|<urn:q>*) ?o }",
     "SELECT ?o { {<urn:abs> <urn:p>* ?o} UNION {<urn:abs> <urn:q>* ?o} }", rows("o", "abs", "abs")),
    ("correlation single substituted end",
     "SELECT ?s WHERE { VALUES ?s { <urn:a> <urn:abs> } FILTER EXISTS { ?s <urn:p>*/<urn:q>* ?o } }",
     "SELECT ?s WHERE { VALUES ?s { <urn:a> <urn:abs> } FILTER EXISTS { ?s <urn:p>* ?mid . ?mid <urn:q>* ?o } }",
     rows("s", "a")),
    ("correlation both substituted ends",
     "SELECT ?s WHERE { VALUES ?s { <urn:abs> } FILTER EXISTS { ?s <urn:p>*/<urn:q>* ?s } }",
     "SELECT ?s WHERE { VALUES ?s { <urn:abs> } FILTER EXISTS { ?s <urn:p>* ?mid . ?mid <urn:q>* ?s } }",
     rows("s", "abs")),
]


# Additional independently derived controls: preserve valid alternative
# multiplicity rather than dropping every absent-node identity, and
# distinguish syntax variables from previously bound constants.
CASES += [
    ("mixed nullable alternative bag",
     "SELECT ?o { <urn:abs> ((<urn:p>*/<urn:q>*)|<urn:r>*|<urn:p>*) ?o }",
     "SELECT ?o { { <urn:abs> <urn:p>* ?mid . ?mid <urn:q>* ?o } UNION { <urn:abs> <urn:r>* ?o } UNION { <urn:abs> <urn:p>* ?o } }",
     rows("o", "abs", "abs")),
    ("mixed nullable reverse bag",
     "SELECT ?s { ?s ((<urn:p>*/<urn:q>*)|<urn:r>*|<urn:p>*) <urn:abs> }",
     "SELECT ?s { { ?s <urn:p>* ?mid . ?mid <urn:q>* <urn:abs> } UNION { ?s <urn:r>* <urn:abs> } UNION { ?s <urn:p>* <urn:abs> } }",
     rows("s", "abs", "abs")),
    ("mixed nullable optional dedup",
     "SELECT ?o { <urn:abs> ((<urn:p>*/<urn:q>*)|<urn:r>*|<urn:p>*)? ?o }",
     None, rows("o", "abs")),
    ("mixed nullable inverse",
     "SELECT ?o { <urn:abs> ^((<urn:p>*/<urn:q>*)|<urn:r>*) ?o }",
     "SELECT ?o { { ?o <urn:p>* ?mid . ?mid <urn:q>* <urn:abs> } UNION { ?o <urn:r>* <urn:abs> } }",
     rows("o", "abs")),
    ("fixed ends plus of sequence",
     "ASK { <urn:abs> (<urn:p>*/<urn:q>*)+ <urn:abs> }", None, False),
    ("bound last remains variable",
     "SELECT ?o { VALUES ?o { <urn:abs> } <urn:abs> <urn:p>*/<urn:q>* ?o }",
     "SELECT ?o { VALUES ?o { <urn:abs> } <urn:abs> <urn:p>* ?mid . ?mid <urn:q>* ?o }", []),
    ("both VALUES-bound remain variables",
     "SELECT ?s ?o { VALUES (?s ?o) { (<urn:abs> <urn:abs>) } ?s <urn:p>*/<urn:q>* ?o }",
     "SELECT ?s ?o { VALUES (?s ?o) { (<urn:abs> <urn:abs>) } ?s <urn:p>* ?mid . ?mid <urn:q>* ?o }", []),
]


def main(binary):
    with tempfile.TemporaryDirectory(prefix="triplebit-path-domain-") as tmp:
        root = Path(tmp)
        dataset, query_file, update = root / "dataset", root / "query.rq", root / "input.ru"
        update.write_text(
            "INSERT DATA { <urn:a> <urn:p> <urn:b> . "
            "GRAPH <urn:g> { <urn:x> <urn:p> <urn:y> . } "
            "GRAPH <urn:other> { <urn:abs> <urn:p> <urn:b> . } }", encoding="utf-8")

        def cmd(*args):
            return subprocess.check_output([str(binary), *map(str, args)], timeout=30)

        cmd("dataset-create", dataset)
        cmd("dataset-update", dataset, update)
        with ExitStack() as stack:
            urls = [stack.enter_context(serving(binary, dataset, False, dataset=True, dataset_disk_reads=disk))
                    for disk in (False, True)]

            def query(text, expected, label):
                query_file.write_text(text, encoding="utf-8")
                results = [normalize(json.loads(cmd("dataset-query", dataset, query_file, "--format", "json"))),
                           normalize(json.loads(cmd("dataset-query", dataset, query_file, "--graph-memory-mib",
                                                    "1", "--format", "json")))]
                for url in urls:
                    request = Request(url + "/v1/sparql", data=text.encode("utf-8"),
                                      headers={"Content-Type": "application/sparql-query",
                                               "Accept": "application/sparql-results+json"})
                    with urlopen(request, timeout=20) as response:
                        results.append(normalize(json.load(response)))
                want = expected if isinstance(expected, bool) else bag(expected)
                if any(actual != want for actual in results):
                    raise AssertionError((label, text, want, results))

            for label, combined, expanded, expected in CASES:
                query(combined, expected, label)
                if expanded:
                    query(expanded, expected, label + " expanded")
    print(f"{len(CASES)} exact zero-length path cases passed on native memory/disk and HTTP memory/disk")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
