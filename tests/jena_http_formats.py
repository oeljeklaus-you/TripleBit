"""Compare managed TripleBit CLI/HTTP formats against the pinned Jena TDB2."""
import argparse
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

import rdflib
from rdflib import Graph
from rdflib.compare import isomorphic
from rdflib.query import Result

from http_service import serving
from w3c_result_formats import MEDIA, normalize

GRAPH = "https://example.org/interop/named"
DATASET = r"""
@prefix ex: <https://example.org/interop/> .
ex:a ex:rank 1 ; ex:value "default only" .
ex:named {
    ex:a ex:rank 1 ; ex:value "café, gare\nligne 2"@fr ; ex:link _:shared .
    ex:b ex:rank 2 ; ex:value "001"^^ex:custom ; ex:label "typed" ; ex:link _:shared .
    ex:c ex:rank 3 ; ex:value "001"^^ex:custom ; ex:label "typed" .
    _:shared ex:label "shared" .
}
"""
SELECT = """
PREFIX ex: <https://example.org/interop/>
SELECT ?value ?label WHERE {
    GRAPH ex:named {
        ?s ex:rank ?rank ; ex:value ?value .
        OPTIONAL { ?s ex:label ?label }
    }
} ORDER BY ?rank
"""
CONSTRUCT = f"CONSTRUCT {{ ?s ?p ?o }} WHERE {{ GRAPH <{GRAPH}> {{ ?s ?p ?o }} }}"
RESULT_MEDIA = dict(MEDIA, xml="application/sparql-results+xml")
GRAPH_MEDIA = {
    "application/n-triples": "nt",
    "text/turtle": "turtle",
    "application/rdf+xml": "xml",
    "application/ld+json": "json-ld",
}


def checked(*args, data=None):
    return subprocess.check_output(args, input=data, timeout=45)


def query_http(url, query, media):
    return urlopen(Request(url + "/v1/sparql", data=query.encode("utf-8"),
                           headers={"Content-Type": "application/sparql-query", "Accept": media}), timeout=10)


def result(payload, fmt):
    if fmt != "xml":
        return normalize(payload, fmt)
    parsed = Result.parse(BytesIO(payload), format="xml")
    if parsed.type == "ASK":
        return parsed.askAnswer
    assert parsed.type == "SELECT"
    return parsed.vars, parsed.bindings


def check_remote_client(binary, jena, db, tmp, oracle):
    """Use Jena's real SPARQL Protocol clients, not our HTTP request builder."""
    base = "https://example.org/interop/"
    marker = f'<{base}remote> <{base}status> "confirmed"'
    insert = tmp / "remote-insert.ru"
    insert.write_text(f"INSERT DATA {{ GRAPH <{GRAPH}> {{ {marker} }} }}\n", encoding="utf-8")
    before = set(checked(binary, "dataset-export", db, "nquads").splitlines())
    head = checked(binary, "dataset-verify", db, "--with-version")
    expected_quad = f"{marker} <{GRAPH}> .".encode("utf-8")
    assert expected_quad not in before

    def remote(url, query, *, force_post=False):
        source = tmp / "remote-query.rq"
        source.write_text(query, encoding="utf-8")
        post = ("--post",) if force_post else ()
        return result(checked(jena / "rsparql", "--service", url + "/v1/sparql",
                              "--query", source, "--results=JSON", *post), "json")

    def update_command(url):
        return jena / "rupdate", "--service", url + "/v1/sparql", "--update", insert

    for disk in (False, True):
        with serving(binary, db, False, dataset=True, dataset_disk_reads=disk) as url:
            assert remote(url, SELECT) == oracle
            assert remote(url, f"ASK {{ GRAPH <{GRAPH}> {{ <{base}c> ?p ?o }} }}",
                          force_post=True) is True
            assert remote(url, f"ASK {{ <{base}c> ?p ?o }}", force_post=True) is False
            denied = subprocess.run(update_command(url), capture_output=True, timeout=45)
            assert denied.returncode != 0 and b"403" in denied.stderr, (disk, denied)
        assert checked(binary, "dataset-verify", db, "--with-version") == head
        assert set(checked(binary, "dataset-export", db, "nquads").splitlines()) == before

    with serving(binary, db, True, dataset=True) as url:
        checked(*update_command(url))
    assert checked(binary, "dataset-verify", db, "--with-version") != head
    assert set(checked(binary, "dataset-export", db, "nquads",
                       "--graph-memory-mib", "1").splitlines()) == before | {expected_quad}
    with serving(binary, db, False, dataset=True, dataset_disk_reads=True) as url:
        assert remote(url, f"ASK {{ GRAPH <{GRAPH}> {{ {marker} }} }}", force_post=True) is True
        assert remote(url, f"ASK {{ {marker} }}", force_post=True) is False
    print("Jena remote clients preserve bindings and write scope; exact named update survives reopen")



