"""Paired targeted named OPTIONAL optimization against frozen fictional seed.

Uses original diagnostic's predeclared anchors and exact Jena/SQLite signatures.
Profile phase checks both binaries; optional timing mode runs the same serial
native Q/loopback HTTP requests interleaved in two reversed startup orders.
No business user data, writes, downloads, or throughput claim.
"""
import argparse
from collections import Counter
from contextlib import closing, contextmanager, ExitStack
from hashlib import sha256
import gzip
import io
import http.client
import json
import os
from pathlib import Path
import re
import signal
import shutil
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic,perf_counter_ns,sleep
from urllib.parse import urlsplit

import psutil
from business_named_optional_diagnostic import anchors,cases,Diagnostic,BASE,NATIVE,SOURCE,SEED
from business_workload_model import Model,CATALOG,SHIPPING,AUDIT,p,entity,typed_bag,term_int
from business_workload_pilot import decoded,signature,JSON_RESULTS
from managed_http_pilot import MIB,CLI_CAP,MIN_FREE,RSS_CAP,DISK_CAP,digest,sorted_hash
from triplebit_http.results import encode_bindings

ROOT=Path(__file__).resolve().parents[1]
CAND="7ba39ceb1af1ebe87e4948347092bf3faa17e24fcbd9ebf74fb4938d16b34f19"


def tsv(payload, truth, header=True):
    if not header:payload="\t".join("?"+c for c in truth[0]).encode()+b"\n"+payload
    out=io.BytesIO();encode_bindings(io.BytesIO(payload),out,16*MIB)
    return decoded(out.getvalue(),truth[2] is not None)


def counts(profile):
    values=dict(re.findall(r"\b([a-z_]+)=([0-9]+)",profile))
    return {k:int(values.get(k,0)) for k in ("query_elapsed_ns","bgp_subplans","bgp_rows","algebra_scan_opens","algebra_scan_rows","algebra_scan_chunks","algebra_disk_reads","decoded_bytes","optional_matches","optional_fallbacks")}


