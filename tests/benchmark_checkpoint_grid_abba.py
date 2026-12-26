"""Large canonical full checkpoint ABBA; no actual business data or throughput claim.
Exact LOAD + mirror + bounded checkpoint flow from sustained_grid_pilot.
Four arms in ABBA order per scale, all source and immutable before-checkpoint components cloned by
copy and independently sorted N-Quads oracle checked; sample guarded RSS/disk.
"""
from hashlib import sha256
import argparse
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import time
import psutil

MIB=1024**2
NS="urn:tb:grid:"
CAP=4*1024**3
DISK_CAP=2*1024**3
FREE_MIN=2*1024**3

def sha(p):
    h=sha256();n=0
    with p.open("rb") as f:
        for row in f:
            h.update(row);n+=1
    return n,h.hexdigest()

def files(p):
    return {str(f.relative_to(p)):sha(f)[1] for f in p.rglob("*") if f.is_file()}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline",type=Path);p.add_argument("candidate",type=Path)
    p.add_argument("--subjects",type=int,choices=(1,200,1000),required=True);p.add_argument("--logs",type=Path,required=True)
    a=p.parse_args();a.logs.mkdir(parents=True,exist_ok=False)
    deadline=time.monotonic()+360
    binaries={k:getattr(a,k).resolve() for k in ("baseline","candidate")}
    with (a.logs/"result.jsonl").open("x") as log,tempfile.TemporaryDirectory(prefix="tb-ckpt-grid-") as d:
        work=Path(d)
        def record(kind,**fields):
            log.write(json.dumps(dict(kind=kind,**fields))+"\n");log.flush()
        def run(label,argv,body=b"",timeout=120):
            start=time.monotonic();fileout=a.logs/(label+".stdout");fileerr=a.logs/(label+".stderr")
            env={**os.environ,"LC_ALL":"C","MALLOC_ARENA_MAX":"2","TMPDIR":d}
            argv=["prlimit",f"--as={CAP}:{CAP}","--",*map(str,argv)]
            peak=0;disk_peak=0;free_min=shutil.disk_usage(work).free
            with fileout.open("wb") as out,fileerr.open("wb") as err:
                proc=subprocess.Popen(argv,cwd=work,env=env,stdin=subprocess.PIPE,stdout=out,stderr=err,start_new_session=True)
                try:
                    proc.stdin.write(body);proc.stdin.close()
                    while proc.poll() is None:
                        if time.monotonic()>min(deadline,start+timeout):raise TimeoutError(label)
                        try:
                            parent=psutil.Process(proc.pid)
                            rss=0
                            for p in [parent,*parent.children(recursive=True)]:
                                try:rss+=p.memory_info().rss
                                except psutil.NoSuchProcess:pass
                            peak=max(peak,rss)
                        except psutil.NoSuchProcess:pass
                        disk=0
                        for f in work.rglob("*"):
                            try:
                                if f.is_file():disk+=f.stat().st_size
                            except FileNotFoundError:pass
                        disk_peak=max(disk_peak,disk);free_min=min(free_min,shutil.disk_usage(work).free)
                        assert peak<=CAP and disk_peak<=DISK_CAP and free_min>=FREE_MIN,(label,peak,disk_peak,free_min)
                        time.sleep(.2)
                    rc=proc.returncode
                except BaseException:
                    if proc.poll() is None:os.killpg(proc.pid,signal.SIGKILL)
                    proc.wait();raise
            record("step",label=label,exit=rc,wall_s=time.monotonic()-start,sampled_rss=peak,private_disk_peak=disk_peak,free_min=free_min)
            assert rc==0,(label,rc,fileerr.read_text()[-1000:])
            return fileout.read_text(),fileerr.read_text()
        try:
            record("setup",subjects=a.subjects,triples=a.subjects*1000,binaries={k:sha(v)[1] for k,v in binaries.items()},affinity=sorted(os.sched_getaffinity(0)),
                   graph_memory_mib=64,process_as_mib=4096,sampled_rss_guard_mib=4096,disk_cap=DISK_CAP,free_min=FREE_MIN)
            source=work/"base.nt";base=work/"catalog"
            with source.open("x") as f:
                for i in range(a.subjects):
                    for j in range(1000):
                        f.write(f"<{NS}s:{i:05d}> <{NS}rel> <{NS}o:{j:04d}> .\n")
            marker=f"<{NS}slot> <{NS}state> <{NS}epoch:0000>"
            mirror=f"<{NS}mirror>"
            assert sha(source)[0]==a.subjects*1000
            expected=work/"expected.nq"
            with expected.open("xb") as out,source.open("rb") as inp:
                shutil.copyfileobj(inp,out)
                out.write((marker+" .\n"+marker+" "+mirror+" .\n").encode())
            run("expected-sort",["sort","-S","64M","--parallel=1","-T",work,"-o",expected,expected])
            truth=sha(expected);assert truth[0]==a.subjects*1000+2
            record("fixture",source=sha(source),source_bytes=source.stat().st_size,truth=truth)
            b=binaries["baseline"]
            run("create",[b,"dataset-create",base])
            run("load",[b,"dataset-update",base,"-","--load-source",f"<{NS}input>",source],f"LOAD <{NS}input>".encode(),timeout=180)
            run("mirror",[b,"dataset-update",base,"-"],f"CREATE GRAPH {mirror}; INSERT DATA {{ {marker} . GRAPH {mirror} {{ {marker} . }} }}".encode())
            before=files(base)
            for label,mode in (("A-base","baseline"),("A-candidate","candidate"),("B-candidate","candidate"),("B-base","baseline")):
                db=work/label;shutil.copytree(base,db)
                assert files(db)==before
                bin=binaries[mode]
                out,err=run(label+"-checkpoint",[bin,"dataset-checkpoint",db,"--memory-mib","64","--timeout-ms","120000","--timing"],timeout=140)
                record("phase_timing",arm=label,mode=mode,summary=json.loads(out))
                catalog,_=run(label+"-list",[bin,"dataset-list",db,"--json"])
                current=json.loads(catalog)
                assert set(current["graphs"])=={None,NS+"mirror"} and current["next_offset"] is None
                raw=work/(label+".nq")
                run(label+"-export",[bin,"dataset-export",db,"nquads","--expect-version",current["version"],"--graph-memory-mib","64","--sequential-graphs","--output",raw])
                run(label+"-sort",["sort","-S","64M","--parallel=1","-T",work,"-o",raw,raw])
                assert sha(raw)==truth,(mode,sha(raw),truth)
                run(label+"-verify",[bin,"dataset-verify",db,"--expect-version",current["version"],"--timeout-ms","120000"])
                record("exact",arm=label,mode=mode,rows=truth[0],sha256=truth[1])
                raw.unlink();shutil.rmtree(db)
            assert files(base)==before
            record("final",exact_arms=4,original_catalog_bytes_unchanged=True)
        except BaseException as exc:
            record("failed",error=type(exc).__name__,detail=str(exc)[:1000]);raise

if __name__=="__main__":main()