def check_graph_store_client(binary, jena, db, tmp):
    """Use Jena's Java RDFConnection for actual Graph Store request generation."""
    fixture = Path(__file__).resolve().with_name("JenaGraphStore.java")
    java_tmp = tmp / "java"
    java_tmp.mkdir()

    def client(url, phase):
        checked("java", "-Dfile.encoding=UTF-8", f"-Djava.io.tmpdir={java_tmp}",
                "--class-path", str(jena.parent / "lib" / "*"), fixture, url, phase)

    def snapshot():
        return set(checked(binary, "dataset-export", db, "nquads",
                           "--graph-memory-mib", "1").splitlines())

    before = snapshot()
    head = checked(binary, "dataset-verify", db, "--with-version")
    for disk in (False, True):
        with serving(binary, db, False, dataset=True, dataset_disk_reads=disk) as url:
            client(url, "read-only")
        assert checked(binary, "dataset-verify", db, "--with-version") == head
        assert snapshot() == before

    with serving(binary, db, True, dataset=True) as url:
        client(url, "write")

    base = b"https://example.org/interop/"
    expected = (b"<" + base + b"graph-store> <" + base + b'status> "persisted" <'
                + base + b"graph-store?scope=a&mode=b#named> .")
    new_head = checked(binary, "dataset-verify", db, "--with-version")
    assert expected not in before and snapshot() == before | {expected}
    assert new_head != head
    with serving(binary, db, False, dataset=True, dataset_disk_reads=True) as url:
        client(url, "reopen")
    assert checked(binary, "dataset-verify", db, "--with-version") == new_head
    assert snapshot() == before | {expected}
    print("Jena RDFConnection Graph Store CRUD preserves RDF scope and committed reopen")

def check(binary, jena, tmp):
    source = tmp / "dataset.trig"
    source.write_text(DATASET, encoding="utf-8")
    db, tdb, query_path = tmp / "managed", tmp / "tdb", tmp / "query.rq"
    checked(binary, "dataset-create", db)
    checked(sys.executable, "-m", "triplebit_http.rdf_import", db, "trig", source, "--binary", binary)
    checked(jena / "tdb2.tdbloader", "--loc", tdb, source)

    def jena_query(query, output):
        query_path.write_text(query, encoding="utf-8")
        return checked(jena / "tdb2.tdbquery", "--loc", tdb, "--query", query_path, f"--results={output}")

    cases = (
        (SELECT, ("csv", "tsv", "json", "xml"), None),
        (f"ASK {{ GRAPH <{GRAPH}> {{ <https://example.org/interop/a> ?p ?o }} }}", ("json", "xml"), True),
        ("ASK { <https://example.org/interop/c> ?p ?o }", ("json", "xml"), False),
    )
    with serving(binary, db, False, dataset=True) as url:
        for query, formats, boolean in cases:
            for fmt in formats:
                media = RESULT_MEDIA[fmt]
                oracle = result(jena_query(query, fmt), fmt)
                with query_http(url, query, media) as response:
                    assert response.status == 200 and response.headers.get_content_type() == media, fmt
                    payload = response.read()
                cli = checked(binary, "dataset-query", db, "-", "--format", fmt, data=query.encode("utf-8"))
                assert payload == cli, (fmt, "CLI and HTTP differ")
                actual = result(payload, fmt)
                assert actual == oracle, (fmt, actual, oracle)
                if boolean is not None:
                    assert actual is boolean, (query, actual)
                else:
                    assert len(actual[1]) == 3 and actual[1][1] == actual[1][2], (fmt, actual)
                print(f"{'SELECT' if boolean is None else f'ASK {boolean}'} {fmt.upper()} matches Jena")

        oracle = Graph().parse(data=jena_query(CONSTRUCT, "TURTLE"), format="turtle")
        assert len(oracle) == 11
        target = url + "/v1/data?graph=" + quote(GRAPH, safe="")
        for media, fmt in GRAPH_MEDIA.items():
            with urlopen(Request(target, headers={"Accept": media}), timeout=10) as response:
                assert response.headers.get_content_type() == media, media
                assert isomorphic(Graph().parse(data=response.read(), format=fmt), oracle), media
        with query_http(url, CONSTRUCT, "application/n-triples") as response:
            assert response.headers.get_content_type() == "application/n-triples"
            assert isomorphic(Graph().parse(data=response.read(), format="nt"), oracle)
        print("CONSTRUCT and four Graph Store representations match the Jena named graph")

        malformed = "SELECT {"
        query_path.write_text(malformed, encoding="utf-8")
        rejection = subprocess.run([jena / "tdb2.tdbquery", "--loc", tdb, "--query", query_path, "--results=JSON"],
                                   capture_output=True, timeout=45)
        assert rejection.returncode != 0 and b"at line 1, column 8" in rejection.stderr, rejection.stderr
        try:
            query_http(url, malformed, RESULT_MEDIA["json"])
        except HTTPError as error:
            with error:
                assert error.code == 400 and json.load(error)["code"] == "invalid_sparql"
        else:
            raise AssertionError("invalid SPARQL was accepted")
        print("Jena rejects malformed syntax; TripleBit rejects it with HTTP 400 invalid_sparql")

    check_graph_store_client(binary, jena, db, tmp)
    check_remote_client(binary, jena, db, tmp, result(jena_query(SELECT, "JSON"), "json"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("binary", type=Path)
    parser.add_argument("--jena-bin", required=True, type=Path)
    args = parser.parse_args()
    rdflib.NORMALIZE_LITERALS = False
    with tempfile.TemporaryDirectory() as directory:
        check(args.binary.resolve(), args.jena_bin.resolve(), Path(directory))
