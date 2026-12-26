"""Private synthetic same-graph mixed-load diagnosis: scope-only vs reuse.

No product source changes. Fixed offered work, fresh copy per A-B-B-A arm,
exact full RDF and receipt recovery checks. All input is generated locally.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import fcntl
import http.client
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import shutil
import socket
import stat
import subprocess
import tempfile
from threading import Barrier, Thread
from time import monotonic, perf_counter_ns, sleep
from urllib.parse import urlsplit

from sustained_grid_pilot import (
    Trial, body, digest, expected, ROOT, GIB, MIB, FREE_MIN, DISK_CAP,
    LIVE_RSS, SETUP_RSS, VERSION,
)

SOURCE="062deb56641e9e343e565572513589b536e7f413"
NATIVE_TREE="cd3051191a1a263211241f6bdc87fb21edc3cf14"
PYTHON_TREE="febe70f1449fafb80f395d7207584228c233e7c0"
BINARY_SHA="a7983127e482a134532e639dbeddd4dc8dce6e17ec301230c2a16f7d72485946"
READERS=6
PERIOD=.25
SECONDS=30
WORK=120
TOTAL_LIMIT=480


def manifest(path):
    result={}
    for p in sorted(path.iterdir()):
        info=p.lstat()
        assert stat.S_ISREG(info.st_mode) and not p.is_symlink()
        result[p.name]=(info.st_size,digest(p))
    assert "HEAD" in result
    return result


def percentile(values,p):
    return sorted(values)[math.ceil(len(values)*p)-1]/1e6


class Arm(Trial):
    def __init__(self,*args,reuse,arm_index,smoke=False,**kwargs):
        super().__init__(*args,**kwargs)
        self.reuse=reuse
        self.namespace=arm_index+1  # independent private catalog and distinct IDs
        self.smoke=smoke
        self.completed=self.writes
        self.scheduled={}
        self.missed={}
        self.period=PERIOD if not smoke else .5
        self.arm_index=arm_index

    def launch(self,argv,**kwargs):
        # Control exactly one read-profile flag. All writer, scope,
        # durability and timeout settings are inherited unchanged.
        argv=list(argv)
        if "triplebit_http.server" in argv:
            pos=argv.index("--workers")
            argv[pos+1]=str(READERS+1)
            pos=argv.index("--queue-size")
            argv[pos+1]="4"
            if not self.reuse:
                argv.remove("--dataset-reuse-default-reads")
        return super().launch(argv,**kwargs)

    def record_scheduled(self,shape,due,start,end,**extra):
        lag=max(start-due,0)
        delay=end-due
        with self.lock:
            self.scheduled.setdefault(shape,[]).append(delay)
            self.missed[shape]=self.missed.get(shape,0)+(lag>=round(self.period*1e9))
        self.record("offer",shape=shape,due_ns=due,start_ns=start,end_ns=end,
                    lateness_ns=lag,completion_ns=delay,**extra)

    def wait_due(self,due):
        while perf_counter_ns()<due:
            self.remaining()
            remaining=max((due-perf_counter_ns())/1e9,0)
            if self.abort.wait(min(.01,remaining)):
                self.remaining()
        return perf_counter_ns()

    def race_and_loss(self,url,version):
        """Outside timed interval: competing same-fence writes, exact replay
        and lost reply recovery, invalid-body rollback. Verify receipt identity
        and no false success; advance two tracked epochs only.
        """
        old=self.writes
        next_epoch=old+1
        ids=(self.id(next_epoch),self.id(next_epoch+1))
        payload=body(old,next_epoch)
        barrier=Barrier(2,timeout=5)

        def submit(identifier,original,payload,*,sync=False):
            if sync:
                barrier.wait()
            st,h,data,ns=self.request(url,"POST","/v1/recorded-sparql","write",
                payload=payload,headers={"Content-Type":"application/sparql-update",
                    "X-TripleBit-Write-ID":identifier,"X-TripleBit-Write-Expect-Version":original})
            if st==204:
                return st,None
            return st,json.loads(data)["code"]

        def receipt(identifier,expected_version,absent=False):
            st,h,data,ns=self.request(url,"GET","/v1/write-receipts/"+identifier,"write")
            doc=json.loads(data)
            if absent:
                assert st==404 and doc["code"]=="receipt_not_observed"
                return None
            assert st==200 and doc["status"]=="committed" and doc["request_id"]==identifier
            assert doc["previous_version"]==expected_version and VERSION.fullmatch(doc["committed_version"])
            assert (doc["inserted"],doc["deleted"])==(2,2)
            return doc

        with ThreadPoolExecutor(max_workers=2) as pool:
            results=[pool.submit(submit,i,version,payload,sync=True) for i in ids]
            outcomes=[f.result(timeout=35) for f in results]
        assert sorted(outcomes)==[(204,None),(409,"stale_write_catalog")],outcomes
        winner=ids[outcomes.index((204,None))]
        loser=ids[1-outcomes.index((204,None))]
        committed=receipt(winner,version)
        assert receipt(loser,version,absent=True) is None
        head=digest(self.db/"HEAD")
        barrier=Barrier(2,timeout=5)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=[pool.submit(submit,winner,version,payload,sync=True) for _ in range(2)]
            assert [f.result(timeout=35) for f in results]==[(204,None),(204,None)]
        assert receipt(winner,version)==committed and digest(self.db/"HEAD")==head
        assert submit(winner,version,payload+b" ")==(409,"write_request_mismatch")
        assert digest(self.db/"HEAD")==head
        self.record("race_control",outcomes=outcomes,winner=winner,loser=loser,
                    receipt=committed,concurrent_exact_replays=2,replay_head_unchanged=True,
                    mismatch_head_unchanged=True,loser_receipt_absent=True)
        version=committed["committed_version"]
        identifier=self.id(old+3)
        head=digest(self.db/"HEAD")
        assert submit(identifier,version,b"INSERT DATA {")==(400,"invalid_sparql")
        assert receipt(identifier,version,absent=True) is None and digest(self.db/"HEAD")==head
        self.record("rollback_control",invalid_sparql=True,receipt_absent=True,head_unchanged=True)

        # Deliberate actual lost acknowledgement. Hold the native shared
        # admission gate until the service's coordinator owns the request,
        # close only this synthetic client, and observe receipt before any
        # explicit original-ID replay.
        identifier=self.id(old+4)
        payload=body(next_epoch,next_epoch+1)
        port=urlsplit(url).port
        with (self.db/"WRITERS").open("rb") as hold:
            fcntl.flock(hold,fcntl.LOCK_EX|fcntl.LOCK_NB)
            with socket.create_connection(("127.0.0.1",port),timeout=5) as client:
                headers=(f"POST /v1/recorded-sparql HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
                    f"Authorization: Bearer {self.tokens['write']}\r\nConnection: close\r\n"
                    f"Content-Type: application/sparql-update\r\nContent-Length: {len(payload)}\r\n"
                    f"X-TripleBit-Write-ID: {identifier}\r\n"
                    f"X-TripleBit-Write-Expect-Version: {version}\r\n\r\n")
                client.sendall(headers.encode()+payload)
                until=monotonic()+5
                while True:
                    try:
                        with (self.db/"HTTP-WRITER").open("rb") as gate:
                            fcntl.flock(gate,fcntl.LOCK_SH|fcntl.LOCK_NB)
                    except BlockingIOError:
                        break
                    except FileNotFoundError:
                        pass
                    assert monotonic()<until,"lost-ack write never owned native admission"
                    sleep(.01)
            # close client before releasing blocked writer
            fcntl.flock(hold,fcntl.LOCK_UN)
        until=monotonic()+12
        while True:
            st,h,data,ns=self.request(url,"GET","/v1/write-receipts/"+identifier,"write")
            if st==200:
                break
            assert st==404 and json.loads(data)["code"]=="receipt_not_observed"
            assert monotonic()<until,"no committed receipt after deliberate lost acknowledgement"
            sleep(.025)
        saved=receipt(identifier,version)
        head=digest(self.db/"HEAD")
        assert submit(identifier,version,payload)==(204,None)
        assert receipt(identifier,version)==saved and digest(self.db/"HEAD")==head
        self.record("lost_ack_control",request_id=identifier,receipt=saved,head_unchanged_on_replay=True,
                    dispatched_once=True,explicit_replay_after_receipt=True)
        self.completed=next_epoch+1
        return saved["committed_version"]

    def fixed_mix(self,initial):
        self.phase="mixed"
        self.rss_cap=LIVE_RSS
        child,stream,url=self.serve()
        workers=READERS if not self.smoke else 2
        cycles=self.writes
        barrier=Barrier(workers+2,timeout=15)
        start_ns=0

        def reader(ident):
            try:
                barrier.wait()
                for index in range(cycles):
                    due=start_ns+round(index*self.period*1e9)
                    started=self.wait_due(due)
                    self.read(url,ident,index)
                    self.record_scheduled("reader_cycle",due,started,perf_counter_ns(),reader=ident,index=index)
            except BaseException as error:
                self.record("reader_failure",reader=ident,error=type(error).__name__)
                self.abort.set()
                raise

        def writer():
            v=initial
            barrier.wait()
            for i in range(1,self.writes+1):
                due=start_ns+round((i-1)*self.period*1e9)
                started=self.wait_due(due)
                result=self.write(url,i,v)
                self.receipts.append(result)
                v=result["committed_version"]
                with self.lock:
                    self.versions[v]=i
                self.record_scheduled("writer_with_receipt",due,started,perf_counter_ns(),index=i)
            return v

        try:
            with ThreadPoolExecutor(max_workers=workers+1) as pool:
                calls=[pool.submit(reader,i) for i in range(workers)]
                write=pool.submit(writer)
                start_ns=perf_counter_ns()+100_000_000
                barrier.wait()
                try:
                    final=write.result(timeout=min(60,self.remaining()))
                    for call in calls:call.result(timeout=min(60,self.remaining()))
                except BaseException:
                    self.abort.set()
                    raise
            elapsed=(perf_counter_ns()-start_ns)/1e9
            assert len(self.receipts)==self.writes and sum(len(self.scheduled[k]) for k in self.scheduled)==(workers+1)*cycles
            assert self.pins and self.observed
            assert all(version in self.versions and self.versions[version]==epoch for version,epoch in self.pins)
            assert all(0<=epoch<=self.writes for epoch in self.observed)
            assert len(self.scheduled["reader_cycle"])==workers*cycles
            def summary(values):
                return { "n":len(values),"p50_ms":percentile(values,.5),"p95_ms":percentile(values,.95),
                         "p99_ms":percentile(values,.99) if len(values)>=100 else None,"max_ms":max(values)/1e6 }
            self.record("fixed_mix_summary",arm=self.arm_index,reuse=self.reuse,elapsed_s=elapsed,
                        fixed_offers={"reads":workers*cycles,"writes":cycles,"period_s":self.period},
                        matched_load=not any(self.missed.values()),late_offers=self.missed,
                        offered_cycle_timing={k:summary(v) for k,v in self.scheduled.items()},
                        wire_timing={k:summary(v) for k,v in self.timings.items()},
                        receipts=len(self.receipts),pinned_successes=len(self.pins),
                        final_version=final,pinned_stale=len(self.timings.get("pinned_stale",[])))
            self.phase="control"
            final=self.race_and_loss(url,final)
            st,h,data,ns=self.request(url,"GET","/v1/write-receipts","write")
            assert st==200 and json.loads(data)["used"]==self.completed
            return final
        finally:
            if child.poll() is None:child.terminate()
            try:child.wait(timeout=12)
            except subprocess.TimeoutExpired:
                self.kill_owned(child)
                child.wait()
            stream.close()
            with self.process_lock:self.processes.discard(child)
            self.record("server_exit",exit=child.returncode)
            if not self.abort.is_set():assert child.returncode==0

    def qualify(self,seed,version,seed_manifest):
        sampler=Thread(target=self.monitor,daemon=True)
        sampler.start()
        try:
            shutil.copytree(seed.db,self.db)
            shutil.copyfile(seed.base,self.base)
            assert manifest(self.db)==seed_manifest and digest(self.base)==digest(seed.base)
            self.versions[version]=0
            assert self.catalog()==version
            _=self.export(0,version,"initial")
            final=self.fixed_mix(version)
            self.phase="verify"
            self.rss_cap=SETUP_RSS
            rows,sha=self.export(self.completed,final,"final")
            proof=json.loads(self.cli("dataset-verify",self.db,"--expect-version",final,timeout=160))
            assert proof["version"]==final
            self.record("arm_ok",arm=self.arm_index,reuse=self.reuse,completed=self.completed,rows=rows,
                        final_sha256=sha,matched_load=not any(self.missed.values()),peak_tree_rss=self.rss_peak,
                        phase_peaks=self.phase_peak,disk_peak=self.disk_peak,free_min=self.free_min)
            return rows,sha
        finally:
            self.stop.set()
            sampler.join(timeout=3)
            with self.process_lock:
                for child in self.processes:
                    self.kill_owned(child)
                    child.wait()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary",type=Path)
    p.add_argument("--scratch",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--logs",type=Path,required=True)
    p.add_argument("--server-cpus",default="4-8")
    p.add_argument("--smoke",action="store_true")
    a=p.parse_args()
    binary=a.binary.resolve()
    assert digest(binary)==BINARY_SHA
    assert subprocess.check_output(["git","rev-parse","HEAD:src"],cwd=ROOT,text=True).strip()==NATIVE_TREE
    assert subprocess.check_output(["git","rev-parse","HEAD:python"],cwd=ROOT,text=True).strip()==PYTHON_TREE
    assert not subprocess.check_output(["git","status","--porcelain","--","src","python"],cwd=ROOT,text=True)
    assert shutil.disk_usage(a.scratch).free>=DISK_CAP+FREE_MIN
    assert os.confstr("CS_GNU_LIBC_VERSION").startswith("glibc ")
    a.logs.mkdir(exist_ok=False)
    global_start=monotonic()
    with a.output.open("x") as out,tempfile.TemporaryDirectory(prefix="tb-same-graph-fixed-",dir=a.scratch) as root:
        root=Path(root)
        seed_dir=root/"seed";seed_dir.mkdir(mode=0o700)
        seed_log=a.logs/"seed";seed_log.mkdir()
        rows,writes=(10_000,4) if a.smoke else (1_000_000,WORK)
        seed=Trial(binary,seed_dir,out,seed_log,a.server_cpus,rows,writes)
        seed.deadline=min(seed.deadline,global_start+TOTAL_LIMIT)
        sampler=Thread(target=seed.monitor,daemon=True)
        seed.record("experiment",product_source=SOURCE,native_tree=NATIVE_TREE,python_tree=PYTHON_TREE,
                    binary_sha256=BINARY_SHA,harness_sha256=digest(Path(__file__)),smoke=a.smoke,
                    rows=rows,writes=writes,offered_readers=2 if a.smoke else READERS,
                    period_s=.5 if a.smoke else PERIOD,arm_order=["off","on"] if a.smoke else ["off","on","on","off"],
                    client_affinity=sorted(os.sched_getaffinity(0)),server_affinity=a.server_cpus)
        sampler.start()
        try:
            version=seed.initialize()
            frozen=manifest(seed.db)
            seed.record("seed_verified",version=version,manifest_sha256=sha256(json.dumps(frozen,sort_keys=True).encode()).hexdigest())
        finally:
            seed.stop.set();sampler.join(timeout=3)
        prior=None
        for index,reuse in enumerate((False,True) if a.smoke else (False,True,True,False)):
            with tempfile.TemporaryDirectory(prefix=f"arm-{index}-",dir=root) as work:
                arm_log=a.logs/f"arm-{index}";arm_log.mkdir()
                arm=Arm(binary,Path(work),out,arm_log,a.server_cpus,rows,writes,reuse=reuse,arm_index=index,smoke=a.smoke)
                arm.deadline=min(arm.deadline,global_start+TOTAL_LIMIT)
                arm.record("arm_start",arm=index,reuse=reuse)
                try:result=arm.qualify(seed,version,frozen)
                except BaseException as error:
                    arm.record("arm_failed",arm=index,reuse=reuse,error=type(error).__name__,detail=str(error)[:500],
                               guard=arm.guard_reason,accepted=len(arm.receipts),phase=arm.phase)
                    raise
                assert prior is None or result==prior
                prior=result
                assert manifest(seed.db)==frozen,"immutable seed changed"
        seed.record("experiment_done",exact_final=prior,seed_unchanged=True,elapsed_s=monotonic()-global_start)
    print("Fixed-offer same-graph exact workload completed; inspect matched_load before comparisons",flush=True)


if __name__=="__main__":main()
