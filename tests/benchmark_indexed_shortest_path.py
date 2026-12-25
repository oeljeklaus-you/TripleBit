"""Paired exact single-graph shortest-path comparison, not a cross-engine score.

Disjoint synthetic 256-resource clusters have two p edges (+1,+17), one q
edge (+31), one repeated literal r leaf and sparse p self-loops. Independent
arithmetic validates distance, legal ordered witnesses, unreachable/hop/edge
bounds and complete-prefix counts. Every candidate result must also exactly
match the previous authoritative lexical traversal, including ties/order.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

from benchmark_restart_anchor_seek import digest

CLUSTER=256

def node(i):
    return f"<urn:node:{i:09d}>"

def index(term):
    assert term.startswith("<urn:node:") and term.endswith(">")
    return int(term[len("<urn:node:"):-1])

def offset(i,delta):
    return i//CLUSTER*CLUSTER + (i%CLUSTER+delta)%CLUSTER

def fixture(cli,path,count):
    source=path.with_suffix(".nt")
    triples=0
    with source.open("w") as out:
        for i in range(count):
            for pred,delta in (("p",1),("p",17),("q",31)):
                out.write(f"{node(i)} <urn:{pred}> {node(offset(i,delta))} .\n")
                triples+=1
            out.write(f'{node(i)} <urn:r> "note-{i%17}" .\n')
            triples+=1
            if i%32==0:
                out.write(f"{node(i)} <urn:p> {node(i)} .\n")
                triples+=1
    subprocess.run([str(cli),"build",str(source),str(path)],capture_output=True,check=True)
    return triples,digest(source)

def cases(count,i):
    anchor=i%32 if i%2==0 else (((i*97)%(count//CLUSTER))*CLUSTER+(i*17)%CLUSTER)
    elsewhere=(anchor+CLUSTER)%count
    # Shape: (source, target, direction, predicate selection, hops, edge cap,
    #         expected status, expected path length, exact examined or None).
    return {
        "direct":(anchor,offset(anchor,1),"out","p",8,1000,0,1,2+(anchor%32==0)),
        "five_hop":(anchor,offset(anchor,85),"out","p",8,1000,0,5,None),
        "reverse_five_hop":(anchor,offset(anchor,-85),"in","p",8,1000,0,5,None),
        "hop_limit":(anchor,offset(anchor,85),"out","p",2,1000,3,0,None),
        "edge_limit":(anchor,elsewhere,"out","pq",64,64,2,0,64),
        "disconnected":(anchor,elsewhere,"out","pq",64,2000,1,0,776),
        "disconnected_both":(anchor,elsewhere,"both","pq",64,2000,1,0,1544),
        "disconnected_wildcard":(anchor,elsewhere,"out","*",64,2000,1,0,1032),
    }

def sanity(case,result):
    source,target,direction,predicates,hops,cap,status,length,examined=case
    got_status,seen,edges=result
    assert got_status==status and len(edges)==length,(case,result)
    if examined is not None: assert seen==examined,(case,result)
    assert 0<=seen<=cap
    if status!=0:
        assert edges==[]
        return
    current=source
    visited={current}
    for graph,subject,predicate,obj,neighbor,edge_direction in edges:
        assert graph==""
        s,o,n=map(index,(subject,obj,neighbor))
        assert s//CLUSTER==o//CLUSTER
        assert predicates=="*" or predicate=="<urn:p>" or (predicates=="pq" and predicate=="<urn:q>")
        if predicate=="<urn:p>":
            assert o==offset(s,1) or o==offset(s,17) or (o==s and s%32==0)
        else: assert predicate=="<urn:q>" and o==offset(s,31)
        if edge_direction=="out":
            assert direction in ("out","both") and s==current and n==o
        else:
            assert edge_direction=="in" and direction in ("in","both") and o==current and n==s
        assert n not in visited
        visited.add(n)
        current=n
    assert current==target

def request(worker,case):
    s,t,dir,pred,hops,cap,*_=case
    worker.stdin.write(f"{node(s)} {node(t)} {dir} {pred} {hops} {cap}\n")
    worker.stdin.flush()
    header=worker.stdout.readline().split()
    assert len(header)==8 and header[0]=="OK",header
    ns,status,seen,n,read,reuse,witness=map(int,header[1:])
    edges=[worker.stdout.readline().rstrip("\n").split("\t") for _ in range(n)]
    result=(status,seen,edges)
    sanity(case,result)
    return result,dict(ns=ns,term_reads=read,term_reuses=reuse,witness_reads=witness)

def open_worker(binary,snapshot,mode):
    w=subprocess.Popen([str(binary),str(snapshot),mode],stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,text=True,bufsize=1)
    assert w.stdout.readline()=="READY\n"
    return w

def finish(workers):
    for w in workers.values():
        w.stdin.close()
        assert w.wait(timeout=15)==0

def paired(arms,snapshot,count,mode,round_no,samples,warmup,out,diagnostic=None):
    workers={}
    try:
        order=arms if round_no%2==0 else list(reversed(arms))
        for name,binary in order:
            workers[name]=open_worker(binary,snapshot,mode)
        for i in range(samples+warmup):
            for shape,case in cases(count,i).items():
                sequence=order if (i//2)%2==0 else list(reversed(order))
                results={}; values={}
                for name,_ in sequence:
                    results[name],values[name]=request(workers[name],case)
                first=sequence[0][0]
                assert results[first]==results[sequence[1][0]],(shape,case,results)
                result=results[first]
                if diagnostic:
                    work=values[diagnostic]
                    # Every examined edge's three RDF terms are accounted
                    # for, even after finding the goal in the prefix.
                    assert work["term_reads"]+work["term_reuses"]==3*result[1],(shape,work,result)
                    assert work["witness_reads"]==3*len(result[2])
                if i>=warmup:
                    entry=dict(kind="diagnostic" if diagnostic else "timing",vertices=count,
                        mode=mode,round=round_no,index=i,shape=shape,first=first,
                        status=result[0],examined_edges=result[1],path_edges=len(result[2]),
                        signature=hashlib.sha256(json.dumps(result,separators=(",",":")).encode()).hexdigest(),
                        arms=values)
                    out.write(json.dumps(entry)+"\n")
        finish(workers)
    finally:
        for w in workers.values():
            if w.poll() is None:
                w.kill()
                w.wait()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline_cli",type=Path)
    p.add_argument("baseline_worker",type=Path)
    p.add_argument("candidate_worker",type=Path)
    p.add_argument("diagnostic_worker",type=Path)
    p.add_argument("--vertices",type=int,action="append")
    p.add_argument("--mode",choices=["resident","disk"],action="append")
    p.add_argument("--samples",type=int,default=50)
    p.add_argument("--warmup",type=int,default=5)
    p.add_argument("--diagnostic-samples",type=int,default=5)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    counts=a.vertices or [16896,249856]
    if min(counts)<2*CLUSTER or any(n%CLUSTER for n in counts) or a.samples<1 or a.warmup<0 or a.diagnostic_samples<1:
        p.error("vertices must be a multiple of 256, >=512; positive samples; nonnegative warmups")
    arms=[("baseline",a.baseline_worker.resolve()),("candidate",a.candidate_worker.resolve())]
    diag=[arms[0],("diagnostic",a.diagnostic_worker.resolve())]
    with tempfile.TemporaryDirectory(prefix="tb-indexed-path-") as temp, a.output.open("x") as out:
        for count in counts:
            snapshot=Path(temp)/f"{count}.tb"
            triples,source_hash=fixture(a.baseline_cli.resolve(),snapshot,count)
            expect=digest(snapshot)
            print(json.dumps(dict(vertices=count,triples=triples,source_sha256=source_hash,
                snapshot_sha256=expect,baseline=digest(arms[0][1]),candidate=digest(arms[1][1]),
                diagnostic=digest(diag[1][1]))),flush=True)
            for mode in a.mode or ["resident","disk"]:
                for r in range(2):
                    paired(arms,snapshot,count,mode,r,a.samples,a.warmup,out)
                    out.flush()
                    print(f"{count} {mode} timing order {r}: exact",flush=True)
                paired(diag,snapshot,count,mode,0,a.diagnostic_samples,0,out,diagnostic="diagnostic")
                out.flush()
                assert digest(snapshot)==expect
                print(f"{count} {mode}: diagnostics exact, snapshot unchanged",flush=True)

if __name__=="__main__":
    main()
