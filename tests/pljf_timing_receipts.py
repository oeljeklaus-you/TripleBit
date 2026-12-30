"""Pure independent ordered DATA write receipt oracle for fixed synthetic PLJF workload."""
import functools,hashlib,math,re
READY=b'B1_WORKLOAD_READY_V1\n'
WARM=8
SAMPLES=[128,128,128,64,64,128,128,64]
NAMES=['repeated-swap','compensated-net-zero','short-two-op','multi-predicate','novel-term-fallback','small-predicate-fallback','repeated-noop','deduplicated-wide-callbacks']
P='<urn:pljf:p>';Q='<urn:pljf:q>';N=8192
def need(ok,msg):
    if not ok:raise ValueError(msg)
def s(i):return f'<urn:pljf:s{i}>'
def o(i):return f'<urn:pljf:o{i}>'
def row(a,b,p=P):return (s(a),p,o(b))
def initial():return {row(i,i) for i in range(N)}|{row(1,0,Q)}
def nt(t):return ' '.join(t)+' . '
def request(ops):return ';'.join(('INSERT DATA { ' if add else 'DELETE DATA { ')+''.join(nt(t) for t in ts)+'}' for add,ts in ops)
def workload(cls,i):
    ops=[]
    def swap(a,b):
        if i%2:a,b=b,a
        ops.extend([(False,[a]),(True,[b])])
    def net(t,count):
        for _ in range(count):ops.extend([(False,[t]),(True,[t])])
    if cls in (0,3):
        for j in range(1,9):swap(row(j,j),row(j,j+1024))
        if cls==3:swap(row(1,0,Q),row(2,1,Q))
    elif cls==1:net(row(9,9),8)
    elif cls==2:swap(row(1,1),row(1,1025))
    elif cls==4:
        t=(s(100),P,f'<urn:pljf:novel{i}>')
        ops=[(True,[t]),(False,[t]),(False,[row(4,4)]),(True,[row(4,4)])]
    elif cls==5:net(row(1,0,Q),8)
    elif cls==6:
        for _ in range(8):ops.extend([(True,[row(1,1)]),(False,[row(1,1025)])])
    elif cls==7:
        for chunk in range(2):
            a=[row(j,j) for j in range(1+chunk*8,9+chunk*8) for _ in range(2)]
            b=[row(j,j+1024) for j in range(1+chunk*8,9+chunk*8) for _ in range(2)]
            if i%2:a,b=b,a
            ops.extend([(False,a),(True,b)])
    else:raise ValueError('invalid class')
    return ops
def apply(rows,ops):
    ins=dele=0
    for add,raw in ops:
        before=len(rows);items=set(raw)
        if add:rows.update(items);ins+=len(rows)-before
        else:rows.difference_update(items);dele+=before-len(rows)
    return ins,dele
def fnv(data):
    h=14695981039346656037
    for b in data:h=((h^b)*1099511628211)&((1<<64)-1)
    return h
@functools.lru_cache(maxsize=32)
def fingerprint(rows):return fnv(b''.join(b'\x00'.join(v.encode() for v in t)+b'\x00' for t in sorted(rows)))
@functools.lru_cache(maxsize=1)
def expected():
    classes=[]
    for cls,n in enumerate(SAMPLES):
        rows=initial();revision=17;tx=[]
        for i in range(WARM+n):
            ops=workload(cls,i);text=request(ops);ins,dele=apply(rows,ops);old=revision;revision+=bool(ins or dele)
            tx.append((ins,dele,old,revision,len(rows),fingerprint(frozenset(rows)),fnv(text.encode())))
        classes.append(tuple(tx))
    return tuple(classes)
def num(x,maxv=2**64-1):
    need(len(x)<=20 and re.fullmatch(r'0|[1-9][0-9]*',x) is not None,'canonical integer')
    value=int(x);need(value<=maxv,'bounded integer');return value
