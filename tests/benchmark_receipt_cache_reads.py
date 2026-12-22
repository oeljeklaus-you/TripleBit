#!/usr/bin/env python3
"""Matched persistent protocol read cache with interleaved receipt polling."""
import argparse
import hashlib
import json
import subprocess
import tempfile
import time
from pathlib import Path

from benchmark_managed_http_mix import HOT, VALUE, graph_update, native, point
from benchmark_named_cache_opportunity import cpu, ms, snapshot

RID = "1" * 32
DIGEST = "a" * 64


def frame(worker, opcode, body=b"", error=False):
    start = time.perf_counter_ns()
    worker.stdin.write(opcode + b" " + str(len(body)).encode() + b"\n" + body)
    worker.stdin.flush()
    header = worker.stdout.readline().split()
    assert header and ((header[0] == b"ERR") == error), header
    if error:
        assert len(header) == 2, header
    else:
        assert len(header) == 6 and header[0] == b"OK", header
    payload = worker.stdout.read(int(header[-1]))
    assert len(payload) == int(header[-1])
    return payload, time.perf_counter_ns() - start


def launch(binary, db, scope):
    return subprocess.Popen([binary, "dataset-protocol-worker", db, "--bounded-data-writes",
        "--coordinate-writes", "--write-receipts", f"--scope-{scope}-reads",
        f"--reuse-{scope}-reads", "--memory-mib", "64", "--graph-memory-mib", "64",
        "--timeout-ms", "15000"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)


def finish(p):
    p.stdin.close()
    assert p.wait(timeout=15) == 0


def run(baseline, candidate, items, depth, samples, repeats):
    with tempfile.TemporaryDirectory(prefix="tb-receipt-cache-") as tmp:
        db = Path(tmp) / "db"
        points = [point(i) for i in range(items)]
        def toggles(v):
            return [f"<urn:mix:toggle:{i}> {VALUE} <urn:mix:epoch:{v}>" for i in range(8)]
        def both(verb, rows):
            return f"{verb} DATA {{ " + " .\n".join(rows) + " . }; " + graph_update(verb, rows)
        native(baseline, "dataset-create", db)
        native(baseline, "dataset-update", db, "-", data=(f"CREATE GRAPH {HOT}; " + both("INSERT", points + toggles("a"))).encode())
        native(baseline, "dataset-checkpoint", db, "--memory-mib", "64")
        for i in range(depth):
            before, after = ("a", "b") if i%2 == 0 else ("b", "a")
            native(baseline, "dataset-update", db, "-", data=(both("DELETE", toggles(before))+"; "+both("INSERT", toggles(after))).encode())
        p = launch(baseline, db, "default")
        try:
            # Create a genuine durable no-op receipt without changing graph/WAL.
            frame(p, b"R", (RID + DIGEST + f"INSERT DATA {{ {points[0]} . }}").encode())
            receipt = json.loads(frame(p, b"K", RID.encode())[0])
            usage = json.loads(frame(p, b"S")[0])
            assert receipt["status"] == "committed" and receipt["request_id"] == RID
            assert receipt["inserted"] == receipt["deleted"] == 0
            assert usage["used"] == 1 and usage["version"] == receipt["committed_version"]
        finally:
            finish(p)
        frozen = snapshot(db)
        expected = sorted([r+" ." for r in points+toggles("a")] + [r+f" {HOT} ." for r in points+toggles("a")])
        assert sorted(native(baseline, "dataset-export", db, "nquads").decode().splitlines()) == expected
        binaries = {"baseline": baseline, "candidate": candidate}
        for rep in range(repeats):
            for scope in ("default", "named"):
                workers = {k: launch(b, db, scope) for k,b in binaries.items()}
                values = {k: {"after_receipt": [], "repeat": [], "cpu_s": 0.0} for k in workers}
                try:
                    for i in range(samples+8):
                        idx = i*997%items
                        inner = f"<urn:mix:point:{idx}> {VALUE} ?v . <urn:mix:toggle:0> {VALUE} ?e"
                        q = ("SELECT ?v ?e { " + (f"GRAPH {HOT} {{ {inner} }}" if scope == "named" else inner) + " }").encode()
                        wanted = f"?v\t?e\n<urn:mix:value:{idx}>\t<urn:mix:epoch:a>\n".encode()
                        order = list(workers)
                        if (i+rep)%2: order.reverse()
                        for name in order:
                            p = workers[name]
                            before = cpu(p.pid)
                            first,_ = frame(p,b"Q",q)
                            polled,_ = frame(p,b"K" if i%2==0 else b"S", RID.encode() if i%2==0 else b"")
                            assert json.loads(polled) == (receipt if i%2==0 else usage)
                            after,elapsed = frame(p,b"Q",q)
                            again,repeat = frame(p,b"Q",q)
                            assert first == after == again == wanted
                            if i>=8:
                                values[name]["after_receipt"].append(elapsed)
                                values[name]["repeat"].append(repeat)
                                values[name]["cpu_s"] += cpu(p.pid)-before
                    for name,p in workers.items():
                        # A failed receipt is still an error boundary.
                        frame(p,b"K",b"2"*32,error=True)
                        assert frame(p,b"Q",q)[0]==wanted
                finally:
                    for p in workers.values(): finish(p)
                assert snapshot(db)==frozen
                print(json.dumps({"round":rep,"scope":scope,"depth":depth,"samples":samples,
                    "results":{k:{"after_receipt_p50":ms(v["after_receipt"],50),"after_receipt_p95":ms(v["after_receipt"],95),
                    "repeat_p50":ms(v["repeat"],50),"repeat_p95":ms(v["repeat"],95),"cpu_s":v["cpu_s"]} for k,v in values.items()}}),flush=True)
        assert sorted(native(baseline,"dataset-export",db,"nquads").decode().splitlines())==expected
        print(json.dumps({"exact_rdf_sha256":hashlib.sha256(("\n".join(expected)+"\n").encode()).hexdigest(),
            "quads":len(expected),"points":items,"depth":depth,"samples":samples,"repeats":repeats}),flush=True)


if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument("baseline",type=Path)
    p.add_argument("candidate",type=Path)
    p.add_argument("--smoke",action="store_true")
    p.add_argument("--repeats",type=int,default=2)
    a=p.parse_args()
    if a.repeats<1: p.error("positive repeats")
    run(a.baseline.resolve(),a.candidate.resolve(),64 if a.smoke else 16384,2 if a.smoke else 64,3 if a.smoke else 120,1 if a.smoke else a.repeats)
