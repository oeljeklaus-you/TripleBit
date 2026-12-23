"""Candidate-only, full real-write receipt rotation on a disposable million-quad catalog."""
import argparse
import hashlib
import json
from pathlib import Path
import secrets
import subprocess
import tempfile
import time

from benchmark_bounded_multigraph import GRAPHS, point, edits, clause, bytes_for, cli, exact, pct
from http_service import serving
from triplebit_http import Client, ServiceError
from triplebit_http.auth import AuthPolicy
from triplebit_http.server import Endpoint

BATCH=8


def qualify(binary, root, items, capacity, output):
    live,backup,candidate=(root/n for n in ("live","backup","candidate"))
    tokens={r:secrets.token_urlsafe(32) for r in ("operator","write")}
    auth=root/"auth.json"
    auth.write_text(json.dumps({"version":2,"tokens":[
        {"role":r,"principal_id":r,"sha256":hashlib.sha256(t.encode()).hexdigest()} for r,t in tokens.items()]}))
    auth.chmod(0o600)
    opts=dict(dataset=True,dataset_coordinate_writes=True,dataset_write_receipts=True,
        dataset_bounded_data_writes=True,dataset_disk_reads=True,auth_policy=AuthPolicy.load(auth),timeout_ms=20000)
    def endpoint(*args,memory_mib,**kw):return Endpoint(*args,memory_mib=64,**kw)
    def native(*args):return cli(binary,*args)
    def obj(*args):return json.loads(native(*args))
    def version():return obj("dataset-write-receipts",live)["version"]
    def key(epoch):return f"{epoch:032x}"
    def payload(epoch):
        return clause("DELETE",[(g,edits(i,BATCH,epoch-1)) for i,g in enumerate(GRAPHS)])+"; "+clause(
            "INSERT",[(g,edits(i,BATCH,epoch)) for i,g in enumerate(GRAPHS)])
    def expected(epoch):
        return sorted(row for i,g in enumerate(GRAPHS) for row in bytes_for(g,points[i]+edits(i,BATCH,epoch)))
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

    # Build the same two-graph steady-size synthetic shape as the prior
    # million-quad workload, but every confirmed transaction changes RDF.
    points=[[point(g,i) for i in range(items)] for g in range(2)]
    native("dataset-create",live)
    command=("; ".join("CREATE GRAPH "+g for g in GRAPHS)+"; "+
        clause("INSERT",[(g,points[i]+edits(i,BATCH,0)) for i,g in enumerate(GRAPHS)])).encode()
    cli(binary,"dataset-update",live,"-",data=command)
    del command
    native("dataset-checkpoint",live,"--memory-mib","64")
    native("dataset-write-receipt-limit",live,capacity)
    initial_digest=exact(binary,live,expected(0))
    obj("dataset-write-receipt-policy",live,"--require-fenced","--expect-version",version())
    start=time.monotonic();write_ns=[];maintenance=[];known={}
    with serving(binary,live,True,endpoint=endpoint,**opts) as url:
        writer,op=(Client(url,token=tokens[r],timeout=30) for r in ("write","operator"))
        for epoch in range(1,capacity+1):
            pin=writer.write_receipt_usage().version
            tick=time.perf_counter_ns()
            writer.update_recorded_at(payload(epoch),request_id=key(epoch),expected_version=pin)
            write_ns.append(time.perf_counter_ns()-tick)
            receipt=writer.write_receipt(key(epoch))
            assert receipt is not None and receipt.previous_version==pin and receipt.inserted==2*BATCH and receipt.deleted==2*BATCH
            known[epoch]=receipt
            if epoch%64==0:
                t=time.monotonic()
                checkpoint=obj("dataset-checkpoint",live,"--wal-only","--memory-mib","64","--with-receipt")
                maintenance.append({"after_epoch":epoch,"seconds":round(time.monotonic()-t,6),"status":checkpoint["status"]})
                assert checkpoint["status"]=="compacted"
                assert writer.write_receipt_usage().used==epoch
            if epoch%128==0:print(f"{epoch}/{capacity} actual changed writes; {time.monotonic()-start:.2f}s",flush=True)
        fill_seconds=time.monotonic()-start
        first,rows=enumerate_active(op)
        assert rows==[known[n] for n in range(1,capacity+1)]
        assert first.usage.remaining==0
        full_digest=exact(binary,live,expected(capacity))
        pin=first.usage.version;head=(live/"HEAD").read_bytes()
        denied_start=time.monotonic()
        reject(lambda:writer.update_recorded_at(payload(capacity+1),request_id=key(capacity+1),expected_version=pin),
               507,"write_receipt_capacity")
        denied_end=time.monotonic()
        assert writer.write_receipt(key(capacity+1)) is None and (live/"HEAD").read_bytes()==head
        assert exact(binary,live,expected(capacity))==full_digest
        evidence_end=time.monotonic()
        native("dataset-backup",live,backup,"--expect-version",pin)
        backup_end=time.monotonic()
        aid=obj("dataset-backup-verify",backup,"--with-archive-id")["archive_id"]
        backup_verify_end=time.monotonic()
        args=[live,backup,candidate,"--expect-version",pin,"--expect-archive-id",aid]
        segment=obj("dataset-write-receipt-segment-stage",*args)["segment_id"]
        stage_end=time.monotonic()
        args+=["--expect-segment-id",segment]
        obj("dataset-write-receipt-segment-verify",*args)
        assert (live/"HEAD").read_bytes()==head
        rotate_start=time.monotonic()
        rotation=obj("dataset-write-receipt-rotate",*args)
        rotate_end=time.monotonic()
        assert rotation["rotated_receipts"]==capacity and rotation["receipt_usage"]["used"]==0
        assert rotation["receipt_usage"]["remaining"]==capacity
        fresh=writer.write_receipt_usage()
        assert fresh.version==rotation["receipt_usage"]["version"] and fresh.used==0
        reject(lambda:op.active_receipts(limit=100,after=first.next_after,version=pin),409,"stale_dataset")
        assert op.active_receipts().receipts==()
        writer.update_recorded_at(payload(capacity+1),request_id=key(capacity+1),expected_version=fresh.version)
        resumed=time.monotonic()
        new=writer.write_receipt(key(capacity+1))
        assert new is not None and new.inserted==2*BATCH and new.deleted==2*BATCH
        assert writer.write_receipt_usage().used==1
        for n in (1,capacity//2,capacity):
            writer.update_recorded_at(payload(n),request_id=key(n),expected_version=known[n].previous_version)
            assert writer.write_receipt(key(n))==known[n]
        assert writer.write_receipt_usage().used==1
    assert native("dataset-verify",live)==b"verified\t3 graphs\n"
    final_digest=exact(binary,live,expected(capacity+1))
    with serving(binary,live,True,endpoint=endpoint,**opts) as url:
        writer,op=(Client(url,token=tokens[r],timeout=30) for r in ("write","operator"))
        assert enumerate_active(op)[1]==[new]
        for n,receipt in known.items():assert writer.write_receipt(key(n))==receipt
        assert writer.write_receipt(key(capacity+1))==new
        post_reopen_head=(live/"HEAD").read_bytes()
        for n in (1,capacity//2,capacity):
            writer.update_recorded_at(payload(n),request_id=key(n),expected_version=known[n].previous_version)
        assert (live/"HEAD").read_bytes()==post_reopen_head
    assert exact(binary,live,expected(capacity+1))==final_digest
    status=obj("dataset-write-receipt-segment-status",live,"--expect-version",version())
    assert status["cold_usage"]["archived_receipts"]==capacity and status["receipt_usage"]["used"]==1
    result={"scope":"candidate-only synthetic sequential fenced HTTP writes with periodic WAL-only maintenance",
        "binary_sha256":hashlib.sha256(binary.read_bytes()).hexdigest(),"quads":2*(items+BATCH),
        "capacity":capacity,"confirmed_writes_before_rotation":len(write_ns),"edits_per_write":{"inserted":2*BATCH,"deleted":2*BATCH},
        "fill_seconds_including_receipt_reads_and_maintenance":round(fill_seconds,6),
        "confirmed_writes_per_wall_second":round(capacity/fill_seconds,6),
        "write_response_ms":{"p50":pct(write_ns,50),"p95":pct(write_ns,95),"p99":pct(write_ns,99)},
        "write_response_ns":write_ns,"maintenance":maintenance,
        "seconds":{"capacity_refusal":round(denied_end-denied_start,6),"refusal_evidence":round(evidence_end-denied_end,6),
        "backup":round(backup_end-evidence_end,6),"backup_verify":round(backup_verify_end-backup_end,6),
        "stage":round(stage_end-backup_verify_end,6),"stage_verify":round(rotate_start-stage_end,6),
        "rotation":round(rotate_end-rotate_start,6),"post_rotation_to_new_write":round(resumed-rotate_end,6),
        "before_refusal_to_new_write":round(resumed-denied_start,6)},
        "initial_rdf_sha256":initial_digest,"full_rdf_sha256":full_digest,"final_rdf_sha256":final_digest,
        "reopened_cold_receipts_verified":len(known),"replay_sample_ids":[1,capacity//2,capacity],
        "final_active_used":1,"final_cold_archived":capacity}
    output.write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps({k:v for k,v in result.items() if k not in ("write_response_ns","maintenance")}),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary",type=Path)
    p.add_argument("--items",type=int,default=500000,choices=(4096,500000))
    p.add_argument("--capacity",type=int,choices=(1024,4096),default=1024)
    p.add_argument("--output",required=True,type=Path)
    args=p.parse_args()
    with tempfile.TemporaryDirectory(prefix="tb-million-receipt-rotation-") as directory:
        qualify(args.binary.resolve(),Path(directory),args.items,args.capacity,args.output.resolve())
