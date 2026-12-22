#!/usr/bin/env python3
"""Same committed version, paired on/off scoped reads while durable WAL grows."""
import argparse
from collections import Counter
from contextlib import ExitStack, contextmanager
import hashlib
import http.client
import json
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from urllib.parse import urlsplit

from benchmark_managed_selectivity_reversal import A, B, GOLD, source, line, cli, digests
from benchmark_managed_default_read_cache import percentile
from http_service import serving

QUERY=b"SELECT ?s ?v ?generation { ?s <urn:a> <urn:yes> . ?s <urn:b> <urn:yes> . ?s <urn:link> ?z . ?z <urn:t> ?v . <urn:batch> <urn:latest> ?generation }"
def check(body, generation):
    header,*rows=body.decode().splitlines()
    assert header=="?s\t?v\t?generation",header
    expected=Counter({row+f"\t<urn:gen:{generation}>":count for row,count in GOLD.items()})
    assert Counter(rows)==expected,(generation,rows[:2])

def rss(pid):
    try:
        match=re.search(r"^VmRSS:\s+(\d+) kB",Path(f"/proc/{pid}/status").read_text(),re.M)
        if match:return int(match[1])*1024
    except OSError: pass
    return None

@contextmanager
def native(binary,db,enabled):
    args=[binary,"dataset-protocol-worker",db,"--scope-default-reads"]
    if enabled:args.append("--reuse-default-reads")
    args.extend(["--memory-mib","1","--graph-memory-mib","1","--timeout-ms","30000"])
    p=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    def read(generation):
        start=perf_counter_ns()
        p.stdin.write(b"Q "+str(len(QUERY)).encode()+b"\n"+QUERY);p.stdin.flush()
        header=p.stdout.readline().decode().split()
        assert len(header)==6 and header[:2]==["OK","text/tab-separated-values"],header
        body=p.stdout.read(int(header[5]));elapsed=perf_counter_ns()-start
        check(body,generation)
        return {"elapsed_ns":elapsed,"current_rss":rss(p.pid)}
    try:yield read
    finally:
        p.stdin.close()
        try:p.wait(10)
        except subprocess.TimeoutExpired:p.kill();p.wait()

@contextmanager
def loopback(binary,db,enabled):
    with serving(binary,db,False,dataset=True,dataset_disk_reads=True,dataset_scope_default_reads=True,
                 dataset_reuse_default_reads=enabled,workers=1,timeout_ms=30000) as url:
        u=urlsplit(url); c=http.client.HTTPConnection(u.hostname,u.port,timeout=60)
        def read(generation):
            start=perf_counter_ns()
            c.request("POST","/v1/sparql",QUERY,{"Content-Type":"application/sparql-query","Accept":"text/tab-separated-values"})
            r=c.getresponse();body=r.read();elapsed=perf_counter_ns()-start
            assert r.status==200,(r.status,body);check(body,generation)
            return {"elapsed_ns":elapsed}
        try:yield read
        finally:c.close()

def prepare(binary,base):
    cli(binary,"dataset-create",base)
    cli(binary,"dataset-update",base,"-",data=("INSERT DATA {\n"+source(A,B)+"<urn:batch> <urn:latest> <urn:gen:0> .\n}").encode())
    cli(binary,"dataset-checkpoint",base,"--memory-mib","8")
    cli(binary,"dataset-vacuum",base)

def verify_final(binary,db,generation):
    expected=Counter((source(B,A)+f"<urn:batch> <urn:latest> <urn:gen:{generation}> .\n").splitlines())
    actual=Counter(cli(binary,"dataset-export",db,"nquads","--graph-memory-mib","8").stdout.decode().splitlines())
    assert actual==expected,(len(actual),len(expected),(actual-expected).most_common(2))
    return hashlib.sha256("\n".join(sorted(actual.elements())).encode()).hexdigest()

def measure(binary,base,db,transport,reverse,batch_size):
    shutil.copytree(base,db)
    ids=sorted(A^B); order=[False,True] if not reverse else [True,False]
    labels={False:"off",True:"on"};raw={labels[m]:[] for m in order};writes=[]
    with ExitStack() as stack:
        writer=urlsplit(stack.enter_context(serving(binary,db,True,dataset=True,dataset_disk_reads=True,
                     dataset_bounded_data_writes=True,workers=1,timeout_ms=30000)))
        c=http.client.HTTPConnection(writer.hostname,writer.port,timeout=60);stack.callback(c.close)
        readers={mode:stack.enter_context((native if transport=="native" else loopback)(binary,db,mode)) for mode in order}
        for gen,start in enumerate(range(0,len(ids),batch_size),1):
            batch=ids[start:start+batch_size]
            old=f"<urn:batch> <urn:latest> <urn:gen:{gen-1}> .\n"
            new=f"<urn:batch> <urn:latest> <urn:gen:{gen}> .\n"
            delete=old+"".join(line(i,"a" if i in A else "b","yes") for i in batch)
            insert=new+"".join(line(i,"b" if i in A else "a","yes") for i in batch)
            t=perf_counter_ns()
            c.request("POST","/v1/sparql",("DELETE DATA {\n"+delete+"}; INSERT DATA {\n"+insert+"}").encode(),
                      {"Content-Type":"application/sparql-update"})
            r=c.getresponse();body=r.read();writes.append(perf_counter_ns()-t)
            assert r.status==204,(r.status,body)
            before=digests(db)
            for mode in order if gen%2 else order[::-1]:
                raw[labels[mode]].append(readers[mode](gen))
            assert before==digests(db),"read changed committed files"
            print(f"{transport} reverse={reverse} commit {gen} exact",file=__import__("sys").stderr,flush=True)
    assert len(list(db.glob("delta-*.txn")))==len(writes),"expected pure append commits"
    result=verify_final(binary,db,len(writes))
    # First commit is the cold cache admission, not a suffix extension.
    return {"transport":transport,"reverse":reverse,"commits":len(writes),"oracle_sha256":result,
            "cold":{mode:rows[0] for mode,rows in raw.items()},
            "timings":{mode:percentile([r["elapsed_ns"] for r in rows[1:]]) for mode,rows in raw.items()},
            "write_timings":percentile(writes),"raw":raw,"writes_ns":writes,
            "native_current_rss":{mode:[r.get("current_rss") for r in rows] for mode,rows in raw.items()}}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("binary",type=Path)
    p.add_argument("--batch-size",type=int,default=500);a=p.parse_args()
    if not 200<=a.batch_size<=500:p.error("batch size 200..500 (20..50 bounded commits)")
    binary=a.binary.resolve()
    with TemporaryDirectory() as temp:
        root=Path(temp);base=root/"base";prepare(binary,base)
        print(json.dumps({"binary_sha256":hashlib.sha256(binary.read_bytes()).hexdigest(),"batch_size":a.batch_size}),flush=True)
        results=[]
        for transport in ("native","http"):
            for reverse in (False,True):
                row=measure(binary,base,root/f"{transport}-{reverse}",transport,reverse,a.batch_size)
                results.append(row["oracle_sha256"]);print(json.dumps(row,sort_keys=True),flush=True)
        assert len(set(results))==1
if __name__=="__main__":main()
