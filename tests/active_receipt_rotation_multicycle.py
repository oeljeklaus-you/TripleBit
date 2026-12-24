"""Four real-write cold rotations and compaction/recovery on a disposable million-quad catalog."""
import argparse
import hashlib
import json
from pathlib import Path
import secrets
import tempfile
import time

from active_receipt_rotation_million import BATCH
from benchmark_bounded_multigraph import GRAPHS, point, edits, clause, bytes_for, cli, exact, pct
from http_service import serving
from triplebit_http import Client, ServiceError
from triplebit_http.auth import AuthPolicy
from triplebit_http.server import Endpoint

CAPACITY=1024

def qualify(binary,root,items,cycles,output):
    live=root/"live"
    tokens={role:secrets.token_urlsafe(32) for role in ("operator","write")}
    auth=root/"auth.json"
    auth.write_text(json.dumps({"version":2,"tokens":[
        {"role":r,"principal_id":r,"sha256":hashlib.sha256(t.encode()).hexdigest()} for r,t in tokens.items()]}))
    auth.chmod(0o600)
    opts=dict(dataset=True,dataset_coordinate_writes=True,dataset_write_receipts=True,
        dataset_bounded_data_writes=True,dataset_disk_reads=True,auth_policy=AuthPolicy.load(auth),timeout_ms=20000)
    def endpoint(*args,memory_mib,**kw):return Endpoint(*args,memory_mib=64,**kw)
    def native(*args):return cli(binary,*args)
    def obj(*args):return json.loads(native(*args))
    def version(db=live):return obj("dataset-write-receipts",db)["version"]
    def status(db=live):return obj("dataset-write-receipt-segment-status",db,"--expect-version",version(db))
    def key(epoch):return f"{epoch:032x}"
    def payload(epoch):
        return clause("DELETE",[(g,edits(i,BATCH,epoch-1)) for i,g in enumerate(GRAPHS)])+"; "+clause(
            "INSERT",[(g,edits(i,BATCH,epoch)) for i,g in enumerate(GRAPHS)])
    points=[[point(g,i) for i in range(items)] for g in range(2)]
    def expected(epoch):
        return sorted(r for i,g in enumerate(GRAPHS) for r in bytes_for(g,points[i]+edits(i,BATCH,epoch)))
    def reject(fn,status,code):
        try:fn()
        except ServiceError as e:assert (e.status,e.code)==(status,code),e
        else:raise AssertionError(f"missing refusal {code}")
    def enumerate_active(op):
        first=op.active_receipts(limit=100);page=first;rows=list(page.receipts)
        while page.next_after is not None:
            page=op.active_receipts(limit=100,after=page.next_after,version=first.usage.version)
            assert page.usage==first.usage
            rows.extend(page.receipts)
        assert len(rows)==first.usage.used
        return first,rows
    def clients(url):return tuple(Client(url,token=tokens[r],timeout=30) for r in ("write","operator"))
    def verify_status(db,archived,segments,active):
        report=status(db)
        assert report["cold_usage"]=={"segments_used":segments,"segments_limit":64,"segments_remaining":64-segments,
                    "archived_receipts":archived,"entries_per_segment_limit":4096}
        assert report["receipt_usage"]["used"]==active and report["receipt_usage"]["limit"]==CAPACITY
        return report
    known={};logs=[];segment_ids=[]
    def write(writer,epoch):
        pin=writer.write_receipt_usage().version
        t=time.perf_counter_ns()
        writer.update_recorded_at(payload(epoch),request_id=key(epoch),expected_version=pin)
        elapsed=time.perf_counter_ns()-t
        receipt=writer.write_receipt(key(epoch))
        assert receipt is not None and receipt.previous_version==pin and receipt.inserted==2*BATCH and receipt.deleted==2*BATCH
        known[epoch]=receipt
        return elapsed
    def verify_all(db,archived,segments,epoch):
        report=verify_status(db,archived,segments,epoch-archived)
        before=(db/"HEAD").read_bytes()
        digest=exact(binary,db,expected(epoch))
        with serving(binary,db,True,endpoint=endpoint,**opts) as url:
            writer,op=clients(url)
            assert enumerate_active(op)[1]==[known[n] for n in range(archived+1,epoch+1)]
            for n,receipt in known.items():
                assert writer.write_receipt(key(n))==receipt
            for n in (1,archived//2,archived,epoch):
                writer.update_recorded_at(payload(n),request_id=key(n),expected_version=known[n].previous_version)
                assert writer.write_receipt(key(n))==known[n]
            assert writer.write_receipt_usage().used==epoch-archived
        assert (db/"HEAD").read_bytes()==before
        assert exact(binary,db,expected(epoch))==digest
        return report,digest

    native("dataset-create",live)
    command=("; ".join("CREATE GRAPH "+g for g in GRAPHS)+"; "+
        clause("INSERT",[(g,points[i]+edits(i,BATCH,0)) for i,g in enumerate(GRAPHS)])).encode()
    cli(binary,"dataset-update",live,"-",data=command);del command
    native("dataset-checkpoint",live,"--memory-mib","64")
    initial_hash=exact(binary,live,expected(0))
    obj("dataset-write-receipt-policy",live,"--require-fenced","--expect-version",version())
    with serving(binary,live,True,endpoint=endpoint,**opts) as url:
        writer,op=clients(url)
        resume_t=None
        for round_num in range(1,cycles+1):
            first_epoch=(round_num-1)*CAPACITY+1;last_epoch=round_num*CAPACITY
            start=time.monotonic();write_ns=[];maintenance=[]
            for epoch in range(first_epoch,last_epoch+1):
                write_ns.append(write(writer,epoch))
                if epoch==first_epoch and resume_t is not None:
                    logs[-1]["refusal_to_next_confirmed_write_and_lookup_seconds"]=round(time.monotonic()-resume_t,6)
                if epoch%64==0:
                    t=time.monotonic();checkpoint=obj("dataset-checkpoint",live,"--wal-only","--memory-mib","64","--with-receipt")
                    maintenance.append({"after_epoch":epoch,"seconds":round(time.monotonic()-t,6),"status":checkpoint["status"]})
                    assert checkpoint["status"]=="compacted"
                    assert writer.write_receipt_usage().used==epoch-first_epoch+1
                if epoch%256==0:print(f"round {round_num}: {epoch-first_epoch+1}/1024 writes, {time.monotonic()-start:.2f}s",flush=True)
            fill=time.monotonic()-start
            first,rows=enumerate_active(op)
            assert rows==[known[n] for n in range(first_epoch,last_epoch+1)] and first.usage.remaining==0
            pin=first.usage.version
            full_digest=exact(binary,live,expected(last_epoch));head=(live/"HEAD").read_bytes()
            refusal=time.monotonic()
            reject(lambda:writer.update_recorded_at(payload(last_epoch+1),request_id=key(last_epoch+1),expected_version=pin),
                   507,"write_receipt_capacity")
            assert writer.write_receipt(key(last_epoch+1)) is None and (live/"HEAD").read_bytes()==head
            assert exact(binary,live,expected(last_epoch))==full_digest
            evidence_end=time.monotonic()
            backup,candidate=(root/f"{n}-{round_num}" for n in ("backup","candidate"))
            native("dataset-backup",live,backup,"--expect-version",pin)
            aid=obj("dataset-backup-verify",backup,"--with-archive-id")["archive_id"]
            args=[live,backup,candidate,"--expect-version",pin,"--expect-archive-id",aid]
            segment=obj("dataset-write-receipt-segment-stage",*args)["segment_id"]
            args+=["--expect-segment-id",segment]
            obj("dataset-write-receipt-segment-verify",*args)
            assert (live/"HEAD").read_bytes()==head
            t=time.monotonic();rotation=obj("dataset-write-receipt-rotate",*args);rotated=time.monotonic()
            assert rotation["rotated_receipts"]==CAPACITY and rotation["receipt_usage"]["remaining"]==CAPACITY
            assert rotation["cold_segment_count"]==round_num and rotation["segment_id"]==segment
            segment_ids.append(segment)
            reject(lambda:op.active_receipts(limit=100,after=first.next_after,version=pin),409,"stale_dataset")
            assert op.active_receipts().receipts==()
            report=verify_status(live,last_epoch,round_num,0)
            assert report["segment_ids"]==segment_ids
            for n in (1,first_epoch,last_epoch):
                assert writer.write_receipt(key(n))==known[n]
                writer.update_recorded_at(payload(n),request_id=key(n),expected_version=known[n].previous_version)
            assert writer.write_receipt_usage().used==0
            logs.append({"round":round_num,"writes":CAPACITY,"cold_segments":round_num,"archived_receipts":last_epoch,
                "fill_seconds_including_receipt_reads_and_maintenance":round(fill,6),
                "confirmed_writes_per_wall_second":round(CAPACITY/fill,6),
                "write_response_ms":{"p50":pct(write_ns,50),"p95":pct(write_ns,95),"p99":pct(write_ns,99)},
                "write_response_ns":write_ns,"maintenance":maintenance,"full_rdf_sha256":full_digest,
                "seconds":{"refusal_evidence":round(evidence_end-refusal,6),"backup_stage_verify":round(t-evidence_end,6),
                    "rotation":round(rotated-t,6),"refusal_to_rotation":round(rotated-refusal,6)}})
            resume_t=refusal
            print(f"round {round_num} archived {last_epoch} receipts; rotation verified",flush=True)
        extra=cycles*CAPACITY+1
        write(writer,extra)
        logs[-1]["refusal_to_next_confirmed_write_and_lookup_seconds"]=round(time.monotonic()-resume_t,6)
        assert writer.write_receipt_usage().used==1

    # Reopen, verify every old receipt and all RDF before and after the
    # compaction, including current active receipt and exact replay behavior.
    count=cycles*CAPACITY
    pre,digest=verify_all(live,count,cycles,extra)
    assert pre["segment_ids"]==segment_ids
    t=time.monotonic()
    compact=obj("dataset-write-receipt-segments-compact",live,"--expect-version",pre["receipt_usage"]["version"])
    elapsed=time.monotonic()-t
    assert compact["status"]=="committed" and compact["segments_before"]==cycles and compact["segments_after"]==1
    assert compact["merged_receipts"]==count and compact["receipt_usage"]["used"]==1
    post,after_digest=verify_all(live,count,1,extra)
    assert after_digest==digest and post["receipt_usage"]==compact["receipt_usage"]
    assert native("dataset-verify",live)==b"verified\t3 graphs\n"
    # Portable archive/restore of the compacted cold history and active ID.
    final_backup=root/"final-backup";restored=root/"restored"
    native("dataset-backup",live,final_backup,"--expect-version",version())
    aid=obj("dataset-backup-verify",final_backup,"--with-archive-id")["archive_id"]
    native("dataset-restore",final_backup,restored,"--expect-archive-id",aid)
    recovered,recovered_digest=verify_all(restored,count,1,extra)
    assert recovered_digest==digest and recovered["segment_ids"]==post["segment_ids"]
    assert native("dataset-verify",restored)==b"verified\t3 graphs\n"
    result={"scope":"candidate-only synthetic sequential fenced HTTP writes, cold rotations, compaction and portable restore",
        "binary_sha256":hashlib.sha256(binary.read_bytes()).hexdigest(),"quads":2*(items+BATCH),"cycles":cycles,
        "active_limit":CAPACITY,"changed_writes":extra,"edits_per_write":{"inserted":2*BATCH,"deleted":2*BATCH},
        "initial_rdf_sha256":initial_hash,"final_rdf_sha256":digest,"rounds":logs,
        "full_receipt_lookups_verified_each_of_three_reopens":extra,
        "compaction":{"segments_before":cycles,"segments_after":1,"merged_receipts":count,"seconds":round(elapsed,6)},
        "restored":{"archived_receipts":count,"active_receipts":1,"rdf_sha256":recovered_digest}}
    output.write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps({k:v for k,v in result.items() if k!="rounds"}),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary",type=Path)
    p.add_argument("--items",type=int,choices=(4096,500000),default=500000)
    p.add_argument("--cycles",type=int,choices=(2,3,4),default=4)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    with tempfile.TemporaryDirectory(prefix="tb-multicycle-rotation-") as tmp:
        qualify(a.binary.resolve(),Path(tmp),a.items,a.cycles,a.output.resolve())
