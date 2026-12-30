"""Independent exact receipt oracle for fixed serial SPIP MemorySession stages."""
import functools,hashlib,math,re
READY=b'B1_WORKLOAD_READY_V1\n'
WARM=8
SAMPLES=[256,256,256,256,256,256,2048]
NAMES=['out-hub-single','in-hub-single','one-to-one-single','two-predicate-fallback','WAH-fallback','one-to-two-boundary','same-subject-existing-swap']
def need(ok,why):
    if not ok:raise ValueError(why)
def uid(c,n):return f'<urn:spip:{c}{n:06d}>'
def initial(cls):
    p=uid('p',0);hub=uid('h',0)
    if cls==0:return {(hub,p,uid('o',i)) for i in range(8192)}
    if cls==1:return {(uid('s',i),p,hub) for i in range(8192)}
    if cls in (2,5,6):return {(uid('s',i),p,uid('o',i)) for i in range(8192)}
    if cls==3:return {(uid('s',i),p,uid('o',i)) for i in range(8192)}|{(uid('s',i),uid('q',0),uid('o',i)) for i in range(64)}
    if cls==4:return {(hub,uid('p',j),uid('o',i)) for j in range(12) for i in range(256)}
    raise ValueError('invalid class')
def marker(cls):
    if cls==6:return uid('s',4),uid('p',0),uid('o',5)
    return (uid('m',0),uid('q' if cls==5 else 'p',0),uid('m',1))
REMOVED=(uid('s',4),uid('p',0),uid('o',4))
def parity(cls,rows):
    result=rows|{marker(cls)}
    if cls==6:result=result-{REMOVED}
    return result
def edit(triple,ins):return ('INSERT DATA { ' if ins else 'DELETE DATA { ')+' '.join(triple)+' .  }'
def request(cls,ins):
    if cls!=6:return edit(marker(cls),ins)
    return edit(REMOVED,False)+'; '+edit(marker(cls),True) if ins else edit(marker(cls),False)+'; '+edit(REMOVED,True)
def fnv(data):
    h=14695981039346656037
    for b in data:h=((h^b)*1099511628211)&((1<<64)-1)
    return h
def fingerprint(rows):return fnv(b''.join(b'\x00'.join(v.encode() for v in t)+b'\x00' for t in sorted(rows)))
@functools.lru_cache(maxsize=1)
def expected():
    results=[]
    for cls,n in enumerate(SAMPLES):
        rows=initial(cls);need(marker(cls) not in rows,'fresh marker')
        size=len(rows);base=fingerprint(rows);changed=parity(cls,rows);present=fingerprint(changed)
        need(size==[8192,8192,8192,8256,3072,8192,8192][cls],'exact base cardinality')
        req=[fnv(request(cls,True).encode()),fnv(request(cls,False).encode())]
        tx=[(1 if i%2==0 or cls==6 else 0,1 if i%2 or cls==6 else 0,i+2,i+3,len(changed) if i%2==0 else size,present if i%2==0 else base,req[i%2]) for i in range(WARM+n)]
        results.append((size,base,tuple(tx)))
    return tuple(results)
def num(x,maxv=2**64-1):
    need(len(x)<=20 and re.fullmatch(r'0|[1-9][0-9]*',x) is not None,'canonical integer')
    value=int(x);need(value<=maxv,'bounded integer');return value
