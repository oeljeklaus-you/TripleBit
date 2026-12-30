"""Exact resident BCE binary receipt parser; pure source/fixture oracle, no native execution."""
import math, struct
READY=b'B1_WORKLOAD_READY_V1\n'
MAGIC=b'BCEBIN1\n'
DONE=b'BCEDONE\n'
NAMES=["late-0","late-1","late-2","late-3","disjoint","interior-gap","early","identical","tiny","limit-negative","four","interleaved","split","repeated-slot-negative","constant-negative","distinct-negative","order-negative","optional-negative"]
SAMPLES=(2048,2048,2048,2048,65536,65536,2048,2048,49152,49152,2048,2048,2048,2048,2048,1024,1024,1024)
WARMUPS=32
TOTAL=sum(SAMPLES)
FRAME=struct.Struct('<IIIIIQQQQQQQ')
WIRE=len(READY)+len(MAGIC)+8+len(NAMES)*FRAME.size+TOTAL*4+len(DONE)+8
assert TOTAL==254976 and FRAME.size==76 and WIRE<1048576
FOCUSED={"late-0":{"result":1024,"old":[2,9217,10,45960],"actual":[2,2048,2,10240]},"late-1":{"result":1024,"old":[2,9217,10,45960],"actual":[2,2048,2,10240]},"late-2":{"result":1024,"old":[2,9217,10,45960],"actual":[2,2048,2,10240]},"late-3":{"result":1024,"old":[2,9217,10,45960],"actual":[2,2048,2,10240]},"disjoint":{"result":0,"old":[2,4097,5,20360],"actual":[2,0,0,0]},"interior-gap":{"result":0,"old":[2,2049,3,8071],"actual":[2,0,0,0]},"early":{"result":1024,"old":[2,2049,3,9995],"actual":[2,2048,2,9990]},"identical":{"result":4096,"old":[2,8192,8,36614],"actual":[2,8192,8,36614]},"tiny":{"result":4,"old":[2,8,2,16],"actual":[2,8,2,16]},"limit-negative":{"result":4,"old":[2,8,2,16],"actual":[2,8,2,16]},"four":{"result":2048,"old":[4,20480,20,102275],"actual":[4,8192,8,40960]},"interleaved":{"result":0,"old":[2,4096,4,16259],"actual":[2,4096,4,16259]},"split":{"result":2051,"old":[2,3076,5,12179],"actual":[2,3076,5,12179]}}
TARGETS=set(range(7))-{6}|{10}
FLOOR_NS=100_000_000

def hub(i):return f'<urn:bce:h{i}>'
def expected(c):
    if c<4:return [hub(i) for i in range(7169,8193)]
    if c in (4,5,11):return []
    if c==6:return [hub(i) for i in range(1,1025)]
    if c==7:return [hub(i) for i in range(1,4097)]
    if c in (8,9):return [hub(i) for i in range(1,5)]
    if c==10:return [hub(i) for i in range(6145,8193)]
    if c==12:return [hub(2048)]*2051
    if c==16:return [hub(i) for i in range(10000,14096)]
    if c in (13,14,15,17):return sorted(hub(i) for i in range(1,4097))
    raise ValueError(c)

def fingerprint(rows):
    h=14695981039346656037
    for r in rows:
        for b in r.encode()+b'\0':h=((h^b)*1099511628211)&((1<<64)-1)
    return h

def parse(raw,mode):
    assert mode in ('off','on')
    assert len(raw)==WIRE and raw.startswith(READY+MAGIC)
    at=len(READY)+len(MAGIC);n,total=struct.unpack_from('<II',raw,at);at+=8
    assert (n,total)==(len(NAMES),TOTAL)
    classes=[]
    for c,name in enumerate(NAMES):
        i,nsamp,warm,count,strategy,hash_,opens,rows,chunks,decoded,wall,api=FRAME.unpack_from(raw,at);at+=FRAME.size
        assert (i,nsamp,warm)==(c,SAMPLES[c],WARMUPS)
        want=expected(c);assert count==len(want) and hash_==fingerprint(want)
        work=[opens,rows,chunks,decoded];assert 0<=strategy<=8
        if c<13:
            ref=FOCUSED[name];assert strategy==6 and count==ref['result']
            assert work==ref['actual' if mode=='on' else 'old'],(name,work,ref)
        durations=list(struct.unpack_from('<'+'I'*nsamp,raw,at));at+=nsamp*4
        assert all(d>0 for d in durations) and sum(durations)==api and wall>=api>0
        classes.append(dict(id=c,name=name,count=count,hash=hash_,strategy=strategy,work=work,wall_ns=wall,api_ns=api,
                            adequate=api>=FLOOR_NS and wall>=FLOOR_NS,raw_ns=durations))
    assert raw[at:at+len(DONE)]==DONE;at+=len(DONE)
    totalwall,=struct.unpack_from('<Q',raw,at);at+=8
    assert at==len(raw) and totalwall>=sum(c['wall_ns'] for c in classes)
    # Actual guard/observer must independently attest same-job barrier, exit/EOF,
    # inputs, original resource envelope, actual normal return and arm identity.
    # This parser alone does not authorize execution or establish guard success.
    return dict(mode=mode,classes=classes,total_wall_ns=totalwall)

def metrics(c):
    assert c['adequate']
    vals=sorted(c['raw_ns']);n=len(vals)
    q=lambda p:vals[math.ceil(p*n)-1]
    return dict(qps=n*1e9/c['api_ns'],p50=q(.5),p95=q(.95),p99=q(.99),
                wall_qps=n*1e9/c['wall_ns'])

def compare(arms):
    """Use only after independent guarded admission of all four same-host arms.
    No ratio for inadequate class; no pooling, no trimming, ABBA pairs fixed.
    Peak RSS remains an independent external guard comparator."""
    assert [a['mode'] for a in arms]==['off','on','on','off']
    out=[]
    for c,name in enumerate(NAMES):
        v=[a['classes'][c] for a in arms]
        assert len({(x['count'],x['hash'],x['strategy']) for x in v})==1
        if c>=13:assert all(x['work']==v[0]['work'] for x in v),'negative control changed merge profile'
        if not all(x['adequate'] for x in v):
            out.append(dict(name=name,adequate=False,pass_gate=False,ratios=None));continue
        ms=[metrics(x) for x in v];pairs=[]
        for a,b in ((0,1),(3,2)):
            delta={k:ms[b][k]/ms[a][k]-1 for k in ms[a]}
            # Prospective target gate, subject to root review prior to any runtime.
            # Target QPS/P95 gain >=10%; all other metrics and all adverse controls <=5% regression.
            ok=(delta['qps']>=.10 and delta['p95']<=-.10) if c in TARGETS else (delta['qps']>=-.05 and delta['p95']<=.05)
            ok=ok and delta['p50']<=.05 and delta['p99']<=.05 and delta['wall_qps']>=-.05
            pairs.append(dict(off=ms[a],on=ms[b],delta=delta,pass_gate=ok))
        out.append(dict(name=name,adequate=True,pass_gate=all(p['pass_gate'] for p in pairs),pairs=pairs))
    return out
