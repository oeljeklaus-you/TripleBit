"""Strict bounded MJS synthetic receipt oracle, no native execution."""
import json,sys,hashlib
COUNTS=(8192,8192,2048,2048,2048,2048,2048,2048)
ROWS=(16,16,2048,2048,256,256,2048,2069)
PHYSICAL=(8208,8208,4096,4096,8704,10752,4096,6151)
MERGE=6
WARM=32
BLOCK=64
def need(ok,msg):
    if not ok:raise ValueError(msg)
def uint(s,maximum=(1<<64)-1):
    need(s.isascii() and s.isdecimal() and len(s)<=20 and (s=='0' or s[0]!='0'),'canonical uint')
    n=int(s);need(0<=n<=maximum,'bounded uint');return n
def expected_keys(cls):
    if cls<2:return range(512,8193,512)
    if cls in (2,3,6):return range(1,2049)
    if cls in (4,5):
        gap=(33,41)[cls-4];return range(gap,gap*256+1,gap)
    return [2]*2050+[3]*19
def fnv(cls):
    h=14695981039346656037
    keys=expected_keys(cls);need(len(keys)==ROWS[cls],'independent count')
    for k in keys:
        for c in f'<urn:k{k:08d}>'.encode('ascii')+b'\0':
            h=((h^c)*1099511628211)&((1<<64)-1)
    return h
def parse_body(raw,mode):
    need(mode in ('OFF','ON'),'exact mode')
    need(isinstance(raw,bytes) and 0<len(raw)<=512*1024 and raw.endswith(b'\n') and all(c==10 or 32<=c<=126 for c in raw),'exact bounded ASCII raw')
    lines=iter(raw.decode('ascii').splitlines())
    need(next(lines,None)=='MJS TIMING V1','exact header')
    classes=[]
    for cls,count in enumerate(COUNTS):
        line=next(lines,None);need(line is not None,'complete class')
        a=line.split(' ');need(len(a)==9 and a[0]=='CLASS','exact class fields')
        z=list(map(uint,a[1:]))
        need(z[:5]==[cls,ROWS[cls],fnv(cls),WARM,count] and z[7]==PHYSICAL[cls],'exact fixture and cardinality/hash')
        strategy,stream=z[5:7]
        need(strategy<=8 and (cls==6 or strategy==MERGE) and (cls!=7 or stream>0),'qualified natural strategy/stream')
        profiles=[]
        for i in range(2):
            b=next(lines,'').split(' ');need(len(b)==5 and b[0]=='P','exact profile')
            u=list(map(uint,b[1:]));need(u[:2]==[cls,i] and u[2]<=PHYSICAL[cls],'exact ordered bounded profile')
            profiles.append({'rows':u[2],'decoded_bytes':u[3]})
        physical=sum(p['rows'] for p in profiles)
        if cls<=5:
            need(physical<=PHYSICAL[cls],'bounded merge physical rows')
            if mode=='OFF' or cls in (2,3,4):need(physical==PHYSICAL[cls],'legacy/dense/near-threshold full scan')
            if mode=='ON' and cls<2:need(physical<PHYSICAL[cls],'actual target physical work reduction')
        samples=[]
        for start in range(0,count,BLOCK):
            b=next(lines,'').split(' ');need(len(b)==6+BLOCK and b[0]=='B','exact sample block')
            u=list(map(uint,b[1:]));need(u[:5]==[cls,start,BLOCK,ROWS[cls],fnv(cls)],'exact ordered sample block/bag')
            need(all(0<t<1000000000 for t in u[5:]),'bounded positive duration')
            samples.extend(u[5:])
        need(len(samples)==count and sum(samples)>=100000000,'minimum measured 100ms/class')
        classes.append({'class':cls,'strategy':strategy,'streamed_groups':stream,'profile':profiles,'count':count,'samples_ns':samples})
    done=next(lines,'').split(' ');need(len(done)==4 and done[0]=='DONE','exact terminal receipt')
    a=list(map(uint,done[1:]));need(a[:2]==[8,sum(COUNTS)] and sum(sum(c['samples_ns']) for c in classes)<=a[2]<180_000_000_000 and next(lines,None) is None,'exact full terminal/wall/no extra')
    return {'mode':mode,'classes':classes,'wall_ns':a[2]}
def nearest(xs,pct):
    a=sorted(xs);return a[(len(a)*pct+99)//100-1]
def parse(raw,mode):
    marker=b'B1_WORKLOAD_READY_V1\n'
    need(mode in ('off','on') and raw.startswith(marker),'exact guarded READY and mode')
    rec=parse_body(raw[len(marker):],mode.upper())
    out=[]
    for c in rec['classes']:
        xs=c['samples_ns'];out.append({'class':c['class'],'profile':c['profile'],'rows_per_query':ROWS[c['class']],'strategy':c['strategy'],'streamed_groups':c['streamed_groups'],'samples':len(xs),'warmups':WARM,'p50_ns':nearest(xs,50),'p95_ns':nearest(xs,95),'p99_ns':nearest(xs,99),'min_ns':min(xs),'max_ns':max(xs),'sum_timed_ns':sum(xs),'timed_qps':len(xs)*1e9/sum(xs)})
    return {'mode':mode,'raw_sha256':hashlib.sha256(raw).hexdigest(),'body_wall_ns':rec['wall_ns'],'classes':out,'timed_qps':sum(COUNTS)*1e9/sum(x['sum_timed_ns'] for x in out)}

def compare(before,after):
    need(before['mode']=='off' and after['mode']=='on','one exact order-pair')
    a,b=before['classes'],after['classes'];need(len(a)==len(b)==8,'all classes retained')
    comparisons=[]
    for old,new in zip(a,b):
        cls=old['class'];need(cls==new['class'] and old['strategy']==new['strategy'],'same actual strategy')
        qps=new['timed_qps']/old['timed_qps']-1
        p95=new['p95_ns']/old['p95_ns']-1
        p99=new['p99_ns']/old['p99_ns']-1
        # Proposed stricter predeclared tail gate: targets improve P99
        # >=10% as well as P95; controls cannot regress >5% on either.
        gate=(qps>=.10 and p95<=-.10 and p99<=-.10) if cls<2 else (qps>=-.05 and p95<=.05 and p99<=.05)
        comparisons.append({'class':cls,'qps_delta':qps,'p95_delta':p95,'p99_delta':p99,'gate':gate})
    return comparisons
