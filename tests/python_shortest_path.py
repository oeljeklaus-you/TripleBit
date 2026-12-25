"""Exercise the bounded Python shortest-path reader over real loopback HTTP."""
from contextlib import contextmanager
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import urlopen

from http_service import expect_error, serving

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else ROOT / "python"))
from triplebit_http import Client, ServiceError, ShortestPathEdge, ShortestPathResult  # noqa: E402


def live(binary, root):
    db = root / "catalog"
    subprocess.run([binary, "dataset-create", db], check=True)

    def update(query):
        subprocess.run([binary, "dataset-update", db, "-"], input=query.encode(), check=True)

    def rdf():
        return subprocess.check_output([binary, "dataset-export", db, "nquads"])

    update("""INSERT DATA {
      <urn:default-start> <urn:step> <urn:default-end> .
      GRAPH <urn:链?x=1&y=2> { <urn:start> <urn:step> _:relay . }
      GRAPH <urn:other> { <urn:goal> <urn:back> _:relay . }
      GRAPH <urn:noise> { <urn:else> <urn:no> <urn:here> . }
    }""")
    previous = None
    for disk in (False, True):
        with serving(binary, db, False, dataset=True, dataset_disk_reads=disk) as addr:
            client = Client(addr)
            head, before = (db / "HEAD").read_bytes(), rdf()
            default = client.shortest_path("urn:default-start", "urn:default-end")
            assert default.status == "found" and default.edges[0].graph is None
            assert client.shortest_path("urn:start", "urn:goal").status == "unreachable"
            opts = dict(all_graphs=True, direction="both", predicates=("urn:step", "urn:back"))
            route = client.shortest_path("urn:start", "urn:goal", **opts)
            assert isinstance(route, ShortestPathResult) and all(isinstance(e, ShortestPathEdge) for e in route.edges)
            assert (route.source, route.target, route.status) == ("<urn:start>", "<urn:goal>", "found")
            assert [e.graph for e in route.edges] == ["<urn:链?x=1&y=2>", "<urn:other>"]
            blank = route.edges[0].neighbor
            assert blank.startswith("_:")
            assert [asdict(edge) for edge in route.edges] == [
                {"graph": "<urn:链?x=1&y=2>", "subject": "<urn:start>", "predicate": "<urn:step>",
                 "object": blank, "direction": "out", "neighbor": blank},
                {"graph": "<urn:other>", "subject": "<urn:goal>", "predicate": "<urn:back>",
                 "object": blank, "direction": "in", "neighbor": "<urn:goal>"},
            ]
            if previous is not None:
                assert route.edges == previous.edges
            repeated = client.shortest_path(blank, "urn:goal", graph="urn:other", direction="in",
                                            predicates=["urn:back"], version=route.version)
            assert repeated.edges == route.edges[1:]
            zero = client.shortest_path("urn:start", "urn:start", **opts)
            assert (zero.status, zero.edges) == ("found", ())
            # The native lookup can inspect an edge to establish existence,
            # even though the returned route traverses zero edges.
            query = urlencode(dict(source="urn:start", target="urn:start", scope="all"))
            with urlopen(addr + "/v1/shortest-path?" + query, timeout=5) as response:
                native_zero = json.load(response)
            assert zero.examined_edges == native_zero["examined_edges"]
            assert client.shortest_path("urn:missing", "urn:missing", **opts).status == "unreachable"
            reverse = client.shortest_path("urn:goal", "urn:start", **opts)
            assert reverse.status == "found"
            assert [(e.direction, e.neighbor) for e in reverse.edges] == [("out", blank), ("in", "<urn:start>")]
            assert client.shortest_path("urn:start", "urn:goal",
                                        **{**opts, "direction": "out"}).status == "unreachable"
            assert client.shortest_path("urn:start", "urn:goal", max_hops=1, **opts).status == "hop_limit"
            edge_limited = client.shortest_path("urn:start", "urn:goal", max_edges=1, **opts)
            assert (edge_limited.status, edge_limited.examined_edges, edge_limited.edges) == ("edge_limit", 1, ())
            expect_error(lambda: client.shortest_path("urn:start", "urn:goal", graph="urn:missing"),
                         404, "graph_not_found")
            assert (db / "HEAD").read_bytes() == head and rdf() == before
            if disk:
                update("INSERT DATA { GRAPH <urn:noise> { <urn:else> <urn:no> <urn:new> } }")
                changed_head, changed_rdf = (db / "HEAD").read_bytes(), rdf()
                expect_error(lambda: client.shortest_path(blank, "urn:goal", version=route.version, **opts),
                             409, "stale_dataset")
                latest = client.shortest_path("urn:start", "urn:goal", version=None, **opts)
                assert latest.version != route.version and latest.status == "found"
                assert (db / "HEAD").read_bytes() == changed_head and rdf() == changed_rdf
            previous = route
    print("Python SDK shortest path preserves RDF witnesses and distinguishes search bounds and stale versions")


