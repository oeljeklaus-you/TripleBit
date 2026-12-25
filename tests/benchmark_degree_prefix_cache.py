"""Pinned-disk native SELECT comparison for repeated posting degree probes.

Strictly serialized A/B calls through two live Store workers; exact synthetic
expected rows calculated independently for every shape and verified across
timed/warmup/diagnostic requests. The new checked upper-tree read/reuse
counts are collected with a separate candidate-only instrumented worker.
"""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

from benchmark_reference_reads import data_file
from benchmark_restart_anchor_seek import digest, request

NS = "urn:reference:"
INT = "<http://www.w3.org/2001/XMLSchema#integer>"

def item(i):
    return f"<{NS}item:{i}>"

def value(i):
    return f'"{i%997}"^^{INT}'

def cases(count,index):
    # The 42/996 anchors exercise different window lengths and categories.
    result={}
    for anchor in (42,996):
        center=anchor%997
        query=(f"SELECT ?other ?value {{ {item(anchor)} <{NS}category> ?cat ; <{NS}value> ?middle . "
               f"?other <{NS}category> ?cat ; <{NS}value> ?value . "
               f"FILTER (?other != {item(anchor)} && ?value > (?middle - 100) && ?value < (?middle + 100)) }}")
        expected=sorted(item(i)+"\t"+value(i) for i in range(anchor%64,count,64)
                        if i!=anchor and center-100 < i%997 < center+100)
        result[f"numeric_{anchor}"]=(query,expected)
    category=42
    query=(f"SELECT ?s ?v {{ ?s <{NS}category> <{NS}group:{category}> . ?s <{NS}value> ?v }}")
    expected=sorted(item(i)+"\t"+value(i) for i in range(category,count,64))
    result["category_pair"]=(query,expected)
    anchor=index%32 if index%2==0 else (index*9973)%count
    target=(anchor+3)%count
    query=(f"SELECT ?target ?v {{ {item(anchor)} <{NS}peer> ?a . ?a <{NS}peer> ?b . "
           f"?b <{NS}peer> ?target . ?target <{NS}value> ?v }}")
    result["three_hop"]=(query,[item(target)+"\t"+value(target)])
    result["point_control"]=(f"SELECT ?v {{ {item(anchor)} <{NS}value> ?v }}",[value(anchor)])
    return result

def timed(arms,snapshot,count,round_no,samples,warmup,out):
    workers={}
    startup=arms if round_no%2==0 else list(reversed(arms))
    try:
        for name,binary in startup:
            worker=subprocess.Popen([str(binary),str(snapshot),"disk","timing"],
                stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1)
            workers[name]=worker
            assert worker.stdout.readline()=="READY\n"
        for i in range(samples+warmup):
            for shape,(query,expected) in cases(count,i).items():
                order=arms if (i//2+round_no)%2==0 else list(reversed(arms))
                values={name:request(workers[name],query,expected) for name,_ in order}
                if i>=warmup:
                    out.write(json.dumps(dict(kind="timing",items=count,round=round_no,index=i,
                        shape=shape,result_rows=len(expected),first=order[0][0],arms=values))+"\n")
        for w in workers.values():
            w.stdin.close()
            assert w.wait(timeout=15)==0
    finally:
        for w in workers.values():
            if w.poll() is None:
                w.kill()
                w.wait()

def diagnostics(binary,snapshot,count,samples,out):
    worker=subprocess.Popen([str(binary),str(snapshot)],stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,text=True,bufsize=1)
    try:
        ready=worker.stdout.readline().split()
        assert len(ready)==2 and ready[0]=="READY" and 0<int(ready[1])<=4096,ready
        size=int(ready[1])
        for i in range(samples):
            for shape,(query,expected) in cases(count,i).items():
                worker.stdin.write(query+"\n")
                worker.stdin.flush()
                header=worker.stdout.readline().split()
                assert len(header)==4 and header[0]=="OK",header
                reads,reuses,n=map(int,header[1:])
                observed=[worker.stdout.readline().rstrip("\n") for _ in range(n)]
                assert observed==expected,(shape,query,expected,observed)
                # A single mandatory fixed-predicate BGP never allocates
                # more than one cache; a single pattern never uses it.
                assert reads<=62,(shape,reads)
                if shape=="point_control":
                    assert reads==reuses==0
                elif shape.startswith("numeric") or shape=="category_pair":
                    assert reads>0 and reuses>0,(shape,reads,reuses)
                out.write(json.dumps(dict(kind="diagnostic",items=count,index=i,
                    shape=shape,result_rows=n,cache_bytes=size,
                    checked_upper_records_read=reads,checked_upper_records_reused=reuses))+"\n")
        worker.stdin.close()
        assert worker.wait(timeout=15)==0
    finally:
        if worker.poll() is None:
            worker.kill()
            worker.wait()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline_cli",type=Path)
    p.add_argument("baseline_worker",type=Path)
    p.add_argument("candidate_worker",type=Path)
    p.add_argument("diagnostic_worker",type=Path)
    p.add_argument("--items",type=int,action="append")
    p.add_argument("--samples",type=int,default=50)
    p.add_argument("--warmup",type=int,default=5)
    p.add_argument("--diagnostic-samples",type=int,default=5)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    counts=a.items or [65536,222222]
    if min(counts)<1024 or a.samples<1 or a.warmup<0 or a.diagnostic_samples<1:
        p.error("requires >=1024 items, positive samples, nonnegative warmups")
    arms=[("baseline",a.baseline_worker.resolve()),("candidate",a.candidate_worker.resolve())]
    with tempfile.TemporaryDirectory(prefix="tb-degree-prefix-") as temp, a.output.open("x") as out:
        for count in counts:
            source=Path(temp)/f"{count}.nt"
            snapshot=source.with_suffix(".tb")
            triples=data_file(source,count)
            subprocess.run([str(a.baseline_cli.resolve()),"build",str(source),str(snapshot)],
                capture_output=True,check=True)
            expect=digest(snapshot)
            print(json.dumps(dict(items=count,triples=triples,source_sha256=digest(source),
                snapshot_sha256=expect,baseline=digest(arms[0][1]),candidate=digest(arms[1][1]),
                diagnostic=digest(a.diagnostic_worker.resolve()))),flush=True)
            for round_no in range(2):
                timed(arms,snapshot,count,round_no,a.samples,a.warmup,out)
                out.flush()
                print(f"{count} timing order {round_no}: exact",flush=True)
            diagnostics(a.diagnostic_worker.resolve(),snapshot,count,a.diagnostic_samples,out)
            out.flush()
            assert digest(snapshot)==expect
            print(f"{count}: diagnostic exact, snapshot unchanged",flush=True)

if __name__=="__main__":
    main()
