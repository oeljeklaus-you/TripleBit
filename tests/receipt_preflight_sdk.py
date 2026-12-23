"""Live receipt-only operator SDK fixture (uses three confirmed writes)."""
import hashlib
import json
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile

from http_service import serving
from triplebit_http import Client
from triplebit_http.auth import AuthPolicy


def exercise_receipt_preflight(binary, run_fixture):
    with tempfile.TemporaryDirectory(prefix="tb-receipt-preflight-sdk-") as temp:
        root = Path(temp)
        db = root / "db"
        subprocess.run([binary, "dataset-create", db], check=True)
        tokens = {role: secrets.token_urlsafe(32) for role in ("operator", "read", "write")}
        cfg = root / "auth.json"
        cfg.write_text(json.dumps({"version": 2, "tokens": [
            {"role": role, "principal_id": role, "sha256": hashlib.sha256(token.encode()).hexdigest()}
            for role, token in tokens.items()]}))
        cfg.chmod(0o600)
        opts = dict(dataset=True, auth_policy=AuthPolicy.load(cfg))
        stale = json.loads(subprocess.check_output([binary,"dataset-write-receipts",db]))["version"]
        with serving(binary, db, True, **opts, dataset_coordinate_writes=True, dataset_write_receipts=True) as url:
            writer = Client(url, token=tokens["write"])
            for i in range(3):
                writer.update_recorded(f"INSERT DATA {{ <urn:preflight:{i}> <urn:p> <urn:o> }}", request_id=f"{i+1:032x}")
            pin = writer.write_receipt_usage().version
        before = {p.name:p.read_bytes() for p in db.iterdir() if p.is_file()}
        with serving(binary, db, False, **opts) as url:
            run_fixture(url, pin, stale, "disabled", tokens)
        if sys.platform.startswith("linux"):
            with serving(binary, db, False, **opts, dataset_verify_address_space_mib=256) as url:
                run_fixture(url, pin, stale, "healthy", tokens)
        assert {p.name:p.read_bytes() for p in db.iterdir() if p.is_file()} == before
        print("Receipt preflight SDK preserved every data file.")
