#!/usr/bin/env python3
"""Pair verified replay reuse on/off using one exact binary and frozen catalog."""
import argparse
from contextlib import ExitStack, contextmanager
from collections import Counter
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

from benchmark_managed_selectivity_reversal import prepare, verify_final, digests, QUERY, GOLD
from http_service import serving

def percentile(ns):
    items=sorted(ns)
    return {f"p{p}_ms": round(items[math.ceil(p*len(items)/100)-1]/1e6,3) for p in (50,95)}

def check(body):
    hdr,*lines=body.decode().splitlines()
    assert hdr=="?s\t?v" and Counter(lines)==GOLD

@contextmanager
def native(binary,db,enabled):
    args=[binary,"dataset-protocol-worker",db,"--scope-default-reads"]
    if enabled: args.append("--reuse-default-reads")
    args.extend(["--memory-mib","1","--graph-memory-mib","1","--timeout-ms","30000"])
    p=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    def read():
        start=perf_counter_ns()
        p.stdin.write(b"Q "+str(len(QUERY)).encode()+b"\n"+QUERY)
        p.stdin.flush()
        header=p.stdout.readline().decode().split()
        assert len(header)==6 and header[:2]==["OK","text/tab-separated-values"],header
        body=p.stdout.read(int(header[5]));elapsed=perf_counter_ns()-start
        assert len(body)==int(header[5]);check(body)
        row={"elapsed_ns":elapsed,"rss":int(header[4])}
        # Linux current resident bytes, measured after the timed reply.
        # The process-reported peak may inherit its spawning parent's peak.
        try:
            status=Path(f"/proc/{p.pid}/status").read_text()
            match=re.search(r"^VmRSS:\s+(\d+) kB",status,re.M)
            if match:row["current_rss"]=int(match[1])*1024
        except OSError:
            pass
        return row
    try:yield read
    finally:
        p.stdin.close()
        try:p.wait(timeout=10)
        except subprocess.TimeoutExpired:p.kill();p.wait()

@contextmanager
def loopback(binary,db,enabled):
    with serving(binary,db,False,dataset=True,dataset_disk_reads=True,dataset_scope_default_reads=True,
                 dataset_reuse_default_reads=enabled,workers=1) as url:
        u=urlsplit(url);c=http.client.HTTPConnection(u.hostname,u.port,timeout=60)
        def read():
            start=perf_counter_ns()
            c.request("POST","/v1/sparql",QUERY,{"Content-Type":"application/sparql-query","Accept":"text/tab-separated-values"})
            r=c.getresponse();body=r.read();elapsed=perf_counter_ns()-start
            assert r.status==200,(r.status,body);check(body)
            return {"elapsed_ns":elapsed}
        try: yield read
        finally:c.close()

def measure(binary,db,samples,transport,reverse):
    before=digests(db); order=[False,True] if not reverse else [True,False]
    modes={False:"off",True:"on"};raw={modes[key]:[] for key in order}
    with ExitStack() as stack:
        reads={mode:stack.enter_context((native if transport=="native" else loopback)(binary,db,mode)) for mode in order}
        cold={modes[mode]:reads[mode]() for mode in order}
        for i in range(samples+2):
            for mode in (order if i%2==0 else order[::-1]):
                row=reads[mode]()
                if i>=2:raw[modes[mode]].append(row)
    assert before==digests(db)
    return {"transport":transport,"reverse":reverse,"samples":samples,"cold":cold,"raw":raw,
            "timings":{mode:percentile([r["elapsed_ns"] for r in rows]) for mode,rows in raw.items()},
            "peak_rss":{mode:max((r.get("rss",0) for r in [cold[mode],*rows]),default=0)
                        for mode,rows in raw.items()},"db_sha256":before}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary",type=Path)
    p.add_argument("--existing",type=Path)
    p.add_argument("--samples",type=int,default=30)
    a=p.parse_args()
    if a.samples<25 or a.samples>1000:p.error("samples 25..1000")
    binary=a.binary.resolve()
    with TemporaryDirectory() as temp:
        root=a.existing.resolve() if a.existing else Path(temp)
        if not a.existing:prepare(binary,root)
        hashes={state:verify_final(binary,root/state) for state in ("db","checkpoint")}
        assert len(set(hashes.values()))==1
        print(json.dumps({"final_oracle":hashes,"binary_sha256":hashlib.sha256(binary.read_bytes()).hexdigest()}),flush=True)
        for transport in ("native","http"):
            for reverse in (False,True):
                for state in (("checkpoint","db") if reverse else ("db","checkpoint")):
                    print(json.dumps({"state":state,**measure(binary,root/state,a.samples,transport,reverse)},sort_keys=True),flush=True)
if __name__=="__main__":main()
