"""Shared Node/Java fixed-graph durable append: exact real lost acknowledgement replay."""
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

from javascript_graph_creation import local_trap

ROOT = Path(__file__).resolve().parents[1]


def check_recorded_bound_append(binary, *, java_command=None):
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.auth_audit import AuthorizationAudit
    from triplebit_http.server import Endpoint

    with tempfile.TemporaryDirectory(prefix="triplebit-node-recorded-append-") as scratch, local_trap() as (trap, visits):
        tokens = {k: secrets.token_urlsafe(32) for k in ("a", "b")}
        env = dict(os.environ, TB_SYNTHETIC_APPEND_A=tokens["a"], TB_SYNTHETIC_APPEND_B=tokens["b"],
                   NODE_USE_ENV_PROXY="1", HTTP_PROXY=trap, HTTPS_PROXY=trap,
                   http_proxy=trap, https_proxy=trap, ALL_PROXY=trap, all_proxy=trap, NO_PROXY="", no_proxy="")

        def node(*args):
            command = ["node", ROOT / "tests/javascript_recorded_bound_append.mjs", *map(str, args)]
            return subprocess.check_output(command, env=env, timeout=45).decode("utf-8").strip()

        if java_command is None:
            print(node("fake", 0, urlsplit(trap).port))
        if not sys.platform.startswith("linux"):
            assert not visits, visits
            return

        work = Path(scratch)
        db = work / "data"

        def cli(*args, data=None):
            return subprocess.check_output([binary, *args], input=data, timeout=25)

        def version():
            return json.loads(cli("dataset-list", db, "--json"))["version"]

        cli("dataset-create", db)
        cli("dataset-update", db, "-", data=b"CREATE GRAPH <urn:a>; CREATE GRAPH <urn:b>")
        initial = version()
        cfg = work / "credentials.json"
        cfg.touch(mode=0o600)
        cfg.write_text(json.dumps({"version": 5, "tokens": [
            {"role": "write", "principal_id": "node-recorded-" + k, "graph_iri": "urn:" + k,
             "sha256": sha256(v.encode()).hexdigest()} for k, v in tokens.items()]}))
        journal = work / "audit.jsonl"
        seen = []
        forwarded = []
        with AuthorizationAudit(journal, version=2) as audit, Endpoint(
                binary, db, dataset=True, updates=True, auth_policy=AuthPolicy.load(cfg), auth_audit=audit,
                memory_mib=1, dataset_recorded_append_address_space_mib=128) as service:
            thread = Thread(target=service.serve_forever, kwargs={"poll_interval": 0.02})
            thread.start()

            class LoseAck(BaseHTTPRequestHandler):
                def log_message(self, *_):
                    pass

                def do_POST(self):
                    body = self.rfile.read(int(self.headers["Content-Length"]))
                    headers = {k: self.headers[k] for k in (
                        "Authorization", "Content-Type", "X-TripleBit-Write-ID", "X-TripleBit-Write-Expect-Version")}
                    seen.append((self.path, body, headers))
                    conn = HTTPConnection("127.0.0.1", service.server_port, timeout=10)
                    try:
                        conn.request("POST", self.path, body=body, headers=headers)
                        response = conn.getresponse()
                        receipt = json.loads(response.read())
                        assert response.status == 200 and receipt["inserted"] == 1
                        forwarded.append((receipt, (db / "HEAD").read_bytes()))
                    finally:
                        conn.close()
                    self.close_connection = True

            try:
                with ThreadingHTTPServer(("127.0.0.1", 0), LoseAck) as proxy:
                    proxy_thread = Thread(target=proxy.serve_forever, daemon=True)
                    proxy_thread.start()
                    try:
                        if java_command is None:
                            answer = json.loads(node("live", service.server_port, proxy.server_port, initial))
                        else:
                            answer = json.loads(subprocess.check_output(
                                [*java_command, f"http://127.0.0.1:{service.server_port}",
                                 f"http://127.0.0.1:{proxy.server_port}", initial], env=env, timeout=90))
                    finally:
                        proxy.shutdown()
                        proxy_thread.join(timeout=5)
            finally:
                service.shutdown()
                thread.join(timeout=5)
        assert len(seen) == len(forwarded) == 1
        path, body, headers = seen[0]
        committed, head = forwarded[0]
        assert path == "/v1/recorded-append-graph" and body == b'<urn:x> <urn:p> "lost" .\n'
        assert headers == {"Authorization": "Bearer " + tokens["a"], "Content-Type": "application/n-triples",
                           "X-TripleBit-Write-ID": "b" * 32,
                           "X-TripleBit-Write-Expect-Version": committed["previous_version"]}
        assert answer["version"] == version() == committed["committed_version"]
        assert (db / "HEAD").read_bytes() == head, "exact retries must not republish"
        assert set(cli("dataset-export", db, "nquads").splitlines()) == {
            '<urn:a> <urn:p> "Ω" <urn:a> .'.encode(), b'<urn:x> <urn:p> "lost" <urn:a> .'}
        log = journal.read_text()
        assert all(value not in log for value in (*tokens.values(), "urn:a", "urn:b", '"lost"'))
        assert not visits, visits
        label = "Node" if java_command is None else "Java"
        print(f"{label} recorded bound append: exact lost-ack replay, no second publication, graph isolation and no proxy or audit leaks")


if __name__ == "__main__":
    check_recorded_bound_append(Path(sys.argv[1]).resolve())
