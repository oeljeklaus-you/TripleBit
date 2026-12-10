"""Run the in-scope pinned W3C SPARQL Protocol HTTP request sequences."""
import argparse
import http.client
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree

from rdflib import Graph, Namespace, RDF, RDFS, URIRef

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
EXCLUDED = {
    "query_post_form": "this form POST puts the graph selector in the URL, not in the form body",
    **dict.fromkeys((
        "query_get", "query_content_type_select", "query_content_type_ask",
        "query_content_type_describe", "query_content_type_construct",
    ), "data0 is not provided as a manifest-local fixture"),
    **dict.fromkeys((
        "update_dataset_default_graph",
        "update_dataset_default_graphs", "update_dataset_named_graphs", "update_dataset_full",
    ), "protocol dataset selectors are not supported for updates"),
    "update_base_uri": "the service does not supply an implicit base for relative IRIs",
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
            assert str(expected_format) == "boolean", (entry, expected_format)
            expected_bool = fixture.value(expected, MF.expectedBoolean, any=False).toPython()
            if media == "application/sparql-results+json":
                actual = json.loads(payload)["boolean"]
            else:
                assert media == "application/sparql-results+xml", (entry, media)
                root = ElementTree.fromstring(payload)
                answer = root.find("{http://www.w3.org/2005/sparql-results#}boolean")
                assert answer is not None and answer.text in ("true", "false"), (entry, payload)
                actual = answer.text == "true"
            assert actual is expected_bool, (entry, actual, expected_bool)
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
            if numbers:
                scoped.add(name)
            else:
                assert not list(fixture.objects(entry, UT.graphData)), entry
            for disk in ((False, True) if numbers else (False,)):
                mode = "disk" if disk else "eager"
                db = Path(tmp) / f"{name}-{mode}"
                subprocess.run([binary, "dataset-create", db], check=True, timeout=30, stdout=subprocess.DEVNULL)
                with serving(binary, db, True, dataset=True, dataset_disk_reads=disk) as endpoint:
                    if numbers:
                        register_test_graphs(fixture, entry, numbers, manifest.parent, endpoint)
                    requests += request_sequence(fixture, entry, endpoint)
                print(f"{name} ({mode}): passed")
            passed += 1
        assert excluded == set(EXCLUDED) and scoped == set(LOCAL_QUERY_DATASETS)
        assert passed == 22 and requests == 28
        print(f"{passed} SPARQL Protocol sequences passed across {requests} requests (six on eager and disk)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("binary", type=Path)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    check(args.binary.resolve(), args.manifest.resolve())
