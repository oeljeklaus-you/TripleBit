"""Paired HTTP CONSTRUCT reads with the same bounded disk catalog and exact RDF sets."""
import argparse
from contextlib import ExitStack
import hashlib
from http.client import HTTPConnection
import json
import math
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from urllib.parse import urlsplit
from http_service import serving

TEMPLATE="CONSTRUCT { ?s <urn:result> ?q } WHERE "
QUERY={
    "default": TEMPLATE+"{ ?s <urn:ordered> ?q . ?s <urn:delivered> ?d FILTER(?d < ?q) }",
    "named": TEMPLATE+"{ GRAPH <urn:target> { ?s <urn:ordered> ?q . ?s <urn:delivered> ?d FILTER(?d < ?q) } }",
    "cross": TEMPLATE+"{ GRAPH <urn:target> { ?s <urn:ordered> ?q } GRAPH <urn:other> { ?s <urn:delivered> ?d } FILTER(?d < ?q) }",
    "duplicate_values": TEMPLATE+"{ VALUES ?s { <urn:a> <urn:a> UNDEF } ?s <urn:ordered> ?q . ?s <urn:delivered> ?d FILTER(?d < ?q) }",
}
GOLD={b'<urn:a> <urn:result> "10"^^<http://www.w3.org/2001/XMLSchema#integer> .'}
EXTENDED_QUERY={
    "optional": TEMPLATE+"{ GRAPH <urn:target> { <urn:a> <urn:ordered> ?q . } GRAPH <urn:target> { ?s <urn:ordered> ?q OPTIONAL { ?s <urn:delivered> ?d } } }",
    "cross_optional": TEMPLATE+"{ GRAPH <urn:target> { <urn:a> <urn:ordered> ?q . ?s <urn:ordered> ?q } OPTIONAL { GRAPH <urn:other> { ?s <urn:delivered> ?d } } }",
    "union": TEMPLATE+"{ { GRAPH <urn:target> { ?s <urn:ordered> 10 . ?s <urn:ordered> ?q } } UNION { ?s <urn:ordered> 10 . ?s <urn:ordered> ?q } }",
    "path": TEMPLATE+"{ GRAPH <urn:target> { ?s <urn:next>/<urn:next> <urn:c> . ?s <urn:ordered> ?q } }",
}


DATASET_QUERY={
    "from": "CONSTRUCT { ?s <urn:result> ?q } FROM <urn:target> WHERE { ?s <urn:ordered> ?q . ?s <urn:delivered> ?d FILTER(?d < ?q) }",
    "from_union": "CONSTRUCT { ?s <urn:result> ?q } FROM <urn:target> FROM <urn:other> WHERE { ?s <urn:ordered> ?q . ?s <urn:delivered> ?d FILTER(?d < ?q) }",
    "from_named_variable": "CONSTRUCT { ?s <urn:result> ?q } FROM NAMED <urn:target> WHERE { GRAPH ?g { ?s <urn:ordered> ?q . ?s <urn:delivered> ?d FILTER(?d < ?q) } }",
    "from_and_named": "CONSTRUCT { ?s <urn:result> ?q } FROM <urn:target> FROM NAMED <urn:other> WHERE { ?s <urn:ordered> ?q GRAPH <urn:other> { ?s <urn:delivered> ?d } FILTER(?d < ?q) }",
}

