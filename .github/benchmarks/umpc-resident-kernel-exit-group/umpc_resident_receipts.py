"""Independent fixed UMPC lexical/work/receipt model. Never invokes native ELF."""
import base64,collections,hashlib,json,math,sys
CAP=1048576
LIMIT=175_000_000_000
# scene index, stats mode (Full=0 Budget=1 Default=2 Partial=3), exact sample count
GROUPS=tuple(tuple((c,api,n) for c,n in ((5,114688),(0,1024),(1,1024),(2,1024),(3,1024),(4,1024),(6,1024),(7,4096),(8,1024))) for api in (0,1))+(((0,2,4096),(3,3,4096)),((5,0,114688),),((5,1,114688),))
OPERATION=('SELECT','SELECT','SELECT','EXPLAIN','EXPLAIN')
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
def decode24(raw,n,total):
    assert len(raw)==3*n and n>0
    values=[int.from_bytes(raw[i:i+3],'big') for i in range(0,len(raw),3)]
    assert all(0<x<=0xffffff for x in values) and sum(values)==total and 0<total<=LIMIT
    return values
def integer(v):
    assert v.isascii() and v.isdecimal() and len(v)<=20 and (v=='0' or not v.startswith('0'))
    result=int(v);assert result<=0xffffffffffffffff
    return result
