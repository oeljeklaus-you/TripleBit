"""Diagnostic-only no-tracked-write managed HTTP address-space probe.

Default allocator vs explicitly capped glibc arenas, same five-way
prewrite stale-fence smoke. Exact private synthetic checkpoint, HEAD
unchanged and every control receipt absent checked offline; final full
RDF export unchanged. No product tuning or throughput claim.
"""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
from threading import Lock
from time import monotonic

from managed_http_pilot import (Pilot,manifest,digest,SEED_COUNT,SEED_SHA,
                                NATIVE_SHA,MIN_FREE,MIB,GRAPH,ROOT)


def process_maps(pid):
    """Capture sanitized VMA sizes/permissions, address-related counts.
    64MiB aligned anonymous RW+PROT_NONE and 8MiB RW+guard are heuristic
    mapping signatures, not proof of exact allocator internals.
    """
    root=Path("/proc")/str(pid)
    try:
        status={}
        wanted={"VmPeak","VmSize","VmRSS","VmHWM","VmData","VmStk","VmPTE",
                "VmSwap","RssAnon","RssFile","Threads"}
        for line in (root/"status").read_text().splitlines():
            key,_,val=line.partition(":")
            if key in wanted:
                fields=val.strip().split()
                status[key]=int(fields[0])*(1024 if len(fields)>1 and fields[1]=="kB" else 1)
        maps=[]
        for line in (root/"maps").read_text().splitlines():
            fields=line.split(maxsplit=5)
            start,end=map(lambda x:int(x,16),fields[0].split("-"))
            path=fields[5] if len(fields)>5 else ""
            category=("anonymous" if not path or path.startswith("[anon")
                      else path if path.startswith("[") else "file")
            maps.append((start,end,fields[1],category))
        tasks=len(list((root/"task").iterdir()))
        limits=[line for line in (root/"limits").read_text().splitlines()
                if line.startswith(("Max address space","Max stack size","Max processes"))]
    except (OSError,ValueError,IndexError):
        return None
    # exec/startup and exit may expose a partially read process map.
    if not maps or "VmSize" not in status:
        return None
    totals=Counter()
    for start,end,perms,category in maps:
        totals[category+":"+perms]+=end-start
    arenas=0;arena_noaccess=0;stacks=0
    for a,b in zip(maps,maps[1:]):
        if a[1]!=b[0] or a[3]!="anonymous" or b[3]!="anonymous":
            continue
        size=b[1]-a[0]
        if a[2]=="rw-p" and b[2]=="---p" and size==64*MIB and a[0]%(64*MIB)==0:
            arenas+=1;arena_noaccess+=b[1]-b[0]
        if a[2]=="---p" and 0<a[1]-a[0]<=64*1024 and b[2]=="rw-p" and abs(b[1]-b[0]-8*MIB)<=16*1024:
            stacks+=1
    # Sanitized histogram preserves map topology sizes/permissions but
    # does not publish private filesystem paths or raw address values.
    groups=Counter((end-start,perm,category) for start,end,perm,category in maps)
    return dict(status=status,tasks=tasks,limits=limits,map_count=len(maps),
                mapped_sum=sum(totals.values()),map_bytes_by_category=dict(totals),
                arena_like_64m_pairs=arenas,arena_like_noaccess_bytes=arena_noaccess,
                stack_like_8m_guard_pairs=stacks,
                map_size_histogram=[dict(size=size,perms=perms,category=category,count=count)
                   for (size,perms,category),count in sorted(groups.items())])


class Observer:
    def __init__(self,pilot):
        self.pilot=pilot;self.lock=Lock();self.records={}
    def __call__(self,pid,label,phase="monitor"):
        observed=process_maps(pid)
        if observed is None:return
        with self.lock:
            bucket=self.records.setdefault(label,[])
            bucket.append((phase,observed))
        self.pilot.record("proc_sample",label=label,phase=phase,**observed)
    def summary(self,label):
        with self.lock:
            records=self.records.get(label,[])
        assert records,label
        _,peak=max(records,key=lambda r:r[1]["status"]["VmSize"])
        status=peak["status"]
        return dict(samples=len(records),max_vmsize=status["VmSize"],
                    max_vmpeak=max(r["status"].get("VmPeak",0) for _,r in records),
                    max_parent_rss=max(r["status"].get("VmRSS",0) for _,r in records),
                    max_threads=max(r["status"].get("Threads",0) for _,r in records),
                    max_tasks=max(r["tasks"] for _,r in records),
                    arena_like_at_vmsize_peak=peak["arena_like_64m_pairs"],
                    arena_noaccess_at_peak=peak["arena_like_noaccess_bytes"],
                    stack_like_at_peak=peak["stack_like_8m_guard_pairs"],
                    limits=peak["limits"])


