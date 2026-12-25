"""Actual HTTP/CLI scope, replay, denial and lost reply checks."""
import hashlib
import fcntl
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import secrets
import selectors
import socket
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit
from contextlib import contextmanager
from threading import Thread

import triplebit_http
from triplebit_http.auth import AuthPolicy
from triplebit_http.auth_audit import AuthorizationAudit
from triplebit_http.recorded_append import scoped_receipt_id, decode_recorded_append, RecordedAppendUnknown
from triplebit_http.server import Endpoint, RECORDED_APPEND_ROUTE, GRAPH_APPEND_ROUTE

@contextmanager
def serving(binary, db, **options):
    with Endpoint(binary, db, updates=True, memory_mib=1, dataset=True, **options) as server:
        thread=Thread(target=server.serve_forever, kwargs={"poll_interval":0.02})
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown(); thread.join()

@contextmanager
def serving_cli(binary, db, cfg, journal, reserve):
    args=[sys.executable]
    env=None
    if sys.flags.isolated:
        # Preserve the installed-wheel test: isolated Python ignores PYTHONPATH.
        args.append("-I")
    else:
        # A source test runner can add its checkout to sys.path without
        # exporting PYTHONPATH. A fresh Python child must import that same
        # package, not depend on an unrelated installed copy.
        source=str(Path(triplebit_http.__file__).resolve().parent.parent)
        env=os.environ.copy()
        prior=env.get("PYTHONPATH")
        env["PYTHONPATH"]=source + (os.pathsep+prior if prior else "")
    args.extend(("-m","triplebit_http.server",str(db),"--binary",str(binary),"--dataset","--allow-update",
                 "--port","0","--memory-mib","1","--auth-config",str(cfg),"--auth-audit-log",str(journal),
                 "--dataset-recorded-append-address-space-mib","128","--recorded-append-min-free-bytes",str(reserve)))
    with tempfile.TemporaryFile() as errors, subprocess.Popen(
            args,stdout=subprocess.PIPE,stderr=errors,text=True,env=env) as process:
        try:
            with selectors.DefaultSelector() as ready:
                ready.register(process.stdout,selectors.EVENT_READ)
                assert ready.select(15),"recorded append CLI startup timed out"
            url=process.stdout.readline().strip()
            if not url.startswith("http://127.0.0.1:"):
                errors.seek(0)
                raise AssertionError("recorded append CLI startup failed: "+errors.read().decode("utf-8",errors="replace"))
            yield urlsplit(url).port
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=15)
            process.stdout.close()


