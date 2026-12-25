"""Paired HTTP source variants with identical native binary, private servers."""
import argparse
from contextlib import contextmanager, ExitStack
import json
from pathlib import Path
import select
import signal
import subprocess
import sys
import time
from urllib.request import Request,urlopen

from benchmark_query_lexical_probes import cases
from static_verify import manifest


LAUNCH="""import sys
sys.path.insert(0,sys.argv.pop(1))
from triplebit_http.server import main
try:
    main()
except KeyboardInterrupt:
    pass
"""


@contextmanager
def serving(source,binary,root,log):
    with log.open("wb") as err:
        p=subprocess.Popen([sys.executable,"-I","-c",LAUNCH,str(source),str(root),"--binary",str(binary),"--port","0",
                            "--memory-mib","64","--workers","1","--dataset","--dataset-disk-reads",
                            "--dataset-scope-default-reads","--dataset-reuse-default-reads"],
                           stdout=subprocess.PIPE,stderr=err)
        try:
            assert select.select([p.stdout],[],[],15)[0],"server startup deadline"
            url=p.stdout.readline().decode().strip()
            assert url.startswith("http://127.0.0.1:"),url
            yield url
        finally:
            if p.poll() is None:
                p.send_signal(signal.SIGINT)
                try:p.wait(timeout=15)
                except subprocess.TimeoutExpired:p.terminate();p.wait(timeout=10)
            assert p.returncode==0,(p.returncode,log)


def request(url,query,accept):
    req=Request(url+"/v1/sparql",data=query.encode(),
                headers={"Content-Type":"application/sparql-query","Accept":accept})
    start=time.perf_counter_ns()
    with urlopen(req,timeout=30) as response:
        body=response.read()
        elapsed=time.perf_counter_ns()-start
        assert int(response.headers["Content-Length"])==len(body)
        assert response.headers.get_content_type()==accept
    return body,elapsed


def run(baseline,candidate,binary,seeds,points,samples,warm,rounds,output,logs):
    root=seeds/f"seed-{points}"
    before=manifest(root)
    arms=[("baseline",baseline),("candidate",candidate)]
    logs.mkdir(parents=True,exist_ok=True)
    for r in range(rounds):
        with ExitStack() as stack:
            urls={name:stack.enter_context(serving(src,binary,root,logs/f"{points}-{r}-{name}.log"))
                  for name,src in (arms if r%2==0 else list(reversed(arms)))}
            rows=[]
            # Larger results verify exact rollover and are sampled separately
            # to keep the small-result latency measure representative.
            for i in range(samples+warm):
                qs=[(label,q,"text/tab-separated-values",expect) for label,(q,expect) in cases(points,i).items()]
                q,expect=cases(points,i)["point"]
                qs.append(("point_json",q,"application/sparql-results+json",
                           {"o":{"type":"uri","value":expect[1][1:-1]}}))
                if i<min(warm,5) or warm<=i<warm+20:
                    qs.append(("large_tsv","SELECT ?s ?o WHERE { ?s <urn:p:large> ?o } LIMIT 1024",
                               "text/tab-separated-values",None))
                for label,q,accept,expected in qs:
                    order=arms if (i//2+r)%2==0 else list(reversed(arms))
                    row=dict(case=label,index=i,hot=i%2==0,first=order[0][0],arms={})
                    replies={}
                    for name,_ in order:
                        raw,elapsed=request(urls[name],q,accept);replies[name]=raw
                        if label=="point_json":
                            assert json.loads(raw)["results"]["bindings"]==[expected],raw
                        elif label=="large_tsv":
                            lines=raw.decode().splitlines()
                            assert len(raw)>65536 and len(lines)==1025 and lines[0]=="?s\t?o"
                            assert len(set(lines[1:]))==1024
                            for line in lines[1:]:
                                s,o=line.split("\t");assert s.replace("/s/","/o/")==o
                        else:
                            assert raw.decode().splitlines()==expected,(label,q,raw)
                        row["arms"][name]={"ns":elapsed,"bytes":len(raw)}
                    assert replies["baseline"]==replies["candidate"],label
                    if i>=warm:rows.append(row)
            assert manifest(root)==before
            report=dict(points=points,round=r,exact=2*len(rows),rows=rows)
            with output.open("a") as f:f.write(json.dumps(report)+"\n")
            print(json.dumps({k:v for k,v in report.items() if k!="rows"}),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline_python",type=Path);p.add_argument("candidate_python",type=Path)
    p.add_argument("binary",type=Path);p.add_argument("--seeds",required=True,type=Path)
    p.add_argument("--points",action="append",type=int)
    p.add_argument("--samples",type=int,default=120);p.add_argument("--warmup",type=int,default=20)
    p.add_argument("--rounds",type=int,default=2)
    p.add_argument("--output",required=True,type=Path);p.add_argument("--request-logs",required=True,type=Path)
    a=p.parse_args();assert not a.output.exists()
    for n in a.points or [65536,1000000]:
        run(a.baseline_python.resolve(),a.candidate_python.resolve(),a.binary.resolve(),a.seeds.resolve(),n,
            a.samples,a.warmup,a.rounds,a.output.resolve(),a.request_logs.resolve())