EXISTS_QUERY={
    "default_exists": TEMPLATE+"{ ?s <urn:ordered> ?q FILTER EXISTS { ?s <urn:delivered> 5 } }",
    "default_not_exists": TEMPLATE+"{ ?s <urn:ordered> ?q FILTER NOT EXISTS { ?s <urn:delivered> 8 } }",
    "named_exists": TEMPLATE+"{ GRAPH <urn:target> { ?s <urn:ordered> ?q } FILTER EXISTS { GRAPH <urn:other> { ?s <urn:delivered> 5 } } }",
    "cross_not_exists": TEMPLATE+"{ GRAPH <urn:target> { ?s <urn:ordered> ?q } FILTER NOT EXISTS { ?s <urn:delivered> 8 } }",
}
def measure(binary, db, iterations, unrelated=128, noise_size=16, extended=False, dataset_clauses=False, exists=False):
    queries=EXISTS_QUERY if exists else DATASET_QUERY if dataset_clauses else EXTENDED_QUERY if extended else QUERY
    def cli(*args,data=None):
        return subprocess.check_output([binary,*args],input=data,timeout=60)
    cli("dataset-create",db)
    rows="<urn:a> <urn:ordered> 10; <urn:delivered> 5 . <urn:b> <urn:ordered> 8; <urn:delivered> 8 ."
    if extended: rows+=" <urn:a> <urn:next> <urn:b> . <urn:b> <urn:next> <urn:c> ."
    noise="".join(f" GRAPH <urn:noise:{i}> {{ "+" ".join(f"<urn:noise:{i}:{j}> <urn:p> <urn:o> ." for j in range(noise_size))+" }" for i in range(unrelated))
    cli("dataset-update",db,"-",data=("INSERT DATA { "+rows+" GRAPH <urn:target> { "+rows+" } GRAPH <urn:other> { <urn:a> <urn:delivered> 5 . <urn:b> <urn:delivered> 8 . }"+noise+" }").encode())
    before=(db/"HEAD").read_bytes()
    results=[]
    for order in ((False,True),(True,False)):
        samples={str(mode):{key:[] for key in queries} for mode in order}
        with ExitStack() as stack:
            connections={}
            for mode in order:
                url=urlsplit(stack.enter_context(serving(binary,db,False,dataset=True,dataset_disk_reads=True,
                    dataset_scope_default_reads=mode,dataset_scope_named_reads=mode,workers=1)))
                conn=HTTPConnection(url.hostname,url.port,timeout=20)
                stack.callback(conn.close)
                connections[mode]=conn
            for i in range(iterations+10):
                for key,query in queries.items():
                    for mode in (order if i%2==0 else order[::-1]):
                        conn=connections[mode]; start=perf_counter_ns()
                        conn.request("POST","/v1/sparql",query.encode(),{"Content-Type":"application/sparql-query","Accept":"application/n-triples"})
                        res=conn.getresponse();body=res.read();elapsed=perf_counter_ns()-start
                        assert res.status==200 and res.getheader("Content-Type").split(";")[0]=="application/n-triples",(res.status,body)
                        assert len(body.splitlines())==1 and set(body.splitlines())==GOLD,(key,body)
                        if i>=10: samples[str(mode)][key].append(elapsed)
        def summary(values):
            values=sorted(values)
            return {f"p{p}_ms":round(values[math.ceil(len(values)*p/100)-1]/1e6,3) for p in (50,95,99)}
        results.append({"first_mode":"scoped" if order[0] else "standard","standard":{k:summary(v) for k,v in samples["False"].items()},
                        "scoped":{k:summary(v) for k,v in samples["True"].items()}})
    assert (db/"HEAD").read_bytes()==before
    return {"binary_sha256":hashlib.sha256(binary.read_bytes()).hexdigest(),"head_sha256":hashlib.sha256(before).hexdigest(),
            "unrelated_named_graphs":unrelated,"unrelated_triples":unrelated*noise_size,"measured_queries":iterations*len(queries)*4,
            "samples_per_shape_mode_round":iterations,"warmup_per_shape_mode_round":10,"exact_rdf_results_verified":True,"rounds":results}

if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("binary",type=Path);parser.add_argument("--iterations",type=int,default=100)
    group=parser.add_mutually_exclusive_group()
    group.add_argument("--extended",action="store_true",help="Use bounded OPTIONAL/UNION/path query shapes")
    group.add_argument("--dataset-clauses",action="store_true",help="Use textual FROM/FROM NAMED query shapes")
    group.add_argument("--exists",action="store_true",help="Use flat correlated EXISTS and NOT EXISTS shapes")
    args=parser.parse_args()
    with TemporaryDirectory() as tmp:
        print(json.dumps(measure(args.binary.resolve(),Path(tmp)/"db",args.iterations,extended=args.extended,dataset_clauses=args.dataset_clauses,exists=args.exists),indent=2))