def verify_receipts(stdout,stderr):
    need(type(stdout) is bytes and type(stderr) is bytes and not stderr and 0<len(stdout)<=1024**2 and stdout.startswith(READY) and stdout.endswith(b'\n') and b'\r' not in stdout and b'\x00' not in stdout and stdout.count(READY)==1,'exact bounded pre-work and native receipts')
    lines=stdout[len(READY):].decode('ascii').splitlines();need(lines[0]=='SCOPE SPIP_SERIAL_STAGE','exact stage-only scope')
    classes=[];k=1
    for cls,n in enumerate(SAMPLES):
        size,bag,ex=expected()[cls]
        need(lines[k]==f'CLASS {cls} {WARM} {n} 2 {size}','exact seed and class');k+=1
        vals=[];ins=dele=generations=0
        for i,wanted in enumerate(ex):
            t=lines[k].split(' ');k+=1
            need(len(t)==11 and t[0]=='TX' and num(t[1])==cls and num(t[2])==i,'exact serial stage IDs')
            elapsed=num(t[3],10_000_000_000);fields=tuple(num(v) for v in t[4:])
            need(fields==wanted,'exact sequential edits, accepted sequence, RDF bag and request fingerprint')
            need(elapsed==0 if i<WARM else 0<elapsed<10_000_000_000,'warmup exclusion and positive timing')
            if i>=WARM:
                vals.append(elapsed);ins+=fields[0];dele+=fields[1];generations+=fields[3]-fields[2]
        need(lines[k]==f'PIN {cls} 2 {size} {bag}','exact old generation retained for two stages then released');k+=1
        ordered=sorted(vals);total=sum(vals);need(len(vals)==n and generations==n and ins==dele==(n if cls==6 else n//2),'exact accepted changed stages')
        classes.append({'class':cls,'name':NAMES[cls],'samples':n,'accepted_stages':n,'generations':generations,'inserted':ins,'deleted':dele,'total_api_ns':total,'sufficient_time':total>=100_000_000,'qps':n*1e9/total,'p50_ns':ordered[math.ceil(n*.5)-1],'p95_ns':ordered[math.ceil(n*.95)-1],'p99_ns':ordered[math.ceil(n*.99)-1]})
    need(k==len(lines)-1 and lines[k]==f'DONE 7 {sum(SAMPLES)}','exact terminal inventory')
    return {'verified':True,'classes':classes,'timed_stages':sum(SAMPLES),'serial_stage_only':True,'stdout_sha256':hashlib.sha256(stdout).hexdigest()}
def model():
    lines=['SCOPE SPIP_SERIAL_STAGE']
    for cls,(size,bag,ex) in enumerate(expected()):
        lines.append(f'CLASS {cls} {WARM} {SAMPLES[cls]} 2 {size}')
        for i,t in enumerate(ex):lines.append(f'TX {cls} {i} '+('0' if i<WARM else '1000000')+' '+' '.join(map(str,t)))
        lines.append(f'PIN {cls} 2 {size} {bag}')
    lines.append(f'DONE 7 {sum(SAMPLES)}')
    raw=READY+('\n'.join(lines)+'\n').encode()
    v=verify_receipts(raw,b'');need(v['timed_stages']==sum(SAMPLES) and all(c['p95_ns']==1000000 for c in v['classes']),'pure exact receipts model')
    mutations=[raw.replace(b'SCOPE SPIP_SERIAL_STAGE',b'SCOPE BAD',1),raw.replace(b'CLASS 0 8',b'CLASS 0 9',1),raw.replace(b'TX 0 0 0',b'TX 0 1 0',1),raw.replace(b'TX 0 8 1000000',b'TX 0 8 0',1),raw.replace(b'PIN 0 2',b'PIN 0 3',1),raw.replace(b'DONE 7',b'DONE 6',1),raw[:-1]]
    for z in mutations:
        need(z!=raw,'changed negative model')
        try:verify_receipts(z,b'')
        except (ValueError,IndexError):pass
        else:raise AssertionError('invalid receipt accepted')
    print('PASS pure SPIP fixed receipt model, bytes='+str(len(raw)), 'mutations='+str(len(mutations)))
def oracle_equivalence():
    """Exhaustive small RDF sets; full tuple equality under forced collisions."""
    from collections import Counter
    from itertools import product
    class Colliding:
        def __init__(self,t):self.t=t
        def __hash__(self):return 0
        def __eq__(self,other):return isinstance(other,Colliding) and self.t==other.t
    def ordinal(expected,actual,width):
        table={}
        for row in expected:
            key=Colliding(row)
            if key in table:return False
            table[key]=len(table)
        seen=[False]*len(table)
        for row in actual:
            if len(row)!=width:return False
            pos=table.get(Colliding(row))
            if pos is None or seen[pos]:return False
            seen[pos]=True
        return all(seen)
    triples=list(product(('s0','s1'),('p0','p1'),('o0','o1')))
    masks=[(),(0,),(2,),(0,2),(0,1),(1,2)]
    n=0
    for bits in range(256):
        rdf={t for i,t in enumerate(triples) if bits>>i&1}
        for key in triples:
            for m in masks:
                wanted=sorted(tuple(t[i] for i in range(3) if i not in m) for t in rdf if all(t[i]==key[i] for i in m))
                width=3-len(m)
                need(len(wanted)==len(set(wanted)),'fixed pattern full unbound projection injective')
                invalid=tuple('unexpected'+str(i) for i in range(width))
                candidates=[wanted,list(reversed(wanted)),[*wanted,invalid],[*wanted,('wrong-width',)*(width+1)]]
                if wanted:candidates.extend([wanted[:-1],[*wanted,wanted[0]],[*wanted[1:],wanted[-1]]])
                for actual in candidates:
                    need(ordinal(wanted,actual,width)==(Counter(wanted)==Counter(actual)),'ordinal equivalent to full multiset under collisions')
                    n+=1
    calls=rows_seen=values=0
    for cls,ns in enumerate(SAMPLES):
        src=initial(cls);changed=parity(cls,src);p=uid('p',0);hub=uid('h',0)
        key=(uid('s',0),p,hub) if cls==1 else (uid('s',0),p,uid('o',0)) if cls in (2,3,5,6) else (hub,p,uid('o',0))
        reps=[(ns+WARM)//2+4,(ns+WARM)//2+1]
        for rdf,rep in zip((src,changed),reps):
            for m in masks:
                projected=[tuple(t[i] for i in range(3) if i not in m) for t in rdf if all(t[i]==key[i] for i in m)]
                need(len(projected)==len(set(projected)),'actual parity fixture injective')
                calls+=rep;rows_seen+=len(projected)*rep;values+=len(projected)*(3-len(m))*rep
    need(calls==sum(n+WARM+5 for n in SAMPLES)*6,'exact outside-timer call count')
    print('PASS exact ordinal model under forced hash collisions: cases='+str(n), 'outside SELECTs='+str(calls), 'rows='+str(rows_seen))
if __name__=='__main__':
    model()
    oracle_equivalence()

