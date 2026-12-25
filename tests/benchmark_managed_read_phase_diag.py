"""Frozen synthetic managed disk Q and HTTP read phase diagnostic; no product changes."""
import argparse, json, os, sqlite3, subprocess, re, sys, shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import contextmanager, ExitStack, closing
from hashlib import sha256
from time import perf_counter_ns, monotonic, sleep
from urllib.request import build_opener, ProxyHandler
from benchmark_current_reference_business import (fixed_business_queries,business_truth,Guard,proc_rss,manifest_private,decode,ROOT,TB_SHA)
from benchmark_named_optional_seed import Paired,tsv
from business_workload_model import p,entity,SHIPPING,typed_bag,term_uri,term_int
from business_workload_pilot import signature
from managed_http_pilot import MIB,digest,MIN_FREE
from bsbm_reads import fetch

NATIVE_MODES={
    "full":[],
    "default_scope":["scope-default-reads"],
    "stock":["scope-default-reads","reuse-default-reads"],
    "both_scope":["scope-default-reads","scope-named-reads"],
    "both_reuse":["scope-default-reads","reuse-default-reads","scope-named-reads","reuse-named-reads"],
}
HTTP_MODES=("stock","both_scope","both_reuse")
FIELDS="body parse scope open pin graph layout query response total bytes rows profile output pins graphs layouts wal".split()

def read_phases(log):
    output=[]
    for line in log.read_text().splitlines():
        if not line.startswith("TB_MANAGED_READ_DIAG "):continue
        _,pid,seq,route,*values=line.split()
        assert len(values)==len(FIELDS)
        d=dict(zip(FIELDS,map(int,values)));d.update(pid=int(pid),seq=int(seq),route=route)
        assert d["pins"]==1 and d["graphs"]==d["layouts"] and d["wal"]==0,d
        assert d["layout"]<=d["graph"] and d["graph"]+d["pin"]<=d["open"],d
        assert sum(d[k] for k in ("body","parse","scope","open","query","response"))<=d["total"],d
        output.append(d)
    return output

@contextmanager
def process(args,log,work,env,server=False):
    with log.open("xb") as stream:
        proc=subprocess.Popen(args,cwd=work,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=stream,env=env,start_new_session=True)
        try:yield proc
        finally:
            proc.stdin.close()
            if server and proc.poll() is None:os.killpg(proc.pid,15)
            try:proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid,15)
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:os.killpg(proc.pid,9);proc.wait()
            proc.stdout.close()

def native_call(proc,q,truth):
    body=q.encode();start=perf_counter_ns()
    proc.stdin.write(b"Q "+str(len(body)).encode()+b"\n"+body);proc.stdin.flush()
    header=proc.stdout.readline(192).split();assert len(header)==6 and header[0]==b"OK" and header[1]==b"text/tab-separated-values",header
    n=int(header[-1]);assert n<=16*MIB
    raw=proc.stdout.read(n);elapsed=perf_counter_ns()-start
    assert len(raw)==n and tsv(raw,truth)==truth
    return elapsed,n

def http_call(opener,url,q,truth,identifier):
    from urllib.request import Request
    req=Request(url+"/v1/sparql",data=q.encode(),headers={"Content-Type":"application/sparql-query","Accept":"application/sparql-results+json","X-TB-Socket-Diagnostic":identifier},method="POST")
    started=perf_counter_ns()
    with opener.open(req,timeout=12) as response:
        assert response.status==200
        raw=response.read(16*MIB+1)
    elapsed=perf_counter_ns()-started
    assert len(raw)<=16*MIB and decode(json.loads(raw),truth[2] is not None)==truth
    return elapsed,len(raw)

