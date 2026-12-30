"""Strict PCM guarded timing body receipt and independent synthetic bag oracle.
This only evaluates complete receipts; no native execution or admission.
"""
import itertools,json,sys,hashlib
COUNTS=(2048,2048,8192,8192,2048,2048,2048,8192)
ROWS=(1024,1024,5,5,1024,1024,768,0)
PATTERNS=(6,6,6,6,6,6,5,4)
BLOCK=64
WARM=32
BASELINE=(128,112,96,80)
MERGE_SEMI=5
def need(ok,msg):
    if not ok:raise ValueError(msg)
def uint(s,maximum=(1<<64)-1):
    need(s.isascii() and s.isdecimal() and len(s)<=20 and (s=='0' or s[0]!='0'),'canonical uint')
    v=int(s);need(0<=v<=maximum,'bounded uint');return v
def bag(cls):
    if cls in (2,3):return [('<urn:yes>',)]*5
    if cls==6:return [('<urn:yes>',)]*768
    if cls==7:return []
    # Independent arithmetic fixture oracle: exactly first 64 hubs
    # have all four predicates, each with two distinct values.
    return sorted((f'<urn:hub{h}>',*(f'<urn:v{p}-{v}>' for p,v in enumerate(choices)))
                  for h in range(64) for choices in itertools.product(range(2),repeat=4))
def fingerprint(cls):
    rows=bag(cls);need(len(rows)==ROWS[cls],'independent expected count')
    h=14695981039346656037
    for row in rows:
        for cell in row:
            for c in cell.encode('ascii')+b'\0':h=((h^c)*1099511628211)&((1<<64)-1)
        h=((h^255)*1099511628211)&((1<<64)-1)
    return h
HASHES=tuple(fingerprint(cls) for cls in range(8))
def parse_body(raw,mode):
    need(mode in ('OFF','ON'),'exact mode')
    need(isinstance(raw,bytes) and 0<len(raw)<=512*1024 and raw.endswith(b'\n') and all(c==10 or 32<=c<=126 for c in raw),'bounded exact ASCII raw')
    it=iter(raw.decode('ascii').splitlines())
    need(next(it,None)=='PCM TIMING V1','exact header')
    classes=[]
    for cls,count in enumerate(COUNTS):
        a=next(it,'').split(' ');need(len(a)==8 and a[0]=='CLASS','exact class fields')
        z=list(map(uint,a[1:]));need(z==[cls,ROWS[cls],HASHES[cls],WARM,count,PATTERNS[cls],MERGE_SEMI],'exact class, bag, sample and natural strategy')
        profiles=[]
        for p in range(PATTERNS[cls]):
            b=next(it,'').split(' ');need(len(b)==5 and b[0]=='P','exact profile fields')
            u=list(map(uint,b[1:]));need(u[:2]==[cls,p],'exact class pattern order')
            profiles.append({'opens':u[2],'decoded_bytes':u[3]})
        target=profiles[2:]
        if cls<6:
            wanted=BASELINE if mode=='OFF' else (0,0,0,0)
            need(tuple(p['opens'] for p in target)==wanted,'exact measured target physical opens')
            need(all((p['decoded_bytes']>0 if mode=='OFF' else p['decoded_bytes']==0) for p in target),'exact target physical decode')
        elif cls==6:need(tuple(p['opens'] for p in target)==BASELINE[:3],'exact duplicate fallback opens')
        else:need(tuple(p['opens'] for p in target)==(128,0),'exact repeated zero fallback opens')
        samples=[]
        for start in range(0,count,BLOCK):
            b=next(it,'').split(' ');need(len(b)==6+BLOCK and b[0]=='B','exact sample block')
            u=list(map(uint,b[1:]));need(u[:5]==[cls,start,BLOCK,ROWS[cls],HASHES[cls]],'exact ordered sample block and lexical bag')
            need(all(0<v<1000000000 for v in u[5:]),'bounded positive sample')
            samples.extend(u[5:])
        need(len(samples)==count and sum(samples)>=100000000,'minimum complete 100ms/class')
        classes.append({'class':cls,'profile':profiles,'count':count,'samples_ns':samples,'strategy':MERGE_SEMI})
    done=next(it,'').split(' ');need(len(done)==4 and done[0]=='DONE','exact terminal')
    a=list(map(uint,done[1:]));need(a[:2]==[8,sum(COUNTS)] and sum(sum(c['samples_ns']) for c in classes)<=a[2]<180_000_000_000 and next(it,None) is None,'exact no extra terminal')
    return {'mode':mode,'classes':classes,'wall_ns':a[2]}
def nearest(xs,pct):
    a=sorted(xs);return a[(len(a)*pct+99)//100-1]
def parse(raw,mode):
    marker=b'B1_WORKLOAD_READY_V1\n'
    need(mode in ('off','on') and raw.startswith(marker),'exact guarded READY and mode')
    rec=parse_body(raw[len(marker):],mode.upper());out=[]
    for c in rec['classes']:
        xs=c['samples_ns'];out.append({'class':c['class'],'rows_per_query':ROWS[c['class']],'profile':c['profile'],'strategy':c['strategy'],'samples':len(xs),'warmups':WARM,'p50_ns':nearest(xs,50),'p95_ns':nearest(xs,95),'p99_ns':nearest(xs,99),'min_ns':min(xs),'max_ns':max(xs),'sum_timed_ns':sum(xs),'timed_qps':len(xs)*1e9/sum(xs)})
    return {'mode':mode,'raw_sha256':hashlib.sha256(raw).hexdigest(),'body_wall_ns':rec['wall_ns'],'classes':out,'timed_qps':sum(COUNTS)*1e9/sum(x['sum_timed_ns'] for x in out)}
def compare(before,after):
    need(before['mode']=='off' and after['mode']=='on' and len(before['classes'])==len(after['classes'])==8,'all eight exact classes one pair')
    out=[]
    for old,new in zip(before['classes'],after['classes']):
        cls=old['class'];need(cls==new['class'] and old['strategy']==new['strategy'],'same actual strategy')
        need(old['profile'][:2]==new['profile'][:2],'same seed chain physical profile')
        if cls>=6:need(old['profile']==new['profile'],'same fallback physical profile')
        qps=new['timed_qps']/old['timed_qps']-1;p95=new['p95_ns']/old['p95_ns']-1;p99=new['p99_ns']/old['p99_ns']-1
        gate=(qps>=.10 and p95<=-.10 and p99<=.05) if cls<4 else (qps>=-.05 and p95<=.05 and p99<=.05)
        out.append({'class':cls,'qps_delta':qps,'p95_delta':p95,'p99_delta':p99,'gate':gate})
    return out
