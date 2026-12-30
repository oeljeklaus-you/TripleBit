"""Pure resident BC static lexical/wire/decision oracle. Never invokes native."""
from collections import defaultdict,Counter
from functools import lru_cache
import collections,hashlib,re,math,copy,json
READY=b'B1_WORKLOAD_READY_V1\n'
SCOPE=b'SCOPE PHYSICAL-BC-RESIDENT-LEB128-V2\n'
SAMPLES=(65536,256,128,256);WARM=16;FRAME=256
NAMES=('metadata-count','factorized-star-count','single-pattern-distinct','joint-two-pattern-distinct')
PHYSICAL=((0,0,0,0,0,0,0,0,0,0,0),(2,28672,28,100240,0,0,0,0,0,0,0),(1,16384,16,57282,0,0,0,0,0,0,0),(2,3584,4,10640,0,0,0,0,0,0,0))
def require(x,msg):
    if not x:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def fnv(data,h=14695981039346656037):
    for x in data:h=((h^x)*1099511628211)&((1<<64)-1)
    return h
def I(x):return '<urn:phys:'+x+'>'
def T(x,n):return I(x+f'{n:06d}')
def Q(v,b):return 'SELECT '+v+' WHERE { '+b+' }'
def pat(s,p,o):return ' '.join((s,p,o))+' . '
def integer(n):return '"'+str(n)+'"^^<http://www.w3.org/2001/XMLSchema#integer>'
PINS=[
 ('f27eff5ec9be167aed5f8fcf3500b0e2ded1688ad53db02698865b019faa18fe','3a9976c6f7eeba7898011914765c704658e480937b0094cfc212550fce6ffa18',1883597520762318010),
 ('87472b5475ac7c54fb87cc39982a667098353914508603a57a29e8ad7cad7944','67979802cfd478d79d0fc4019bb5969cc1c34d0480930850b3b6b8b4e496d3fc',15135775301970614258),
 ('f27eff5ec9be167aed5f8fcf3500b0e2ded1688ad53db02698865b019faa18fe','84e9e786ae1f5ed6249428dec83b895fa0ecf75eb5870d347fbe8fd6a7856e68',17180117430440125905),
 ('555c1ce067907dd09ecac3ef6671b15a6b306599be1e1feb730853e52f3e88d2','39b5d4bf72dcb9ad6dc5951ce0688e65692884526acfc86c1f08193a9109482d',20392799980281297)]
@lru_cache(maxsize=4)
def fixture(cls):
    p,q=I('p'),I('q')
    if cls in (0,2):
        raw=[(T('s',i),p,T('o',i)) for i in range(16384)]
        rows=set(raw);n=len(rows);bgp=0
        if cls==0:query=Q('(COUNT(*) AS ?n) (COUNT(?absent) AS ?u)',pat('?s',p,'?o'));out=(integer(n),integer(0));prod=1;label='eager-index-count'
        else:query=Q('(COUNT(DISTINCT ?o) AS ?n)',pat('?s',p,'?o'));out=(integer(len({r[2] for r in rows})),);prod=0;label='-'
    else:
        hubs=4096 if cls==1 else 512;raw=[]
        for i in range(hubs):raw.extend([(T('h',i),p,T('a',4*i+j)) for j in range(4)]+[(T('h',i),q,T('b',3*i+j)) for j in range(3)])
        if cls==3:raw.extend([raw[0],raw[4]])
        rows=set(raw);left=collections.defaultdict(list);right=collections.defaultdict(list)
        for s,k,o in rows:(left if k==p else right)[s].append(o)
        # independent exact lexical join, not product estimates.
        joined=[(s,a,b) for s,aa in left.items() for a in aa for b in right[s]]
        n=len(joined);bgp=n if cls==3 else 0
        if cls==1:query=Q('(COUNT(*) AS ?n)',pat('?h',p,'?a')+pat('?h',q,'?b'));out=(integer(n),);prod=3;label='factorized-star-count'
        else:
            counts=collections.Counter(a for _,a,_ in joined)
            require(len(raw)==3586 and len(rows)==3584 and n==6144 and len(counts)==2048 and set(counts.values())=={3},'duplicate RDF input, exact intermediate multiplicity')
            query=Q('(COUNT(DISTINCT ?a) AS ?n)',pat('?h',p,'?a')+pat('?h',q,'?b'));out=(integer(len(counts)),);prod=0;label='-'
    data=''.join(' '.join(r)+' .\n' for r in raw).encode();qb=query.encode();bh=fnv(b''.join(t.encode()+b'\0' for t in out)+b'\xff')
    require((sha(data),sha(qb),bh)==PINS[cls],'independent predeclared fixture/hash pins')
    return [cls,len(raw),len(rows),fnv(data),fnv(qb),bh,prod,int(cls==3),bgp,n,1,1,1,8],label
