"""Paired actual loopback SPARQL requests with persistent dataset workers."""
import argparse
from contextlib import contextmanager, ExitStack, redirect_stderr
import json
from pathlib import Path
import sys
from threading import Thread
import time
from urllib.request import Request, urlopen

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"python"))
from triplebit_http.server import Endpoint
from benchmark_query_lexical_probes import cases
from static_verify import manifest


@contextmanager
def serving(binary,root):
    with Endpoint(binary,root,updates=False,memory_mib=64,workers=1,
                  dataset=True,dataset_disk_reads=True,
                  dataset_scope_default_reads=True,dataset_reuse_default_reads=True) as service:
        thread=Thread(target=service.serve_forever,kwargs={"poll_interval":.02})
        thread.start()
        try:yield f"http://127.0.0.1:{service.server_port}"
        finally:
            service.shutdown()
            thread.join()


def run(base,candidate,seeds,points,samples,warm,rounds,output):
    root=seeds/f"seed-{points}"
    assert (root/"HEAD").is_file(),root
    before=manifest(root)
    arms=[("baseline",base),("candidate",candidate)]
    for r in range(rounds):
        with ExitStack() as stack:
            urls={name:stack.enter_context(serving(binary,root))
                  for name,binary in (arms if r%2==0 else list(reversed(arms)))}
            rows=[]
            for i in range(samples+warm):
                for case,(query,expected) in cases(points,i).items():
                    order=arms if (i//2+r)%2==0 else list(reversed(arms))
                    row=dict(case=case,index=i,hot=i%2==0,first=order[0][0],arms={})
                    for name,_ in order:
                        req=Request(urls[name]+"/v1/sparql",data=query.encode(),
                                    headers={"Content-Type":"application/sparql-query",
                                             "Accept":"text/tab-separated-values"})
                        start=time.perf_counter_ns()
                        with urlopen(req,timeout=15) as response:
                            result=response.read().decode().splitlines()
                            elapsed=time.perf_counter_ns()-start
                            assert response.headers.get_content_type()=="text/tab-separated-values"
                        assert result==expected,(case,query,result,expected)
                        row["arms"][name]={"ns":elapsed}
                    if i>=warm:rows.append(row)
            assert manifest(root)==before
            report=dict(points=points,mode="loopback_http",round=r,exact=2*len(rows),rows=rows)
            with output.open("a") as f:f.write(json.dumps(report)+"\n")
            print(json.dumps({k:v for k,v in report.items() if k!="rows"}),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline",type=Path);p.add_argument("candidate",type=Path)
    p.add_argument("--seeds",required=True,type=Path)
    p.add_argument("--points",action="append",type=int)
    p.add_argument("--samples",type=int,default=160);p.add_argument("--warmup",type=int,default=20)
    p.add_argument("--rounds",type=int,default=2);p.add_argument("--output",required=True,type=Path)
    p.add_argument("--request-log",required=True,type=Path)
    a=p.parse_args()
    assert not a.output.exists()
    with a.request_log.open("w") as log,redirect_stderr(log):
        for n in a.points or [65536,1000000]:
            run(a.baseline.resolve(),a.candidate.resolve(),a.seeds.resolve(),n,
                a.samples,a.warmup,a.rounds,a.output.resolve())
