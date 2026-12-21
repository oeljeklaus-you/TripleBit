"""Compare verified mixed HTTP workloads after no compaction, WAL-only, or full checkpoint."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import hashlib
import json
import shutil
import sys
import time

from benchmark_managed_http_mix import HOT, EMPTY, VALUE, edits, graph_update, ledger_entry, loopback, native, phase, point, read, digest_quads

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("binary", type=Path)
parser.add_argument("--seconds", type=int, default=30, help="seconds per profile, 2..60")
parser.add_argument("--scratch", type=Path, default=Path.cwd(), help="directory for disposable catalogs")
parser.add_argument("--arm-journal", type=Path, help="optionally preserve completed arms in a new JSONL file")
args = parser.parse_args()
if not 2 <= args.seconds <= 60:
    parser.error("--seconds must be in 2..60")
if args.arm_journal is not None:
    args.arm_journal.touch(exist_ok=False)
binary = args.binary.resolve(strict=True)
opts=SimpleNamespace(seconds=args.seconds,items=16384,batch=8,readers=2,workers=3,
                     queue=8,reads_per_client_second=6,writes_per_second=2)
cold=[f"<urn:mixed:cold:{i}>" for i in range(12)]
static=[point(i) for i in range(opts.items)]
seed_marker = f"<urn:mix:seed-net-effect> {VALUE} <urn:mix:retained>"
cold_base=[(g,[f"<{g[1:-1]}:p:{i}> {VALUE} <{g[1:-1]}:v:{i}>" for i in range(4096)]) for g in cold]

def change(db,update):
    native(binary,"dataset-update",db,"-",data=update.encode("ascii"))

def cold_add(db,g,rows):
    change(db,"INSERT DATA { GRAPH "+g+" { "+" .\n".join(rows)+" . } }")

def quads(db):
    return sorted(native(binary,"dataset-export",db,"nquads").decode().splitlines())

def depths(db):
    return {g["graph"]:g["wal_segments"] for g in json.loads(native(binary,"dataset-info",db,"--with-version"))["graphs"]}

def bases(db):
    return {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in db.glob("graph-*.tb")}

def run(db,mode):
    base_before=bases(db)
    if mode=="wal":
        t=time.monotonic()
        assert native(binary,"dataset-checkpoint",db,"--wal-only","--min-wal-segments","64","--memory-mib","64")==b"compacted WAL\t1 graphs\n"
        compact_ms=round((time.monotonic()-t)*1000,3)
    elif mode=="full":
        t=time.monotonic()
        assert native(binary,"dataset-checkpoint",db,"--min-wal-segments","64","--memory-mib","64")==b"checkpointed\t1 graphs\n"
        compact_ms=round((time.monotonic()-t)*1000,3)
    else:
        compact_ms=None
    dep=depths(db)
    assert dep=={None:0,EMPTY[1:-1]:0,HOT[1:-1]:{"none":96,"wal":1,"full":0}[mode],
                 **{g[1:-1]:1 for g in cold}},dep
    if mode!="full":
        assert bases(db)==base_before
    else:
        assert len(set(bases(db))-set(base_before))==1
    assert quads(db)==expected0
    with loopback(binary,db,True,opts) as port:
        assert read(port,0,opts.batch)==0
        result=phase(port,opts,writable=True,maintenance_plan=())
        ids=result["write"]["acknowledged_epochs"]
        last=result["write"]["last_acknowledged_epoch"]
        assert read(port,0,opts.batch)==last
    assert native(binary,"dataset-verify",db)==b"verified\t15 graphs\n"
    final=quads(db)
    assert final==allowed(last,ids),(mode,len(final),len(ids))
    with loopback(binary,db,False,opts,updates=False) as port:
        assert read(port,opts.items-1,opts.batch)==last
    return dict(mode=mode,starting_depth=[{"graph": g, "wal_segments": n} for g,n in dep.items()],maintenance_wall_ms=compact_ms,mixed=result,
                reopened_quads=len(final),reopened_rdf_sha256=digest_quads(final))

def allowed(last, ids):
    return sorted([f"{r} {HOT} ." for r in static+edits(opts.batch,last)+[seed_marker]+[ledger_entry(i) for i in ids]]+
                  [f"{r} {g} ." for g, rows in cold_base for r in rows+[f"<{g[1:-1]}:delta> {VALUE} <urn:mix:saved>"]])

with TemporaryDirectory(prefix="triplebit-threshold-mix-", dir=args.scratch) as temp:
    work=Path(temp); seed=work/"seed"
    native(binary,"dataset-create",seed)
    change(seed,"; ".join(f"CREATE GRAPH {g}" for g in [HOT,EMPTY]+cold))
    change(seed,graph_update("INSERT",static+edits(opts.batch,0)))
    for g, rows in cold_base: cold_add(seed,g,rows)
    native(binary,"dataset-checkpoint",seed,"--memory-mib","64")
    for g, _ in cold_base: cold_add(seed,g,[f"<{g[1:-1]}:delta> {VALUE} <urn:mix:saved>"])
    for i in range(96):
        old,new=(i%2,(i+1)%2)
        change(seed,graph_update("DELETE",edits(opts.batch,old))+"; "+graph_update("INSERT",edits(opts.batch,new)+([seed_marker] if i==95 else [])))
    expected0=allowed(0,[])
    assert quads(seed)==expected0
    trials=[]
    for i, order in enumerate((("none","wal","full"),("full","wal","none"))):
        for mode in order:
            folder=work/f"{i}-{mode}"; shutil.copytree(seed,folder)
            result=run(folder,mode); result["trial"]=i; trials.append(result)
            if args.arm_journal is not None:
                with args.arm_journal.open("a", encoding="utf-8") as journal:
                    journal.write(json.dumps(result, sort_keys=True) + "\n")
            print(f"{i} {mode} checked {result['mixed']['read']['completed']} reads / {result['mixed']['write']['commits']} writes",file=sys.stderr,flush=True)
            shutil.rmtree(folder)
    matched=(len({r["reopened_rdf_sha256"] for r in trials})==1 and
      all(r["mixed"]["read"]["offered"]==r["mixed"]["read"]["completed"] and
          r["mixed"]["write"]["offered"]==r["mixed"]["write"]["commits"] for r in trials))
    print(json.dumps(dict(binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                         starting_rdf_sha256=digest_quads(expected0),matched=matched,trials=trials),sort_keys=True))
