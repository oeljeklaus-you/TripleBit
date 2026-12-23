"""Verify dedicated Node append through v5 auth and a real lost commit reply."""
from hashlib import sha256
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
from threading import Thread
from urllib.parse import urlsplit

from http_service import serving
from javascript_graph_creation import local_trap

ROOT = Path(__file__).resolve().parents[1]


def check_bound_append(binary):
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.auth_audit import AuthorizationAudit

    with tempfile.TemporaryDirectory(prefix="triplebit-node-append-") as scratch, local_trap() as (trap, visits):
        work = Path(scratch)
        db = work / "data"

        def cli(*args, data=None):
            return subprocess.check_output([binary, *args], input=data, timeout=25)

        cli("dataset-create", db)
        cli("dataset-update", db, "-", data=b"CREATE GRAPH <urn:append:a>; CREATE GRAPH <urn:append:b>")
        tokens = {k: secrets.token_urlsafe(32) for k in ("a", "b")}
        cfg = work / "credentials.json"
        cfg.write_text(json.dumps({"version": 5, "tokens": [
            {"role": "write", "principal_id": "node-append-" + k, "graph_iri": "urn:append:" + k,
             "sha256": sha256(v.encode()).hexdigest()} for k, v in tokens.items()]}))
        cfg.chmod(0o600)
        env = dict(os.environ, TB_SYNTHETIC_APPEND_A=tokens["a"], TB_SYNTHETIC_APPEND_B=tokens["b"],
                   NODE_USE_ENV_PROXY="1", HTTP_PROXY=trap, HTTPS_PROXY=trap,
                   http_proxy=trap, https_proxy=trap, ALL_PROXY=trap, all_proxy=trap, NO_PROXY="", no_proxy="")

        def node(mode, port, proxy_port):
            subprocess.run(["node", ROOT / "tests/javascript_bound_append.mjs", mode,
                            str(port), str(proxy_port)], env=env, check=True, timeout=60)

        node("fake", 0, urlsplit(trap).port)
        journal = work / "audit.jsonl"
        seen = []
        with AuthorizationAudit(journal, version=2) as audit, serving(
                binary, db, True, dataset=True, auth_policy=AuthPolicy.load(cfg),
                auth_audit=audit, timeout_ms=5000) as url:
            target = urlsplit(url)

            class LoseAck(BaseHTTPRequestHandler):
                def log_message(self, *_):
                    pass

                def do_POST(self):
                    body = self.rfile.read(int(self.headers["Content-Length"]))
                    seen.append((self.path, body, self.headers["Authorization"]))
                    conn = HTTPConnection(target.hostname, target.port, timeout=10)
                    try:
                        conn.request("POST", self.path, body=body, headers={
                            "Authorization": self.headers["Authorization"],
                            "Content-Type": self.headers["Content-Type"]})
                        response = conn.getresponse()
                        assert response.status == 200 and json.loads(response.read()) == {"inserted": 1}
                    finally:
                        conn.close()
                    self.close_connection = True

            with ThreadingHTTPServer(("127.0.0.1", 0), LoseAck) as proxy:
                thread = Thread(target=proxy.serve_forever, daemon=True)
                thread.start()
                try:
                    node("live", target.port, proxy.server_port)
                finally:
                    proxy.shutdown()
                    thread.join(timeout=5)
        assert seen == [("/v1/append-graph", b'<urn:s> <urn:p> "lost" .\n', "Bearer " + tokens["a"])]
        assert set(cli("dataset-export", db, "nquads").splitlines()) == {
            b'<urn:s> <urn:p> "a" <urn:append:a> .', b'<urn:s> <urn:p> "lost" <urn:append:a> .',
            b'<urn:s> <urn:p> "b" <urn:append:b> .'}
        log = journal.read_text()
        assert all(value not in log for value in (*tokens.values(), "urn:append:a", "urn:append:b", '"lost"'))
        assert not visits, visits
        print("Node bound append: exact persisted graph isolation, lost reply single POST, no audit leaks or proxy visits")


if __name__ == "__main__":
    check_bound_append(Path(sys.argv[1]).resolve())
