"""Exercise a clean native CLI and offline Python-wheel install as an operator."""
import argparse
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import platform
import secrets
import selectors
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def workflow(binary, launcher, root):
    from triplebit_http import Client, ServiceError, Table, __file__ as module_path

    assert Path(module_path).is_relative_to(sys.prefix), ("not installed into isolated interpreter", module_path)
    assert launcher.parent.resolve() == (Path(sys.prefix) / "bin").resolve(), launcher

    def run(*args, text=None, code=0):
        result = subprocess.run([binary, *args], input=text, text=True, capture_output=True,
                                cwd=root, timeout=30)
        assert result.returncode == code, (args, result.returncode, result.stderr)
        return result.stdout, result.stderr

    dataset, backup, restored = [root / name for name in ("live", "backup", "restored")]
    run("dataset-create", dataset)
    append_db = root / "append-live"
    run("dataset-create", append_db)
    run("dataset-update", append_db, "-", text="CREATE GRAPH <urn:append-scope>")
    append = ("dataset-append-graph", append_db, "urn:append-scope", "--graph-memory-mib", "1")
    expected = '<urn:installed-append> <urn:p> "ready" .\n'
    assert run(*append, text=expected)[0] == "1\n"
    append_head = (append_db / "HEAD").read_bytes()
    assert run(*append, text=expected)[0] == "0\n"
    run(*append, text=expected + "_:blank <urn:p> <urn:o> .\n", code=2)
    assert (append_db / "HEAD").read_bytes() == append_head
    assert run("dataset-export", append_db, "turtle", "--graph", "urn:append-scope")[0] == expected
    print("Installed operator appends ground RDF to one registered named graph")
    empty_version = json.loads(run("dataset-list", dataset, "--json")[0])["version"]
    seed = '''CREATE GRAPH <urn:empty>;
    INSERT DATA {
      <urn:start> <urn:p> <urn:node> .
      GRAPH <urn:links> { <urn:node> <urn:label> "ready"@en }
    }'''
    run("dataset-update", dataset, "-", text=seed)
    query = 'SELECT ?s ?v WHERE { ?s <urn:p> ?n . GRAPH <urn:links> { ?n <urn:label> ?v } }'
    rows = run("dataset-query", dataset, "-", text=query)[0]
    assert rows == '<urn:start>\t"ready"@en\n', rows
    plan = run("dataset-explain", dataset, "-", text=query)[0]
    assert "query_executed=false" in plan and "strategy=" in plan, plan
    profiled, diagnostic = run("dataset-profile", dataset, "-", text=query)
    assert profiled == rows and "query_executed=true" in diagnostic
    before = (dataset / "HEAD").read_bytes()
    # Use a file for the update, and run the transaction from outside checkout.
    (root / "change.ru").write_text('DELETE WHERE { <urn:start> <urn:p> ?o }', encoding="utf-8")
    script = "BEGIN\nSPARQL change.ru\nROLLBACK\n"
    _, diagnostic = run("dataset-transaction", dataset, "-", text=script)
    assert "rolled back" in diagnostic and (dataset / "HEAD").read_bytes() == before
    original = run("dataset-export", dataset, "nquads")[0]
    assert "urn:links" in original and "urn:start" in original
    rejected, diagnostic = run("dataset-verify", dataset, "--expect-version", empty_version, code=4)
    assert not rejected and "current version for verification" in diagnostic
    check = json.loads(run("dataset-verify", dataset, "--with-version")[0])
    source_version = check["version"]
    assert check == {"status": "verified", "scope": "dataset", "version": source_version, "graphs": 3}
    assert source_version == json.loads(run("dataset-list", dataset, "--json")[0])["version"]
    failed, diagnostic = run("dataset-backup", dataset, backup, "--expect-version", empty_version, code=4)
    assert not failed and "current version for backup" in diagnostic and not backup.exists()
    receipt = json.loads(run("dataset-backup", dataset, backup, "--expect-version", source_version)[0])
    assert receipt == {"status": "backed_up", "source_version": source_version, "graphs": 3}
    print("Installed operator backs up only the requested source catalog")
    assert "verified" in run("dataset-backup-verify", backup)[0]
    run("dataset-restore", backup, restored)
    assert "verified" in run("dataset-verify", restored)[0]
    catalog = json.loads(run("dataset-list", restored, "--json")[0])
    restored_check = json.loads(run("dataset-verify", restored, "--expect-version", catalog["version"])[0])
    assert restored_check == {"status": "verified", "scope": "dataset", "version": catalog["version"], "graphs": 3}
    assert restored_check["version"] != source_version
    print("Installed operator verifies, backs up and restores exact managed catalog versions")
    checked = json.loads(run("dataset-verify", restored, "--graph", "<urn:links>",
                             "--expect-version", catalog["version"])[0])
    assert checked == {"status": "verified", "scope": "single_graph", "version": catalog["version"],
                       "graph": "urn:links"}
    print("Installed operator verifies one graph on a pinned catalog")
    analyzed = json.loads(run("dataset-analyze", restored, "--graph", "<urn:links>",
                              "--expect-version", catalog["version"])[0])
    assert analyzed == {"status": "analyzed", "scope": "single_graph", "version": catalog["version"],
                        "graph": "urn:links", "predicates": 1}
    assert json.loads(run("dataset-list", restored, "--json")[0]) == catalog
    print("Installed operator refreshes planner statistics for just one graph")
    selected = run("dataset-export", restored, "turtle", "--graph", "urn:links",
                   "--expect-version", catalog["version"], "--graph-memory-mib", "1")[0]
    assert selected == '<urn:node> <urn:label> "ready"@en .\n'
    default = run("dataset-export", restored, "turtle", "--graph", "DEFAULT",
                  "--expect-version", catalog["version"])[0]
    assert default == '<urn:start> <urn:p> <urn:node> .\n'
    print("Installed operator exports one graph on a pinned catalog")
    info = json.loads(run("dataset-info", restored, "--graph", "<urn:links>",
                          "--expect-version", catalog["version"])[0])
    _, count, segments = next(row for row in run("dataset-info", restored)[0].splitlines()
                              if row.startswith("<urn:links>\t")).split("\t")
    assert info == {"scope": "single_graph", "version": catalog["version"], "graph": "urn:links",
                    "triples": int(count), "wal_segments": int(segments)}
    assert info["triples"] == 1
    print("Installed operator inspects committed counts for one pinned graph")
    health = json.loads(run("dataset-health", restored, "--graph", "<urn:links>",
                            "--expect-version", catalog["version"])[0])
    assert health == {"status": "ready", "check": "metadata", "scope": "single_graph",
                      "version": catalog["version"], "graph": "urn:links",
                      "wal_segments": int(segments)}
    print("Installed operator probes one graph's committed metadata")
    assert run("dataset-list", restored)[0] == "DEFAULT\n<urn:empty>\n<urn:links>\n"
    assert run("dataset-export", restored, "nquads")[0] == original

    with subprocess.Popen([launcher, restored, "--binary", binary, "--port", "0", "--dataset",
                           "--service-base", "https://example.test/workspace/"],
                          stdout=subprocess.PIPE, text=True, cwd=root) as service:
        try:
            with selectors.DefaultSelector() as event:
                event.register(service.stdout, selectors.EVENT_READ)
                assert event.select(10), "installed service did not publish a local address"
            url = service.stdout.readline().strip()
            assert url.startswith("http://127.0.0.1:"), url
            with urlopen(url + "/v1/ready", timeout=5) as ready:
                assert ready.status == 200 and b'"ready"' in ready.read()
            with urlopen(url + "/workbench", timeout=5) as page:
                assert page.status == 200 and b"Graph Workbench" in page.read()
            client = Client(url, timeout=5)
            assert client.query('ASK { FILTER(IRI("probe") = <https://example.test/workspace/probe>) }') is True
            print("Installed operator configures a fixed SPARQL base")
            assert client.query(query) == Table(("s", "v"), (("<urn:start>", '"ready"@en'),))
            assert client.query('ASK { <urn:node> <urn:label> "ready"@en }',
                                default_graph_uris=["urn:links"]) is True
            assert client.query(query, named_graph_uris=["urn:links"]) == Table(("s", "v"), ())
            request = Request(url + "/v1/sparql?" + urlencode({"default-graph-uri": "urn:links"}),
                              data=urlencode({"query": 'ASK { <urn:node> <urn:label> "ready"@en }'}).encode(),
                              headers={"Content-Type": "application/x-www-form-urlencoded"})
            with urlopen(request, timeout=5) as scoped:
                assert scoped.status == 200 and json.load(scoped)["boolean"] is True
            print("Installed form client selects locally registered graphs from the URL")
            blocked = Request(url + "/v1/sparql?" + urlencode({"using-graph-uri": "urn:links"}),
                              data=b"DELETE WHERE { ?s ?p ?o }",
                              headers={"Content-Type": "application/sparql-update"})
            try:
                with urlopen(blocked, timeout=5):
                    raise AssertionError("USING selectors granted write access")
            except HTTPError as error:
                with error:
                    assert error.code == 403 and json.load(error)["code"] == "read_only"
            print("Installed managed service rejects scoped updates without write permission")
            neighborhood = client.neighborhood("urn:start", all_graphs=True, max_hops=2, version=catalog["version"])
            assert [(edge.hop, edge.neighbor, edge.graph) for edge in neighborhood.edges] == [
                (1, "<urn:node>", None), (2, '"ready"@en', "<urn:links>")]
            print("Installed Python SDK reads original multi-hop witnesses")
            try:
                client.update("INSERT DATA { <urn:bad> <urn:p> <urn:bad> }")
            except ServiceError as error:
                assert (error.status, error.code) == (403, "read_only"), repr(error)
            else:
                raise AssertionError("the default service allowed a write")
        finally:
            service.terminate()
            try:
                service.wait(timeout=5)
            except subprocess.TimeoutExpired:
                service.kill()
                service.wait(timeout=5)
    assert run("dataset-export", restored, "nquads")[0] == original

    # The restored catalog must still support versioned cross-graph discovery.
    hops = json.loads(run("dataset-neighbors", restored, "<urn:start>", "--all-graphs", "--max-hops", "2",
                          "--expect-version", catalog["version"])[0])
    assert hops["root"] == "<urn:start>" and hops["version"] == catalog["version"]
    assert hops["examined_edges"] == 2 and not hops["truncated"]
    assert [(edge["hop"], edge["neighbor"], edge["graph"]) for edge in hops["edges"]] == [
        (1, "<urn:node>", None), (2, '"ready"@en', "<urn:links>")]
    print("Installed operator discovers a versioned multi-hop neighborhood")

    # An installed tool must check the required literal on the final version,
    # not silently accept a property with a different value after restoration.
    rules = '''PREFIX sh: <http://www.w3.org/ns/shacl#>
    INSERT DATA { GRAPH <urn:rules> {
      <urn:ready> sh:targetNode <urn:node> ; sh:path <urn:label> ; sh:hasValue "ready"@en .
    } }'''
    run("dataset-update", restored, "-", text=rules)
    scope = ("<urn:links>", "<urn:rules>")
    assert json.loads(run("dataset-validate", restored, *scope)[0])["conforms"]
    head = (restored / "HEAD").read_bytes()
    remove = 'DELETE DATA { GRAPH <urn:links> { <urn:node> <urn:label> "ready"@en } }'
    rejected = subprocess.run([binary, "dataset-update", restored, "-", "--validate", *scope],
                              input=remove, text=True, capture_output=True, cwd=root, timeout=30)
    assert rejected.returncode == 3 and not rejected.stdout, rejected
    required, = json.loads(rejected.stderr)["results"]
    assert required["constraint"] == "hasValue" and required["expected"] == '"ready"@en'
    assert (restored / "HEAD").read_bytes() == head
    print("Installed operator guards a required RDF value")

    # A restored graph still enforces the lexical length, not the language
    # tag or encoded byte count. Reject the entire edit without moving HEAD.
    run("dataset-update", restored, "-", text="""PREFIX sh: <http://www.w3.org/ns/shacl#>
      INSERT DATA { GRAPH <urn:rules> { <urn:ready> sh:minLength 2 ; sh:maxLength 5 } }""")
    assert json.loads(run("dataset-validate", restored, *scope)[0])["conforms"]
    head = (restored / "HEAD").read_bytes()
    oversized = 'INSERT DATA { GRAPH <urn:links> { <urn:node> <urn:label> "六个中文字符"@zh } }'
    rejected = subprocess.run([binary, "dataset-update", restored, "-", "--validate", *scope],
                              input=oversized, text=True, capture_output=True, cwd=root, timeout=30)
    assert rejected.returncode == 3 and not rejected.stdout, rejected
    failure, = json.loads(rejected.stderr)["results"]
    assert (failure["constraint"], failure["length"], failure["bound"]) == ("maxLength", 6, 5)
    assert (restored / "HEAD").read_bytes() == head
    print("Installed operator enforces scoped SHACL string lengths")

    # The installed CLI compares both properties in the restored dataset.
    run("dataset-update", restored, "-", text="""PREFIX sh: <http://www.w3.org/ns/shacl#>
      INSERT DATA {
        GRAPH <urn:rules> { <urn:ready> sh:equals <urn:confirmed-label> }
        GRAPH <urn:links> { <urn:node> <urn:confirmed-label> "ready"@en }
      }""")
    assert json.loads(run("dataset-validate", restored, *scope)[0])["conforms"]
    head = (restored / "HEAD").read_bytes()
    different = 'INSERT DATA { GRAPH <urn:links> { <urn:node> <urn:confirmed-label> "other"@en } }'
    rejected = subprocess.run([binary, "dataset-update", restored, "-", "--validate", *scope],
                              input=different, text=True, capture_output=True, cwd=root, timeout=30)
    assert rejected.returncode == 3 and not rejected.stdout, rejected
    failure, = json.loads(rejected.stderr)["results"]
    assert (failure["constraint"], failure["value"], failure["expected"]) == (
        "equals", '"other"@en', "<urn:confirmed-label>")
    assert (restored / "HEAD").read_bytes() == head
    print("Installed operator guards equal RDF property sets")

    # Authenticate with the installed launcher and wheel, not source imports.
    token = secrets.token_urlsafe(32)
    write_token = secrets.token_urlsafe(32)
    credentials = root / "role-digests.json"
    credentials.write_text(json.dumps({"version": 1, "tokens": [
        {"role": role, "sha256": hashlib.sha256(value.encode("ascii")).hexdigest()}
        for role, value in (("read", token), ("write", write_token))
    ]}), encoding="utf-8")
    credentials.chmod(0o600)
    journal = (root / "authorization.jsonl").resolve()
    with subprocess.Popen([launcher, restored, "--binary", binary, "--dataset", "--port", "0",
                           "--auth-config", credentials, "--auth-audit-log", journal], cwd=root, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, text=True) as protected:
        try:
            with selectors.DefaultSelector() as event:
                event.register(protected.stdout, selectors.EVENT_READ)
                assert event.select(10), "installed protected service did not start"
            url = protected.stdout.readline().strip()
            assert url.startswith("http://127.0.0.1:")
            target = url + "/v1/sparql?" + urlencode({"query": query})
            try:
                urlopen(target, timeout=5)
            except HTTPError as err:
                with err:
                    assert err.code == 401 and json.load(err)["code"] == "unauthenticated"
            else:
                raise AssertionError("installed API exposed data without credentials")
            client = Client(url, timeout=5, token=token)
            assert client.query(query) == Table(("s", "v"), (("<urn:start>", '"ready"@en'),))
            try:
                client.update("CLEAR DEFAULT")
            except ServiceError as err:
                assert (err.status, err.code) == (403, "read_only")
            else:
                raise AssertionError("installed credential opened writes in read-only mode")
        finally:
            protected.terminate()
            protected.wait(timeout=10)
    print("Installed Python SDK authenticates to the configured loopback API")
    saved_audit = journal.read_text(encoding="ascii")
    records = [json.loads(line) for line in saved_audit.splitlines()]
    assert [(row["action"], row["role"], row["decision"], row["reason"]) for row in records] == [
        ("authenticate", None, "deny", "unauthenticated"),
        ("read", "read", "allow", "authorized"),
        ("write", "read", "deny", "read_only"),
    ]
    assert not journal.stat().st_mode & 0o077 and token not in saved_audit and write_token not in saved_audit
    assert "urn:start" not in saved_audit and "CLEAR DEFAULT" not in saved_audit
    print("Installed protected service records a private authorization audit")

    # Opting into named credentials changes the audit schema, not the HTTP SDK.
    principal = "installed-audit-reader"
    named_config = root / "named-credentials.json"
    named_config.touch(mode=0o600)
    named_config.write_text(json.dumps({"version": 2, "tokens": [
        {"role": "read", "principal_id": principal, "sha256": hashlib.sha256(token.encode("ascii")).hexdigest()}
    ]}), encoding="utf-8")
    named_log = (root / "named-authorization.jsonl").resolve()
    with subprocess.Popen([launcher, restored, "--binary", binary, "--dataset", "--port", "0",
                           "--auth-config", named_config, "--auth-audit-log", named_log],
                          cwd=root, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True) as protected:
        try:
            with selectors.DefaultSelector() as event:
                event.register(protected.stdout, selectors.EVENT_READ)
                assert event.select(10), "installed named audit service did not start"
            url = protected.stdout.readline().strip()
            assert url.startswith("http://127.0.0.1:")
            assert Client(url, timeout=5, token=token).query(query) == Table(("s", "v"), (("<urn:start>", '"ready"@en'),))
        finally:
            protected.terminate()
            protected.wait(timeout=10)
    named_text = named_log.read_text(encoding="ascii")
    named, = map(json.loads, named_text.splitlines())
    assert (named["version"], named["principal_id"], named["role"], named["action"], named["decision"]) == (
        2, principal, "read", "read", "allow")
    assert token not in named_text and "urn:start" not in named_text
    print("Installed protected service attributes a private audit decision to a named credential")

    scoped_config = root / "scoped-credentials.json"
    scoped_config.touch(mode=0o600)
    scoped_config.write_text(json.dumps({"version": 3, "tokens": [
        {"role": "read", "principal_id": principal, "graph_iri": "urn:links",
         "sha256": hashlib.sha256(token.encode("ascii")).hexdigest()}
    ]}), encoding="utf-8")
    scoped_log = (root / "scoped-authorization.jsonl").resolve()
    with subprocess.Popen([launcher, restored, "--binary", binary, "--dataset", "--port", "0",
                           "--auth-config", scoped_config, "--auth-audit-log", scoped_log],
                          cwd=root, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True) as protected:
        try:
            with selectors.DefaultSelector() as event:
                event.register(protected.stdout, selectors.EVENT_READ)
                assert event.select(10), "installed graph-export-only service did not start"
            url = protected.stdout.readline().strip()
            assert url.startswith("http://127.0.0.1:")
            headers = {"Authorization": "Bearer " + token}
            with urlopen(Request(url + "/v1/export-graph", headers=headers), timeout=5) as response:
                body = response.read()
                assert response.getheader("Content-Type") == "text/turtle; charset=utf-8"
                assert b'<urn:node> <urn:label> "ready"@en' in body and b"urn:start" not in body
            try:
                urlopen(Request(url + "/v1/sparql?" + urlencode({"query": "ASK { ?s ?p ?o }"}),
                                headers=headers), timeout=5)
            except HTTPError as error:
                with error:
                    assert error.code == 403 and json.load(error)["code"] == "forbidden"
            else:
                raise AssertionError("installed scoped service accepted unscoped query")
        finally:
            protected.terminate()
            protected.wait(timeout=10)
    scoped_text = scoped_log.read_text(encoding="ascii")
    scoped_rows = list(map(json.loads, scoped_text.splitlines()))
    assert [(row["version"], row["principal_id"], row["decision"]) for row in scoped_rows] == [
        (2, principal, "allow"), (2, principal, "deny")]
    assert all(value not in scoped_text for value in (token, "urn:links", "ASK"))
    print("Installed graph-export-only credentials read the bound graph and refuse an unscoped query")


    # The bound-query profile uses the installed native CLI, not the general worker.
    query_config = root / "bound-query-credentials.json"
    query_config.touch(mode=0o600)
    query_config.write_text(json.dumps({"version": 4, "tokens": [
        {"role": "read", "principal_id": principal, "graph_iri": "urn:links",
         "sha256": hashlib.sha256(token.encode("ascii")).hexdigest()}
    ]}), encoding="utf-8")
    query_log = (root / "bound-query-authorization.jsonl").resolve()
    with subprocess.Popen([launcher, restored, "--binary", binary, "--dataset", "--port", "0",
                           "--auth-config", query_config, "--auth-audit-log", query_log],
                          cwd=root, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True) as protected:
        try:
            with selectors.DefaultSelector() as event:
                event.register(protected.stdout, selectors.EVENT_READ)
                assert event.select(10), "installed bound-query service did not start"
            url = protected.stdout.readline().strip()
            assert url.startswith("http://127.0.0.1:")
            headers = {"Authorization": "Bearer " + token, "Content-Type": "application/sparql-query"}

            def scoped_query(query, route="/v1/query-graph"):
                return urlopen(Request(url + route, data=query.encode("utf-8"), headers=headers), timeout=5)

            with scoped_query('SELECT ?v { ?s <urn:label> ?v }') as response:
                assert response.headers["Content-Type"] == "text/tab-separated-values; charset=utf-8"
                assert response.read() == b'?v\n"ready"@en\n'
            with scoped_query('ASK { <urn:start> <urn:p> ?o }') as response:
                assert json.load(response)["boolean"] is False
            bound = Client(url, token=token)
            assert bound.select_bound_graph_tsv('SELECT ?v { ?s <urn:label> ?v }') == '?v\n"ready"@en\n'
            assert bound.ask_bound_graph('ASK { <urn:start> <urn:p> ?o }') is False
            for query, route, status in (
                ('SELECT ?s FROM <urn:empty> { ?s ?p ?o }', "/v1/query-graph", 400),
                ('ASK { ?s ?p ?o }', "/v1/sparql", 403),
            ):
                try:
                    scoped_query(query, route)
                except HTTPError as error:
                    with error:
                        assert error.code == status
                else:
                    raise AssertionError("installed bound-query service widened scope")
        finally:
            protected.terminate()
            protected.wait(timeout=10)
    query_audit = query_log.read_text(encoding="ascii")
    assert [(r["version"], r["principal_id"], r["decision"]) for r in map(json.loads, query_audit.splitlines())] == [
        (2, principal, "allow"), (2, principal, "allow"), (2, principal, "allow"), (2, principal, "allow"),
        (2, principal, "allow"), (2, principal, "deny")]
    assert all(fragment not in query_audit for fragment in ("urn:links", "urn:start", "SELECT", token))
    print("Installed bound-query credentials read one graph without granting other query routes")


    # The append-only launcher is an independent write profile using the
    # installed native CLI and preserves the graph's other statements.
    append_config = root / "append-credentials.json"
    append_config.touch(mode=0o600)
    append_config.write_text(json.dumps({"version": 5, "tokens": [
        {"role": "write", "principal_id": principal, "graph_iri": "urn:links",
         "sha256": hashlib.sha256(token.encode("ascii")).hexdigest()}
    ]}), encoding="utf-8")
    append_log = (root / "append-authorization.jsonl").resolve()
    common = [launcher, restored, "--binary", binary, "--dataset", "--port", "0",
              "--auth-config", append_config]
    for flags, reason in ((["--auth-audit-log", append_log], "writable managed dataset"),
                          (["--allow-update"], "require --auth-audit-log"),
                          (["--allow-update", "--auth-audit-log", append_log, "--dataset-bounded-data-writes"],
                           "without other API features")):
        refused = subprocess.run([*common, *flags], cwd=root, capture_output=True, text=True, timeout=10)
        assert refused.returncode == 2 and reason in refused.stderr, refused
        assert not append_log.exists()

    payload = b'<urn:installed-append> <urn:p> "installed success" .\n'
    head_file = restored / "HEAD"
    preceding = head_file.read_bytes()
    with subprocess.Popen([*common, "--allow-update", "--auth-audit-log", append_log],
                          cwd=root, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True) as protected:
        try:
            with selectors.DefaultSelector() as event:
                event.register(protected.stdout, selectors.EVENT_READ)
                assert event.select(10), "installed graph-append service did not start"
            url = protected.stdout.readline().strip()
            assert url.startswith("http://127.0.0.1:")
            headers = {"Authorization": "Bearer " + token, "Content-Type": "application/n-triples"}
            for route, status in (("/v1/query-graph", 403), ("/v1/sparql", 403),
                                  ("/v1/append-graph?graph=urn:empty", 403)):
                try:
                    urlopen(Request(url + route, data=payload, headers=headers), timeout=5)
                except HTTPError as error:
                    with error:
                        assert error.code == status and json.load(error)["code"] == "forbidden"
                else:
                    raise AssertionError("installed append service widened scope")
            assert head_file.read_bytes() == preceding
            for inserted in (1, 0):
                with urlopen(Request(url + "/v1/append-graph", data=payload, headers=headers),
                             timeout=5) as response:
                    assert json.load(response) == {"inserted": inserted}
                if inserted:
                    appended = head_file.read_bytes()
                    assert appended != preceding
                else:
                    assert head_file.read_bytes() == appended
        finally:
            protected.terminate()
            protected.wait(timeout=10)
    exported = subprocess.check_output([binary, "dataset-export", restored, "turtle", "--graph", "urn:links",
                                        "--graph-memory-mib", "64"], cwd=root)
    assert payload in exported and b'<urn:node> <urn:label> "ready"@en' in exported
    assert payload not in subprocess.check_output([binary, "dataset-export", restored, "turtle"], cwd=root)
    journal = append_log.read_text(encoding="ascii")
    assert [(row["version"], row["principal_id"], row["action"], row["decision"])
            for row in map(json.loads, journal.splitlines())] == [
                (2, principal, "write", decision) for decision in ("deny", "deny", "deny", "allow", "allow")]
    assert all(fragment not in journal for fragment in (token, "urn:links", "urn:installed-append"))
    print("Installed append-only credential writes one named graph and retries without changing HEAD")


    # The optional writer is exercised with the installed binary and wheel.
    bounded_db = root / "bounded-live"
    run("dataset-create", bounded_db)
    with subprocess.Popen([launcher, bounded_db, "--binary", binary, "--dataset", "--port", "0",
                           "--allow-update", "--dataset-bounded-data-writes", "--auth-config", credentials],
                          cwd=root, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True) as bounded:
        try:
            with selectors.DefaultSelector() as event:
                event.register(bounded.stdout, selectors.EVENT_READ)
                assert event.select(10), "installed bounded service did not start"
            url = bounded.stdout.readline().strip()
            assert url.startswith("http://127.0.0.1:")
            writer = Client(url, timeout=5, token=write_token)
            writer.update("INSERT DATA { <urn:installed-bounded> <urn:test> <urn:verified> }")
        finally:
            bounded.terminate()
            bounded.wait(timeout=10)
    result = json.loads(run("dataset-query", bounded_db, "-", "--format", "json",
                            text="ASK { <urn:installed-bounded> <urn:test> <urn:verified> }")[0])
    assert result["boolean"] is True
    print("Installed managed operator commits and reopens bounded DATA writes")

    audited = json.loads(run("dataset-validate", restored, *scope, "--with-version")[0])
    assert (audited["data_graph"], audited["shapes_graph"]) == ("urn:links", "urn:rules")
    assert audited["version"] == json.loads(run("dataset-list", restored, "--json")[0])["version"]
    assert json.loads(run("dataset-validate", restored, *scope, "--graph-memory-mib", "1",
                          "--expect-version", audited["version"])[0]) == audited
    run("dataset-update", restored, "-", text="CREATE GRAPH <urn:later>")
    stale = subprocess.run([binary, "dataset-validate", restored, *scope, "--expect-version", audited["version"]],
                           capture_output=True, text=True, cwd=root, timeout=30)
    assert stale.returncode == 4 and not stale.stdout, stale
    print("Installed operator ties SHACL data and rules to a committed version")


