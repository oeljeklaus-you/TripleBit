"""Paired native durable recorded DATA writes spanning two registered graphs."""
import argparse
import hashlib
import json
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

GRAPHS = ("<urn:multi:a>", "<urn:multi:b>")
P = "<urn:multi:value>"

def cli(binary, *args, data=None):
    return subprocess.run([str(binary), *map(str,args)],input=data,check=True,
                          stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=240).stdout

def point(g,i):
    return f"<urn:multi:{g}:point:{i}> {P} <urn:multi:value:{i}>"

def edits(g,batch,epoch):
    return [f"<urn:multi:{g}:edit:{i}> {P} <urn:multi:epoch:{epoch}>" for i in range(batch)]

def clause(verb, groups):
    return verb+" DATA { "+" ".join(f"GRAPH {g} {{ "+" .\n".join(rows)+" . }" for g,rows in groups)+" }"

def requests(batch, n):
    for epoch in range(1,n+1):
        payload=(clause("DELETE",[(graph,edits(g,batch,epoch-1)) for g,graph in enumerate(GRAPHS)])+"; "+
                 clause("INSERT",[(graph,edits(g,batch,epoch)) for g,graph in enumerate(GRAPHS)])).encode()
        digest=hashlib.sha256(b'TripleBit direct managed SPARQL update v1\x00'+payload).hexdigest()
        key=f"{epoch:032x}"
        yield key,(key+digest).encode()+payload

def worker(binary,db):
    return subprocess.Popen([str(binary),"dataset-protocol-worker",str(db), "--bounded-data-writes",
         "--coordinate-writes","--write-receipts","--memory-mib","64","--graph-memory-mib","64","--timeout-ms","15000"],
         stdin=subprocess.PIPE,stdout=subprocess.PIPE)

def write(p,body):
    tick=time.perf_counter_ns()
    p.stdin.write(b"R "+str(len(body)).encode()+b"\n"+body); p.stdin.flush()
    head=p.stdout.readline().split()
    assert len(head)==6 and head[:2]==[b"OK",b"-"],head
    assert p.stdout.read(int(head[-1]))==b""
    return time.perf_counter_ns()-tick

def close(p):
    p.stdin.close(); assert p.wait(timeout=30)==0

def bytes_for(g, triples):
    return [f"{triple} {g} .".encode() for triple in triples]

def exact(binary,db,expected):
    actual=sorted(cli(binary,"dataset-export",db,"nquads").splitlines())
    assert actual==expected,(len(actual),len(expected))
    return hashlib.sha256(b"\n".join(actual)+b"\n").hexdigest()

def pct(a,p):
    return round(sorted(a)[(len(a)*p+99)//100-1]/1e6,4)

def manifest(db):
    return {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in db.iterdir() if p.is_file()}

def run(baseline,candidate,items,batch,n):
    with tempfile.TemporaryDirectory(prefix="multi-graph-data-") as temp:
        root=Path(temp);seed=root/"seed"
        points=[[point(g,i) for i in range(items)] for g in range(2)]
        cli(baseline,"dataset-create",seed)
        cli(baseline,"dataset-update",seed,"-",data=("; ".join("CREATE GRAPH "+g for g in GRAPHS)+"; "+
           clause("INSERT",[(graph,points[g]+edits(g,batch,0)) for g,graph in enumerate(GRAPHS)])).encode())
        cli(baseline,"dataset-checkpoint",seed,"--memory-mib","64")
        before=sorted(line for g,graph in enumerate(GRAPHS) for line in bytes_for(graph,points[g]+edits(g,batch,0)))
        after=sorted(line for g,graph in enumerate(GRAPHS) for line in bytes_for(graph,points[g]+edits(g,batch,n)))
        initial=exact(baseline,seed,before)
        initial_head=json.loads(cli(baseline,"dataset-write-receipts",seed))["version"]
        seed_manifest=manifest(seed); bodies=list(requests(batch,n))
        for arm,label in enumerate(("baseline","candidate","candidate","baseline")):
            binary=baseline if label=="baseline" else candidate
            db=root/f"arm-{arm}";shutil.copytree(seed,db)
            assert manifest(db)==seed_manifest
            p=worker(binary,db)
            try:
                latencies=[write(p,body) for _,body in bodies]
            finally:
                close(p)
            proof=exact(binary,db,after)
            version=initial_head
            for key,_ in bodies:
                receipt=json.loads(cli(binary,"dataset-write-receipt",db,key))
                assert receipt["previous_version"]==version and receipt["inserted"]==2*batch and receipt["deleted"]==2*batch,receipt
                version=receipt["committed_version"]
            assert json.loads(cli(binary,"dataset-write-receipts",db))=={"version":version,"used":n,"limit":1024,"remaining":1024-n}
            assert cli(binary,"dataset-verify",db)==b"verified\t3 graphs\n"
            head=(db/"HEAD").read_bytes(); p=worker(binary,db)
            try:
                for _,body in bodies:write(p,body)
            finally:
                close(p)
            assert (db/"HEAD").read_bytes()==head
            assert exact(binary,db,after)==proof and manifest(seed)==seed_manifest
            print(json.dumps(dict(arm=arm,mode=label,binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                per_graph_items=items,batch_per_graph=batch,writes=n,initial_sha256=initial,final_sha256=proof,
                p50_ms=pct(latencies,50),p95_ms=pct(latencies,95),writes_per_s=round(n*1e9/sum(latencies),3))),flush=True)
            shutil.rmtree(db)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline",type=Path)
    p.add_argument("candidate",type=Path)
    p.add_argument("--items",type=int,default=65536)
    p.add_argument("--batch",type=int,default=8)
    p.add_argument("--writes",type=int,default=48)
    a=p.parse_args()
    if not 1<=a.items<=500000 or not 1<=a.batch<=64 or not 20<=a.writes<=256:
        p.error("items 1..500000 per graph, batch 1..64, writes 20..256")
    run(a.baseline.resolve(),a.candidate.resolve(),a.items,a.batch,a.writes)
