"""Checked immutable disk cursor strict-interior probe contrast.

Frozen fictional seed, predeclared 14 prior range/group and unchanged controls;
independent SQL and prior Jena exact signatures. Actual paired serial native
worker and managed loopback HTTP, reversed worker startup and alternating arms.
No real business data, production throughput, or cross-machine comparison.
"""
from benchmark_business_constant_range import ConstantTiming
from benchmark_named_optional_seed import tsv
from business_workload_pilot import signature
from managed_http_pilot import MIN_FREE,digest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import gzip
import json
import os
import re
import shutil
import signal

BASE="4b7f88dbe75af122e3491b1eb15a2daa6ca31e60"
NATIVE="49c6097dad4ddc7b21e24f677a6724e3cba932a0d544c8c2268d826042d565e5"
CAND="e90db89a4962cf822900aaab9fb3a5a2f5aeba4b2a83e858bb5fcfc283dbe3aa"
DIAG="700c623c4006170512daf56f56f8558174689c7ec5a73bf593dc7be1a119f23d"

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("baseline","candidate","diagnostic"):p.add_argument(arg,type=Path)
    for arg in ("reference","scratch","output","logs"):p.add_argument("--"+arg,type=Path,required=True)
    p.add_argument("--profile-only",action="store_true")
    a=p.parse_args()
    baseline,candidate,diagnostic=(x.resolve() for x in (a.baseline,a.candidate,a.diagnostic))
    assert tuple(map(digest,(baseline,candidate,diagnostic)))==(NATIVE,CAND,DIAG)
    with gzip.open(a.reference,"rt") as file:reference=[json.loads(line) for line in file]
    assert any(x["kind"]=="final" and x["exact_cases"]==16 for x in reference)
    assert a.scratch.is_dir() and shutil.disk_usage(a.scratch).free>=MIN_FREE
    a.logs.mkdir(parents=True,exist_ok=False)
    def timeout(*_):raise TimeoutError("checked interior entire 360s guard")
    signal.signal(signal.SIGALRM,timeout);signal.alarm(360)
    with a.output.open("x") as out,TemporaryDirectory(prefix="tb-checked-interior-",dir=a.scratch) as temp:
        d=ConstantTiming(baseline,candidate,Path(temp),a.logs,out)
        d.record("setup",source_base=BASE,baseline_sha256=NATIVE,candidate_sha256=CAND,diagnostic_sha256=DIAG,
                 reference_sha256=digest(a.reference),cpus=sorted(os.sched_getaffinity(0)),samples=50,warmup=2,
                 graph_memory_mib=8,process_as_mib=512,sampled_pair_rss_guard_mib=512,whole_guard_s=360)
        try:
            model,source,version,head=d.prepare()
            try:
                source_hash=digest(source)
                paths=lambda:{str(f.relative_to(d.db)):digest(f) for f in d.db.rglob("*") if f.is_file()}
                old=paths()
                specs=d.timing_cases(model,reference)
                for shape,(query,truth) in specs.items():
                    counters={}
                    for mode,binary in (("baseline",baseline),("candidate",candidate),("diagnostic",diagnostic)):
                        proc,_=d.bounded([binary,"dataset-profile",d.db,"-","--graph-memory-mib","8",
                                          "--expect-version",version,"--timeout-ms","10000"],query.encode())
                        assert tsv(proc.stdout,truth,header=False)==truth,(shape,mode)
                        vals={k:int(v) for k,v in re.findall(r"\b([a-z_]+)=([0-9]+)",proc.stderr.decode())}
                        keys=("bgp_rows","algebra_scan_opens","algebra_disk_reads","algebra_disk_hits",
                              "algebra_scan_rows","decoded_bytes")
                        counters[mode]={k:vals.get(k,0) for k in keys}
                        d.record("profile",mode=mode,shape=shape,result_sha256=signature(truth),counters=vals)
                    assert counters["baseline"]==counters["candidate"]==counters["diagnostic"],(shape,counters)
                d.record("profiles_exact",cases=len(specs),binaries=3)
                if not a.profile_only:d.timing(model,reference,50,2)
                assert digest(source)==source_hash and digest(d.db/"HEAD")==head and paths()==old
                d.record("final",source_unchanged=True,all_catalog_file_bytes_unchanged=True,disk_peak=d.disk_peak,free_min=d.disk_free_min)
            finally:model.db.close()
        except BaseException as error:d.record("failed",exception=type(error).__name__,detail=str(error)[:1000]);raise
    signal.alarm(0)
if __name__=="__main__":main()
