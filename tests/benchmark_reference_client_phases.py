"""Warm serial local HTTP client-clock diagnostic, stock TripleBit and Oxigraph.

Never a pure engine measurement: actual local HTTP framing, transport,
client decoding and server scheduling are included in observed phases.
Fictional fixed business fixture only; no product edits, downloads or retries.
"""
import argparse,json,os,socket,re,subprocess,shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import ExitStack
from collections import Counter
from time import perf_counter_ns
from urllib.parse import urlsplit
from hashlib import sha256
from benchmark_current_reference_business import (
    Guard,service,fixed_business_queries,business_truth,decode,proc_rss,
    manifest_private,ROOT,TB_SHA,OX_SHA,GRAPH_COUNTS,ENGINE_RSS,PAIR_RSS)
from business_named_optional_diagnostic import Diagnostic,SOURCE,SEED
from business_workload_model import Model,CATALOG,SHIPPING,AUDIT
from business_workload_pilot import signature
from benchmark_reference_three_arm import ox_manifest
from managed_http_pilot import MIB,MIN_FREE,digest,sorted_hash

SHAPES=("point","trace","bind_exists","range_hot")
BASE="e524576a873d2edfce922834ad2a5594dc114696"
MAX=16*MIB; CLOCK=perf_counter_ns

class Response:
    def __init__(self,sock):
        self.sock=sock;self.buffer=bytearray();self.recv_count=0;self.wire_bytes=0
    def recv(self):
        z=self.sock.recv(65536);self.recv_count+=1;self.wire_bytes+=len(z)
        assert self.wire_bytes<=MAX+65536,"response wire too large"
        return z
    def need(self,n):
        while len(self.buffer)<n:
            z=self.recv();assert z,"truncated response";self.buffer.extend(z)
        data=bytes(self.buffer[:n]);del self.buffer[:n]
        return data
    def line(self):
        while b"\r\n" not in self.buffer:
            assert len(self.buffer)<65536,"oversize line"
            z=self.recv();assert z,"truncated line";self.buffer.extend(z)
        n=self.buffer.index(b"\r\n");return self.need(n+2)[:-2]
    def head(self):
        while b"\r\n\r\n" not in self.buffer:
            assert len(self.buffer)<65536,"oversized headers"
            z=self.recv();assert z,"truncated headers";self.buffer.extend(z)
        n=self.buffer.index(b"\r\n\r\n")+4;return self.need(n)
    def body(self,headers):
        if b"transfer-encoding" in headers:
            assert headers[b"transfer-encoding"]==[b"chunked"] and b"content-length" not in headers
            payload=bytearray()
            while True:
                raw=self.line()
                size=raw.split(b";",1)[0]
                assert re.fullmatch(b"[0-9A-Fa-f]+",size)
                n=int(size,16);assert len(payload)+n<=MAX
                if not n:
                    # Valid trailer field names only; no ignored response suffix.
                    while True:
                        trailer=self.line()
                        if not trailer:break
                        assert b":" in trailer
                    return bytes(payload),"chunked"
                payload.extend(self.need(n));assert self.need(2)==b"\r\n"
        if b"content-length" in headers:
            n,=headers[b"content-length"];assert n.isdigit() and int(n)<=MAX
            return self.need(int(n)),"content-length"
        payload=bytearray(self.buffer);self.buffer.clear()
        while True:
            z=self.recv()
            if not z:return bytes(payload),"close-delimited"
            payload.extend(z);assert len(payload)<=MAX

