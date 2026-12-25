"""Actual authenticated graph catalog and version-pinned N-Triples read on native service."""
from hashlib import sha256
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit

from http_service import serving
from javascript_graph_creation import local_trap

ROOT=Path(__file__).resolve().parents[1]


def check_authenticated_catalog(binary):
    from triplebit_http import Client
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.auth_audit import AuthorizationAudit

    binary=Path(binary).resolve()
    with tempfile.TemporaryDirectory(prefix="triplebit-node-auth-catalog-") as scratch, local_trap() as (trap,visits):
        work=Path(scratch)
        token, invalid=secrets.token_urlsafe(32),secrets.token_urlsafe(32)
        env=dict(os.environ,NODE_USE_ENV_PROXY="1",HTTP_PROXY=trap,HTTPS_PROXY=trap,http_proxy=trap,
                 https_proxy=trap,ALL_PROXY=trap,all_proxy=trap,NO_PROXY="",no_proxy="",
                 TB_SYNTHETIC_READ=token,TB_SYNTHETIC_INVALID=invalid)
        def node(mode,url=trap,*args):
            return subprocess.check_output(["node",ROOT/"tests/javascript_authenticated_catalog.mjs",
                                            mode,str(urlsplit(url).port),str(urlsplit(trap).port),*args],
                                           env=env,timeout=45).decode("utf-8").strip()
        print(node("fake"))
        cfg=work/"auth.json"
        cfg.touch(mode=0o600)
        cfg.write_text(json.dumps({"version":2,"tokens":[{"role":"read","principal_id":"catalog-reader",
                     "sha256":sha256(token.encode()).hexdigest()}]}))
        policy=AuthPolicy.load(cfg)
        db=work/"managed"
        iri="https://example.invalid/café?q=a+b&keep=%2B#片"
        def cli(*args,data=None):
            return subprocess.check_output([binary,*args],input=data,timeout=20)
        cli("dataset-create",db)
        cli("dataset-update",db,"-",data=f'''CREATE GRAPH <urn:empty>; INSERT DATA {{
          <urn:default> <urn:label> "secret-default" .
          GRAPH <urn:a> {{ <urn:a> <urn:label> "secret-other" }}
          GRAPH <{iri}> {{ <urn:e> <urn:label> "encoded 轴Ω" }}
        }}'''.encode())
        head=(db/"HEAD").read_bytes()
        original=cli("dataset-export",db,"nquads")
        journal=work/"audit.jsonl"
        with AuthorizationAudit(journal,version=2) as audit:
            for disk in (False,True):
                with serving(binary,db,True,dataset=True,dataset_disk_reads=disk,auth_policy=policy,
                             auth_audit=audit) as url:
                    actual=json.loads(node("live",url))
                    oracle=Client(url,token=token)
                    expected=oracle.list_graphs()
                    assert actual["version"]==expected.version
                    assert actual["graphs"]==list(expected.graphs)
                    for key,graph in [("default",None),("encoded",iri),("empty","urn:empty")]:
                        assert actual[key]==oracle.get_graph(graph,version=expected.version)
                assert (db/"HEAD").read_bytes()==head
                assert cli("dataset-export",db,"nquads")==original
            old=actual["version"]
            # A genuine committed change creates a different catalog, not an
            # artificial stale-error response. The next stage is read-only.
            cli("dataset-update",db,"-",data=f'''CREATE GRAPH <urn:new>; DELETE DATA {{
                 GRAPH <{iri}> {{ <urn:e> <urn:label> "encoded 轴Ω" }}
               }}; INSERT DATA {{ GRAPH <{iri}> {{ <urn:e> <urn:label> "new value" }} }}'''.encode())
            changed=(db/"HEAD").read_bytes()
            changed_data=cli("dataset-export",db,"nquads")
            assert changed!=head and changed_data!=original
            for disk in (False,True):
                with serving(binary,db,False,dataset=True,dataset_disk_reads=disk,auth_policy=policy,
                             auth_audit=audit) as url:
                    print(node("stale",url,old))
                assert (db/"HEAD").read_bytes()==changed
                assert cli("dataset-export",db,"nquads")==changed_data
        log=journal.read_text()
        assert all(item not in log for item in (token,invalid,iri,"secret-default","secret-other"))
        assert not visits,visits
        print("Node authenticated catalog: exact Python/native eager/disk page order, pinned/default/empty graph, stale refusal and no proxy/audit leak")


if __name__=="__main__":
    sys.path.insert(0,str(ROOT/"python"))
    check_authenticated_catalog(Path(sys.argv[1]))
