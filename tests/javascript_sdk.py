"""Test the Node reader against a real managed dataset and local protocol fixtures."""
from contextlib import ExitStack, contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hashlib
import json
import os
from pathlib import Path
import secrets
import select
import signal
import subprocess
import sys
import tempfile
from threading import Thread
import time
from urllib.parse import parse_qs, urlsplit


ROOT = Path(__file__).resolve().parents[1]


def fixture_handler(kind, visits, destination):
    class Fixture(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            visits[kind] += 1
            assert self.headers.get("Authorization") is None
            if kind in {"redirect", "proxy"}:
                self.send_response(307 if kind == "redirect" else 502)
                if kind == "redirect":
                    self.send_header("Location", destination)
                self.end_headers()
                return
            target = urlsplit(self.path)
            if kind in {"oversized", "truncated"}:
                assert target.path == "/v1/data" and target.query == "default"
                self.send_response(200)
                self.send_header("Content-Type", "application/n-triples")
                self.send_header("X-TripleBit-API-Version", "1")
                self.send_header("Content-Length", str(1024 * 1024 + 1) if kind == "oversized" else "80")
                self.end_headers()
                if kind == "truncated":
                    self.wfile.write(b"<urn:a> <urn:p> <urn:o> .")
                return
            if kind == "shortest-format":
                assert target.path == "/v1/shortest-path"
                params = parse_qs(target.query)
                bucket = int(params["max_edges"][0])
                assert params["source"] == ["<urn:start>"] and params["target"] == ["<urn:target>"]
                edge = {"graph": None, "subject": "<urn:start>", "predicate": "<urn:step>",
                        "object": "<urn:target>", "neighbor": "<urn:target>", "direction": "out"}
                payload = {"version": "1-2", "status": "found", "examined_edges": 1, "edges": [edge]}
                status = 200
                if bucket == 1:
                    edge["graph"] = "<urn:outside>"
                elif bucket == 2:
                    assert params["version"] == ["1-2"]
                    payload["version"] = "1-3"
                elif bucket == 3:
                    edge["subject"] = "<urn:unexpected-start>"
                elif bucket == 4:
                    payload["examined_edges"] = 5
                elif bucket == 5:
                    status, payload = 409, {"code": "stale_evidence"}
                elif bucket == 6:
                    edge["direction"] = "in"
                elif bucket == 7:
                    assert params["predicate"] == ["<urn:chosen>"]
                elif bucket == 8:
                    edge["object"] = edge["neighbor"] = "<urn:wrong-target>"
                elif bucket == 9:
                    payload["status"] = "hop_limit"
                elif bucket == 10:
                    payload.update(status="edge_limit", edges=[])
                elif bucket == 11:
                    # Contains a closed walk before finally arriving.
                    out = dict(edge, object="<urn:turn>", neighbor="<urn:turn>")
                    back = dict(edge, subject="<urn:turn>", object="<urn:start>", neighbor="<urn:start>")
                    payload.update(edges=[out, back, edge], examined_edges=3)
                elif bucket == 12:
                    edge["object"] = edge["neighbor"] = '"literal"'
                elif bucket == 13:
                    payload["status"] = "unverified"
                elif bucket == 14:
                    payload["edges"] = []
                else:
                    assert bucket == 15
                    status, payload = 409, {"code": "stale_dataset"}
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("X-TripleBit-API-Version", "1")
                self.end_headers()
                self.wfile.write(json.dumps(payload).encode())
                return
            if kind == "neighborhood-format":
                assert target.path == "/v1/neighborhood"
                params = parse_qs(target.query)
                bucket = int(params["max_edges"][0])
                assert params["node"] == ["<urn:start>"]
                edge = {"graph": None, "subject": "<urn:start>", "predicate": "<urn:chain>",
                        "object": "<urn:witness>", "neighbor": "<urn:witness>", "direction": "out", "hop": 1}
                payload = {"root": "<urn:start>", "version": "1-2", "examined_edges": 1,
                           "truncated": False, "edges": [edge]}
                status = 200
                if bucket == 1:
                    edge["graph"] = "<urn:outside>"
                elif bucket == 2:
                    assert params["version"] == ["1-2"]
                    payload["version"] = "1-3"
                elif bucket == 3:
                    edge["subject"] = "<urn:unseen-parent>"
                elif bucket == 4:
                    payload["examined_edges"] = 5
                elif bucket == 5:
                    status, payload = 409, {"code": "stale_evidence"}
                elif bucket == 6:
                    edge["direction"] = "in"
                else:
                    assert bucket == 7 and params["predicate"] == ["<urn:chosen>"]
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("X-TripleBit-API-Version", "1")
                self.end_headers()
                self.wfile.write(json.dumps(payload).encode())
                return
            assert kind == "catalog-format"
            assert target.path == "/v1/graphs"
            responses = {
                "limit=1": (200, {"version": "1-2", "graphs": [None], "next_offset": 2}),
                "limit=2": (200, {"version": "1-2", "graphs": ["urn:no-default"], "next_offset": None}),
                "limit=3&version=1-2&offset=1": (200, {"version": "1-3", "graphs": ["urn:name"],
                                                       "next_offset": None}),
                "limit=4&version=1-2&offset=1": (200, {"version": "1-2", "graphs": [None],
                                                       "next_offset": None}),
                "limit=5&version=1-2&offset=1": (409, {"code": "stale_evidence"}),
            }
            status, payload = responses[target.query]
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("X-TripleBit-API-Version", "1")
            self.end_headers()
            self.wfile.write(json.dumps(payload).encode())

        def do_POST(self):
            visits[kind] += 1
            if kind == "proxy":
                self.send_response(502)
                self.end_headers()
            elif kind == "redirect":
                self.send_response(307)
                self.send_header("Location", destination)
                self.end_headers()
            else:
                body = b'{"head":{},"boolean":true}'
                self.send_response(200)
                self.send_header("Content-Type", "application/sparql-results+json")
                self.send_header("X-TripleBit-API-Version", "2" if kind == "version" else "1")
                if kind == "oversized":
                    self.send_header("Content-Length", str(1024 * 1024 + 1))
                elif kind in {"slow", "truncated"}:
                    self.send_header("Content-Length", str(len(body) + 7))
                self.end_headers()
                if kind == "slow":
                    self.wfile.flush()
                    time.sleep(0.8)
                elif kind != "oversized":
                    self.wfile.write(body)

    return Fixture


def fixture(stack, kind, visits, destination=""):
    server = ThreadingHTTPServer(("127.0.0.1", 0), fixture_handler(kind, visits, destination))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    stack.callback(server.server_close)
    stack.callback(server.shutdown)
    return server.server_address[1]


def check(binary, python_root=None):
    with tempfile.TemporaryDirectory(prefix="triplebit-node-") as work, ExitStack() as stack:
        database = Path(work) / "managed"
        subprocess.run([binary, "dataset-create", database], check=True, timeout=10)
        subprocess.run([binary, "dataset-update", database, "-"], text=True, check=True, timeout=10, input="""
            CREATE GRAPH <urn:node-gsp:empty>;
            INSERT DATA { GRAPH <urn:fixture> {
               <urn:part> <urn:label> "révision 中文"@fr .
               <urn:part> <urn:n> "0007"^^<http://www.w3.org/2001/XMLSchema#integer> .
            } GRAPH <urn:other> { <urn:private> <urn:p> "other" . }
              GRAPH <https://example.invalid/café?q=a+b&keep=%2B#片> {
                <urn:encoded> <urn:label> "encoded" .
              }
              <urn:fallback> <urn:label> "ordinary default" .
            }
        """)
        service_env = os.environ.copy()
        if python_root is not None:
            service_env["PYTHONPATH"] = str(python_root)
        token = secrets.token_urlsafe(32)
        config = Path(work) / "scoped.json"
        fd = os.open(config, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump({"version": 4, "tokens": [{
                "role": "read", "principal_id": "node-fixture", "graph_iri": "urn:fixture",
                "sha256": hashlib.sha256(token.encode("ascii")).hexdigest(),
            }]}, file)
        address = stack.enter_context(serving(database, binary, service_env))
        disk = stack.enter_context(serving(database, binary, service_env, "--dataset-disk-reads"))
        scoped = stack.enter_context(serving(database, binary, service_env, "--auth-config", config))
        cases = ["proxy", "redirect", "version", "oversized", "slow", "truncated"]
        visits = dict.fromkeys(cases, 0)
        proxy = fixture(stack, "proxy", visits)
        sink = f"http://127.0.0.1:{proxy}"
        ports = [fixture(stack, kind, visits, sink + "/sink") for kind in cases[1:]]
        node_env = dict(os.environ, NODE_USE_ENV_PROXY="1", HTTP_PROXY=sink, HTTPS_PROXY=sink,
                        http_proxy=sink, https_proxy=sink, NO_PROXY="", no_proxy="",
                        TRIPLEBIT_TEST_GRAPH_TOKEN=token)
        subprocess.run(["node", ROOT / "tests/javascript_sdk.mjs", str(urlsplit(address).port),
                        *map(str, ports), str(urlsplit(scoped).port), str(urlsplit(disk).port)],
                       env=node_env, check=True, timeout=30)
        assert visits == dict.fromkeys(cases[1:], 1) | {
            "proxy": 0, "redirect": 6, "oversized": 2, "truncated": 2}, visits
        print("Node.js SDK did not send to the local forwarding/redirect destination")


def check_catalog(binary, python_root):
    with tempfile.TemporaryDirectory(prefix="triplebit-node-catalog-") as scratch, ExitStack() as stack:
        work = Path(scratch)
        database = work / "dataset"
        state = work / "first-page.json"
        iri = "https://example.invalid/café?a=+&b=%2B#片"
        service_env = dict(os.environ, PYTHONPATH=str(python_root))

        def cli(*args, data=None):
            return subprocess.check_output([binary, *args], input=data, timeout=20)

        cli("dataset-create", database)
        seed = f"""CREATE GRAPH <urn:empty>; INSERT DATA {{
            <urn:start> <urn:chain> <urn:default-child> .
            <urn:up> <urn:back> <urn:start> .
            GRAPH <{iri}> {{
              <urn:part> <urn:label> "visible" .
              <urn:start> <urn:chain> _:middle .
              _:middle <urn:chain> "leaf"@en .
              <urn:start> <urn:side> <urn:excluded> .
            }}
        }}"""
        cli("dataset-update", database, "-", data=seed.encode())
        old = (database / "HEAD").read_bytes()
        visits = dict.fromkeys(("proxy", "redirect", "catalog-format", "neighborhood-format"), 0)
        proxy = fixture(stack, "proxy", visits)
        sink = f"http://127.0.0.1:{proxy}"
        redirect = fixture(stack, "redirect", visits, sink + "/sink")
        invalid = fixture(stack, "catalog-format", visits)
        invalid_neighborhood = fixture(stack, "neighborhood-format", visits)
        address = stack.enter_context(serving(database, binary, service_env))
        disk = stack.enter_context(serving(database, binary, service_env, "--dataset-disk-reads"))
        node_env = dict(os.environ, NODE_USE_ENV_PROXY="1", HTTP_PROXY=sink, HTTPS_PROXY=sink,
                        http_proxy=sink, https_proxy=sink, NO_PROXY="", no_proxy="")

        def node(phase):
            subprocess.run(["node", ROOT / "tests/javascript_catalog.mjs", phase, str(state), iri,
                            str(urlsplit(address).port), str(urlsplit(disk).port), str(redirect), str(invalid),
                            str(invalid_neighborhood)],
                           env=node_env, check=True, timeout=22)

        node("initial")
        assert (database / "HEAD").read_bytes() == old
        cli("dataset-update", database, "-", data=b"DROP GRAPH <urn:empty>; CREATE GRAPH <urn:new>")
        new = (database / "HEAD").read_bytes()
        assert old != new
        node("stale")
        assert (database / "HEAD").read_bytes() == new
        assert visits == {"proxy": 0, "redirect": 2, "catalog-format": 5, "neighborhood-format": 7}, visits
        print("Node.js graph catalog preserves empty graphs and raw IRIs, pins pages and rejects stale cursors")
        print("Node.js neighborhood preserves original RDF edges and rejects stale versions and invalid witnesses")


def check_shortest_path(binary, python_root):
    with tempfile.TemporaryDirectory(prefix="triplebit-node-path-") as scratch, ExitStack() as stack:
        work = Path(scratch)
        database = work / "dataset"
        state = work / "path-version.json"
        iri = "https://example.invalid/café?name=a+b&keep=%2B#路径"
        env = dict(os.environ, PYTHONPATH=str(python_root))

        def cli(*args, data=None):
            return subprocess.check_output([binary, *args], input=data, timeout=20)

        cli("dataset-create", database)
        seed = f"""INSERT DATA {{
            <urn:start> <urn:default> <urn:default-end> .
            GRAPH <{iri}> {{
              <urn:start> <urn:step> _:middle ; <urn:ignore> <urn:target> .
              _:middle <urn:step> <urn:target> ; <urn:caption> "not a vertex" .
            }}
            GRAPH <urn:next> {{
              _:middle <urn:step> <urn:end> .
              <urn:hook> <urn:step> <urn:end> .
            }}
        }}"""
        cli("dataset-update", database, "-", data=seed.encode())
        head = database / "HEAD"
        before = head.read_bytes()
        rdf = cli("dataset-export", database, "nquads")
        visits = dict.fromkeys(("proxy", "redirect", "shortest-format"), 0)
        proxy = fixture(stack, "proxy", visits)
        sink = f"http://127.0.0.1:{proxy}"
        redirect = fixture(stack, "redirect", visits, sink + "/path")
        invalid = fixture(stack, "shortest-format", visits)
        eager = stack.enter_context(serving(database, binary, env))
        disk = stack.enter_context(serving(database, binary, env, "--dataset-disk-reads"))
        node_env = dict(os.environ, NODE_USE_ENV_PROXY="1", HTTP_PROXY=sink, HTTPS_PROXY=sink,
                        http_proxy=sink, https_proxy=sink, NO_PROXY="", no_proxy="")

        def node(phase):
            subprocess.run(["node", ROOT / "tests/javascript_paths.mjs", phase, str(state), iri,
                            str(urlsplit(eager).port), str(urlsplit(disk).port), str(redirect), str(invalid)],
                           env=node_env, check=True, timeout=22)

        node("initial")
        assert head.read_bytes() == before and cli("dataset-export", database, "nquads") == rdf
        cli("dataset-update", database, "-", data=b"CREATE GRAPH <urn:new>")
        after = head.read_bytes()
        updated_rdf = cli("dataset-export", database, "nquads")
        assert after != before
        node("stale")
        assert head.read_bytes() == after and cli("dataset-export", database, "nquads") == updated_rdf
        assert visits == {"proxy": 0, "redirect": 1, "shortest-format": 15}, visits
        print("Node.js shortest path preserves original RDF chains and distinguishes bounded and stale results")


def check_evidence(binary, python_root):
    with tempfile.TemporaryDirectory(prefix="triplebit-node-evidence-") as scratch:
        work = Path(scratch)
        database = work / "evidence"
        service_env = dict(os.environ, PYTHONPATH=str(python_root))

        def cli(*args, data=None):
            return subprocess.check_output([binary, *args], input=data, timeout=20)

        def version():
            return json.loads(cli("dataset-verify", database, "--with-version"))["version"]

        def node(address, phase, expected, *ports):
            subprocess.run(["node", ROOT / "tests/javascript_evidence.mjs", str(urlsplit(address).port),
                            phase, expected, *ports], check=True, timeout=20)

        def evidence_indexes(suffix):
            args = []
            for graph, scope, label in [("urn:evidence", ("--graph", "<urn:evidence>"), "named"),
                                        ("-", (), "default")]:
                text, vectors = work / f"{suffix}-{label}.text", work / f"{suffix}-{label}.vectors"
                cli("dataset-text-index", database, text, *scope, "--predicate", "<urn:label>")
                cli("dataset-vector-index", database, vectors, "<urn:embedding>", *scope)
                args.extend(("--evidence-index", graph, text, vectors))
            return [*args, "--evidence-filter", "urn:evidence", "published", where]

        cli("dataset-create", database)
        cli("dataset-update", database, "-", data='''PREFIX e: <urn:triplebit:evidence:>
          INSERT DATA {
            <urn:default> <urn:label> "bearing" ;
                <urn:embedding> "[0,1]"^^<http://www.w3.org/1999/02/22-rdf-syntax-ns#JSON> .
            GRAPH <urn:evidence> {
              <urn:hit> <urn:label> "bearing" ; <urn:published> true ;
                  <urn:embedding> "[0.8,0.6]"^^<http://www.w3.org/1999/02/22-rdf-syntax-ns#JSON> ;
                  e:representation <urn:rep> ; e:start 1 ; e:end 3 .
              <urn:missing> <urn:label> "bearing" .
              <urn:nearest> <urn:label> "unrelated" ;
                  <urn:embedding> "[1,0]"^^<http://www.w3.org/1999/02/22-rdf-syntax-ns#JSON> .
              <urn:rep> e:document <urn:doc> ; e:revision "r1" ; e:content "a😀轴尾" .
            }
            GRAPH <urn:unregistered> { <urn:private> <urn:label> "bearing" . }
          }'''.encode("utf-8"))
        where = work / "published.rq"
        where.write_text("SELECT ?resource WHERE { ?resource <urn:published> true }", encoding="utf-8")
        first = version()
        with (serving(database, binary, service_env) as disabled,
              serving(database, binary, service_env, *evidence_indexes("before")) as address):
            node(address, "initial", first, str(urlsplit(disabled).port))
            assert version() == first
            cli("dataset-update", database, "-", data='''PREFIX e: <urn:triplebit:evidence:>
              DELETE DATA { GRAPH <urn:evidence> { <urn:rep> e:revision "r1" ; e:content "a😀轴尾" . } };
              INSERT DATA { GRAPH <urn:evidence> { <urn:rep> e:revision "r2" ; e:content "a😀泵尾" . } }
            '''.encode("utf-8"))
            second = version()
            assert second != first
            node(address, "stale", second)
            assert version() == second
        with serving(database, binary, service_env, *evidence_indexes("after")) as address:
            node(address, "refreshed", second)
            assert version() == second
        print("Node.js keyword evidence verified on registered and default graphs, stale and refreshed indexes, and unchanged RDF")
        print("Node.js exact vector and filtered hybrid evidence verified with real modality witnesses and unchanged RDF")


def check_wal_inventory(binary, python_root):
    env = {**os.environ, "PYTHONPATH": str(python_root)}
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        db = work / "wal-inventory"
        subprocess.run([binary, "dataset-create", db], check=True, timeout=15)
        stale = json.loads(subprocess.check_output([binary, "dataset-list", db, "--json"], timeout=15))["version"]
        for update in (b"CREATE GRAPH <urn:hot>; CREATE GRAPH <urn:empty>; INSERT DATA { <urn:s> <urn:p> <urn:o> }",
                       b"INSERT DATA { GRAPH <urn:hot> { <urn:a> <urn:p> <urn:o> } }",
                       b"INSERT DATA { GRAPH <urn:hot> { <urn:b> <urn:p> <urn:o> } }"):
            subprocess.run([binary, "dataset-update", db, "-"], input=update, check=True, timeout=15)
        output = subprocess.check_output([binary, "dataset-list", db, "--json", "--with-wal-bytes"], timeout=15)
        catalog = work / "catalog.json"
        catalog.write_bytes(output)
        data = json.loads(output)
        assert data["graphs"] == [None, "urn:empty", "urn:hot"] and data["wal_segments"] == [1, 0, 2]
        before = {p.name: p.read_bytes() for p in db.iterdir() if p.is_file()}
        tokens = {role: secrets.token_urlsafe(32) for role in ("operator", "read")}
        config = work / "auth.json"
        config.write_text(json.dumps({"version": 1, "tokens": [
            {"role": role, "sha256": hashlib.sha256(token.encode("ascii")).hexdigest()}
            for role, token in tokens.items()]}), encoding="ascii")
        config.chmod(0o600)
        with serving(db, binary, env, "--auth-config", config) as address:
            subprocess.run(["node", str(ROOT / "tests/javascript_wal_inventory.mjs"),
                            str(urlsplit(address).port), str(catalog), stale],
                           env={**os.environ, "TB_SYNTHETIC_OPERATOR": tokens["operator"],
                                "TB_SYNTHETIC_READ": tokens["read"]}, check=True, timeout=45)
        assert {p.name: p.read_bytes() for p in db.iterdir() if p.is_file()} == before


def check_graph_health(binary, python_root):
    env = {**os.environ, "PYTHONPATH": str(python_root)}
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        db = work / "graph-health-db"
        subprocess.run([binary, "dataset-create", db], check=True, timeout=15)
        def version():
            return json.loads(subprocess.check_output([binary, "dataset-list", db, "--json"], timeout=15))["version"]
        stale = version()
        iri = "https://example.test/health%2F+&name#北京"
        subprocess.run([binary, "dataset-update", db, "-"], input=f"CREATE GRAPH <{iri}>".encode(), check=True, timeout=15)
        subprocess.run([binary, "dataset-update", db, "-"],
                       input=f"INSERT DATA {{ GRAPH <{iri}> {{ <urn:a> <urn:p> <urn:o> }} }}".encode(),
                       check=True, timeout=15)
        named, = db.glob("delta-*.txn")
        subprocess.run([binary, "dataset-update", db, "-"], input=b"INSERT DATA { <urn:def> <urn:p> <urn:o> }",
                       check=True, timeout=15)
        default, = set(db.glob("delta-*.txn")) - {named}
        pin = version()
        before = {p.name: p.read_bytes() for p in db.iterdir() if p.is_file()}
        tokens = {role: secrets.token_urlsafe(32) for role in ("operator", "read")}
        config = work / "auth.json"
        config.write_text(json.dumps({"version": 1, "tokens": [
            {"role": role, "sha256": hashlib.sha256(token.encode("ascii")).hexdigest()}
            for role, token in tokens.items()]}), encoding="ascii")
        config.chmod(0o600)
        with serving(db, binary, env, "--auth-config", config) as address:
            for state, hidden in (("healthy", None), ("other_missing", default), ("selected_missing", named)):
                held = hidden.with_suffix(".held") if hidden is not None else None
                if hidden is not None:
                    hidden.rename(held)
                try:
                    subprocess.run(["node", str(ROOT / "tests/javascript_graph_health.mjs"),
                                    str(urlsplit(address).port), pin, stale, iri, state],
                                   env={**os.environ, "TB_SYNTHETIC_OPERATOR": tokens["operator"],
                                        "TB_SYNTHETIC_READ": tokens["read"]}, check=True, timeout=45)
                finally:
                    if held is not None:
                        held.rename(hidden)
        with serving(db, binary, env, "--auth-config", config, "--dataset-disk-reads",
                     "--fixed-catalog-version", pin, "--fixed-catalog-readiness") as address:
            subprocess.run(["node", str(ROOT / "tests/javascript_graph_health.mjs"),
                            str(urlsplit(address).port), pin, stale, iri, "fixed"],
                           env={**os.environ, "TB_SYNTHETIC_OPERATOR": tokens["operator"],
                                "TB_SYNTHETIC_READ": tokens["read"]}, check=True, timeout=45)
        assert {p.name: p.read_bytes() for p in db.iterdir() if p.is_file()} == before


def check_shacl(binary, python_root):
    import fcntl
    env = {**os.environ, "PYTHONPATH": str(python_root)}
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        db = work / "node-shacl-db"
        subprocess.run([binary, "dataset-create", db], check=True)
        def version():
            return json.loads(subprocess.check_output([binary, "dataset-list", db, "--json"]))["version"]
        stale = version()
        iri = "https://example.test/graph%2F+&good#北京"
        subprocess.run([binary, "dataset-update", db, "-"], input=f"""
            PREFIX sh: <http://www.w3.org/ns/shacl#>
            INSERT DATA {{
              <urn:focus> <urn:other> <urn:value> .
              <urn:focus> <urn:choice> "7"^^<http://www.w3.org/2001/XMLSchema#integer> .
              GRAPH <{iri}> {{ <urn:focus> <urn:choice> "yes" . }}
              GRAPH <{iri}> {{ <urn:focus> <urn:required> <urn:value> }}
              GRAPH <urn:rules> {{
                <urn:property> sh:targetNode <urn:focus> ; sh:path <urn:required> ; sh:minCount 1 .
              }}
              GRAPH <urn:invalid> {{
                <urn:property> sh:targetNode <urn:focus> ; sh:path <urn:required> ; sh:hasValue [ ] .
              }}
              GRAPH <urn:disjunction> {{
                <urn:choiceRule> sh:targetNode <urn:focus>; sh:path <urn:choice>; sh:or <urn:choiceList> .
                <urn:choiceList> <http://www.w3.org/1999/02/22-rdf-syntax-ns#first> <urn:stringLeaf>;
                    <http://www.w3.org/1999/02/22-rdf-syntax-ns#rest> <urn:choiceRest> .
                <urn:choiceRest> <http://www.w3.org/1999/02/22-rdf-syntax-ns#first> <urn:iriLeaf>;
                    <http://www.w3.org/1999/02/22-rdf-syntax-ns#rest> <http://www.w3.org/1999/02/22-rdf-syntax-ns#nil> .
                <urn:stringLeaf> sh:datatype <http://www.w3.org/2001/XMLSchema#string> .
                <urn:iriLeaf> sh:nodeKind sh:IRI .
              }}
              GRAPH <urn:logical> {{
                <urn:choiceRule> sh:targetNode <urn:focus>; sh:path <urn:choice>; sh:and <urn:choiceList>; sh:xone <urn:choiceList> .
                <urn:choiceList> <http://www.w3.org/1999/02/22-rdf-syntax-ns#first> <urn:stringLeaf>;
                    <http://www.w3.org/1999/02/22-rdf-syntax-ns#rest> <urn:choiceRest> .
                <urn:choiceRest> <http://www.w3.org/1999/02/22-rdf-syntax-ns#first> <urn:literalLeaf>;
                    <http://www.w3.org/1999/02/22-rdf-syntax-ns#rest> <http://www.w3.org/1999/02/22-rdf-syntax-ns#nil> .
                <urn:stringLeaf> sh:datatype <http://www.w3.org/2001/XMLSchema#string> .
                <urn:literalLeaf> sh:nodeKind sh:Literal .
              }}
              GRAPH <urn:negation> {{
                <urn:choiceRule> sh:targetNode <urn:focus>; sh:path <urn:choice>; sh:not <urn:stringLeaf> .
                <urn:stringLeaf> sh:datatype <http://www.w3.org/2001/XMLSchema#string> .
              }}
              GRAPH <urn:qualifiedMany> {{ <urn:focus> <urn:choice> "a", "b" . }}
              GRAPH <urn:qualified> {{
                <urn:choiceRule> sh:targetNode <urn:focus>; sh:path <urn:choice>;
                  sh:qualifiedValueShape <urn:stringLeaf>; sh:qualifiedMinCount 1; sh:qualifiedMaxCount 1 .
                <urn:stringLeaf> sh:datatype <http://www.w3.org/2001/XMLSchema#string> .
              }}
              GRAPH <urn:qualifiedDisjoint> {{
                <urn:choiceRule> sh:targetNode <urn:focus>; sh:path <urn:choice>;
                  sh:qualifiedValueShape <urn:literalLeaf>; sh:qualifiedMinCount 1; sh:qualifiedValueShapesDisjoint true .
                <urn:sibling> sh:path <urn:choice>; sh:qualifiedValueShape <urn:stringLeaf>; sh:qualifiedMinCount 0 .
                <urn:parent> sh:property <urn:choiceRule>, <urn:sibling> .
                <urn:literalLeaf> sh:nodeKind sh:Literal .
                <urn:stringLeaf> sh:datatype <http://www.w3.org/2001/XMLSchema#string> .
              }}
              GRAPH <urn:nodeRules> {{
                <urn:nodeRule> sh:targetNode <urn:focus>; sh:path <urn:choice>; sh:node <urn:nested> .
                <urn:nested> sh:property <urn:fieldRule> .
                <urn:fieldRule> sh:path [ sh:inversePath <urn:nodeLink> ]; sh:minCount 1 .
              }}
              GRAPH <{iri}> {{ <urn:owner> <urn:nodeLink> "yes" . }}
              GRAPH <urn:messages> {{
                <urn:property> sh:targetNode <urn:focus> ; sh:path <urn:required> ; sh:minCount 1 ;
                    sh:message "Required"@en, "必填"@zh ; sh:severity sh:Warning .
              }}
            }}""".encode(), check=True)
        pin = version()
        before = {p.name: p.read_bytes() for p in db.iterdir() if p.is_file()}
        tokens = {role: secrets.token_urlsafe(32) for role in ("operator", "read")}
        config = work / "auth.json"
        config.write_text(json.dumps({"version": 1, "tokens": [
            {"role": role, "sha256": hashlib.sha256(token.encode("ascii")).hexdigest()}
            for role, token in tokens.items()]}), encoding="ascii")
        config.chmod(0o600)
        def fixture(address, state):
            subprocess.run(["node", str(ROOT / "tests/javascript_shacl.mjs"),
                            str(urlsplit(address).port), pin, stale, iri, state],
                           env={**os.environ, "TB_SYNTHETIC_OPERATOR": tokens["operator"],
                                "TB_SYNTHETIC_READ": tokens["read"]}, check=True, timeout=45)
        # Normal validation may launch several bounded native subprocesses.
        # Match the Python HTTP test: ordinary scope/error cases get a normal
        # budget; the deliberately blocked reader still gets 350 ms.
        with serving(db, binary, env, "--auth-config", config, "--timeout-ms", "3000") as address:
            fixture(address, "normal")
        with serving(db, binary, env, "--auth-config", config, "--timeout-ms", "350") as address:
            with (db / "READERS").open("rb") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                fixture(address, "timeout")
        with serving(db, binary, env, "--auth-config", config, "--timeout-ms", "3000") as address:
            fixture(address, "normal")
        if sys.platform.startswith("linux"):
            def preview_fixture(address, state):
                subprocess.run(["node", str(ROOT / "tests/javascript_update_preview.mjs"),
                                str(urlsplit(address).port), pin, stale, iri, state],
                               env={**os.environ, "TB_SYNTHETIC_OPERATOR": tokens["operator"],
                                    "TB_SYNTHETIC_READ": tokens["read"]}, check=True, timeout=45)
            with serving(db, binary, env, "--auth-config", config, "--timeout-ms", "3000",
                         "--dataset-update-preview-address-space-mib", "128") as address:
                preview_fixture(address, "normal")
            with serving(db, binary, env, "--auth-config", config, "--timeout-ms", "350",
                         "--dataset-update-preview-address-space-mib", "128") as address:
                with (db / "READERS").open("rb") as lock:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    preview_fixture(address, "timeout")
        assert {p.name: p.read_bytes() for p in db.iterdir() if p.is_file()} == before


def check_receipt_usage(binary, python_root):
    env = {**os.environ, "PYTHONPATH": str(python_root)}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        db = root / "node-receipt-monitor"
        subprocess.run([binary, "dataset-create", db], check=True)
        tokens = {role: secrets.token_urlsafe(32) for role in ("receipt_monitor", "read", "write")}
        config = root / "auth.json"
        config.write_text(json.dumps({"version": 2, "tokens": [
            {"role": role, "principal_id": role + "-fixture", "sha256": hashlib.sha256(token.encode("ascii")).hexdigest()}
            for role, token in tokens.items()]}), encoding="ascii")
        config.chmod(0o600)
        previous = json.loads(subprocess.check_output([binary, "dataset-write-receipts", db]))["version"]
        def fixture(address, used, state):
            usage = json.loads(subprocess.check_output([binary, "dataset-write-receipts", db]))
            assert usage["used"] == used
            subprocess.run(["node", str(ROOT / "tests/javascript_receipt_usage.mjs"),
                            str(urlsplit(address).port), usage["version"], str(used), state, previous],
                           env={**os.environ, "TB_SYNTHETIC_MONITOR": tokens["receipt_monitor"],
                                "TB_SYNTHETIC_READ": tokens["read"],
                                "TB_SYNTHETIC_WRITE": tokens["write"]}, check=True, timeout=45)
        with serving(db, binary, env, "--allow-update", "--dataset-coordinate-writes",
                     "--dataset-write-receipts", "--auth-config", config) as address:
            fixture(address, 0, "empty")
            from urllib.request import Request, urlopen
            req = Request(address + "/v1/sparql", data=b"INSERT DATA { <urn:a> <urn:p> <urn:b> }",
                          headers={"Content-Type": "application/sparql-update",
                                   "Authorization": "Bearer " + tokens["write"],
                                   "X-TripleBit-Write-ID": "a" * 32}, method="POST")
            with urlopen(req, timeout=10) as reply:
                assert reply.status == 204
            fixture(address, 1, "recorded")
        assert subprocess.check_output([binary, "dataset-export", db, "nquads"]) == b"<urn:a> <urn:p> <urn:b> .\n"


@contextmanager
def serving(database, binary, env, *args):
    with tempfile.TemporaryFile(mode="w+", encoding="utf-8") as service_log, subprocess.Popen(
            [sys.executable, "-m", "triplebit_http.server", database,
             "--dataset", "--binary", binary, "--port", "0", *args],
            env=env, stdout=subprocess.PIPE, stderr=service_log, text=True) as service:
        try:
            ready, _, _ = select.select([service.stdout], [], [], 15)
            address = service.stdout.readline().strip() if ready else ""
            assert address.startswith("http://127.0.0.1:") and urlsplit(address).port
            yield address
        except Exception:
            service_log.seek(0)
            print(service_log.read(6000), file=sys.stderr)
            raise
        finally:
            if service.poll() is None:
                service.send_signal(signal.SIGINT)
                service.wait(timeout=10)


if __name__ == "__main__":
    binary = Path(sys.argv[1]).resolve()
    python_root = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else ROOT / "python"
    check(binary, python_root)
    check_evidence(binary, python_root)
    check_catalog(binary, python_root)
    check_shortest_path(binary, python_root)
    check_wal_inventory(binary, python_root)
    check_graph_health(binary, python_root)
    check_shacl(binary, python_root)
    check_receipt_usage(binary, python_root)
    # Use the same selected service package for the new in-process fixture
    # as the preceding subprocess fixtures.
    sys.path.insert(0, str(python_root))
    from javascript_graph_creation import check_graph_creation
    check_graph_creation(binary)
    from javascript_bound_append import check_bound_append
    check_bound_append(binary)
    from javascript_bound_export import check_bound_export
    check_bound_export(binary)
    from explain_sdk import check_explain_sdk
    check_explain_sdk(binary, node=True)
    from javascript_graph_query import check_graph_query
    check_graph_query(binary)
    from javascript_authenticated_reader import check_authenticated_reader
    check_authenticated_reader(binary)
    from javascript_bulk_export import check as javascript_bulk_export
    javascript_bulk_export(binary)
    from javascript_personalized_rank import check as javascript_personalized_rank
    javascript_personalized_rank(binary)
    if sys.platform.startswith("linux"):
        from javascript_bound_reader_https import check as bound_reader_https
        bound_reader_https(binary)
        from sdk_https import check as sdk_https
        sdk_https(binary, node=True)
        from javascript_writer_https import check as javascript_writer_https
        javascript_writer_https(binary)
        from javascript_staged_sdk import check as javascript_staged_sdk
        javascript_staged_sdk(binary)
        from javascript_operator_https import check as javascript_operator_https
        javascript_operator_https(binary)
    from javascript_authenticated_catalog import check_authenticated_catalog
    check_authenticated_catalog(binary)
    from authenticated_paths_sdk import check_authenticated_paths
    check_authenticated_paths(binary, node=True)
    from javascript_recorded_bound_append import check_recorded_bound_append
    check_recorded_bound_append(binary)
    from javascript_recorded_writer import check_recorded_writer
    check_recorded_writer(binary)
    from javascript_guarded_writer import check_guarded_writer
    check_guarded_writer(binary)
    from javascript_query_control import check_query_control
    check_query_control(binary)
    from operator_verification_sdk import exercise
    exercise(binary, lambda url, pin, stale, iri, state, tokens: subprocess.run(
        ["node", str(ROOT / "tests/javascript_verification.mjs"), str(urlsplit(url).port), pin, stale, iri, state],
        env={**os.environ, "TB_SYNTHETIC_OPERATOR": tokens["operator"], "TB_SYNTHETIC_READ": tokens["read"]},
        check=True, timeout=45))
    from receipt_preflight_sdk import exercise_receipt_preflight
    exercise_receipt_preflight(binary, lambda url,pin,stale,state,tokens: subprocess.run(
        ["node", str(ROOT / "tests/javascript_receipt_preflight.mjs"), str(urlsplit(url).port), pin, stale, state],
        env={**os.environ, **{"TB_SYNTHETIC_"+role.upper(): token for role,token in tokens.items()}},
        check=True, timeout=45))


    from receipt_segment_status_sdk import exercise_receipt_segment_status
    exercise_receipt_segment_status(binary, lambda url,pin,stale,segment,state,tokens: subprocess.run(
        ["node",str(ROOT/"tests/javascript_receipt_segment_status.mjs"),str(urlsplit(url).port),pin,stale,segment,state],
        env={**os.environ, **{"TB_SYNTHETIC_"+role.upper(): token for role,token in tokens.items()}},
        check=True,timeout=45))

    from active_receipts_sdk import exercise_active_receipts
    exercise_active_receipts(binary, lambda url,pin,stale,state,tokens: subprocess.run(
        ["node", str(ROOT / "tests/javascript_active_receipts.mjs"), str(urlsplit(url).port), pin, stale, state],
        env={**os.environ, **{"TB_SYNTHETIC_"+role.upper(): token for role,token in tokens.items()}},
        check=True, timeout=45))

    from subclass_membership_sdk import exercise_membership
    exercise_membership(binary, lambda url,pin,stale,tokens: subprocess.run(
        ["node",str(ROOT/"tests/javascript_subclass_membership.mjs"),str(urlsplit(url).port),pin,stale],
        env={**os.environ, **{"TB_SYNTHETIC_"+role.upper():token for role,token in tokens.items()}},
        check=True, timeout=45))
