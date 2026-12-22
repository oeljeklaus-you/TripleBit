#!/usr/bin/env python3
"""Compare disk OPTIONAL profiles and exact CLI result bags on one fixed snapshot."""
import hashlib, json, resource, subprocess, sys, time
from pathlib import Path
from collections import Counter
from benchmark_range_guard_cache import fixture, CASES
work = Path(sys.argv[1])
work.mkdir(exist_ok=True)
binary = {k: Path(p).resolve() for k,p in zip(('old','new'),sys.argv[2:])}
source = work/'data.nt'
snapshot = work/'snapshot.tb'
rq = work/'query.rq'
triple_count = fixture(source, 65536, False)
rq.write_text(CASES['optional_bound'])
subprocess.run([binary['old'],'build',source,snapshot],check=True,stdout=subprocess.DEVNULL)
initial = hashlib.sha256(snapshot.read_bytes()).hexdigest()
truth = None
rows = []
for order in [('old','new'),('new','old')]:
    for which in order:
        for trial in range(8):
            before = resource.getrusage(resource.RUSAGE_CHILDREN)
            start = time.perf_counter_ns()
            q = subprocess.run([binary[which],'profile',snapshot,rq,'--memory-mib','64'],capture_output=True,check=True)
            elapsed = time.perf_counter_ns()-start
            after = resource.getrusage(resource.RUSAGE_CHILDREN)
            bag = Counter(q.stdout.splitlines())
            if truth is None: truth = bag
            assert bag == truth and sum(bag.values()) == 2048, (which,len(bag))
            rows.append(dict(which=which,order=order,trial=trial,elapsed_ns=elapsed,
                             user_cpu_s=after.ru_utime-before.ru_utime,sys_cpu_s=after.ru_stime-before.ru_stime,
                             profile=q.stderr.decode()))
            print(json.dumps(rows[-1],ensure_ascii=False),flush=True)
assert hashlib.sha256(snapshot.read_bytes()).hexdigest() == initial
print(json.dumps(dict(triples=triple_count,rows=sum(truth.values()),snapshot_sha256=initial)),flush=True)
