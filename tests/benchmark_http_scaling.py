"""Bounded same-host standalone warm read-only HTTP scaling qualification.

Independent arithmetic result bags, exact every successful response, no
retries, bounded client concurrency and server queue. Separate overload
experiment. Server processes pinned to explicit CPUs, client harness to
other explicit CPUs on same host. Never run against a live service/data.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
import os
from pathlib import Path
import platform
import signal
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Barrier, Event, Thread
from time import monotonic, perf_counter_ns, sleep
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

from benchmark_native_json import QUERIES, truth, manifest
from benchmark_reference_reads import data_file
from bsbm_reads import COUNT_QUERY, result
from lubm_scale import digest, run

ROOT=Path(__file__).resolve().parents[1]
MEDIA="application/sparql-results+json"
CAP=16*1024*1024
SHAPES=("point","properties","three_hop","numeric_42","category_pair","group_count")
QUERIES={k:QUERIES[k] for k in SHAPES}
EXPECTED_CLI="ae50fe58e952873009c33d4788d0249db2c9da184a6fe451b9a3ce7772021eb1"
ITEMS=222222
MATRIX=tuple((w,c) for w in (1,2,4) for c in (1,4,8))


def opener():return build_opener(ProxyHandler({}))


def cpu_set(text):
    values=set()
    for token in text.split(","):
        first,sep,last=token.partition("-")
        a=int(first); b=int(last) if sep else a
        assert b>=a
        values.update(range(a,b+1))
    return values


@contextmanager
def server(binary,snapshot,workers,queue,server_cpus,log,*,python_root=None):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port=sock.getsockname()[1]
    url=f"http://127.0.0.1:{port}"
    with log.open("wb") as stream:
        p=subprocess.Popen(["taskset","-c",server_cpus,sys.executable,"-m","triplebit_http.server",
           str(snapshot),"--binary",str(binary),"--workers",str(workers),
           "--queue-size",str(queue),"--memory-mib","64","--timeout-ms","30000","--port",str(port)],
           env={**os.environ,"PYTHONPATH":str(python_root or ROOT/"python")},cwd=snapshot.parent,
           stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
        try:
            until=monotonic()+60
            client=opener()
            while p.poll() is None and monotonic()<until:
                try:
                    with client.open(url+"/v1/metrics",timeout=2) as response:
                        response.read()
                    break
                except (URLError,TimeoutError):
                    sleep(.05)
            else:
                raise RuntimeError(f"readiness failed: {log}")
            assert os.sched_getaffinity(p.pid)==cpu_set(server_cpus)
            yield url,p.pid
        finally:
            if p.poll() is None:
                os.killpg(p.pid,signal.SIGTERM)
                try:
                    p.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    os.killpg(p.pid,signal.SIGKILL)
                    p.wait()


def metrics(url):
    with opener().open(url+"/v1/metrics",timeout=10) as f:
        return f.read().decode("utf-8")


def fetch(client,url,query):
    req=Request(url+"/v1/sparql",data=query.encode(),headers={
        "Content-Type":"application/sparql-query","Accept":MEDIA,"Connection":"close"})
    began=perf_counter_ns()
    try:
        with client.open(req,timeout=60) as response:
            header=perf_counter_ns()
            payload=response.read(CAP+1)
            ended=perf_counter_ns()
            assert response.status==200 and response.headers.get_content_type()==MEDIA
            assert len(payload)<=CAP and len(payload)==int(response.headers["Content-Length"])
            return dict(status=200,code="ok",payload=payload,wire_ns=ended-began,header_ns=header-began)
    except HTTPError as error:
        with error:
            header=perf_counter_ns()
            body=error.read(65537)
            ended=perf_counter_ns()
            assert len(body)<65537 and len(body)==int(error.headers["Content-Length"])
            decoded=json.loads(body)
            assert isinstance(decoded,dict) and isinstance(decoded.get("code"),str)
            return dict(status=error.code,code=decoded["code"],wire_ns=ended-began,
                        header_ns=header-began,payload=None)
    except (URLError,TimeoutError,ConnectionError,OSError) as error:
        return dict(status=0,code=type(error).__name__,wire_ns=perf_counter_ns()-began,
                    header_ns=None,payload=None)


def require_count(url,oracle):
    observed=fetch(opener(),url,COUNT_QUERY.decode())
    assert observed["status"]==200 and result(json.loads(observed["payload"]))==oracle["count"]


def baseline_oracle(binary,snapshot,server_cpus,work,oracle,log):
    with server(binary,snapshot,1,8,server_cpus,log) as (url,pid):
        require_count(url,oracle)
        raw={}
        client=opener()
        for name,q in QUERIES.items():
            recorded=fetch(client,url,q)
            assert recorded["status"]==200 and result(json.loads(recorded["payload"]))==oracle[name],name
            raw[name]=recorded["payload"]
        require_count(url,oracle)
    return raw


def verified(client,url,shape,raw,oracle):
    observed=fetch(client,url,QUERIES[shape])
    payload=observed.pop("payload")
    if observed["status"]==200:
        # Every byte is compared to the previously independently exact
        # result, not only a sample; any different row ordering must
        # independently pass full RDF bag normalization again.
        matches=payload==raw[shape]
        if not matches:
            assert result(json.loads(payload))==oracle[shape],(shape,"wrong RDF result bag")
        observed["bytes_equal"]=matches
        observed["bytes"]=len(payload)
    return observed


def parallel(url,clients,attempts,round_no,raw,oracle):
    assert attempts%clients==0
    timings=[]
    started=[0]

    def on_start():
        started[0]=perf_counter_ns()

    barrier=Barrier(clients+1,action=on_start,timeout=30)

    def client_loop(i):
        client=opener()
        barrier.wait()
        records=[]
        for j in range(attempts//clients):
            shape=SHAPES[(j+i+round_no)%len(SHAPES)]
            observation=verified(client,url,shape,raw,oracle)
            records.append(dict(client=i,index=j,shape=shape,**observation))
        return records

    with ThreadPoolExecutor(max_workers=clients) as threads:
        futures=[threads.submit(client_loop,i) for i in range(clients)]
        barrier.wait()
        for future in futures:
            timings.extend(future.result())
    return timings,perf_counter_ns()-started[0]


def rss_monitor(pid,stop,stats):
    """Best-effort sampled summed RSS; shared pages may be double counted."""
    try:
        import psutil
    except ImportError:
        stats["available"]=False
        return
    stats.update(available=True,samples=0,peak_server_rss=0,peak_children_rss_sum=0,
                 peak_total_rss_sum=0,peak_native_children=0,native_pids=[])
    seen=set()
    service=psutil.Process(pid)
    while True:
        try:
            own=service.memory_info().rss
            children=service.children(recursive=True)
            total=0
            native=0
            for child in children:
                try:
                    total+=child.memory_info().rss
                    if "protocol-worker" in child.cmdline():
                        native+=1
                        seen.add(child.pid)
                except (psutil.NoSuchProcess,psutil.AccessDenied):
                    pass
            stats["samples"]+=1
            stats["peak_server_rss"]=max(stats["peak_server_rss"],own)
            stats["peak_children_rss_sum"]=max(stats["peak_children_rss_sum"],total)
            stats["peak_total_rss_sum"]=max(stats["peak_total_rss_sum"],own+total)
            stats["peak_native_children"]=max(stats["peak_native_children"],native)
            stats["native_pids"]=sorted(seen)
        except (psutil.NoSuchProcess,psutil.AccessDenied):
            break
        if stop.wait(.2):
            break


def one(work,binary,snapshot,source,server_cpus,workers,clients,queue,round_no,
        attempts,raw,oracle,out,logdir,overload=False,strict_warm=False):
    label=f"{round_no}-{workers}w-{clients}c-q{queue}"
    before_hash=(digest(source),digest(snapshot))
    with server(binary,snapshot,workers,queue,server_cpus,logdir/f"{label}.log") as (url,pid):
        require_count(url,oracle)
        # Warm all clients concurrently within admission capacity; in the
        # separate overload trial warm a single client only.
        warm_clients=1 if overload else clients
        warm,_=parallel(url,warm_clients,warm_clients*len(SHAPES),round_no,raw,oracle)
        warm_status=Counter((x["status"],x["code"]) for x in warm)
        warm_busy=sum((x["status"],x["code"])==(503,"busy") for x in warm)
        out.write(json.dumps(dict(kind="warmup",round=round_no,workers=workers,clients=clients,
            queue=queue,overload=overload,statuses=[dict(status=status,code=code,count=count)
                         for (status,code),count in sorted(warm_status.items())]))+"\n")
        out.flush()
        assert all(status==200 or (status,code)==(503,"busy") for status,code in warm_status),(
            "unexpected warm error",label,warm_status)
        if strict_warm:
            assert not warm_busy,("warm failure",label,warm_status)
        if warm_busy:
            print(f"{label}: {warm_busy} warm busy, retained before measured requests",flush=True)
        pre=metrics(url)
        stats={}
        stop=Event()
        sample=Thread(target=rss_monitor,args=(pid,stop,stats),daemon=True)
        sample.start()
        try:
            measurements,wall=parallel(url,clients,attempts,round_no,raw,oracle)
        finally:
            stop.set()
            sample.join(timeout=5)
        post=metrics(url)
        require_count(url,oracle)
    assert (digest(source),digest(snapshot))==before_hash
    for entry in measurements:
        out.write(json.dumps(dict(kind="sample",round=round_no,workers=workers,clients=clients,
            queue=queue,overload=overload,**entry))+"\n")
    total=Counter((x["status"],x["code"]) for x in measurements)
    successful=sum(x["status"]==200 for x in measurements)
    row=dict(kind="run",round=round_no,workers=workers,clients=clients,queue=queue,
             overload=overload,attempts=len(measurements),success=successful,wall_ns=wall,
             errors=[dict(status=status,code=code,count=count) for (status,code),count in sorted(total.items())],
             warm_count=len(warm)+2,warm_busy=warm_busy,source_sha256=before_hash[0],snapshot_sha256=before_hash[1],
             rss=stats,metrics_before=pre,metrics_after=post)
    out.write(json.dumps(row)+"\n")
    out.flush()
    print(f"{label}: {successful}/{attempts} exact OK, "+str(total)+
          f"; {successful/(wall/1e9):.1f} completed/s; RSS samples={stats.get('samples',0)}",flush=True)
    assert len(measurements)==attempts
    if overload:
        assert successful>0 and successful<attempts and all(
            status==200 or (status,code)==(503,"busy") for status,code in total),total
    # A balanced run with errors remains recorded; do not silently retry
    # or discard it. Any unexpected error is an acceptance failure.
    elif not all(status==200 for status,code in total):
        print("balanced mode had failures; recorded, no retries",flush=True)
    if stats.get("available"):
        assert stats["peak_native_children"]<=workers,stats
    return row


def full_sorted_rdf(binary,snapshot,source,work,triples,logdir):
    """Exact independent full sorted source/export equality before timing
    a rebuilt physical fixture. Stream to private files, no live data."""
    export=work/"full-export.nt"
    original_sorted=work/"source.sorted.nt"
    exported_sorted=work/"export.sorted.nt"
    with export.open("wb") as output,(logdir/"full-export.log").open("wb") as log:
        subprocess.run([binary,"query",str(snapshot),"-","--memory-mib","64","--timeout-ms","120000"],
            input=b"CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }",
            stdout=output,stderr=log,check=True,timeout=150)
    env={**os.environ,"LC_ALL":"C"}
    for original,ordered in ((source,original_sorted),(export,exported_sorted)):
        subprocess.run(["sort","-S","128M","-T",str(work),str(original),"-o",str(ordered)],
                       env=env,check=True,timeout=120)
    def count(path):
        with path.open("rb") as stream:
            return sum(1 for _ in stream)
    source_count,export_count=count(original_sorted),count(exported_sorted)
    expected,actual=digest(original_sorted),digest(exported_sorted)
    assert source_count==export_count==triples and expected==actual,(
        "rebuilt full RDF mismatch",source_count,export_count,expected,actual)
    print(f"rebuilt full RDF export exact {export_count} sorted triples, SHA256 {actual}",flush=True)
    return dict(source_sorted_sha256=expected,export_sorted_sha256=actual,count=export_count,
                export_bytes=exported_sorted.stat().st_size)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary",type=Path)
    p.add_argument("--server-cpus",default="4-7")
    p.add_argument("--items",type=int,default=ITEMS)
    p.add_argument("--attempts",type=int,default=480)
    p.add_argument("--rounds",type=int,choices=(1,2),default=2)
    p.add_argument("--smoke",action="store_true",help="small matrix only, exact harness check")
    p.add_argument("--continue-from",type=Path,help="retain initial matrix; run only missing measured modes")
    p.add_argument("--stop-on-warm-busy",action="store_true",help="initial strict-warm behavior")
    p.add_argument("--allow-rebuilt",action="store_true",
                   help="separate rebuilt physical fixture only with independently exact sorted RDF export")
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--logs",type=Path,required=True)
    a=p.parse_args()
    assert a.attempts>=48 and a.attempts%48==0
    assert a.items>=1024
    assert not a.allow_rebuilt or a.continue_from
    assert not (os.sched_getaffinity(0)&cpu_set(a.server_cpus)), "client/server CPU affinity must be disjoint"
    binary=a.binary.resolve()
    assert digest(binary)==EXPECTED_CLI
    logdir=a.logs.resolve()
    logdir.mkdir(parents=True,exist_ok=True)
    matrix=((1,1),(4,8)) if a.smoke else MATRIX
    prior=[]
    prior_setup=None
    if a.continue_from:
        assert not a.smoke
        entries=[json.loads(line) for line in a.continue_from.open()]
        prior_setup=next(e for e in entries if e["kind"]=="setup")
        prior=[e for e in entries if e["kind"]=="run"]
        assert prior_setup["items"]==a.items and prior_setup["attempts"]==a.attempts
        assert prior_setup["rounds"]==a.rounds and prior_setup["native_sha256"]==digest(binary)
        assert prior_setup["matrix"]==[list(x) for x in matrix]
        assert len({(r["round"],r["workers"],r["clients"],r["queue"]) for r in prior})==len(prior)
        assert all(sum(1 for e in entries if e["kind"]=="sample" and
            (e["round"],e["workers"],e["clients"],e["queue"])==
            (r["round"],r["workers"],r["clients"],r["queue"]))==r["attempts"] for r in prior)
    oracle=truth(a.items)
    with a.output.open("x") as out, TemporaryDirectory(prefix="tb-http-read-scaling-") as tmp:
        work=Path(tmp)
        source=work/"data.nt";snapshot=work/"snapshot.tb"
        triples=data_file(source,a.items)
        assert triples==a.items*4+(a.items+1)//2
        run(binary,"build",source,snapshot)
        source_sha,snap_sha=digest(source),digest(snapshot)
        rebuilt=None
        if prior_setup:
            assert source_sha==prior_setup["source_sha256"],("different canonical source",source_sha)
            if snap_sha!=prior_setup["snapshot_sha256"]:
                assert a.allow_rebuilt,("continuation input/snapshot differs",source_sha,snap_sha)
                rebuilt=dict(previous_snapshot_sha256=prior_setup["snapshot_sha256"],
                             rebuilt_snapshot_sha256=snap_sha,
                             exact_sorted_rdf=full_sorted_rdf(binary,snapshot,source,work,triples,logdir))
            assert manifest(ROOT/"python")==prior_setup["python_sha256"]
        # Boundary check for canonical million fixture used in prior work.
        if a.items==ITEMS:
            assert source_sha=="567656dd02ec2379b465b3595049e004a86e46269a9a06ae0031284d6641eef0"
        raw=baseline_oracle(binary,snapshot,a.server_cpus,work,oracle,logdir/"oracle.log")
        import hashlib
        out.write(json.dumps(dict(kind="setup",source_revision="f107f6ef7caa43e45b8b8dfeca6c6c75ce2a282b",
            native_revision="5bce0ed52876e76b49e1fd055b50fdcf6043b7b2",native_sha256=digest(binary),
            python_sha256=manifest(ROOT/"python"),items=a.items,triples=triples,source_sha256=source_sha,
            snapshot_sha256=snap_sha,oracle_sha256={k:hashlib.sha256(v).hexdigest() for k,v in raw.items()},
            queries=QUERIES,client_affinity=sorted(os.sched_getaffinity(0)),server_affinity=a.server_cpus,
            platform=platform.platform(),python=sys.version.split()[0],attempts=a.attempts,rounds=a.rounds,
            normal_queue=8,matrix=matrix,rebuilt_fixture=rebuilt))+"\n")
        out.flush()
        records=[r for r in prior if not r["overload"]]
        completed={(r["round"],r["workers"],r["clients"],r["queue"]) for r in prior}
        if prior_setup:
            assert {k:hashlib.sha256(v).hexdigest() for k,v in raw.items()}==prior_setup["oracle_sha256"]
            out.write(json.dumps(dict(kind="continuation",prior_file_sha256=digest(a.continue_from),
                 retained_runs=len(prior),retained_measured_attempts=sum(r["attempts"] for r in prior),
                 rebuilt_fixture=rebuilt))+"\n")
            out.flush()
        for r in range(a.rounds):
            for w,c in (matrix if r==0 else matrix[::-1]):
                if (r,w,c,8) in completed:
                    continue
                records.append(one(work,binary,snapshot,source,a.server_cpus,w,c,8,r,a.attempts,
                                   raw,oracle,out,logdir,strict_warm=a.stop_on_warm_busy))
        if not a.smoke and (2,1,8,0) not in completed:
            one(work,binary,snapshot,source,a.server_cpus,1,8,0,2,240,raw,oracle,out,logdir,overload=True)
        assert (digest(source),digest(snapshot))==(source_sha,snap_sha)
        assert len(records)==len(matrix)*a.rounds
        assert all(r["success"]==r["attempts"] and not r.get("warm_busy",0) for r in records),(
            "balanced mode failures recorded")


if __name__=="__main__":main()