def header(cls):
    vals,label=fixture(cls)
    return ('CLASS '+' '.join(map(str,[cls,SAMPLES[cls],WARM,*vals[1:],*PHYSICAL[cls]]))+' '+label+'\n').encode()
def encode(n):
    require(type(n) is int and 0<n<10_000_000_000,'positive bounded duration')
    b=bytearray()
    while n:
        v=n&127;n>>=7;b.append(v|(128 if n else 0))
    return bytes(b)
def decode(raw,n):
    p=0;values=[]
    for _ in range(n):
        start=p;v=0
        for k in range(5):
            require(p<len(raw),'truncated ULEB');x=raw[p];p+=1;v|=(x&127)<<(7*k)
            if not x&128:break
        else:raise ValueError('overlong ULEB')
        require(0<v<10_000_000_000 and raw[start:p]==encode(v),'exact canonical duration')
        values.append(v)
    require(p==len(raw),'exact frame payload')
    return values
FRAMES=sum((n+FRAME-1)//FRAME for n in SAMPLES)
BOUND=5*sum(SAMPLES)+32*FRAMES+4096+64*len(SAMPLES)
def line(raw,p):
    i=raw.find(b'\n',p);require(p<=i and i-p<=512,'bounded exact header line')
    return raw[p:i+1],i+1
def read_receipts(raw,stderr):
    require(type(raw) is bytes and type(stderr) is bytes and not stderr and len(raw)<=BOUND<=1048576 and raw.startswith(READY+SCOPE),'exact bounded prework scope wire')
    p=len(READY)+len(SCOPE);classes=[]
    for cls,n in enumerate(SAMPLES):
        h,p=line(raw,p);require(h==header(cls),'exact prior actual fixture, logical and physical preclock counters')
        wall_line,p=line(raw,p)
        m_wall=re.fullmatch(rb'WALL (0|[1-9][0-9]*) ([1-9][0-9]{0,11}) ([1-9][0-9]{0,11})\n',wall_line)
        require(m_wall and int(m_wall[1])==cls and len(wall_line)<=64,'exact canonical direct class wall receipt')
        class_wall,reported_api=map(int,m_wall.groups()[1:])
        require(0<reported_api<=class_wall<180_000_000_000,'direct wall must enclose API sum and fit original guard cap')
        values=[]
        for off in range(0,n,FRAME):
            used=min(FRAME,n-off);h,p=line(raw,p)
            m=re.fullmatch(rb'TIMES (0|[1-9][0-9]*) (0|[1-9][0-9]*) ([1-9][0-9]*) ([1-9][0-9]*)\n',h)
            require(m and tuple(map(int,m.groups()[:3]))==(cls,off,used) and len(h)<=32,'exact frame identity')
            size=int(m[4]);require(used<=size<=5*used and p+size<len(raw) and raw[p+size]==10,'bounded canonical payload/delimiter')
            values.extend(decode(raw[p:p+size],used));p+=size+1
        require(len(values)==n,'complete sample count')
        sorted_values=sorted(values);total=sum(values)
        require(total==reported_api and total<=class_wall,'recomputed raw API sum exactly matches direct wall envelope')
        def q(pct):return sorted_values[(pct*n+99)//100-1]
        classes.append({'class':cls,'name':NAMES[cls],'samples':n,'total_api_ns':total,'class_wall_ns':class_wall,'api_qps':n*1e9/total,'class_wall_qps':n*1e9/class_wall,'sufficient':total>=100_000_000 and class_wall>=100_000_000,
                        'p50_ns':q(50),'p95_ns':q(95),'p99_ns':q(99),'sample_sha256':sha(b''.join(encode(v) for v in values))})
    h,p=line(raw,p);require(h==b'DONE 4 66176\n' and p==len(raw),'exact terminal inventory and EOF')
    return {'verified':True,'wire':'canonical-uleb128-v2-class-wall','timed_queries':sum(SAMPLES),'logical_frames':FRAMES,'classes':classes,'stdout_sha256':sha(raw)}
def compare(arms,batch_elapsed_s):
    # Only after actual external verifier independently observes complete
    # same-host source/guard/kernel/native/cap evidence in all four arms.
    require(type(arms) is list and len(arms)==4 and [a['mode'] for a in arms]==['OFF','ON','ON','OFF'],'exact matched ABBA')
    require(all(a['verified'] is True and a['wire']=='canonical-uleb128-v2-class-wall' and a['timed_queries']==sum(SAMPLES) and a['logical_frames']==FRAMES and len(a['classes'])==4 for a in arms),'complete original receipts')
    require(all(type(a[k]) is str and re.fullmatch('[0-9a-f]{64}',a[k]) is not None for a in arms for k in ('ci_context_sha256','provider_sha256')) and len({a['ci_context_sha256'] for a in arms})==1 and len({a['provider_sha256'] for a in arms})==1,'same host/provider and exact source pair')
    for a in arms:
        require(type(a['peak_aggregate_rss']) is int and 0<a['peak_aggregate_rss']<=2**30 and type(a['guard_elapsed_s']) in (int,float) and math.isfinite(a['guard_elapsed_s']) and type(a['controller_elapsed_s']) in (int,float) and math.isfinite(a['controller_elapsed_s']) and 0<a['guard_elapsed_s']<=a['controller_elapsed_s']<180,'unchanged guard/controller and RSS caps')
        for z in a['classes']:
            api=z['total_api_ns'];wall=z['class_wall_ns'];n=z['samples']
            require(type(api) is int and type(wall) is int and 0<api<=wall<180_000_000_000 and type(n) is int and n>0,'actual class wall encloses API intervals')
            require(z['api_qps']==n*1e9/api and z['class_wall_qps']==n*1e9/wall and z['sufficient'] is (api>=100_000_000 and wall>=100_000_000),'exact derived wall/API metrics')
        total=sum(z['total_api_ns'] for z in a['classes']);wall_total=sum(z['class_wall_ns'] for z in a['classes'])
        require(0<total<=wall_total<=a['guard_elapsed_s']*1e9,'serial class walls and API intervals fit enclosing guard wall')
    require(type(batch_elapsed_s) in (int,float) and math.isfinite(batch_elapsed_s) and 0<sum(a['controller_elapsed_s'] for a in arms)<=batch_elapsed_s<720,'actual full batch/controller wall under unchanged aggregate cap')
    outcomes=[]
    for k,name in enumerate(NAMES):
        rows=[a['classes'][k] for a in arms]
        require(all(r['class']==k and r['name']==name and r['samples']==SAMPLES[k] for r in rows),'matched exact class inventory')
        adequate=all(r['total_api_ns']>=100_000_000 and r['class_wall_ns']>=100_000_000 for r in rows);pairs=[]
        if adequate:
            for off,on in ((rows[0],rows[1]),(rows[3],rows[2])):
                api_bad=off['total_api_ns']*20<on['total_api_ns']*19
                wall_bad=off['class_wall_ns']*20<on['class_wall_ns']*19
                bad=api_bad or wall_bad or on['p95_ns']*20>off['p95_ns']*21 or on['p99_ns']*20>off['p99_ns']*21
                pairs.append(dict(api_qps_ratio=off['total_api_ns']/on['total_api_ns'],class_wall_qps_ratio=off['class_wall_ns']/on['class_wall_ns'],p50_ratio=on['p50_ns']/off['p50_ns'],p95_ratio=on['p95_ns']/off['p95_ns'],p99_ratio=on['p99_ns']/off['p99_ns'],api_qps_adverse=api_bad,class_wall_qps_adverse=wall_bad,adverse=bad))
        outcomes.append(dict(class_id=k,name=name,adequate=adequate,pairs=pairs,raw_api_sum_ns=[r['total_api_ns'] for r in rows],raw_class_wall_ns=[r['class_wall_ns'] for r in rows],raw_api_qps=[r['api_qps'] for r in rows] if adequate else [],raw_class_wall_qps=[r['class_wall_qps'] for r in rows] if adequate else []))
    insufficient=[r['class_id'] for r in outcomes if not r['adequate']]
    adverse=[r['class_id'] for r in outcomes if any(p['adverse'] for p in r['pairs'])]
    # Conservative explicit material RSS gate, same paired orientation. RSS is
    # whole guard aggregate process memory, not per-query memory or allocation.
    rss=[a['peak_aggregate_rss'] for a in arms];rss_adverse=any(rss[on]*20>rss[off]*21 for off,on in [(0,1),(3,2)])
    state='HOLD_ADVERSE' if adverse else 'HOLD_INSUFFICIENT_TIME' if insufficient else 'HOLD_RSS' if rss_adverse else 'ARCHITECTURE_REVIEW_ONLY'
    return {'status':state,'classes':outcomes,'inadequate':insufficient,'adverse':adverse,'rss_adverse':rss_adverse,'rss_bytes':rss,'batch_elapsed_s':batch_elapsed_s,
            'scope':'BC00 versus BC11 combined architecture overhead only, not factorial interaction or synergy; no automatic merge',
            'class_wall':'direct warmup-excluded, all measured calls and exact checks, before stdout/sample packing; API intervals separately summed'}
def wire(values,wall_extra=1000):
    out=bytearray(READY+SCOPE)
    for cls,n in enumerate(SAMPLES):
        out.extend(header(cls));value=values[cls]
        api=n*value;wall=api+wall_extra
        out.extend(f'WALL {cls} {wall} {api}\n'.encode())
        for off in range(0,n,FRAME):
            used=min(FRAME,n-off);payload=encode(value)*used
            out.extend(f'TIMES {cls} {off} {used} {len(payload)}\n'.encode());out.extend(payload+b'\n')
    out.extend(b'DONE 4 66176\n');return bytes(out)
def model():
    require(sum(SAMPLES)==66176 and FRAMES==259 and BOUND==343520,'exact declared capacity with four wall frames')
    # Codec structural upper bound is intentionally not a viable run: all
    # samples at max duration exceed the guard. Reject that impossible wall.
    worst=wire([9_999_999_999]*4)
    require(len(worst)<=BOUND and decode(encode(9_999_999_999),1)==[9_999_999_999],'exact conservative worst encoding size')
    try:read_receipts(worst,b'')
    except ValueError:pass
    else:raise AssertionError('impossible aggregate wall admitted')
    raw=wire([2000,1_000_000,1_000_000,1_000_000]);result=read_receipts(raw,b'')
    require(all(x['class_wall_ns']==x['total_api_ns']+1000 and x['sufficient'] for x in result['classes']),'exact valid direct wall and raw API sum')
    first_api=SAMPLES[0]*2000;first_wall=first_api+1000
    good_wall=f'WALL 0 {first_wall} {first_api}\n'.encode()
    bad=[raw[:-1],raw+b'x',raw.replace(b'CLASS 3 ',b'CLASS 2 ',1),raw.replace(b'TIMES 0 0 ',b'TIMES 0 1 ',1),raw.replace(b'6144',b'6143',1),
         raw.replace(good_wall,b'',1),raw.replace(good_wall,f'WALL 1 {first_wall} {first_api}\n'.encode(),1),
         raw.replace(good_wall,f'WALL 0 {first_api-1} {first_api}\n'.encode(),1),
         raw.replace(good_wall,f'WALL 0 {first_wall} {first_api-1}\n'.encode(),1),
         raw.replace(good_wall,f'WALL 0 180000000000 {first_api}\n'.encode(),1),
         raw.replace(good_wall,f'WALL 0 0{first_wall} {first_api}\n'.encode(),1)]
    for x in bad:
        try:read_receipts(x,b'')
        except ValueError:pass
        else:raise AssertionError('invalid exact receipt admitted')
    for x in (b'\0',b'\x80\x00',b'\x80'*5,b'\xff'*4+b'\x7f'):
        try:decode(x,1)
        except ValueError:pass
        else:raise AssertionError('invalid ULEB')
    arms=[{**copy.deepcopy(result),'mode':m,'ci_context_sha256':'a'*64,'provider_sha256':'b'*64,'peak_aggregate_rss':64*1048576,'guard_elapsed_s':10,'controller_elapsed_s':11} for m in ('OFF','ON','ON','OFF')]
    require(compare(arms,45)['status']=='ARCHITECTURE_REVIEW_ONLY','exact adequate model, no automatic merge')
    def update_time(z,api,wall):
        z.update(total_api_ns=api,class_wall_ns=wall,api_qps=z['samples']*1e9/api,class_wall_qps=z['samples']*1e9/wall,sufficient=api>=100_000_000 and wall>=100_000_000)
    for key,value in [('p95_ns',1_050_001),('p99_ns',1_050_001)]:
        bad=copy.deepcopy(arms);bad[1]['classes'][1][key]=value;require(compare(bad,45)['status']=='HOLD_ADVERSE','strict API percentile adverse')
    bad=copy.deepcopy(arms);z=bad[1]['classes'][1];update_time(z,SAMPLES[1]*1_060_000,SAMPLES[1]*1_060_000+1000);require(compare(bad,45)['status']=='HOLD_ADVERSE','strict API QPS adverse')
    bad=copy.deepcopy(arms);z=bad[1]['classes'][1];update_time(z,z['total_api_ns'],z['class_wall_ns']*106//100);dec=compare(bad,45)
    require(dec['status']=='HOLD_ADVERSE' and dec['classes'][1]['pairs'][0]['class_wall_qps_adverse'] is True and dec['classes'][1]['pairs'][0]['api_qps_adverse'] is False,'strict separate wall QPS adverse')
    bad=copy.deepcopy(arms);update_time(bad[1]['classes'][0],99_999_998,99_999_999);hold=compare(bad,45)
    require(hold['status']=='HOLD_INSUFFICIENT_TIME' and hold['classes'][0]['pairs']==[] and hold['classes'][0]['raw_class_wall_qps']==[],'strict both inadequate ratio suppression')
    bad=copy.deepcopy(arms);update_time(bad[1]['classes'][0],99_999_999,150_000_000);require(compare(bad,45)['status']=='HOLD_INSUFFICIENT_TIME','adequate wall cannot substitute for inadequate API')
    bad=copy.deepcopy(arms);bad[1]['peak_aggregate_rss']=68*1048576;require(compare(bad,45)['status']=='HOLD_RSS','conservative material RSS model')
    for change in ('partial','host','time','controller','batch','wall','derived'):
        bad=copy.deepcopy(arms)
        if change=='partial':bad.pop()
        elif change=='host':bad[1]['ci_context_sha256']='c'*64
        elif change=='time':bad[1]['guard_elapsed_s']=0.01
        elif change=='controller':bad[1]['controller_elapsed_s']=180
        elif change=='wall':
            z=bad[1]['classes'][0];update_time(z,z['total_api_ns'],11_000_000_000)
        elif change=='derived':bad[1]['classes'][0]['class_wall_qps']=1
        try:compare(bad,720 if change=='batch' else 45)
        except ValueError:pass
        else:raise AssertionError('invalid arm comparison')
    print('PASS exact 4 fixed prior actual fixtures, 66176 samples, 259 frames, 4 direct-wall receipts, bound',BOUND,'synthetic worst encoding bytes',len(worst))
    print('PASS strict direct wall/API sum, both floors, distinct wall QPS adverse, API P95/P99/QPS/RSS and incomplete/unequal guard rejection; no native')
if __name__=='__main__':model()
