"""Run pinned W3C indirect Graph Store request sequences against managed HTTP."""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from rdflib import Graph, Namespace, RDF
from rdflib.compare import isomorphic

from http_service import serving

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

MF = Namespace("http://www.w3.org/2001/sw/DataAccess/tests/test-manifest#")
HT = Namespace("http://www.w3.org/2011/http#")
CNT = Namespace("http://www.w3.org/2011/content#")
STATUS = {"OK": 200, "Created": 201, "Accepted": 202, "NoContent": 204, "NotFound": 404}
EXCLUDED = {
    "post_get_new_graph": "POST to an unnamed target does not allocate a graph IRI",
    "post_get_post_get_indirect": "multipart graph merge is not implemented",
}


def headers(fixture, node):
    values = fixture.value(node, HT.headers, any=False)
    return {str(fixture.value(h, HT.fieldName, any=False)).lower():
            str(fixture.value(h, HT.fieldValue, any=False))
            for h in fixture.items(values)} if values else {}


def request_sequence(fixture, entry, endpoint):
    connection = fixture.value(entry, MF.action, any=False)
    requests = fixture.value(connection, HT.requests, any=False)
    count = 0
    for request in fixture.items(requests):
        path = str(fixture.value(request, HT.absolutePath, any=False))
        assert path.startswith("/gsp?") and "$LOCATION$" not in path, path
        method = str(fixture.value(request, HT.methodName, any=False))
        body = fixture.value(request, HT.body, any=False)
        text = fixture.value(body, CNT.chars, any=False) if body is not None else None
        expected = fixture.value(request, HT.resp, any=False)
        statuses = [STATUS[str(status).rsplit("#", 1)[1]] for status in fixture.objects(expected, MF.expectedStatus)]
        req = Request(endpoint + "/v1/data" + path.removeprefix("/gsp"), method=method,
                      data=str(text).encode("utf-8") if text is not None else None, headers=headers(fixture, request))
        try:
            response = urlopen(req, timeout=15)
        except HTTPError as error:
            response = error
        with response:
            payload = response.read()
            assert response.status in statuses, (str(entry), method, path, response.status, statuses, payload[:300])
            if method == "HEAD":
                assert not payload, str(entry)
            for name, wanted in headers(fixture, expected).items():
                if name == "content-type":
                    assert response.headers.get_content_type() == wanted.partition(";")[0], str(entry)
                    if "charset=" in wanted:
                        assert response.headers.get_content_charset() == "utf-8", str(entry)
                else:
                    assert response.headers.get(name) == wanted, (str(entry), name)
        expected_body = fixture.value(expected, HT.body, any=False)
        if expected_body is not None:
            reference = fixture.value(expected_body, CNT.chars, any=False)
            lhs = Graph().parse(data=payload, format="turtle")
            rhs = Graph().parse(data=str(reference), format="turtle")
            assert isomorphic(lhs, rhs), (str(entry), method, path, sorted(lhs), sorted(rhs))
        count += 1
    return count


def check(binary, manifest):
    graph = Graph().parse(manifest, format="turtle")
    root = graph.value(predicate=RDF.type, object=MF.Manifest, any=False)
    entries = list(graph.items(graph.value(root, MF.entries, any=False)))
    assert len(entries) == 9
    with tempfile.TemporaryDirectory() as tmp:
        requests, passed, excluded = 0, 0, set()
        for entry in entries:
            name = str(entry).rsplit("#", 1)[1]
            if name in EXCLUDED:
                print(f"{name}: excluded: {EXCLUDED[name]}")
                excluded.add(name)
                continue
            db = Path(tmp) / name
            subprocess.run([binary, "dataset-create", db], check=True, timeout=30)
            with serving(binary, db, True, dataset=True) as endpoint:
                requests += request_sequence(graph, entry, endpoint)
            print(f"{name}: passed")
            passed += 1
        assert excluded == set(EXCLUDED) and passed == 7
        print(f"{passed} Graph Store sequences passed across {requests} requests")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("binary", type=Path)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    check(args.binary.resolve(), args.manifest.resolve())
