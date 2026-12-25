"""Same-physical-fixture A/B of bounded early refusal drain.

Both arms use the same verified native CLI, immutable logical/physical
snapshot, exact canonical RDF export and six exact oracle bags. Candidate
diff is only the refusal drain module and server integration. Two
reversed arm orders; each 1 worker, queue zero, 8 closed-loop clients,
240 attempts, no retries and complete transport diagnostic records.
No throughput claim; acceptance requires all candidate failures be
explicit 503 busy with zero transport loss in both orders.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmark_http_scaling import (EXPECTED_CLI, ITEMS, ROOT, SHAPES, QUERIES,
    require_count, parallel, server, metrics, full_sorted_rdf, cpu_set, opener,
    fetch, truth, manifest)
from benchmark_reference_reads import data_file
from bsbm_reads import result
from lubm_scale import digest, run
from http_overload_transport import SORTED_RDF, net_counters, attempts


def oracle_bytes(binary,snapshot,server_cpus,log,oracle,python_root):
    with server(binary,snapshot,1,8,server_cpus,log,python_root=python_root) as (url,pid):
        require_count(url,oracle)
        raw={}
        client=opener()
        for name,q in QUERIES.items():
            observed=fetch(client,url,q)
            assert observed["status"]==200 and result(json.loads(observed["payload"]))==oracle[name],name
            raw[name]=observed["payload"]
        require_count(url,oracle)
    return raw


def compare(work,binary,roots,server_cpus,out,logdir):
    source=work/"source.nt";snapshot=work/"snapshot.tb"
    triples=data_file(source,ITEMS)
    assert triples==999999
    assert digest(source)=="567656dd02ec2379b465b3595049e004a86e46269a9a06ae0031284d6641eef0"
    run(binary,"build",source,snapshot)
    fixture=digest(source),digest(snapshot)
    rdf=full_sorted_rdf(binary,snapshot,source,work,triples,logdir)
    assert rdf["source_sorted_sha256"]==SORTED_RDF
    oracle=truth(ITEMS)
    raw=oracle_bytes(binary,snapshot,server_cpus,logdir/"old-oracle.log",oracle,roots["old"])
    assert oracle_bytes(binary,snapshot,server_cpus,logdir/"new-oracle.log",oracle,roots["new"])==raw
    hashed={k:manifest(v) for k,v in roots.items()}
    assert set(hashed["new"])-set(hashed["old"])=={"triplebit_http/refusal_drain.py"}
    assert not set(hashed["old"])-set(hashed["new"])
    assert [k for k in hashed["old"] if hashed["old"][k]!=hashed["new"][k]]==["triplebit_http/server.py"]
    out.write(json.dumps(dict(kind="setup",native_sha256=digest(binary),python_sha256=hashed,
         source_sha256=fixture[0],snapshot_sha256=fixture[1],sorted_rdf=rdf,
         oracle_sha256={k:sha256(v).hexdigest() for k,v in raw.items()},
         client_affinity=sorted(os.sched_getaffinity(0)),server_affinity=server_cpus,
         workers=1,queue=0,clients=8,attempts=240))+"\n")
    out.flush()
    accepted=[]
    for r,order in enumerate((("old","new"),("new","old"))):
        for arm in order:
            with server(binary,snapshot,1,0,server_cpus,logdir/f"{r}-{arm}.log",python_root=roots[arm]) as (url,pid):
                require_count(url,oracle)
                warm,_=parallel(url,1,6,2,raw,oracle)
                assert all(x["status"]==200 for x in warm)
                pre=metrics(url);net0=net_counters()
                rows,wall=attempts(url,raw,oracle)
                net1=net_counters();post=metrics(url)
                require_count(url,oracle)
            assert (digest(source),digest(snapshot))==fixture
            for x in rows:
                out.write(json.dumps(dict(kind="attempt",round=r,arm=arm,**x))+"\n")
            counts=Counter((x["status"],x["code"]) for x in rows)
            transport=Counter((x.get("exception"),x.get("reason_type"),x.get("errno"),x.get("stage"))
                            for x in rows if x["status"]==0)
            out.write(json.dumps(dict(kind="summary",round=r,arm=arm,
                counts=[dict(status=s,code=c,count=n) for (s,c),n in sorted(counts.items())],
                transport=[dict(exception=x,reason_type=y,errno=z,stage=t,count=n) for (x,y,z,t),n in transport.items()],
                wall_ns=wall,metrics_before=pre,metrics_after=post,network_before=net0,network_after=net1,
                network_delta={k:net1[k]-net0[k] for k in net0.keys()&net1.keys()}))+"\n")
            out.flush()
            print(f"{r} {arm}: {counts}; {transport}",flush=True)
            assert len(rows)==240 and counts[(200,"ok")]>0
            assert all((s,c) in ((200,"ok"),(503,"busy"),(0,"transport")) for s,c in counts)
            if arm=="new":
                accepted.append(counts[(0,"transport")]==0 and counts[(503,"busy")]>0)
    assert all(accepted),"candidate clean-refusal target failed in at least one order"


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary",type=Path)
    p.add_argument("old_python",type=Path)
    p.add_argument("new_python",type=Path)
    p.add_argument("--server-cpus",default="4-7")
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--logs",type=Path,required=True)
    a=p.parse_args()
    assert not (os.sched_getaffinity(0)&cpu_set(a.server_cpus))
    binary=a.binary.resolve()
    assert digest(binary)==EXPECTED_CLI
    roots={k:getattr(a,k+"_python").resolve() for k in ("old","new")}
    a.logs.mkdir(parents=True,exist_ok=True)
    with a.output.open("x") as out,TemporaryDirectory(prefix="tb-http-refusal-ab-") as temp:
        compare(Path(temp),binary,roots,a.server_cpus,out,a.logs.resolve())


if __name__=="__main__":main()
