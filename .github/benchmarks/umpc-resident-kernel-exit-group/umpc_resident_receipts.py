"""Independent fixed UMPC lexical/work/receipt model. Never invokes native ELF."""
import base64,collections,hashlib,json,math,sys
CAP=1048576
LIMIT=175_000_000_000
# scene index, stats mode (Full=0 Budget=1 Default=2 Partial=3), exact sample count
GROUPS=(((0,0,4096),(1,0,4096),(0,1,4096),(1,1,4096)),
 ((7,0,4096),(6,0,2048),(3,0,2048),(7,1,4096),(6,1,2048),(3,1,2048)),
 ((2,0,1024),(4,0,2048),(8,0,2048),(2,1,1024),(4,1,2048),(8,1,2048)),
 ((5,0,65536),),((5,1,65536),),((0,2,4096),(3,3,4096)))
def distribution(mode,peak,start,n):return {mode:peak,**{i:1 for i in range(start,start+n)}}
def scenes():
    dense={i:1 for i in range(10,3343)}
    return [(distribution(0,4097,100,777),distribution(1,3073,100,777),True,True),
      (distribution(0,2501,100,800),distribution(1,1601,100,800),True,True),
      (distribution(0,2501,100,64),distribution(0,2,100,2200),True,False),
      (distribution(0,4600,100,2200),distribution(1,3900,100,2200),True,False),
      (distribution(0,3600,100,512),{**distribution(1,3500,100,512),0:1},True,False),
      ({100:1,101:1},distribution(1,3000,100,1000),True,False),
      (dense,dense,False,False),
      (distribution(0,4097,100,101),distribution(1,3001,500,101),True,True),
      ({0:3000,2:3000,500:1},{1:3000,2:1,500:1},True,False)]
def iri(c,x):return f'<urn:umpc:{c}:{x}>'
def model():
    rows=set();pairs={};counts={}
    for c,(a,b,_,_) in enumerate(scenes()):
        for side,d in enumerate((a,b)):
            p=iri(c,f'predicate:{side}');counts[c,side]=sum(d.values())
            for k,n in d.items():
                h=iri(c,f'key:{k}')
                for i in range(n):
                    l=iri(c,f'leaf:{side}:{k}:{i}')
                    rows.add((l,p,h) if (c%4>>side)&1 else (h,p,l))
        v=sorted((iri(c,f'leaf:0:{k}:{i}'),iri(c,f'leaf:1:{k}:{j}')) for k,n in a.items() if k in b for i in range(n) for j in range(b[k]))
        assert len(v)==len(set(v));pairs[c]=v
    assert len(rows)==67189
    for i in range(8):rows.add((iri(9,f'subject:{i}'),iri(9,f'predicate:{i}'),iri(9,f'object:{i}')));counts[9,i]=1
    assert len(rows)==67197 and len(counts)==26
    rank=sorted(counts,key=lambda k:(-counts[k],k))
    assert set(rank[:18])=={(c,s) for c in range(9) for s in (0,1)} and rank[0]==(3,0) and counts[3,0]==6800
    assert [len(pairs[c]) for c in range(9)]==[777,800,5066,2200,4112,2,3333,0,3001]
    return {'fixture_rows':len(rows),'predicates':len(counts),'counts':{f'{c}:{s}':v for (c,s),v in counts.items()},'rows':[len(pairs[c]) for c in range(9)],
        'group_samples':[sum(n for _,_,n in g) for g in GROUPS],
        'pair_hashes':{c:hashlib.sha256(json.dumps(v,ensure_ascii=True,separators=(',',':')).encode()).hexdigest() for c,v in pairs.items()}}
