"""Packaged Java rank: native/Python parity, one-shot wire checks and owner-visible query control."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import ssl
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import secrets
import socketserver
import subprocess
import sys
import tempfile
from threading import Thread
import time
from urllib.parse import parse_qs, urlsplit
from http_service import serving as plain_serving
from http_tls import generate_certificate
from sdk_https import synthetic_peer, wrong_hostname_certificate

ROOT = Path(__file__).resolve().parents[1]


def check(binary, classpath):
    # Existing verified HTTPS fixture requires the local OpenSSL tool on Linux.
    # Keep HTTP coverage portable, and explicitly qualify HTTPS on Linux.
    with tempfile.TemporaryDirectory(prefix="tb-java-rank-trust-") as directory, synthetic_peer() as (trap, visits):
        _check(binary, classpath, trap)
        if sys.platform.startswith("linux"):
            root=Path(directory)
            cert,key=generate_certificate(root,"rank")
            wrong_cert,wrong_key=wrong_hostname_certificate(root)
            _check(binary,classpath,trap,cert,key,wrong_cert,wrong_key)
        assert not visits, "rank sent a request to proxy or redirect trap"


def _check(binary, classpath, trap, cert=None, key=None, wrong_cert=None, wrong_key=None):
    from triplebit_http import Client
    from triplebit_http.transport_tls import local_tls_context
    from triplebit_http.auth import AuthPolicy, Credential
    from triplebit_http.auth_audit import AuthorizationAudit

    binary = Path(binary).resolve()
    tokens = {role: secrets.token_urlsafe(32) for role in ("read", "write", "operator", "receipt_monitor", "invalid", "scoped")}
    env = dict(os.environ, **{"TB_RANK_"+role.upper(): token for role, token in tokens.items()})

    tls = cert is not None
    flags=["-Djdk.httpclient.enableAllMethodRetry=true","-Djdk.internal.httpclient.disableHostnameVerification=true",
           "-Dhttp.nonProxyHosts=","-Dhttps.nonProxyHosts=","-Dhttp.proxyHost=127.0.0.1",
           f"-Dhttp.proxyPort={trap}","-Dhttps.proxyHost=127.0.0.1",f"-Dhttps.proxyPort={trap}"]
    def java(mode, url, version="", *args, ca=cert):
        actual_env=env if ca is None else dict(env, TB_RANK_CA=str(ca))
        return subprocess.check_output(["java", *flags, "-cp", classpath,
            ROOT/"sdk/java/src/test/fixtures/InstalledPersonalizedRank.java", mode, url, version, *args],
            env=actual_env, timeout=60).decode().strip()

    @contextmanager
    def serving(*args, **options):
        if tls: options["tls_context"]=local_tls_context(cert,key,authenticated=True)
        with plain_serving(*args,**options) as url:
            yield url.replace("http:","https:",1) if tls else url

    def client(url, role):
        return Client(url, token=tokens[role], **({"tls":True,"ca_file":cert} if tls else {}))

    def cli(*args, data=None):
        return subprocess.check_output([binary, *args], input=data, timeout=30)

    def credential(role, name=None, graph=None):
        name = name or role
        return hashlib.sha256(tokens[name].encode()).digest(), Credential(role, name, graph)

    def sdk_dict(report):
        def camel(key):
            first, *rest = key.split("_")
            return first+"".join(word.title() for word in rest)
        return {camel(k): v for k, v in asdict(report).items()}

    fake_peer(java,tokens["read"],cert,key)
    if tls:
        with synthetic_peer(wrong_cert,wrong_key) as (port,visits):
            java("untrusted",f"https://127.0.0.1:{port}",ca=wrong_cert)
            assert not visits, "wrong numeric IP SAN accepted"
        with synthetic_peer(cert,key) as (port,visits):
            java("untrusted",f"https://127.0.0.1:{port}",ca=wrong_cert)
            assert not visits, "untrusted certificate accepted"
        with synthetic_peer(cert,key,redirect=f"http://127.0.0.1:{trap}/plaintext") as (port,visits):
            java("redirect",f"https://127.0.0.1:{port}")
            assert len(visits)==1 and visits[0][1]=="GET"
        with synthetic_peer() as (port,visits):
            java("untrusted",f"https://127.0.0.1:{port}")
            assert not visits, "HTTPS fell back to plaintext HTTP"
    with tempfile.TemporaryDirectory(prefix="tb-java-rank-") as directory:
        db = Path(directory)/"data"
        cli("dataset-create", db)
        cli("dataset-update", db, "-", data=b"""INSERT DATA {
          <urn:A> <urn:p> <urn:B> . <urn:A> <urn:q> <urn:B> .
          <urn:A> <urn:p> <urn:C> . <urn:A> <urn:p> <urn:A> .
          <urn:A> <urn:p> "leaf" . <urn:A> <urn:skip> <urn:X> .
          <urn:B> <urn:p> <urn:C> .
          GRAPH <urn:named> { <urn:A> <urn:p> <urn:N> . }
        }""")
        broad = AuthPolicy(2, tuple(credential(role) for role in ("read", "write", "operator", "receipt_monitor")))
        opts = dict(dataset=True, dataset_disk_reads=True, auth_policy=broad)
        rank_opts = dict(predicates=["urn:q","urn:p"], max_hops=1, iterations=1)

        def digest():
            return {str(p.relative_to(db)): hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in db.rglob("*") if p.is_file()}

        before = digest()
        with serving(binary, db, False, **opts) as url:
            java("disabled", url)
        with serving(binary, db, False, **opts, dataset_personalized_rank=True) as url:
            read = client(url,"read")
            py = read.personalized_rank("urn:A", **rank_opts)
            named = read.personalized_rank("urn:A", graph="urn:named", version=py.version, **rank_opts)
            actual = json.loads(java("live", url, py.version))
            expected = json.loads(json.dumps({"actual": sdk_dict(py), "named": sdk_dict(named)}))
            assert actual == expected
            if os.name == "posix" and sys.platform.startswith("linux"):
                # Hold actual native reader admission and use caller-owned ID.
                # Only the operator can observe/cancel the pending read.
                import fcntl
                op = client(url,"operator")
                with (db/"READERS").open("rb") as pin, ThreadPoolExecutor(max_workers=1) as pool:
                    fcntl.flock(pin, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    pending = pool.submit(java, "cancel", url, py.version)
                    try:
                        deadline = time.monotonic()+12
                        while not any(q.id=="rank-java-active" and q.state=="running" for q in op.list_queries()):
                            assert time.monotonic()<deadline, "Java rank request not active"
                            time.sleep(.02)
                        java("duplicate", url, py.version)
                        op.cancel("rank-java-active")
                        pending.result(timeout=10)
                    finally:
                        # Release even on a failed assertion, avoiding a stuck native child.
                        fcntl.flock(pin, fcntl.LOCK_UN)
        for profile, role in ((3,"read"), (4,"read"), (5,"write")):
            scoped = AuthPolicy(profile,(credential(role,"scoped","urn:named"),))
            with AuthorizationAudit(Path(directory)/f"scoped-{profile}.jsonl",version=2) as audit, serving(
                    binary,db,profile==5,dataset=True,auth_policy=scoped,auth_audit=audit) as url:
                java("scoped",url)
        assert digest()==before
        cli("dataset-update", db, "-", data=b"INSERT DATA { <urn:A> <urn:p> <urn:new> . }")
        with serving(binary,db,False,**opts,dataset_personalized_rank=True) as url:
            java("stale",url,py.version)
    print(f"Java personalized rank {'HTTPS' if tls else 'HTTP'}: exact Python/native parity, strict wire/roles/version, no mutation")


def fake_peer(java, token, cert=None, key=None):
    valid=dict(status="complete",seed="<urn:A>",graph=None,predicates=["<urn:p>","<urn:q>"],
               max_hops=1,max_nodes=512,max_edges=1000,top_k=20,requested_iterations=1,damping=.85,
               examined_edges=5,transition_edges=4,discovered_nodes=3,expanded_nodes=1,iterations=1,total_mass=1,
               ranks=[dict(iri="<urn:B>",hop=1,score=.425),dict(iri="<urn:A>",hop=0,score=.3625),
                      dict(iri="<urn:C>",hop=1,score=.2125)],version="1-2")
    compact=lambda v:json.dumps(v,separators=(",",":")).encode()
    raw=compact(valid)
    cases=[]
    def add(body, code="response_format", status=200, headers=None):
        if not isinstance(body,bytes):body=compact(body)
        if headers is None:headers=[("X-TripleBit-API-Version","1"),("Content-Type","application/json"),
            ("Content-Length",str(len(body))),("Cache-Control","no-store")]
        reply=b"HTTP/1.1 "+str(status).encode()+b" Test\r\nConnection: close\r\n"+b"".join(
            f"{key}: {value}\r\n".encode() for key,value in headers)+b"\r\n"+body
        cases.append((reply,f"{status}:{code}"))
    add(valid,"complete")
    unicode_rank=valid|{"ranks":[dict(iri="<urn:A>",hop=0,score=.5),
                                dict(iri="<urn:\uE000>",hop=1,score=.25),
                                dict(iri="<urn:\U00010000>",hop=1,score=.25)]}
    add(unicode_rank,"complete")
    add(unicode_rank|{"ranks":[unicode_rank["ranks"][0],*reversed(unicode_rank["ranks"][1:])]})
    escaped_rank=valid|{"ranks":[dict(iri="<relative\\u0041>",hop=1,score=.425),*valid["ranks"][1:]]}
    add(escaped_rank,"complete")
    for bad in [valid|{"version":"2-3"},valid|{"graph":"<urn:other>"},valid|{"status":"edge_limit"},
                valid|{"total_mass":.5},valid|{"expanded_nodes":2},valid|{"ranks":list(reversed(valid["ranks"]))},
                valid|{"ranks":[valid["ranks"][0]]*3},valid|{"ranks":[dict(iri="<bad\\escape>",hop=1,score=.425),
                *valid["ranks"][1:]]},valid|{"ranks":[dict(iri="<bad\ud800>",hop=1,score=.425),*valid["ranks"][1:]]},
                raw.replace(b'"max_hops":1',b'"max_hops":1.0'),
                raw.replace(b'"version":"1-2"',b'"version":"1-2","ver\\u0073ion":"2-3"'),
                raw+b'{}',raw.replace(b'"damping":0.85',b'"damping":1e999'),
                raw.replace(b'<urn:B>',b'<urn:\xff>')]:
        add(bad)
    base=[("X-TripleBit-API-Version","1"),("Content-Type","application/json"),("Content-Length",str(len(raw)))]
    add(raw,headers=base)
    add(raw,headers=base+[("Cache-Control","no-store"),("Content-Encoding","gzip")])
    add(raw,headers=base+[("Cache-Control","no-store"),("Content-Length",str(len(raw)))])
    add(raw,headers=base+[("Cache-Control","no-store"),("Transfer-Encoding","chunked")])
    add(raw,headers=base+[("Cache-Control","no-store"),("Location","http://127.0.0.1:1/")])
    add(raw,"version_mismatch",headers=base+[("Cache-Control","no-store"),("X-TripleBit-API-Version","1")])
    add(raw,"http_status",status=302)
    add(raw,"response_too_large",headers=[("X-TripleBit-API-Version","1"),("Content-Type","application/json"),
        ("Content-Length",str(1024*1024+1)),("Cache-Control","no-store")])
    for status,code in ((400,"rank_parameters"),(401,"unauthenticated"),(403,"forbidden"),(409,"stale_dataset"),
                        (409,"duplicate_query"),(409,"query_cancelled"),(503,"busy"),(504,"timeout")):
        add({"code":code,"message":token},code,status)
    busy=compact({"code":"busy","message":"service queue is full"})
    add(busy,"busy",503,headers=[("X-TripleBit-API-Version","1"),("Content-Type","application/json"),
        ("Content-Length",str(len(busy))),("Retry-After","1")])
    add({"code":token,"message":token},"http_status",503)
    add({"code":"busy","message":"service queue is full","write_outcome":"not_committed"},"response_format",503)
    # Missing/truncated body must not be mistaken for a valid rank.
    # Abrupt TLS EOF fails at the transport layer (before HTTP can finish
    # framing), whereas cleartext EOF reaches the HTTP framing parser.
    # Both are explicit refusals with exactly one dispatched request.
    eof_code="transport_error" if cert is not None else "response_format"
    add(raw[:-1],eof_code,headers=base+[("Cache-Control","no-store")])
    cases.append((b"", "0:"+eof_code))
    seen=[]
    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            request=self.rfile.readline().decode("ascii").split()
            headers={}
            while True:
                line=self.rfile.readline()
                if line in (b"\r\n",b""):break
                k,v=line.decode("ascii").split(":",1);headers[k.lower()]=v.strip()
            assert request[0]=="GET" and request[2]=="HTTP/1.1"
            target=urlsplit(request[1]);params=parse_qs(target.query)
            assert target.path=="/v1/personalized-rank" and params["predicate"]==["<urn:p>","<urn:q>"]
            assert params["version"]==["1-2"] and headers["authorization"]=="Bearer "+token
            assert headers["x-triplebit-query-id"]=="rank-test"
            ix=len(seen);seen.append(ix)
            assert ix<len(cases),"unexpected retry or dispatch of invalid request"
            self.wfile.write(cases[ix][0])

    with socketserver.TCPServer(("127.0.0.1",0),Handler) as server:
        if cert is not None:
            context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(cert,key)
            server.socket=context.wrap_socket(server.socket,server_side=True)
        thread=Thread(target=server.serve_forever,kwargs={"poll_interval":.01})
        thread.start()
        try:java("fake",f"{'https' if cert else 'http'}://127.0.0.1:{server.server_address[1]}","",*(case[1] for case in cases))
        finally:server.shutdown();thread.join();print(f"Rank fake-peer dispatches: {len(seen)}/{len(cases)}")
    assert len(seen)==len(cases)
    print("Java rank: strict malformed peer refusals and exactly one dispatch per valid request")


if __name__=="__main__":
    check(sys.argv[1],sys.argv[2])
