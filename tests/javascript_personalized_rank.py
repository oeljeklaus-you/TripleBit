"""Actual native Node/Python personalized rank parity and isolated refusal cases."""
from dataclasses import asdict
from contextlib import contextmanager
import fcntl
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

    def node(mode, url="http://127.0.0.1:1", version="", *, ca=None, key=None, trap_port=None, environment=env):
        args=["node",ROOT/"tests/javascript_personalized_rank.mjs",mode,str(urlsplit(url).port),version]
        if ca is not None:
            args.extend((str(ca), str(key or "-"), str(trap_port or 1)))
        return subprocess.check_output(args,env=environment,timeout=35).decode().strip()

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

        # Same native catalog and exact earlier HTTP/Python results; use the
        # established Linux certificate fixtures from existing SDK gates.
        if sys.platform.startswith("linux"):
            from http_tls import generate_certificate
            from sdk_https import synthetic_peer, wrong_hostname_certificate
            from triplebit_http.transport_tls import local_tls_context

            root=Path(directory)
            cert,key=generate_certificate(root,"rank-local")
            wrong_cert,wrong_key=wrong_hostname_certificate(root)

            @contextmanager
            def tls_service(updates=False, **kwargs):
                with serving(binary, db, updates, tls_context=local_tls_context(cert,key,authenticated=True),
                             **kwargs) as url:
                    yield url.replace("http://","https://",1)

            with synthetic_peer() as (trap_port,visits):
                trap=f"http://127.0.0.1:{trap_port}"
                tls_env={**env,**{name:trap for name in ("HTTP_PROXY","HTTPS_PROXY","ALL_PROXY",
                        "http_proxy","https_proxy","all_proxy")},"NODE_USE_ENV_PROXY":"1",
                        "NO_PROXY":"","no_proxy":"","NODE_TLS_REJECT_UNAUTHORIZED":"0"}
                tls_env.pop("NODE_EXTRA_CA_CERTS",None)

                def secure_node(mode,url="https://127.0.0.1:1",version="",*,trust=cert):
                    return node(mode,url,version,ca=trust,key=key,trap_port=trap_port,environment=tls_env)

                print(secure_node("fake"))
                with synthetic_peer(wrong_cert,wrong_key) as (port,wrong_visits):
                    secure_node("wrong",f"https://127.0.0.1:{port}",trust=wrong_cert)
                    assert not wrong_visits
                with synthetic_peer(cert,key) as (port,untrusted_visits):
                    secure_node("untrusted",f"https://127.0.0.1:{port}",trust="-")
                    assert not untrusted_visits
                with tls_service(**opts) as url:
                    secure_node("disabled",url)
                with tls_service(**opts,dataset_personalized_rank=True,timeout_ms=5000,workers=1) as url:
                    read=Client(url,token=tokens["read"],tls=True,ca_file=cert)
                    tls_py=read.personalized_rank("urn:A",version=py.version,**rank_opts)
                    tls_named=read.personalized_rank("urn:A",graph="urn:named",version=py.version,**rank_opts)
                    assert tls_py==py and tls_named==named
                    tls_node=json.loads(secure_node("live",url,py.version))
                    assert tls_node==actual==expected
                    with (db/"READERS").open("rb") as pin:
                        fcntl.flock(pin,fcntl.LOCK_EX|fcntl.LOCK_NB)
                        secure_node("control",url)
                    # Actual native cancellation releases the managed read slot.
                    assert read.personalized_rank("urn:A",version=py.version,**rank_opts)==py
                for profile,role in ((3,"read"),(4,"read"),(5,"write")):
                    scoped=AuthPolicy(profile,(credential(role,"scoped","urn:named"),))
                    with AuthorizationAudit(root/f"tls-scoped-{profile}.jsonl",version=2) as audit,tls_service(
                            profile==5,dataset=True,auth_policy=scoped,auth_audit=audit) as url:
                        secure_node("scoped",url)
                assert digest()==before and not visits
                # Preserve stale fence and HTTP parity after the only explicit write.
                cli("dataset-update",db,"-",data=b"INSERT DATA { <urn:A> <urn:p> <urn:new> . }")
                with tls_service(**opts,dataset_personalized_rank=True) as url:
                    secure_node("stale",url,py.version)
                assert not visits
            print("Node verified HTTPS personalized rank: exact native/Python/HTTP result, trust/SAN, proxy/redirect, scope/stale/cancel and immutable reads")
        else:
            cli("dataset-update",db,"-",data=b"INSERT DATA { <urn:A> <urn:p> <urn:new> . }")
        with serving(binary,db,False,**opts,dataset_personalized_rank=True) as url:
            node("stale",url,py.version)
    print("Node personalized rank: full exact Python/native parity, version and role refusals, no mutation")


if __name__=="__main__":
    check(sys.argv[1])
