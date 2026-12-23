"""Actual rotated receipts for the Java and Node operator SDKs."""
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

def exercise_receipt_segment_status(binary,run_fixture):
    with tempfile.TemporaryDirectory(prefix="tb-receipt-segment-sdk-") as tmp:
        root=Path(tmp);db,backup,candidate=(root/n for n in ("db","backup","candidate"))
        def cli(*args):return subprocess.check_output([binary,*map(str,args)],timeout=30)
        def obj(*args):return json.loads(cli(*args))
        tokens={role:secrets.token_urlsafe(32) for role in ("operator","read","write","receipt_monitor")}
        auth=root/"auth.json"
        auth.write_text(json.dumps({"version":2,"tokens":[
            {"role":r,"principal_id":r,"sha256":hashlib.sha256(t.encode()).hexdigest()} for r,t in tokens.items()]}))
        auth.chmod(0o600)
        opts=dict(dataset=True,auth_policy=AuthPolicy.load(auth))
        cli("dataset-create",db)
        cli("dataset-write-receipt-policy",db,"--require-fenced","--expect-version",obj("dataset-write-receipts",db)["version"])
        with serving(binary,db,True,**opts,dataset_coordinate_writes=True,dataset_write_receipts=True) as url:
            w=Client(url,token=tokens["write"])
            for n in (1,2):
                w.update_recorded_at(f"INSERT DATA {{ <urn:segment:{n}> <urn:p> <urn:o> }}",
                    request_id=f"{n:032x}",expected_version=w.write_receipt_usage().version)
        stale=obj("dataset-write-receipts",db)["version"]
        cli("dataset-backup",db,backup,"--expect-version",stale)
        aid=obj("dataset-backup-verify",backup,"--with-archive-id")["archive_id"]
        args=[db,backup,candidate,"--expect-version",stale,"--expect-archive-id",aid]
        segment=obj("dataset-write-receipt-segment-stage",*args)["segment_id"]
        obj("dataset-write-receipt-rotate",*args,"--expect-segment-id",segment)
        with serving(binary,db,True,**opts,dataset_coordinate_writes=True,dataset_write_receipts=True) as url:
            w=Client(url,token=tokens["write"])
            w.update_recorded_at("INSERT DATA { <urn:segment:3> <urn:p> <urn:o> }",request_id=f"{3:032x}",
                                 expected_version=w.write_receipt_usage().version)
            pin=w.write_receipt_usage().version
        before={p.name:p.read_bytes() for p in db.iterdir() if p.is_file()}
        with serving(binary,db,False,**opts) as url:
            run_fixture(url,pin,stale,segment,"disabled",tokens)
        if sys.platform.startswith("linux"):
            with serving(binary,db,False,**opts,dataset_verify_address_space_mib=256) as url:
                run_fixture(url,pin,stale,segment,"healthy",tokens)
                leaf=next(db.glob("cold-receipt-leaf-*"));saved=leaf.read_bytes()
                leaf.write_bytes(b"corrupt")
                try:run_fixture(url,pin,stale,segment,"damaged",tokens)
                finally:leaf.write_bytes(saved)
                run_fixture(url,pin,stale,segment,"healthy",tokens)
        assert {p.name:p.read_bytes() for p in db.iterdir() if p.is_file()}==before
        print("Receipt segment status SDK preserved all data files.")
