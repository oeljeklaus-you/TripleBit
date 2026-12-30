"""Exact WEN-only resident binary receipt parser, no native or authorization."""
import math, struct
READY=b'B1_WORKLOAD_READY_V1\n'
MAGIC=b'WENBIN1\n'
DONE=b'WENDONE\n'
NAMES=["tiny","limit-negative","identical","interleaved","split","wen-three","wen-four","wen-touch","wen-mixed","late-0","late-1","late-2","late-3","constant-negative","optional-negative","four"]
SAMPLES=(145408,145408,2048,4096,2048,2048,2048,16384,2048,2048,2048,2048,2048,2048,1024,1024)
WIDTHS=(3,3)+(4,)*14
WARMUPS=32
TOTAL=sum(SAMPLES)
FRAME=struct.Struct('<IIIIIQQQQQQQ')
WIRE=len(READY)+len(MAGIC)+8+len(NAMES)*FRAME.size+sum(n*w for n,w in zip(SAMPLES,WIDTHS))+len(DONE)+8
assert len(NAMES)==len(SAMPLES)==len(WIDTHS)==16 and TOTAL==333824 and FRAME.size==76 and WIRE==1045749<1048576
WORK={"tiny":{"result":4,"work":[2,8,2,16],"strategy":6},"limit-negative":{"result":4,"work":[2,8,2,16],"strategy":6},"identical":{"result":4096,"work":[2,8192,8,36614],"strategy":6},"interleaved":{"result":0,"work":[2,4096,4,16259],"strategy":6},"split":{"result":2051,"work":[2,3076,5,12179],"strategy":6},"wen-three":{"result":1024,"work":[3,3072,3,11913],"strategy":6},"wen-four":{"result":1024,"work":[4,4096,4,15884],"strategy":6},"wen-touch":{"result":10,"work":[2,1030,3,3995],"strategy":6},"wen-mixed":{"result":2048,"work":[3,6144,6,26624],"strategy":6},"late-0":{"result":1024,"work":[2,2048,2,10240],"strategy":6},"late-1":{"result":1024,"work":[2,2048,2,10240],"strategy":6},"late-2":{"result":1024,"work":[2,2048,2,10240],"strategy":6},"late-3":{"result":1024,"work":[2,2048,2,10240],"strategy":6},"constant-negative":{"result":4096,"work":[2,8192,8,32580],"strategy":6},"optional-negative":{"result":4096,"work":[0,0,0,0],"strategy":8},"four":{"result":2048,"work":[4,8192,8,40960],"strategy":6}}
FLOOR_NS=100_000_000
TARGETS={0}
def hub(i):return f'<urn:bce:h{i}>'
def expected(c):
    if c in (0,1):return [hub(i) for i in range(1,5)]
    if c==2:return [hub(i) for i in range(1,4097)]
    if c==3:return []
    if c==4:return [hub(2048)]*2051
    if c in (5,6):return [hub(i) for i in range(1,1025)]
    if c==7:return [hub(1024)]*10
    if c==8:return [hub(i) for i in range(2049,4097)]
    if 9<=c<=12:return [hub(i) for i in range(7169,8193)]
    if c in (13,14):return sorted(hub(i) for i in range(1,4097))
    if c==15:return [hub(i) for i in range(6145,8193)]
    raise ValueError(c)
def fingerprint(rows):
    h=14695981039346656037
    for r in rows:
        for b in r.encode()+b'\0':h=((h^b)*1099511628211)&((1<<64)-1)
    return h
def parse(raw,mode):
    assert mode in ('off','on') and len(raw)==WIRE and raw.startswith(READY+MAGIC)
    at=len(READY)+len(MAGIC);n,total=struct.unpack_from('<II',raw,at);at+=8
    assert (n,total)==(len(NAMES),TOTAL)
    classes=[]
    for c,name in enumerate(NAMES):
        i,nsamp,warm,count,strategy,hash_,opens,rows,chunks,decoded,wall,api=FRAME.unpack_from(raw,at);at+=FRAME.size
        assert (i,nsamp,warm)==(c,SAMPLES[c],WARMUPS)
        ref=WORK[name];want=expected(c);work=[opens,rows,chunks,decoded]
        assert count==len(want)==ref['result'] and hash_==fingerprint(want) and strategy==ref['strategy'] and work==ref['work'], (name,count,strategy,work,ref)
        width=WIDTHS[c];end=at+nsamp*width
        if width==3:
            durations=[int.from_bytes(raw[i:i+3],'little') for i in range(at,end,3)]
        else:durations=list(struct.unpack_from('<'+'I'*nsamp,raw,at))
        at=end
        assert len(durations)==nsamp and all(0<d<1<<(width*8) for d in durations) and sum(durations)==api and wall>=api>0
        classes.append(dict(id=c,name=name,count=count,hash=hash_,strategy=strategy,work=work,wall_ns=wall,api_ns=api,
                            adequate=api>=FLOOR_NS and wall>=FLOOR_NS,raw_ns=durations))
    assert raw[at:at+len(DONE)]==DONE;at+=len(DONE)
    totalwall,=struct.unpack_from('<Q',raw,at);at+=8
    assert at==len(raw) and totalwall>=sum(c['wall_ns'] for c in classes)
    return dict(mode=mode,classes=classes,total_wall_ns=totalwall)
def metrics(c):
    assert c['adequate']
    vals=sorted(c['raw_ns']);n=len(vals)
    q=lambda p:vals[math.ceil(p*n)-1]
    return dict(qps=n*1e9/c['api_ns'],p50=q(.5),p95=q(.95),p99=q(.99),wall_qps=n*1e9/c['wall_ns'])
def compare(arms):
    """Only after independent actual same-host guarded ABBA; no ratios for inadequate class."""
    assert [a['mode'] for a in arms]==['off','on','on','off']
    out=[]
    for c,name in enumerate(NAMES):
        v=[a['classes'][c] for a in arms]
        assert all((x['count'],x['hash'],x['strategy'],x['work'])==(v[0]['count'],v[0]['hash'],v[0]['strategy'],v[0]['work']) for x in v)
        if not all(x['adequate'] for x in v):
            out.append(dict(name=name,adequate=False,pass_gate=False,ratios=None));continue
        ms=[metrics(x) for x in v];pairs=[]
        for a,b in ((0,1),(3,2)):
            delta={k:ms[b][k]/ms[a][k]-1 for k in ms[a]}
            ok=(delta['qps']>=.05 and delta['p95']<=-.05) if c in TARGETS else (delta['qps']>=-.05 and delta['p95']<=.05)
            ok=ok and delta['p50']<=.05 and delta['p99']<=.05 and delta['wall_qps']>=-.05
            pairs.append(dict(off=ms[a],on=ms[b],delta=delta,pass_gate=ok))
        out.append(dict(name=name,adequate=True,pass_gate=all(p['pass_gate'] for p in pairs),pairs=pairs))
    return out
