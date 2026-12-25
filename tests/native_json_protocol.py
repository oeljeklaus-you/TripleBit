"""Exact native J/Q and HTTP negotiation/fallback checks against old CLI.

Requires fresh candidate binary and baseline CLI; actual synthetic
native snapshot, no production data. The ASCII helper test separately
covers malformed raw TSV that valid SPARQL cannot directly generate.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from time import monotonic, sleep
from hashlib import sha256
import secrets
import shutil
from io import BytesIO
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from http_service import serving, result_formats, client_cancellation
from triplebit_http.results import encode_bindings
from triplebit_http.auth import AuthPolicy, Credential
from triplebit_http.server import Endpoint, CancellableRead, _native_json_identity
from triplebit_http import Client

JSON="application/sparql-results+json"
TSV="text/tab-separated-values"
NT="application/n-triples"
BROAD="SELECT ?s ?v ?missing { ?s <urn:p> ?v OPTIONAL { ?s <urn:missing> ?missing } } ORDER BY ?s"
UNICODE="SELECT ?s ?v { ?s <urn:u> ?v } ORDER BY ?s"
ESCAPE="SELECT ?s ?v { ?s <urn:e> ?v } ORDER BY ?s"
SMALL=BROAD+" LIMIT 1"
MEDIUM_TOO_LARGE="SELECT ?s ?v { ?s <urn:m> ?v }"
RAW_TOO_LARGE="SELECT ?s ?v { ?s <urn:l> ?v }"
GRAPH="CONSTRUCT { ?s <urn:p> ?v } WHERE { ?s <urn:p> ?v }"
ASK="ASK { ?s <urn:p> ?v }"


def read_frame(p, opcode, query):
    body=query.encode()
    p.stdin.write(opcode+b" "+str(len(body)).encode()+b"\n"+body)
    p.stdin.flush()
    hdr=p.stdout.readline(192).split()
    assert len(hdr)==6 and hdr[0]==b"OK",hdr
    payload=p.stdout.read(int(hdr[5]))
    assert len(payload)==int(hdr[5])
    # workspace/spill fields same, process RSS may differ across requests.
    return hdr[1].decode(),hdr[2:4],payload


def to_json(tsv):
    dest=BytesIO()
    encode_bindings(BytesIO(tsv),dest,16*1024*1024)
    return dest.getvalue()


def protocol(binary, snapshot):
    p=subprocess.Popen([binary,"protocol-worker",str(snapshot),"--memory-mib","64",
                        "--timeout-ms","30000"],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    try:
        for query,media in ((BROAD,JSON),(UNICODE,TSV),(ESCAPE,TSV),(SMALL,TSV),(MEDIUM_TOO_LARGE,TSV),(GRAPH,NT),(ASK,JSON)):
            old=read_frame(p,b"Q",query)
            new=read_frame(p,b"J",query)
            assert new[0]==media and new[1]==old[1],(query,new[:2],old[:2])
            expected=to_json(old[2]) if old[0]==TSV and media==JSON else old[2]
            assert new[2]==expected,(query,len(new[2]),len(expected))
        # Existing raw cap remains authoritative for Q and J. Native
        # worker must emit only one complete error frame, then recover.
        for opcode in (b"Q",b"J"):
            body=RAW_TOO_LARGE.encode()
            p.stdin.write(opcode+b" "+str(len(body)).encode()+b"\n"+body)
            p.stdin.flush()
            hdr=p.stdout.readline(192).split()
            assert hdr[0]==b"ERR" and len(hdr)==2,hdr
            detail=p.stdout.read(int(hdr[1]))
            assert detail==b"HTTP result exceeds 16 MiB",detail
        # A Q frame after mixed J replies/errors remains synchronized.
        assert read_frame(p,b"Q",SMALL)[0]==TSV
        p.stdin.close()
        assert p.wait(timeout=15)==0
    finally:
        if p.poll() is None:
            p.kill()
            p.wait()
    print("persistent worker mixed J/Q bytes, fallback, profile, framing intact")


def request(url, query, accept=JSON, query_id=None, *, token=None, path="/v1/sparql"):
    headers={"Content-Type":"application/sparql-query","Accept":accept}
    if query_id is not None:
        headers["X-TripleBit-Query-ID"]=query_id
    if token is not None:
        headers["Authorization"]="Bearer "+token
    req=Request(url+path,data=query.encode(),headers=headers)
    with urlopen(req,timeout=20) as resp:
        data=resp.read()
        assert len(data)==int(resp.headers["Content-Length"])
        return resp.headers.get_content_type(),data


def http(binary, old, snapshot, root):
    observed=[]
    original=Endpoint._execute

    def capture(self,*args,**kwargs):
        media=original(self,*args,**kwargs)
        observed.append((bool(kwargs.get("native_json")),media))
        return media

    with patch.object(Endpoint,"_execute",capture):
        with serving(binary,snapshot,False,workers=1) as url:
            observed.clear()
            med,broad=request(url,BROAD)
            assert med==JSON and observed==[(True,JSON)],observed
            for query,accept,qid,expected in (
                (BROAD,JSON+", text/*;q=0.1",None,(False,TSV)),
                (BROAD,JSON,"explicit-id",(False,TSV)),
                (BROAD,TSV,None,(False,TSV)),
                (UNICODE,JSON,None,(True,TSV)),
                (ESCAPE,JSON,None,(True,TSV)),
                (SMALL,JSON,None,(True,TSV)),
                (ASK,JSON,None,(True,JSON)),
                (GRAPH,NT,None,(False,NT)),
            ):
                observed.clear()
                media,data=request(url,query,accept,qid)
                assert observed==[expected],(query,observed)
                if query==BROAD and media==JSON:
                    assert data==broad
            observed.clear()
            try:
                request(url,GRAPH,JSON)
            except HTTPError as err:
                with err:
                    assert err.code==406
            else:
                raise AssertionError("graph JSON negotiation changed")
            assert observed==[(True,NT)]
        with serving(old,snapshot,False,workers=1) as url:
            observed.clear()
            assert request(url,BROAD)==(JSON,broad)
            assert observed==[(False,TSV)],observed
        with serving(binary,snapshot,True,workers=1) as url:
            observed.clear()
            assert request(url,BROAD)==(JSON,broad)
            assert observed==[(False,TSV)],observed
        token=secrets.token_urlsafe(32)
        policy=AuthPolicy(1,((sha256(token.encode("ascii")).digest(),Credential("read")),))
        with serving(binary,snapshot,False,workers=1,auth_policy=policy) as url:
            observed.clear()
            assert request(url,BROAD,token=token)==(JSON,broad)
            assert observed==[(False,TSV)],observed
        managed=root/"managed-json"
        subprocess.run([binary,"dataset-create",managed],check=True,capture_output=True)
        subprocess.run([binary,"dataset-update",managed,"-"],input=(
            'INSERT DATA { GRAPH <urn:g> { <urn:s> <urn:p> "v" } }').encode(),check=True,capture_output=True)
        with serving(binary,managed,False,workers=1,dataset=True) as url:
            observed.clear()
            assert request(url,"SELECT ?v { ?s <urn:p> ?v }",path="/v1/sparql?default-graph-uri=urn%3Ag")[0]==JSON
            assert observed==[(False,TSV)],observed
        # Stale positive capability at startup, replaced CLI before first
        # worker spawn. Test only private executable copies.
        replaceable=root/"replaceable-cli"
        replacement=root/"replacement-cli"
        shutil.copy2(binary,replaceable)
        shutil.copy2(old,replacement)
        with serving(replaceable,snapshot,False,workers=1) as url:
            replacement.replace(replaceable)
            observed.clear()
            assert request(url,BROAD)==(JSON,broad)
            assert observed==[(True,TSV)],observed
    print("HTTP native JSON, Accept, identified query, old/replaced CLI, writable/auth/scoped fallback")


def persistent_launch_count(binary,snapshot):
    # Real Popen calls, no timing instrumentation in the benchmark itself.
    original=subprocess.Popen
    launches=[]

    def observe(args,*rest,**kwargs):
        if isinstance(args,(list,tuple)) and len(args)>=2 and str(args[0])==str(binary):
            launches.append(args[1])
        return original(args,*rest,**kwargs)

    with patch("subprocess.Popen",side_effect=observe):
        with serving(binary,snapshot,False,workers=1) as url:
            for _ in range(5):
                assert request(url,BROAD)[0]==JSON
                assert request(url,SMALL)[0]==JSON
                assert request(url,SMALL,query_id="specified-id")[0]==JSON
                assert request(url,SMALL,TSV)[0]==TSV
    assert launches==["protocol-json-capability","protocol-worker"],launches
    print("20 warm requests: one capability probe and one persistent native worker")


def cancel_implicit(binary,snapshot):
    attached=Event()
    original=CancellableRead.attach

    def observe(control,child):
        original(control,child)
        attached.set()

    # Request has explicit JSON Accept, no explicit query ID. Handler
    # creates its normal cancellable ID and uses the candidate J path.
    with patch.object(CancellableRead,"attach",observe):
        with serving(binary,snapshot,False,workers=1) as url:
            client=Client(url)
            long="SELECT (COUNT(*) AS ?n) { ?s <urn:p> ?a . ?t <urn:p> ?b . ?u <urn:p> ?c }"
            with ThreadPoolExecutor(max_workers=1) as pool:
                future=pool.submit(request,url,long)
                assert attached.wait(5)
                until=monotonic()+5
                while not (queries:=client.list_queries()):
                    assert monotonic()<until
                    sleep(.005)
                assert len(queries)==1 and queries[0].state=="running"
                client.cancel(queries[0].id)
                try:
                    future.result(timeout=10)
                except HTTPError as err:
                    with err:
                        assert err.code==409 and b"query_cancelled" in err.read()
                else:
                    raise AssertionError("anonymous J request was not cancelled")
            assert not client.list_queries()
            assert request(url,SMALL)[0]==JSON
    print("automatic query ID stays listed/cancellable on candidate J path")


def fixture(binary, root):
    source=root/"input.nt"; snapshot=root/"graph.tb"
    medium="m"*700
    large="l"*10000
    with source.open("w",encoding="utf-8") as out:
        for i in range(1800):
            subject=f"<urn:item:{i:05d}>"
            term=(f'"{i}"^^<http://www.w3.org/2001/XMLSchema#integer>' if i%4==0 else
                  '"bad integer"^^<http://www.w3.org/2001/XMLSchema#integer>' if i%4==1 else
                  '"hello world"@en-US' if i%4==2 else
                  f"_:blank_{i}")
            out.write(f"{subject} <urn:p> {term} .\n")
            out.write(f'{subject} <urn:u> "中文" .\n')
            out.write(f'{subject} <urn:e> "line\\nend" .\n')
            out.write(f'{subject} <urn:m> "{medium}" .\n')
            out.write(f'{subject} <urn:l> "{large}" .\n')
    subprocess.run([binary,"build",str(source),str(snapshot)],check=True,capture_output=True,timeout=60)
    return snapshot


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary",type=Path);p.add_argument("old",type=Path)
    a=p.parse_args()
    binary=a.binary.resolve();old=a.old.resolve()
    assert _native_json_identity(str(binary)) is not None
    assert _native_json_identity(str(old)) is None
    with TemporaryDirectory(prefix="tb-native-json-") as temp:
        root=Path(temp)
        snapshot=fixture(binary,root)
        initial=snapshot.read_bytes()
        protocol(binary,snapshot)
        http(binary,old,snapshot,root)
        cancel_implicit(binary,snapshot)
        persistent_launch_count(binary,snapshot)
        assert snapshot.read_bytes()==initial
        result_formats(binary,root)
        client_cancellation(binary,root)


if __name__=="__main__": main()
