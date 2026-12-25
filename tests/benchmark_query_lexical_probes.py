"""Frozen managed graph, exact query bags and opposite launch order.
Diagnostic runs report deterministic read/probe counts, not product latency.
"""
import argparse
import collections
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from static_verify import build, manifest


def request(proc, body):
    start=time.perf_counter_ns()
    proc.stdin.write(b"Q "+str(len(body)).encode()+b"\n"+body)
    proc.stdin.flush()
    header=proc.stdout.readline().split()
    assert len(header)==6 and header[0]==b"OK",header
    raw=proc.stdout.read(int(header[-1]))
    return raw.decode().splitlines(),time.perf_counter_ns()-start


def cases(points,i):
    idx=(i*997)%points if i%2 else i%32
    s=f"<https://example.test/s/{idx:09}>"
    o=f"<https://example.test/o/{idx:09}>"
    p="<urn:p:large>"
    return {
        "point": (f"SELECT ?o WHERE {{ {s} {p} ?o }}",["?o",o]),
        "three_constants": (f"SELECT ?o WHERE {{ {s} {p} ?o . {s} {p} {o} }}",["?o",o]),
        "multi_pattern": (f"SELECT ?o WHERE {{ {s} {p} ?o . {s} {p} {o} . <urn:s:a> <urn:p:a> <urn:o:a> }}",["?o",o]),
        "absent": (f"SELECT ?o WHERE {{ <https://example.test/s/absent-{idx:09}> {p} ?o }}",["?o"]),
        "one_constant": ("SELECT ?o WHERE { ?s <urn:p:a> ?o }",["?o","<urn:o:a>"]),
    }


def parse_diag(lines):
    counts=collections.Counter()
    slots={}; simulated=0
    # Each real comparison is counted, including cache hit. Simulate the
    # proposed direct-map cache for baseline's short (<=96-byte) strings.
    for line in lines:
        parts=line.split()
        if len(parts)<2 or parts[0]!="LEX_DIAG": continue
        kind=parts[1];counts[kind]+=1
        if kind=="miss":
            index,n=map(int,parts[2:]); slot=index%31
            if slots.get(slot)==index:
                simulated+=1
            elif n<=96:
                slots[slot]=index
        elif kind=="hit":
            assert len(parts)==3
    return dict(counts,simulated_short_midpoint_hits=simulated)


def run(base,candidate,seeds,points,mode,samples,warm,rounds,out):
    seeds.mkdir(parents=True,exist_ok=True)
    data=seeds/f"seed-{points}"
    if not data.exists():
        build(base,data,points,"wide")
    before=manifest(data)
    binaries=[("baseline",base)]+([("candidate",candidate)] if candidate else [])
    for r in range(rounds):
        ps={};logs={};readers={}
        with tempfile.TemporaryDirectory(prefix="tb-lex-probes-") as d:
            try:
                for name,binary in (binaries if r%2==0 else list(reversed(binaries))):
                    log=Path(d)/f"{name}.stderr"
                    logs[name]=log.open("wb")
                    readers[name]=log.open("rb")
                    ps[name]=subprocess.Popen([str(binary),"dataset-protocol-worker",str(data),
                        "--scope-default-reads","--memory-mib","64","--graph-memory-mib","64","--timeout-ms","15000"],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=logs[name])
                rows=[]
                for i in range(samples+warm):
                    for case,(q,expected) in cases(points,i).items():
                        order=binaries if (i//2+r)%2==0 else list(reversed(binaries))
                        row=dict(case=case,index=i,hot=i%2==0,first=order[0][0],arms={})
                        for name,_ in order:
                            result,elapsed=request(ps[name],q.encode())
                            assert result==expected,(case,q,result,expected)
                            stat={"ns":elapsed}
                            if mode=="diagnostic":
                                stat.update(parse_diag(readers[name].read().decode().splitlines()))
                            row["arms"][name]=stat
                        if i>=warm:rows.append(row)
                for name,proc in ps.items():
                    proc.stdin.close();assert proc.wait(timeout=15)==0
                assert manifest(data)==before
                report=dict(points=points,mode=mode,round=r,exact=len(rows)*len(binaries),rows=rows)
                with out.open("a") as f:f.write(json.dumps(report)+"\n")
                print(json.dumps({k:v for k,v in report.items() if k!="rows"}),flush=True)
            finally:
                for proc in ps.values():
                    if proc.poll() is None:
                        proc.kill();proc.wait()
                for f in list(logs.values())+list(readers.values()):f.close()


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline",type=Path)
    p.add_argument("--candidate",type=Path)
    p.add_argument("--seeds",required=True,type=Path)
    p.add_argument("--points",type=int,action="append")
    p.add_argument("--mode",choices=["diagnostic","timing"],default="timing")
    p.add_argument("--samples",type=int,default=400)
    p.add_argument("--warmup",type=int,default=20)
    p.add_argument("--rounds",type=int,default=2)
    p.add_argument("--output",required=True,type=Path)
    a=p.parse_args()
    assert not a.output.exists(),"use a new raw output file"
    for n in a.points or [65536,1000000]:
        run(a.baseline.resolve(),a.candidate.resolve() if a.candidate else None,a.seeds.resolve(),n,a.mode,a.samples,a.warmup,a.rounds,a.output.resolve())
