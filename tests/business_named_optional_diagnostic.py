"""Source-only hypothesis test: same fictional seed, named OPTIONAL vs mandatory GRAPH.

Uses exact independently generated model, frozen seed hash and bounded CLI
profile on a managed disk snapshot. Jena is an untimed independent oracle
from a previously verified local archive; no downloads or actual business data.
The profile emits complete results and actual per-query counters, not estimates
alone. No candidate/product change or HTTP throughput claim.
"""
import argparse
from collections import Counter
from contextlib import closing
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import re
import resource
import shutil
import signal
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic, perf_counter_ns, sleep

import psutil
from benchmark_reference_three_arm import verify_jena, JENA_ARCHIVE_SHA
from business_workload_model import Model, CATALOG, SHIPPING, AUDIT, p, entity, typed_bag
from business_workload_pilot import decoded, signature
from managed_http_pilot import Pilot, CLI_CAP, MIB, RSS_CAP, MIN_FREE, digest, sorted_hash
from triplebit_http.results import encode_bindings

ROOT=Path(__file__).resolve().parents[1]
BASE="3c17d2d8947218ba79b3313ce50b2def029125f0"
NATIVE="bcfe3a08e723784ebfd2d941129ab19f5d3b1cf409addbdf7c4facf32be6631f"
SEED="f1d29bec0564d0bbbbfb511511f6304f3730bed2864da04bdc5bc187edca9855"
SOURCE="b95b95e8b5687328b52a29921d57f2e121bd9fb2292917df2fc8188688c72f3d"


def anchors(model):
    # Choose the smallest distinct original *scheduled* OPTIONAL anchor in
    # each predeclared structural class, never by prior measured latency.
    scheduled=sorted({anchor for lane in range(4) for index in range(300)
                      for shape,anchor,_ in [model.parameters(lane,index)] if shape=="shipping"})
    by_order={}
    for order in scheduled:
        line_rows=list(model.db.execute("SELECT l.id,COUNT(s.id) FROM line l LEFT JOIN shipment s ON s.line=l.id WHERE l.order_id=? GROUP BY l.id ORDER BY l.id",(order,)))
        by_order[order]=line_rows
    predicates=(
        ("missing_order",lambda rows:not rows),
        ("one_line_no_shipment",lambda rows:len(rows)==1 and rows[0][1]==0),
        ("one_line_single",lambda rows:len(rows)==1 and rows[0][1]==1),
        ("one_line_split",lambda rows:len(rows)==1 and rows[0][1]==2),
        ("four_line_mixed",lambda rows:len(rows)==4 and 0 in [n for _,n in rows] and any(n>0 for _,n in rows)),
        ("seven_line_mixed_split",lambda rows:len(rows)==7 and 0 in [n for _,n in rows] and 2 in [n for _,n in rows]),
    )
    return [(label,next((i for i,rows in by_order.items() if pred(rows)),None)) for label,pred in predicates],by_order


def cases(model, oracle, anchor, lines):
    expected=model.sql(oracle,"shipping",anchor,0)
    original=model.query("shipping",anchor,0)
    # Same left three patterns, one mandatory named GRAPH instead of
    # OPTIONAL: remove only the left-join wrapper, not query data.
    # Explicit construction avoids relying on parser interpretation of braces.
    mandatory=f"SELECT ?line ?sku ?qty ?shipment ?sent WHERE {{ ?line {p('ofOrder')} {entity('order',anchor)} ; {p('sku')} ?sku ; {p('quantity')} ?qty . GRAPH <{SHIPPING}> {{ ?shipment {p('forLine')} ?line ; {p('shippedQuantity')} ?sent }} }}"
    matched=[row for row,n in expected[1].items() for _ in range(n) if row[3] is not None]
    yield "optional",original,expected
    yield "mandatory_graph",mandatory,typed_bag(expected[0],matched)
    if lines:
        values=" ".join(entity("line",i) for i,_ in lines)
        bound=f"SELECT ?line ?shipment ?sent WHERE {{ VALUES ?line {{ {values} }} GRAPH <{SHIPPING}> {{ ?shipment {p('forLine')} ?line ; {p('shippedQuantity')} ?sent }} }}"
        yield "values_graph",bound,typed_bag(("line","shipment","sent"),((row[0],row[3],row[4]) for row in matched))
    yield "trace",model.query("trace",anchor,0),model.sql(oracle,"trace",anchor,0)


