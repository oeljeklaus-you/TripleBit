"""Exercise operator active receipt pagination against disposable actual HTTP writes."""
import hashlib
import json
from pathlib import Path
import secrets
import subprocess
import tempfile
from http_service import serving
from triplebit_http import Client
from triplebit_http.auth import AuthPolicy

def exercise_active_receipts(binary, run_fixture):
    with tempfile.TemporaryDirectory(prefix="tb-active-receipts-sdk-") as temp:
        root=Path(temp); db=root/"db"
        subprocess.run([binary,"dataset-create",db],check=True)
        tokens={role:secrets.token_urlsafe(32) for role in ("operator","read","write","receipt_monitor")}
        cfg=root/"auth.json"
        cfg.write_text(json.dumps({"version":2,"tokens":[
            {"role":role,"principal_id":role,"sha256":hashlib.sha256(token.encode()).hexdigest()}
            for role,token in tokens.items()]}))
        cfg.chmod(0o600)
        opts=dict(dataset=True,auth_policy=AuthPolicy.load(cfg),dataset_disk_reads=True)
        stale=json.loads(subprocess.check_output([binary,"dataset-write-receipts",db]))["version"]
        with serving(binary,db,True,**opts,dataset_coordinate_writes=True,dataset_write_receipts=True) as url:
            writer=Client(url,token=tokens["write"])
            for n in (3,1,2):
                writer.update_recorded(f"INSERT DATA {{ <urn:active:{n}> <urn:p> <urn:o> }}",request_id=f"{n:032x}")
            version=writer.write_receipt_usage().version
            before={p.name:p.read_bytes() for p in db.iterdir() if p.is_file()}
            run_fixture(url,version,stale,"active",tokens)
            assert {p.name:p.read_bytes() for p in db.iterdir() if p.is_file()}==before
        with serving(binary,db,False,**opts) as url:
            run_fixture(url,version,stale,"disabled",tokens)
        print("Active receipt SDK preserved all data files.")
