"""Node guarded record submission against the selected installed service."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit
from unittest.mock import patch

from http_service import serving
from javascript_graph_creation import local_trap

ROOT = Path(__file__).resolve().parents[1]


def check_guarded_writer(binary):
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.server import Handler
    with local_trap() as (trap, visits), tempfile.TemporaryDirectory(prefix="triplebit-node-guarded-") as tmp:
        root = Path(tmp)
        db = root / "dataset"
        subprocess.run([binary, "dataset-create", db], check=True)
        subprocess.run([binary, "dataset-update", db, "-"], input=b"""INSERT DATA {
          <urn:focus> <urn:p> <urn:old> .
          GRAPH <urn:rules> { <urn:r> <http://www.w3.org/ns/shacl#targetNode> <urn:focus> ;
            <http://www.w3.org/ns/shacl#path> <urn:p> ; <http://www.w3.org/ns/shacl#minCount> 1 }
        }""", check=True)
        tokens = {role: secrets.token_urlsafe(32) for role in ("read", "write")}
        config = root / "auth.json"
        config.write_text(json.dumps({"version": 1, "tokens": [
            {"role": role, "sha256": hashlib.sha256(token.encode()).hexdigest()} for role, token in tokens.items()]}))
        config.chmod(0o600)
        env = dict(os.environ, NODE_USE_ENV_PROXY="1", HTTP_PROXY=trap, HTTPS_PROXY=trap,
                   http_proxy=trap, https_proxy=trap, ALL_PROXY=trap, all_proxy=trap, NO_PROXY="", no_proxy="",
                   TB_SYNTHETIC_WRITE=tokens["write"], TB_SYNTHETIC_READ=tokens["read"])
        def node(mode, url, version="1-2"):
            subprocess.run(["node", ROOT / "tests/javascript_guarded_writer.mjs", mode,
                            str(urlsplit(url).port), version], env=env, check=True, timeout=60)
        def usage():
            return json.loads(subprocess.check_output([binary, "dataset-write-receipts", db], timeout=15))
        node("wire", trap)
        if not sys.platform.startswith("linux"):
            assert not visits
            return
        options = dict(dataset=True, dataset_coordinate_writes=True, dataset_write_receipts=True,
                       dataset_guarded_write_address_space_mib=128, auth_policy=AuthPolicy.load(config))
        with serving(binary, db, True, **options, timeout_ms=5000) as url:
            node("live", url, usage()["version"])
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
                node("lost", url, before["version"])
            assert replies == [200]
            committed = usage()
            assert committed["used"] == 2 and committed["version"] != before["version"]
        with serving(binary, db, True, **options, timeout_ms=5000) as url:
            node("recover", url, before["version"])
            assert usage() == committed
        with serving(binary, db, True, **options, recorded_min_free_bytes=2**63-1, timeout_ms=5000) as url:
            node("reserve", url, committed["version"])
            node("recover", url, before["version"])
        assert usage() == committed
        with serving(binary, db, True, **options, timeout_ms=550) as url:
            with (db / "READERS").open("rb") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                node("timeout", url, committed["version"])
        assert usage() == committed
        data = subprocess.check_output([binary, "dataset-export", db, "nquads"], timeout=15).decode()
        assert data.count("<urn:focus> <urn:p> <urn:lost> .") == 1 and data.count("<urn:focus> <urn:p> <urn:new> .") == 1
        assert not visits
        print("Node guarded writer: exact durable receipt, staged rejection, real lost response and deadline, no proxy requests")
