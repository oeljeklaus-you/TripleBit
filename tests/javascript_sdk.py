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
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1]


def fixture_handler(kind, visits, destination):
    class Fixture(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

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
        assert visits == dict.fromkeys(cases[1:], 1) | {"proxy": 0, "redirect": 3}, visits
        print("Node.js SDK did not send to the local forwarding/redirect destination")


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
    check(Path(sys.argv[1]).resolve(), (Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else ROOT / "python"))
