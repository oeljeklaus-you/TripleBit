"""Predeclared targeted ABBA for bounded canonical constant integer windows.

Reuses exact fictional seed/synthetic query schedule and prior pinned Jena
signatures for range/group anchors, with independent SQL and unchanged-path
controls. Same native Q/managed HTTP methods as accepted named OPTIONAL
study; fixed 50 samples per shape/arm/order/transport, no actual user data.
"""
import argparse
from contextlib import closing
from hashlib import sha256
import gzip
import json
import os
from pathlib import Path
import shutil
import signal
import sqlite3
from tempfile import TemporaryDirectory

from benchmark_named_optional_seed import Paired
from business_constant_range_diagnostic import selected,filterless,BASE,NATIVE,SOURCE
from business_workload_model import Model,p,entity,typed_bag,term_uri,term_int
from business_workload_pilot import signature
from managed_http_pilot import MIN_FREE,digest

CAND="8f7ee3b9cc956e5bc1b894a93bd06d6692a21069a40fc9805175c0c8c9410f8e"


class ConstantTiming(Paired):
    def timing_cases(self,model,reference):
        previous={(x["shape"],x["label"],x["variant"]):x for x in reference if x["kind"]=="reference_exact"}
        assert len(previous)==16
        specs={}
        with closing(sqlite3.connect(model.path)) as oracle:
            for shape,label,_,_,anchor,low in selected(model):
                query=model.query(shape,anchor,low);truth=model.sql(oracle,shape,anchor,low)
                earlier=previous[shape,label,"filtered"]
                assert (sha256(query.encode()).hexdigest(),signature(truth))==(earlier["query_sha256"],earlier["result_sha256"])
                specs[f"{shape}/{label}"]=(query,truth)
                if label=="fixed_control":
                    query,truth=filterless(oracle,shape,anchor)
                    earlier=previous[shape,label,"filterless"]
                    assert (sha256(query.encode()).hexdigest(),signature(truth))==(earlier["query_sha256"],earlier["result_sha256"])
                    specs[f"{shape}/filterless"]=(query,truth)
            # Fixed prior unchanged-path control anchors, separate exact
            # independent SQL/explicit arithmetic oracle; no post-result selection.
            specs["trace"]=(model.query("trace",13,0),model.sql(oracle,"trace",13,0))
            specs["audit"]=(model.query("audit",0,0),model.audit_truth(0))
            line,qty=oracle.execute("SELECT id,qty FROM line WHERE order_id=13 ORDER BY id LIMIT 1").fetchone()
            specs["point"]=(f"SELECT ?qty {{ {entity('line',line)} {p('quantity')} ?qty }}",typed_bag(("qty",),[(term_int(qty),)]))
            # Existing variable-relative strict range guard, not eligible for
            # the new constant-window compiler. Exact independent SQL controls.
            query=f"SELECT ?line ?qty ?due WHERE {{ ?line {p('assignedSupplier')} {entity('supplier',0)} ; {p('quantity')} ?qty ; {p('dueDay')} ?due . FILTER (?qty > (?due - 10) && ?qty < (?due + 10)) }} ORDER BY ?due ?line LIMIT 40"
            rows=oracle.execute("SELECT id,qty,due FROM line WHERE supplier=0 AND qty>due-10 AND qty<due+10 ORDER BY due,id LIMIT 40")
            truth=typed_bag(("line","qty","due"),((term_uri("line",i),term_int(q),term_int(d)) for i,q,d in rows),True)
            specs["relative_window_control"]=(query,truth)
        assert len(specs)==14
        self.record("timing_cases",cases={k:dict(query=q,query_sha256=sha256(q.encode()).hexdigest(),rows=sum(t[1].values()),result_sha256=signature(t)) for k,(q,t) in specs.items()})
        return specs


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("baseline",type=Path);p.add_argument("candidate",type=Path)
    p.add_argument("--reference",type=Path,required=True);p.add_argument("--scratch",type=Path,required=True);p.add_argument("--output",type=Path,required=True);p.add_argument("--logs",type=Path,required=True)
    a=p.parse_args();baseline=a.baseline.resolve();candidate=a.candidate.resolve()
    assert digest(baseline)==NATIVE and digest(candidate)==CAND
    with gzip.open(a.reference,"rt") if a.reference.suffix==".gz" else a.reference.open() as file:reference=[json.loads(line) for line in file]
    assert any(x["kind"]=="final" and x["exact_cases"]==16 for x in reference)
    dest=a.scratch.resolve();assert dest.is_dir() and shutil.disk_usage(dest).free>=MIN_FREE
    a.logs.mkdir(parents=True,exist_ok=False)
    def timeout(*_):raise TimeoutError("constant integer ABBA whole guard 360s")
    signal.signal(signal.SIGALRM,timeout);signal.alarm(360)
    with a.output.open("x") as out,TemporaryDirectory(prefix="tb-constant-window-abba-",dir=dest) as temp:
        d=ConstantTiming(baseline,candidate,Path(temp),a.logs,out)
        d.record("setup",source_base=BASE,baseline_sha256=NATIVE,candidate_sha256=CAND,reference_sha256=digest(a.reference),
                 cpus=sorted(os.sched_getaffinity(0)),samples=50,warmup=2,graph_memory_mib=8,process_as_mib=512,
                 sampled_pair_rss_guard_mib=512,whole_guard_s=360)
        try:
            model,source,version,head=d.prepare()
            try:
                d.timing(model,reference,50,2)
                assert digest(d.db/"HEAD")==head and digest(source)==SOURCE
                d.record("final",source_unchanged=True,head_unchanged=True,disk_peak=d.disk_peak,free_min=d.disk_free_min)
            finally:model.db.close()
        except BaseException as error:d.record("failed",exception=type(error).__name__,detail=str(error)[:1000]);raise
    signal.alarm(0);print("constant integer ABBA exact",flush=True)


if __name__=="__main__":main()
