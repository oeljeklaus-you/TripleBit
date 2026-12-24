"""Paired sparse MINUS/UNION probes over one immutable disk snapshot."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import time

def run(base, candidate, work, n, samples):
    nt = work / "data.nt"; db = work / "data.tb"; rq = work / "query.rq"
    triples = 0
    with nt.open("w") as f:
        for i in range(n):
            rows = [(f"s:{i}", "p", f"o:{i}"), (f"t:{i}", "c", "x")]
            if i % 2 == 0: rows.append((f"s:{i}", "a", "x"))
            if i % 3 == 0: rows.append((f"o:{i}", "b", "y"))
            triples += len(rows)
            for s,p,o in rows: f.write(f"<urn:{s}> <urn:{p}> <urn:{o}> .\n")
    subprocess.run([base,"build",nt,db],check=True,stdout=subprocess.DEVNULL)
    before=hashlib.sha256(db.read_bytes()).hexdigest()
    ids=list(range(n-12,n))+[n-1,n-1]
    values=" ".join(f"<urn:s:{i}>" for i in ids)
    prefix=f"SELECT ?s WHERE {{ VALUES ?s {{ {values} }} ?s <urn:p> ?o MINUS "
    cases={
        "different_domains": ("{ { ?s <urn:a> ?v } UNION { ?o <urn:b> ?w } }",
                              lambda i:i%2 and i%3),
        "disjoint_branch": ("{ { ?q <urn:c> ?r } UNION { ?s <urn:a> ?v } }",
                            lambda i:i%2),
        "two_triple_branch": ("{ { ?s <urn:a> ?v . ?s <urn:p> ?o } UNION { ?o <urn:b> ?w } }",
                              lambda i:i%2 and i%3),
    }
    trials=[]
    for order in (("base","candidate"),("candidate","base")):
        for mode in order:
            binary=base if mode=="base" else candidate
            for label,(body,keep) in cases.items():
                rq.write_text(prefix+body+" }")
                expected=Counter(f"<urn:s:{i}>".encode() for i in ids if keep(i))
                ns=[]; last_profile=None
                for j in range(samples):
                    t=time.perf_counter_ns()
                    q=subprocess.run([binary,"profile",db,rq,"--memory-mib","64"],check=True,capture_output=True,timeout=90)
                    ns.append(time.perf_counter_ns()-t)
                    # The CLI profile writes result TSV to stdout and counters to stderr.
                    lines=q.stdout.splitlines()
                    assert Counter(lines)==expected,(label,mode,lines,expected)
                    last_profile=q.stderr.decode()
                ns.sort()
                row=dict(mode=mode,order=order,case=label,rows=sum(expected.values()),
                         p50_ms=ns[len(ns)//2]/1e6,p95_ms=ns[(len(ns)*95+99)//100-1]/1e6,
                         response_ns=ns,profile=last_profile)
                trials.append(row)
                print(json.dumps({k:v for k,v in row.items() if k not in ("profile","response_ns")}),flush=True)
    assert hashlib.sha256(db.read_bytes()).hexdigest()==before
    return dict(triples=triples,snapshot_sha256=before,samples_per_shape= samples,
                scope="CLI profile against identical immutable disk snapshot, independently computed result bags",trials=trials)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline",type=Path);p.add_argument("candidate",type=Path)
    p.add_argument("--nodes",type=int,default=16384);p.add_argument("--samples",type=int,default=8)
    p.add_argument("--output",required=True,type=Path)
    a=p.parse_args()
    assert a.nodes>=12 and a.samples>0
    with tempfile.TemporaryDirectory() as temp:
        result=run(a.baseline.resolve(),a.candidate.resolve(),Path(temp),a.nodes,a.samples)
    a.output.write_text(json.dumps(result,indent=2)+"\n")
