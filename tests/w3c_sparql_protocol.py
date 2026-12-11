"""Run the in-scope pinned W3C SPARQL Protocol HTTP request sequences."""
import argparse
import csv
from io import StringIO
import http.client
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree

from rdflib import Graph, Literal, Namespace, RDF, RDFS, URIRef

from http_service import serving
from w3c_graph_store import CNT, HT, MF, headers

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

STATUS_CLASSES = {"StatusCode2xx": 2, "StatusCode3xx": 3, "StatusCode4xx": 4}
LOCAL_QUERY_DATASETS = {
    "query_dataset_default_graphs_get": (1, 2),
    "query_dataset_default_graphs_post": (1, 2),
    "query_dataset_named_graphs_get": (1, 2),
    "query_dataset_named_graphs_post": (1, 2),
    "query_dataset_full": (1, 2, 3),
    "query_multiple_dataset": (1, 2, 3),
}
# The manifest does not include data0. These probes only require a
# registered graph name for an empty ASK, a constant SELECT/CONSTRUCT or a MIME
# check of DESCRIBE; an explicitly empty local graph is sufficient.
EMPTY_QUERY_DATASETS = {
    "query_get", "query_post_form", "query_content_type_select",
    "query_content_type_ask", "query_content_type_describe", "query_content_type_construct",
}
SERVICE_BASE = "http://www.example/sparql/"
BASE_CASES = {"query_content_type_construct", "update_base_uri"}
DATA0 = "http://kasei.us/2009/09/sparql/data/data0.rdf"
RDF_RESULTS = {"application/rdf+xml": "xml", "text/turtle": "turtle", "application/n-triples": "nt"}
RESULTS_NS = "{http://www.w3.org/2005/sparql-results#}"
EXCLUDED = {
    **dict.fromkeys((
        "update_dataset_default_graph",
        "update_dataset_default_graphs", "update_dataset_named_graphs", "update_dataset_full",
    ), "protocol dataset selectors are not supported for updates"),
    "bad_update_dataset_conflict": "the dataset parameter is rejected before conflict validation",
}
UT = Namespace("http://www.w3.org/2009/sparql/tests/test-update#")


def register_test_graphs(fixture, entry, numbers, fixture_dir, endpoint):
    # Accept exactly the manifest's pinned local files. The graph labels may
    # look like links, but are used only as names in the local Graph Store.
    allowed = {}
    for n in numbers:
        path = fixture_dir / f"data{n}.nt"
        label = f"http://kasei.us/2009/09/sparql/data/data{n}.rdf"
        allowed[URIRef(path.as_uri())] = (path, label)
    seen = set()
    for node in fixture.objects(entry, UT.graphData):
        source = fixture.value(node, UT.graph, any=False)
        label = fixture.value(node, RDFS.label, any=False)
        assert source in allowed and source not in seen, (entry, source)
        path, name = allowed[source]
        assert str(label) == name, (entry, label)
        assert not path.is_symlink() and path.is_file(), path
        request = Request(endpoint + "/v1/data?" + urlencode({"graph": name}),
                          method="PUT", data=path.read_bytes(),
                          headers={"Content-Type": "application/n-triples"})
        with urlopen(request, timeout=15) as response:
            assert response.status == 201 and response.read() == b"", (entry, response.status)
        seen.add(source)
    assert seen == set(allowed), (entry, seen)


