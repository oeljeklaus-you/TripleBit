#!/usr/bin/env python3
"""Compare hot scoped-graph reads across commits to another graph."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import tempfile

from benchmark_managed_http_mix import HOT, VALUE, graph_update, native, point
from benchmark_named_cache_opportunity import call, cpu, ms, snapshot

OTHER = "<urn:mix:unrelated>"


def run(baseline, candidate, items=16384, depth=64, samples=120, repeats=2, round_offset=0, scope="named"):
    workers = {"baseline": baseline}
    if candidate:
        workers["candidate"] = candidate
    with tempfile.TemporaryDirectory(prefix="tb-scoped-change-") as tmp:
        root=Path(tmp)
        seed=root/"seed"
        points=[point(i) for i in range(items)]
        def toggle(value):
            return [f"<urn:mix:toggle:{i}> {VALUE} <urn:mix:epoch:{value}>" for i in range(32)]
        def other(value):
            return f"<urn:mix:marker> {VALUE} <urn:mix:other:{value}>"
        def change(other_before, other_after):
            return (f"DELETE DATA {{ GRAPH {OTHER} {{ {other(other_before)} . }} }}; "
                    f"INSERT DATA {{ GRAPH {OTHER} {{ {other(other_after)} . }} }}").encode()
        def hot_update(verb, rows):
            if scope == "named": return graph_update(verb, rows)
            return f"{verb} DATA {{ " + " . ".join(rows) + " . }"
        def hot_quad(row):
            return row + (f" {HOT} ." if scope == "named" else " .")
        native(baseline,"dataset-create",seed)
        native(baseline,"dataset-update",seed,"-",data=((f"CREATE GRAPH {HOT}; " if scope == "named" else "") + f"CREATE GRAPH {OTHER}; "+
            hot_update("INSERT",points+toggle("a"))+f"; INSERT DATA {{ GRAPH {OTHER} {{ {other(0)} . }} }}").encode())
        native(baseline,"dataset-checkpoint",seed,"--memory-mib","64")
        for i in range(depth):
            before,after=("a","b") if i%2==0 else ("b","a")
            native(baseline,"dataset-update",seed,"-",data=(hot_update("DELETE",toggle(before))+"; "+
                hot_update("INSERT",toggle(after))).encode())
        assert json.loads(native(baseline,"dataset-health",seed))["wal_segments"]==depth
        seed_manifest=snapshot(seed)
        expected_seed=sorted([hot_quad(r) for r in points+toggle("a")]+[other(0)+f" {OTHER} ."])
        assert sorted(native(baseline,"dataset-export",seed,"nquads").decode().splitlines())==expected_seed
        rows=[]
        for repetition in range(round_offset,round_offset+repeats):
            db=root/f"round-{repetition}"
            shutil.copytree(seed,db)
            processes={}
            results={k:{"after":[],"same":[],"cpu_s":0.0} for k in workers}
            try:
                for name,b in workers.items():
                    processes[name]=subprocess.Popen([b,"dataset-protocol-worker",db,f"--scope-{scope}-reads",
                        f"--reuse-{scope}-reads","--memory-mib","64","--graph-memory-mib","64","--timeout-ms","15000"],
                        stdin=subprocess.PIPE,stdout=subprocess.PIPE)
                for epoch in range(samples+8):
                    if epoch: native(baseline,"dataset-update",db,"-",data=change(epoch-1,epoch))
                    idx=epoch*997%items
                    inner=f"<urn:mix:point:{idx}> {VALUE} ?v . <urn:mix:toggle:0> {VALUE} ?e"
                    query="SELECT ?v ?e { " + (f"GRAPH {HOT} {{ {inner} }}" if scope == "named" else inner) + " }"
                    expected=f"?v\t?e\n<urn:mix:value:{idx}>\t<urn:mix:epoch:a>\n".encode()
                    order=list(workers)
                    if (epoch+repetition)%2: order.reverse()
                    for name in order:
                        p=processes[name]
                        before=cpu(p.pid)
                        after,elapsed=call(p,query)
                        same,repeat_elapsed=call(p,query)
                        assert after==same==expected,(name,epoch,after,same)
                        if epoch>=8:
                            results[name]["after"].append(elapsed)
                            results[name]["same"].append(repeat_elapsed)
                            results[name]["cpu_s"]+=cpu(p.pid)-before
            finally:
                for p in processes.values():
                    p.stdin.close();assert p.wait(timeout=15)==0
            observed=sorted(native(baseline,"dataset-export",db,"nquads").decode().splitlines())
            expected=sorted([hot_quad(r) for r in points+toggle("a")]+[other(samples+7)+f" {OTHER} ."])
            assert observed==expected
            digest=hashlib.sha256(("\n".join(observed)+"\n").encode()).hexdigest()
            assert snapshot(seed)==seed_manifest
            for name,result in results.items():
                row={"round":repetition,"binary":name,"samples_per_kind":samples,"after_p50_ms":ms(result["after"],50),
                     "after_p95_ms":ms(result["after"],95),"same_p50_ms":ms(result["same"],50),
                     "same_p95_ms":ms(result["same"],95),"worker_cpu_s":round(result["cpu_s"],3),
                     "quads":len(observed),"rdf":digest}
                rows.append(row);print(json.dumps(row),flush=True)
        assert len({row["rdf"] for row in rows})==1
        print(json.dumps({"summary":{name:{key:statistics.median(row[key] for row in rows if row["binary"]==name)
                            for key in ("after_p50_ms","after_p95_ms","same_p50_ms","same_p95_ms","worker_cpu_s")}
                            for name in workers},"binary_sha256":{name:hashlib.sha256(Path(b).read_bytes()).hexdigest()
                            for name,b in workers.items()},"affinity":sorted(os.sched_getaffinity(0)),
                          "items":items,"depth":depth,"samples":samples,"repeats":repeats,"round_offset":round_offset,"scope":scope}),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("baseline",type=Path)
    p.add_argument("--candidate",type=Path)
    p.add_argument("--items",type=int,default=16384)
    p.add_argument("--depth",type=int,default=64)
    p.add_argument("--samples",type=int,default=120)
    p.add_argument("--repeats",type=int,default=2)
    p.add_argument("--round-offset",type=int,default=0,help="resume independent rounds with alternating order")
    p.add_argument("--scope",choices=("default","named"),default="named")
    a=p.parse_args()
    if a.items<1 or a.depth<2 or a.depth%2 or a.samples<100 or a.repeats<1 or a.round_offset<0:
        p.error("positive items, even WAL depth, >=100 samples and >=1 independent round")
    run(a.baseline.resolve(),a.candidate.resolve() if a.candidate else None,a.items,a.depth,a.samples,a.repeats,a.round_offset,a.scope)
