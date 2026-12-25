"""Verified numeric-loopback Node v4 query-only SDK on actual native data."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile

from http_service import serving
from http_tls import generate_certificate
from sdk_https import synthetic_peer, wrong_hostname_certificate

ROOT=Path(__file__).resolve().parents[1]
SELECT="SELECT ?s ?label ?missing WHERE { ?s <urn:label> ?label OPTIONAL { ?s <urn:missing> ?missing } } ORDER BY ?s"
ASK="ASK { <urn:part> <urn:label> ?o }"


def check(binary):
    from triplebit_http.auth import AuthPolicy, Credential
    from triplebit_http.auth_audit import AuthorizationAudit
    from triplebit_http.transport_tls import local_tls_context

    binary=Path(binary).resolve()
    with tempfile.TemporaryDirectory(prefix="tb-node-bound-reader-tls-") as directory:
        root=Path(directory)
        cert,key=generate_certificate(root,"bound")
        wrong_cert,wrong_key=wrong_hostname_certificate(root)
        token=secrets.token_urlsafe(32)
        env=dict(os.environ,TB_BOUND_READ=token,TB_BOUND_INVALID=secrets.token_urlsafe(32))
        env.pop("NODE_EXTRA_CA_CERTS",None)
        with synthetic_peer() as (trap_port,visits):
            trap=f"http://127.0.0.1:{trap_port}"
            env.update({k:trap for k in ("HTTP_PROXY","HTTPS_PROXY","ALL_PROXY","http_proxy","https_proxy","all_proxy")})
            env.update(NODE_USE_ENV_PROXY="1",NO_PROXY="",no_proxy="",NODE_TLS_REJECT_UNAUTHORIZED="0")

            def node(mode,port=0,trust=cert):
                return subprocess.check_output(["node",ROOT/"tests/javascript_bound_reader_https.mjs",
                    mode,str(port),str(trust),str(key),str(trap_port)],env=env,timeout=45).decode().strip()

            def cli(*args,data=None):
                return subprocess.check_output([binary,*args],input=data,timeout=25)

            def profile(version,role="read"):
                bound=None if version==2 else "urn:alpha"
                return AuthPolicy(version,((hashlib.sha256(token.encode()).digest(),
                                           Credential(role,"bound-local",bound)),))

            @contextmanager
            def service(db,policy,updates=False,**extra):
                with serving(binary,db,updates,dataset=True,auth_policy=policy,
                        tls_context=local_tls_context(cert,key,authenticated=True),**extra) as url:
                    yield int(url.rsplit(":",1)[-1])

            print(node("wire"))
            with synthetic_peer(wrong_cert,wrong_key) as (port,wrong_visits):
                node("wrong",port,wrong_cert)
                assert not wrong_visits
            with synthetic_peer(cert,key) as (port,untrusted_visits):
                node("untrusted",port,"-")
                assert not untrusted_visits

            db=root/"data"
            cli("dataset-create",db)
            cli("dataset-update",db,"-",data="""INSERT DATA {
                <urn:private> <urn:label> "default denied" .
                GRAPH <urn:alpha> { <urn:part> <urn:label> "révision 中文"@fr . }
                GRAPH <urn:beta> { <urn:private> <urn:label> "beta denied" . }
            }""".encode())
            def native(query):
                raw=cli("dataset-bound-graph-query",db,"urn:alpha","--graph-memory-mib","1",
                        "--timeout-ms","5000",data=query.encode())
                media,_,body=raw.partition(b"\n")
                return media,body.decode("utf-8")
            sel_media,sel=native(SELECT);ask_media,ask=native(ASK)
            assert sel_media==b"text/tab-separated-values" and ask_media==b"application/sparql-results+json"
            expected={"data":sel,"ask":json.loads(ask)["boolean"]}
            def digest():
                return {str(p.relative_to(db)):hashlib.sha256(p.read_bytes()).hexdigest() for p in db.rglob("*") if p.is_file()}
            before=digest()
            with AuthorizationAudit(root/"v4.jsonl",version=2) as audit,service(db,profile(4),auth_audit=audit) as port:
                assert json.loads(node("live",port))==expected
            with serving(binary,db,False,dataset=True,auth_policy=profile(4)) as url:
                assert json.loads(node("plain",int(url.rsplit(":",1)[-1])))==expected
            with service(db,profile(2)) as port:
                node("broad-deny",port)
            for version,role in ((3,"read"),(5,"write")):
                with AuthorizationAudit(root/f"v{version}.jsonl",version=2) as audit,service(
                        db,profile(version,role),version==5,auth_audit=audit) as port:
                    node("scope-deny",port)
            assert digest()==before and not visits
            assert token not in (root/"v4.jsonl").read_text()
    print("Node verified v4 HTTPS: exact native and HTTP ASK/TSV, fixed scope/role/no mutation, wrong SAN/untrusted and proxy trap zero visits")


if __name__=="__main__":
    check(sys.argv[1])