class Paired(Diagnostic):
    def __init__(self,baseline,candidate,work,logs,out):
        super().__init__(baseline,None,work,logs,out,"4-7")
        self.baseline=baseline;self.candidate=candidate
        self.deadline=monotonic()+360

    def prepare(self):
        model=Model(self.work,4096)
        paths,source,counts_=model.seed()
        assert digest(source)==SOURCE and sum(counts_.values())==158625
        self.cli("dataset-create",self.db)
        self.cli("dataset-update",self.db,"-",body=(" ; ".join(f"CREATE GRAPH <{g}>" for g in (CATALOG,SHIPPING,AUDIT))).encode())
        script="BEGIN GRAPH EDITS\n"+"".join(f"INSERT {'DEFAULT' if g is None else '<'+g+'>'} {paths[g].name}\n" for g in (None,CATALOG,SHIPPING))+"COMMIT\n"
        self.cli("dataset-transaction",self.db,"-","--graph-memory-mib","8",body=script.encode())
        self.cli("dataset-checkpoint",self.db,"--memory-mib","8")
        version=self.info()["version"]
        _,actual=self.export("initial",version)
        expected=self.work/"seed.sorted.nq";self.run("sort","-S","16M","-T",self.work,"-o",expected,source)
        assert actual==sorted_hash(expected)==(158625,SEED)
        head=digest(self.db/"HEAD")
        self.record("fixture",source_sha256=SOURCE,sorted_sha256=SEED,rows=158625,version=version,head_sha256=head)
        return model,source,version,head

    def profile(self,model,version,reference):
        selected,by_order=anchors(model)
        assert all(a is not None for _,a in selected)
        verified={(x["label"],x["shape"]):x["result_sha256"] for x in reference if x["kind"]=="reference_exact"}
        originals={(x["label"],x["shape"]):x["query_sha256"] for x in reference if x["kind"]=="profile"}
        assert len(verified)==len(originals)==23
        with closing(sqlite3.connect(model.path)) as oracle:
            for label,anchor in selected:
                for shape,query,truth in cases(model,oracle,anchor,by_order[anchor]):
                    assert verified[label,shape]==signature(truth) and originals[label,shape]==sha256(query.encode()).hexdigest()
                    profiles={}
                    for mode,binary in (("baseline",self.baseline),("candidate",self.candidate)):
                        proc,elapsed=self.bounded([binary,"dataset-profile",self.db,"-","--graph-memory-mib","8",
                                                  "--expect-version",version,"--timeout-ms","10000"],query.encode())
                        got=tsv(proc.stdout,truth,header=False)
                        assert got==truth,(mode,label,shape,signature(got),signature(truth))
                        profile=proc.stderr.decode();profiles[mode]=counts(profile)
                        self.record("profile",mode=mode,label=label,anchor=anchor,shape=shape,rows=sum(truth[1].values()),
                                    result_sha256=signature(truth),cli_ns=elapsed,query_sha256=originals[label,shape],
                                    counters=profiles[mode],profile=profile)
                    a,b=profiles["baseline"],profiles["candidate"]
                    keys=("bgp_rows","algebra_scan_opens","algebra_scan_rows","decoded_bytes","optional_matches","optional_fallbacks")
                    if shape!="optional" or label=="missing_order":assert all(a[k]==b[k] for k in keys),(label,shape,a,b)
                    else:
                        assert b["bgp_rows"]<a["bgp_rows"] and b["algebra_scan_opens"]<a["algebra_scan_opens"] and b["algebra_scan_rows"]<a["algebra_scan_rows"]
                        assert (a["optional_matches"],a["optional_fallbacks"])==(b["optional_matches"],b["optional_fallbacks"])
        self.record("profiles_exact",cases=23,binaries=2,jena_reference=True)

    def timing_cases(self,model,reference):
        selected,by_order=anchors(model);selection=dict(selected)
        specs={}
        with closing(sqlite3.connect(model.path)) as oracle:
            for label in ("missing_order","one_line_split","four_line_mixed","seven_line_mixed_split"):
                anchor=selection[label]
                for shape,query,truth in cases(model,oracle,anchor,by_order[anchor]):
                    if shape=="optional" or (label=="seven_line_mixed_split" and shape in ("mandatory_graph","trace")):
                        specs[label+"/"+shape]=(query,truth)
            for shape,anchor,low in (("range",0,183),("group",0,0),("audit",0,0)):
                q=model.query(shape,anchor,low);truth=model.audit_truth(0) if shape=="audit" else model.sql(oracle,shape,anchor,low)
                specs[shape]=(q,truth)
            line=by_order[selection["seven_line_mixed_split"]][0][0]
            qty=oracle.execute("SELECT qty FROM line WHERE id=?",(line,)).fetchone()[0]
            specs["point"]=(f"SELECT ?qty {{ {entity('line',line)} {p('quantity')} ?qty }}",typed_bag(("qty",),[(term_int(qty),)]))
        self.record("timing_cases",cases={k:{"query":q,"query_sha256":sha256(q.encode()).hexdigest(),"rows":sum(t[1].values()),"result_sha256":signature(t)} for k,(q,t) in specs.items()})
        return specs

    @contextmanager
    def worker(self,binary,label):
        path=self.logdir/(label+".log")
        args=["prlimit",f"--as={512*MIB}:{512*MIB}","--",str(binary),"dataset-protocol-worker",str(self.db),
              "--scope-default-reads","--reuse-default-reads","--memory-mib","8","--timeout-ms","10000","--graph-memory-mib","8"]
        env={**os.environ,"MALLOC_ARENA_MAX":"2"}
        with path.open("wb") as log:
            proc=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=log,env=env,start_new_session=True)
            success=False
            try:
                yield proc
                success=True
            finally:
                proc.stdin.close()
                try:proc.wait(timeout=5)
                except subprocess.TimeoutExpired:os.killpg(proc.pid,signal.SIGKILL);proc.wait()
                proc.stdout.close()
                if success:assert proc.returncode==0,(label,proc.returncode)

    def native(self,proc,query,truth):
        raw=query.encode();started=perf_counter_ns()
        proc.stdin.write(b"Q "+str(len(raw)).encode()+b"\n"+raw);proc.stdin.flush()
        line=proc.stdout.readline(192);parts=line.split();assert len(parts)==6 and parts[0]==b"OK",line
        n=int(parts[-1]);assert n<=16*MIB and parts[1]==b"text/tab-separated-values",line
        payload=proc.stdout.read(n);elapsed=perf_counter_ns()-started
        assert len(payload)==n and tsv(payload,truth)==truth
        return elapsed,len(payload)

    @contextmanager
    def http_service(self,binary,label):
        # Both arms read the same immutable managed catalog; no updates are
        # enabled in this isolated serial latency contrast. Match the graph
        # workspace/scope/reuse and transport path used in the workload.
        args=["prlimit",f"--as={512*MIB}:{512*MIB}","--",os.sys.executable,"-m","triplebit_http.server",str(self.db),
              "--binary",str(binary),"--port","0","--dataset","--dataset-disk-reads","--dataset-scope-default-reads",
              "--dataset-reuse-default-reads","--memory-mib","8","--timeout-ms","10000","--workers","5","--queue-size","2","--auth-config",str(self.config)]
        path=self.logdir/(label+".log");env={**os.environ,"PYTHONPATH":str(ROOT/"python"),"MALLOC_ARENA_MAX":"2"}
        with path.open("wb") as log:
            proc=subprocess.Popen(args,stdout=log,stderr=subprocess.STDOUT,env=env,start_new_session=True)
            try:
                until=monotonic()+15
                while proc.poll() is None and monotonic()<until:
                    url=next((line.strip() for line in path.read_text(errors="replace").splitlines() if re.fullmatch(r"http://127\.0\.0\.1:[0-9]+",line.strip())),None)
                    if url:break
                    sleep(.025)
                else:raise RuntimeError("HTTP startup failed")
                yield url,proc
            finally:
                if proc.poll() is None:
                    os.killpg(proc.pid,signal.SIGTERM)
                    try:proc.wait(timeout=3)
                    except subprocess.TimeoutExpired:os.killpg(proc.pid,signal.SIGKILL);proc.wait()

    def http(self,endpoint,query,truth):
        url,_=endpoint
        status,headers,raw,elapsed=self.request(url,"POST","/v1/sparql","read",body=query.encode(),headers={"Content-Type":"application/sparql-query","Accept":JSON_RESULTS})
        assert status==200 and headers.get_content_type()==JSON_RESULTS and decoded(raw,truth[2] is not None)==truth,(status,raw[:512])
        return elapsed,len(raw)

    def rss(self,processes):
        total=0;seen=set()
        for proc in processes:
            try:
                root=psutil.Process(proc.pid)
                for child in [root,*root.children(recursive=True)]:
                    if child.pid not in seen:
                        seen.add(child.pid)
                        try:total+=child.memory_info().rss
                        except psutil.NoSuchProcess:pass
            except psutil.NoSuchProcess:pass
        assert total<=RSS_CAP,("paired sampled RSS guard",total)
        self.disk();self.remaining()
        return total

    def timing(self,model,reference,samples,warmup,controls_only=False):
        specs=self.timing_cases(model,reference)
        if controls_only:
            specs={name:case for name,case in specs.items() if not name.endswith("/optional")}
            assert set(specs)=={"seven_line_mixed_split/mandatory_graph","seven_line_mixed_split/trace","range","group","audit","point"}
            self.record("control_schedule",shapes=list(specs),samples=samples,warmup=warmup)
        for transport in ("native","http"):
            for order,arms in enumerate((("baseline","candidate"),("candidate","baseline"))):
                binaries={"baseline":self.baseline,"candidate":self.candidate}
                peak=0
                with ExitStack() as stack:
                    endpoints={mode:stack.enter_context(self.worker(binaries[mode],f"{transport}-{order}-{mode}") if transport=="native" else self.http_service(binaries[mode],f"{transport}-{order}-{mode}")) for mode in arms}
                    procs=[endpoints[mode] if transport=="native" else endpoints[mode][1] for mode in arms]
                    for index in range(warmup+samples):
                        for shape,(query,truth) in specs.items():
                            for mode in (arms if index%2==0 else arms[::-1]):
                                self.remaining()
                                method=self.native if transport=="native" else self.http
                                elapsed,size=method(endpoints[mode],query,truth)
                                self.record("sample",transport=transport,order=order,mode=mode,shape=shape,index=index,warm=index<warmup,
                                            wire_ns=elapsed,response_bytes=size,result_sha256=signature(truth))
                            peak=max(peak,self.rss(procs))
                self.record("timing_resources",transport=transport,order=order,sampled_peak_rss=peak,
                            disk_peak=self.disk_peak,free_min=self.disk_free_min)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("baseline",type=Path);p.add_argument("candidate",type=Path)
    p.add_argument("--reference",type=Path,required=True);p.add_argument("--scratch",type=Path,required=True);p.add_argument("--output",type=Path,required=True);p.add_argument("--logs",type=Path,required=True)
    p.add_argument("--timing",action="store_true");p.add_argument("--controls-only",action="store_true");p.add_argument("--samples",type=int,default=20);p.add_argument("--warmup",type=int,default=2)
    a=p.parse_args();base=a.baseline.resolve();candidate=a.candidate.resolve();assert digest(base)==NATIVE and digest(candidate)==CAND
    assert 1<=a.warmup<=4 and (a.timing and a.samples==100 if a.controls_only else 2<=a.samples<=20)
    with gzip.open(a.reference,"rt") if a.reference.suffix==".gz" else a.reference.open() as f:reference=[json.loads(line) for line in f]
    assert any(x["kind"]=="final" and x["exact_cases"]==23 for x in reference)
    dest=a.scratch.resolve();assert dest.is_dir() and shutil.disk_usage(dest).free>=MIN_FREE
    a.logs.mkdir(parents=True,exist_ok=False)
    def timeout(*_):raise TimeoutError("paired diagnostic 360s guard")
    signal.signal(signal.SIGALRM,timeout);signal.alarm(360)
    with a.output.open("x") as out,TemporaryDirectory(prefix="tb-named-optional-paired-",dir=dest) as temp:
        d=Paired(base,candidate,Path(temp),a.logs,out)
        d.record("setup",baseline_sha256=NATIVE,candidate_sha256=CAND,reference_sha256=digest(a.reference),cpus=sorted(os.sched_getaffinity(0)),
                 timing=a.timing,controls_only=a.controls_only,samples=a.samples,warmup=a.warmup,native_workspace_mib=8,process_as_mib=512,sampled_pair_rss_guard_mib=512,whole_guard_s=360)
        try:
            model,source,version,head=d.prepare()
            try:
                if not a.timing:d.profile(model,version,reference)
                else:d.timing(model,reference,a.samples,a.warmup,a.controls_only)
                assert digest(d.db/"HEAD")==head and digest(source)==SOURCE
                d.record("final",source_unchanged=True,head_unchanged=True,disk_peak=d.disk_peak,free_min=d.disk_free_min)
            finally:model.db.close()
        except BaseException as error:d.record("failed",exception=type(error).__name__,detail=str(error)[:1000]);raise
    signal.alarm(0);print("paired named OPTIONAL exact",flush=True)


if __name__=="__main__":main()
