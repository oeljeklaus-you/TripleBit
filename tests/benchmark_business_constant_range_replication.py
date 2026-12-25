"""Separate predeclared 100-sample replication, exact same native pair/seed.

Covers audit, two missing targets, two hot targets, both filterless controls,
and existing variable-relative guard. All exact independent signatures;
paired structural profiles before uninstrumented timing. No original sample
replacement, product change, or full workload rerun.
"""
import argparse
import gzip
import json
import os
from hashlib import sha256
from pathlib import Path
import re
import shutil
import signal
from tempfile import TemporaryDirectory

from benchmark_business_constant_range import ConstantTiming, CAND
from benchmark_named_optional_seed import tsv
from business_constant_range_diagnostic import BASE,NATIVE,SOURCE,COUNT_FIELDS
from business_workload_pilot import signature
from managed_http_pilot import MIN_FREE,digest

SHAPES=("audit","range/missing","group/missing","range/hot","group/hot",
        "range/filterless","group/filterless","relative_window_control")
SAMPLES=100
WARMUP=2

class Replication(ConstantTiming):
    def timing_cases(self,model,reference):
        all_cases=super().timing_cases(model,reference)
        specs={name:all_cases[name] for name in SHAPES}
        self.record("replication_schedule",shapes=list(specs),samples=SAMPLES,warmup=WARMUP)
        return specs

    def replication_profiles(self,model,version,reference):
        for shape,(query,truth) in self.timing_cases(model,reference).items():
            counts={}
            for mode,binary in (("baseline",self.baseline),("candidate",self.candidate)):
                proc,_=self.bounded([binary,"dataset-profile",self.db,"-","--graph-memory-mib","8",
                                     "--expect-version",version,"--timeout-ms","10000"],query.encode())
                assert tsv(proc.stdout,truth,header=False)==truth,(mode,shape)
                profile=proc.stderr.decode()
                fields=dict(re.findall(r"\b([a-z_]+)=([0-9]+)",profile))
                counts[mode]={k:int(fields.get(k,0)) for k in COUNT_FIELDS}
                self.record("replication_profile",mode=mode,shape=shape,query_sha256=sha256(query.encode()).hexdigest(),
                            result_sha256=signature(truth),rows=sum(truth[1].values()),counters=counts[mode],profile=profile)
            a,b=counts["baseline"],counts["candidate"]
            if shape not in ("range/hot","group/hot"):
                assert all(a[k]==b[k] for k in ("bgp_rows","algebra_scan_opens","algebra_scan_rows","decoded_bytes","filter_evaluations","filter_passes","aggregate_input_rows","sort_input_rows")),(shape,a,b)
            else:
                assert b["bgp_rows"]<a["bgp_rows"] and b["filter_evaluations"]<a["filter_evaluations"]
                assert b["filter_passes"]==a["filter_passes"]

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("baseline",type=Path);p.add_argument("candidate",type=Path)
    for name in ("reference","scratch","output","logs"):p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args();baseline=a.baseline.resolve();candidate=a.candidate.resolve()
    assert digest(baseline)==NATIVE and digest(candidate)==CAND
    with gzip.open(a.reference,"rt") if a.reference.suffix==".gz" else a.reference.open() as f:reference=[json.loads(line) for line in f]
    assert any(x["kind"]=="final" and x["exact_cases"]==16 for x in reference)
    dest=a.scratch.resolve();assert dest.is_dir() and shutil.disk_usage(dest).free>=MIN_FREE
    a.logs.mkdir(parents=True,exist_ok=False)
    def timeout(*_):raise TimeoutError("constant integer replication whole guard 360s")
    signal.signal(signal.SIGALRM,timeout);signal.alarm(360)
    with a.output.open("x") as out,TemporaryDirectory(prefix="tb-constant-window-replication-",dir=dest) as temp:
        d=Replication(baseline,candidate,Path(temp),a.logs,out)
        d.record("setup",source_base=BASE,baseline_sha256=NATIVE,candidate_sha256=CAND,reference_sha256=digest(a.reference),
                 cpus=sorted(os.sched_getaffinity(0)),samples=SAMPLES,warmup=WARMUP,graph_memory_mib=8,process_as_mib=512,
                 sampled_pair_rss_guard_mib=512,whole_guard_s=360)
        try:
            model,source,version,head=d.prepare()
            try:
                d.replication_profiles(model,version,reference)
                d.timing(model,reference,SAMPLES,WARMUP)
                assert digest(d.db/"HEAD")==head and digest(source)==SOURCE
                d.record("final",source_unchanged=True,head_unchanged=True,disk_peak=d.disk_peak,free_min=d.disk_free_min)
            finally:model.db.close()
        except BaseException as error:d.record("failed",exception=type(error).__name__,detail=str(error)[:1000]);raise
    signal.alarm(0);print("constant integer replication exact",flush=True)

if __name__=="__main__":main()
