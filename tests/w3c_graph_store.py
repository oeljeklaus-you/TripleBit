"""Run pinned W3C indirect or direct Graph Store request sequences against managed HTTP."""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.error import HTTPError
from urllib.parse import quote
from uuid import UUID
from urllib.request import Request, urlopen

from rdflib import Graph, Namespace, RDF
from rdflib.compare import isomorphic

from http_service import serving

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

MF = Namespace("http://www.w3.org/2001/sw/DataAccess/tests/test-manifest#")
HT = Namespace("http://www.w3.org/2011/http#")
CNT = Namespace("http://www.w3.org/2011/content#")
STATUS = {"OK": 200, "Created": 201, "Accepted": 202, "NoContent": 204, "NotFound": 404}


def headers(fixture, node):
    values = fixture.value(node, HT.headers, any=False)
    return {str(fixture.value(h, HT.fieldName, any=False)).lower():
            str(fixture.value(h, HT.fieldValue, any=False))
            for h in fixture.items(values)} if values else {}


def request_sequence(fixture, entry, endpoint, *, direct=False):
    connection = fixture.value(entry, MF.action, any=False)
    requests = fixture.value(connection, HT.requests, any=False)
    count = 0
    location = None
    for request in fixture.items(requests):
        path = str(fixture.value(request, HT.absolutePath, any=False))
        method = str(fixture.value(request, HT.methodName, any=False))
        if direct:
            # Map the fixture service prefix to the opt-in local prefix,
            # retaining the complete graph-identifying path suffix. Do not
            # rewrite RDF request bodies or expected response graphs.
            assert path.startswith("/gsp/") and "?" not in path, path
            target = endpoint + "/v1/data/named/" + path.removeprefix("/gsp/")
        else:
            assert path.startswith("/gsp?") or (path == "/gsp" and method == "POST"), path
            if "$LOCATION$" in path:
                assert location is not None and path == "/gsp?graph=$LOCATION$"
                path = path.replace("$LOCATION$", quote(location, safe=""))
            target = endpoint + "/v1/data" + path.removeprefix("/gsp")
        body = fixture.value(request, HT.body, any=False)
        text = fixture.value(body, CNT.chars, any=False) if body is not None else None
        expected = fixture.value(request, HT.resp, any=False)
        statuses = [STATUS[str(status).rsplit("#", 1)[1]] for status in fixture.objects(expected, MF.expectedStatus)]
        req = Request(target, method=method,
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
            expected_location = fixture.value(expected, MF.expectedLocation, any=False)
            if expected_location is not None:
                assert str(expected_location) == "$LOCATION$" and response.status == 201
                locations = response.headers.get_all("Location") or []
                assert len(locations) == 1 and locations[0].startswith("urn:uuid:")
                location = locations[0]
                ident = UUID(location.removeprefix("urn:uuid:"))
                assert ident.version == 4 and location == "urn:uuid:" + str(ident)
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


def check(binary, manifest, *, direct=False):
    graph = Graph().parse(manifest, format="turtle")
    root = graph.value(predicate=RDF.type, object=MF.Manifest, any=False)
    entries = list(graph.items(graph.value(root, MF.entries, any=False)))
    expected_count = 4 if direct else 9
    assert len(entries) == expected_count
    with tempfile.TemporaryDirectory() as tmp:
        requests, passed = 0, 0
        for entry in entries:
            name = str(entry).rsplit("#", 1)[1]
            db = Path(tmp) / name
            subprocess.run([binary, "dataset-create", db], check=True, timeout=30)
            with serving(binary, db, True, dataset=True, dataset_direct_graph_store=direct) as endpoint:
                requests += request_sequence(graph, entry, endpoint, direct=direct)
            print(f"{name}: passed")
            passed += 1
        assert passed == len(entries) == expected_count
        print(f"{passed} Graph Store sequences passed across {requests} requests")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("binary", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--direct", action="store_true")
    args = parser.parse_args()
    check(args.binary.resolve(), args.manifest.resolve(), direct=args.direct)
