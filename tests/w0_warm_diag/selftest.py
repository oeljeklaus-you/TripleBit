"""Pure synthetic protocol checks; no native code or performance workload."""
from verify_diagnostic import verify,PHASES,MAIN

def model(failed=False):
    rows=['WARM_DIAG 1 4']
    for phase in MAIN:
        stack=[8388608]*4 if phase!='seeded' else [0]*4
        rows.append(' '.join(map(str,['MAIN',phase,1,65536,65536,8192,1,90,67108864,0,33554432,0,*stack])))
    counts=[0,2,0,1] if failed else [16]*4
    for w in range(4):
        n=counts[w];error='oom' if failed and w in (0,2) else 'none'
        calls=n+int(error!='none');j=calls-1
        phase='graph_copy' if error=='oom' else 'published'
        stat=[1,65536,65536,8192] if error=='oom' else [0,0,0,0]
        rows.append(' '.join(map(str,['WORKER',w,calls,w,j,16+j,error,phase,*stat])))
        for i in PHASES[:PHASES.index(phase)+1]:rows.append(f'SAMPLE {w} {i} 1 65536 65536 8192')
    for l,n in enumerate(counts):rows.append(f'LANE {l} {n} {16+n} 1')
    rows.append(f'FINAL {"WARM_FAILED" if failed else "WARM_COMPLETE"} {sum(counts)} 1 0')
    return ('\n'.join(rows)+'\n').encode()
a=model(False);b=model(True)
assert verify(a,b'',4,0)['warm_commits']==64
assert verify(b,b'',4,2)['warm_commits']==3
for x,rc in [(a.replace(b'LANE 0 16 32 1',b'LANE 0 15 31 1'),0),
             (a.replace(b'MAIN ready 1 65536',b'MAIN ready 1 999999'),0),
             (b.replace(b'FINAL WARM_FAILED 3',b'FINAL WARM_FAILED 4'),2),
             (b.replace(b'graph_copy 1 ',b'garbage 1 '),2),(b,0),(a+b'EXTRA\n',0)]:
    try:verify(x,b'',4,rc)
    except RuntimeError:pass
    else:raise AssertionError('bad diagnostic accepted')
print('PASS pure warm diagnostic protocol: two valid model frames, six invalid rejected; no native workload')
