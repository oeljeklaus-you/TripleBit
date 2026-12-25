"""Shared disposable service scenarios for Java and Node full integrity SDKs."""
import fcntl
import hashlib
import json
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile

from http_service import serving
from triplebit_http.auth import AuthPolicy


def exercise(binary, run_fixture):
    with tempfile.TemporaryDirectory(prefix="tb-verify-sdk-") as temp:
        root = Path(temp)
        db = root / "db"
        subprocess.run([binary, "dataset-create", db], check=True)
        version = lambda: json.loads(subprocess.check_output([binary, "dataset-list", db, "--json"]))["version"]
        stale = version()
        iri = "https://example.test/verify%2F+&x#北京"
        rows = 65536 if sys.platform.startswith("linux") else 4
        request = f"CREATE GRAPH <{iri}>; INSERT DATA {{ GRAPH <{iri}> {{ " + "".join(
            f"<urn:verify:s:{i}> <urn:verify:p> <urn:verify:o:{i}> .\n" for i in range(rows)
        ) + "} }"
        subprocess.run([binary, "dataset-update", db, "-"], input=request.encode(), check=True)
        subprocess.run([binary, "dataset-update", db, "-"],
                       input=f"INSERT DATA {{ GRAPH <{iri}> {{ <urn:wal> <urn:p> <urn:o> }} }}".encode(), check=True)
        pin = version()
        wal, = db.glob("*.txn")
        before = {p.name: p.read_bytes() for p in db.iterdir() if p.is_file()}
        tokens = {role: secrets.token_urlsafe(32) for role in ("operator", "read")}
        cfg = root / "auth.json"
        cfg.write_text(json.dumps({"version": 1, "tokens": [
            {"role": role, "sha256": hashlib.sha256(token.encode()).hexdigest()}
            for role, token in tokens.items()]}))
        cfg.chmod(0o600)
        opts = dict(dataset=True, auth_policy=AuthPolicy.load(cfg))
        def run(url, state):
            run_fixture(url, pin, stale, iri, state, tokens)
        with serving(binary, db, False, **opts) as url:
            run(url, "disabled")
        if sys.platform.startswith("linux"):
            with serving(binary, db, False, dataset_verify_address_space_mib=256, **opts) as url:
                run(url, "healthy")
                data = wal.read_bytes()
                wal.write_bytes(data[:-1] + bytes([data[-1] ^ 1]))
                try:
                    run(url, "damaged")
                finally:
                    wal.write_bytes(data)
                with (db / "READERS").open("rb") as lock:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    run(url, "cancel")
                run(url, "healthy")
            # The bounded live-WAL path now passes the previous 64 MiB
            # workload. Keep a genuine typed refusal as a distinct test:
            # one oversized lexical value falls back to the eager verifier.
            with serving(binary, db, False, dataset_verify_address_space_mib=64, **opts) as url:
                run(url, "healthy")
            from live_wal_verify import replace_batches
            original = wal.read_bytes()
            large = replace_batches(original, [(1, '<urn:large> <urn:p> "' + "x"*(12*1024*1024) + '" .\n')])
            try:
                wal.write_bytes(large)
                with serving(binary, db, False, dataset_verify_address_space_mib=32, **opts) as url:
                    run(url, "memory")
            finally:
                wal.write_bytes(original)
            with serving(binary, db, False, dataset_verify_address_space_mib=256, timeout_ms=100, **opts) as url:
                with (db / "READERS").open("rb") as lock:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    run(url, "timeout")
        assert {p.name: p.read_bytes() for p in db.iterdir() if p.is_file()} == before
        print("Operator verification SDK live scenarios preserve all data files.")