def request(url,query,truth,engine):
    u=urlsplit(url);assert u.scheme=="http" and u.hostname=="127.0.0.1" and u.port
    body=query.encode()
    raw=(f"POST {u.path} HTTP/1.1\r\nHost: 127.0.0.1:{u.port}\r\n"
         "Content-Type: application/sparql-query\r\nAccept: application/sparql-results+json\r\nConnection: close\r\n"
         f"Content-Length: {len(body)}\r\n\r\n").encode()+body
    clocks={"start":CLOCK()}
    with socket.socket() as sock:
        sock.settimeout(15);clocks["connect_start"]=CLOCK();sock.connect((u.hostname,u.port));clocks["connect_end"]=CLOCK()
        clocks["send_start"]=CLOCK();sock.sendall(raw);clocks["send_end"]=CLOCK()
        reader=Response(sock);chunk=reader.recv();clocks["first_recv_end"]=CLOCK();assert chunk
        reader.buffer.extend(chunk);head=reader.head();clocks["header_delimiter_seen"]=CLOCK()
        assert len(head)<=65536
        lines=head[:-4].split(b"\r\n");status=lines[0];assert status.split()[1]==b"200",status
        headers={}
        for line in lines[1:]:
            key,value=line.split(b":",1)
            headers.setdefault(key.lower(),[]).append(value.strip())
        media,=headers[b"content-type"]
        assert media.split(b";",1)[0].strip().lower()==b"application/sparql-results+json",media
        assert b"content-encoding" not in headers or headers[b"content-encoding"]==[b"identity"]
        if engine=="triplebit":assert headers[b"x-triplebit-api-version"]==[b"1"]
        clocks["header_parse_done"]=CLOCK()
        payload,framing=reader.body(headers);clocks["body_complete"]=CLOCK()
        assert not reader.buffer,"unexpected response suffix"
        assert reader.recv()==b"","connection not close-delimited as requested"
        clocks["eof"]=CLOCK()
    clocks["decode_start"]=CLOCK();doc=json.loads(payload);clocks["json_decoded"]=CLOCK()
    got=decode(doc,truth[2] is not None);clocks["oracle_end"]=CLOCK()
    assert got==truth,(engine,signature(got),signature(truth))
    assert list(clocks.values())==sorted(clocks.values())
    return dict(clocks=clocks,body_bytes=len(payload),head_bytes=len(head),response_wire_bytes=reader.wire_bytes,
                recv_count=reader.recv_count,request_bytes=len(raw),framing=framing,status=status.decode("ascii"),
                headers={k.decode("ascii"):[v.decode("latin-1") for v in vals] for k,vals in headers.items()},
                result_sha256=signature(got),rows=sum(got[1].values()))