def receipt_restore(binary, launcher, root):
    """Exercise the expanded restore through the installed CLI and installed wheel."""
    from triplebit_http import Client, __file__ as module_path

    module = Path(module_path).resolve()
    assert module.is_relative_to(Path(sys.prefix).resolve()), module
    assert launcher.parent.resolve() == (Path(sys.prefix) / "bin").resolve(), launcher
    print(f"Installed receipt client: {module}")

    def run(*args):
        return subprocess.check_output([binary, *args], cwd=root, text=True, timeout=30)

    def usage(dataset):
        return json.loads(run("dataset-write-receipts", dataset))

    def writer_command(dataset, *options):
        return [launcher, dataset, "--binary", binary, "--dataset", "--port", "0",
                "--allow-update", "--dataset-coordinate-writes", "--dataset-write-receipts", *options]

    @contextmanager
    def writer(dataset, *options):
        with subprocess.Popen(writer_command(dataset, *options), cwd=root, stdout=subprocess.PIPE,
                              text=True) as process:
            try:
                with selectors.DefaultSelector() as ready:
                    ready.register(process.stdout, selectors.EVENT_READ)
                    assert ready.select(15), "installed receipt service did not start"
                endpoint = process.stdout.readline().strip()
                assert endpoint.startswith("http://127.0.0.1:"), endpoint
                yield Client(endpoint, timeout=10)
            finally:
                process.terminate()
                process.wait(timeout=10)

    source, archive, restored = (root / name for name in ("receipt-source", "receipt-backup", "receipt-restored"))
    run("dataset-create", source)
    run("dataset-write-receipt-limit", source, "4096")
    seed = "INSERT DATA { <urn:installed-receipt> <urn:test> <urn:seed> }"
    oldest = "0" * 32
    with writer(source) as client:
        for index in range(1070):
            client.update_recorded(seed, request_id=f"{index:032x}")
        archived_receipt = client.write_receipt(oldest)
        assert archived_receipt is not None and archived_receipt.inserted == 1
    backup = json.loads(run("dataset-backup", source, archive, "--with-archive-id"))
    archive_id = backup["archive_id"]
    counts = {"used": 1070, "limit": 4096, "remaining": 3026}
    forecast = json.loads(run("dataset-backup-verify", archive, "--expect-archive-id", archive_id,
                              "--with-receipt-usage", "--restore-receipt-limit", "4096"))
    assert forecast["receipt_usage_after_restore"] == counts, forecast
    receipt = json.loads(run("dataset-restore", archive, restored, "--expect-archive-id", archive_id,
                             "--restore-receipt-limit", "4096", "--require-receipt-headroom", "3026",
                             "--with-receipt", "--with-receipt-usage"))
    assert receipt["archive_id"] == archive_id and receipt["status"] == "restored", receipt
    assert receipt["receipt_usage_after_restore"] == counts, receipt
    assert usage(restored) == {"version": receipt["restored_version"], **counts}
    default_target = root / "receipt-default-restore"
    default_receipt = json.loads(run("dataset-restore", archive, default_target, "--with-receipt"))
    assert set(default_receipt) == {"archive_id", "status", "restored_version", "graphs"}
    over_target = root / "receipt-over-limit-restore"
    over = json.loads(run("dataset-restore", archive, over_target, "--with-receipt", "--with-receipt-usage"))
    assert over["receipt_usage_after_restore"] == {"used": 1070, "limit": 1024, "remaining": 0}
    invalid_target = root / "receipt-invalid-restore"
    invalid = subprocess.run([binary, "dataset-restore", archive, invalid_target, "--with-receipt-usage"],
                             cwd=root, capture_output=True, text=True, timeout=30)
    assert invalid.returncode and not invalid.stdout and not invalid_target.exists(), invalid
    assert "requires --with-receipt" in invalid.stderr, invalid
    insufficient_target = root / "receipt-insufficient-restore"
    insufficient = subprocess.run(
        [binary, "dataset-restore", archive, insufficient_target, "--expect-archive-id", archive_id,
         "--restore-receipt-limit", "4096", "--require-receipt-headroom", "3027",
         "--with-receipt", "--with-receipt-usage"],
        cwd=root, capture_output=True, text=True, timeout=30)
    assert insufficient.returncode and not insufficient.stdout and not insufficient_target.exists(), insufficient
    assert "3026 available, 3027 required" in insufficient.stderr, insufficient
    def startup_rejected(command, detail):
        failed = subprocess.run(command, cwd=root, capture_output=True, text=True, timeout=15)
        assert failed.returncode == 2 and not failed.stdout and detail in failed.stderr, failed

    guard = "--require-receipt-headroom"
    expanded_head = (restored / "HEAD").read_bytes()
    over_head = (over_target / "HEAD").read_bytes()
    startup_rejected(writer_command(restored, guard, "3027"), "3026 available, 3027 required")
    startup_rejected(writer_command(over_target, guard, "1"), "0 available, 1 required")
    startup_rejected(writer_command(root / "missing-catalog", guard, "1"), "cannot verify write receipt headroom")
    startup_rejected(writer_command(restored, guard, "-1"), "must be nonnegative")
    startup_rejected([launcher, restored, "--binary", binary, "--dataset", guard, "1"],
                     "requires --dataset-write-receipts")
    assert (restored / "HEAD").read_bytes() == expanded_head and usage(restored)["remaining"] == 3026
    assert (over_target / "HEAD").read_bytes() == over_head and usage(over_target)["remaining"] == 0
    fresh = "f" * 32
    insert = "INSERT DATA { _:fresh <urn:test> <urn:restored-write> }"
    query = "SELECT ?s WHERE { ?s <urn:test> <urn:restored-write> }"
    with writer(restored, guard, "3026") as client:
        assert client.write_receipt(oldest) == archived_receipt
        assert client.write_receipt(fresh) is None and not client.query(query).rows
        client.update_recorded(insert, request_id=fresh)
        committed = client.write_receipt(fresh)
        assert committed is not None and (committed.inserted, committed.deleted) == (1, 0)
        assert committed.previous_version == receipt["restored_version"]
        assert len(client.query(query).rows) == 1
    after = {"version": committed.committed_version, "used": 1071, "limit": 4096, "remaining": 3025}
    assert usage(restored) == after
    head = (restored / "HEAD").read_bytes()
    startup_rejected(writer_command(restored, guard, "3026"), "3025 available, 3026 required")
    with writer(restored) as client:
        assert client.write_receipt(fresh) == committed
        client.update_recorded(insert, request_id=fresh)
        assert client.write_receipt(fresh) == committed
        assert len(client.query(query).rows) == 1
    assert (restored / "HEAD").read_bytes() == head and usage(restored) == after
    print("Installed startup headroom passed: exact capacity serves, lower capacity refuses without changes")
    print("Installed receipt restore passed: 1070/4096, first write 1071/4096, replay unchanged")



if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("launcher", type=Path)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("source")
    parser.add_argument("--receipt-restore-only", action="store_true")
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        root = Path(temp)
        binary, launcher = args.binary.resolve(), args.launcher.absolute()
        if not args.receipt_restore_only:
            workflow(binary, launcher, root)
            if sys.platform.startswith("linux"):
                subprocess.run([sys.executable, "-I",
                    str(Path(__file__).resolve().with_name("recorded_append_http.py")), str(binary)],
                    check=True, timeout=90)
            subprocess.run([sys.executable, "-I",
                str(Path(__file__).resolve().with_name("recorded_append_sdk.py")), str(binary)],
                check=True, timeout=90)
        receipt_restore(binary, launcher, root)
    digest = hashlib.sha256(args.wheel.read_bytes()).hexdigest()
    print(f"Clean operator workflow passed: {platform.system()} {platform.machine()} source={args.source} wheel SHA256={digest}")
