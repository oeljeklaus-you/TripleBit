#!/usr/bin/env python3
"""Exact, paired bounded disk joins over a 920,209-triple LUBM-shaped fixture."""
import argparse
from collections import Counter
from contextlib import ExitStack
import hashlib
import http.client
import json
import math
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from urllib.parse import urlsplit

from http_service import serving
from lubm_scale import fixture, shapes, iri, ONTOLOGY

def cli(binary,*args,data=None):
    return subprocess.run([binary,*args],input=data,capture_output=True,check=True,timeout=180)

PREFIX=f"PREFIX ub: <{ONTOLOGY}>\n"
XSD="^^<http://www.w3.org/2001/XMLSchema#integer>"

def digest(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024), b""): h.update(chunk)
    return h.hexdigest()

def prepare(binary,root):
    source=root/"source.nt"
    triples,expected=fixture(source,64,2048)
    assert triples==920209
    db=root/"db"
    cli(binary,"dataset-create",db)
    cli(binary,"dataset-update",db,"-",data=b"INSERT DATA {\n"+source.read_bytes()+b"}\n")
    cli(binary,"dataset-checkpoint",db,"--memory-mib","8")
    for key in ("q1","q2","q9"):
        (root/(key+".rq")).write_text(dict(shapes())[key])
        (root/(key+".expected")).write_text("".join("\t".join(row)+"\n" for row,n in expected[key].items() for _ in range(n)))
    return db

def queries(root):
    out={}
    out["point"]=(PREFIX+f"SELECT ?o {{ {iri('d0/s0')} ub:memberOf ?o }}",Counter([iri("d0")]),["?o"])
    out["chain"]=(PREFIX+f"SELECT ?u {{ {iri('d0/s0')} ub:memberOf ?d . ?d ub:subOrganizationOf ?u }}",
                  Counter([iri("u0")]),["?u"])
    out["star"]=(PREFIX+f"SELECT ?course ?teacher {{ {iri('d0/s0')} ub:takesCourse ?course . {iri('d0/s0')} ub:advisor ?teacher . ?teacher ub:teacherOf ?course }}",
                Counter(f"{iri('d0/c'+str(i))}\t{iri('d0/t0')}" for i in (0,8)),["?course","?teacher"])
    q=(root/"q1.rq").read_text()
    out["q1"]=(q,Counter((root/"q1.expected").read_text().splitlines()),["?student"])
    for source,var,value,name,col,projection in (
        ("q2","department",iri("d0"),"q2-d0",2,["?student","?school"]),
        ("q9","teacher",iri("d0/t0"),"q9-t0",1,["?student","?course"])):
        q=(root/(source+".rq")).read_text()
        original_projection="SELECT ?student ?school ?department" if source=="q2" else "SELECT ?student ?teacher ?course"
        q=q.replace(original_projection,"SELECT "+" ".join(projection)).replace("?"+var,value)
        expected=Counter()
        for row in (root/(source+".expected")).read_text().splitlines():
            cols=row.split("\t")
            if cols[col]==value: expected["\t".join(cols[:col]+cols[col+1:])]+=1
        out[name]=(q,expected,projection)
    q,expected,_=out["q2-d0"]
    out["count"]=(q.replace("SELECT ?student ?school","SELECT (COUNT(*) AS ?n)"),
                  Counter([f'"{sum(expected.values())}"{XSD}']),["?n"])
    assert {k:sum(v[1].values()) for k,v in out.items()}==dict(point=1,chain=1,star=2,q1=1536,**{"q2-d0":1317,"q9-t0":288,"count":1})
    return out

def snapshot_digest(db):
    return {p.name:digest(p) for p in db.iterdir() if p.name=="HEAD" or p.suffix in (".tb",".txn")}

def quantiles(samples):
    s=sorted(samples)
    return {f"p{p}_ms":round(s[math.ceil(len(s)*p/100)-1]/1e6,3) for p in (50,95)}

