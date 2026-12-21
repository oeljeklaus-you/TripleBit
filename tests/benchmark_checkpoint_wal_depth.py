"""Compare full versus opt-in WAL-depth checkpoints on identical disposable clones."""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse, hashlib, json, shutil, subprocess, time

p=argparse.ArgumentParser()
p.add_argument("binary",type=Path)
p.add_argument("--scratch",type=Path, required=True)
p.add_argument("--repeats",type=int,default=4)
a=p.parse_args()
if a.repeats < 2:
    p.error("at least two trials are required to reverse the ordering")
b=a.binary.resolve(strict=True)
def run(db,op,*args,body=None):
    pr=subprocess.run([b,op,db,*args],input=body,text=True,capture_output=True,timeout=120)
    assert pr.returncode==0,(op,args,pr.stderr)
    return pr.stdout
def add(db,graph,triples):
    run(db,"dataset-update","-",body="INSERT DATA { GRAPH <"+graph+"> { "+triples+" } }")
def export(db):
    return sorted(run(db,"dataset-export","nquads").splitlines())
def depth(db):
    return {g["graph"]:g["wal_segments"] for g in json.loads(run(db,"dataset-info","--with-version"))["graphs"]}
def filemap(db,suffix):
    return {p.name:p.stat().st_size for p in db.glob(suffix)}
with TemporaryDirectory(dir=a.scratch) as tmp:
    root=Path(tmp)
    seed=root/"seed"
    run(seed,"dataset-create")
    hot="urn:wal:hot"
    cold=[f"urn:wal:cold:{i}" for i in range(12)]
    graphs=[hot,*cold]
    run(seed,"dataset-update","-",body="; ".join(f"CREATE GRAPH <{g}>" for g in graphs))
    for graph in graphs:
        add(seed,graph," ".join(f"<{graph}:{i}> <urn:wal:edge> <{graph}:{i+1}> ." for i in range(4096)))
    run(seed,"dataset-checkpoint","--memory-mib","16")
    for graph in cold:
        add(seed,graph,f"<{graph}:new> <urn:wal:edge> <{graph}:old> .")
    for i in range(96):
        add(seed,hot,f"<{hot}:delta:{i}> <urn:wal:edge> <{hot}:old> .")
    expected=export(seed)
    start=depth(seed)
    assert start == {None:0,hot:96,**{g:1 for g in cold}}
    assert len(expected)==13*4096+12+96
    before=filemap(seed,"graph-*.tb")
    samples=[]
    for i in range(a.repeats):
        for mode in (("all","threshold") if i%2==0 else ("threshold","all")):
            db=root/f"{i}-{mode}"
            shutil.copytree(seed,db)
            opts=["--memory-mib","16","--timing"]
            if mode=="threshold":opts.extend(("--min-wal-segments","32"))
            started=time.monotonic_ns()
            result=json.loads(run(db,"dataset-checkpoint",*opts))
            ms=(time.monotonic_ns()-started)/1e6
            assert result["compacted_graphs"]==(13 if mode=="all" else 1)
            assert depth(db)=={None:0,hot:0,**{g:0 if mode=="all" else 1 for g in cold}}
            assert run(db,"dataset-verify").strip()=="verified\t14 graphs"
            assert export(db)==expected
            after=filemap(db,"graph-*.tb")
            assert all(after[k]==v for k,v in before.items())
            new={k:v for k,v in after.items() if k not in before}
            assert len(new)==result["compacted_graphs"]
            samples.append(dict(trial=i,mode=mode,wall_ms=round(ms,3),graphs=len(new),
                new_snapshot_bytes=sum(new.values()),reopened_quads=len(expected),timing=result))
            shutil.rmtree(db)
    print(json.dumps(dict(binary_sha256=hashlib.sha256(b.read_bytes()).hexdigest(),depth_before=[{"graph": g,"segments": n} for g,n in start.items()],
                         output_sha256=hashlib.sha256(("\n".join(expected)+"\n").encode()).hexdigest(),
                         points_per_graph=4096,minimum_segments=32,samples=samples),sort_keys=True))
