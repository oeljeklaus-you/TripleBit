"""Pair actual constant-window native profiles on exact fictional seed.

Uses the earlier diagnostic's fixed anchor/SQL model and all 16 previously
verified pinned Jena result signatures. No real workload, downloads or timed
quantile benchmark. Baseline/candidate use one newly rebuilt immutable seed;
exact original FILTER semantics, output order and aggregate groups checked.
"""
import argparse
from contextlib import closing
from hashlib import sha256
import gzip
import io
import json
import os
from pathlib import Path
import re
import shutil
import signal
import sqlite3
from tempfile import TemporaryDirectory

from business_constant_range_diagnostic import (selected,filterless,candidate_counts,COUNT_FIELDS,BASE,NATIVE,SOURCE,SEED)
from business_named_optional_diagnostic import Diagnostic
from business_workload_model import Model,CATALOG,SHIPPING,AUDIT
from business_workload_pilot import decoded,signature
from managed_http_pilot import MIB,MIN_FREE,digest,sorted_hash
from triplebit_http.results import encode_bindings


class Candidate(Diagnostic):
    def execute(self,baseline,candidate,reference):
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
            self.record("fixture",rows=158625,source_sha256=SOURCE,sorted_sha256=SEED,version=version,head_sha256=head)
            prior={(x["shape"],x["label"],x["variant"]):x for x in reference if x["kind"]=="reference_exact"}
            assert len(prior)==16
            plan=selected(model);assert any(x["kind"]=="anchors" and x["selected"]==[list(a) for a in plan] for x in reference)
            with closing(sqlite3.connect(model.path)) as oracle:
                for shape,label,_,_,anchor,low in plan:
                    cardinality=candidate_counts(oracle,shape,anchor,low)
                    for variant in ("filtered","filterless"):
                        if variant=="filtered":query,truth=model.query(shape,anchor,low),model.sql(oracle,shape,anchor,low)
                        else:query,truth=filterless(oracle,shape,anchor)
                        qhash=sha256(query.encode()).hexdigest();signature_=signature(truth)
                        earlier=prior[shape,label,variant]
                        assert (earlier["query_sha256"],earlier["result_sha256"])==(qhash,signature_)
                        comparison={}
                        for mode,binary in (("baseline",baseline),("candidate",candidate)):
                            proc,elapsed=self.bounded([binary,"dataset-profile",self.db,"-","--graph-memory-mib","8",
                                                       "--expect-version",version,"--timeout-ms","10000"],query.encode())
                            header="\t".join("?"+c for c in truth[0]).encode()+b"\n"
                            buf=io.BytesIO();encode_bindings(io.BytesIO(header+proc.stdout),buf,16*MIB)
                            got=decoded(buf.getvalue(),True);profile=proc.stderr.decode()
                            if got!=truth:
                                self.record("profile_mismatch",mode=mode,shape=shape,label=label,variant=variant,query=query,
                                            expected_sha=signature_,result_sha=signature(got),profile=profile,actual=str(got)[:1200]);raise AssertionError((mode,shape,label,variant))
                            fields=dict(re.findall(r"\b([a-z_]+)=([0-9]+)",profile))
                            counters={k:int(fields.get(k,0)) for k in COUNT_FIELDS};comparison[mode]=counters
                            self.record("profile",mode=mode,shape=shape,label=label,anchor=anchor,low=low,variant=variant,
                                        query=query,rows=sum(truth[1].values()),result_sha256=signature_,query_sha256=qhash,cli_ns=elapsed,
                                        counters=counters,profile=profile,phase_ns={k:int(v) for k,v in re.findall(r"timing_phase=([a-z_-]+) elapsed_ns=(\d+)",profile)})
                        a,b=comparison["baseline"],comparison["candidate"]
                        if variant=="filtered":
                            assert a["bgp_rows"]==cardinality["total"] and b["bgp_rows"]==cardinality["both_pass"], (shape,label,a,b,cardinality)
                            assert b["filter_evaluations"]==b["filter_passes"]==a["filter_passes"]
                            assert b["aggregate_input_rows"]==a["aggregate_input_rows"] and b["sort_input_rows"]==a["sort_input_rows"]
                            assert b["algebra_scan_opens"]<=a["algebra_scan_opens"] and b["algebra_scan_rows"]<=a["algebra_scan_rows"]
                        else:
                            # Exact unchanged no-filter controls; do not
                            # claim candidate latency improvement from them.
                            for k in ("bgp_rows","algebra_scan_opens","algebra_scan_rows","decoded_bytes","filter_evaluations","filter_passes","aggregate_input_rows","sort_input_rows"):
                                assert a[k]==b[k],(shape,label,k,a,b)
            assert digest(self.db/"HEAD")==head and digest(source)==SOURCE
            self.record("final",exact_cases=16,binaries=2,source_unchanged=True,head_unchanged=True,disk_peak=self.disk_peak,free_min=self.disk_free_min)
        finally:model.db.close()


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("baseline",type=Path);p.add_argument("candidate",type=Path);p.add_argument("--candidate-sha256",required=True)
    p.add_argument("--reference",type=Path,required=True);p.add_argument("--scratch",type=Path,required=True);p.add_argument("--output",type=Path,required=True);p.add_argument("--logs",type=Path,required=True)
    a=p.parse_args();baseline=a.baseline.resolve();candidate=a.candidate.resolve()
    assert digest(baseline)==NATIVE and digest(candidate)==a.candidate_sha256
    with gzip.open(a.reference,"rt") if a.reference.suffix==".gz" else a.reference.open() as file:reference=[json.loads(line) for line in file]
    assert any(x["kind"]=="final" and x["exact_cases"]==16 for x in reference)
    dest=a.scratch.resolve();assert dest.is_dir() and shutil.disk_usage(dest).free>=MIN_FREE
    a.logs.mkdir(parents=True,exist_ok=False)
    def timeout(*_):raise TimeoutError("constant integer candidate profile 240s guard")
    signal.signal(signal.SIGALRM,timeout);signal.alarm(240)
    with a.output.open("x") as out,TemporaryDirectory(prefix="tb-constant-window-profile-",dir=dest) as tmp:
        d=Candidate(baseline,None,Path(tmp),a.logs,out,"4-7")
        d.record("setup",source_base=BASE,baseline_sha256=NATIVE,candidate_sha256=digest(candidate),reference_sha256=digest(a.reference),
                 cpus=sorted(os.sched_getaffinity(0)),native_cap_mib=128,graph_memory_mib=8,whole_guard_s=240)
        try:d.execute(baseline,candidate,reference)
        except BaseException as e:d.record("failed",exception=type(e).__name__,detail=str(e)[:1200]);raise
    signal.alarm(0);print("constant integer paired profiles exact",flush=True)


if __name__=="__main__":main()
