"""Run Java source tests and a packaged SDK client against disposable v1 services."""
from collections import Counter
import hashlib
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
from threading import Event, Thread
from urllib.parse import urlsplit
import zipfile

from http_service import serving

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))


def ranked_evidence(binary, work, classpath, sdk):
    dataset = work / "evidence-db"
    subprocess.run([binary, "dataset-create", dataset], check=True)

    def update(request):
        subprocess.run([binary, "dataset-update", dataset, "-"], input=request.encode("utf-8"), check=True)

    def version():
        return json.loads(subprocess.check_output([binary, "dataset-verify", dataset, "--with-version"]))["version"]

    update("""PREFIX e: <urn:triplebit:evidence:>
        INSERT DATA { GRAPH <urn:evidence:local> {
          <urn:evidence:hit> <urn:evidence:label> "bearing" ;
            <urn:evidence:embedding> "[0.8,0.6]"^^<http://www.w3.org/1999/02/22-rdf-syntax-ns#JSON> ;
            <urn:evidence:selected> <urn:evidence:yes> ; <urn:evidence:related> <urn:evidence:link> ;
            e:representation <urn:evidence:rep> ; e:start 1 ; e:end 3 .
          <urn:evidence:missing> <urn:evidence:label> "bearing" .
          <urn:evidence:vector> <urn:evidence:label> "different" ;
            <urn:evidence:embedding> "[1,0]"^^<http://www.w3.org/1999/02/22-rdf-syntax-ns#JSON> .
          <urn:evidence:link> <urn:evidence:related> <urn:evidence:last> .
          <urn:evidence:rep> e:document <urn:evidence:doc> ; e:revision "r1" ; e:content "a😀轴尾" .
        } GRAPH <urn:evidence:unregistered> {
          <urn:evidence:decoy> <urn:evidence:label> "bearing" .
        } }""")
    filter_file = work / "java-evidence-filter.rq"
    filter_file.write_text("SELECT ?resource { ?resource <urn:evidence:selected> <urn:evidence:yes> }",
                           encoding="utf-8")

    def indexes(suffix):
        text, vector = work / f"java-{suffix}.text", work / f"java-{suffix}.vector"
        scope = ("--graph", "<urn:evidence:local>")
        subprocess.run([binary, "dataset-text-index", dataset, text, *scope, "--predicate", "<urn:evidence:label>"],
                       check=True)
        subprocess.run([binary, "dataset-vector-index", dataset, vector, "<urn:evidence:embedding>", *scope],
                       check=True)
        return [("urn:evidence:local", text, vector)]

    def check(url, mode, *expected):
        subprocess.run(["java", "-cp", classpath, str(sdk / "src/test/fixtures/InstalledEvidence.java"),
                        url, mode, *expected], check=True, timeout=60)

    configuration = dict(dataset=True, evidence_filters=[("urn:evidence:local", "selected", filter_file)])
    before = version()
    with serving(binary, dataset, False, evidence_indexes=indexes("before"), **configuration) as endpoint:
        check(endpoint, "initial", before, "r1", "😀轴")
        if version() != before:
            raise RuntimeError("the Java evidence read changed the catalog")
        update("""PREFIX e: <urn:triplebit:evidence:>
          DELETE DATA { GRAPH <urn:evidence:local> { <urn:evidence:rep> e:revision "r1" ; e:content "a😀轴尾" } };
          INSERT DATA { GRAPH <urn:evidence:local> { <urn:evidence:rep> e:revision "r2" ; e:content "a😀泵尾" } }""")
        after = version()
        if before == after:
            raise RuntimeError("the evidence fixture did not advance the catalog")
        check(endpoint, "stale")
    with serving(binary, dataset, False, evidence_indexes=indexes("after"), **configuration) as endpoint:
        check(endpoint, "refreshed", after, "r2", "😀泵")
        if version() != after:
            raise RuntimeError("the refreshed Java evidence read changed the catalog")


