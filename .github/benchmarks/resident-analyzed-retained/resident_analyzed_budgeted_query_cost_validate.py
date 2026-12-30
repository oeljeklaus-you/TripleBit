"""Pure independent lexical oracle + bounded protected receipt validation. Never invokes ELF."""
import base64,hashlib,json,math,sys
ROWS=(64,1024,64,96,1,1,0,0)
CLASSES=(((0,32768),(2,32768)),((0,4096),(1,4096),(6,4096)),
         ((2,16384),(3,16384),(4,16384),(5,16384)),((7,65536),))
CAP=1048576
def fixture():
    triples=set()
    def add(p,s,o):triples.add((s,p,o))
    for p,leaf,hub in ((0,'hl','hp'),(1,'hr','hq')):
        for i in range(3072):add(p,(hub,0),(leaf,i))
        for i in range(64):add(p,('k',i),(leaf,3072+i))
    for p,leaf in ((2,'dl'),(3,'dr')):
        for i in range(1024):add(p,('dk',i),(leaf,i))
    for i in range(512):add(4,('fh',i),('fo',i%8))
    for i in range(96):add(5,('common',0),('mix',i))
    for p in range(6,256):
        for i in range(96):add(p,('fs',i),('fo',i))
    for i in range(32):add(256,('common',0) if i==0 else ('cs',i),('cl',i))
    for i in range(64):add(257,('common',0),('cr',i));add(258,('cf',i),('cfo',i%8))
    for i in range(32):add(259,('other',i),('othero',i))
    return triples
def model():
    from collections import defaultdict,Counter
    ts=fixture(); assert len(ts)==33120
    groups=defaultdict(list)
    for s,p,o in ts:groups[p].append((s,o))
    assert len(groups)==260
    counts={p:len(a) for p,a in groups.items()}
    selected=sorted(sorted(counts,key=lambda p:(-counts[p],p))[:256])
    assert selected==list(range(256))
    def join(p,q):
        b=defaultdict(list)
        for s,o in groups[q]:b[s].append(o)
        return [(l,r) for s,l in groups[p] for r in b[s]]
    result=[join(0,1),join(2,3),join(256,257),join(256,5),
            [(s,o) for s,o in groups[4] if s==('fh',0)],
            [(s,o) for s,o in groups[258] if s==('cf',0)],
            list(set(groups[2])&set(groups[3])),[]]
    assert tuple(map(len,result))==ROWS and all(len(set(v))==len(v) for v in result)
    ends={}
    for p in range(260):
        a,b=map(Counter,zip(*groups[p]))
        ends[p]=(len(a),max(a.values()),len(b),max(b.values()))
    assert ends[0]==ends[1]==(65,3072,3136,1)
    assert ends[2]==ends[3]==(1024,1,1024,1)
    assert ends[4]==(512,1,8,64) and ends[258]==(64,1,8,8)
    return {'rows':list(ROWS),'selected':selected,'omitted':[256,257,258,259],
            'fixture_rows':len(ts),'predicate_counts':counts,'endpoints':ends}
