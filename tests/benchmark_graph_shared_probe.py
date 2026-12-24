"""Paired managed disk GRAPH joins with selective outer bindings."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import time

def run(base, candidate, work, n, samples):
    db=work/"dataset"; rq=work/"query.rq"
    def cli(*args,data=None):
        return subprocess.run([base,*args],input=data,check=True,capture_output=True,timeout=120)
    cli("dataset-create",db)
    cli("dataset-update",db,"-",data=b"CREATE GRAPH <urn:orders>; CREATE GRAPH <urn:factory>")
    orders=" ".join(f"<urn:s:{i}> <urn:p> <urn:o:{i}> ." for i in range(n))
    factory=" ".join(f"<urn:s:{i}> <urn:a> <urn:x> . <urn:o:{i}> <urn:b> <urn:y> ." for i in range(n))
    cli("dataset-update",db,"-",data=("INSERT DATA { GRAPH <urn:orders> { "+orders+" } GRAPH <urn:factory> { "+factory+" } }").encode())
    cli("dataset-checkpoint",db,"--memory-mib","64")
    before=(db/"HEAD").read_bytes()
    ids=list(range(n-12,n))+[n-1,n-1]
    values=" ".join(f"<urn:s:{i}>" for i in ids)
    prefix=f"SELECT ?s ?tag WHERE {{ VALUES ?s {{ {values} }} "
    cases={
        "named_constant": prefix+"GRAPH <urn:factory> { ?s <urn:a> ?tag } }",
        "cross_graph": prefix+"GRAPH <urn:orders> { ?s <urn:p> ?o } GRAPH <urn:factory> { ?o <urn:b> ?tag } }",
        "bound_graph": prefix+"VALUES ?g { <urn:factory> } GRAPH ?g { ?s <urn:a> ?tag } }",
        "local_filter_fallback": prefix+"GRAPH <urn:orders> { ?s <urn:p> ?o } GRAPH <urn:factory> { ?o <urn:b> ?tag FILTER(?tag=<urn:y>) } }",
    }
    trials=[]
    for order in (("base","candidate"),("candidate","base")):
        for mode in order:
            binary=base if mode=="base" else candidate
            for label,query in cases.items():
                rq.write_text(query)
                tag="y" if label in ("cross_graph","local_filter_fallback") else "x"
                expected=Counter(f"<urn:s:{i}>\t<urn:{tag}>".encode() for i in ids)
                ns=[]; last_profile=None
                for j in range(samples):
                    t=time.perf_counter_ns()
                    q=subprocess.run([binary,"dataset-profile",db,rq,"--graph-memory-mib","64"],check=True,capture_output=True,timeout=90)
                    ns.append(time.perf_counter_ns()-t)
                    assert Counter(q.stdout.splitlines())==expected,(label,mode,q.stdout,expected)
                    last_profile=q.stderr.decode()
                ns.sort()
                row=dict(mode=mode,order=order,case=label,rows=sum(expected.values()),p50_ms=ns[len(ns)//2]/1e6,
                    p95_ms=ns[(len(ns)*95+99)//100-1]/1e6,response_ns=ns,profile=last_profile)
                trials.append(row)
                print(json.dumps({k:v for k,v in row.items() if k not in ("profile","response_ns")}),flush=True)
    assert (db/"HEAD").read_bytes()==before
    assert cli("dataset-verify",db).stdout==b"verified\t3 graphs\n"
    return dict(quads=3*n,head_sha256=hashlib.sha256(before).hexdigest(),samples_per_shape=samples,
                scope="Same checkpointed managed dataset, disk CLI profiles, independently computed result bags",trials=trials)
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("baseline",type=Path);p.add_argument("candidate",type=Path)
    p.add_argument("--nodes",type=int,default=16384);p.add_argument("--samples",type=int,default=8)
    p.add_argument("--output",required=True,type=Path);a=p.parse_args();assert a.nodes>=12 and a.samples>0
    with tempfile.TemporaryDirectory() as tmp:
        result=run(a.baseline.resolve(),a.candidate.resolve(),Path(tmp),a.nodes,a.samples)
    a.output.write_text(json.dumps(result,indent=2)+"\n")
