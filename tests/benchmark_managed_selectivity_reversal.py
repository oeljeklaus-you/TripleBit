#!/usr/bin/env python3
"""Bounded durable updates reverse anchor selectivity, then pair WAL and checkpointed queries."""
import argparse
from collections import Counter
from contextlib import ExitStack
import hashlib
import http.client
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from urllib.parse import urlsplit

from http_service import serving

A=set(range(100))
B=set(range(50,10050))
QUERY=b"SELECT ?s ?v { ?s <urn:a> <urn:yes> . ?s <urn:b> <urn:yes> . ?s <urn:link> ?z . ?z <urn:t> ?v }"
GOLD=Counter(f"<urn:s:{i}>\t<urn:k:{i%10}>" for i in A&B)

def line(i,p,o):
    return f"<urn:s:{i}> <urn:{p}> <urn:{o}> .\n"
def source(a,b):
    links="".join(line(i,"link",f"z:{i}")+f"<urn:z:{i}> <urn:t> <urn:k:{i%10}> .\n" for i in range(20000))
    return links+"".join(line(i,"a","yes") for i in sorted(a))+"".join(line(i,"b","yes") for i in sorted(b))
def cli(binary,*args,data=None):
    return subprocess.run([binary,*args],input=data,capture_output=True,check=True,timeout=120)
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def digests(db):
    return {p.name:digest(p) for p in db.iterdir() if p.name=="HEAD" or p.suffix in (".tb",".txn")}
def profile(binary,db):
    start=perf_counter_ns()
    r=cli(binary,"dataset-profile",db,"-","--graph-memory-mib","1","--timeout-ms","30000",data=QUERY)
    wall=perf_counter_ns()-start
    assert Counter(r.stdout.decode().splitlines())==GOLD
    d=r.stderr.decode()
    def required(pattern):return int(re.search(pattern,d,re.M)[1])
    return {"query_ns":required(r"^query_elapsed_ns=(\d+)"),
            "open_ns":required(r"^dataset_open_elapsed_ns=(\d+)"),"wall_ns":wall,
            "initial_pattern":required(r"\binitial_pattern=(\d+)"),
            "estimates":list(map(int,re.findall(r"^pattern=\d+ estimated_rows=(\d+)",d,re.M))),
            "intermediates":list(map(int,re.findall(r"^pattern=\d+ intermediate_rows=(\d+)",d,re.M))),
            "phases":{n:int(v) for n,v in re.findall(r"^timing_phase=(\w+) elapsed_ns=(\d+)",d,re.M)},
            "probes":[list(map(int,row)) for row in re.findall(
                r"^pattern=\d+ phase=probe opens=(\d+) actual_rows=(\d+) chunks=(\d+) decoded_bytes=(\d+) disk_reads=(\d+) disk_hits=(\d+)",d,re.M)]}
def prepare(binary,root):
    db=root/"db"; checkpoint=root/"checkpoint"
    cli(binary,"dataset-create",db)
    cli(binary,"dataset-update",db,"-",data=("INSERT DATA {\n"+source(A,B)+"}").encode())
    cli(binary,"dataset-checkpoint",db,"--memory-mib","8")
    initial=profile(binary,db)
    assert initial["initial_pattern"]==1 and initial["estimates"][:2]==[100,10000],initial
    ids=sorted(A^B)
    with serving(binary,db,True,dataset=True,dataset_disk_reads=True,dataset_bounded_data_writes=True,
                 workers=1,timeout_ms=30000) as url:
        u=urlsplit(url); c=http.client.HTTPConnection(u.hostname,u.port,timeout=60)
        try:
            for start in range(0,len(ids),500):
                batch=ids[start:start+500]
                delete="".join(line(i,"a" if i in A else "b","yes") for i in batch)
                insert="".join(line(i,"b" if i in A else "a","yes") for i in batch)
                c.request("POST","/v1/sparql",("DELETE DATA {\n"+delete+"}; INSERT DATA {\n"+insert+"}").encode(),
                          {"Content-Type":"application/sparql-update"})
                r=c.getresponse(); body=r.read()
                assert r.status==204,(r.status,body)
        finally:c.close()
    shutil.copytree(db,checkpoint)
    cli(binary,"dataset-checkpoint",checkpoint,"--memory-mib","8")
    return initial
def verify_final(binary,db):
    expected=Counter(source(B,A).splitlines())
    r=cli(binary,"dataset-export",db,"nquads","--graph-memory-mib","8")
    actual=Counter(r.stdout.decode().splitlines())
    assert actual==expected,(len(actual),len(expected),(actual-expected).most_common(2))
    return hashlib.sha256("\n".join(sorted(actual.elements())).encode()).hexdigest()
def quantiles(samples):
    s=sorted(samples)
    return {f"p{p}_ms":round(s[math.ceil(len(s)*p/100)-1]/1e6,3) for p in (50,95)}
def benchmark(bins,db,samples,transport,reverse):
    before=digests(db)
    order=list(bins)
    if reverse:order.reverse()
    raw={mode:[] for mode in bins}
    with ExitStack() as stack:
        conns={}
        if transport=="http":
            for mode in order:
                url=urlsplit(stack.enter_context(serving(bins[mode],db,False,dataset=True,dataset_disk_reads=True,workers=1)))
                c=http.client.HTTPConnection(url.hostname,url.port,timeout=60)
                stack.callback(c.close)
                conns[mode]=c
        for i in range(samples+2):
            for mode in (order[::-1] if i%2 else order):
                if transport=="native":
                    row=profile(bins[mode],db)
                else:
                    start=perf_counter_ns()
                    c=conns[mode]
                    c.request("POST","/v1/sparql",QUERY,{"Content-Type":"application/sparql-query","Accept":"text/tab-separated-values"})
                    r=c.getresponse(); body=r.read(); wall=perf_counter_ns()-start
                    assert r.status==200,(r.status,body)
                    hdr,*lines=body.decode().splitlines()
                    assert hdr=="?s\t?v" and Counter(lines)==GOLD
                    row={"wall_ns":wall}
                if i>=2:raw[mode].append(row)
    assert before==digests(db)
    return {"transport":transport,"reverse":reverse,"samples":samples,"raw":raw,
            "timings":{mode:{key:quantiles([r[key] for r in rows]) for key in ("wall_ns","query_ns","open_ns") if key in rows[0]}
                       for mode,rows in raw.items()},"db_sha256":before}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline",type=Path);p.add_argument("candidate",type=Path)
    p.add_argument("--samples",type=int,default=15)
    p.add_argument("--existing",type=Path,help="reuse fresh fixture root with db and checkpoint")
    a=p.parse_args()
    if not 1<=a.samples<=200:p.error("samples must be 1..200")
    bins={"baseline":a.baseline.resolve(),"candidate":a.candidate.resolve()}
    with TemporaryDirectory() as temp:
        root=a.existing.resolve() if a.existing else Path(temp)
        if not a.existing: print(json.dumps({"initial":prepare(bins["baseline"],root)}),flush=True)
        # Independent exact RDF oracle, not merely two equal hashes.
        hashes={state:verify_final(bins["baseline"],root/state) for state in ("db","checkpoint")}
        assert len(set(hashes.values()))==1,hashes
        print(json.dumps({"final_oracle_sha256":hashes,"rows":50100,"result_rows":50}),flush=True)
        for transport in ("native","http"):
            for reverse in (False,True):
                for state in (("checkpoint","db") if reverse else ("db","checkpoint")):
                    print(json.dumps({"state":state,**benchmark(bins,root/state,a.samples,transport,reverse)},sort_keys=True),flush=True)
if __name__=="__main__":main()