def guarded_writes(binary, work, classpath, sdk, policy, tokens):
    import fcntl
    from unittest.mock import patch
    from triplebit_http.server import Handler
    if not sys.platform.startswith("linux"):
        return
    dataset = work / "java-guarded-db"
    subprocess.run([binary, "dataset-create", dataset], check=True)
    subprocess.run([binary, "dataset-update", dataset, "-"], input=b"""INSERT DATA {
      <urn:focus> <urn:p> <urn:old> .
      GRAPH <urn:rules> { <urn:r> <http://www.w3.org/ns/shacl#targetNode> <urn:focus> ;
        <http://www.w3.org/ns/shacl#path> <urn:p> ; <http://www.w3.org/ns/shacl#minCount> 1 }
    }""", check=True)
    profile = dict(dataset=True, dataset_coordinate_writes=True, dataset_write_receipts=True,
                   dataset_guarded_write_address_space_mib=128, auth_policy=policy)
    def usage():
        return json.loads(subprocess.check_output([binary, "dataset-write-receipts", dataset], timeout=15))
    def check(url, mode, version):
        subprocess.run(["java", "-Djdk.httpclient.enableAllMethodRetry=true", "-cp", classpath,
                        str(sdk / "src/test/fixtures/InstalledGuardedWrite.java"), url, mode, version],
                       env={**os.environ, "TB_SYNTHETIC_READ": tokens["read"], "TB_SYNTHETIC_WRITE": tokens["write"]},
                       check=True, timeout=60)
    with serving(binary, dataset, True, **profile, timeout_ms=5000) as url:
        check(url, "live", usage()["version"])
        before = usage()
        assert before["used"] == 1
        original = Handler.reply
        replies = []
        def drop_reply(handler, status, media, length, **kwargs):
            if status == 200 and handler.headers.get("X-TripleBit-Write-ID") == "b" * 32:
                replies.append(status)
                handler.close_connection = True
                try:
                    handler.connection.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                return
            return original(handler, status, media, length, **kwargs)
        with patch.object(Handler, "reply", drop_reply):
            check(url, "lost", before["version"])
        assert replies == [200]
        committed = usage()
        assert committed["used"] == 2 and committed["version"] != before["version"]
    with serving(binary, dataset, True, **profile, timeout_ms=5000) as url:
        check(url, "recover", before["version"])
        assert usage() == committed
    with serving(binary, dataset, True, **profile, recorded_min_free_bytes=2**63-1, timeout_ms=5000) as url:
        check(url, "reserve", committed["version"])
        check(url, "recover", before["version"])
    assert usage() == committed
    with serving(binary, dataset, True, **profile, timeout_ms=600) as url:
        with (dataset / "READERS").open("rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            check(url, "timeout", committed["version"])
    assert usage() == committed
    data = subprocess.check_output([binary, "dataset-export", dataset, "nquads"], timeout=15).decode()
    assert data.count("<urn:focus> <urn:p> <urn:lost> .") == 1
    assert data.count("<urn:focus> <urn:p> <urn:new> .") == 1
    print("Packaged Java guarded writer: actual atomic receipt, known rejection and unknown lost reply; JVM automatic retry setting cannot duplicate writes")


def recorded_writes(binary, work, classpath, sdk, policy, tokens):
    dataset = work / "java-receipts-db"
    subprocess.run([binary, "dataset-create", dataset], check=True, timeout=15)
    profile = dict(dataset=True, dataset_coordinate_writes=True, dataset_write_receipts=True,
                   auth_policy=policy)
    counts = Counter()
    release = Event()

    def run_fixture(direct, other):
        subprocess.run(["java", "-Djdk.httpclient.enableAllMethodRetry=true", "-cp", classpath,
                        str(sdk / "src/test/fixtures/InstalledWriteReceipts.java"), direct, other],
                       env={**os.environ, "TB_SYNTHETIC_READ": tokens["read"],
                            "TB_SYNTHETIC_WRITE": tokens["write"]}, check=True, timeout=45)

    with serving(binary, dataset, True, **profile) as direct:
        destination = urlsplit(direct)

        class LosingReply(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def send_json(self, status, data, version=True):
                body = json.dumps(data).encode()
                self.send_response(status)
                if version:
                    self.send_header("X-TripleBit-API-Version", "1")
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                try:
                    self.wfile.write(body)
                except BrokenPipeError:
                    pass

            def do_GET(self):
                key = self.path.rsplit("/", 1)[-1]
                if key == "b" * 32:
                    self.send_json(404, {"code": "receipt_not_observed", "message": "unverified"}, version=False)
                elif key == "e" * 32:
                    self.send_json(200, {"status": "committed", "request_id": "d" * 32})
                elif key == "f" * 32:
                    self.send_json(200, {"excess": "x" * 9000})
                else:
                    counts["unexpected"] += 1
                    self.send_error(400)

            def do_POST(self):
                key = self.headers.get("X-TripleBit-Write-ID")
                counts[key] += 1
                data = self.rfile.read(int(self.headers["Content-Length"]))
                typed = {"b" * 32: (504, "write_admission_timeout"),
                         "c" * 32: (507, "write_receipt_capacity")}
                if key in typed:
                    status, code = typed[key]
                    self.send_json(status, {"code": code, "message": "fixture"})
                    return
                conn = HTTPConnection(destination.hostname, destination.port, timeout=10)
                try:
                    conn.request("POST", self.path, body=data, headers={
                        "Content-Type": self.headers["Content-Type"],
                        "X-TripleBit-Write-ID": key,
                        "Authorization": self.headers["Authorization"],
                    })
                    with conn.getresponse() as reply:
                        assert reply.status == 204
                        reply.read()
                finally:
                    conn.close()
                if key == "a" * 32:
                    release.wait(12)
                # Upstream committed. An illicit hidden retry would receive an ACK
                # here, whereas one call must surface the initial lost response.
                if counts[key] > 1:
                    self.send_response(204)
                    self.send_header("X-TripleBit-API-Version", "1")
                    self.end_headers()
                    return
                self.connection.shutdown(socket.SHUT_RDWR)

        with ThreadingHTTPServer(("127.0.0.1", 0), LosingReply) as proxy:
            thread = Thread(target=proxy.serve_forever, daemon=True)
            thread.start()
            try:
                run_fixture(direct, f"http://127.0.0.1:{proxy.server_port}")
            finally:
                release.set()
                proxy.shutdown()
                thread.join(timeout=5)
        assert counts == Counter({ch * 32: 1 for ch in "abcd"}), counts
    with serving(binary, dataset, True, **profile) as reopened:
        run_fixture(reopened, "reopened")
    before = (dataset / "HEAD").read_bytes()
    info = os.statvfs(dataset)
    assert info.f_bavail * info.f_frsize < 2**63 - 1
    with serving(binary, dataset, True, **profile, recorded_min_free_bytes=2**63-1) as guarded:
        run_fixture(guarded, "reserve")
        assert (dataset / "HEAD").read_bytes() == before
    with serving(binary, dataset, True, **profile, recorded_min_free_bytes=1) as resumed:
        run_fixture(resumed, "reserve-resume")
        assert json.loads(subprocess.check_output([binary, "dataset-write-receipts", dataset]))["used"] == 3


def bound_graph_append(binary, work, classpath, sdk):
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.auth_audit import AuthorizationAudit
    db=work/"java-bound-append"
    def cli(*args,data=None):
        return subprocess.check_output([binary,*args],input=data,timeout=25)
    cli("dataset-create",db)
    cli("dataset-update",db,"-",data=b"CREATE GRAPH <urn:append:a>; CREATE GRAPH <urn:append:b>")
    tokens={k:secrets.token_urlsafe(32) for k in ("a","b")}
    cfg=work/"java-append-auth.json"
    cfg.write_text(json.dumps({"version":5,"tokens":[
        {"role":"write","principal_id":"append-"+k,"graph_iri":"urn:append:"+k,
         "sha256":hashlib.sha256(v.encode()).hexdigest()} for k,v in tokens.items()]}))
    cfg.chmod(0o600)
    journal=work/"java-append-audit.jsonl";seen=[]
    with AuthorizationAudit(journal,version=2) as audit, serving(
            binary,db,True,dataset=True,auth_policy=AuthPolicy.load(cfg),auth_audit=audit,timeout_ms=5000) as url:
        target=urlsplit(url)
        class LosingReply(BaseHTTPRequestHandler):
            def log_message(self,*_): pass
            def do_POST(self):
                body=self.rfile.read(int(self.headers["Content-Length"]))
                seen.append((self.path,body,self.headers.get("Authorization")))
                conn=HTTPConnection(target.hostname,target.port,timeout=10)
                try:
                    conn.request("POST",self.path,body=body,headers={
                        "Authorization":self.headers["Authorization"],"Content-Type":self.headers["Content-Type"]})
                    response=conn.getresponse()
                    assert response.status==200 and json.loads(response.read())=={"inserted":1}
                finally: conn.close()
                self.close_connection=True
        with ThreadingHTTPServer(("127.0.0.1",0),LosingReply) as proxy:
            thread=Thread(target=proxy.serve_forever,daemon=True);thread.start()
            try:
                subprocess.run(["java","-Djdk.httpclient.enableAllMethodRetry=true","-cp",classpath,
                    str(sdk/"src/test/fixtures/InstalledBoundGraphAppend.java"),url,
                    f"http://127.0.0.1:{proxy.server_port}"],
                    env={**os.environ,"TB_SYNTHETIC_APPEND_A":tokens["a"],"TB_SYNTHETIC_APPEND_B":tokens["b"]},
                    check=True,timeout=90)
            finally: proxy.shutdown();thread.join(timeout=5)
        assert seen==[("/v1/append-graph",b'<urn:s> <urn:p> "lost" .\n',"Bearer "+tokens["a"])],seen
    assert set(cli("dataset-export",db,"nquads").splitlines())=={
        b'<urn:s> <urn:p> "a" <urn:append:a> .',b'<urn:s> <urn:p> "lost" <urn:append:a> .',
        b'<urn:s> <urn:p> "b" <urn:append:b> .'}
    log=journal.read_text()
    assert all(secret not in log for secret in (*tokens.values(),"urn:append:a","urn:append:b",'"lost"'))
    print("Packaged Java append preserves credential scope and exact data after a single lost acknowledgment")


def fenced_recorded_writes(binary, work, classpath, sdk, policy, tokens):
    """Exercise Java fenced recovery against actual commit, lost acknowledgment and restore."""
    live, old, current, old_restored, current_restored = (
        work / name for name in ("java-fence", "java-fence-old", "java-fence-current",
                                 "java-fence-old-restored", "java-fence-current-restored"))
    def cli(*args):
        return subprocess.check_output([binary, *args], timeout=25)
    cli("dataset-create", live)
    cli("dataset-backup", live, old)
    original = json.loads(cli("dataset-write-receipts", live))["version"]
    profile = dict(dataset=True, dataset_coordinate_writes=True, dataset_write_receipts=True,
                   auth_policy=policy, timeout_ms=5000)
    def run_fixture(url, mode, proxy=None):
        args = ["java", "-Djdk.httpclient.enableAllMethodRetry=true", "-cp", classpath,
                str(sdk / "src/test/fixtures/InstalledFencedWrite.java"),
                url, mode, original]
        if proxy is not None:
            args.append(proxy)
        subprocess.run(args, env={**os.environ, "TB_SYNTHETIC_READ": tokens["read"],
                                    "TB_SYNTHETIC_WRITE": tokens["write"]},
                       check=True, timeout=60)
    seen = []
    with serving(binary, live, True, **profile) as url:
        destination = urlsplit(url)
        class LosingFencedReply(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass
            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                key = self.headers.get("X-TripleBit-Write-ID")
                pin = self.headers.get("X-TripleBit-Write-Expect-Version")
                seen.append((self.path, key, pin, body))
                conn = HTTPConnection(destination.hostname, destination.port, timeout=10)
                try:
                    conn.request("POST", self.path, body=body, headers={
                        "Content-Type": self.headers["Content-Type"],
                        "X-TripleBit-Write-ID": key,
                        "X-TripleBit-Write-Expect-Version": pin,
                        "Authorization": self.headers["Authorization"],
                    })
                    with conn.getresponse() as response:
                        assert response.status == 204 and not response.read()
                finally:
                    conn.close()
                if len(seen) > 1:
                    self.send_response(204)
                    self.send_header("X-TripleBit-API-Version", "1")
                    self.end_headers()
                    return
                self.connection.shutdown(socket.SHUT_RDWR)
        with ThreadingHTTPServer(("127.0.0.1", 0), LosingFencedReply) as proxy:
            thread = Thread(target=proxy.serve_forever, daemon=True)
            thread.start()
            try:
                run_fixture(url, "lost", f"http://127.0.0.1:{proxy.server_port}")
            finally:
                proxy.shutdown()
                thread.join(timeout=5)
        assert seen == [("/v1/recorded-sparql", "1"*32, original,
                         b"INSERT DATA { <urn:fence> <urn:p> <urn:once> }")], seen
    snapshot = cli("dataset-export", live, "nquads")
    assert snapshot == b"<urn:fence> <urn:p> <urn:once> .\n", snapshot
    assert json.loads(cli("dataset-write-receipts", live))["used"] == 1
    with serving(binary, live, True, **profile) as url:
        run_fixture(url, "reopened")
    cli("dataset-backup", live, current)
    cli("dataset-restore", old, old_restored)
    cli("dataset-restore", current, current_restored)
    with serving(binary, current_restored, True, **profile) as url:
        run_fixture(url, "current-restored")
    assert cli("dataset-export", current_restored, "nquads") == snapshot
    with serving(binary, old_restored, True, **profile) as url:
        run_fixture(url, "old-restored")
    assert cli("dataset-export", old_restored, "nquads") == b"<urn:fence> <urn:p> <urn:fresh> .\n"
    assert cli("dataset-export", live, "nquads") == snapshot
    print("Packaged Java fenced writes preserve exact IDs, pins and bodies across lost acknowledgment and restore")


def checkpoint_plan(binary, work, classpath, sdk):
    from triplebit_http.auth import AuthPolicy

    dataset = work / "checkpoint-plan-db"
    subprocess.run([binary, "dataset-create", dataset], check=True, timeout=15)

    def version():
        return json.loads(subprocess.check_output([binary, "dataset-list", dataset, "--json"], timeout=15))["version"]

    stale = version()
    for update in (
        b"CREATE GRAPH <urn:hot>; INSERT DATA { <urn:a> <urn:p> <urn:b> }",
        b"INSERT DATA { GRAPH <urn:hot> { <urn:a> <urn:p> <urn:o> } }",
        b"INSERT DATA { GRAPH <urn:hot> { <urn:b> <urn:p> <urn:o> } }",
    ):
        subprocess.run([binary, "dataset-update", dataset, "-"], input=update, check=True, timeout=15)
    pin = version()
    head = (dataset / "HEAD").read_bytes()
    tokens = {role: secrets.token_urlsafe(32) for role in ("operator", "read")}
    config = work / "checkpoint-plan-auth.json"
    config.write_text(json.dumps({"version": 1, "tokens": [
        {"role": role, "sha256": hashlib.sha256(token.encode("ascii")).hexdigest()}
        for role, token in tokens.items()
    ]}), encoding="ascii")
    config.chmod(0o600)
    with serving(binary, dataset, False, dataset=True, auth_policy=AuthPolicy.load(config)) as url:
        subprocess.run(["java", "-cp", classpath,
                        str(sdk / "src/test/fixtures/InstalledCheckpointPlan.java"), url, pin, stale],
                       env={**os.environ, "TB_SYNTHETIC_OPERATOR": tokens["operator"],
                            "TB_SYNTHETIC_READ": tokens["read"]}, check=True, timeout=45)
        inventory = json.loads(subprocess.check_output(
            [binary, "dataset-list", dataset, "--json", "--with-wal-bytes"], timeout=15))
        assert inventory["graphs"] == [None, "urn:hot"] and inventory["wal_segments"] == [1, 2]
        subprocess.run(["java", "-cp", classpath,
                        str(sdk / "src/test/fixtures/InstalledWalInventory.java"), url, pin, stale,
                        *(str(size) for size in inventory["wal_logical_bytes"])],
                       env={**os.environ, "TB_SYNTHETIC_OPERATOR": tokens["operator"],
                            "TB_SYNTHETIC_READ": tokens["read"]}, check=True, timeout=45)
    assert (dataset / "HEAD").read_bytes() == head


def graph_health(binary, work, classpath, sdk):
    from triplebit_http.auth import AuthPolicy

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
    config = work / "graph-health-auth.json"
    config.write_text(json.dumps({"version": 1, "tokens": [
        {"role": role, "sha256": hashlib.sha256(token.encode("ascii")).hexdigest()}
        for role, token in tokens.items()]}), encoding="ascii")
    config.chmod(0o600)
    with serving(binary, db, False, dataset=True, auth_policy=AuthPolicy.load(config)) as url:
        for state, hidden in (("healthy", None), ("other_missing", default), ("selected_missing", named)):
            held = hidden.with_suffix(".held") if hidden is not None else None
            if hidden is not None:
                hidden.rename(held)
            try:
                subprocess.run(["java", "-cp", classpath,
                                str(sdk / "src/test/fixtures/InstalledGraphHealth.java"), url, pin, stale, iri, state],
                               env={**os.environ, "TB_SYNTHETIC_OPERATOR": tokens["operator"],
                                    "TB_SYNTHETIC_READ": tokens["read"]}, check=True, timeout=45)
            finally:
                if held is not None:
                    held.rename(hidden)
    with serving(binary, db, False, dataset=True, dataset_disk_reads=True, fixed_catalog_version=pin,
                 fixed_catalog_readiness=True, auth_policy=AuthPolicy.load(config)) as url:
        subprocess.run(["java", "-cp", classpath, str(sdk / "src/test/fixtures/InstalledGraphHealth.java"),
                        url, pin, stale, iri, "fixed"],
                       env={**os.environ, "TB_SYNTHETIC_OPERATOR": tokens["operator"],
                            "TB_SYNTHETIC_READ": tokens["read"]}, check=True, timeout=45)
    assert {p.name: p.read_bytes() for p in db.iterdir() if p.is_file()} == before


def shacl_report(binary, work, classpath, sdk):
    import fcntl
    from triplebit_http.auth import AuthPolicy

    db = work / "java-shacl-db"
    subprocess.run([binary, "dataset-create", db], check=True, timeout=15)
    def version():
        return json.loads(subprocess.check_output([binary, "dataset-list", db, "--json"], timeout=15))["version"]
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
        }}""".encode(), check=True, timeout=15)
    pin = version()
    before = {p.name: p.read_bytes() for p in db.iterdir() if p.is_file()}
    tokens = {role: secrets.token_urlsafe(32) for role in ("operator", "read")}
    config = work / "java-shacl-auth.json"
    config.write_text(json.dumps({"version": 1, "tokens": [
        {"role": role, "sha256": hashlib.sha256(token.encode("ascii")).hexdigest()}
        for role, token in tokens.items()]}), encoding="ascii")
    config.chmod(0o600)
    def fixture(url, state):
        subprocess.run(["java", "-cp", classpath, str(sdk / "src/test/fixtures/InstalledShacl.java"),
                        url, pin, stale, iri, state], env={**os.environ, "TB_SYNTHETIC_OPERATOR": tokens["operator"],
                        "TB_SYNTHETIC_READ": tokens["read"]}, check=True, timeout=45)
    # Ordinary native-child admission and the intentionally blocked reader
    # are separate cases, matching the Python HTTP and Node SDK tests.
    options = dict(dataset=True, auth_policy=AuthPolicy.load(config))
    with serving(binary, db, False, **options, timeout_ms=3000) as url:
        fixture(url, "normal")
    with serving(binary, db, False, **options, timeout_ms=350) as url:
        with (db / "READERS").open("rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fixture(url, "timeout")
    with serving(binary, db, False, **options, timeout_ms=3000) as url:
        fixture(url, "normal")
    if sys.platform.startswith("linux"):
        def preview_fixture(url, state):
            subprocess.run(["java", "-cp", classpath, str(sdk / "src/test/fixtures/InstalledUpdatePreview.java"),
                            url, pin, stale, iri, state], env={**os.environ, "TB_SYNTHETIC_OPERATOR": tokens["operator"],
                            "TB_SYNTHETIC_READ": tokens["read"]}, check=True, timeout=45)
        with serving(binary, db, False, **options, timeout_ms=3000, dataset_update_preview_address_space_mib=128) as url:
            preview_fixture(url, "normal")
        with serving(binary, db, False, **options, timeout_ms=350, dataset_update_preview_address_space_mib=128) as url:
            with (db / "READERS").open("rb") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                preview_fixture(url, "timeout")
    assert {p.name: p.read_bytes() for p in db.iterdir() if p.is_file()} == before


def receipt_usage(binary, work, classpath, sdk):
    from triplebit_http import Client
    from triplebit_http.auth import AuthPolicy

    dataset = work / "usage-db"
    subprocess.run([binary, "dataset-create", dataset], check=True, timeout=15)
    tokens = {role: secrets.token_urlsafe(32) for role in ("receipt_monitor", "read", "write")}
    config = work / "usage-auth.json"
    config.write_text(json.dumps({"version": 2, "tokens": [
        {"role": role, "principal_id": role + "-java-fixture",
         "sha256": hashlib.sha256(token.encode("ascii")).hexdigest()}
        for role, token in tokens.items()
    ]}), encoding="ascii")
    config.chmod(0o600)
    policy = AuthPolicy.load(config)

    def limits(*args):
        return json.loads(subprocess.check_output([binary, *args], timeout=15))

    def check(endpoint, expected):
        head = (dataset / "HEAD").read_bytes()
        subprocess.run(["java", "-cp", classpath,
                        str(sdk / "src/test/fixtures/InstalledReceiptUsage.java"), endpoint, *expected],
                       env={**os.environ, "TB_SYNTHETIC_MONITOR": tokens["receipt_monitor"],
                            "TB_SYNTHETIC_READ": tokens["read"], "TB_SYNTHETIC_WRITE": tokens["write"]},
                       check=True, timeout=45)
        assert (dataset / "HEAD").read_bytes() == head, "a capacity read changed the catalog"

    def values(expected):
        return [str(expected[field]) for field in ("version", "used", "limit", "remaining")]

    with serving(binary, dataset, True, dataset=True, auth_policy=policy) as endpoint:
        check(endpoint, ["disabled"])

    with serving(binary, dataset, True, dataset=True, dataset_coordinate_writes=True,
                 dataset_write_receipts=True, auth_policy=policy) as endpoint:
        check(endpoint, values(limits("dataset-write-receipts", dataset)))
        expanded = limits("dataset-write-receipt-limit", dataset, "4096")
        check(endpoint, values(expanded))
        writer = Client(endpoint, token=tokens["write"])
        # Functional boundary: preserve receipts beyond the lower quota after resetting it.
        for index in range(1070):
            writer.update_recorded("INSERT DATA { <urn:receipt> <urn:test> <urn:value> }",
                                   request_id=f"{index:032x}")
        verify_archived_receipt_usage(binary, work, dataset, {"used": 1070, "limit": 1024, "remaining": 0})
        reset = limits("dataset-write-receipt-limit", dataset, "1024")
        assert (reset["used"], reset["limit"], reset["remaining"]) == (1070, 1024, 0), reset
        check(endpoint, values(reset))
    print("Java packaged SDK: scoped usage, disabled endpoint and quota reset passed")


def verify_archived_receipt_usage(binary, work, dataset, counts):
    def limits(*args):
        return json.loads(subprocess.check_output([binary, *args], timeout=15))

    backup = work / "usage-archive"
    archived = limits("dataset-backup", dataset, backup, "--with-archive-id")
    before = {p.name: p.read_bytes() for p in backup.iterdir()}
    assert before["BACKUP"].startswith(b"TBDBAK04")
    archive_id = archived["archive_id"]
    summary = limits("dataset-backup-verify", backup, "--with-receipt-usage", "--expect-archive-id", archive_id)
    assert summary == {"status": "verified", "archive_id": archive_id, "graphs": 1,
                       "receipt_usage_after_restore": counts}
    assert {p.name: p.read_bytes() for p in backup.iterdir()} == before
    # Source still has an expanded admission limit. Guarded restore must use
    # the destination default, without publishing any directory or receipt.
    denied_restore = work / "guarded-usage"
    siblings = set(work.iterdir())
    rejected = subprocess.run([binary, "dataset-restore", backup, denied_restore, "--expect-archive-id", archive_id,
                               "--require-receipt-headroom", "1", "--with-receipt"],
                              capture_output=True, timeout=15)
    assert rejected.returncode == 1 and not rejected.stdout, rejected
    assert b"0 available, 1 required" in rejected.stderr
    assert set(work.iterdir()) == siblings and not denied_restore.exists()
    restored = work / "restored-usage"
    subprocess.run([binary, "dataset-restore", backup, restored, "--expect-archive-id", archive_id],
                   check=True, timeout=15)
    restored_usage = limits("dataset-write-receipts", restored)
    assert counts == {key: restored_usage[key] for key in counts}
    zero_restore = work / "zero-headroom-usage"
    subprocess.run([binary, "dataset-restore", backup, zero_restore, "--require-receipt-headroom", "0"],
                   check=True, timeout=15)
    zero_usage = limits("dataset-write-receipts", zero_restore)
    assert counts == {key: zero_usage[key] for key in counts}
    expanded_counts = {**counts, "limit": 4096, "remaining": 4096 - counts["used"]}
    assert expanded_counts["remaining"] == 3026
    expanded_forecast = limits("dataset-backup-verify", backup, "--with-receipt-usage",
                               "--restore-receipt-limit", "4096", "--expect-archive-id", archive_id)
    assert expanded_forecast == {**summary, "receipt_usage_after_restore": expanded_counts}
    expanded = work / "expanded-usage"
    siblings = set(work.iterdir())
    args = [binary, "dataset-restore", backup, expanded, "--expect-archive-id", archive_id,
            "--restore-receipt-limit", "4096", "--with-receipt", "--require-receipt-headroom"]
    rejected = subprocess.run([*args, "3027"], capture_output=True, timeout=15)
    assert rejected.returncode == 1 and not rejected.stdout and b"3026 available, 3027 required" in rejected.stderr
    assert set(work.iterdir()) == siblings
    receipt = json.loads(subprocess.check_output([*args, "3026"], timeout=15))
    assert (expanded / "HEAD").read_bytes().startswith(b"TBDSET06")
    assert limits("dataset-write-receipts", expanded) == {"version": receipt["restored_version"], **expanded_counts}
    from triplebit_http import Client
    oldest = "0" * 32
    original = limits("dataset-write-receipt", dataset, oldest)
    assert original["status"] == "committed" and limits("dataset-write-receipt", expanded, oldest) == original
    profile = dict(dataset=True, dataset_coordinate_writes=True, dataset_write_receipts=True)
    fresh = "f" * 32
    # A blank node would produce a second row if replay actually ran the update.
    insert = "INSERT DATA { _:fresh <urn:restored> <urn:new-write> }"
    query = "SELECT ?s WHERE { ?s <urn:restored> <urn:new-write> }"
    with serving(binary, expanded, True, **profile) as endpoint:
        client = Client(endpoint)
        client.update_recorded("INSERT DATA { <urn:receipt> <urn:test> <urn:value> }", request_id=oldest)
        assert limits("dataset-write-receipts", expanded) == {"version": receipt["restored_version"], **expanded_counts}
        assert not client.query(query).rows
        assert client.write_receipt(fresh) is None
        client.update_recorded(insert, request_id=fresh)
        fresh_receipt = client.write_receipt(fresh)
        assert fresh_receipt is not None and (fresh_receipt.inserted, fresh_receipt.deleted) == (1, 0)
        assert fresh_receipt.previous_version == receipt["restored_version"]
        assert len(client.query(query).rows) == 1
    after_write = {"version": fresh_receipt.committed_version, "used": 1071, "limit": 4096, "remaining": 3025}
    assert limits("dataset-write-receipts", expanded) == after_write
    with serving(binary, expanded, True, **profile) as endpoint:
        client = Client(endpoint)
        assert client.write_receipt(fresh) == fresh_receipt
        assert limits("dataset-write-receipt", expanded, oldest) == original
        assert len(client.query(query).rows) == 1
        head = (expanded / "HEAD").read_bytes()
        client.update_recorded(insert, request_id=fresh)
        assert len(client.query(query).rows) == 1
        assert client.write_receipt(fresh) == fresh_receipt
        assert (expanded / "HEAD").read_bytes() == head
    assert limits("dataset-write-receipts", expanded) == after_write
    assert {p.name: p.read_bytes() for p in backup.iterdir()} == before
    (backup / "BACKUP").write_bytes(before["BACKUP"][:-1])
    rejected = subprocess.run([binary, "dataset-backup-verify", backup, "--with-receipt-usage"],
                              capture_output=True, timeout=15)
    assert rejected.returncode == 1 and not rejected.stdout, rejected



def verify_receipt_recovery_point(binary, work):
    from triplebit_http import Client

    class LookupClient(Client):
        def __init__(self, endpoint):
            super().__init__(endpoint)
            self.requests = []

        def _request(self, request, **kwargs):
            self.requests.append((request.get_method(), urlsplit(request.full_url).path))
            return super()._request(request, **kwargs)

    def cli(*args):
        return json.loads(subprocess.check_output([binary, *args], timeout=15))

    source = work / "recovery-point-source"
    archive = work / "recovery-point-archive"
    restored = work / "recovery-point-restored"
    profile = dict(dataset=True, dataset_coordinate_writes=True, dataset_write_receipts=True)
    first, later = "a" * 32, "b" * 32
    query = "SELECT ?s WHERE { ?s <urn:recovery-point> <urn:after-backup> }"
    subprocess.run([binary, "dataset-create", source], check=True, timeout=15)
    with serving(binary, source, True, **profile) as endpoint:
        client = Client(endpoint)
        client.update_recorded("INSERT DATA { _:a <urn:recovery-point> <urn:before-backup> }", request_id=first)
        first_receipt = client.write_receipt(first)
        assert first_receipt is not None and first_receipt.inserted == 1
        archived = cli("dataset-backup", source, archive, "--with-archive-id")
        client.update_recorded("INSERT DATA { _:b <urn:recovery-point> <urn:after-backup> }", request_id=later)
        later_receipt = client.write_receipt(later)
        assert later_receipt is not None and later_receipt.inserted == 1
        assert later_receipt.previous_version == first_receipt.committed_version
        assert later_receipt.committed_version != first_receipt.committed_version
        assert len(client.query(query).rows) == 1

    restored_receipt = cli("dataset-restore", archive, restored, "--expect-archive-id", archived["archive_id"],
                           "--restore-receipt-limit", "4096", "--with-receipt")
    head = (restored / "HEAD").read_bytes()
    with serving(binary, restored, True, **profile) as endpoint:
        client = LookupClient(endpoint)
        assert client.write_receipt(first) == first_receipt
        assert client.write_receipt(later) is None
        assert client.requests == [("GET", "/v1/write-receipts/" + key) for key in (first, later)]
        assert not client.query(query).rows
    assert (restored / "HEAD").read_bytes() == head
    assert cli("dataset-write-receipts", restored) == {
        "version": restored_receipt["restored_version"], "used": 1, "limit": 4096, "remaining": 4095
    }
    with serving(binary, source, True, **profile) as endpoint:
        client = Client(endpoint)
        assert client.write_receipt(later) == later_receipt
        assert len(client.query(query).rows) == 1
    print("Receipt recovery point: post-backup source commit is not observed after restoring the older archive")



def export_bound_graph(binary, work, classpath, sdk):
    from triplebit_http.auth import AuthPolicy

    dataset = work / "java-bound-export-db"
    subprocess.run([binary, "dataset-create", dataset], check=True, timeout=15)
    subprocess.run([binary, "dataset-update", dataset, "-"], input=b"""CREATE GRAPH <urn:export-empty>;
        INSERT DATA { <urn:export-default> <urn:p> <urn:o> .
            GRAPH <urn:export-only> { <urn:export-allowed> <urn:p> <urn:o> }
            GRAPH <urn:export-other> { <urn:export-denied> <urn:p> <urn:o> } }""", check=True, timeout=15)
    names = {key: f"urn:export-{key}" for key in ("only", "empty", "missing")}
    tokens = {key: secrets.token_urlsafe(32) for key in names}
    config = work / "java-export-auth.json"
    config.write_text(json.dumps({"version": 3, "tokens": [
        {"role": "read", "principal_id": "export-" + key, "graph_iri": name,
         "sha256": hashlib.sha256(tokens[key].encode("ascii")).hexdigest()}
        for key, name in names.items()
    ]}), encoding="utf-8")
    config.chmod(0o600)
    policy = AuthPolicy.load(config)
    head = (dataset / "HEAD").read_bytes()
    with serving(binary, dataset, False, dataset=True, auth_policy=policy) as url:
        subprocess.run(["java", "-cp", classpath, str(sdk / "src/test/fixtures/InstalledBoundGraphExport.java"), url],
                       env={**os.environ, **{"TB_SYNTHETIC_EXPORT_" + key.upper(): val for key, val in tokens.items()}},
                       check=True, timeout=60)
    assert (dataset / "HEAD").read_bytes() == head


def generated_graph_writes(binary, work, classpath, sdk):
    """Packaged Java SDK, actual atomic CREATE, interruption after native commit."""
    from base64 import b64decode
    from importlib.util import find_spec
    from unittest.mock import patch
    from uuid import UUID
    from triplebit_http import Client
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.auth_audit import AuthorizationAudit
    from triplebit_http.server import Handler

    db = work / "java-generated-graphs"
    subprocess.run([binary, "dataset-create", db], check=True, timeout=20)
    seed = '<urn:default> <urn:p> "seed" .\n'
    payload = '<urn:java-sdk:exact> <urn:p> "Ω" .\n'
    subprocess.run([binary, "dataset-update", db, "-"],
                   input=b'INSERT DATA { <urn:default> <urn:p> "seed" . }', check=True, timeout=20)
    head = db / "HEAD"
    tokens = {role: secrets.token_urlsafe(32) for role in ("read", "write")}
    # Compile the fixture once against the packaged SDK. Every invocation
    # then runs that class (no repeated source-file compiler startup).
    fixture_classes = work / "java-generated-fixture"
    fixture_classes.mkdir()
    subprocess.run(["javac", "--release", "17", "-encoding", "UTF-8", "-cp", classpath,
                    "-d", str(fixture_classes), str(sdk / "src/test/fixtures/InstalledGraphCreation.java")],
                   check=True, timeout=120)
    fixture_cp = classpath + os.pathsep + str(fixture_classes)
    def java(mode, url, *args, token=None):
        env = dict(os.environ)
        env.pop("TB_SYNTHETIC_GRAPH_TOKEN", None)
        if token is not None:
            env["TB_SYNTHETIC_GRAPH_TOKEN"] = token
        return subprocess.check_output(["java", "-Djdk.httpclient.enableAllMethodRetry=true", "-cp", fixture_cp,
             "InstalledGraphCreation", mode, url, *args],
             env=env, text=True, timeout=90).rstrip("\r\n")

    with serving(binary, db, True, dataset=True, dataset_disk_reads=True) as url:
        output = java("live", url, "rdf" if find_spec("rdflib") is not None else "base")
        known = {}
        for row in output.splitlines():
            iri, encoded = row.split("\t", 1)
            known[iri] = b64decode(encoded).decode("utf-8")
        reader = Client(url)
        assert set(reader.list_graphs().graphs) == {None, *known}
        assert reader.get_graph() == seed
        for iri, value in known.items():
            assert reader.get_graph(iri) == value
        before = head.read_bytes()
        with patch("triplebit_http.server.uuid4", return_value=UUID(next(iter(known))[9:])):
            java("reject", url, "409", "graph_exists")
        assert head.read_bytes() == before

        replied = []
        original_reply = Handler.reply
        def lose_reply(handler, status, media, length, **kwargs):
            if status == 201 and kwargs.get("graph_location") is not None:
                replied.append(kwargs["graph_location"])
                handler.close_connection = True
                try:
                    handler.connection.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                return
            return original_reply(handler, status, media, length, **kwargs)

        with patch.object(Handler, "reply", lose_reply):
            print(java("lost", url))
        assert len(replied) == 1 and replied[0] not in known
        known[replied[0]] = payload
        assert set(reader.list_graphs().graphs) == {None, *known}
        assert reader.get_graph(replied[0]) == payload and reader.get_graph() == seed
        version = reader.list_graphs().version

    before = head.read_bytes()
    with serving(binary, db, False, dataset=True, dataset_disk_reads=True) as url:
        java("reject", url, "403", "read_only")
        reader = Client(url)
        assert set(reader.list_graphs().graphs) == {None, *known}
        assert reader.get_graph() == seed
        for iri, value in known.items():
            assert reader.get_graph(iri) == value
    with serving(binary, db, False, dataset=True, dataset_disk_reads=True, fixed_catalog_version=version) as url:
        java("reject", url, "404", "not_found")
    assert head.read_bytes() == before

    config = work / "java-generated-auth.json"
    config.touch(mode=0o600)
    def policy(version, roles, iri=None):
        rows = []
        for role in roles:
            row = {"role": role, "sha256": hashlib.sha256(tokens[role].encode("ascii")).hexdigest()}
            if version >= 2:
                row["principal_id"] = "java-create-" + role
            if version >= 3:
                row["graph_iri"] = iri
            rows.append(row)
        config.write_text(json.dumps({"version": version, "tokens": rows}), encoding="ascii")
        return AuthPolicy.load(config)

    with serving(binary, db, True, dataset=True, auth_policy=policy(1, ("read", "write"))) as url:
        java("reject", url, "401", "unauthenticated")
        java("reject", url, "403", "forbidden", token=tokens["read"])
        assert head.read_bytes() == before
        iri = java("auth-create", url, token=tokens["write"])
        assert iri not in known and Client(url, token=tokens["read"]).get_graph(iri) == payload
    before = head.read_bytes()
    for profile in (3, 4, 5):
        role = "write" if profile == 5 else "read"
        with AuthorizationAudit(work / f"java-generated-scoped-{profile}.jsonl", version=2) as audit:
            with serving(binary, db, profile == 5, dataset=True,
                         auth_policy=policy(profile, (role,), next(iter(known))), auth_audit=audit) as url:
                java("reject", url, "403", "forbidden", token=tokens[role])
    assert head.read_bytes() == before
    print("Packaged Java graph creation verified independent graphs, empty graph, exact content, atomically rejected collision, lost ack one commit, role/scope and reopen")


def query_control(binary, work, classpath, sdk):
    from concurrent.futures import ThreadPoolExecutor
    import time
    from unittest.mock import patch
    from triplebit_http import Client
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.server import CancellableRead
    from http_service import expect_error

    db = work / "java-query-control.tb"
    rows = "".join(f"<s{i}> <p> <o> .\n" for i in range(2000))
    subprocess.run([binary, "build", "-", db], input=rows.encode(), check=True)
    original = db.read_bytes()
    tokens = {role: secrets.token_urlsafe(32) for role in ("read", "operator")}
    cfg = work / "java-query-control-auth.json"
    cfg.write_text(json.dumps({"version": 1, "tokens": [
        {"role": role, "sha256": hashlib.sha256(token.encode()).hexdigest()} for role, token in tokens.items()]}))
    cfg.chmod(0o600)
    managed = work / "java-identified-managed"
    subprocess.run([binary, "dataset-create", managed], check=True)
    subprocess.run([binary, "dataset-update", managed, "-"],
                   input=b"INSERT DATA { GRAPH <urn:scope> { <urn:only> <urn:p> <urn:o> } }", check=True)
    managed_head = (managed / "HEAD").read_bytes()
    attached = Event()
    initial = CancellableRead.attach
    def observe(control, child):
        initial(control, child)
        attached.set()
    with patch.object(CancellableRead, "attach", observe):
        with serving(binary, db, False, workers=1, queue_size=1, timeout_ms=15000,
                     auth_policy=AuthPolicy.load(cfg)) as url:
            reader = Client(url, token=tokens["read"])
            operator = Client(url, token=tokens["operator"])
            with ThreadPoolExecutor(max_workers=2) as calls:
                slow = "SELECT (COUNT(*) AS ?n) { ?s <p> ?x . ?t <p> ?y . ?u <p> ?z }"
                running = calls.submit(reader.query, slow, query_id="long")
                assert attached.wait(5)
                pending = calls.submit(reader.query, "ASK {}", query_id="pending")
                deadline = time.monotonic() + 5
                while len(operator.list_queries()) != 2:
                    assert time.monotonic() < deadline
                    time.sleep(.01)
                with serving(binary, managed, False, dataset=True) as scoped:
                    subprocess.run(["java", "-cp", classpath, str(sdk / "src/test/fixtures/InstalledQueryControl.java"), url, scoped],
                                   env={**os.environ, "TB_SYNTHETIC_OPERATOR": tokens["operator"], "TB_SYNTHETIC_READ": tokens["read"]},
                                   check=True, timeout=30)
                for future in (running, pending):
                    expect_error(lambda: future.result(timeout=5), 409, "query_cancelled")
            assert not operator.list_queries()
            assert reader.query("ASK {}")
    assert db.read_bytes() == original
    assert (managed / "HEAD").read_bytes() == managed_head


def run(binary):
    from triplebit_http.auth import AuthPolicy

    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        dataset = work / "db"
        classpath = work / "sdk-classpath"
        sdk = ROOT / "sdk/java"
        subprocess.run([binary, "dataset-create", dataset], check=True)
        with (serving(binary, dataset, True, dataset=True) as writer,
              serving(binary, dataset, False, dataset=True) as reader,
              serving(binary, dataset, False, dataset=True, dataset_disk_reads=True) as disk_reader):
            subprocess.run(["mvn", "-B", "-f", str(sdk / "pom.xml"),
                            f"-Dtriplebit.writable={writer}", f"-Dtriplebit.readonly={reader}",
                            f"-Dtriplebit.diskReadonly={disk_reader}", "package",
                            "org.apache.maven.plugins:maven-dependency-plugin:3.8.1:build-classpath",
                            "-DincludeScope=runtime", f"-Dmdep.outputFile={classpath}"], check=True)

        # Only the digest goes into the server configuration. The Java fixture gets
        # disposable secrets from its process environment, not the command line.
        tokens = {role: secrets.token_urlsafe(32) for role in ("read", "write")}
        config = work / "auth.json"
        config.write_text(json.dumps({"version": 1, "tokens": [
            {"role": role, "sha256": hashlib.sha256(token.encode("ascii")).hexdigest()}
            for role, token in tokens.items()
        ]}), encoding="ascii")
        config.chmod(0o600)
        policy = AuthPolicy.load(config)
        jars = list((sdk / "target").glob("triplebit-client-*.jar"))
        if len(jars) != 1:
            raise RuntimeError("expected exactly one freshly packaged SDK JAR")
        with zipfile.ZipFile(jars[0]) as jar:
            for name in ("LICENSE", "NOTICE"):
                path = "META-INF/" + name
                assert jar.namelist().count(path) == 1
                assert jar.read(path) == (ROOT / name).read_bytes()
        print("Java SDK JAR carries exact project LICENSE and NOTICE")
        package_classpath = os.pathsep.join((str(jars[0]), classpath.read_text(encoding="utf-8").strip()))
        with (serving(binary, dataset, True, dataset=True, auth_policy=policy) as writable,
              serving(binary, dataset, False, dataset=True, auth_policy=policy) as readonly):
            subprocess.run(["java", "-cp", package_classpath,
                            str(sdk / "src/test/fixtures/InstalledCredentials.java"), writable, readonly],
                           env={**os.environ, "TB_SYNTHETIC_READ": tokens["read"],
                                "TB_SYNTHETIC_WRITE": tokens["write"]}, check=True, timeout=60)
        if sys.platform.startswith("linux"):
            from java_sdk_https import check as check_java_https
            check_java_https(binary, package_classpath)
            from java_cancellation_https import check as check_java_cancellation_https
            check_java_cancellation_https(binary, package_classpath)
        from java_staged_sdk import check as check_java_staged
        check_java_staged(binary, package_classpath)
        from java_personalized_rank import check as check_java_rank
        check_java_rank(binary, package_classpath)
        from java_bound_query import check as check_java_bound_query
        check_java_bound_query(binary, package_classpath)
        from java_bulk_export import check as check_java_bulk_export
        check_java_bulk_export(binary, package_classpath)
        from java_bulk_export_large import check as check_java_bulk_export_large
        check_java_bulk_export_large(binary, package_classpath)
        from java_group_key_exists import check as check_java_group_key_exists
        check_java_group_key_exists(binary, package_classpath)
        export_bound_graph(binary, work, package_classpath, sdk)
        recorded_writes(binary, work, package_classpath, sdk, policy, tokens)
        fenced_recorded_writes(binary, work, package_classpath, sdk, policy, tokens)
        guarded_writes(binary, work, package_classpath, sdk, policy, tokens)
        bound_graph_append(binary, work, package_classpath, sdk)
        from javascript_recorded_bound_append import check_recorded_bound_append
        check_recorded_bound_append(binary, java_command=[
            "java", "-Djdk.httpclient.enableAllMethodRetry=true", "-cp", package_classpath,
            str(sdk / "src/test/fixtures/InstalledRecordedBoundGraphAppend.java")])
        ranked_evidence(binary, work, package_classpath, sdk)
        receipt_usage(binary, work, package_classpath, sdk)
        checkpoint_plan(binary, work, package_classpath, sdk)
        graph_health(binary, work, package_classpath, sdk)
        shacl_report(binary, work, package_classpath, sdk)
        verify_receipt_recovery_point(binary, work)
        generated_graph_writes(binary, work, package_classpath, sdk)
        query_control(binary, work, package_classpath, sdk)
        from authenticated_paths_sdk import check_authenticated_paths
        check_authenticated_paths(binary, java_command=["java", "-cp", package_classpath,
            str(sdk / "src/test/fixtures/InstalledAuthenticatedPaths.java")])
        from operator_verification_sdk import exercise
        exercise(binary, lambda url, pin, stale, iri, state, auth: subprocess.run(
            ["java", "-cp", package_classpath, str(sdk / "src/test/fixtures/InstalledVerification.java"),
             url, pin, stale, iri, state],
            env={**os.environ, "TB_SYNTHETIC_OPERATOR": auth["operator"], "TB_SYNTHETIC_READ": auth["read"]},
            check=True, timeout=45))

        from receipt_preflight_sdk import exercise_receipt_preflight
        exercise_receipt_preflight(binary, lambda url,pin,stale,state,tokens: subprocess.run(
            ["java","-cp",package_classpath,str(sdk / "src/test/fixtures/InstalledReceiptPreflight.java"),
             url,pin,stale,state],
            env={**os.environ, **{"TB_SYNTHETIC_"+role.upper(): token for role,token in tokens.items()}},
            check=True, timeout=45))

        from receipt_segment_status_sdk import exercise_receipt_segment_status
        exercise_receipt_segment_status(binary, lambda url,pin,stale,segment,state,tokens: subprocess.run(
            ["java","-cp",package_classpath,str(sdk / "src/test/fixtures/InstalledReceiptSegmentStatus.java"),
             url,pin,stale,segment,state],
            env={**os.environ, **{"TB_SYNTHETIC_"+role.upper(): token for role,token in tokens.items()}},
            check=True, timeout=45))

        from active_receipts_sdk import exercise_active_receipts
        exercise_active_receipts(binary, lambda url,pin,stale,state,tokens: subprocess.run(
            ["java","-cp",package_classpath,str(sdk / "src/test/fixtures/InstalledActiveReceipts.java"),
             url,pin,stale,state],
            env={**os.environ, **{"TB_SYNTHETIC_"+role.upper(): token for role,token in tokens.items()}},
            check=True, timeout=45))

        from subclass_membership_sdk import exercise_membership
        exercise_membership(binary, lambda url,pin,stale,tokens: subprocess.run(
            ["java","-cp",package_classpath,str(sdk/"src/test/fixtures/InstalledSubclassMembership.java"),url,pin,stale],
            env={**os.environ, **{"TB_SYNTHETIC_"+role.upper():token for role,token in tokens.items()}},
            check=True, timeout=45))


if __name__ == "__main__":
    run(str(Path(sys.argv[1]).resolve()))
