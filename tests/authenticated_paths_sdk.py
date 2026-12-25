"""Exercise broad authenticated traversal across Python, Node and packaged Java against real native HTTP."""
from dataclasses import asdict
from hashlib import sha256
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
from unittest.mock import patch
from urllib.parse import urlsplit

from http_service import expect_error, serving
from javascript_graph_creation import local_trap

ROOT=Path(__file__).resolve().parents[1]


def check_authenticated_paths(binary, *, node=False, java_command=None):
    from triplebit_http import Client
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.auth_audit import AuthorizationAudit

    binary=Path(binary).resolve()
    with tempfile.TemporaryDirectory(prefix="triplebit-auth-paths-") as temp, local_trap() as (trap,visits):
        work=Path(temp)
        tokens={role:secrets.token_urlsafe(32) for role in ("read","invalid","scoped")}
        env=dict(os.environ,NODE_USE_ENV_PROXY="1",HTTP_PROXY=trap,HTTPS_PROXY=trap,
                 http_proxy=trap,https_proxy=trap,ALL_PROXY=trap,all_proxy=trap,NO_PROXY="",no_proxy="",
                 **{"TB_SYNTHETIC_"+role.upper():token for role,token in tokens.items()})
        iri="https://example.invalid/café?q=a+b&keep=%2B#片"
        def cli(*args,data=None):
            return subprocess.check_output([binary,*args],input=data,timeout=30)
        def policy(version,role):
            cfg=work/f"auth-{version}.json"
            cfg.touch(mode=0o600)
            row={"role":"read","sha256":sha256(tokens[role].encode()).hexdigest()}
            if version>=2:row["principal_id"]="path-"+role
            if version==4:row["graph_iri"]=iri
            cfg.write_text(json.dumps({"version":version,"tokens":[row]}))
            return AuthPolicy.load(cfg)
        def invoke(mode,url,version,blank):
            if node:
                output=subprocess.check_output(["node",ROOT/"tests/javascript_authenticated_paths.mjs",mode,url,
                                                iri,version,blank,str(urlsplit(trap).port)],env=env,timeout=45,
                                               text=True).strip()
                if mode=="live":
                    return_value=json.loads(output)
                elif output:
                    print(output)
            if java_command:
                # JVM default proxies are deliberately poisoned. SDK loopback
                # transport must bypass them for both credentials and paths.
                cmd=[*java_command[:1],"-Dhttp.proxyHost=127.0.0.1",f"-Dhttp.proxyPort={urlsplit(trap).port}",
                     "-Dhttp.nonProxyHosts=",*java_command[1:]]
                subprocess.run([*cmd,mode,url,iri,version,blank],env=env,check=True,timeout=45)
            return return_value if node and mode=="live" else None
        if node and not java_command:
            invoke("fake",trap,"1-2","_:test")
        db=work/"managed"
        cli("dataset-create",db)
        cli("dataset-update",db,"-",data=f'''INSERT DATA {{
            <urn:start> <urn:default> <urn:default-end> .
            GRAPH <{iri}> {{ <urn:start> <urn:step> _:relay . _:relay <urn:step> <urn:goal> .
                               <urn:start> <urn:ignore> <urn:goal> }}
            GRAPH <urn:other> {{ <urn:hook> <urn:step> _:relay . }}
        }}'''.encode())
        head=(db/"HEAD").read_bytes()
        data=cli("dataset-export",db,"nquads")
        options=dict(graph=iri,predicates=("urn:step",))
        journal=work/"audit.jsonl"
        with patch.dict(os.environ,env), AuthorizationAudit(journal,version=2) as audit:
            for version,disk in ((1,False),(2,True)):
                broad=policy(version,"read")
                with serving(binary,db,False,dataset=True,dataset_disk_reads=disk,auth_policy=broad,auth_audit=audit if version==2 else None) as url:
                    client=Client(url,token=tokens["read"])
                    route=client.shortest_path("urn:start","urn:goal",**options)
                    assert route.status=="found" and len(route.edges)==2
                    blank=route.edges[0].neighbor
                    assert blank.startswith("_:")
                    assert [asdict(edge) for edge in route.edges]==[
                        {"graph":"<"+iri+">","subject":"<urn:start>","predicate":"<urn:step>","object":blank,
                         "neighbor":blank,"direction":"out"},
                        {"graph":"<"+iri+">","subject":blank,"predicate":"<urn:step>","object":"<urn:goal>",
                         "neighbor":"<urn:goal>","direction":"out"}]
                    nearby=client.neighborhood("urn:start",version=route.version,**options)
                    assert nearby.version==route.version and [e.hop for e in nearby.edges]==[1,2]
                    assert client.shortest_path(blank,"urn:goal",version=route.version,**options).edges==route.edges[1:]
                    assert client.shortest_path("urn:start","urn:hook",**options).status=="unreachable"
                    cross=client.shortest_path("urn:start","urn:hook",all_graphs=True,
                                               direction="both",predicates=("urn:step",))
                    assert [(e.graph,e.direction) for e in cross.edges]==[("<"+iri+">","out"),("<urn:other>","in")]
                    assert client.shortest_path("urn:start","urn:goal",max_hops=1,**options).status=="hop_limit"
                    assert client.shortest_path("urn:start","urn:goal",max_edges=1,**options).status=="edge_limit"
                    expect_error(lambda:client.shortest_path("urn:start","urn:goal",graph="urn:missing"),404,"graph_not_found")
                    wrong=Client(url,token=tokens["invalid"])
                    expect_error(lambda:wrong.shortest_path("urn:start","urn:goal",**options),401,"unauthenticated")
                    node_result=invoke("live",url,route.version,blank)
                    if node_result:
                        actual=node_result["route"]
                        assert actual["version"]==route.version and actual["examinedEdges"]==route.examined_edges
                        assert actual["edges"]==[asdict(edge) for edge in route.edges]
                        assert node_result["neighborhood"]["edges"]==[asdict(edge) for edge in nearby.edges]
                assert (db/"HEAD").read_bytes()==head and cli("dataset-export",db,"nquads")==data
            old=route.version
            cli("dataset-update",db,"-",data=b"INSERT DATA { GRAPH <urn:other> { <urn:hook> <urn:unrelated> <urn:new> } }")
            changed=(db/"HEAD").read_bytes()
            changed_data=cli("dataset-export",db,"nquads")
            assert changed!=head and changed_data!=data
            for disk in (False,True):
                with serving(binary,db,False,dataset=True,dataset_disk_reads=disk,auth_policy=broad,auth_audit=audit) as url:
                    client=Client(url,token=tokens["read"])
                    expect_error(lambda:client.shortest_path(blank,"urn:goal",version=old,**options),409,"stale_dataset")
                    expect_error(lambda:client.neighborhood(blank,version=old,**options),409,"stale_dataset")
                    assert client.shortest_path("urn:start","urn:goal",**options).version!=old
                    invoke("stale",url,old,blank)
                assert (db/"HEAD").read_bytes()==changed and cli("dataset-export",db,"nquads")==changed_data
        with serving(binary,db,False,dataset=True,auth_policy=policy(4,"scoped")) as url:
            client=Client(url,token=tokens["scoped"])
            expect_error(lambda:client.shortest_path("urn:start","urn:goal",**options),403,"forbidden")
            expect_error(lambda:client.neighborhood("urn:start",**options),403,"forbidden")
            invoke("scoped",url,old,blank)
        assert (db/"HEAD").read_bytes()==changed and cli("dataset-export",db,"nquads")==changed_data
        assert not visits,visits
        if journal.exists():
            log=journal.read_text()
            assert all(s not in log for s in (*tokens.values(),iri,"urn:start","urn:goal"))
        print("Authenticated traversal: exact versioned witnesses, v1/v2 broad read, v4 isolation, bounded/stale reads and unchanged data; no proxy/audit leak")


if __name__=="__main__":
    sys.path.insert(0,str(ROOT/"python"))
    check_authenticated_paths(Path(sys.argv[1]),node="--node" in sys.argv[2:])