def execute(a,work,logs,out):
    guard=Guard(work,logs,out)
    bins={"triplebit":a.triplebit.resolve(),"oxigraph":a.oxigraph.resolve()}
    assert digest(bins["triplebit"])==TB_SHA and digest(bins["oxigraph"])==OX_SHA
    assert subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()==BASE
    assert os.sched_getaffinity(0)=={4,5,6,7}
    guard.record("manifest",source=BASE,stock_sha256={k:digest(v) for k,v in bins.items()},cpu=sorted(os.sched_getaffinity(0)),samples=a.samples,warm=2,shapes=SHAPES)
    model=Model(work,4096);d=Diagnostic(bins["triplebit"],None,work,logs,out,"4-7");d.deadline=guard.until
    try:
        paths,src,counts=model.seed();assert counts==GRAPH_COUNTS and digest(src)==SOURCE
        d.cli("dataset-create",d.db)
        d.cli("dataset-update",d.db,"-",body=(" ; ".join(f"CREATE GRAPH <{g}>" for g in (CATALOG,SHIPPING,AUDIT))).encode())
        script="BEGIN GRAPH EDITS\n"+"".join(f"INSERT {'DEFAULT' if g is None else '<'+g+'>'} {paths[g].name}\n" for g in (None,CATALOG,SHIPPING))+"COMMIT\n"
        d.cli("dataset-transaction",d.db,"-","--graph-memory-mib","8",body=script.encode())
        d.cli("dataset-checkpoint",d.db,"--memory-mib","8")
        info=d.info();version=info["version"];assert all(r["wal_segments"]==0 for r in info["graphs"])
        _,actual=d.export("initial",version);expected=work/"seed.sorted.nq";d.run("sort","-S","16M","-T",work,"-o",expected,src)
        assert actual==sorted_hash(expected)==(158625,SEED)
        queries=fixed_business_queries();truth=business_truth(model)
    finally:model.db.close()
    stores={"triplebit":d.db,"oxigraph":work/"ox"};fixture=manifest_private(d.db)
    guard.command("ox-load",[bins["oxigraph"],"load","--location",stores["oxigraph"],"--file",src])
    ox=ox_manifest(stores["oxigraph"])
    jena=a.jena.resolve();jenv={**os.environ,"LC_ALL":"C.UTF-8","TZ":"UTC","JVM_ARGS":"-Xmx256m -XX:ActiveProcessorCount=2"}
    for k in ("JAVA_TOOL_OPTIONS","JDK_JAVA_OPTIONS","_JAVA_OPTIONS"):jenv.pop(k,None)
    tdb=work/"tdb";guard.command("jena-load",[jena/"tdb2.tdbloader","--loc",tdb,src],env=jenv,rss_cap=512*MIB)
    for shape in SHAPES:
        path=work/"query.rq";path.write_text(queries[shape])
        raw=guard.command("jena-"+shape,[jena/"tdb2.tdbquery","--loc",tdb,"--query",path,"--results=JSON"],env=jenv,rss_cap=512*MIB)
        assert decode(json.loads(raw),truth[shape][2] is not None)==truth[shape]
    guard.record("fixture",info=info,source_sha256=digest(src),sorted_sha256=SEED,physical=fixture,ox_manifest=ox,
                 queries={k:dict(query=queries[k],query_sha256=sha256(queries[k].encode()).hexdigest(),result_sha256=signature(truth[k]),rows=sum(truth[k][1].values())) for k in SHAPES},jena_exact=4)
    for order,startup in enumerate((("triplebit","oxigraph"),("oxigraph","triplebit"))):
        peaks={k:0 for k in startup}
        with ExitStack() as stack:
            servers={k:stack.enter_context(service(k,stores[k],bins[k],guard,order,True)) for k in startup}
            for i in range(a.samples+2):
                for shape in SHAPES:
                    for engine in (startup if i%2==0 else startup[::-1]):
                        guard.remaining()
                        url,proc=servers[engine]
                        try: result=request(url,queries[shape],truth[shape],engine)
                        except Exception as error:
                            guard.record("failed",engine=engine,order=order,shape=shape,index=i-2,error=repr(error));raise
                        guard.record("sample",engine=engine,order=order,shape=shape,index=i-2,warm=i<2,**result)
                guard.disk()
                for k,(_,proc) in servers.items():peaks[k]=max(peaks[k],proc_rss(proc));assert peaks[k]<=ENGINE_RSS
                assert sum(peaks.values())<=PAIR_RSS
        guard.record("resources",order=order,sampled_peak_tree_rss=peaks,disk_peak=guard.disk_peak,free_min=guard.free_min)
    post=d.info();_,actual=d.export("final",version)
    assert post==info and actual==(158625,SEED) and digest(src)==SOURCE and manifest_private(d.db)==fixture and ox_manifest(stores["oxigraph"])==ox
    guard.record("final",info=post,source_unchanged=True,physical_unchanged=True,exact_samples=4*2*2*a.samples,exact_warm=32)

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ("triplebit","oxigraph","jena","scratch","output","logs"):parser.add_argument("--"+key,required=True,type=Path)
    parser.add_argument("--samples",choices=(0,50),type=int,default=50)
    a=parser.parse_args();a.logs.mkdir();assert shutil.disk_usage(a.scratch).free>=MIN_FREE
    with a.output.open("x") as out,TemporaryDirectory(prefix="reference-client-phases-",dir=a.scratch) as scratch:
        execute(a,Path(scratch),a.logs,out)