def request_sequence(fixture, entry, endpoint):
    action = fixture.value(entry, MF.action, any=False)
    requests = fixture.value(action, HT.requests, any=False)
    origin = urlsplit(endpoint)
    count = 0
    for request in fixture.items(requests):
        path = str(fixture.value(request, HT.absolutePath, any=False))
        assert path == "/sparql/" or path.startswith("/sparql/?"), path
        method = str(fixture.value(request, HT.methodName, any=False))
        node = fixture.value(request, HT.body, any=False)
        body = None
        if node is not None:
            chars = fixture.value(node, CNT.chars, any=False)
            encoding = str(fixture.value(node, CNT.characterEncoding, any=False)).lower()
            assert chars is not None and encoding in ("utf-8", "utf-16"), (entry, node)
            body = str(chars).encode(encoding)
        # urllib.request would add a Content-Type to POST bodies and could
        # follow redirects. Test the request and the first response as written.
        connection = http.client.HTTPConnection(origin.hostname, origin.port, timeout=15)
        try:
            connection.request(method, "/v1/sparql" + path.removeprefix("/sparql/"),
                               body=body, headers=headers(fixture, request))
            response = connection.getresponse()
            payload = response.read()
            media = response.headers.get_content_type()
        finally:
            connection.close()
        expected = fixture.value(request, HT.resp, any=False)
        allowed = {STATUS_CLASSES[str(value).rsplit("#", 1)[1]]
                   for value in fixture.objects(expected, MF.expectedStatusClass)}
        assert response.status // 100 in allowed, (entry, response.status, allowed, payload[:300])
        expected_format = fixture.value(expected, MF.expectedFormat, any=False)
        if expected_format is not None:
            kind = str(expected_format)
            name = str(entry).rsplit("#", 1)[1]
            if kind == "boolean":
                expectation = fixture.value(expected, MF.expectedBoolean, any=False)
                if expectation is None:
                    assert name == "query_content_type_ask" and body == b"ASK {}"
                    expected_bool = True
                else:
                    expected_bool = expectation.toPython()
                if media == "application/sparql-results+json":
                    actual = json.loads(payload)["boolean"]
                else:
                    assert media == "application/sparql-results+xml", (entry, media)
                    root = ElementTree.fromstring(payload)
                    answer = root.find(RESULTS_NS + "boolean")
                    assert answer is not None and answer.text in ("true", "false"), (entry, payload)
                    actual = answer.text == "true"
                assert actual is expected_bool, (entry, actual, expected_bool)
            elif kind == "tabular":
                assert name == "query_content_type_select" and body == b"SELECT (1 AS ?value) {}"
                integer = "http://www.w3.org/2001/XMLSchema#integer"
                if media == "application/sparql-results+json":
                    doc = json.loads(payload)
                    assert doc["head"]["vars"] == ["value"] and doc["results"]["bindings"] == [
                        {"value": {"type": "literal", "value": "1", "datatype": integer}}]
                elif media == "application/sparql-results+xml":
                    result = ElementTree.fromstring(payload)
                    var, = result.findall(f"{RESULTS_NS}head/{RESULTS_NS}variable")
                    value, = result.findall(
                        f"{RESULTS_NS}results/{RESULTS_NS}result/{RESULTS_NS}binding/{RESULTS_NS}literal")
                    assert var.attrib["name"] == "value" and value.text == "1" and value.attrib["datatype"] == integer
                elif media == "text/csv":
                    assert list(csv.reader(StringIO(payload.decode()))) == [["value"], ["1"]]
                elif media == "text/tab-separated-values":
                    assert payload.decode().splitlines() in (["?value", "1"], ["?value", '"1"^^<' + integer + '>'])
                else:
                    raise AssertionError((entry, media))
            else:
                assert kind == "RDF" and media in RDF_RESULTS, (entry, kind, media)
                parsed = Graph().parse(data=payload, format=RDF_RESULTS[media])
                if name == "query_content_type_describe":
                    assert body == b"DESCRIBE <http://example.org/>" and len(parsed) == 0
                else:
                    assert name == "query_content_type_construct" and body == b"CONSTRUCT { <s> <p> 1 } WHERE {}"
                    assert set(parsed) == {(URIRef(SERVICE_BASE + "s"), URIRef(SERVICE_BASE + "p"), Literal(1))}
        count += 1
    assert count, entry
    return count


def check(binary, manifest):
    fixture = Graph().parse(manifest, format="turtle")
    root = fixture.value(predicate=RDF.type, object=MF.Manifest, any=False)
    entries = list(fixture.items(fixture.value(root, MF.entries, any=False)))
    assert len(entries) == 34
    with tempfile.TemporaryDirectory() as tmp:
        requests, passed, excluded, scoped = 0, 0, set(), set()
        for entry in entries:
            name = str(entry).rsplit("#", 1)[1]
            if name in EXCLUDED:
                print(f"{name}: excluded: {EXCLUDED[name]}")
                excluded.add(name)
                continue
            assert not list(fixture.objects(entry, UT.data)), entry
            numbers = LOCAL_QUERY_DATASETS.get(name)
            empty_graph = name in EMPTY_QUERY_DATASETS
            local_graphs = bool(numbers) or empty_graph
            use_base = name in BASE_CASES
            if not numbers:
                assert not list(fixture.objects(entry, UT.graphData)), entry
            if local_graphs or use_base:
                scoped.add(name)
            for disk in ((False, True) if name in scoped else (False,)):
                mode = "disk" if disk else "eager"
                db = Path(tmp) / f"{name}-{mode}"
                subprocess.run([binary, "dataset-create", db], check=True, timeout=30, stdout=subprocess.DEVNULL)
                if empty_graph:
                    subprocess.run([binary, "dataset-update", db, "-"], check=True, timeout=30,
                                   input=f"CREATE GRAPH <{DATA0}>".encode(), stderr=subprocess.DEVNULL)
                with serving(binary, db, True, dataset=True, dataset_disk_reads=disk,
                             service_base=SERVICE_BASE if use_base else None) as endpoint:
                    if numbers:
                        register_test_graphs(fixture, entry, numbers, manifest.parent, endpoint)
                    requests += request_sequence(fixture, entry, endpoint)
                if name == "update_base_uri":
                    actual = subprocess.check_output([binary, "dataset-export", db, "nquads"], text=True, timeout=15)
                    assert actual.splitlines() == [f"<http://example.org/s> <http://example.org/p> "
                                                    f"<{SERVICE_BASE}test> <http://example.org/protocol-base-test/> ."]
                print(f"{name} ({mode}): passed")
            passed += 1
        assert excluded == set(EXCLUDED) and scoped == set(LOCAL_QUERY_DATASETS) | EMPTY_QUERY_DATASETS | BASE_CASES
        assert passed == 29 and requests == 44
        print(f"{passed} SPARQL Protocol sequences passed across {requests} requests ({len(scoped)} on eager and disk)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("binary", type=Path)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    check(args.binary.resolve(), args.manifest.resolve())
