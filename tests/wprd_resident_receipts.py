"""Prospective exact WPR binary timing receipt; pure parser, no native."""
import json,re,hashlib,copy
import wprd_resident_model as fixture
CAP=1048576
LIMIT=175000000000
MAX_CALL_NS=10000000000
U64=(1<<64)-1
READY=b'B1_WORKLOAD_READY_V1\n'
PLAN=fixture.model()
CASES=PLAN['cases'];GROUPS=tuple(tuple(x['cases']) for x in PLAN['groups'])
ORDER=('off','on','on','off')
def uint(x):
    assert re.fullmatch(r'0|[1-9][0-9]{0,19}',x)
    n=int(x);assert n<=U64;return n
def calls(c,api):return CASES[c]['select_calls' if api else 'explain_calls']
def encode_leb(x):
    assert type(x) is int and 0<x<=MAX_CALL_NS
    out=bytearray()
    while True:
        v=x&127;x>>=7;out.append(v|(128 if x else 0))
        if not x:return bytes(out)
def decode_leb(raw,n):
    assert type(raw) is bytes and type(n) is int and n>0 and n<=len(raw)<=5*n
    vals=[];pos=0
    for _ in range(n):
        begin=pos;value=0
        for b in range(5):
            assert pos<len(raw)
            byte=raw[pos];pos+=1
            value|=(byte&127)<<(7*b)
            if not byte&128:break
        else:raise AssertionError('unterminated or >5-byte duration')
        assert 0<value<=MAX_CALL_NS and raw[begin:pos]==encode_leb(value)
        vals.append(value)
    assert pos==len(raw) and len(vals)==n
    return vals
