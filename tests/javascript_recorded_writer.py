"""Exercise Node's recorded writer with real durable commits and a lost HTTP reply."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import tempfile
from urllib.parse import urlsplit
from unittest.mock import patch

from http_service import serving
from javascript_graph_creation import local_trap

ROOT = Path(__file__).resolve().parents[1]


def check_recorded_writer(binary):
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.server import Handler

    with local_trap() as (trap, visits), tempfile.TemporaryDirectory(prefix="triplebit-node-recorded-") as tmp:
        root = Path(tmp)
        db = root / "dataset"
        subprocess.run([binary, "dataset-create", db], check=True, timeout=15)
        tokens = {role: secrets.token_urlsafe(32) for role in ("read", "write")}
        config = root / "auth.json"
        config.write_text(json.dumps({"version": 1, "tokens": [
            {"role": role, "sha256": hashlib.sha256(token.encode()).hexdigest()} for role, token in tokens.items()]}))
        config.chmod(0o600)
        env = dict(os.environ, NODE_USE_ENV_PROXY="1", HTTP_PROXY=trap, HTTPS_PROXY=trap,
                   http_proxy=trap, https_proxy=trap, ALL_PROXY=trap, all_proxy=trap, NO_PROXY="", no_proxy="",
                   TB_SYNTHETIC_WRITE=tokens["write"], TB_SYNTHETIC_READ=tokens["read"])

        def node(mode, url, version=""):
            subprocess.run(["node", ROOT / "tests/javascript_recorded_writer.mjs", mode,
                            str(urlsplit(url).port), version], env=env, check=True, timeout=60)

        def usage():
            return json.loads(subprocess.check_output([binary, "dataset-write-receipts", db], timeout=15))

        node("wire", trap)
        options = dict(dataset=True, dataset_coordinate_writes=True, dataset_write_receipts=True,
                       dataset_bounded_data_writes=True, auth_policy=AuthPolicy.load(config), timeout_ms=5000)
        with serving(binary, db, True, **options) as url:
            node("live", url)
            before = usage()
            assert before["used"] == 2
            replies = []
            original = Handler.reply

            def drop_reply(handler, status, media, length, **kwargs):
                # Real native commit has completed before the successful
                # acknowledgment is suppressed. Do not simulate a receipt.
                if status == 204 and handler.headers.get("X-TripleBit-Write-ID") == "c" * 32:
                    replies.append(status)
                    handler.close_connection = True
                    try:
                        handler.connection.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass
                    return
                return original(handler, status, media, length, **kwargs)

            with patch.object(Handler, "reply", drop_reply):
                node("lost", url, before["version"])
            assert replies == [204], replies
            committed = usage()
            assert committed["used"] == 3 and committed["version"] != before["version"]
        # New server, same durable catalog. Caller resolves the stored
        # receipt and explicitly replays the original fenced request once.
        with serving(binary, db, True, **options) as url:
            node("recover", url, before["version"])
            assert usage() == committed
        before = usage()
        high = 2**63 - 1
        info = os.statvfs(db)
        assert info.f_bavail * info.f_frsize < high
        with serving(binary, db, True, **options, recorded_min_free_bytes=high) as url:
            node("reserve", url, before["version"])
            assert usage() == before
        with serving(binary, db, True, **options, recorded_min_free_bytes=1) as url:
            node("resume", url, before["version"])
            assert usage()["used"] == before["used"] + 1
        data = subprocess.check_output([binary, "dataset-export", db, "nquads"], timeout=15)
        assert sorted(data.decode().splitlines()) == sorted([
            '<urn:node:recorded> <urn:p> "Ω" .',
            '<urn:node:fenced> <urn:p> <urn:o> .',
            '<urn:node:lost> <urn:p> <urn:o> .',
            '<urn:node:reserve> <urn:p> <urn:o> .',
        ]), data
        assert not visits, visits
        print("Node recorded writer: real commit, mismatch/stale/authorization rejection, lost acknowledgment recovered, exact RDF and receipts; no proxy requests")
