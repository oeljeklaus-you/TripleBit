"""Paired projected-binding probes into modifier-free disk SELECT subqueries."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import time

def run(base,candidate,work,n,samples):
    nt=work/"data.nt";db=work/"data.tb";rq=work/"query.rq"
    triples=0
    with nt.open("w") as f:
        for i in range(n):
            rows=[(f"s:{i:05d}","p",f"o:{i:05d}"),(f"t:{i:05d}","c","x")]
            if i%2==0:rows.append((f"s:{i:05d}","a","x"))
            triples+=len(rows)
            for s,p,o in rows:f.write(f"<urn:{s}> <urn:{p}> <urn:{o}> .\n")
    subprocess.run([base,"build",nt,db],check=True,stdout=subprocess.DEVNULL)
    before=hashlib.sha256(db.read_bytes()).hexdigest()
    ids=list(range(n-12,n))+[n-2,n-2]
    values=" ".join(f"(<urn:s:{i:05d}> <urn:outer>)" for i in ids)
    prefix=f"SELECT ?s ?out ?hidden WHERE {{ VALUES (?s ?hidden) {{ {values} }} "
    max_even=(n-1)//2*2
    cases={
        "projected_point":("{ SELECT ?s ?out { ?s <urn:p> ?out } }",lambda i:f"<urn:o:{i:05d}>"),
        "hidden_local":("{ SELECT ?s ?out { ?s <urn:p> ?hidden . ?s <urn:a> ?out } }",lambda i:"<urn:x>" if i%2==0 else None),
        "independent_limit":("{ SELECT ?s ?out { ?s <urn:a> ?out } ORDER BY DESC(?s) LIMIT 1 }",lambda i:"<urn:x>" if i==max_even else None),
    }
    trials=[]
    for order in (("base","candidate"),("candidate","base")):
        for mode in order:
            binary=base if mode=="base" else candidate
            for label,(body,value) in cases.items():
                rq.write_text(prefix+body+" }")
                expected=Counter(f"<urn:s:{i:05d}>\t{value(i)}\t<urn:outer>".encode() for i in ids if value(i) is not None)
                ns=[];last_profile=None
                for _ in range(samples):
                    t=time.perf_counter_ns()
                    q=subprocess.run([binary,"profile",db,rq,"--memory-mib","64"],check=True,capture_output=True,timeout=90)
                    ns.append(time.perf_counter_ns()-t)
                    assert Counter(q.stdout.splitlines())==expected,(label,mode,q.stdout,expected)
                    last_profile=q.stderr.decode()
                ns.sort()
                row=dict(mode=mode,order=order,case=label,rows=sum(expected.values()),p50_ms=ns[len(ns)//2]/1e6,
                    p95_ms=ns[(len(ns)*95+99)//100-1]/1e6,response_ns=ns,profile=last_profile)
                trials.append(row)
                print(json.dumps({k:v for k,v in row.items() if k not in ("profile","response_ns")}),flush=True)
    assert hashlib.sha256(db.read_bytes()).hexdigest()==before
    return dict(triples=triples,snapshot_sha256=before,samples_per_shape=samples,
            scope="same immutable disk snapshot, sequential CLI profiles, independent projected-subquery bags",trials=trials)
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("baseline",type=Path);p.add_argument("candidate",type=Path)
    p.add_argument("--nodes",type=int,default=16384);p.add_argument("--samples",type=int,default=8)
    p.add_argument("--output",required=True,type=Path);a=p.parse_args();assert 12<=a.nodes<=99999 and a.samples>0
    with tempfile.TemporaryDirectory() as tmp:
        result=run(a.baseline.resolve(),a.candidate.resolve(),Path(tmp),a.nodes,a.samples)
    a.output.write_text(json.dumps(result,indent=2)+"\n")