def exercise(binary, root):
    work=root/"recorded-append-fixture";work.mkdir(mode=0o700)
    db=work/"db"
    def cli(*args,body=None):
        return subprocess.run([binary,*args],input=body,check=True,capture_output=True).stdout
    def version():
        return json.loads(cli("dataset-list",db,"--json"))["version"]
    def receipt(internal):
        return json.loads(cli("dataset-write-receipt",db,internal))
    def contents():
        return set(cli("dataset-export",db,"nquads").splitlines())
    cli("dataset-create",db)
    cli("dataset-update",db,"-",body=b"CREATE GRAPH <urn:private:a>; CREATE GRAPH <urn:private:b>")
    initial=version()
    graphs={"alpha":"urn:private:a","second":"urn:private:a","beta":"urn:private:b","missing":"urn:private:missing"}
    principals={k:"append-"+k for k in graphs}
    tokens={k:secrets.token_urlsafe(32) for k in graphs}
    cfg=work/"auth.json";cfg.touch(mode=0o600)
    cfg.write_text(json.dumps({"version":5,"tokens":[{"role":"write","principal_id":principals[k],"graph_iri":graphs[k],
        "sha256":hashlib.sha256(tokens[k].encode()).hexdigest()} for k in graphs]}))
    policy=AuthPolicy.load(cfg)
    options=dict(auth_policy=policy,dataset_recorded_append_address_space_mib=128)
    body=b'<urn:s> <urn:p> "a" .\n'
    body_b=b'<urn:s> <urn:p> "b" .\n'
    client_id="a"*32
    def headers(who,token=initial,key=client_id):
        return {"Authorization":"Bearer "+tokens[who],"Content-Type":"application/n-triples",
                "X-TripleBit-Write-ID":key,"X-TripleBit-Write-Expect-Version":token}
    def request(port,who=None,*,body=body,token=initial,key=client_id,status=200,code=None,path=RECORDED_APPEND_ROUTE,
                method="POST",override=None,extra=None,outcome=None):
        head=headers(who,token,key) if who else {"Content-Type":"application/n-triples"}
        if override is not None:head=override
        if extra:head.update(extra)
        conn=HTTPConnection("127.0.0.1",port,timeout=15)
        try:
            conn.request(method,path,body=body,headers=head)
            reply=conn.getresponse();raw=reply.read()
            doc=json.loads(raw)
            assert reply.status in ((status,) if isinstance(status,int) else status),(reply.status,status,doc)
            if code is not None:assert doc["code"]==code,doc
            if outcome is not None:assert doc["write_outcome"]==outcome,doc
            assert not any(x.encode() in raw for x in (*tokens.values(),*graphs.values())),doc
            if status==200 or path==RECORDED_APPEND_ROUTE:assert reply.getheader("Cache-Control")=="no-store"
            return doc
        finally:conn.close()
    with AuthorizationAudit(work/"legacy.jsonl",version=2) as audit, serving(binary,db,auth_policy=policy,auth_audit=audit) as port:
        request(port,"alpha",status=400,code="write_request_id") # legacy does not admit recorded ID header/route
    head=(db/"HEAD").read_bytes()
    # Startup is fail-closed without audit or proper graph-scoped credentials.
    unrestricted_config=work/"unrestricted.json"
    unrestricted_config.touch(mode=0o600)
    unrestricted_config.write_text(json.dumps({"version":2,"tokens":[{
        "role":"write","principal_id":"unrestricted","sha256":hashlib.sha256(tokens["alpha"].encode()).hexdigest()}]}))
    unrestricted=AuthPolicy.load(unrestricted_config)
    with AuthorizationAudit(work/"startup-audit.jsonl",version=2) as startup_audit:
        for opts in ({"auth_policy":policy},  # no mandatory audit
                     {"auth_policy":unrestricted,"auth_audit":startup_audit}, # wrong profile
                     {**options,"auth_audit":startup_audit,"dataset_recorded_append_address_space_mib":16}):
            try:
                with Endpoint(binary,db,dataset=True,updates=True,memory_mib=1,
                              **({**options,**opts})):pass
            except ValueError:pass
            else:raise AssertionError("unsafe startup was accepted")
    journal=work/"records.jsonl"
    with AuthorizationAudit(journal,version=2) as audit, serving(binary,db,**options,auth_audit=audit) as port:
        request(port,status=401,code="unauthenticated")
        request(port,"alpha",path=GRAPH_APPEND_ROUTE,override={"Authorization":"Bearer "+tokens["alpha"],
            "Content-Type":"application/n-triples"},status=403,code="forbidden")
        request(port,"alpha",path=RECORDED_APPEND_ROUTE+"?graph=urn:private:b",status=403,code="forbidden")
        request(port,"alpha",path="/v1/write-receipts",method="GET",body=None,
                override={"Authorization":"Bearer "+tokens["alpha"]},status=403,code="forbidden")
        for absent in ("X-TripleBit-Write-ID","X-TripleBit-Write-Expect-Version"):
            h=headers("alpha");h.pop(absent)
            request(port,"alpha",override=h,status=400,
                    code="write_request_id" if absent.endswith("-ID") else "write_catalog_version",outcome="not_committed")
        for invalid in (b"_:b <urn:p> <urn:o> .",b"<urn:s> <urn:p> <urn:o> <urn:g> .", b""):
            request(port,"alpha",body=invalid,status=400,code="invalid_ground_batch",outcome="not_committed")
        request(port,"alpha",body=b"\xff",status=400,code="encoding",outcome="not_committed")
        request(port,"alpha",body=b"x"*65537,status=413,code="request_too_large",outcome="not_committed")
        request(port,"alpha",extra={"Content-Encoding":"gzip"},status=415,code="content_type",outcome="not_committed")
        request(port,"missing",status=404,code="graph_unavailable",outcome="not_committed")
        # Two identical write ID headers must be rejected.
        conn=HTTPConnection("127.0.0.1",port,timeout=10)
        try:
            conn.putrequest("POST",RECORDED_APPEND_ROUTE)
            for k,v in headers("alpha").items():conn.putheader(k,v)
            conn.putheader("X-TripleBit-Write-ID",client_id)
            conn.putheader("Content-Length",str(len(body)));conn.endheaders(body)
            response=conn.getresponse();assert response.status==400 and json.loads(response.read())["code"]=="write_request_id"
        finally:conn.close()
        assert (db/"HEAD").read_bytes()==head
        first=request(port,"alpha")
        internal=scoped_receipt_id(principals["alpha"],graphs["alpha"],client_id)
        assert first=={"status":"committed","request_id":client_id,"previous_version":initial,
                       "committed_version":version(),"inserted":1,"deleted":0}
        assert internal!=client_id and receipt(internal)=={**first,"request_id":internal}
        new_head=(db/"HEAD").read_bytes()
        assert request(port,"alpha")==first
        request(port,"alpha",body=body+b" ",status=409,code="write_request_conflict",outcome="not_committed")
        request(port,"beta",status=409,code="stale_write_catalog",outcome="not_committed")
        assert (db/"HEAD").read_bytes()==new_head
        second=request(port,"second",token=version())
        assert second["inserted"]==0 and second["committed_version"]==version()
        assert scoped_receipt_id(principals["second"],graphs["second"],client_id)!=internal
        third=request(port,"beta",token=version(),body=body_b)
        assert third["inserted"]==1
        assert contents()=={b'<urn:s> <urn:p> "a" <urn:private:a> .',b'<urn:s> <urn:p> "b" <urn:private:b> .'}
        # Send the entire request then close before reading the response.
        lost_key="c"*32;lost_version=version();lost=b'<urn:lost> <urn:p> "committed" .\n'
        lost_internal=scoped_receipt_id(principals["alpha"],graphs["alpha"],lost_key)
        with socket.create_connection(("127.0.0.1",port),timeout=10) as sock:
            raw=f"POST {RECORDED_APPEND_ROUTE} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
            raw+="".join(f"{k}: {v}\r\n" for k,v in headers("alpha",lost_version,lost_key).items())
            raw+=f"Content-Length: {len(lost)}\r\nConnection: close\r\n\r\n"
            sock.sendall(raw.encode("ascii")+lost)
            try:
                sock.shutdown(socket.SHUT_WR)
            except OSError:
                pass
        stop=time.monotonic()+15
        while receipt(lost_internal)["status"]!="committed" and time.monotonic()<stop:time.sleep(.02)
        assert receipt(lost_internal)["status"]=="committed"
        committed=(db/"HEAD").read_bytes()
        journal.rename(work/"withheld.jsonl")
        request(port,"alpha",status=503,code="audit_unavailable",token=version(),key="d"*32)
        assert (db/"HEAD").read_bytes()==committed
    # Restart and enforce a deliberately impossible reserve. Exact receipt
    # replay remains valid; a new write is refused. Authorization remains scoped.
    with serving_cli(binary,db,cfg,work/"restart.jsonl",2**63-1) as port:
        recovered=request(port,"alpha",token=lost_version,key=lost_key,body=lost)
        assert recovered=={**receipt(lost_internal),"request_id":lost_key}
        assert (db/"HEAD").read_bytes()==committed
        request(port,"alpha",token=version(),key="d"*32,status=507,code="storage_reserve",outcome="not_committed")
        assert (db/"HEAD").read_bytes()==committed
    # A real locked reader prevents native publication. A timeout is
    # reported as unknown, never as proof of rollback; retry at the same token.
    blocked_body=b'<urn:blocked> <urn:p> "retry" .\n'
    blocked_id="e"*32; blocked_version=version()
    with AuthorizationAudit(work/"timeout.jsonl",version=2) as audit, serving(binary,db,**options,
            auth_audit=audit,timeout_ms=1000) as port:
        with (db/"READERS").open("rb") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            request(port,"alpha",body=blocked_body,token=blocked_version,key=blocked_id,
                    status=(503,504),code="recorded_append_outcome_unknown",outcome="unknown")
            assert (db/"HEAD").read_bytes()==committed
    with AuthorizationAudit(work/"retry.jsonl",version=2) as audit, serving(binary,db,**options,
            auth_audit=audit) as port:
        result=request(port,"alpha",body=blocked_body,token=blocked_version,key=blocked_id)
        assert result["inserted"]==1
        assert request(port,"alpha",body=blocked_body,token=blocked_version,key=blocked_id)==result
        assert b'<urn:blocked> <urn:p> "retry" <urn:private:a> .' in contents()
    events=(work/"withheld.jsonl").read_text()
    assert all(x not in events for x in (*tokens.values(),*graphs.values(),internal,lost_internal,client_id,lost.decode().strip()))
    for value in (b'{"status":"committed"}',b'{"status":"committed","status":"committed"}'):
        try:decode_recorded_append(0,value,b"",internal_id=internal,client_id=client_id,version=initial)
        except RecordedAppendUnknown:pass
        else:raise AssertionError("malformed receipt accepted")
    print("Bound recorded append: scope, strict headers, native receipt replay, lost reply, restart, reserve, locked timeout, audit and exact RDF passed")

if __name__=="__main__":
    if not sys.platform.startswith("linux"):
        print("Bounded recorded append requires Linux")
    else:
        with tempfile.TemporaryDirectory() as tmp: exercise(Path(sys.argv[1]).resolve(),Path(tmp))