@contextmanager
def fixture():
    state = {"seen": []}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            state["seen"].append((self.path, self.headers.get("Authorization")))
            status, api, media, body, extra = state.get("reply", (200, "1", "application/json", b"{}", {}))
            self.send_response(status)
            self.send_header("Content-Type", media)
            if api:
                self.send_header("X-TripleBit-API-Version", api)
            for key, value in extra.items():
                self.send_header(key, value)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass

    with HTTPServer(("127.0.0.1", 0), Handler) as service:
        thread = Thread(target=service.serve_forever, kwargs={"poll_interval": 0.01})
        thread.start()
        try:
            yield f"http://127.0.0.1:{service.server_port}", state
        finally:
            service.shutdown()
            thread.join()


def mocked():
    with fixture() as (url, state), fixture() as (sink_url, sink):
        client = Client(url)
        edge = dict(graph=None, subject="<urn:x>", predicate="<urn:p>",
                    object="<urn:y>", neighbor="<urn:y>", direction="out")
        data = dict(status="found", version="1-2", examined_edges=1, edges=[edge])

        def call(payload, status=200, api="1", media="application/json", extra=None, reader=client):
            body = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
            state["reply"] = (status, api, media, body, extra or {})
            return reader.shortest_path("urn:x", "urn:y", version="1-2", predicates=["urn:p"], max_edges=3)

        assert call(data).edges == (ShortestPathEdge(**edge),)
        u, auth = state["seen"][-1]
        assert auth is None and urlsplit(u).path == "/v1/shortest-path"
        assert parse_qs(urlsplit(u).query) == {
            "source": ["<urn:x>"], "target": ["<urn:y>"], "direction": ["out"],
            "max_hops": ["8"], "max_edges": ["3"], "version": ["1-2"], "predicate": ["<urn:p>"],
        }
        for payload in (
            {**data, "version": "1-3"}, {**data, "examined_edges": True},
            {**data, "examined_edges": 4}, {**data, "edges": []},
            {**data, "status": "unreachable"}, {**data, "status": "unknown"},
            {**data, "status": "edge_limit", "edges": []}, {**data, "status": "hop_limit", "edges": []},
            {**data, "examined_edges": 2, "edges": [edge, {**edge, "subject": "<urn:y>",
             "object": "<urn:x>", "neighbor": "<urn:x>"}]},
            *({**data, "edges": [{**edge, **change}]} for change in (
                {"graph": "<urn:outside>"}, {"neighbor": "<urn:unrelated> public"},
                {"direction": "in"}, {"predicate": "<urn:q>"}, {"subject": "<urn:unrelated>"},
                {"object": '"literal"', "neighbor": '"literal"'}, {"object": "<urn:m>", "neighbor": "<urn:m>"},
            )),
        ):
            expect_error(lambda: call(payload), 200, "response_format")
        expect_error(lambda: call(data, media="text/plain"), 200, "response_format")
        expect_error(lambda: call(data, api="2"), 200, "version_mismatch")
        expect_error(lambda: call(b"x" * (1048576 + 1)), 200, "response_too_large")
        problem = {"code": "stale_dataset", "message": "changed"}
        expect_error(lambda: call(problem, 409), 409, "stale_dataset")
        expect_error(lambda: call(problem, 409, api=None), 409, "response_format")
        expect_error(lambda: call(problem, 409, media="text/plain"), 409, "response_format")
        expect_error(lambda: call({"code": "unknown", "message": "changed"}, 409), 409, "response_format")
        expect_error(lambda: call({"code": "stale_dataset", "message": "x" * 9000}, 409), 409, "response_format")
        expect_error(lambda: call(problem, 400), 400, "response_format")

        proxies = {key: sink_url for key in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy")}
        with patch.dict(os.environ, {**proxies, "NO_PROXY": "", "no_proxy": ""}):
            assert call(data).status == "found"
            expect_error(lambda: call(b"", 302, extra={"Location": sink_url + "/forward"}), 302, "redirect_refused")
            expect_error(lambda: call(b"", 307, extra={"Location": url + "/same"}), 307, "redirect_refused")
        credential = "A" * 43
        authenticated = Client(url, token=credential)
        with patch.dict(os.environ, {**proxies, "NO_PROXY": "", "no_proxy": ""}):
            assert call(data, reader=authenticated).edges == (ShortestPathEdge(**edge),)
            assert state["seen"][-1][1] == "Bearer " + credential
            expect_error(lambda: call(b"", 307, extra={"Location": sink_url + "/forward"}, reader=authenticated),
                         307, "redirect_refused")
            expect_error(lambda: call(b'{"status":"found","version":"1-2","version":"1-3","examined_edges":1,"edges":[]}',
                                      reader=authenticated), 200, "response_format")
            try:
                call({"code":"forbidden", "message":"private-peer-message " + credential}, 403,
                     reader=authenticated)
            except ServiceError as error:
                assert error.status == 403 and error.code == "forbidden"
                assert credential not in str(error) and "private-peer-message" not in str(error)
            else:
                raise AssertionError("missing authentication refusal")
            expect_error(lambda: call(problem, 409, reader=authenticated), 409, "stale_dataset")
        assert sink["seen"] == []
        assert not any(path == "/same" for path, _ in state["seen"])

        size = len(state["seen"])
        named = "urn:" + "😀" * 450
        for action, error in (
            (lambda: client.shortest_path("_:old", "urn:y"), ValueError),
            (lambda: client.shortest_path("urn:x", "urn:y", max_edges=True), ValueError),
            (lambda: client.shortest_path("urn:x", "urn:y", max_hops=65), ValueError),
            (lambda: client.shortest_path("urn:x", "urn:y", graph="urn:g", all_graphs=True), ValueError),
            (lambda: client.shortest_path("urn:x", "urn:y", predicates=("urn:p", "<urn:p>")), ValueError),
            (lambda: client.shortest_path("urn:x", "urn:y", predicates="urn:p"), TypeError),
            (lambda: client.shortest_path(named, named), ValueError),
            (lambda: Client("http://localhost:1").shortest_path("urn:x", "urn:y"), ValueError),
            (lambda: Client("http://localhost:1", token="A" * 43).shortest_path("urn:x", "urn:y"), ValueError),
        ):
            try:
                action()
            except error:
                pass
            else:
                raise AssertionError("accepted invalid shortest path request")
        authenticated.endpoint = sink_url + "/v1/sparql"
        try:
            authenticated.shortest_path("urn:x", "urn:y")
        except ValueError:
            pass
        else:
            raise AssertionError("credential reached a different local origin")
        assert len(state["seen"]) == size and sink["seen"] == []
    print("Python SDK shortest path validates witnesses and rejects loopback redirects without using proxies")


if __name__ == "__main__":
    with TemporaryDirectory() as temp:
        live(Path(sys.argv[1]).resolve(), Path(temp))
    mocked()
    from authenticated_paths_sdk import check_authenticated_paths
    check_authenticated_paths(Path(sys.argv[1]).resolve())
