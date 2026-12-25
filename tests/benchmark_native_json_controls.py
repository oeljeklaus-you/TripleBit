"""High-sample fallback-only controls: old HTTP, candidate Q/J HTTP,
same candidate persistent direct Q/J frames. Always verify raw equality.
Candidate forced-Q server differs solely in disabling capability at startup;
no production configuration or timing instrumentation.
"""
import argparse
from collections import Counter
from contextlib import contextmanager, ExitStack
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from urllib.request import ProxyHandler, build_opener

from benchmark_native_json import QUERIES, truth, bag, uri, integer, manifest, server, fetch
from bsbm_reads import COUNT_QUERY, result
from lubm_scale import digest, run
from triplebit_http.results import encode_bindings

# benchmark_reference_reads.data_file, not the LUBM fixture generator.
from benchmark_reference_reads import data_file

MODES=("old_http","new_q_http","new_j_http","direct_q","direct_j")


@contextmanager
def direct_worker(binary,snapshot,log):
    with log.open("wb") as errors:
        p=subprocess.Popen([binary,"protocol-worker",str(snapshot),"--memory-mib","64",
                            "--timeout-ms","30000"],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=errors)
        try:
            yield p
            p.stdin.close()
            assert p.wait(timeout=15)==0
        finally:
            if p.poll() is None:
                p.kill()
                p.wait()


def direct(worker,mode,query):
    op=b"J" if mode=="direct_j" else b"Q"
    start=perf_counter_ns()
    worker.stdin.write(op+b" "+str(len(query)).encode()+b"\n"+query)
    worker.stdin.flush()
    hdr=worker.stdout.readline(192).split()
    header=perf_counter_ns()
    assert len(hdr)==6 and hdr[0]==b"OK" and hdr[1]==b"text/tab-separated-values",hdr
    size=int(hdr[5])
    assert 0<=size<16*1024,("not a fallback-only result",size)
    raw=worker.stdout.read(size)
    done=perf_counter_ns()
    assert len(raw)==size
    output=BytesIO()
    encode_bindings(BytesIO(raw),output,16*1024*1024)
    return raw,output.getvalue(),done-start,header-start,hdr[2:4]


def compare(work,binaries,roots,n,samples,warmup,out,logdir):
    source=work/"data.nt"; snapshot=work/"snapshot.tb"
    assert data_file(source,n)==n*4+(n+1)//2
    run(binaries["old"],"build",source,snapshot)
    hashes=digest(source),digest(snapshot)
    oracle=truth(n)
    cases={k:QUERIES[k] for k in ("point","properties","three_hop","group_count")}
    cases["numeric_narrow"]=QUERIES["numeric_42"].replace("middle - 100","middle - 2").replace("middle + 100","middle + 2")
    oracle["numeric_narrow"]=bag(("other","value"),
        ((uri(f"item:{i}"),integer(i%997)) for i in range(42,n,64) if i!=42 and 40<i%997<44))
    if n<=65536:
        cases["numeric_42"]=QUERIES["numeric_42"]
    opener=build_opener(ProxyHandler({}))
    for r,startup in enumerate((MODES,MODES[::-1])):
        with ExitStack() as stack:
            urls={}
            direct_p=None
            for arm in startup:
                if arm.startswith("direct"):
                    if direct_p is None:
                        direct_p=stack.enter_context(direct_worker(binaries["new"],snapshot,logdir/f"{n}-{r}-direct.log"))
                else:
                    name="old" if arm=="old_http" else "new"
                    urls[arm]=stack.enter_context(server(binaries[name],snapshot,roots[name],
                        logdir/f"{n}-{r}-{arm}.log",opener,force_q=arm=="new_q_http"))
            for step in range(samples+warmup+2):
                shape_queries={"count":COUNT_QUERY.decode()} if step in (0,samples+warmup+1) else cases
                rotate=step%len(startup)
                order=startup[rotate:]+startup[:rotate]
                if (step//len(startup))%2:
                    order=order[::-1]
                for shape,query in shape_queries.items():
                    raw={}; json_out={}; wire={}; header={}; profile={}
                    for arm in order:
                        if arm.startswith("direct"):
                            raw[arm],json_out[arm],wire[arm],header[arm],profile[arm]=direct(direct_p,arm,query.encode())
                        else:
                            json_out[arm],wire[arm],header[arm]=fetch(opener,urls[arm],query.encode())
                        assert result(json.loads(json_out[arm]))==oracle[shape],(n,r,step,shape,arm)
                    assert all(v==json_out["old_http"] for v in json_out.values())
                    assert raw["direct_q"]==raw["direct_j"] and profile["direct_q"]==profile["direct_j"]
                    if shape!="count" and step>warmup:
                        out.write(json.dumps(dict(kind="timing",items=n,round=r,shape=shape,index=step-warmup-1,
                            order=order,wire_ns=wire,header_ns=header,raw_bytes=len(raw["direct_q"]),
                            json_bytes=len(json_out["old_http"])))+"\n")
                out.flush()
        assert (digest(source),digest(snapshot))==hashes
        out.write(json.dumps(dict(kind="fixture",items=n,round=r,source_sha256=hashes[0],
            snapshot_sha256=hashes[1],calls=len(MODES)*(len(cases)*(samples+warmup)+2)))+"\n")
        out.flush()
        print(f"{n} order {r}: all fallback controls exact, direct J/Q TSV byte-identical and profile unchanged",flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("old_binary",type=Path);p.add_argument("new_binary",type=Path)
    p.add_argument("old_python",type=Path);p.add_argument("new_python",type=Path)
    p.add_argument("--items",type=int,nargs="+",default=[65536,222222])
    p.add_argument("--samples",type=int,default=100);p.add_argument("--warmup",type=int,default=5)
    p.add_argument("--output",type=Path,required=True);p.add_argument("--logs",type=Path,required=True)
    a=p.parse_args()
    assert min(a.items)>=1024 and a.samples>0 and a.warmup>0
    roots={k:getattr(a,k+"_python").resolve() for k in ("old","new")}
    binaries={k:getattr(a,k+"_binary").resolve() for k in ("old","new")}
    hashed={k:manifest(v) for k,v in roots.items()}
    assert set(hashed["old"])==set(hashed["new"])
    assert [k for k in hashed["old"] if hashed["old"][k]!=hashed["new"][k]]==["triplebit_http/server.py"]
    logdir=a.logs.resolve();logdir.mkdir(parents=True,exist_ok=True)
    with a.output.open("x") as out:
        out.write(json.dumps(dict(kind="setup",python_sha256=hashed,binary_sha256={k:digest(v) for k,v in binaries.items()},
            samples=a.samples,warmup=a.warmup,modes=MODES,affinity=sorted(os.sched_getaffinity(0))))+"\n")
        for n in a.items:
            with TemporaryDirectory(prefix="tb-native-json-fallback-") as temp:
                compare(Path(temp),binaries,roots,n,a.samples,a.warmup,out,logdir)


if __name__=="__main__": main()