def metrics(v):
    t=sum(v);n=len(v);o=sorted(v)
    return {'n':n,'sum_ns':t,'qps':n*1e9/t,**{f'p{p}':o[(n*p+99)//100-1] for p in (50,95,99)}}
PRIOR_PROFILE={(0, 0): (6, 6, 1, 777, 1, 777, 0, 0, 2, 5652, 0, 2), (0, 1): (6, 6, 1, 777, 1, 777, 0, 0, 2, 5652, 0, 2), (0, 2): (6, 6, 1, 777, 0, 0, 0, 0, 2, 5652, 0, 2), (1, 0): (6, 6, 1, 800, 1, 800, 0, 0, 2, 4102, 0, 2), (1, 1): (6, 6, 1, 800, 1, 800, 0, 0, 2, 4102, 0, 2), (2, 0): (4, 4, 1, 5066, 1, 5066, 67, 7268, 0, 0, 0, 0), (2, 1): (4, 4, 1, 5066, 1, 5066, 67, 7268, 0, 0, 0, 0), (3, 0): (4, 4, 1, 2200, 1, 2200, 2201, 8300, 0, 0, 0, 0), (3, 1): (4, 4, 1, 2200, 1, 2200, 2201, 8300, 0, 0, 0, 0), (3, 3): (6, 6, 1, 2200, 0, 0, 0, 0, 2, 9001, 0, 2), (4, 0): (4, 4, 1, 4112, 1, 4112, 514, 8125, 0, 0, 0, 0), (4, 1): (4, 4, 1, 4112, 1, 4112, 514, 8125, 0, 0, 0, 0), (5, 0): (4, 4, 1, 2, 1, 2, 3, 4, 0, 0, 0, 0), (5, 1): (4, 4, 1, 2, 1, 2, 3, 4, 0, 0, 0, 0), (6, 0): (6, 6, 1, 3333, 1, 3333, 0, 0, 2, 6666, 0, 2), (6, 1): (6, 6, 1, 3333, 1, 3333, 0, 0, 2, 6666, 0, 2), (7, 0): (6, 6, 1, 0, 1, 101, 0, 0, 2, 4199, 0, 0), (7, 1): (6, 6, 1, 0, 1, 101, 0, 0, 2, 4199, 0, 0), (8, 0): (4, 4, 1, 3001, 1, 3001, 3, 6003, 0, 0, 0, 0), (8, 1): (4, 4, 1, 3001, 1, 3001, 3, 6003, 0, 0, 0, 0)}
def pf(c,api,mode,record):
    assert tuple(record)==PRIOR_PROFILE[(c,api)],"exact previous actual UMPC ON native profile"
    s,t,w,rows,has_pair,estimate,po,pr,mo,mr,stream,buffer=record
    return {'strategy':s,'actual':t,'workers':w,'rows':rows,'estimated_join_present':has_pair,'estimated_join_rows':estimate,'work':[po,pr,mo,mr,stream,buffer]}
def plan_record(c,api,record,pre):
    assert len(record)==17
    a,b,_,_=scenes()[c]
    ds=(a,b);order=(c%2,1-c%2);analyzed=api in (0,1)
    totals=[sum(ds[side].values()) for side in order]
    first,ef,es=record[:3];seed=0 if totals[0]<=totals[1] else 1
    assert (ef,es)==((seed,1-seed) if analyzed else (2,2))
    assert first==(seed if analyzed and pre['strategy']==4 else 2) # mapped groups use merge for no/partial
    for i,side in enumerate(order):
        expected=ds[side];n,so,os,sd,sp,od,op=record[3+7*i:10+7*i]
        assert n==sum(expected.values())
        chunks=(n+1023)//1024;reverse_scan=pre['strategy']==6 and bool((c%4>>side)&1)
        assert (so,os)==((0,chunks) if reverse_scan else (chunks,0))
        have=analyzed or (api==3 and c==3 and side==0)
        reverse=(c%4>>side)&1
        d,pk=len(expected),max(expected.values())
        want=(n,1,d,pk) if reverse else (d,pk,n,1)
        assert (sd,sp,od,op)==(want if have else (0,0,0,0))
    return record
def parse(raw,group,mode):
    assert 0<=group<len(GROUPS) and mode in ('off','on') and 0<len(raw)<=CAP and raw.endswith(b'\n') and b'\r' not in raw
    lines=raw.decode('ascii').split('\n')[:-1];classes=GROUPS[group];k=len(classes)
    assert len(lines)==3+5*k
    pre={}
    for i,(c,api,n) in enumerate(classes):
        line=lines[2*i].split(' ');assert len(line)==16 and line[:4]==['UMPC_BYPASS_PREFLIGHT',str(i),str(c),str(api)]
        pre[i]=pf(c,api,mode,[integer(v) for v in line[4:]])
        line=lines[2*i+1].split(' ');assert len(line)==19 and line[:2]==['UMPC_BYPASS_PLAN',str(i)]
        pre[i]['plan']=plan_record(c,api,[integer(x) for x in line[2:]],pre[i])
    assert lines[2*k]==f'UMPC_BYPASS_START {group} {mode} 67197 26' and lines[-1]=='UMPC_BYPASS_END LIVE_STORES'
    out={};sums={x:0 for x in ('API','WALL','DIRECT')}
    payload_bytes=0
    for i,(c,api,n) in enumerate(classes):
        prefix,index,nn,dr=lines[2*k+1+3*i].split(' ');assert (prefix,index,nn)==('UMPC_BYPASS_CLASS',str(i),str(n));direct=integer(dr);assert 0<direct<=LIMIT
        values={}
        for j,kind in enumerate(('API','WALL')):
            prefix,index,q,nn,ss,encoded=lines[2*k+2+3*i+j].split(' ')
            assert (prefix,index,q,nn)==('UMPC_BYPASS_TIME',str(i),kind,str(n))
            total=integer(ss);assert len(encoded)==4*n<=458752;payload_bytes+=len(encoded)
            decoded=base64.b64decode(encoded,validate=True);assert base64.b64encode(decoded).decode()==encoded
            values[kind]=decode24(decoded,n,total);sums[kind]+=total
        assert all(a<=w for a,w in zip(values['API'],values['WALL'])) and sum(values['WALL'])<=direct
        sums['DIRECT']+=direct
        out[i]={x:metrics(v) for x,v in values.items()}
        out[i]['DIRECT']={'n':n,'sum_ns':direct,'qps':n*1e9/direct}
    tag,whole=lines[-2].split(' ');assert tag=='UMPC_BYPASS_WHOLE';whole=integer(whole)
    assert 0<sums['API']<=sums['WALL']<=sums['DIRECT']<=whole<=LIMIT
    assert len(raw)-payload_bytes<=8192 and len(raw)+len(b'B1_WORKLOAD_READY_V1\n')<=CAP
    return {'preflight':pre,'metrics':out,'operation':OPERATION[group],'whole_wall_ns':whole}
def compare(arms,group):
    assert [v['mode'] for v in arms]==['off','on','on','off']
    classes=GROUPS[group];indices=set(range(len(classes)))
    assert all(set(v['metrics'])==set(v['preflight'])==indices and v['operation']==OPERATION[group] for v in arms)
    for i in indices:
        assert all(a['preflight'][i]==arms[0]['preflight'][i] for a in arms),'identical original-UMPC ON physical and plan evidence'
    assert all(type(a['whole_wall_ns'])==int and sum(a['metrics'][i]['DIRECT']['sum_ns'] for i in indices)<=a['whole_wall_ns']<=LIMIT for a in arms),'whole native wall contains direct class clocks'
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
                if group in (0,1,3,4) and i==0:targets&=o['sum_ns']*100>=s['sum_ns']*110 and (k=='DIRECT' or s['p95']*100<=o['p95']*90)
                result[i][k]={'qps_ratio':q,**tail}
        whole_ratio=new['whole_wall_ns']/old['whole_wall_ns']
        adverse|=new['whole_wall_ns']*100>old['whole_wall_ns']*105
        rss={}
        for k in ('rss','hwm'):
            o,s=old[k],new[k];assert type(o)==type(s)==int and o>0 and s>0
            adverse|=s*100>o*105;rss[k]=s/o
        pairs.append({'classes':result,'child_memory_ratios':rss,'whole_wall_ratio':whole_ratio})
    return {'status':'HOLD_ADVERSE' if adverse else 'HOLD_TARGET' if not targets else 'REVIEW_ONLY','operation':OPERATION[group],'pairs':pairs}
def selftest():
    result=model()
    assert max(sum(n for _,_,n in g) for g in GROUPS)==125952
    assert 8*125952+8192+64<CAP
    assert decode24(b'\x00\x00\x01\xff\xff\xff',2,0x1000000)==[1,0xffffff]
    def fake(gi,variant,duration=1000):
        pre=[];timings=[]
        for i,(c,api,n) in enumerate(GROUPS[gi]):
            a,b,ix,cert=scenes()[c];l,r=sum(a.values()),sum(b.values());an=api in (0,1)
            ix=ix if an else max(l,r)//min(l,r)>=16
            strategy=4 if ix and not (an and cert) else 6
            pre.append(f'UMPC_BYPASS_PREFLIGHT {i} {c} {api} '+' '.join(map(str,PRIOR_PROFILE[c,api])))
            order=(c%2,1-c%2);ds=(a,b);seed=0 if sum(ds[order[0]].values())<=sum(ds[order[1]].values()) else 1
            plan=[seed if an and strategy==4 else 2,seed if an else 2,1-seed if an else 2]
            for side in order:
                d=ds[side];rows=sum(d.values());have=an or (api==3 and c==3 and side==0)
                want=(rows,1,len(d),max(d.values())) if (c%4>>side)&1 else (len(d),max(d.values()),rows,1)
                chunks=(rows+1023)//1024;reverse_scan=strategy==6 and bool((c%4>>side)&1)
                plan.extend([rows,0 if reverse_scan else chunks,chunks if reverse_scan else 0,*(want if have else (0,0,0,0))])
            pre.append(f'UMPC_BYPASS_PLAN {i} '+' '.join(map(str,plan)))
            total=duration*n;encoded=base64.b64encode(duration.to_bytes(3,'big')*n).decode()
            timings.extend([f'UMPC_BYPASS_CLASS {i} {n} {total+1}',f'UMPC_BYPASS_TIME {i} API {n} {total} {encoded}',f'UMPC_BYPASS_TIME {i} WALL {n} {total} {encoded}'])
        return ('\n'.join(pre+[f'UMPC_BYPASS_START {gi} {variant} 67197 26']+timings+[f'UMPC_BYPASS_WHOLE {sum(duration*n+1 for _,_,n in GROUPS[gi])+1}','UMPC_BYPASS_END LIVE_STORES'])+'\n').encode()
    accepted=rejected=0
    for gi in range(len(GROUPS)):
        for variant in ('off','on'):
            raw=fake(gi,variant);p=parse(raw,gi,variant);accepted+=1
            for bad in (raw[:-1],raw+b'extra\n',raw.replace(b'UMPC_BYPASS_PLAN',b'OTHER',1),raw.replace(b'UMPC_BYPASS_CLASS 0',b'UMPC_BYPASS_CLASS 1',1)):
                try:parse(bad,gi,variant)
                except AssertionError:rejected+=1
                else:raise AssertionError('invalid receipt accepted')
        arms=[dict(mode=o,**parse(fake(gi,o),gi,o),rss=100,hwm=100) for o in ('off','on','on','off')]
        status=compare(arms,gi)['status'];assert status in ('HOLD_INSUFFICIENT','HOLD_TARGET')
    # Exact short / overflow and targeted gate mechanics are synthetic only.
    n=114688;raw=fake(3,'off',1);good=parse(raw,3,'off')
    assert compare([dict(mode=m,**good,rss=1,hwm=1) for m in ('off','on','on','off')],3)=={'status':'HOLD_INSUFFICIENT','ratios':None}
    for bad in (b'\x00\x00\x00',b'\x00\x00',b'\x01\x00\x00'):
        try:decode24(bad,1,1)
        except AssertionError:rejected+=1
        else:raise AssertionError('invalid raw duration accepted')
    # Adequate synthetic comparator control, explicitly not performance.
    import copy
    good=parse(fake(0,'off',100000),0,'off')
    arms=[dict(mode=m,**copy.deepcopy(good),rss=100,hwm=100) for m in ('off','on','on','off')]
    assert compare(arms,0)['status']=='HOLD_TARGET'
    for arm in arms[1:3]:
        for metric in arm['metrics'][0].values():
            metric['sum_ns']=metric['sum_ns']*4//5
            metric['qps']=metric['n']*1e9/metric['sum_ns']
            for k in ('p50','p95','p99'):
                if k in metric:metric[k]=metric[k]*4//5
    assert compare(arms,0)['status']=='REVIEW_ONLY'
    for field in ('p50','p95','p99'):
        bad=copy.deepcopy(arms);bad[1]['metrics'][1]['API'][field]=106000
        assert compare(bad,0)['status']=='HOLD_ADVERSE';rejected+=1
    bad=copy.deepcopy(arms);bad[2]['rss']=106
    assert compare(bad,0)['status']=='HOLD_ADVERSE';rejected+=1
    bad=copy.deepcopy(arms);bad[1]['metrics'][0]['API']['sum_ns']=99_999_999
    assert compare(bad,0)=={'status':'HOLD_INSUFFICIENT','ratios':None};rejected+=1
    raw=fake(3,'off',1000);lines=raw.decode().splitlines()
    for bad_kind in ('zero_work','huge_estimate','zero_chunks','whole_before_direct','huge_whole'):
        bad=lines.copy()
        if bad_kind=='zero_work':
            vals=bad[0].split();vals[-6:]=['0']*6;bad[0]=' '.join(vals)
        elif bad_kind=='huge_estimate':
            vals=bad[0].split();vals[9]='99999999999999999999';bad[0]=' '.join(vals)
        elif bad_kind=='zero_chunks':
            vals=bad[1].split();vals[6:8]=['0','0'];bad[1]=' '.join(vals)
        elif bad_kind=='whole_before_direct':bad[-2]='UMPC_BYPASS_WHOLE 1'
        else:bad[-2]='UMPC_BYPASS_WHOLE 99999999999999999999'
        try:parse(('\n'.join(bad)+'\n').encode(),3,'off')
        except AssertionError:rejected+=1
        else:raise AssertionError(('coordinated false witness accepted',bad_kind))
    bad=copy.deepcopy(arms);bad[1]['whole_wall_ns']=1
    try:compare(bad,0)
    except AssertionError:rejected+=1
    else:raise AssertionError('impossible whole clock accepted')
    bad=copy.deepcopy(arms);bad[2]['whole_wall_ns']=bad[0]['whole_wall_ns']*106//100+1
    assert compare(bad,0)['status']=='HOLD_ADVERSE';rejected+=1
    print(json.dumps({'model':result,'pure_accepted':accepted,'pure_rejected':rejected,'native':False,'max_payload':8*125952,'framing_reserve':8192},sort_keys=True))
if __name__=='__main__':selftest()