ROWS=(777,800,5066,2200,4112,2,3333,0,3001)
def gamma(raw,bits,n,total):
    assert len(raw)==(bits+7)//8 and bits>0 and n>0
    if bits%8:assert not raw[-1]&((1<<(8-bits%8))-1)
    pos=0
    def bit():
        nonlocal pos
        assert pos<bits
        b=raw[pos//8]>>(7-pos%8)&1;pos+=1;return b
    result=[]
    for _ in range(n):
        z=0
        while not bit():z+=1;assert z<38
        v=1
        for _ in range(z):v=(v<<1)|bit()
        result.append(v)
    assert pos==bits and sum(result)==total and 0<total<=LIMIT
    return result
def integer(v):
    assert v.isascii() and v.isdecimal() and len(v)<=20 and (v=='0' or not v.startswith('0'))
    return int(v)
def metrics(v):
    t=sum(v);n=len(v);o=sorted(v)
    return {'n':n,'sum_ns':t,'qps':n*1e9/t,**{f'p{p}':o[(n*p+99)//100-1] for p in (50,95,99)}}
def pf(c,api,mode,record):
    a,b,idx,cert=scenes()[c];l,r=sum(a.values()),sum(b.values());analyzed=api in (0,1)
    change=mode=='on' and analyzed and cert
    ix=idx if analyzed else max(l,r)//min(l,r)>=16
    strategy=4 if ix and not change else 6
    s,t,w,rows,has_pair,estimate,po,pr,mo,mr,stream,buffer=record
    assert (s,t,w,rows,has_pair)==(strategy,strategy,1,ROWS[c],int(analyzed)) and (has_pair or estimate==0)
    assert all(x>=0 for x in (po,pr,mo,mr,stream,buffer))
    if analyzed and cert:
        if strategy==4:
            seed,other=(a,b) if l<r or l==r and c%2==0 else (b,a)
            assert po==1+sum(n for k,n in seed.items() if k in other) and pr==sum(seed.values())+rows and mo==mr==stream==buffer==0
        else:assert po==pr==0 and mo==2 and mr<=l+r and stream==0 and buffer<=4096
    return {'strategy':s,'actual':t,'workers':w,'rows':rows,'estimated_join_present':has_pair,'estimated_join_rows':estimate,'work':[po,pr,mo,mr,stream,buffer]}
def parse(raw,group,mode):
    assert 0<=group<6 and mode in ('off','on') and 0<len(raw)<=CAP and raw.endswith(b'\n') and b'\r' not in raw
    lines=raw.decode('ascii').split('\n')[:-1];classes=GROUPS[group];k=len(classes)
    assert len(lines)==2+4*k
    pre={}
    for i,(c,api,n) in enumerate(classes):
        line=lines[i].split(' ');assert len(line)==16 and line[:4]==['UMPC_PREFLIGHT',str(i),str(c),str(api)]
        pre[i]=pf(c,api,mode,[integer(v) for v in line[4:]])
    assert lines[k]==f'UMPC_START {group} {mode} 67197 26' and lines[-1]=='UMPC_END LIVE_STORES'
    out={};sums={x:0 for x in ('API','WALL','DIRECT')}
    payload_bytes=0
    for i,(c,api,n) in enumerate(classes):
        prefix,index,nn,dr=lines[k+1+3*i].split(' ');assert (prefix,index,nn)==('UMPC_CLASS',str(i),str(n));direct=integer(dr);assert 0<direct<=LIMIT
        values={}
        for j,kind in enumerate(('API','WALL')):
            prefix,index,q,nn,ss,bb,encoded=lines[k+2+3*i+j].split(' ')
            assert (prefix,index,q,nn)==('UMPC_TIME',str(i),kind,str(n))
            total,bits=integer(ss),integer(bb);assert len(encoded)<=491520;payload_bytes+=len(encoded)
            decoded=base64.b64decode(encoded,validate=True);assert base64.b64encode(decoded).decode()==encoded
            values[kind]=gamma(decoded,bits,n,total);sums[kind]+=total
        assert all(a<=w for a,w in zip(values['API'],values['WALL'])) and sum(values['WALL'])<=direct
        sums['DIRECT']+=direct
        out[i]={x:metrics(v) for x,v in values.items()}
        out[i]['DIRECT']={'n':n,'sum_ns':direct,'qps':n*1e9/direct}
    assert 0<sums['API']<=sums['WALL']<=sums['DIRECT']<=LIMIT
    assert len(raw)-payload_bytes<=8192 and len(raw)+len(b'B1_WORKLOAD_READY_V1\n')<=CAP
    return {'preflight':pre,'metrics':out}
def compare(arms,group):
    assert [v['mode'] for v in arms]==['off','on','on','off']
    classes=GROUPS[group];indices=set(range(len(classes)))
    assert all(set(v['metrics'])==set(v['preflight'])==indices for v in arms)
    for i in indices:
        # Same immutable fixture/stats mode; estimate may not be actual join count.
        assert len({(a['preflight'][i]['estimated_join_present'],a['preflight'][i]['estimated_join_rows']) for a in arms})==1
        c,api,n=classes[i]
        if not (api in (0,1) and scenes()[c][3]):
            assert all(a['preflight'][i]==arms[0]['preflight'][i] for a in arms),'unchanged physical control receipts'
        else:
            assert arms[0]['preflight'][i]==arms[3]['preflight'][i] and arms[1]['preflight'][i]==arms[2]['preflight'][i], 'same-mode native work'
    if not all(a['metrics'][i][k]['sum_ns']>=100_000_000 for a in arms for i in indices for k in ('API','WALL','DIRECT')):
        return {'status':'HOLD_INSUFFICIENT','ratios':None}
    pairs=[];adverse=False;targets=True
    for old,new in ((arms[0],arms[1]),(arms[3],arms[2])):
        result={}
        for i in indices:
            result[i]={}
            for k in ('API','WALL','DIRECT'):
                o,s=old['metrics'][i][k],new['metrics'][i][k];q=o['sum_ns']/s['sum_ns'];tail={z:s[z]/o[z] for z in ('p50','p95','p99')} if k!='DIRECT' else {}
                adverse|=o['sum_ns']*100<s['sum_ns']*95 or any(s[z]*100>o[z]*105 for z in tail)
                if group==0:targets&=o['sum_ns']*100>=s['sum_ns']*110 and (k=='DIRECT' or s['p95']*100<=o['p95']*90)
                result[i][k]={'qps_ratio':q,**tail}
        rss={}
        for k in ('rss','hwm'):
            o,s=old[k],new[k];assert type(o)==type(s)==int and o>0 and s>0
            adverse|=s*100>o*105;rss[k]=s/o
        pairs.append({'classes':result,'child_memory_ratios':rss})
    return {'status':'HOLD_ADVERSE' if adverse else 'HOLD_TARGET' if not targets else 'REVIEW_ONLY','pairs':pairs}
def selftest():
    result=model()
    # For N <= 65536 and total duration <= LIMIT, Jensen bound:
    # total bits <= N * (1+2log2(LIMIT/N)), increasing over this range.
    # Maximum strictly below 45*65536; per-stream multiframe base64 padding
    # adds at most 4 bytes per frame beyond global ceil, reserved in framing.
    assert LIMIT<65536*(1<<22) and 2*491520+8192+64<CAP
    assert max(sum(n for _,_,n in g) for g in GROUPS)==65536
    assert gamma(bytes([0b10100110]),7,3,6)==[1,2,3]
    # Exact synthetic short control, not a native timing.
    n=65536
    b64=base64.b64encode(b'\xff'*(n//8)).decode()
    lines=['UMPC_PREFLIGHT 0 5 0 4 4 1 2 1 2 3 4 0 0 0 0','UMPC_START 3 off 67197 26',f'UMPC_CLASS 0 {n} {n+1}',f'UMPC_TIME 0 API {n} {n} {n} {b64}',f'UMPC_TIME 0 WALL {n} {n} {n} {b64}','UMPC_END LIVE_STORES']
    raw=lambda l:('\n'.join(l)+'\n').encode()
    good=parse(raw(lines),3,'off')
    assert good['metrics'][0]['API']['p99']==1
    for x in ('UMPC_CLASS 0 65536 65535','UMPC_CLASS 0 65535 65537','UMPC_CLASS 0 65536 -1','UMPC_CLASS 0 65536 175000000001','UMPC_CLASS 0 65536 065537'):
        bad=list(lines);bad[2]=x
        try:parse(raw(bad),3,'off')
        except AssertionError:pass
        else:raise AssertionError('invalid nested clock accepted')
    arms=[dict(mode=o,**good,rss=1,hwm=1) for o in ('off','on','on','off')]
    assert compare(arms,3)=={'status':'HOLD_INSUFFICIENT','ratios':None}
    # Exercise all six frozen groups and both modes using explicitly synthetic
    # 1ns gamma sequences. Exact native full route not assumed by this model.
    for gi,g in enumerate(GROUPS):
        for variant in ('off','on'):
            prefix=[];timings=[]
            for i,(c,api,n) in enumerate(g):
                a,b,ix,cert=scenes()[c];l,r=sum(a.values()),sum(b.values());an=api in (0,1)
                ix=ix if an else max(l,r)//min(l,r)>=16
                strategy=4 if ix and not (variant=='on' and an and cert) else 6
                wk=[0]*6
                if an and cert:
                    if strategy==4:
                        seed,other=(a,b) if l<r or l==r and c%2==0 else (b,a)
                        wk=[1+sum(v for k,v in seed.items() if k in other),sum(seed.values())+ROWS[c],0,0,0,0]
                    else:wk=[0,0,2,l+r,0,2 if ROWS[c] else 0]
                pfrow=[strategy,strategy,1,ROWS[c],int(an),ROWS[c] if an else 0,*wk]
                prefix.append(f'UMPC_PREFLIGHT {i} {c} {api} '+' '.join(map(str,pfrow)))
                code=base64.b64encode(b'\xff'*(n//8)).decode()
                timings += [f'UMPC_CLASS {i} {n} {n+1}',f'UMPC_TIME {i} API {n} {n} {n} {code}',f'UMPC_TIME {i} WALL {n} {n} {n} {code}']
            ll=prefix+[f'UMPC_START {gi} {variant} 67197 26']+timings+['UMPC_END LIVE_STORES']
            record=parse(raw(ll),gi,variant)
            assert len(record['metrics'])==len(g)
            for bad in (ll[:-1],ll+['surprise'],[ll[0].replace('UMPC_PREFLIGHT','OTHER')]+ll[1:]):
                try:parse(raw(bad),gi,variant)
                except AssertionError:pass
                else:raise AssertionError('bad group framing accepted')
    # Pure comparator assertions with fabricated bounded metrics, not timing.
    # The raw parser itself separately requires exact gamma and direct clock.
    import copy
    adequate=[copy.deepcopy(a) for a in arms]
    for a in adequate:
        for k in ('API','WALL','DIRECT'):
            a['metrics'][0][k]['sum_ns']=100_000_000
    assert compare(adequate,3)['status']=='REVIEW_ONLY'
    adverse=copy.deepcopy(adequate);adverse[1]['metrics'][0]['API']['p99']=2
    assert compare(adverse,3)['status']=='HOLD_ADVERSE'
    # Pure impossible API elapsed vs wall elapsed (full 65536 samples).
    n=65536
    two=base64.b64encode(bytes([0b01001001,0b00100100,0b10010010])*(n//8)).decode()
    # Gamma(2)=010; count*n exact.
    assert gamma(base64.b64decode(two),3*n,n,2*n)==[2]*n
    bad=list(lines);bad[3]=f'UMPC_TIME 0 API {n} {2*n} {3*n} {two}'
    bad[2]=f'UMPC_CLASS 0 {n} {2*n}'
    try:parse(raw(bad),3,'off')
    except AssertionError:pass
    else:raise AssertionError('impossible sampled API > wall')
    print('UMPC_PURE_EXACT',json.dumps(result,sort_keys=True))
if __name__=='__main__':selftest()
