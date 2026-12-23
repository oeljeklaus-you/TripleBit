"""Paired recorded multi-graph HTTP writes, snapshot reads and WAL maintenance."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import tempfile
from threading import Barrier
from time import perf_counter_ns, sleep

from benchmark_bounded_multigraph import GRAPHS, P, point, edits, clause, bytes_for, cli, exact, manifest
from benchmark_managed_http_mix import http, Busy, WriteConflict, ReadTransportLoss, measure_ms
from installed_http_crash_receipts import service

NS=1_000_000_000

def metric_sample(port, token):
    conn=HTTPConnection("127.0.0.1",port,timeout=10)
    try:
        conn.request("GET","/v1/metrics",headers={"Authorization":"Bearer "+token})
        r=conn.getresponse(); body=r.read().decode()
        assert r.status==200
        gauges={}
        for line in body.splitlines():
            if line and not line.startswith("#") and "{" not in line:
                key,val=line.rsplit(" ",1)
                if key in ("triplebit_managed_metadata_observed","triplebit_managed_wal_segments",
                           "triplebit_process_peak_rss_bytes","triplebit_process_peak_rss_procfs_observed",
                           "triplebit_child_peak_rss_bytes"):
                    gauges[key]=int(float(val))
        assert gauges.get("triplebit_managed_metadata_observed") in (0,1)
        if "triplebit_process_peak_rss_procfs_observed" in gauges:
            assert gauges["triplebit_process_peak_rss_procfs_observed"] in (0,1)
        assert ("triplebit_managed_wal_segments" in gauges)==bool(gauges["triplebit_managed_metadata_observed"])
        return gauges
    finally: conn.close()

def read(port,token,i):
    q=f"SELECT ?v ?a ?b {{ GRAPH {GRAPHS[0]} {{ <urn:multi:0:point:{i}> {P} ?v . <urn:multi:0:edit:0> {P} ?a }} GRAPH {GRAPHS[1]} {{ <urn:multi:1:edit:0> {P} ?b }} }}"
    r=http(port,"query",q,token=token)
    assert r["head"]["vars"]==["v","a","b"] and len(r["results"]["bindings"])==1
    row=r["results"]["bindings"][0]
    assert row["v"]=={"type":"uri","value":f"urn:multi:value:{i}"} and row["a"]==row["b"]
    assert row["a"]["type"]=="uri" and row["a"]["value"].startswith("urn:multi:epoch:")
    return int(row["a"]["value"].rsplit(":",1)[1])

def catalog_bytes(db):
    files=[p.stat() for p in db.iterdir() if p.is_file()]
    return {"logical":sum(x.st_size for x in files),"allocated":sum(x.st_blocks*512 for x in files)}

def run(a):
    baseline,candidate=a.baseline.resolve(),a.candidate.resolve()
    with tempfile.TemporaryDirectory(prefix="multi-graph-http-") as temp:
        root=Path(temp);seed=root/"seed"
        points=[[point(g,i) for i in range(a.items)] for g in range(2)]
        cli(baseline,"dataset-create",seed)
        cli(baseline,"dataset-update",seed,"-",data=("; ".join("CREATE GRAPH "+g for g in GRAPHS)+"; "+
          clause("INSERT",[(graph,points[g]+edits(g,a.batch,0)) for g,graph in enumerate(GRAPHS)])).encode())
        cli(baseline,"dataset-checkpoint",seed,"--memory-mib","64")
        initial=exact(baseline,seed,sorted(line for g,graph in enumerate(GRAPHS) for line in bytes_for(graph,points[g]+edits(g,a.batch,0))))
        if a.receipt_limit != 1024:
            cli(baseline,"dataset-write-receipt-limit",seed,str(a.receipt_limit))
        initial_version=json.loads(cli(baseline,"dataset-write-receipts",seed))
        assert initial_version["used"]==0 and initial_version["limit"]==a.receipt_limit
        files=manifest(seed)
        order=("candidate",) if a.candidate_only else ("baseline","candidate","candidate","baseline")
        for arm,label in enumerate(order):
            binary=baseline if label=="baseline" else candidate
            db=root/f"arm-{arm}";shutil.copytree(seed,db); assert manifest(db)==files
            tokens={role:secrets.token_urlsafe(32) for role in ("read","write","operator")}
            auth=root/f"auth-{arm}.json"
            fd=os.open(auth,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(fd,"w") as f:
                json.dump({"version":1,"tokens":[{"role":r,"sha256":hashlib.sha256(t.encode()).hexdigest()} for r,t in tokens.items()]},f)
            params=("--memory-mib","64","--workers","4","--queue-size","16","--timeout-ms","15000")
            with service(a.launcher.resolve(),binary,db,auth,True,extra_flags=params) as (_,port):
                assert read(port,tokens["read"],0)==0
                start=perf_counter_ns()+NS
                barrier=Barrier(4,timeout=8)
                def wait_slot(due,period):
                    now=perf_counter_ns()
                    if due>now:sleep((due-now)/NS)
                    begun=perf_counter_ns()
                    return begun if begun<due+period else None
                def writer():
                    barrier.wait()
                    last=0; events=[]
                    period=int(a.write_interval*NS)
                    for i in range(a.writes):
                        due=start+i*period+NS//4; begun=wait_slot(due,period)
                        key=f"{i+1:032x}"
                        if begun is None:
                            events.append({"slot":i,"id":key,"status":"missed"});continue
                        epoch=i+1
                        q=clause("DELETE",[(graph,edits(g,a.batch,last)) for g,graph in enumerate(GRAPHS)])+"; "+clause("INSERT",[(graph,edits(g,a.batch,epoch)) for g,graph in enumerate(GRAPHS)])
                        try:
                            http(port,"update",q,token=tokens["write"],write_id=key)
                            last=epoch; status="ok"
                        except Busy: status="busy"
                        except WriteConflict: status="conflict"
                        end=perf_counter_ns()
                        events.append({"slot":i,"id":key,"status":status,"epoch":epoch if status=="ok" else None,
                                       "start_ns":begun-start,"end_ns":end-start,"due_latency_ns":end-due,"service_ns":end-begun})
                    return events,last
                def reader(index):
                    barrier.wait()
                    period=NS//a.read_rate
                    count=int(a.writes*a.write_interval*a.read_rate)
                    events=[];last=0
                    for i in range(count):
                        due=start+i*period+(1+2*index)*period//4
                        begun=wait_slot(due,period)
                        if begun is None:events.append({"slot":i,"status":"missed"});continue
                        try:
                            epoch=read(port,tokens["read"],(index*53+i*97)%a.items)
                            assert epoch>=last,(index,epoch,last)
                            last=epoch; status="ok"
                        except Busy: epoch=None; status="busy"
                        except ReadTransportLoss: epoch=None; status="transport_loss"
                        end=perf_counter_ns()
                        events.append({"slot":i,"status":status,"epoch":epoch,"start_ns":begun-start,
                                       "end_ns":end-start,"due_latency_ns":end-due,"service_ns":end-begun})
                    return events
                def maintenance():
                    barrier.wait()
                    events=[]
                    for number in range(1,a.maintenance_passes+1):
                        frac=number/(a.maintenance_passes+1)
                        due=start+int(a.writes*a.write_interval*NS*frac)-NS//5
                        if due>perf_counter_ns():sleep((due-perf_counter_ns())/NS)
                        before=metric_sample(port,tokens["operator"])
                        tick=perf_counter_ns()
                        command=[str(binary),"dataset-checkpoint",str(db),"--wal-only","--yield-to-writes",
                                 "--memory-mib","64","--with-receipt"]
                        if a.publication_retry_ms:
                            command.extend(("--timeout-ms","15000"))
                            if label=="candidate":
                                command.extend(("--publication-retry-ms",str(a.publication_retry_ms)))
                        p=subprocess.run(command,capture_output=True,timeout=120)
                        assert p.returncode in (0,75),(p.returncode,p.stderr)
                        elapsed=perf_counter_ns()-tick
                        report=json.loads(p.stdout) if p.returncode==0 else None
                        events.append({"offset_ns":tick-start,"elapsed_ns":elapsed,"result":report,
                                       "deferred":p.returncode==75,"publication_retry_ms":a.publication_retry_ms if label=="candidate" else 0,"metrics_before":before,"files_after":catalog_bytes(db)})
                    return events
                with ThreadPoolExecutor(max_workers=4) as e:
                    w=e.submit(writer);r1=e.submit(reader,0);r2=e.submit(reader,1);m=e.submit(maintenance)
                    write_events,last=w.result();readers=[r1.result(),r2.result()];maintenance_events=m.result()
                final_metrics=metric_sample(port,tokens["operator"])
                assert read(port,tokens["read"],0)==last
            confirmed=[x for x in write_events if x["status"]=="ok"]
            observed={event["epoch"] for reader_events in readers for event in reader_events if event["status"]=="ok"}
            assert observed<={0,*[x["epoch"] for x in confirmed]}
            versions={}
            for event in write_events:
                receipt=json.loads(cli(binary,"dataset-write-receipt",db,event["id"]))
                if event["status"]=="ok":
                    assert receipt["inserted"]==2*a.batch and receipt["deleted"]==2*a.batch
                    assert receipt["previous_version"] not in versions
                    versions[receipt["previous_version"]]=receipt["committed_version"]
                else: assert receipt["status"]=="not_observed",receipt
            for event in maintenance_events:
                report=event["result"]
                if report and report["status"]=="compacted":
                    assert report["previous_version"] not in versions
                    versions[report["previous_version"]]=report["committed_version"]
            v=initial_version["version"]; visited=set()
            while v in versions:
                assert v not in visited;visited.add(v);v=versions[v]
            usage=json.loads(cli(binary,"dataset-write-receipts",db))
            assert v==usage["version"] and len(visited)==len(versions)
            assert usage["used"]==len(confirmed) and usage["limit"]==initial_version["limit"]
            expected=sorted(line for g,graph in enumerate(GRAPHS) for line in bytes_for(graph,points[g]+edits(g,a.batch,last)))
            digest=exact(binary,db,expected)
            assert cli(binary,"dataset-verify",db)==b"verified\t3 graphs\n"
            with service(a.launcher.resolve(),binary,db,auth,True,extra_flags=params) as (_,port):
                assert read(port,tokens["read"],0)==last
                prior=0
                for event in confirmed:
                    epoch=event["epoch"]
                    q=clause("DELETE",[(graph,edits(g,a.batch,prior)) for g,graph in enumerate(GRAPHS)])+"; "+clause("INSERT",[(graph,edits(g,a.batch,epoch)) for g,graph in enumerate(GRAPHS)])
                    http(port,"update",q,token=tokens["write"],write_id=event["id"])
                    prior=epoch
            assert json.loads(cli(binary,"dataset-write-receipts",db))==usage
            assert exact(binary,db,expected)==digest and manifest(seed)==files
            read_flat=[x for stream in readers for x in stream]
            def stats(events):
                ok=[x for x in events if x["status"]=="ok"]
                result={status:sum(x["status"]==status for x in events) for status in ("ok","missed","busy","conflict","transport_loss")}
                assert sum(result.values())==len(events)
                # The extended window must not report a P99 from fewer than
                # 1,000 confirmed samples, or miscount rejected/missed slots.
                strict=a.writes>512
                return {**result,"latency":measure_ms([x["due_latency_ns"] for x in ok],fixed=strict),"service":measure_ms([x["service_ns"] for x in ok],fixed=strict)}
            print(json.dumps({"arm":arm,"mode":label,"binary_sha256":hashlib.sha256(binary.read_bytes()).hexdigest(),"items_per_graph":a.items,"writes_offered":a.writes,"receipt_limit":a.receipt_limit,"maintenance_passes":a.maintenance_passes,"write_interval_s":a.write_interval,"read_rate_per_client":a.read_rate,"reads_offered":len(read_flat),"initial_rdf_sha256":initial,"final_rdf_sha256":digest,"write_stats":stats(write_events),"read_stats":stats(read_flat),"maintenance":maintenance_events,"final_metrics":final_metrics,"final_catalog_bytes":catalog_bytes(db),"receipt_usage":usage,"write_events":write_events,"read_events":readers}),flush=True)
            shutil.rmtree(db)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline",type=Path);p.add_argument("candidate",type=Path);p.add_argument("launcher",type=Path)
    p.add_argument("--items",type=int,default=65536);p.add_argument("--batch",type=int,default=8)
    p.add_argument("--writes",type=int,default=24);p.add_argument("--write-interval",type=float,default=2)
    p.add_argument("--read-rate",type=int,default=2)
    p.add_argument("--candidate-only",action="store_true",help="separate candidate-only offered-load stress, not paired evidence")
    p.add_argument("--publication-retry-ms",type=int,default=0,help="compare yielding default vs candidate bounded publication retry")
    p.add_argument("--receipt-limit",type=int,choices=(1024,4096),default=1024,
                   help="explicit disposable catalog receipt capacity; extended windows require 4096")
    p.add_argument("--maintenance-passes",type=int,default=2,
                   help="evenly spaced WAL-only maintenance slots; default matches prior benchmark")
    a=p.parse_args()
    max_writes=3600 if a.candidate_only and a.receipt_limit==4096 else 512
    max_passes=64 if a.candidate_only and a.receipt_limit==4096 else 32
    if a.items<1 or a.batch<1 or not 3<=a.writes<=max_writes or a.write_interval<(.05 if a.candidate_only or a.publication_retry_ms else .5) or not 0<=a.publication_retry_ms<=1000 or not 1<=a.read_rate<=10 or not 1<=a.maintenance_passes<=max_passes or (a.writes>512 and a.writes*a.write_interval>300):
        p.error("invalid bounded fixture workload")
    run(a)
