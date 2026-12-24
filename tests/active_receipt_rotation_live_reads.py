"""Fixed-arrival snapshot readers through a coordinated recorded-write pause and rotation."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
from http.client import HTTPConnection
import json
import math
from pathlib import Path
import secrets
import tempfile
from threading import Event
from time import perf_counter_ns, sleep

from active_receipt_rotation_million import BATCH
from benchmark_bounded_multigraph import GRAPHS, P, point, edits, clause, bytes_for, cli, exact
from installed_http_crash_receipts import service
from triplebit_http import Client, ServiceError

NS=1_000_000_000
CAPACITY=4096
WARNING=640
PREFILL=3072
POST_SLOTS=384

def qualify(binary,launcher,root,items):
    live,backup,candidate=(root/n for n in ("live","backup","candidate"))
    points=[[point(g,i) for i in range(items)] for g in range(2)]
    def native(*args,data=None):return cli(binary,*args,data=data)
    def obj(*args):return json.loads(native(*args))
    def expected(epoch):return sorted(r for i,g in enumerate(GRAPHS) for r in bytes_for(g,points[i]+edits(i,BATCH,epoch)))
    def payload(old,new):return clause("DELETE",[(g,edits(i,BATCH,old)) for i,g in enumerate(GRAPHS)])+"; "+clause(
                        "INSERT",[(g,edits(i,BATCH,new)) for i,g in enumerate(GRAPHS)])
    def key(n):return f"{n:032x}"
    native("dataset-create",live)
    data=("; ".join("CREATE GRAPH "+g for g in GRAPHS)+"; "+
          clause("INSERT",[(g,points[i]+edits(i,BATCH,0)) for i,g in enumerate(GRAPHS)])).encode()
    native("dataset-update",live,"-",data=data);del data
    native("dataset-checkpoint",live,"--memory-mib","64")
    native("dataset-write-receipt-limit",live,CAPACITY)
    initial_hash=exact(binary,live,expected(0))
    version=obj("dataset-write-receipts",live)["version"]
    obj("dataset-write-receipt-policy",live,"--require-fenced","--expect-version",version)
    tokens={r:secrets.token_urlsafe(32) for r in ("read","write","operator")}
    auth=root/"auth.json";auth.write_text(json.dumps({"version":2,"tokens":[
        {"role":r,"principal_id":r,"sha256":hashlib.sha256(t.encode()).hexdigest()} for r,t in tokens.items()]}));auth.chmod(0o600)
    flags=("--memory-mib","64","--workers","4","--queue-size","16","--timeout-ms","15000",
           "--recorded-receipt-warning-slots",str(WARNING))
    known={};writes=[];maint=[];phases={};timings={};epoch=0
    def write(w):
        nonlocal epoch
        pin=w.write_receipt_usage().version
        old=epoch;new=old+1;start=perf_counter_ns()
        w.update_recorded_at(payload(old,new),request_id=key(new),expected_version=pin)
        acknowledged=perf_counter_ns()
        receipt=w.write_receipt(key(new))
        assert receipt is not None and receipt.previous_version==pin and receipt.inserted==2*BATCH and receipt.deleted==2*BATCH
        known[new]=receipt;epoch=new
        return {"epoch":new,"start_ns":start,"ack_ns":acknowledged,"confirmed_ns":perf_counter_ns()}
    def checkpoint():
        started=perf_counter_ns()
        report=obj("dataset-checkpoint",live,"--wal-only","--memory-mib","64","--with-receipt")
        assert report["status"]=="compacted",report
        maint.append({"epoch":epoch,"seconds":(perf_counter_ns()-started)/NS,"report":report})
    def metrics(port):
        c=HTTPConnection("127.0.0.1",port,timeout=20)
        try:
            c.request("GET","/v1/metrics",headers={"Authorization":"Bearer "+tokens["operator"]})
            r=c.getresponse();body=r.read().decode()
            assert r.status==200
            return {k:int(float(v)) for line in body.splitlines() if line and not line.startswith("#") and "{" not in line
                    for k,v in [line.rsplit(" ",1)] if k in ("triplebit_recorded_receipt_warning",
                    "triplebit_recorded_receipt_remaining","triplebit_recorded_receipt_capacity_observed")}
        finally:c.close()
    stopped=Event()
    def reader(port,index,origin):
        client=Client(f"http://127.0.0.1:{port}",token=tokens["read"],timeout=20)
        period=NS//8;events=[];last=0;slot=0
        while not stopped.is_set():
            due=origin+slot*period+(1+2*index)*period//4
            if due>perf_counter_ns() and stopped.wait((due-perf_counter_ns())/NS):break
            if stopped.is_set():break
            begun=perf_counter_ns();i=(index*53+slot*97)%items
            if begun>=due+period:
                events.append({"slot":slot,"due_ns":due,"status":"missed"});slot+=1;continue
            q=f"SELECT ?v ?a ?b {{ GRAPH {GRAPHS[0]} {{ <urn:multi:0:point:{i}> {P} ?v . <urn:multi:0:edit:0> {P} ?a }} GRAPH {GRAPHS[1]} {{ <urn:multi:1:edit:0> {P} ?b }} }}"
            seen=None
            try:
                result=client.query(q)
                assert result.columns==("v","a","b") and len(result.rows)==1,result
                v,a,b=result.rows[0]
                # SDK TSV terms preserve RDF lexical representation.
                assert v==f"<urn:multi:value:{i}>" and a==b and a.startswith("<urn:multi:epoch:") and a.endswith(">"),result
                seen=int(a.removesuffix(">").rsplit(":",1)[1])
                assert seen>=last,(index,seen,last)
                last=seen;status="ok"
            except ServiceError as e:
                if (e.status,e.code)==(503,"busy"):status="busy"
                elif (e.status,e.code)==(504,"timeout"):status="timeout"
                else:raise
            except TimeoutError:status="transport_timeout"
            except (ConnectionError,OSError):status="transport_loss"
            end=perf_counter_ns()
            events.append({"slot":slot,"due_ns":due,"start_ns":begun,"end_ns":end,"status":status,
                           "epoch":seen,"due_latency_ns":end-due})
            slot+=1
        return events
    def fixed_writes(writer,origin,slots=None,target=None):
        slot=0;period=NS//20
        while (slots is None or slot<slots) and (target is None or epoch<target):
            assert slot<2000, "writer could not reach planned drain threshold"
            due=origin+slot*period
            if due>perf_counter_ns():sleep((due-perf_counter_ns())/NS)
            if perf_counter_ns()>=due+period:
                writes.append({"due_ns":due,"status":"missed"});slot+=1;continue
            r=write(writer);writes.append({**r,"due_ns":due,"status":"ok"})
            if epoch%64==0:checkpoint()
            slot+=1
    with service(launcher,binary,live,auth,True,extra_flags=flags) as (_,port):
        url=f"http://127.0.0.1:{port}"
        writer,op=(Client(url,token=tokens[r],timeout=30) for r in ("write","operator"))
        for _ in range(PREFILL):
            write(writer)
            if epoch%64==0:checkpoint()
            if epoch%512==0:print(f"prefilled {epoch}",flush=True)
        assert writer.write_receipt_usage().used==PREFILL
        origin=perf_counter_ns()+NS
        with ThreadPoolExecutor(max_workers=2) as pool:
            readers=[pool.submit(reader,port,i,origin) for i in range(2)]
            try:
                fixed_writes(writer,origin,target=CAPACITY-WARNING)
                # Single writer returns before the maintenance freeze;
                # all its committed IDs have already been read back.
                phases["pause_begin_ns"]=perf_counter_ns()
                warning=metrics(port)
                assert warning["triplebit_recorded_receipt_capacity_observed"]==1
                assert warning["triplebit_recorded_receipt_warning"]==1 and warning["triplebit_recorded_receipt_remaining"]==WARNING
                phases["warning_observed_ns"]=perf_counter_ns();frozen_epoch=epoch
                first=op.active_receipts(limit=100);page=first;rows=list(page.receipts)
                while page.next_after is not None:
                    page=op.active_receipts(limit=100,after=page.next_after,version=first.usage.version)
                    assert page.usage==first.usage
                    rows.extend(page.receipts)
                assert rows==[known[n] for n in range(1,epoch+1)]
                assert first.usage.remaining==WARNING
                pin=first.usage.version;head=(live/"HEAD").read_bytes()
                frozen_hash=exact(binary,live,expected(epoch));timings["evidence_s"]=(perf_counter_ns()-phases["pause_begin_ns"])/NS
                t=perf_counter_ns();native("dataset-backup",live,backup,"--expect-version",pin);timings["backup_s"]=(perf_counter_ns()-t)/NS
                t=perf_counter_ns();aid=obj("dataset-backup-verify",backup,"--with-archive-id")["archive_id"];timings["verify_backup_s"]=(perf_counter_ns()-t)/NS
                args=(live,backup,candidate,"--expect-version",pin,"--expect-archive-id",aid)
                t=perf_counter_ns();segment=obj("dataset-write-receipt-segment-stage",*args)["segment_id"];timings["stage_s"]=(perf_counter_ns()-t)/NS
                args+=("--expect-segment-id",segment)
                t=perf_counter_ns();obj("dataset-write-receipt-segment-verify",*args);timings["verify_candidate_s"]=(perf_counter_ns()-t)/NS
                assert (live/"HEAD").read_bytes()==head
                t=perf_counter_ns();rotation=obj("dataset-write-receipt-rotate",*args);timings["rotation_s"]=(perf_counter_ns()-t)/NS
                assert rotation["rotated_receipts"]==epoch and rotation["cold_segment_count"]==1 and rotation["receipt_usage"]["used"]==0
                assert exact(binary,live,expected(epoch))==frozen_hash
                assert writer.write_receipt(key(1))==known[1] and writer.write_receipt(key(epoch))==known[epoch]
                # Finish checking the binding before resuming fresh writes.
                phases["resume_request_ns"]=perf_counter_ns()
                r=write(writer);writes.append({**r,"due_ns":phases["resume_request_ns"],"status":"ok"})
                phases["first_confirmed_ns"]=r["confirmed_ns"]
                print(f"rotation completed; pause through receipt {(r['confirmed_ns']-phases['pause_begin_ns'])/NS:.3f}s",flush=True)
                fixed_writes(writer,perf_counter_ns()+NS//20,slots=POST_SLOTS)
            finally:stopped.set()
            events=[f.result() for f in readers]
        final_usage=writer.write_receipt_usage()
        assert final_usage.used==epoch-frozen_epoch
    assert all(x["epoch"] in known or x["epoch"]==0 for ev in events for x in ev if x["status"]=="ok")
    paused=[x for ev in events for x in ev if x["status"]=="ok" and x["start_ns"]>=phases["pause_begin_ns"] and x["end_ns"]<=phases["resume_request_ns"]]
    assert paused and all(x["epoch"]==frozen_epoch for x in paused)
    final_hash=exact(binary,live,expected(epoch))
    assert native("dataset-verify",live)==b"verified\t3 graphs\n"
    final_head=(live/"HEAD").read_bytes()
    # Independent service reopen: every original archived and active ID,
    # exact selected replays and unchanged RDF/catalog.
    with service(launcher,binary,live,auth,True,extra_flags=flags) as (_,port):
        writer=Client(f"http://127.0.0.1:{port}",token=tokens["write"],timeout=30)
        for n,r in known.items():assert writer.write_receipt(key(n))==r
        for n in (1,frozen_epoch,epoch):
            writer.update_recorded_at(payload(n-1,n),request_id=key(n),expected_version=known[n].previous_version)
        assert writer.write_receipt_usage()==final_usage
    assert (live/"HEAD").read_bytes()==final_head and exact(binary,live,expected(epoch))==final_hash
    def classify(t):
        return "pre" if t<phases["pause_begin_ns"] else "pause" if t<phases["resume_request_ns"] else "post"
    def stats(group):
        good=[x for x in group if x["status"]=="ok"];lat=sorted(x["due_latency_ns"] for x in good)
        return {"offered":len(group),"statuses":dict(Counter(x["status"] for x in group)),
                "confirmed_samples":len(good),"due_latency_ms":{f"p{p}":round(lat[math.ceil(len(lat)*p/100)-1]/1e6,3) if lat else None for p in (50,95,99)}}
    read_stats={phase:stats([x for ev in events for x in ev if classify(x["due_ns"])==phase]) for phase in ("pre","pause","post")}
    return {"scope":"synthetic 1M-quad live readers through one planned writer drain and rotation",
        "quads":2*(items+BATCH),"prefill_confirmed":PREFILL,"active_limit":CAPACITY,"configured_warning":WARNING,
        "archived":frozen_epoch,"confirmed_total":epoch,"final_active":final_usage.used,
        "initial_rdf_sha256":initial_hash,"frozen_rdf_sha256":frozen_hash,"final_rdf_sha256":final_hash,
        "phases_ns":phases,"timings":timings,"pause_to_first_confirmed_s":(phases["first_confirmed_ns"]-phases["pause_begin_ns"])/NS,
        "warning_to_first_confirmed_s":(phases["first_confirmed_ns"]-phases["warning_observed_ns"])/NS,
        "paused_reads_exact_epoch":len(paused),"read_stats":read_stats,"read_events":events,
        "write_events":writes,"maintenance":maint,"all_receipts_reopened":len(known),
        "native_sha256":hashlib.sha256(binary.read_bytes()).hexdigest()}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("binary",type=Path);p.add_argument("launcher",type=Path)
    p.add_argument("--items",type=int,default=500000);p.add_argument("--output",required=True,type=Path);a=p.parse_args()
    assert a.items>=1
    with tempfile.TemporaryDirectory(prefix="tb-live-rotation-") as tmp:
        result=qualify(a.binary.resolve(),a.launcher.resolve(),Path(tmp),a.items)
    a.output.write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps({k:v for k,v in result.items() if k not in ("read_events","write_events","maintenance")}),flush=True)