def prepare(pilot):
    before=manifest(pilot.seed);pilot.record("seed_manifest",files=before)
    shutil.copytree(pilot.seed,pilot.db)
    assert manifest(pilot.db)==before
    seed=pilot.info()
    assert seed["graphs"]==[dict(graph=None,triples=SEED_COUNT,wal_segments=0)]
    seed_sorted,seed_hash=pilot.export("seed",seed["version"])
    assert seed_hash==(SEED_COUNT,SEED_SHA)
    pilot.cli("dataset-update",pilot.db,"-",body=f"CREATE GRAPH <{GRAPH}>".encode())
    prior=pilot.info()["version"]
    pilot.cli("dataset-write-receipt-policy",pilot.db,"--require-fenced","--expect-version",prior)
    initial=pilot.info()
    assert {g["graph"]:g["triples"] for g in initial["graphs"]}=={None:SEED_COUNT,GRAPH:0}
    return before,prior,initial["version"],digest(pilot.db/"HEAD")


def offline_absent(pilot,id):
    raw=pilot.cli("dataset-write-receipt",pilot.db,id)
    info=json.loads(raw)
    assert info=={"status":"not_observed","request_id":id},info


def trial(pilot,observer,index,cap,arena,prior,initial,head):
    label=f"{index}-cap{cap}-"+("default" if arena is None else f"arena{arena}")
    id=f"{(2<<124)+index+1:032x}"
    env=dict(os.environ)
    env.pop("MALLOC_ARENA_MAX",None)
    if arena is not None:env["MALLOC_ARENA_MAX"]=str(arena)
    outcome="passed";detail=None
    try:
        with pilot.server(cap,2,label,environment=env,observer=observer,interval=.02) as url:
            observer(pilot.probe_pid,label,"startup")
            pilot.smoke(url,initial)
            observer(pilot.probe_pid,label,"after_sequential")
            try:
                pilot.prewrite_concurrent_smoke(url,initial,prior,cap,smoke_id=id)
            finally:
                observer(pilot.probe_pid,label,"after_concurrent")
    except (OSError,RuntimeError) as error:
        if pilot.abort.is_set():
            raise
        outcome="failed";detail=type(error).__name__
    assert digest(pilot.db/"HEAD")==head,"prewrite probe changed catalog"
    offline_absent(pilot,id)
    log=pilot.logdir/f"{label}.server.log"
    thread_errors=log.read_text(errors="replace").count("RuntimeError: can't start new thread")
    summary=observer.summary(label)
    pilot.record("address_trial",label=label,cap_mib=cap,arena_max=arena,result=outcome,detail=detail,
        head_unchanged=True,receipt_absent=True,thread_start_errors=thread_errors,**summary)
    print(label,outcome,"thread-start errors",thread_errors,"VmSize peak MiB",
          round(summary["max_vmsize"]/MIB,1),"RSS MiB",round(summary["max_parent_rss"]/MIB,1),
          "tasks",summary["max_tasks"],"arena signatures",summary["arena_like_at_vmsize_peak"],flush=True)
    return outcome


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary",type=Path);p.add_argument("seed",type=Path)
    p.add_argument("--scratch",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--logs",type=Path,required=True)
    p.add_argument("--server-cpus",default="4-7")
    a=p.parse_args()
    binary=a.binary.resolve();seed=a.seed.resolve()
    assert digest(binary)==NATIVE_SHA and not a.seed.is_symlink()
    assert seed.name=="seed-1000000" and seed.parent.name=="seeds" and seed.parent.parent.name=="p2-lexical-validation"
    dest=a.scratch.resolve();assert dest.is_dir() and shutil.disk_usage(dest).free>=MIN_FREE
    a.logs.mkdir(parents=True,exist_ok=False)
    with a.output.open("x") as out,TemporaryDirectory(prefix="tb-managed-as-probe-",dir=dest) as tmp:
        pilot=Pilot(binary,seed,Path(tmp),a.logs,out,a.server_cpus)
        pilot.record("setup",native_sha256=NATIVE_SHA,source_revision="576cef6b1d060fb585fc1ff80b8dcf764ba14e8f",
                     original_mallloc_arena_max=os.environ.get("MALLOC_ARENA_MAX"),
                     glibc_tunables_present=bool(os.environ.get("GLIBC_TUNABLES")),
                     client_affinity=sorted(os.sched_getaffinity(0)),server_affinity=a.server_cpus)
        before=manifest(seed)
        try:
            prepared,prior,initial,head=prepare(pilot);assert prepared==before
            observer=Observer(pilot)
            outcomes=[]
            for i,(cap,arena) in enumerate(((512,None),(768,None),(512,2),(768,2))):
                outcomes.append((cap,arena,trial(pilot,observer,i,cap,arena,prior,initial,head)))
            if outcomes[2][2]=="passed":
                outcomes.append((512,2,trial(pilot,observer,4,512,2,prior,initial,head)))
            final=pilot.info()
            assert final["version"]==initial and {g["graph"]:g["triples"] for g in final["graphs"]}=={None:SEED_COUNT,GRAPH:0}
            _,rdf=pilot.export("final-unmodified",initial)
            assert rdf==(SEED_COUNT,SEED_SHA),rdf
            pilot.record("address_probe_final",outcomes=outcomes,no_tracked_writes=True,head_unchanged=True,
                         final_rows=rdf[0],final_sha256=rdf[1],disk_peak=pilot.disk_peak,
                         elapsed_s=round(240-pilot.remaining(),3))
        finally:
            assert manifest(seed)==before
            pilot.record("original_seed_unchanged",verified=True)


if __name__=="__main__":main()