def profile(binary,db,query):
    begin=perf_counter_ns()
    r=cli(binary,"dataset-profile",db,"-","--graph-memory-mib","1","--timeout-ms","30000",data=query.encode())
    wall=perf_counter_ns()-begin
    diag=r.stderr.decode()
    phase={n:int(v) for n,v in re.findall(r"^timing_phase=(\w+) elapsed_ns=(\d+)",diag,re.M)}
    elapsed=int(re.search(r"^query_elapsed_ns=(\d+)",diag,re.M)[1])
    scan=re.findall(r"^pattern=\d+ phase=probe opens=(\d+) actual_rows=(\d+) chunks=(\d+) decoded_bytes=(\d+) disk_reads=(\d+) disk_hits=(\d+)",diag,re.M)
    # Aggregate subplans expose counters separately; preserve raw evidence.
    stats={"phase":phase,"scan_counts":[list(map(int,row)) for row in scan],"query_ns":elapsed,"wall_ns":wall}
    return Counter(r.stdout.decode().splitlines()),stats

def measure(bins,db,workload,samples,transport,reverse):
    before=snapshot_digest(db)
    order=list(bins)
    if reverse: order.reverse()
    results={}
    with ExitStack() as stack:
        conns={}
        if transport=="http":
            for mode in order:
                url=urlsplit(stack.enter_context(serving(bins[mode],db,False,dataset=True,dataset_disk_reads=True,workers=1)))
                conn=http.client.HTTPConnection(url.hostname,url.port,timeout=60)
                stack.callback(conn.close)
                conns[mode]=conn
        for key in (list(workload)[::-1] if reverse else workload):
            query,expected,columns=workload[key]
            saved={mode:[] for mode in bins}
            for i in range(samples+2):
                for mode in (order[::-1] if i%2 else order):
                    if transport=="native":
                        bag,stats=profile(bins[mode],db,query)
                    else:
                        begin=perf_counter_ns()
                        c=conns[mode]
                        c.request("POST","/v1/sparql",query.encode(),
                                  {"Content-Type":"application/sparql-query","Accept":"text/tab-separated-values"})
                        r=c.getresponse()
                        body=r.read()
                        wall=perf_counter_ns()-begin
                        assert r.status==200,(r.status,body[:500])
                        header,*lines=body.decode().splitlines()
                        assert header=="\t".join(columns),(header,columns)
                        bag=Counter(lines)
                        stats={"query_ns":wall,"wall_ns":wall}
                    assert bag==expected,(key,mode,sum(bag.values()),sum(expected.values()),(bag-expected).most_common(2))
                    if i>=2: saved[mode].append(stats)
            results[key]={"rows":sum(expected.values()),"raw":saved,
                          "timings":{mode:{field:quantiles([s[field] for s in values]) for field in ("query_ns","wall_ns")}
                                     for mode,values in saved.items()}}
    assert before==snapshot_digest(db)
    return {"transport":transport,"reverse":reverse,"samples":samples,"db_sha256":before,"queries":results}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline",type=Path)
    p.add_argument("candidate",type=Path)
    p.add_argument("--samples",type=int,default=15)
    p.add_argument("--existing",type=Path,help="reuse generated fixture root including source and oracle bags")
    p.add_argument("--transport",choices=("native","http","both"),default="both")
    a=p.parse_args()
    if not 1<=a.samples<=200: p.error("samples must be 1..200")
    bins={"baseline":a.baseline.resolve(),"candidate":a.candidate.resolve()}
    with TemporaryDirectory() as temp:
        root=a.existing.resolve() if a.existing else Path(temp)
        db=root/"db" if a.existing else prepare(bins["baseline"],root)
        assert digest(root/"source.nt")=="f18889e440a7b8eac5e9d07f98a61b12ff5fb92180054910590a72a738d77fe4"
        workload=queries(root)
        for t in ("native","http") if a.transport=="both" else (a.transport,):
            for reverse in (False,True):
                print(json.dumps(measure(bins,db,workload,a.samples,t,reverse),sort_keys=True),flush=True)
if __name__=="__main__": main()
