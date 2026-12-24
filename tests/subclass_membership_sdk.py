"""Exercise both installed SDKs on one disposable scoped membership catalog."""
import hashlib
import json
from pathlib import Path
import secrets
import subprocess
import tempfile
from http_service import serving
from triplebit_http.auth import AuthPolicy


def exercise_membership(binary, run_fixture):
    with tempfile.TemporaryDirectory(prefix="tb-membership-sdk-") as temp:
        root=Path(temp)
        db=root/"db"
        def cli(*args,data=None):
            return subprocess.check_output([binary,*args],input=data,timeout=20)
        cli("dataset-create",db)
        stale=json.loads(cli("dataset-list",db,"--json"))["version"]
        cli("dataset-update",db,"-",data=b"""CREATE GRAPH <urn:data>; CREATE GRAPH <urn:schema>;
            INSERT DATA { GRAPH <urn:data> { <urn:x> <http://www.w3.org/1999/02/22-rdf-syntax-ns#type> <urn:Leaf>; <urn:p> <urn:y> . <urn:z> <urn:q> <urn:z2> }
            GRAPH <urn:schema> { <urn:Leaf> <http://www.w3.org/2000/01/rdf-schema#subClassOf> <urn:Root> . <urn:p> <http://www.w3.org/2000/01/rdf-schema#domain> <urn:Leaf>; <http://www.w3.org/2000/01/rdf-schema#range> <urn:Root> . <urn:q> <http://www.w3.org/2000/01/rdf-schema#subPropertyOf> <urn:p> . <urn:Alias> <http://www.w3.org/2002/07/owl#equivalentClass> <urn:Leaf> . <urn:Root> <http://www.w3.org/2002/07/owl#equivalentClass> <urn:Top> } }""")
        pin=json.loads(cli("dataset-list",db,"--json"))["version"]
        tokens={role:secrets.token_urlsafe(32) for role in ("operator","read","write")}
        cfg=root/"auth.json"
        cfg.write_text(json.dumps({"version":2,"tokens":[{"role":role,"principal_id":role,
            "sha256":hashlib.sha256(token.encode()).hexdigest()} for role,token in tokens.items()]}))
        cfg.chmod(0o600)
        before={p.name:p.read_bytes() for p in db.iterdir() if p.is_file()}
        with serving(binary,db,False,dataset=True,auth_policy=AuthPolicy.load(cfg)) as url:
            run_fixture(url,pin,stale,tokens)
        assert {p.name:p.read_bytes() for p in db.iterdir() if p.is_file()}==before
        print("SDK subclass membership preserved catalog and all data files.")
