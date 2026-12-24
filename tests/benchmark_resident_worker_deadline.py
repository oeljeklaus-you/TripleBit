#!/usr/bin/env python3
"""ABBA persistent point-read benchmark with exact results and reused timeout checks."""
import fcntl,hashlib,json,statistics,subprocess,sys,time
from pathlib import Path
base,candidate,seed_root=map(Path,sys.argv[1:4])
base,candidate,seed_root=base.resolve(),candidate.resolve(),seed_root.resolve()
def call(proc,idx):
    body=f'SELECT ?o WHERE {{ <urn:p:{idx}> <urn:pred> ?o }}'.encode()
    start=time.perf_counter_ns()
    proc.stdin.write(b'Q '+str(len(body)).encode()+b'\n'+body);proc.stdin.flush()
    header=proc.stdout.readline().split()
    assert header and header[0] in (b'OK',b'ERR'),header
    response=proc.stdout.read(int(header[-1]))
    assert len(response)==int(header[-1])
    return header[0],response,time.perf_counter_ns()-start
def open_worker(binary,seed,timeout):
    return subprocess.Popen([str(binary),'dataset-protocol-worker',str(seed),'--scope-default-reads','--memory-mib','64','--graph-memory-mib','64','--timeout-ms',str(timeout)],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
def finish(proc):
    proc.stdin.close()
    assert proc.wait(timeout=15)==0
def check(binary,seed):
    proc=open_worker(binary,seed,100)
    try:
        for i in range(8):
            with open(seed/'READERS','rb') as pin:
                fcntl.flock(pin,fcntl.LOCK_EX|fcntl.LOCK_NB)
                status,body,elapsed=call(proc,i)
                assert status==b'ERR' and body==b'query timed out',(status,body)
                assert 50_000_000<=elapsed<5_000_000_000,elapsed
            status,body,_=call(proc,i)
            assert status==b'OK' and body.decode().splitlines()==['?o',f'<urn:v:{i}>'],(status,body)
        return True
    finally:finish(proc)
for points in (65536,1000000):
    seed=seed_root/f'seed-{points}'
    before=(seed/'HEAD').read_bytes()
    for arm in ('baseline-a','candidate-a','candidate-b','baseline-b'):
        binary=base if arm.startswith('baseline') else candidate
        p=open_worker(binary,seed,15000); data=[]
        try:
            for i in range(1020):
                idx=(i*997)%points if i%2 else i%32
                status,response,elapsed=call(p,idx)
                assert status==b'OK' and response.decode().splitlines()==['?o',f'<urn:v:{idx}>'],(status,response)
                if i>=20:data.append(elapsed)
        finally:finish(p)
        assert (seed/'HEAD').read_bytes()==before
        print(json.dumps(dict(points=points,arm=arm,samples_ns=data,exact=len(data))),flush=True)
    print(json.dumps(dict(points=points,baseline_reused_timeout=check(base,seed),candidate_reused_timeout=check(candidate,seed))),flush=True)