def verify_receipts(stdout,stderr):
    need(type(stdout) is bytes and type(stderr) is bytes and not stderr and 0<len(stdout)<=1024**2 and stdout.startswith(READY) and stdout.endswith(b'\n') and b'\r' not in stdout and b'\x00' not in stdout and stdout.count(READY)==1,'exact bounded pre-work and native receipts')
    lines=stdout[len(READY):].decode('ascii').splitlines();need(lines[0]=='SCOPE PLJF','exact single-writer scope')
    exp=expected();classes=[];k=1
    for cls,n in enumerate(SAMPLES):
        need(lines[k]==f'CLASS {cls} {WARM} {n} 17','exact seed and class');k+=1
        vals=[];ins=dele=generations=0
        for i,wanted in enumerate(exp[cls]):
            tokens=lines[k].split(' ');k+=1
            need(len(tokens)==11 and tokens[0]=='TX' and num(tokens[1])==cls and num(tokens[2])==i,'exact accepted ordered transaction IDs')
            elapsed=num(tokens[3],10_000_000_000);fields=tuple(num(v) for v in tokens[4:])
            need(fields==wanted,'exact sequential edits, generation, RDF bag and request fingerprint')
            need(elapsed==0 if i<WARM else 0<elapsed<10_000_000_000,'exact warmup exclusion and positive timing')
            if i>=WARM:
                vals.append(elapsed);ins+=fields[0];dele+=fields[1];generations+=fields[3]-fields[2]
        ordered=sorted(vals);total=sum(vals);need(len(vals)==n,'exact accepted timing count')
        classes.append({'class':cls,'name':NAMES[cls],'samples':n,'accepted_requests':n,'generations':generations,'inserted':ins,'deleted':dele,'total_api_ns':total,'sufficient_time':total>=100_000_000,'qps':n*1e9/total,'generations_per_s':generations*1e9/total,'edits_per_s':(ins+dele)*1e9/total,'p50_ns':ordered[math.ceil(n*.5)-1],'p95_ns':ordered[math.ceil(n*.95)-1],'p99_ns':ordered[math.ceil(n*.99)-1]})
    need(k==len(lines)-1 and lines[k]==f'DONE 8 {sum(SAMPLES)}','exact terminal receipt inventory')
    return {'verified':True,'classes':classes,'timed_requests':sum(SAMPLES),'one_writer':True,'stdout_sha256':hashlib.sha256(stdout).hexdigest()}
def model():
    lines=['SCOPE PLJF']
    for cls,tx in enumerate(expected()):
        lines.append(f'CLASS {cls} {WARM} {SAMPLES[cls]} 17')
        for i,t in enumerate(tx):lines.append(f'TX {cls} {i} '+('0' if i<WARM else '1000000')+' '+' '.join(map(str,t)))
    lines.append(f'DONE 8 {sum(SAMPLES)}')
    raw=READY+('\n'.join(lines)+'\n').encode()
    v=verify_receipts(raw,b'');need(v['timed_requests']==sum(SAMPLES) and all(c['p95_ns']==1000000 for c in v['classes']),'pure exact receipt model')
    mutations=[raw.replace(b'SCOPE PLJF',b'SCOPE BAD',1),raw.replace(b'CLASS 0 8',b'CLASS 0 9',1),raw.replace(b'TX 0 0 0',b'TX 0 1 0',1),raw.replace(b'TX 0 8 1000000',b'TX 0 8 0',1),raw.replace(b'DONE 8',b'DONE 7',1),raw[:-1],raw.replace(b' 17 18 ',b' 17 19 ',1)]
    for z in mutations:
        need(z!=raw,'changed negative model')
        try:verify_receipts(z,b'')
        except (ValueError,IndexError):pass
        else:raise AssertionError('malformed native receipt accepted')
    print('Pure PLJF timing receipt model PASS, no native:',sum(SAMPLES),'timed requests',[(c['name'],c['generations'],c['inserted'],c['deleted']) for c in v['classes']])
if __name__=='__main__':model()