def gamma(raw,bits,n,total):
    assert len(raw)==(bits+7)//8 and bits>0 and n>0
    if bits%8:assert not (raw[-1]&((1<<(8-bits%8))-1))
    pos=0
    def bit():
        nonlocal pos
        assert pos<bits
        b=raw[pos//8]>>(7-pos%8)&1;pos+=1;return b
    values=[]
    for _ in range(n):
        z=0
        while not bit():z+=1;assert z<38
        v=1
        for _ in range(z):v=(v<<1)|bit()
        values.append(v)
    assert pos==bits and sum(values)==total and 0<total<=175_000_000_000
    return values
def quantile(v,p): return sorted(v)[(len(v)*p+99)//100-1]
def metrics(v):
    s=sum(v);n=len(v)
    return dict(n=n,sum_ns=s,qps=n*1e9/s,p50=quantile(v,50),p95=quantile(v,95),p99=quantile(v,99))
def parse(raw,group,mode):
    assert 0<=group<8 and mode in ('off','on') and len(raw)<=CAP
    lines=raw.decode('ascii').splitlines()
    assert len(lines)==10+3*len(CLASSES[group%4])
    api='budget' if mode=='on' else 'full' if group<4 else 'default'
    for c,line in enumerate(lines[:8]):
        ix=c==0 and api!='default' or c in (2,3) and api=='full'
        strategy=8 if c in (4,5) else 0 if c==7 else 4 if ix else 6
        f=int(c==4 and api!='default' or c==5 and api=='full')
        pair=int(c in (0,1) and api!='default' or c in (2,3) and api=='full')
        expect=[c,strategy,strategy,0 if c==7 else 1,ROWS[c],f,pair,ROWS[c] if pair else 0]
        assert line.split()==['BQ_PREFLIGHT']+list(map(str,expect))
    assert lines[8].split()==['BQ_START',str(group),mode,api,'33120']
    assert lines[-1]=='BQ_END LIVE_STORE'
    out={}; sums={'API':0,'WALL':0,'DIRECT':0}
    for i,(c,n) in enumerate(CLASSES[group%4]):
        label,sc,sn,sd=lines[9+3*i].split()
        assert (label,sc,sn)==('BQ_CLASS',str(c),str(n))
        direct=int(sd);assert str(direct)==sd and 0<direct<=175_000_000_000
        sums['DIRECT']+=direct
        series={}
        for k,kind in enumerate(('API','WALL')):
            prefix,sc,sk,sn,ss,sb,encoded=lines[10+3*i+k].split()
            assert (prefix,sc,sk,sn)==('BQ_TIME',str(c),kind,str(n))
            total,bits=int(ss),int(sb)
            assert str(total)==ss and str(bits)==sb and len(encoded)<=491520
            decoded=base64.b64decode(encoded,validate=True)
            assert base64.b64encode(decoded).decode()==encoded
            series[kind]=gamma(decoded,bits,n,total);sums[kind]+=total
        assert all(a<=w for a,w in zip(series['API'],series['WALL']))
        assert sum(series['WALL'])<=direct
        out[c]={k:metrics(v) for k,v in series.items()}
        out[c]['DIRECT']={'n':n,'sum_ns':direct,'qps':n*1e9/direct}
    assert 0<sums['API']<=sums['WALL']<=sums['DIRECT']<=175_000_000_000
    return out
def compare(arms,group):
    assert len(arms)==4 and [x['mode'] for x in arms]==['off','on','on','off']
    # Actual external stopped-child RSS/HWM and separate aggregate metrics supplied by reviewed controller.
    assert all(set(a['metrics'])=={c for c,n in CLASSES[group%4]} for a in arms)
    adequate=all(a['metrics'][c][k]['sum_ns']>=100_000_000 for a in arms for c,n in CLASSES[group%4] for k in ('API','WALL','DIRECT'))
    if not adequate:return {'status':'HOLD_INSUFFICIENT','ratios':None}
    pairs=[];adverse=False;targets=True
    for baseline,candidate in ((arms[0],arms[1]),(arms[3],arms[2])):
        res={}
        for c,n in CLASSES[group%4]:
            res[c]={}
            for k in ('API','WALL','DIRECT'):
                o,s=baseline['metrics'][c][k],candidate['metrics'][c][k]
                q=o['sum_ns']/s['sum_ns'];r={z:s[z]/o[z] for z in ('p50','p95','p99')} if k!='DIRECT' else {}
                target=group>=4 and c in (0,4)
                adverse|=(o['sum_ns']*100<s['sum_ns']*95 or any(s[z]*100>o[z]*105 for z in r))
                if target:targets&=(o['sum_ns']*100>=s['sum_ns']*110 and (k=='DIRECT' or s['p95']*100<=o['p95']*90))
                res[c][k]={'qps_ratio':q,**r}
        rss={}
        for k in ('rss','hwm'):
            o,s=baseline[k],candidate[k]
            assert isinstance(o,int) and isinstance(s,int) and o>0 and s>0
            adverse|=s*100>o*105;rss[k]=s/o
        pairs.append({'classes':res,'child_memory_ratios':rss})
    return {'status':'HOLD_ADVERSE' if adverse else 'HOLD_TARGET' if not targets else 'REVIEW_ONLY','pairs':pairs}
def selftest():
    m=model();assert m['fixture_rows']==33120
    # 175e9 ns / 65536 < 2^22. At this maximal N the concavity
    # bound is monotone; sum across all classes cannot exceed 45N gamma bits.
    assert 175_000_000_000 < 65536*(1<<22)
    assert 2*((45*65536+7)//8+2)//3*4+8192+32<CAP
    assert gamma(bytes([0b10100110]),7,3,6)==[1,2,3]
    for bad in ((bytes([0b10100111]),7,3,6),(bytes([0b10100110]),8,3,7),(bytes([0b10100110]),8,4,6)):
        try:gamma(*bad)
        except AssertionError:pass
        else:raise AssertionError('invalid gamma accepted')
    # Full fixed-count receiver path (synthetic only; no native timings).
    n=65536
    pre=[
      'BQ_PREFLIGHT 0 6 6 1 64 0 0 0','BQ_PREFLIGHT 1 6 6 1 1024 0 0 0',
      'BQ_PREFLIGHT 2 6 6 1 64 0 0 0','BQ_PREFLIGHT 3 6 6 1 96 0 0 0',
      'BQ_PREFLIGHT 4 8 8 1 1 0 0 0','BQ_PREFLIGHT 5 8 8 1 1 0 0 0',
      'BQ_PREFLIGHT 6 6 6 1 0 0 0 0','BQ_PREFLIGHT 7 0 0 0 0 0 0 0']
    # Gamma(1) is 1; all 65536 durations exactly 1ns, deliberately too short.
    b64=base64.b64encode(b'\xff'*(n//8)).decode()
    lines=pre+['BQ_START 7 off default 33120','BQ_CLASS 7 65536 65537',
               'BQ_TIME 7 API 65536 65536 65536 '+b64,
               'BQ_TIME 7 WALL 65536 65536 65536 '+b64,'BQ_END LIVE_STORE']
    raw=lambda ll: ('\n'.join(ll)+'\n').encode()
    good=parse(raw(lines),7,'off')
    assert good[7]['DIRECT']==dict(n=n,sum_ns=65537,qps=n*1e9/65537)
    assert good[7]['API']['p99']==1 and good[7]['WALL']['sum_ns']==65536
    for replacement in ('BQ_CLASS 7 65536 65535','BQ_CLASS 7 65535 65537',
                        'BQ_CLASS 7 65536 -1','BQ_CLASS 7 65536 175000000001',
                        'BQ_CLASS 7 65536 065537'):
        bad=list(lines);bad[9]=replacement
        try:parse(raw(bad),7,'off')
        except AssertionError:pass
        else:raise AssertionError('invalid direct class receipt accepted')
    short=[dict(mode=o,metrics=good,rss=1,hwm=1) for o in ('off','on','on','off')]
    assert compare(short,7)=={'status':'HOLD_INSUFFICIENT','ratios':None}
    print('BQ_PURE_EXACT',json.dumps(m,sort_keys=True))
if __name__=='__main__':selftest()
