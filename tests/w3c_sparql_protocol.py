"""Run the in-scope pinned W3C SPARQL Protocol HTTP request sequences."""
import argparse
import http.client
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit
from xml.etree import ElementTree

from rdflib import Graph, Namespace, RDF

from http_service import serving
from w3c_graph_store import CNT, HT, MF, headers

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

STATUS_CLASSES = {"StatusCode2xx": 2, "StatusCode3xx": 3, "StatusCode4xx": 4}
EXCLUDED = {
    "query_post_form": "this form POST puts the graph selector in the URL, not in the form body",
    **dict.fromkeys((
        "query_dataset_default_graphs_get", "query_dataset_default_graphs_post",
        "query_dataset_named_graphs_post", "query_dataset_named_graphs_get", "query_dataset_full",
        "query_multiple_dataset", "query_get", "query_content_type_select", "query_content_type_ask",
        "query_content_type_describe", "query_content_type_construct",
    ), "requires provisioning the manifest's graph fixtures as locally registered IRIs"),
    **dict.fromkeys((
        "update_dataset_default_graph",
        "update_dataset_default_graphs", "update_dataset_named_graphs", "update_dataset_full",
    ), "protocol dataset selectors are not supported for updates"),
    "update_base_uri": "the service does not supply an implicit base for relative IRIs",
    "bad_update_dataset_conflict": "the dataset parameter is rejected before conflict validation",
}
UT = Namespace("http://www.w3.org/2009/sparql/tests/test-update#")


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
        requests, passed, excluded = 0, 0, set()
        for entry in entries:
            name = str(entry).rsplit("#", 1)[1]
            if name in EXCLUDED:
                print(f"{name}: excluded: {EXCLUDED[name]}")
                excluded.add(name)
                continue
            assert not list(fixture.objects(entry, UT.graphData)), entry
            assert not list(fixture.objects(entry, UT.data)), entry
            db = Path(tmp) / name
            subprocess.run([binary, "dataset-create", db], check=True, timeout=30, stdout=subprocess.DEVNULL)
            with serving(binary, db, True, dataset=True) as endpoint:
                requests += request_sequence(fixture, entry, endpoint)
            print(f"{name}: passed")
            passed += 1
        assert excluded == set(EXCLUDED) and passed == 16
        print(f"{passed} SPARQL Protocol sequences passed across {requests} requests")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("binary", type=Path)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    check(args.binary.resolve(), args.manifest.resolve())
