"""Focused original-overload transport diagnosis, separate from scaling.

Same immutable canonical synthetic workload, 1 worker / queue zero /
8 closed-loop clients, 240 attempts, no retries. Preserve exact client
transport exception/underlying errno and stack functions, HTTP body,
service metrics, sampled namespace TCP counters. Not a load-test rerun
that replaces any previous sample, and not a production target.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import os
from tempfile import TemporaryDirectory
from threading import Barrier
from time import perf_counter_ns
import traceback
from urllib.error import HTTPError, URLError
from urllib.request import Request

from benchmark_http_scaling import (EXPECTED_CLI, ITEMS, ROOT, CAP, MEDIA, SHAPES, QUERIES,
    baseline_oracle, require_count, parallel, server, metrics, full_sorted_rdf, cpu_set, opener,
    truth, manifest)
from benchmark_reference_reads import data_file
from bsbm_reads import result
from lubm_scale import digest, run

SORTED_RDF="89d4c7eb253ec0666794029e264d739d700ef5d8372a62936441ea55785f6662"


def net_counters():
    """Namespace cumulative diagnostics; deltas are not per socket."""
    values={}
    for file in ("/proc/net/netstat","/proc/net/snmp"):
        try:
            lines=Path(file).read_text().splitlines()
        except OSError:
            continue
        for head, body in zip(lines[::2],lines[1::2]):
            protocol,*keys=head.split()
            kind,*numbers=body.split()
            if kind!=protocol or len(keys)!=len(numbers):
                continue
            for key,num in zip(keys,numbers):
                if key in ("ListenOverflows","ListenDrops","TCPBacklogDrop","TCPAbortOnData",
                           "TCPAbortOnClose","TCPAbortOnTimeout","TCPAbortOnMemory","TCPAbortOnLinger",
                           "TCPAbortFailed","TCPTimeouts","OutRsts","EstabResets","AttemptFails",
                           "InErrs","RetransSegs"):
                    values[protocol.rstrip(":")+"."+key]=int(num)
    return values


def exception_detail(error,stage):
    reason=error.reason if isinstance(error,URLError) else error
    def frames(exc):
        if not isinstance(exc,BaseException):
            return []
        return [dict(module=Path(x.filename).name,function=x.name,line=x.lineno)
                for x in traceback.extract_tb(exc.__traceback__)]
    return dict(stage=stage,exception=type(error).__name__,reason_type=type(reason).__name__,
                errno=getattr(reason,"errno",None),reason=str(reason),
                exception_frames=frames(error),reason_frames=frames(reason))


def diagnostic_fetch(client,url,shape,raw,oracle):
    req=Request(url+"/v1/sparql",data=QUERIES[shape].encode(),headers={
        "Content-Type":"application/sparql-query","Accept":MEDIA,"Connection":"close"})
    began=perf_counter_ns()
    stage="client.open (connect/send/response header)"
    try:
        try:
            response=client.open(req,timeout=60)
        except HTTPError as error:
            response=error
        with response:
            status=response.status
            stage=f"response body (HTTP {status})"
            payload=response.read(CAP+1 if status==200 else 65537)
            ended=perf_counter_ns()
            assert len(payload)==int(response.headers["Content-Length"])
            if status==200:
                assert len(payload)<=CAP and response.headers.get_content_type()==MEDIA
                byte_equal=payload==raw[shape]
                if not byte_equal:
                    assert result(json.loads(payload))==oracle[shape]
                return dict(status=200,code="ok",wire_ns=ended-began,
                            bytes_equal=byte_equal,bytes=len(payload))
            assert len(payload)<65537
            parsed=json.loads(payload)
            return dict(status=status,code=parsed["code"],wire_ns=ended-began,
                        body=payload.decode("utf-8"))
    except (URLError,TimeoutError,ConnectionError,OSError) as error:
        return dict(status=0,code="transport",wire_ns=perf_counter_ns()-began,
                    **exception_detail(error,stage))


def attempts(url,raw,oracle):
    barrier=Barrier(9,timeout=30)
    def loop(i):
        client=opener()
        barrier.wait()
        out=[]
        for j in range(30):
            shape=SHAPES[(i+j+2)%len(SHAPES)]
            out.append(dict(client=i,index=j,shape=shape,**diagnostic_fetch(client,url,shape,raw,oracle)))
        return out
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures=[pool.submit(loop,i) for i in range(8)]
        began=perf_counter_ns()
        barrier.wait()
        rows=[row for f in futures for row in f.result()]
    return rows,perf_counter_ns()-began


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary",type=Path)
    p.add_argument("--server-cpus",default="4-7")
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--logs",type=Path,required=True)
    a=p.parse_args()
    assert not (os.sched_getaffinity(0)&cpu_set(a.server_cpus))
    binary=a.binary.resolve()
    assert digest(binary)==EXPECTED_CLI
    a.logs.mkdir(parents=True,exist_ok=True)
    with a.output.open("x") as out,TemporaryDirectory(prefix="tb-http-overload-diag-") as temp:
        work=Path(temp);source=work/"source.nt";snapshot=work/"snapshot.tb"
        triples=data_file(source,ITEMS)
        assert triples==999999 and digest(source)=="567656dd02ec2379b465b3595049e004a86e46269a9a06ae0031284d6641eef0"
        run(binary,"build",source,snapshot)
        fixture=(digest(source),digest(snapshot))
        rdf=full_sorted_rdf(binary,snapshot,source,work,triples,a.logs)
        assert rdf["source_sorted_sha256"]==SORTED_RDF
        oracle=truth(ITEMS)
        raw=baseline_oracle(binary,snapshot,a.server_cpus,work,oracle,a.logs/"oracle.log")
        out.write(json.dumps(dict(kind="setup",native_sha256=digest(binary),python_sha256=manifest(ROOT/"python"),
           source_sha256=fixture[0],snapshot_sha256=fixture[1],sorted_rdf=rdf,client_affinity=sorted(os.sched_getaffinity(0)),
           server_affinity=a.server_cpus,workers=1,queue=0,clients=8,attempts=240))+"\n")
        out.flush()
        with server(binary,snapshot,1,0,a.server_cpus,a.logs/"overload.log") as (url,pid):
            require_count(url,oracle)
            warm,_=parallel(url,1,6,2,raw,oracle)
            assert all(x["status"]==200 for x in warm)
            before=metrics(url);network_before=net_counters()
            rows,wall=attempts(url,raw,oracle)
            network_after=net_counters();after=metrics(url)
            require_count(url,oracle)
        assert (digest(source),digest(snapshot))==fixture
        for x in rows:
            out.write(json.dumps(dict(kind="attempt",**x))+"\n")
        counts=Counter((x["status"],x["code"]) for x in rows)
        under=Counter((x.get("exception"),x.get("reason_type"),x.get("errno"),x.get("stage"))
                      for x in rows if x["status"]==0)
        out.write(json.dumps(dict(kind="summary",counts=[dict(status=s,code=c,count=n) for (s,c),n in sorted(counts.items())],
             transport=[dict(exception=x,reason_type=y,errno=z,stage=t,count=n) for (x,y,z,t),n in under.items()],
             wall_ns=wall,metrics_before=before,metrics_after=after,network_before=network_before,
             network_after=network_after,network_delta={k:network_after[k]-network_before[k]
                          for k in network_before.keys()&network_after.keys()}))+"\n")
        out.flush()
        print(counts,under,flush=True)
        assert len(rows)==240 and counts[(200,"ok")]>0
        assert all((s,c) in ((200,"ok"),(503,"busy"),(0,"transport")) for s,c in counts)


if __name__=="__main__":main()