class Diagnostic(Pilot):
    def bounded(self, args, body=None):
        self.remaining();self.disk()
        started=perf_counter_ns()
        proc=subprocess.run(["prlimit",f"--as={CLI_CAP}:{CLI_CAP}","--",*map(str,args)],cwd=self.work,
                            input=body,capture_output=True,env={**os.environ,"LC_ALL":"C"},
                            timeout=min(30,self.remaining()))
        elapsed=perf_counter_ns()-started
        self.disk()
        if proc.returncode:
            self.record("native_failed",exit=proc.returncode,stderr=proc.stderr.decode("utf-8","replace")[-2000:])
            raise RuntimeError(("native diagnostic failed",proc.returncode))
        return proc,elapsed

    def jena(self, args, tag):
        # Jena JVM does not fit native 128MiB virtual-address cap. Separate
        # oracle process with 256MiB heap, 512MiB sampled tree RSS stop, same
        # disk/deadline guard; never concurrent with native profile timing.
        stem=self.work/f"jena-{tag}"
        env={**os.environ,"LC_ALL":"C.UTF-8","TZ":"UTC","JVM_ARGS":"-Xmx256m -XX:ActiveProcessorCount=2"}
        env.pop("JAVA_TOOL_OPTIONS",None);env.pop("JDK_JAVA_OPTIONS",None);env.pop("_JAVA_OPTIONS",None)
        peak=0
        with stem.with_suffix(".out").open("wb") as out,stem.with_suffix(".err").open("wb") as err:
            proc=subprocess.Popen([str(x) for x in args],cwd=self.work,stdout=out,stderr=err,env=env,start_new_session=True)
            until=min(monotonic()+60,self.deadline)
            try:
                while proc.poll() is None:
                    try:
                        root=psutil.Process(proc.pid)
                        children=[root,*root.children(recursive=True)]
                    except psutil.NoSuchProcess:
                        break
                    rss=0
                    for child in children:
                        try:rss+=child.memory_info().rss
                        except psutil.NoSuchProcess:pass
                    peak=max(peak,rss)
                    assert rss<=RSS_CAP,"Jena sampled RSS guard exceeded"
                    assert monotonic()<until,"Jena wall guard exceeded"
                    self.remaining();self.disk();sleep(.1)
            finally:
                if proc.poll() is None:
                    os.killpg(proc.pid,signal.SIGKILL);proc.wait()
        status=proc.returncode
        raw=stem.with_suffix(".out").read_bytes()
        stderr=stem.with_suffix(".err").read_text(errors="replace")
        self.record("jena",tag=tag,exit=status,sampled_rss_peak=peak,stderr=stderr[-1500:])
        assert status==0,(tag,status,stderr[-1500:])
        return raw

    def execute(self, jena_bin):
        model=Model(self.work,4096)
        try:
            paths,source,counts=model.seed()
            assert sum(counts.values())==158625 and digest(source)==SOURCE
            self.cli("dataset-create",self.db)
            self.cli("dataset-update",self.db,"-",body=(" ; ".join(f"CREATE GRAPH <{g}>" for g in (CATALOG,SHIPPING,AUDIT))).encode())
            script="BEGIN GRAPH EDITS\n"+"".join(f"INSERT {'DEFAULT' if g is None else '<'+g+'>'} {paths[g].name}\n" for g in (None,CATALOG,SHIPPING))+"COMMIT\n"
            self.cli("dataset-transaction",self.db,"-","--graph-memory-mib","8",body=script.encode())
            self.cli("dataset-checkpoint",self.db,"--memory-mib","8")
            version=self.info()["version"]
            _,actual=self.export("initial",version)
            expected=self.work/"seed.sorted.nq"
            self.run("sort","-S","16M","-T",self.work,"-o",expected,source)
            assert actual==sorted_hash(expected)==(158625,SEED),actual
            head=digest(self.db/"HEAD")
            self.record("fixture",source_sha256=SOURCE,sorted_sha256=SEED,rows=158625,head_sha256=head,version=version,
                        graph_counts={str(g):n for g,n in counts.items()})
            selected,by_order=anchors(model)
            self.record("anchors",selected=selected,detail={str(anchor):by_order[anchor] for _,anchor in selected if anchor is not None})
            assert all(anchor is not None for _,anchor in selected),selected
            all_cases=[]
            with closing(sqlite3.connect(model.path)) as oracle:
                for label,anchor in selected:
                    for shape,query,truth in cases(model,oracle,anchor,by_order[anchor]):
                        all_cases.append((label,anchor,shape,query,truth))
            # Independent reference built from the exact source once. Jena
            # NQ import need not retain the unused empty audit graph; all
            # selected queries explicitly use only default/catalog/shipping.
            manifest=verify_jena(jena_bin)
            self.record("jena_verified",archive_sha256=JENA_ARCHIVE_SHA,manifest=manifest)
            tdb=self.work/"tdb"
            self.jena([jena_bin/"tdb2.tdbloader","--loc",tdb,source],"load")
            for label,anchor,shape,query,truth in all_cases:
                queryfile=self.work/"query.rq";queryfile.write_text(query,encoding="utf-8")
                payload=self.jena([jena_bin/"tdb2.tdbquery","--loc",tdb,"--query",queryfile,"--results=JSON"],label+"-"+shape)
                reference=decoded(payload,False)
                assert reference==truth,(label,shape,signature(reference),signature(truth))
                self.record("reference_exact",label=label,anchor=anchor,shape=shape,rows=sum(truth[1].values()),result_sha256=signature(truth))
            # Single profile per case, not a latency benchmark, no repeats.
            for label,anchor,shape,query,truth in all_cases:
                proc,elapsed=self.bounded([self.binary,"dataset-profile",self.db,"-","--graph-memory-mib","8",
                                          "--expect-version",version,"--timeout-ms","10000"],query.encode())
                header="\t".join("?"+col for col in truth[0]).encode()+b"\n"
                buf=io.BytesIO();encode_bindings(io.BytesIO(header+proc.stdout),buf,16*MIB)
                got=decoded(buf.getvalue(),False)
                profile=proc.stderr.decode("utf-8")
                if got!=truth:
                    self.record("profile_semantic_mismatch",label=label,shape=shape,query=query,
                                actual=signature(got),expected=signature(truth),stdout=proc.stdout.decode("utf-8","replace")[:1000],profile=profile)
                    raise AssertionError((label,shape,"profile bag differs"))
                self.record("profile",label=label,anchor=anchor,shape=shape,query=query,query_sha256=sha256(query.encode()).hexdigest(),
                            rows=sum(truth[1].values()),result_sha256=signature(truth),wire_cli_ns=elapsed,profile=profile)
            assert digest(self.db/"HEAD")==head and digest(source)==SOURCE
            self.record("final",exact_cases=len(all_cases),head_unchanged=True,source_unchanged=True,disk_peak=self.disk_peak,
                        all_child_ru_maxrss_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)
        finally:model.db.close()


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("binary",type=Path);p.add_argument("--jena-bin",type=Path,required=True)
    p.add_argument("--scratch",type=Path,required=True);p.add_argument("--output",type=Path,required=True);p.add_argument("--logs",type=Path,required=True)
    a=p.parse_args();binary=a.binary.resolve();jena=a.jena_bin.resolve()
    assert digest(binary)==NATIVE
    assert subprocess.check_output(["git","diff","--name-only",BASE,"--","src","include","python","Makefile","CMakeLists.txt"],cwd=ROOT)==b""
    dest=a.scratch.resolve();assert dest.is_dir() and shutil.disk_usage(dest).free>=MIN_FREE
    a.logs.mkdir(parents=True,exist_ok=False)
    def timeout(*_):raise TimeoutError("diagnostic 240s deadline")
    signal.signal(signal.SIGALRM,timeout);signal.alarm(240)
    with a.output.open("x") as out, TemporaryDirectory(prefix="tb-business-optional-",dir=dest) as temp:
        d=Diagnostic(binary,None,Path(temp),a.logs,out,"4-7")
        d.record("setup",product_source=BASE,native_sha256=NATIVE,cpus=sorted(os.sched_getaffinity(0)),
                 native_cap_mib=128,graph_memory_mib=8,overall_s=240,jena_heap_mib=256,jena_sampled_rss_guard_mib=512)
        try:d.execute(jena)
        except BaseException as e:
            d.record("failed",exception=type(e).__name__,detail=str(e)[:1500]);raise
    signal.alarm(0);print("fictional named OPTIONAL diagnostic exact",flush=True)


if __name__=="__main__":main()