def parse(raw,g,mode):
    assert type(raw) is bytes and type(g) is int and 0<=g<len(GROUPS) and mode in ORDER and 0<len(raw)+len(READY)<=CAP
    pos=0
    def line():
        nonlocal pos
        end=raw.find(b'\n',pos);assert pos<=end and end-pos<=4096
        data=raw[pos:end];pos=end+1
        assert data.isascii() and b'\r' not in data
        return data.decode('ascii')
    assert line()==f'WPR_TIMING_START {g} {mode}'
    records={};api_total=direct_total=0
    for c in GROUPS[g]:
        for api in (0,1):
            f=line().split(' ');assert len(f)==11 and f[0]=='WPR_TIMING_CLASS'
            ci,ai,n,a,d,triples,rows,digest=map(uint,f[1:9]);q=CASES[c]
            assert (ci,ai,n,triples,rows,digest,f[9])==(c,api,calls(c,api),q['triples'],q['rows'],q['digest'],q['plan'])
            length=uint(f[10]);assert 0<n<=length<=n*5 and pos+length<len(raw)
            payload=raw[pos:pos+length];pos+=length;assert raw[pos:pos+1]==b'\n';pos+=1
            vals=decode_leb(payload,n);assert 0<sum(vals)==a<=d<=LIMIT
            o=sorted(vals);records[(c,api)]={'calls':n,'api_ns':a,'direct_ns':d,'qps':n*10**9/a,'direct_qps':n*10**9/d,'p50_ns':o[(n*50+99)//100-1],'p95_ns':o[(n*95+99)//100-1],'p99_ns':o[(n*99+99)//100-1],'samples':n,'payload_sha256':hashlib.sha256(payload).hexdigest(),'triples':triples,'rows':rows,'digest':digest,'plan':f[9]}
            api_total+=a;direct_total+=d
    f=line().split(' ');assert len(f)==3 and f[:2]==['WPR_TIMING_END','LIVE_STORES'];whole=uint(f[2])
    assert pos==len(raw) and 0<api_total<=direct_total<=whole<=LIMIT
    return {'mode':mode,'group':g,'records':records,'native_whole_ns':whole,'api_total_ns':api_total,'direct_total_ns':direct_total}
def compare(arms,g):
    assert len(arms)==4 and [a['mode'] for a in arms]==list(ORDER) and all(a['group']==g and set(a['records'])=={(c,k) for c in GROUPS[g] for k in (0,1)} for a in arms)
    for a in arms:
        assert type(a['guard_ns']) is type(a['outer_ns']) is int and 0<a['direct_total_ns']<=a['native_whole_ns']<=a['guard_ns']<=a['outer_ns']<=180000000000
        assert 0<a['api_total_ns']==sum(x['api_ns'] for x in a['records'].values())<=a['direct_total_ns']==sum(x['direct_ns'] for x in a['records'].values())
        assert all(type(a[k]) is int and a[k]>0 for k in ('rss','hwm','aggregate_rss'))
        for (c,api),x in a['records'].items():
            q=CASES[c]
            assert (x['calls'],x['samples'],x['triples'],x['rows'],x['digest'],x['plan'])==(calls(c,api),calls(c,api),q['triples'],q['rows'],q['digest'],q['plan'])
            assert 0<x['api_ns']<=x['direct_ns'] and 0<x['p50_ns']<=x['p95_ns']<=x['p99_ns']<=MAX_CALL_NS
    if not all(x['api_ns']>=100000000 and x['direct_ns']>=100000000 for a in arms for x in a['records'].values()):
        return {'status':'HOLD_INSUFFICIENT','ratios':None}
    pairs=[];adverse=False;primary=True
    for old,new in ((arms[0],arms[1]),(arms[3],arms[2])):
        records={}
        for (c,api),a in old['records'].items():
            b=new['records'][(c,api)]
            adverse|=a['api_ns']*100<b['api_ns']*95 or a['direct_ns']*100<b['direct_ns']*95
            tails={k:b[k]/a[k] for k in ('p50_ns','p95_ns','p99_ns')}
            adverse|=any(b[k]*100>a[k]*105 for k in tails)
            if CASES[c]['primary']:
                primary&=a['api_ns']*100>=b['api_ns']*110 and b['p95_ns']*100<=a['p95_ns']*90
            records[f'{c}:{api}']={'api_qps_ratio':a['api_ns']/b['api_ns'],'direct_qps_ratio':a['direct_ns']/b['direct_ns'],**tails}
        resource={k:new[k]/old[k] for k in ('rss','hwm','aggregate_rss','native_whole_ns','guard_ns','outer_ns')}
        adverse|=any(new[k]*100>old[k]*105 for k in resource)
        pairs.append({'classes':records,'resource':resource})
    target_present=any(CASES[c]['primary'] for c in GROUPS[g])
    return {'status':'HOLD_ADVERSE' if adverse else 'HOLD_TARGET' if target_present and not primary else 'REVIEW_ONLY' if target_present else 'CONTROL_REVIEW_ONLY','ratios':pairs,'all_individual_api_tails':True,'no_automatic_merge':True}
def synthetic(g,mode,ns):
    data=[f'WPR_TIMING_START {g} {mode}\n'.encode()];whole=0
    for c in GROUPS[g]:
        for api in (0,1):
            q=CASES[c];n=calls(c,api);raw=encode_leb(ns)*n;a=n*ns;d=a+1;whole+=d
            data.extend([f"WPR_TIMING_CLASS {c} {api} {n} {a} {d} {q['triples']} {q['rows']} {q['digest']} {q['plan']} {len(raw)}\n".encode(),raw,b'\n'])
    data.append(f'WPR_TIMING_END LIVE_STORES {whole}\n'.encode());return b''.join(data)
def reject(f):
    try:f()
    except (AssertionError,ValueError):return
    raise AssertionError('accepted malformed')
def selftest():
    accepts=short=neg=0
    for g in range(7):
        arms=[]
        for m in ORDER:
            raw=synthetic(g,m,40000 if m=='off' else 30000);a=parse(raw,g,m);a.update(guard_ns=LIMIT,outer_ns=LIMIT,rss=1,hwm=1,aggregate_rss=2);arms.append(a);accepts+=1
            reject(lambda:parse(raw+b'x',g,m));neg+=1
        assert compare(arms,g)['status']==('REVIEW_ONLY' if any(CASES[c]['primary'] for c in GROUPS[g]) else 'CONTROL_REVIEW_ONLY')
        b=copy.deepcopy(arms);b[1]['aggregate_rss']=3;assert compare(b,g)['status']=='HOLD_ADVERSE';neg+=1
        b=copy.deepcopy(arms);b[0]['outer_ns']=1;reject(lambda:compare(b,g));neg+=1
        arms=[]
        for m in ORDER:
            a=parse(synthetic(g,m,1),g,m);a.update(guard_ns=LIMIT,outer_ns=LIMIT,rss=1,hwm=1,aggregate_rss=2);arms.append(a)
        assert compare(arms,g)=={'status':'HOLD_INSUFFICIENT','ratios':None};short+=1
    for raw in (b'\x80\x00',b'\x81\x00',b'\x80'*5,b'\x01\x01',b'\x00',b'\xff\xff\xff\xff\x7f'):
        reject(lambda:decode_leb(raw,1));neg+=1
    assert decode_leb(encode_leb(MAX_CALL_NS),1)==[MAX_CALL_NS]
    print(json.dumps({'pure':True,'accepts':accepts,'short':short,'negatives':neg,'native':False}))
if __name__=='__main__':selftest()
