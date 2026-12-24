import json, subprocess,sys,time
from pathlib import Path
base,cand,seeds=map(lambda x:Path(x).resolve(),sys.argv[1:4])
for points in (65536,1000000):
 seed=seeds/f'seed-{points}'
 before=(seed/'HEAD').read_bytes()
 for round in range(2):
  ps={}
  try:
   for name,binary in [('baseline',base),('candidate',cand)][::1 if round==0 else -1]:
    ps[name]=subprocess.Popen([str(binary),'dataset-protocol-worker',str(seed),'--scope-default-reads','--memory-mib','64','--graph-memory-mib','64','--timeout-ms','15000'],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
   rows=[]
   for i in range(1020):
    idx=(i*997)%points if i%2 else i%32
    body=f'SELECT ?o WHERE {{ <urn:p:{idx}> <urn:pred> ?o }}'.encode()
    # Balance first/second across both the hot and rotating populations.
    first='baseline' if (i//2+round)%2==0 else 'candidate'
    vals={}
    for who in (first,'candidate' if first=='baseline' else 'baseline'):
     proc=ps[who];start=time.perf_counter_ns()
     proc.stdin.write(b'Q '+str(len(body)).encode()+b'\n'+body);proc.stdin.flush()
     h=proc.stdout.readline().split();assert len(h)==6 and h[0]==b'OK',h
     response=proc.stdout.read(int(h[-1]));vals[who]=time.perf_counter_ns()-start
     assert response.decode().splitlines()==['?o',f'<urn:v:{idx}>'],response
    if i>=20:rows.append(dict(index=idx,first=first,hot=i%2==0,**vals))
  finally:
   for proc in ps.values():proc.stdin.close();assert proc.wait(timeout=15)==0
  assert (seed/'HEAD').read_bytes()==before
  print(json.dumps(dict(points=points,round=round,exact=2*len(rows),rows=rows)),flush=True)
