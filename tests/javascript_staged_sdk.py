"""Node staged transaction SDK: real HTTP/TLS owner isolation and exact replay."""
from contextlib import contextmanager
from http.client import HTTPConnection, HTTPSConnection
import json
import os
from pathlib import Path
from secrets import token_urlsafe, token_hex
import ssl
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

from http_tls import credentials, entry, generate_certificate
from sdk_https import synthetic_peer, wrong_hostname_certificate

ROOT = Path(__file__).resolve().parents[1]


def check(binary):
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.server import Endpoint, Handler
    from triplebit_http.transport_tls import local_tls_context

    binary = Path(binary).resolve()
    with TemporaryDirectory(prefix="tb-node-staged-sdk-") as temp:
        root = Path(temp)
        owner, other, reader = (token_urlsafe(32) for _ in range(3))
        config = root / "auth.json"
        credentials(config, [entry("write", owner, "owner-a"), entry("write", other, "owner-b"),
                             entry("read", reader, "reader")])
        cert, key = generate_certificate(root, "local")
        wrong_cert, wrong_key = wrong_hostname_certificate(root)
        policy = AuthPolicy.load(config)
        with synthetic_peer() as (trap_port, trap_visits):
            trap = f"http://127.0.0.1:{trap_port}"
            env = {**os.environ, **{name: trap for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY",
                                                            "http_proxy", "https_proxy", "all_proxy")},
                   "NO_PROXY": "", "no_proxy": "", "NODE_USE_ENV_PROXY": "1",
                   "NODE_TLS_REJECT_UNAUTHORIZED": "0", "TB_SYNTHETIC_OWNER": owner,
                   "TB_SYNTHETIC_OTHER": other, "TB_SYNTHETIC_READ": reader}
            env.pop("NODE_EXTRA_CA_CERTS", None)

            def node(mode, port=0, ca="-", version="1-2", request_id="1" * 32):
                subprocess.run(["node", ROOT / "tests/javascript_staged_sdk.mjs", mode,
                                str(port), str(ca), version, request_id], env=env, check=True, timeout=25)

            node("wire")
            with synthetic_peer(wrong_cert, wrong_key) as (port, visits):
                node("unknown", port, wrong_cert)
                assert not visits, "wrong IP SAN was accepted before any HTTP dispatch"

            def run(tls):
                database = root / ("tls-dataset" if tls else "http-dataset")

                def cli(*args):
                    return subprocess.check_output([binary, *args], timeout=20)

                cli("dataset-create", database)

                def usage():
                    return json.loads(cli("dataset-write-receipts", database))

                class CountingEndpoint(Endpoint):
                    calls = 0

                    def execute(self, update, body, output, query_id=None, **kwargs):
                        if kwargs.get("receipt_opcode") == b"T":
                            self.calls += 1
                        return super().execute(update, body, output, query_id, **kwargs)

                @contextmanager
                def serve():
                    context = local_tls_context(cert, key, authenticated=True) if tls else None
                    with CountingEndpoint(binary, database, dataset=True, updates=True,
                                          dataset_coordinate_writes=True, dataset_write_receipts=True,
                                          dataset_staged_transactions=True, auth_policy=policy,
                                          tls_context=context, workers=2, queue_size=2) as service:
                        thread = Thread(target=service.serve_forever, kwargs={"poll_interval": 0.02})
                        thread.start()
                        try:
                            yield service
                        finally:
                            service.shutdown()
                            thread.join(timeout=5)
                            assert not thread.is_alive()

                def raw(port, method, path, credential, *, token=None, body=None):
                    conn = (HTTPSConnection("127.0.0.1", port, timeout=5,
                                            context=ssl.create_default_context(cafile=str(cert))) if tls
                            else HTTPConnection("127.0.0.1", port, timeout=5))
                    headers = {"Authorization": "Bearer " + credential, "Accept": "application/json"}
                    if token is not None:
                        headers["X-TripleBit-Transaction-Token"] = token
                    if body is not None:
                        headers["Content-Type"] = "application/json"
                    try:
                        conn.request(method, path, body=body, headers=headers)
                        response = conn.getresponse()
                        return response.status, response.read()
                    finally:
                        conn.close()

                original = usage()["version"]
                request_id = token_hex(16)
                item = "/v1/transactions/" + request_id
                head = database / "HEAD"
                initial_head = head.read_bytes()
                ca = cert if tls else "-"
                with serve() as service:
                    port = service.server_port
                    if tls:
                        node("unknown", port, "-", original, request_id)
                        assert service.calls == 0 and head.read_bytes() == initial_head
                    # Independently prove opaque session tokens are owner-bound,
                    # without extracting private token state from the Node handle.
                    raw_id = token_hex(16)
                    raw_path = "/v1/transactions/" + raw_id
                    body = json.dumps({"request_id": raw_id, "expected_version": original}).encode()
                    a_status, a_data = raw(port, "POST", "/v1/transactions", owner, body=body)
                    b_status, b_data = raw(port, "POST", "/v1/transactions", other, body=body)
                    assert a_status == b_status == 201
                    a, b = json.loads(a_data)["token"], json.loads(b_data)["token"]
                    assert a != b
                    assert raw(port, "GET", raw_path, owner, token=b)[0] == 404
                    assert raw(port, "GET", raw_path, other, token=a)[0] == 404
                    assert raw(port, "DELETE", raw_path, owner, token=a)[0] == 204
                    assert raw(port, "DELETE", raw_path, other, token=b)[0] == 204
                    assert service.calls == 0
                    previous_reply = Handler.reply
                    seen = {"append": 0, "commit": 0}
                    def drop_first(handler, status, *args, **kwargs):
                        action = ("append" if handler.path == item + "/operations" and status == 200 else
                                  "commit" if handler.path == item + "/commit" and status == 204 else None)
                        if action:
                            seen[action] += 1
                            if seen[action] == 1:
                                handler.close_connection = True
                                return
                        return previous_reply(handler, status, *args, **kwargs)
                    with patch.object(Handler, "reply", drop_first):
                        node("phase1", port, ca, original, request_id)
                    # One automatic attempt only for lost append; explicit
                    # repeat + second fragment make three accepted append calls.
                    assert seen == {"append": 3, "commit": 1} and service.calls == 1
                    assert usage()["used"] == 1
                    committed = head.read_bytes()
                    assert committed != initial_head
                with serve() as service:
                    node("recover", service.server_port, ca, original, request_id)
                    assert service.calls == 4, service.calls
                    assert head.read_bytes() == committed and usage()["used"] == 1
                data = cli("dataset-export", database, "nquads")
                assert set(data.splitlines()) == {
                    b'<urn:node-staged-a> <urn:p> "staged" .',
                    b'<urn:node-staged-b> <urn:p> "staged" <urn:node-staged-g> .',
                }
                cli("dataset-verify", database)
                print(f"Node staged {'verified HTTPS' if tls else 'HTTP'} actual lost append/commit ACK, "
                      "owner/token isolation and exact post-restart replay: PASS")
            run(False)
            if sys.platform.startswith("linux"):
                run(True)
            assert not trap_visits, "staged client used a proxy"


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "python"))
    check(sys.argv[1])
