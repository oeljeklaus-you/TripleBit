"""Actual Node operator listing and cancellation of queued/running reads."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from urllib.parse import urlsplit
from unittest.mock import patch

from http_service import serving, expect_error

ROOT = Path(__file__).resolve().parents[1]


def check_query_control(binary):
    from triplebit_http import Client
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.server import CancellableRead

    with tempfile.TemporaryDirectory(prefix="triplebit-node-control-") as tmp:
        root = Path(tmp)
        db = root / "queries.tb"
        rows = "".join(f"<s{i}> <p> <o> .\n" for i in range(2000))
        subprocess.run([binary, "build", "-", db], input=rows.encode(), check=True)
        original = db.read_bytes()
        tokens = {role: secrets.token_urlsafe(32) for role in ("read", "operator")}
        auth = root / "auth.json"
        auth.write_text(json.dumps({"version": 1, "tokens": [
            {"role": role, "sha256": hashlib.sha256(token.encode()).hexdigest()} for role, token in tokens.items()]}))
        auth.chmod(0o600)
        attached = Event()
        original_attach = CancellableRead.attach

        def observe(control, child):
            original_attach(control, child)
            attached.set()

        with patch.object(CancellableRead, "attach", observe):
            with serving(binary, db, False, workers=1, queue_size=1, auth_policy=AuthPolicy.load(auth)) as url:
                reader = Client(url, token=tokens["read"])
                operator = Client(url, token=tokens["operator"])
                slow = "SELECT (COUNT(*) AS ?n) { ?s <p> ?x . ?t <p> ?y . ?u <p> ?z }"
                with ThreadPoolExecutor(max_workers=2) as calls:
                    running = calls.submit(reader.query, slow, query_id="long")
                    assert attached.wait(5)
                    pending = calls.submit(reader.query, "ASK {}", query_id="pending")
                    deadline = time.monotonic() + 5
                    while len(operator.list_queries()) != 2:
                        assert time.monotonic() < deadline
                        time.sleep(.01)
                    env = {**os.environ, "TB_SYNTHETIC_OPERATOR": tokens["operator"],
                           "TB_SYNTHETIC_READ": tokens["read"]}
                    subprocess.run(["node", ROOT / "tests/javascript_query_control.mjs",
                                    str(urlsplit(url).port)], env=env, check=True, timeout=30)
                    for future in (running, pending):
                        expect_error(lambda: future.result(timeout=5), 409, "query_cancelled")
                assert not operator.list_queries()
                assert reader.query("ASK {}")
        assert db.read_bytes() == original

        managed = root / "managed"
        subprocess.run([binary, "dataset-create", managed], check=True)
        subprocess.run([binary, "dataset-update", managed, "-"], input=b"INSERT DATA { GRAPH <urn:scope> { <urn:only> <urn:p> <urn:o> } }", check=True)
        head_before = (managed / "HEAD").read_bytes()
        with serving(binary, db, False, workers=1, queue_size=1, timeout_ms=15000) as url:
            with serving(binary, managed, False, dataset=True) as scoped:
                subprocess.run(["node", ROOT / "tests/javascript_identified_read.mjs",
                                str(urlsplit(url).port), str(urlsplit(scoped).port)], check=True, timeout=30)
        assert db.read_bytes() == original
        assert (managed / "HEAD").read_bytes() == head_before
