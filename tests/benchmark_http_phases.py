"""Private stage diagnosis for exact existing persistent protocol/HTTP reads.

Requires the temporary CLI build with TB_HTTP_PHASE_DIAGNOSTIC and the
unchanged Python server through http_phase_diagnostic_server.py. Sequential
synthetic requests only. Same exact fixture and query text through native
Q frame, HTTP JSON and HTTP TSV, with uninstrumented HTTP JSON control;
stage timings are overlapping spans and
must not be added/subtracted as separate median workloads. Not a product
performance comparison or a request profiler for live data.
"""
import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager, ExitStack
from itertools import permutations
import io
import json
import os
from pathlib import Path
import signal
import shutil
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns, monotonic, sleep
from urllib.error import URLError
from urllib.request import ProxyHandler, Request, build_opener

from benchmark_reference_reads import CASES, NS, data_file
from bsbm_reads import XSD, COUNT_QUERY, result
from lubm_scale import digest, run
from triplebit_http.results import encode_bindings

ROOT=Path(__file__).resolve().parents[1]
QUERY={
    "point":CASES["point"],"properties":CASES["properties"],
    "three_hop":CASES["three_hop"],"numeric_42":CASES["numeric_join"],
    "category_pair":f"SELECT ?s ?v WHERE {{ ?s <{NS}category> <{NS}group:42> . ?s <{NS}value> ?v }}",
    "group_count":CASES["group_count"],
}
JSON_MEDIA="application/sparql-results+json"
TSV_MEDIA="text/tab-separated-values"
MODES=("native_frame","http_json","http_tsv","http_plain_json")
NATIVE_FIELDS=("pid","sequence","frame_body_ns","parse_ns","view_ns","deadline_ns",
               "query_ns","profile_ns","profile_output_ns","profile_project_ns",
               "native_response_ns","native_total_ns","native_result_bytes","profile_rows")

def uri(s):return ("uri",NS+s)
def integer(i):return ("literal",str(i),XSD+"integer","")
def txt(s):return ("literal",s,XSD+"string","")
def bag(columns,rows):return tuple(columns),Counter(rows),None

