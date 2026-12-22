#!/usr/bin/env python3
"""Paired, exact-result managed disk query benchmark (250,000 RDF triples)."""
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

XSD = "^^<http://www.w3.org/2001/XMLSchema#integer>"
def literal(n):
    return f'"{n}"{XSD}'
def cli(binary, *args, data=None):
    return subprocess.run([binary, *args], input=data, capture_output=True, check=True, timeout=120)
def fixture(binary, root):
    db = root / "db"
    with (root / "seed.nt").open("w") as f:
        for i in range(50000):
            f.write(f"<urn:s:{i}> <urn:p> <urn:v:{i}> .\n<urn:v:{i}> <urn:q> <urn:g:{i%250}> .\n"
                    f"<urn:g:{i%250}> <urn:r> <urn:z:{i}> .\n<urn:s:{i}> <urn:group> <urn:g:{i%250}> .\n"
                    f"<urn:s:{i}> <urn:tag> <urn:t:{i%5}> .\n")
    cli(binary, "dataset-create", db)
    cli(binary, "dataset-update", db, "-", data=b"INSERT DATA {\n" + (root/"seed.nt").read_bytes() + b"}\n")
    cli(binary, "dataset-checkpoint", db, "--memory-mib", "8")
    return db
QUERIES = {
    "point": ("SELECT ?v { <urn:s:12345> <urn:p> ?v }", ["<urn:v:12345>"], ["?v"]),
    "hops": ("SELECT ?v { <urn:s:12345> <urn:p> ?a . ?a <urn:q> ?b . ?b <urn:r> ?v }",
             [f"<urn:z:{i}>" for i in range(95, 50000, 250)], ["?v"]),
    "count": ("SELECT (COUNT(*) AS ?n) { ?s <urn:p> ?v }", [literal(50000)], ["?n"]),
    "group": ("SELECT ?g (COUNT(*) AS ?n) { ?s <urn:group> ?g } GROUP BY ?g",
              [f"<urn:g:{i}>\t{literal(200)}" for i in range(250)], ["?g","?n"]),
    "join_count": ("SELECT (COUNT(*) AS ?n) { ?s <urn:p> ?v . ?v <urn:q> <urn:g:3> }",
                   [literal(200)], ["?n"]),
}
def digests(db):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in db.iterdir() if p.name == "HEAD" or p.suffix in {".tb", ".txn"}}
def quantiles(samples):
    s=sorted(samples)
    return {f"p{p}_ms": round(s[math.ceil(len(s)*p/100)-1]/1e6,3) for p in (50,95)}
def measure(bins, db, samples, transport, reverse):
    before=digests(db)
    order=list(bins)
    if reverse: order.reverse()
    out={}
    with ExitStack() as resources:
        conns={}
        if transport=="http":
            for mode in order:
                url=urlsplit(resources.enter_context(serving(bins[mode], db, False, dataset=True,
                                                           dataset_disk_reads=True, workers=1)))
                conn=http.client.HTTPConnection(url.hostname,url.port,timeout=30)
                resources.callback(conn.close)
                conns[mode]=conn
        for name in (list(QUERIES)[::-1] if reverse else QUERIES):
            query, rows, columns=QUERIES[name]
            times={mode:[] for mode in bins}
            scans={mode:[] for mode in bins}
            expected=Counter(rows)
            for i in range(samples+2):
                for mode in (order[::-1] if i%2 else order):
                    start=perf_counter_ns()
                    if transport=="native":
                        r=cli(bins[mode],"dataset-profile",db,"-","--graph-memory-mib","1",
                              "--timeout-ms","30000",data=query.encode())
                        wall=perf_counter_ns()-start
                        observed=r.stdout.decode().splitlines()
                        diag=r.stderr.decode()
                        elapsed=int(re.search(r"^query_elapsed_ns=(\d+)",diag,re.M)[1])
                        scan=re.search(r"^timing_phase=scan elapsed_ns=(\d+)",diag,re.M)
                        scan=int(scan[1]) if scan else None
                    else:
                        conn=conns[mode]
                        conn.request("POST","/v1/sparql",query.encode(),
                                     {"Content-Type":"application/sparql-query","Accept":"text/tab-separated-values"})
                        r=conn.getresponse()
                        body=r.read()
                        wall=perf_counter_ns()-start
                        assert r.status==200,(r.status,body)
                        header,*observed=body.decode().splitlines()
                        assert header=="\t".join(columns),(header,columns)
                        elapsed=wall
                        scan=None
                    assert Counter(observed)==expected,(name,mode,Counter(observed)-expected,expected-Counter(observed))
                    if i>=2:
                        times[mode].append([elapsed,wall])
                        scans[mode].append(scan)
            out[name]={"rows":len(rows),"raw_ns":times,"scan_ns":scans,
                       "timings":{mode:{"query":quantiles([x[0] for x in y]),"wall":quantiles([x[1] for x in y])}
                                  for mode,y in times.items()}}
    assert before==digests(db), "read-only run changed frozen database"
    return {"transport":transport,"reverse":reverse,"samples":samples,"db_sha256":before,"queries":out}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline",type=Path)
    p.add_argument("candidate",type=Path)
    p.add_argument("--samples",type=int,default=30)
    p.add_argument("--existing",type=Path,help="reuse exact generated frozen dataset")
    p.add_argument("--transport",choices=["native","http","both"],default="both")
    a=p.parse_args()
    if not 1<=a.samples<=1000: p.error("samples must be 1..1000")
    bins={"baseline":a.baseline.resolve(),"candidate":a.candidate.resolve()}
    with TemporaryDirectory() as temp:
        db=a.existing.resolve() if a.existing else fixture(bins["baseline"],Path(temp))
        for transport in ("native","http") if a.transport=="both" else (a.transport,):
            for reverse in (False, True):
                print(json.dumps(measure(bins,db,a.samples,transport,reverse),sort_keys=True),flush=True)
if __name__=="__main__": main()
