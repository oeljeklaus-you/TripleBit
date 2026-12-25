"""Interleaved baseline/candidate resident and bounded query execution.

Workers retain the exact same immutable snapshot. They parse queries before
starting their native timers and present results after timing. Every warmup
and measured result is checked against the independently generated fixture.
Diagnostic counts come from separate profiled runs, never from the timed arm.
Run one request at a time; there is no concurrent workload or throughput claim.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

P, Q, LINK = "<urn:p>", "<urn:q>", "<urn:link>"

def term(kind, i):
    return f"<urn:{kind}:{i:09d}>"

def fixture(cli, target, count):
    with target.with_suffix(".nt").open("w") as output:
        for i in range(count):
            s, o, t = term("s", i), term("o", i), term("t", i)
            output.write(f"{s} {P} {o} .\n{s} {Q} {t} .\n{o} {LINK} {t} .\n")
        # Both directions have one broad hub with repeated keys.
        for i in range(1033):
            u = term("u", i)
            output.write(f"<urn:hub> <urn:out> {u} .\n{u} <urn:in> <urn:hub> .\n")
        output.write("<urn:tiny:s> <urn:tiny:p> <urn:tiny:o> .\n")
    subprocess.run([str(cli), "build", str(target.with_suffix(".nt")), str(target)],
                   capture_output=True, check=True)

def cases(points, index):
    # Alternating hot and dispersed anchors, with nonmatching but existing IDs.
    i = index % min(points,32) if index % 2 == 0 else (index * 9973) % points
    s, o, t = term("s",i), term("o",i), term("t",i)
    miss = term("o",(i+1)%points)
    u = term("u",index % 1033)
    return {
        "point_so": (f"SELECT ?o {{ {s} {P} ?o }}", [o]),
        "point_os": (f"SELECT ?s {{ ?s {P} {o} }}", [s]),
        "pair_present": (f"ASK {{ {s} {P} {o} }}", ["true"]),
        "pair_missing": (f"ASK {{ {s} {P} {miss} }}", ["false"]),
        "multi_pattern": (f"SELECT ?o {{ {s} {P} ?o . {s} {Q} {t} . ?o {LINK} {t} }}", [o]),
        "skew_pair_so": (f"ASK {{ {u} <urn:in> <urn:hub> }}", ["true"]),
        "skew_pair_os": (f"ASK {{ <urn:hub> <urn:out> {u} }}", ["true"]),
        "tiny_control": ("SELECT ?o { <urn:tiny:s> <urn:tiny:p> ?o }", ["<urn:tiny:o>"]),
    }

def digest(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        while block := f.read(1024*1024):
            h.update(block)
    return h.hexdigest()

def request(worker, query, expected):
    worker.stdin.write(query+"\n")
    worker.stdin.flush()
    header = worker.stdout.readline().split()
    assert len(header) == 5 and header[0] == "OK", header
    result = [worker.stdout.readline().rstrip("\n") for _ in range(int(header[-1]))]
    assert result == expected, (query,result,expected)
    return dict(ns=int(header[1]), decoded_bytes=int(header[2]), disk_reads=int(header[3]))

def run(arms, snapshot, mode, measurement, count, round_no, samples, warmup, out):
    workers = {}
    startup = arms if round_no % 2 == 0 else list(reversed(arms))
    try:
        for name, binary in startup:
            worker = subprocess.Popen([str(binary),str(snapshot),mode,measurement],
                stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1)
            workers[name]=worker
            assert worker.stdout.readline() == "READY\n"
        for i in range(samples+warmup):
            for shape,(query,expected) in cases(count,i).items():
                order=arms if (i//2+round_no)%2 == 0 else list(reversed(arms))
                values={name:request(workers[name],query,expected) for name,_ in order}
                if i>=warmup:
                    out.write(json.dumps(dict(mode=mode,measurement=measurement,points=count,
                        round=round_no,shape=shape,index=i,hot=i%2==0,
                        first=order[0][0],arms=values))+"\n")
        for worker in workers.values():
            worker.stdin.close()
            assert worker.wait(timeout=15)==0
    finally:
        for worker in workers.values():
            if worker.poll() is None:
                worker.kill()
                worker.wait()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline_cli",type=Path)
    parser.add_argument("baseline_worker",type=Path)
    parser.add_argument("candidate_worker",type=Path)
    parser.add_argument("--points",type=int,action="append")
    parser.add_argument("--mode",choices=["resident","disk"],action="append")
    parser.add_argument("--samples",type=int,default=400)
    parser.add_argument("--warmup",type=int,default=30)
    parser.add_argument("--diagnostic-samples",type=int,default=60)
    parser.add_argument("--rounds",type=int,default=2)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    if args.samples<1 or args.warmup<0 or args.diagnostic_samples<1 or args.rounds<2:
        parser.error("positive samples, nonnegative warmup and at least two rounds required")
    counts=args.points or [22000,333000]
    if any(n<2 for n in counts): parser.error("points must be >=2")
    arms=[("baseline",args.baseline_worker.resolve()),("candidate",args.candidate_worker.resolve())]
    with tempfile.TemporaryDirectory(prefix="tb-restart-seek-") as temp, args.output.open("x") as out:
        for count in counts:
            snapshot=Path(temp)/f"fixture-{count}.tb"
            fixture(args.baseline_cli.resolve(),snapshot,count)
            expect=digest(snapshot)
            print(json.dumps(dict(points=count,triples=count*3+2067,snapshot_sha256=expect,
                baseline=digest(arms[0][1]), candidate=digest(arms[1][1]))),flush=True)
            for mode in args.mode or ["resident","disk"]:
                for r in range(args.rounds):
                    run(arms,snapshot,mode,"timing",count,r,args.samples,args.warmup,out)
                    out.flush()
                run(arms,snapshot,mode,"diagnostic",count,0,args.diagnostic_samples,0,out)
                out.flush()
                assert digest(snapshot)==expect
                print(f"{mode} {count}: exact warmups, samples and diagnostics passed",flush=True)

if __name__=="__main__":
    main()
