"""Pure fixed REE read timing receipt schema/model. No native execution here."""
import math,re,hashlib
READY=b'B1_WORKLOAD_READY_V1\n'
WARM=16
REPEATS=[4096,4096,16384,4096,128,8192,8192,8192]
COUNTS=[128,128,16,64,4097,16,16,16]
SOLUTIONS=[8192,8192,16,1024,65552,64,64,64]
NAMES=['dense-star','six-edge-tree','sparse','wide-posting','support-cap','root-leaf','cycle','repeated-edge']
def need(x,m):
    if not x:raise ValueError(m)
def fnv(rows):
    h=14695981039346656037
    for v in sorted(rows):
        for b in v.encode()+b'\0':h=((h^b)*1099511628211)&((1<<64)-1)
    return h
BAGS=[fnv([f'<urn:ree:h{i}>' for i in range(n)]) for n in COUNTS]
def number(x,maxv=2**64-1):
    need(re.fullmatch(r'0|[1-9][0-9]*',x) is not None and len(x)<=20,'canonical number')
    v=int(x);need(v<=maxv,'bounded number');return v
def verify_receipts(stdout,stderr):
    need(type(stdout) is bytes and type(stderr) is bytes and not stderr and len(stdout)<=1024**2 and stdout.startswith(READY) and stdout.endswith(b'\n') and b'\r' not in stdout and b'\0' not in stdout and stdout.count(READY)==1,'exact bounded source-pinned prework+timing capture')
    lines=stdout[len(READY):].decode('ascii').splitlines();need(lines and lines[0]=='SCOPE REE','exact isolated read scope');k=1;classes=[]
    for i,n in enumerate(REPEATS):
        row=lines[k].split(' ');k+=1
        need(len(row)==7 and row[0]=='CLASS' and number(row[1])==i and number(row[2])==SOLUTIONS[i] and number(row[3])==COUNTS[i] and number(row[4])==BAGS[i] and number(row[5])==WARM and number(row[6])==n,'exact independent class/bag cardinality/bag and warmup/repeat count')
        vals=[]
        while len(vals)<n:
            row=lines[k].split(' ');k+=1
            expect=min(64,n-len(vals))
            need(len(row)==4+expect and row[0]=='TIMES' and number(row[1])==i and number(row[2])==len(vals) and number(row[3])==expect,'exact contiguous bounded sample group')
            for s in row[4:]:
                v=number(s,10_000_000_000);need(0<v<10_000_000_000,'positive bounded native interval');vals.append(v)
        s=sorted(vals);total=sum(vals)
        classes.append({'class':i,'name':NAMES[i],'logical_bag_solutions':SOLUTIONS[i],'rows':COUNTS[i],'fingerprint':BAGS[i],'samples':n,'total_api_ns':total,'sufficient_time':total>=100_000_000,'qps':n*1e9/total,'p50_ns':s[math.ceil(n*0.5)-1],'p95_ns':s[math.ceil(n*0.95)-1],'p99_ns':s[math.ceil(n*0.99)-1]})
    need(k==len(lines)-1 and lines[k]==f'DONE 8 {sum(REPEATS)}','exact terminal all-class receipt')
    return {'verified':True,'classes':classes,'timed_queries':sum(REPEATS),'stdout_sha256':hashlib.sha256(stdout).hexdigest(),'one_worker':True,'native_workload':'immutable eager read Store::select exact output bag materialization, no diagnostic hooks; exact DISTINCT set (duplicates rejected) and ordinary lexical bag cardinality'}
def model():
    # Positive and negative purely textual protocol model, not actual native.
    lines=['SCOPE REE']
    for i,n in enumerate(REPEATS):
        lines.append(f'CLASS {i} {SOLUTIONS[i]} {COUNTS[i]} {BAGS[i]} {WARM} {n}')
        for start in range(0,n,64):
            m=min(64,n-start);lines.append(f'TIMES {i} {start} {m} '+' '.join(['100000']*m))
    lines.append(f'DONE 8 {sum(REPEATS)}')
    raw=READY+('\n'.join(lines)+'\n').encode();v=verify_receipts(raw,b'');need(v['timed_queries']==sum(REPEATS) and all(c['p95_ns']==100000 for c in v['classes']),'pure canonical model')
    bad=[raw.replace(READY,b'BAD\n',1),raw.replace(b'SCOPE REE',b'SCOPE BAD',1),raw.replace(b' 0 64 100000',b' 1 64 100000',1),raw.replace(b' 0 64 100000',b' 0 64 0',1),raw[:-1],raw.replace(b'DONE 8',b'DONE 7',1),raw.replace(b'CLASS 0 8192',b'CLASS 0 8191',1),raw.replace(b' 128 ',b' 127 ',1)]
    for z in bad:
        try:verify_receipts(z,b'')
        except (ValueError,IndexError):pass
        else:raise AssertionError('malformed receipt accepted')
    print('pure REE receipt model PASS (no native); classes',COUNTS,'fingerprints',BAGS,'samples',sum(REPEATS))
if __name__=='__main__':model()
