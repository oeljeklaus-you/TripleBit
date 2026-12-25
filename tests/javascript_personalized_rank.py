"""Actual native Node/Python personalized rank parity and isolated refusal cases."""
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit
from http_service import serving

ROOT = Path(__file__).resolve().parents[1]


def check(binary):
    from triplebit_http import Client
    from triplebit_http.auth import AuthPolicy, Credential
    from triplebit_http.auth_audit import AuthorizationAudit

    binary = Path(binary).resolve()
    tokens = {role: secrets.token_urlsafe(32) for role in ("read", "write", "operator", "receipt_monitor", "invalid", "scoped")}
    env = dict(os.environ, **{"TB_RANK_"+r.upper(): token for r,token in tokens.items()})

    def node(mode, url="http://127.0.0.1:1", version=""):
        return subprocess.check_output(["node",ROOT/"tests/javascript_personalized_rank.mjs",mode,
                                        str(urlsplit(url).port),version],env=env,timeout=25).decode().strip()

    def cli(*args, data=None):
        return subprocess.check_output([binary,*args],input=data,timeout=25)

    def credential(role, name=None, graph=None):
        name=name or role
        return hashlib.sha256(tokens[name].encode()).digest(),Credential(role,name,graph)

    def sdk_dict(report):
        def camel(key):
            first,*rest=key.split("_")
            return first+"".join(word.title() for word in rest)
        return {camel(k):v for k,v in asdict(report).items()}

    print(node("fake"))
    with tempfile.TemporaryDirectory(prefix="tb-node-rank-") as directory:
        db=Path(directory)/"data"
        cli("dataset-create",db)
        cli("dataset-update",db,"-",data=b"""INSERT DATA {
          <urn:A> <urn:p> <urn:B> . <urn:A> <urn:q> <urn:B> .
          <urn:A> <urn:p> <urn:C> . <urn:A> <urn:p> <urn:A> .
          <urn:A> <urn:p> "leaf" . <urn:A> <urn:skip> <urn:X> .
          <urn:B> <urn:p> <urn:C> .
          GRAPH <urn:named> { <urn:A> <urn:p> <urn:N> . }
        }""")
        broad=AuthPolicy(2,tuple(credential(role) for role in ("read","write","operator","receipt_monitor")))
        opts=dict(dataset=True,dataset_disk_reads=True,auth_policy=broad)
        rank_opts=dict(predicates=["urn:q","urn:p"],max_hops=1,iterations=1)
        def digest():
            return {str(p.relative_to(db)):hashlib.sha256(p.read_bytes()).hexdigest() for p in db.rglob("*") if p.is_file()}
        before=digest()
        with serving(binary,db,False,**opts) as url:
            node("disabled",url)
        with serving(binary,db,False,**opts,dataset_personalized_rank=True) as url:
            read=Client(url,token=tokens["read"])
            py=read.personalized_rank("urn:A",**rank_opts)
            named=read.personalized_rank("urn:A",graph="urn:named",version=py.version,**rank_opts)
            actual=json.loads(node("live",url,py.version))
            expected=json.loads(json.dumps({"actual":sdk_dict(py),"named":sdk_dict(named)}))
            assert actual==expected,(actual,expected)
        for profile,role in ((3,"read"),(4,"read"),(5,"write")):
            scoped=AuthPolicy(profile,(credential(role,"scoped","urn:named"),))
            with AuthorizationAudit(Path(directory)/f"scoped-{profile}.jsonl",version=2) as audit,serving(
                    binary,db,profile==5,dataset=True,auth_policy=scoped,auth_audit=audit) as url:
                node("scoped",url)
        assert digest()==before
        cli("dataset-update",db,"-",data=b"INSERT DATA { <urn:A> <urn:p> <urn:new> . }")
        with serving(binary,db,False,**opts,dataset_personalized_rank=True) as url:
            node("stale",url,py.version)
    print("Node personalized rank: full exact Python/native parity, version and role refusals, no mutation")


if __name__=="__main__":
    check(sys.argv[1])
