"""Paired pinned-disk native SELECT comparison for ordered final pairs.

Strictly serialized A/B calls through two live Store workers; exact synthetic
expected rows calculated independently for every shape and verified across
timed/warmup/diagnostic requests. Actual profile reads and opens and ordered-probe counts are collected
in two separately profiled workers (not timed).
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
    category=(index*17)%64
    query=(f"SELECT ?s ?v {{ ?s <{NS}category> <{NS}group:{category}> . ?s <{NS}value> ?v }}")
    expected=sorted(item(i)+"\t"+value(i) for i in range(category,count,64))
    result["rotating_category_pair"]=(query,expected)
    query=(f"SELECT ?s ?v {{ ?s <{NS}category> <{NS}group:{category}> . ?v <{NS}peer> ?s }}")
    expected=sorted(item(i)+"\t"+item((i-1)%count) for i in range(category,count,64))
    result["reverse_category_pair"]=(query,expected)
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

def diagnostics(arms,snapshot,count,samples,out):
    workers={}
    try:
        for name,binary in arms:
            worker=subprocess.Popen([str(binary),str(snapshot)],stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,text=True,bufsize=1)
            workers[name]=worker
            assert worker.stdout.readline()=="READY\n"
        for i in range(samples):
            for shape,(query,expected) in cases(count,i).items():
                values={}
                for name,worker in workers.items():
                    worker.stdin.write(query+"\n")
                    worker.stdin.flush()
                    header=worker.stdout.readline().split()
                    assert len(header)==12 and header[0]=="OK",header
                    nums=list(map(int,header[1:]))
                    observed=[worker.stdout.readline().rstrip("\n") for _ in range(nums[-1])]
                    assert observed==expected,(shape,query,expected,observed)
                    values[name]=dict(zip(("opens","rows","chunks","disk_reads","disk_hits",
                        "decoded_bytes","ordered_pairs","ordered_keys","block_reuses","chunk_seeks"),nums))
                base,candidate=values["baseline"],values["candidate"]
                if shape in ("three_hop","point_control"):
                    assert candidate["ordered_pairs"]==candidate["ordered_keys"]==0
                    assert base["opens"]==candidate["opens"]
                elif count>=65536:
                    # The rotating category can contain exactly 1024 keys;
                    # the larger fixture has 3472/3473. Numeric guard can
                    # prune target rows, but all seed keys remain exact.
                    assert candidate["ordered_pairs"]==1,(shape,candidate)
                    assert candidate["ordered_keys"]>=1023
                    assert candidate["opens"]<base["opens"],(shape,values)
                    assert candidate["block_reuses"]>0
                assert base["rows"]==candidate["rows"],(shape,values)
                out.write(json.dumps(dict(kind="diagnostic",items=count,index=i,shape=shape,
                    result_rows=len(expected),arms=values))+"\n")
        for worker in workers.values():
            worker.stdin.close()
            assert worker.wait(timeout=15)==0
    finally:
        for worker in workers.values():
            if worker.poll() is None:
                worker.kill()
                worker.wait()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline_cli",type=Path)
    p.add_argument("baseline_worker",type=Path)
    p.add_argument("candidate_worker",type=Path)
    p.add_argument("baseline_diagnostic",type=Path)
    p.add_argument("candidate_diagnostic",type=Path)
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
    with tempfile.TemporaryDirectory(prefix="tb-ordered-pair-") as temp, a.output.open("x") as out:
        for count in counts:
            source=Path(temp)/f"{count}.nt"
            snapshot=source.with_suffix(".tb")
            triples=data_file(source,count)
            subprocess.run([str(a.baseline_cli.resolve()),"build",str(source),str(snapshot)],
                capture_output=True,check=True)
            expect=digest(snapshot)
            print(json.dumps(dict(items=count,triples=triples,source_sha256=digest(source),
                snapshot_sha256=expect,baseline=digest(arms[0][1]),candidate=digest(arms[1][1]),
                baseline_diagnostic=digest(a.baseline_diagnostic.resolve()),
                candidate_diagnostic=digest(a.candidate_diagnostic.resolve()))),flush=True)
            for round_no in range(2):
                timed(arms,snapshot,count,round_no,a.samples,a.warmup,out)
                out.flush()
                print(f"{count} timing order {round_no}: exact",flush=True)
            diagnostics([("baseline",a.baseline_diagnostic.resolve()),("candidate",a.candidate_diagnostic.resolve())],
                        snapshot,count,a.diagnostic_samples,out)
            out.flush()
            assert digest(snapshot)==expect
            print(f"{count}: diagnostic exact, snapshot unchanged",flush=True)

if __name__=="__main__":
    main()
