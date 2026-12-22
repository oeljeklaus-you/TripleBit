"""Exercise the source-only Node writer on synthetic local HTTP and disk data."""
from contextlib import contextmanager
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.util import find_spec
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
from threading import Thread
from urllib.parse import urlsplit
from unittest.mock import patch
from uuid import UUID

from http_service import serving

ROOT = Path(__file__).resolve().parents[1]
PAYLOAD = '<urn:node-sdk:exact> <urn:p> "Ω" .\n'


@contextmanager
def local_trap():
    calls = []

    class Trap(BaseHTTPRequestHandler):
        def do_POST(self):
            calls.append("POST")
            self.send_error(502)

        def do_GET(self):
            calls.append("GET")
            self.send_error(502)

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Trap)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", calls
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


def check_graph_creation(binary):
    from triplebit_http import Client
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.auth_audit import AuthorizationAudit
    from triplebit_http.server import Handler

    binary = Path(binary).resolve()
    with local_trap() as (trap, visits), tempfile.TemporaryDirectory(prefix="triplebit-node-create-") as scratch:
        work = Path(scratch)
        db = work / "dataset"
        subprocess.run([binary, "dataset-create", db], check=True, timeout=20)
        seed = '<urn:default> <urn:p> "seed" .\n'
        subprocess.run([binary, "dataset-update", db, "-"],
                       input=b'INSERT DATA { <urn:default> <urn:p> "seed" . }',
                       check=True, timeout=20)
        tokens = {role: secrets.token_urlsafe(32) for role in ("read", "write")}
        env = dict(os.environ, NODE_USE_ENV_PROXY="1", HTTP_PROXY=trap, HTTPS_PROXY=trap,
                   http_proxy=trap, https_proxy=trap, ALL_PROXY=trap, all_proxy=trap, NO_PROXY="", no_proxy="")

        def node(mode, url, *args, token=None):
            child_env = dict(env)
            child_env.pop("TRIPLEBIT_TEST_GRAPH_TOKEN", None)
            if token is not None:
                child_env["TRIPLEBIT_TEST_GRAPH_TOKEN"] = token
            result = subprocess.run(["node", ROOT / "tests/javascript_graph_creation.mjs", mode,
                                     str(urlsplit(url).port), *args], env=child_env, check=True,
                                    capture_output=True, text=True, timeout=30)
            return result.stdout.strip()

        print(node("fake", trap, trap, token=tokens["write"]))
        head = db / "HEAD"
        with serving(binary, db, True, dataset=True, dataset_disk_reads=True) as url:
            known = json.loads(node("live", url, "rdf" if find_spec("rdflib") is not None else "base"))
            client = Client(url)
            assert set(client.list_graphs().graphs) == {None, *known}
            assert client.get_graph() == seed
            for iri, value in known.items():
                assert client.get_graph(iri) == value
            before = head.read_bytes()
            # A real native transaction detects a collision, not an SDK-side guess.
            existing = next(iter(known))
            with patch("triplebit_http.server.uuid4", return_value=UUID(existing[9:])):
                node("reject", url, "plain", "409", "graph_exists")
            assert head.read_bytes() == before

            # Drop the actual service's reply only after its native CREATE is
            # committed. The client sees a lost acknowledgment; any replay
            # would produce a second committed graph, which the catalog detects.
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
                print(node("lost", url))
            assert len(replied) == 1 and replied[0] not in known
            known[replied[0]] = PAYLOAD
            assert set(client.list_graphs().graphs) == {None, *known}
            assert client.get_graph(replied[0]) == PAYLOAD and client.get_graph() == seed
            version = client.list_graphs().version

        # Reopen, exact contents and registered empty graph all persist.
        before = head.read_bytes()
        with serving(binary, db, False, dataset=True, dataset_disk_reads=True) as url:
            node("reject", url, "plain", "403", "read_only")
            client = Client(url)
            assert set(client.list_graphs().graphs) == {None, *known}
            assert client.get_graph() == seed
            for iri, data in known.items():
                assert client.get_graph(iri) == data
        with serving(binary, db, False, dataset=True, dataset_disk_reads=True, fixed_catalog_version=version) as url:
            node("reject", url, "plain", "404", "not_found")
        assert head.read_bytes() == before

        config = work / "credentials.json"
        config.touch(mode=0o600)

        def policy(version, roles, iri=None):
            rows = []
            for role in roles:
                row = {"role": role, "sha256": sha256(tokens[role].encode("ascii")).hexdigest()}
                if version >= 2:
                    row["principal_id"] = "node-create-" + role
                if version >= 3:
                    row["graph_iri"] = iri
                rows.append(row)
            config.write_text(json.dumps({"version": version, "tokens": rows}), encoding="ascii")
            return AuthPolicy.load(config)

        with serving(binary, db, True, dataset=True, auth_policy=policy(1, ("read", "write"))) as url:
            node("reject", url, "plain", "401", "unauthenticated")
            node("reject", url, "auth", "403", "forbidden", token=tokens["read"])
            assert head.read_bytes() == before
            iri = node("auth-create", url, token=tokens["write"])
            assert iri not in known
            known[iri] = PAYLOAD
            assert Client(url, token=tokens["read"]).get_graph(iri) == PAYLOAD

        before = head.read_bytes()
        for profile in (3, 4, 5):
            role = "write" if profile == 5 else "read"
            with AuthorizationAudit(work / f"scoped-{profile}.jsonl", version=2) as audit:
                with serving(binary, db, profile == 5, dataset=True,
                             auth_policy=policy(profile, (role,), next(iter(known))), auth_audit=audit) as url:
                    node("reject", url, "auth", "403", "forbidden", token=tokens[role])
        assert head.read_bytes() == before
        assert not visits, visits
        print("Node graph creation: real named/empty/multi-media graphs, atomic collision, lost commit ack exactly one graph, auth/scoped denial, reopen; proxy/redirect trap zero requests")


if __name__ == "__main__":
    check_graph_creation(Path(sys.argv[1]))
