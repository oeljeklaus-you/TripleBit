"""Profile fixed numeric windows in the existing fictional business workload.

Exact same generated immutable 158,625-triple seed, original deterministic
query schedule and independent typed SQLite oracle. Filterless control is a
*different query* with its own exact oracle; compare actual execution counts
for avoidable work, not its latency as a candidate speedup. Pinned local Jena
is an untimed independent reference. No external data or product changes.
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
import shutil
import signal
import sqlite3
import subprocess
from tempfile import TemporaryDirectory

from benchmark_reference_three_arm import verify_jena,JENA_ARCHIVE_SHA
from business_named_optional_diagnostic import Diagnostic,SOURCE,SEED
from business_workload_model import Model,CATALOG,SHIPPING,AUDIT,p,entity,typed_bag,term_uri,term_int
from business_workload_pilot import decoded,signature
from managed_http_pilot import MIB,MIN_FREE,digest,sorted_hash
from triplebit_http.results import encode_bindings

ROOT=Path(__file__).resolve().parents[1]
BASE="97f8c96c20771183915e1f263d4fa37d00404d36"
NATIVE="7ba39ceb1af1ebe87e4948347092bf3faa17e24fcbd9ebf74fb4938d16b34f19"
COUNT_FIELDS=("query_elapsed_ns","dataset_open_elapsed_ns","query_parse_elapsed_ns","bgp_subplans","bgp_rows",
              "algebra_scan_opens","algebra_scan_rows","algebra_scan_chunks","algebra_disk_reads","algebra_disk_hits",
              "decoded_bytes","filter_index_bindings","filter_evaluations","filter_passes","aggregate_input_rows",
              "aggregate_groups","count_batches","numeric_batches","sort_input_rows","sort_peak_rows","peak_workspace_bytes")


def selected(model):
    # Fixed anchor0/low183 range and anchor0 group from previous exact ABBA
    # unchanged-path controls. Plus first (reader,index) of each hot/cold/missing
    # original schedule class distinct from those controls. No latency ranks.
    originals=[(lane,index,*model.parameters(lane,index)) for lane in range(4) for index in range(300)]
    answer=[]
    for shape in ("range","group"):
        fixed=(0,183 if shape=="range" else 0)
        answer.append((shape,"fixed_control",None,None,*fixed))
        for label,pred in (("hot",lambda a:a<4),("cold",lambda a:4<=a<128),("missing",lambda a:a>=128)):
            item=next((r for r in originals if r[2]==shape and pred(r[3]) and
                       ((r[3],r[4])!=fixed if shape=="range" else r[3]!=fixed[0])),None)
            assert item is not None,(shape,label)
            lane,index,_,anchor,low=item
            answer.append((shape,label,lane,index,anchor,low))
    return answer


def filterless(oracle,shape,anchor):
    """Independent query/SQL without the filters, for work-count contrast."""
    if shape=="range":
        query=f"SELECT ?line ?qty ?due WHERE {{ ?line {p('assignedSupplier')} {entity('supplier',anchor)} ; {p('quantity')} ?qty ; {p('dueDay')} ?due . }} ORDER BY ?due ?line LIMIT 40"
        values=oracle.execute("SELECT id,qty,due FROM line WHERE supplier=? ORDER BY due,id LIMIT 40",(anchor,))
        truth=typed_bag(("line","qty","due"),((term_uri("line",i),term_int(q),term_int(d)) for i,q,d in values),True)
    else:
        assert shape=="group"
        query=f"SELECT ?dest (COUNT(?line) AS ?n) (SUM(?qty) AS ?total) WHERE {{ ?line {p('assignedSupplier')} {entity('supplier',anchor)} ; {p('destination')} ?dest ; {p('quantity')} ?qty . }} GROUP BY ?dest ORDER BY DESC(?total) ?dest"
        values=oracle.execute("SELECT dest,COUNT(id),SUM(qty) FROM line WHERE supplier=? GROUP BY dest ORDER BY SUM(qty) DESC,dest",(anchor,))
        truth=typed_bag(("dest","n","total"),((term_uri("destination",d),term_int(n),term_int(t)) for d,n,t in values),True)
    return query,truth


def candidate_counts(oracle,shape,anchor,low):
    total=oracle.execute("SELECT COUNT(*) FROM line WHERE supplier=?",(anchor,)).fetchone()[0]
    if shape=="range":
        qty=oracle.execute("SELECT COUNT(*) FROM line WHERE supplier=? AND qty>=20 AND qty<100",(anchor,)).fetchone()[0]
        due=oracle.execute("SELECT COUNT(*) FROM line WHERE supplier=? AND due>=? AND due<?",(anchor,low,low+60)).fetchone()[0]
        both=oracle.execute("SELECT COUNT(*) FROM line WHERE supplier=? AND qty>=20 AND qty<100 AND due>=? AND due<?",(anchor,low,low+60)).fetchone()[0]
        return dict(total=total,qty_pass=qty,due_pass=due,both_pass=both)
    qty=oracle.execute("SELECT COUNT(*) FROM line WHERE supplier=? AND qty>=25 AND qty<75",(anchor,)).fetchone()[0]
    return dict(total=total,qty_pass=qty,both_pass=qty)


class ConstantRange(Diagnostic):
    def execute(self,jena_bin):
        model=Model(self.work,4096)
        try:
            paths,source,counts=model.seed()
            assert digest(source)==SOURCE and sum(counts.values())==158625
            self.cli("dataset-create",self.db)
            self.cli("dataset-update",self.db,"-",body=(" ; ".join(f"CREATE GRAPH <{g}>" for g in (CATALOG,SHIPPING,AUDIT))).encode())
            script="BEGIN GRAPH EDITS\n"+"".join(f"INSERT {'DEFAULT' if g is None else '<'+g+'>'} {paths[g].name}\n" for g in (None,CATALOG,SHIPPING))+"COMMIT\n"
            self.cli("dataset-transaction",self.db,"-","--graph-memory-mib","8",body=script.encode())
            self.cli("dataset-checkpoint",self.db,"--memory-mib","8")
            version=self.info()["version"]
            _,actual=self.export("initial",version)
            ordered=self.work/"seed.sorted.nq";self.run("sort","-S","16M","-T",self.work,"-o",ordered,source)
            assert actual==sorted_hash(ordered)==(158625,SEED)
            head=digest(self.db/"HEAD")
            self.record("fixture",source_sha256=SOURCE,sorted_sha256=SEED,rows=158625,head_sha256=head,version=version)
            plan=selected(model);self.record("anchors",selected=plan)
            specs=[]
            with closing(sqlite3.connect(model.path)) as oracle:
                for shape,label,lane,index,anchor,low in plan:
                    candidates=candidate_counts(oracle,shape,anchor,low)
                    self.record("oracle_candidate_counts",shape=shape,label=label,anchor=anchor,low=low,**candidates)
                    specs.append((shape,label,anchor,low,"filtered",model.query(shape,anchor,low),model.sql(oracle,shape,anchor,low)))
                    query,truth=filterless(oracle,shape,anchor)
                    specs.append((shape,label,anchor,low,"filterless",query,truth))
            manifest=verify_jena(jena_bin)
            self.record("jena_verified",archive_sha256=JENA_ARCHIVE_SHA,manifest=manifest)
            tdb=self.work/"tdb";self.jena([jena_bin/"tdb2.tdbloader","--loc",tdb,source],"load")
            for shape,label,anchor,low,variant,query,truth in specs:
                tag=f"{shape}-{label}-{variant}"
                queryfile=self.work/"query.rq";queryfile.write_text(query,encoding="utf-8")
                payload=self.jena([jena_bin/"tdb2.tdbquery","--loc",tdb,"--query",queryfile,"--results=JSON"],tag)
                reference=decoded(payload,True)
                if reference!=truth:
                    self.record("reference_mismatch",tag=tag,query=query,reference_sha=signature(reference),expected_sha=signature(truth),reference=str(reference)[:1200],expected=str(truth)[:1200]);raise AssertionError(tag)
                self.record("reference_exact",tag=tag,shape=shape,label=label,anchor=anchor,low=low,variant=variant,
                            rows=sum(truth[1].values()),result_sha256=signature(truth),query_sha256=sha256(query.encode()).hexdigest())
            for shape,label,anchor,low,variant,query,truth in specs:
                proc,elapsed=self.bounded([self.binary,"dataset-profile",self.db,"-","--graph-memory-mib","8",
                                           "--expect-version",version,"--timeout-ms","10000"],query.encode())
                header="\t".join("?"+c for c in truth[0]).encode()+b"\n"
                buf=io.BytesIO();encode_bindings(io.BytesIO(header+proc.stdout),buf,16*MIB)
                got=decoded(buf.getvalue(),True);profile=proc.stderr.decode()
                if got!=truth:
                    self.record("profile_mismatch",shape=shape,label=label,variant=variant,query=query,
                                result_sha=signature(got),expected_sha=signature(truth),profile=profile,actual=str(got)[:1200]);raise AssertionError((shape,label,variant))
                fields=dict(re.findall(r"\b([a-z_]+)=([0-9]+)",profile))
                counters={k:int(fields.get(k,0)) for k in COUNT_FIELDS}
                phases={k:int(v) for k,v in re.findall(r"timing_phase=([a-z_-]+) elapsed_ns=(\d+)",profile)}
                self.record("profile",shape=shape,label=label,anchor=anchor,low=low,variant=variant,query=query,
                            rows=sum(truth[1].values()),result_sha256=signature(truth),cli_ns=elapsed,profile=profile,
                            counters=counters,phase_ns=phases)
            assert digest(self.db/"HEAD")==head and digest(source)==SOURCE
            self.record("final",exact_cases=len(specs),head_unchanged=True,source_unchanged=True,disk_peak=self.disk_peak,free_min=self.disk_free_min)
        finally:model.db.close()


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("binary",type=Path);p.add_argument("--jena-bin",type=Path,required=True)
    p.add_argument("--scratch",type=Path,required=True);p.add_argument("--output",type=Path,required=True);p.add_argument("--logs",type=Path,required=True)
    a=p.parse_args();binary=a.binary.resolve();jena=a.jena_bin.resolve()
    assert digest(binary)==NATIVE and subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()==BASE
    assert subprocess.check_output(["git","diff","--name-only","--","src","include","python","Makefile","CMakeLists.txt"],cwd=ROOT)==b""
    dest=a.scratch.resolve();assert dest.is_dir() and shutil.disk_usage(dest).free>=MIN_FREE
    a.logs.mkdir(parents=True,exist_ok=False)
    def timeout(*_):raise TimeoutError("constant filter diagnostic 240s guard")
    signal.signal(signal.SIGALRM,timeout);signal.alarm(240)
    with a.output.open("x") as out,TemporaryDirectory(prefix="tb-business-constant-range-",dir=dest) as tmp:
        d=ConstantRange(binary,None,Path(tmp),a.logs,out,"4-7")
        d.record("setup",product_source=BASE,native_sha256=NATIVE,cpus=sorted(os.sched_getaffinity(0)),
                 graph_memory_mib=8,native_cap_mib=128,jena_heap_mib=256,jena_sampled_rss_guard_mib=512,whole_guard_s=240)
        try:d.execute(jena)
        except BaseException as e:d.record("failed",exception=type(e).__name__,detail=str(e)[:1200]);raise
    signal.alarm(0);print("fixed business constant-range profile exact",flush=True)


if __name__=="__main__":main()