def expected(n):
    return {
        "point":bag(("value",),[(integer(42),)]),
        "properties":bag(("name","value","peer","tag"),[(txt("item 42"),integer(42),uri("item:43"),uri("tag:3"))]),
        "three_hop":bag(("target","value"),[(uri("item:45"),integer(45))]),
        "numeric_42":bag(("other","value"),((uri(f"item:{i}"),integer(i%997))
                      for i in range(42,n,64) if i!=42 and -58<i%997<142)),
        "category_pair":bag(("s","v"),((uri(f"item:{i}"),integer(i%997)) for i in range(42,n,64))),
        "group_count":bag(("category","n"),((uri(f"group:{i}"),integer(len(range(i,n,64)))) for i in range(64))),
        "count":bag(("count",),[(integer(n*4+(n+1)//2),)]),
    }

def decoded(payload,media):
    if media==TSV_MEDIA:
        buf=io.BytesIO()
        encode_bindings(io.BytesIO(payload),buf,16*1024*1024)
        return json.loads(buf.getvalue())
    assert media==JSON_MEDIA,media
    return json.loads(payload)

@contextmanager
def http_server(binary,snapshot,log_path,instrumented=True):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port=sock.getsockname()[1]
    base=f"http://127.0.0.1:{port}"
    opener=build_opener(ProxyHandler({}))
    env={**os.environ,"PYTHONPATH":str(ROOT/"python")}
    with log_path.open("wb") as log:
        entry=[str(ROOT/"tests/http_phase_diagnostic_server.py")] if instrumented else ["-m","triplebit_http.server"]
        p=subprocess.Popen([sys.executable,*entry,
                            str(snapshot),"--binary",str(binary),"--workers","1","--memory-mib","64",
                            "--timeout-ms","30000","--port",str(port)],stdout=log,stderr=subprocess.STDOUT,
                           env=env,start_new_session=True)
        try:
            until=monotonic()+60
            while p.poll() is None and monotonic()<until:
                try:
                    with opener.open(base+"/v1/metrics",timeout=1) as r:r.read()
                    break
                except (URLError,TimeoutError):sleep(.05)
            else:raise RuntimeError("diagnostic HTTP server failed readiness")
            yield base+"/v1/sparql",opener
        finally:
            if p.poll() is None:
                os.killpg(p.pid,signal.SIGTERM)
                try:p.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    os.killpg(p.pid,signal.SIGKILL);p.wait()

@contextmanager
def direct_worker(binary,snapshot,log_path):
    with log_path.open("wb") as log:
        p=subprocess.Popen([str(binary),"protocol-worker",str(snapshot),"--memory-mib","64",
                            "--timeout-ms","30000"],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=log)
        try:
            yield p
            p.stdin.close()
            assert p.wait(timeout=15)==0
        finally:
            if p.poll() is None:
                p.kill();p.wait()

def direct(p,query,truth):
    body=query.encode()
    t0=perf_counter_ns()
    p.stdin.write(b"Q "+str(len(body)).encode()+b"\n"+body)
    p.stdin.flush()
    header=p.stdout.readline(192).split()
    th=perf_counter_ns()
    assert len(header)==6 and header[0]==b"OK",header
    size=int(header[-1])
    assert 0<=size<=16*1024*1024
    payload=p.stdout.read(size)
    tb=perf_counter_ns()
    assert len(payload)==size
    actual=decoded(payload,header[1].decode())
    td=perf_counter_ns()
    assert result(actual)==truth
    return dict(client_header_ns=th-t0,client_body_ns=tb-th,client_decode_ns=td-tb,
                client_wire_ns=tb-t0,client_total_ns=td-t0,client_response_bytes=size,pid=p.pid)

def http(url,opener,query,truth,request_id,media):
    req=Request(url,data=query.encode(),headers={"Content-Type":"application/sparql-query",
        "Accept":media,"Connection":"close","X-TripleBit-Query-ID":request_id})
    t0=perf_counter_ns()
    with opener.open(req,timeout=60) as r:
        th=perf_counter_ns()
        assert r.status==200 and r.headers.get_content_type()==media
        payload=r.read(16*1024*1024+1)
        tb=perf_counter_ns()
        assert len(payload)<=16*1024*1024 and len(payload)==int(r.headers["Content-Length"])
    actual=decoded(payload,media)
    td=perf_counter_ns()
    assert result(actual)==truth
    return dict(client_header_ns=th-t0,client_body_ns=tb-th,client_decode_ns=td-tb,
                client_wire_ns=tb-t0,client_total_ns=td-t0,client_response_bytes=len(payload),
                request_id=request_id)

def traces(path):
    cpp=[]
    py={}
    for line in path.read_text(errors="replace").splitlines():
        if line.startswith("TB_NATIVE_PHASE "):
            fields=line.split()[1:]
            assert len(fields)==len(NATIVE_FIELDS),(path,line)
            cpp.append(dict(zip(NATIVE_FIELDS,map(int,fields))))
        elif line.startswith("TB_HTTP_PHASE "):
            item=json.loads(line[len("TB_HTTP_PHASE "):])
            assert item["request_id"] not in py
            py[item["request_id"]]=item
    return cpp,py

def paired(work,base,binary,n,samples,warmup,out,rounds=(0,1)):
    source=work/"data.nt"; snapshot=work/"snapshot.tb"
    assert data_file(source,n)==n*4+(n+1)//2
    run(base,"build",source,snapshot)
    manifest=digest(source),digest(snapshot)
    oracle=expected(n)
    for r in rounds:
        records=[]
        http_log=work/f"http-{r}.log"; direct_log=work/f"direct-{r}.log"; plain_log=work/f"plain-{r}.log"
        sequence=0
        dseq=0
        def query(mode,name,text,warm):
            nonlocal sequence,dseq
            sequence+=1
            if mode=="native_frame":
                dseq+=1
                values=direct(worker,text,oracle[name])
                values["sequence"]=dseq
            else:
                request_id=f"phase-{n}-{r}-{sequence}"
                target_url,target_opener=(plain_url,plain_opener) if mode=="http_plain_json" else (url,opener)
                values=http(target_url,target_opener,text,oracle[name],request_id,
                            TSV_MEDIA if mode=="http_tsv" else JSON_MEDIA)
            records.append(dict(kind="count" if name=="count" else "warmup" if warm else "diagnostic",
                                items=n,round=r,shape=name,mode=mode,index=sequence,client=values))
        orders=list(permutations(MODES if r==0 else tuple(reversed(MODES))))
        with ExitStack() as stack:
            if r==0:
                worker=stack.enter_context(direct_worker(binary,snapshot,direct_log))
                url,opener=stack.enter_context(http_server(binary,snapshot,http_log))
                plain_url,plain_opener=stack.enter_context(http_server(base,snapshot,plain_log,False))
            else:
                plain_url,plain_opener=stack.enter_context(http_server(base,snapshot,plain_log,False))
                url,opener=stack.enter_context(http_server(binary,snapshot,http_log))
                worker=stack.enter_context(direct_worker(binary,snapshot,direct_log))
            for mode in MODES:query(mode,"count",COUNT_QUERY.decode(),True)
            for i in range(samples+warmup):
                for shape,text in QUERY.items():
                    for mode in orders[i%len(orders)]:query(mode,shape,text,i<warmup)
            for mode in MODES:query(mode,"count",COUNT_QUERY.decode(),True)
        dc,dp=traces(direct_log); hc,hp=traces(http_log)
        assert not dp
        direct_map={x["sequence"]:x for x in dc}
        hgroup=defaultdict(list)
        for x in hc:hgroup[x["pid"]].append(x)
        hseq=Counter()
        assert len(hgroup)==1,"warm serial HTTP should have one native protocol process"
        assert len(direct_map)==dseq
        assert len(hp)==sum(x["mode"] in ("http_json","http_tsv") for x in records)
        for x in records:
            if x["mode"]=="native_frame":
                actual=direct_map[x["client"]["sequence"]]
                assert actual["pid"]==x["client"]["pid"]
                x["native"]=actual
            elif x["mode"]!="http_plain_json":
                py=hp[x["client"]["request_id"]]
                pid=py["child_pid"]
                ix=hseq[pid]
                hseq[pid]+=1
                actual=hgroup[pid][ix]
                assert actual["sequence"]==ix+1
                assert py["child_created"]==int(ix==0),py
                x["http"]=py
                x["native"]=actual
            if "native" in x:
                assert x["native"]["profile_rows"]==sum(oracle[x["shape"]][1].values())
            if x["kind"]=="diagnostic":out.write(json.dumps(x)+"\n")
        assert hseq==Counter({pid:len(stages) for pid,stages in hgroup.items()})
        assert (digest(source),digest(snapshot))==manifest
        out.write(json.dumps(dict(kind="setup",items=n,round=r,input_sha256=manifest[0],snapshot_sha256=manifest[1],
            baseline_cli_sha256=digest(base),diagnostic_cli_sha256=digest(binary),verified_requests=len(records),
            worker_pid=next(iter(hgroup)),child_launches=sum(v["child_created"] for v in hp.values())))+"\n")
        out.flush()
        print(f"{n} order {r}: {len(records)} exact requests across same persistent native frames/HTTP stages",flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("base",type=Path);p.add_argument("diagnostic",type=Path)
    p.add_argument("--items",type=int,nargs="+",default=[65536,222222])
    p.add_argument("--samples",type=int,default=20);p.add_argument("--warmup",type=int,default=3)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--rounds",type=int,nargs="+",choices=(0,1),default=[0,1])
    p.add_argument("--failure-logs",type=Path)
    a=p.parse_args()
    assert min(a.items)>=1024 and a.samples>=1 and a.warmup>=1
    with a.output.open("x") as out:
        for n in a.items:
            with TemporaryDirectory(prefix="tb-http-phases-") as tmp:
                try:
                    paired(Path(tmp),a.base.resolve(),a.diagnostic.resolve(),n,a.samples,a.warmup,out,a.rounds)
                except BaseException:
                    if a.failure_logs:
                        a.failure_logs.mkdir(parents=True,exist_ok=True)
                        for log in Path(tmp).glob("*.log"):
                            shutil.copy2(log,a.failure_logs/f"{n}-{log.name}")
                    raise

if __name__=="__main__":main()