def execute(args,work,out,logs):
    g=Guard(work,logs,out)
    stock,diag=args.stock.resolve(),args.diag.resolve()
    assert digest(stock)==TB_SHA and digest(diag)!=TB_SHA
    assert os.sched_getaffinity(0)=={4,5,6,7}
    g.record("manifest",stock_sha256=digest(stock),diag_sha256=digest(diag),source=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),modes=NATIVE_MODES,http_modes=HTTP_MODES,cpu=sorted(os.sched_getaffinity(0)),samples=args.samples,warm=2)
    d=Paired(stock,diag,work,logs,out);d.deadline=g.until
    model,src,version,head=d.prepare()
    qs=fixed_business_queries();ts=business_truth(model)
    qs["named_only"]=f"SELECT ?shipment ?sent WHERE {{ GRAPH <{SHIPPING}> {{ ?shipment {p('forLine')} {entity('line',52)} ; {p('shippedQuantity')} ?sent }} }}"
    with closing(sqlite3.connect(model.path)) as db:
        ts["named_only"]=typed_bag(("shipment","sent"),((term_uri("shipment",i),term_int(q)) for i,q in db.execute("SELECT id,qty FROM shipment WHERE line=52")))
    model.db.close()
    assert sum(ts["named_only"][1].values())==2
    info=d.info();assert info["version"]==version and all(row["wal_segments"]==0 for row in info["graphs"]),info
    physical=manifest_private(d.db)
    g.record("preflight",info=info,physical=physical,source_sha256=digest(src),queries={k:dict(query=q,sha256=sha256(q.encode()).hexdigest(),result=signature(ts[k]),rows=sum(ts[k][1].values())) for k,q in qs.items()})
    env={**os.environ,"LC_ALL":"C.UTF-8","MALLOC_ARENA_MAX":"2","PYTHONPATH":str(ROOT/"python")}
    limit=["prlimit",f"--as={512*MIB}:{512*MIB}","--"]
    # Jena reference for ninth case; original eight independently already pinned exact.
    jena=args.jena.resolve()
    jenv={**env,"JVM_ARGS":"-Xmx256m -XX:ActiveProcessorCount=2","TZ":"UTC"}
    for k in ("JAVA_TOOL_OPTIONS","JDK_JAVA_OPTIONS","_JAVA_OPTIONS"):jenv.pop(k,None)
    tdb=work/"jena";g.command("jena-load",[jena/"tdb2.tdbloader","--loc",tdb,src],env=jenv,rss_cap=512*MIB)
    for k,q in qs.items():
        path=work/"query.rq";path.write_text(q)
        raw=g.command("jena-"+k,[jena/"tdb2.tdbquery","--loc",tdb,"--query",path,"--results=JSON"],env=jenv,rss_cap=512*MIB)
        assert decode(json.loads(raw),ts[k][2] is not None)==ts[k]
    g.record("jena_exact",cases=9)
    # Native traced five modes, same requests across both reverse orders.
    # Stock uninstrumented direct control only for same stock route.
    modes=[(m,"diag") for m in NATIVE_MODES]+[("stock","plain")]
    opener=build_opener(ProxyHandler({}))
    for transport,arms in (("native",modes),("http",[(m,v) for m in HTTP_MODES for v in ("plain","diag")])):
        for order in range(2):
            startup=arms if order==0 else arms[::-1]
            records={arm:[] for arm in startup};peaks={arm:0 for arm in startup}
            with ExitStack() as stack:
                running={};paths={}
                for mode,variant in startup:
                    arm=(mode,variant); label=f"{transport}-{order}-{mode}-{variant}"
                    log=logs/(label+".log");paths[arm]=log
                    binary=diag if variant=="diag" else stock
                    if transport=="native":
                        cmd=limit+[str(binary),"dataset-protocol-worker",str(d.db),*["--"+x for x in NATIVE_MODES[mode]],"--memory-mib","8","--timeout-ms","10000","--graph-memory-mib","8"]
                        running[arm]=(stack.enter_context(process(cmd,log,work,env)),None)
                    else:
                        if variant=="diag":
                            # The server discards child stderr normally. A private
                            # executable wrapper redirects only its diagnostics.
                            wrapper=work/(label+".sh")
                            wrapper.write_text(f'#!/bin/sh\nexec "{binary}" "$@" 2>>"{log.with_suffix(".native")}"\n')
                            wrapper.chmod(0o700);binary=wrapper
                            entry=[sys.executable,str(ROOT/"tests/selective_socket_diagnostic_server.py")]
                        else:entry=[sys.executable,"-m","triplebit_http.server"]
                        cmd=limit+entry+[str(d.db),"--binary",str(binary),"--port","0","--dataset","--dataset-disk-reads",*["--dataset-"+x for x in NATIVE_MODES[mode]],"--memory-mib","8","--timeout-ms","10000","--workers","1"]
                        proc=stack.enter_context(process(cmd,log,work,env,server=True))
                        url=proc.stdout.readline().decode().strip();assert re.fullmatch(r"http://127\.0\.0\.1:[0-9]+",url),url
                        running[arm]=(proc,url)
                for i in range(args.samples+2):
                    for k,q in qs.items():
                        for arm in (startup if i%2==0 else startup[::-1]):
                            g.remaining()
                            proc,url=running[arm]
                            identity=sha256(f"{transport}/{order}/{arm}/{i}/{k}".encode()).hexdigest()[:32]
                            if url:ns,n=http_call(opener,url,q,ts[k],identity)
                            else:ns,n=native_call(proc,q,ts[k])
                            record=dict(transport=transport,order=order,mode=arm[0],variant=arm[1],shape=k,index=i-2,warm=i<2,wire=ns,bytes=n,result=signature(ts[k]),id=identity)
                            records[arm].append(record);g.record("sample",**record)
                    g.disk()
                    for arm,(proc,_) in running.items():
                        peaks[arm]=max(peaks[arm],proc_rss(proc));assert peaks[arm]<=512*MIB,peaks
                    assert sum(peaks.values())<=1024*MIB,peaks
            for arm,recs in records.items():
                if arm[1]!="diag":continue
                path=paths[arm]
                phases=read_phases(path if transport=="native" else path.with_suffix(".native"))
                assert len(phases)==len(recs),(transport,arm,len(phases),len(recs))
                if transport=="http":
                    traces={}
                    for line in path.read_text().splitlines():
                        if "TB_SOCKET_DIAG " in line:
                            obs=json.loads(line.split("TB_SOCKET_DIAG ",1)[1]);traces[obs["id"]]=obs
                    assert len(traces)==len(recs),(len(traces),len(recs))
                for rec,phase in zip(recs,phases):
                    if transport=="http":
                        obs=traces[rec["id"]];assert obs["child_pid"]==phase["pid"]
                        g.record("phase",**rec,native=phase,socket=obs)
                    else:g.record("phase",**rec,native=phase)
            g.record("resources",transport=transport,order=order,peak={str(k):v for k,v in peaks.items()},disk=g.disk_peak)
    post=d.info();_,actual=d.export("final",version)
    assert post==info and actual==(158625,"f1d29bec0564d0bbbbfb511511f6304f3730bed2864da04bdc5bc187edca9855")
    assert manifest_private(d.db)==physical and digest(d.db/"HEAD")==head
    g.record("final",info=post,head_sha256=head,source_unchanged=True,physical_unchanged=True)

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ("stock","diag","jena","scratch","output","logs"):parser.add_argument("--"+key,type=Path,required=True)
    parser.add_argument("--samples",type=int,choices=(0,30),default=30)
    args=parser.parse_args()
    args.logs.mkdir(); assert shutil.disk_usage(args.scratch).free>=MIN_FREE
    with args.output.open("x") as out,TemporaryDirectory(prefix="managed-read-phase-",dir=args.scratch) as w:
        execute(args,Path(w),out,args.logs)
