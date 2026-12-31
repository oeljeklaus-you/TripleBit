"""Exact WPR control-only binary gamma receipt. Pure parser; never executes native."""
import json,re,hashlib,copy
import wprd_control_model as fixture
CAP=1048576
LIMIT=175000000000
MAX_CALL_NS=10000000000
U64=(1<<64)-1
READY=b'B1_WORKLOAD_READY_V1\n'
PLAN=fixture.model()
CASES=PLAN['cases'];GROUPS={x['id']:tuple(x['cases']) for x in PLAN['groups']}
WIRE={x['id']:x['wire_worst'] for x in PLAN['groups']}
ORDER=('off','on','on','off')
def uint(x):
 assert re.fullmatch(r'0|[1-9][0-9]{0,19}',x)
 n=int(x);assert n<=U64;return n
def calls(c,api):return CASES[c]['select_calls' if api else 'explain_calls']
def gamma_hist(raw,bits,n,k,total):
 # Exact complete sorted multiset: count-weighted nearest-rank percentiles.
 assert type(raw) is bytes and all(type(v) is int for v in (bits,n,k,total))
 assert 0<k<=n and 0<bits<=2*n+1465000 and len(raw)==(bits+7)//8 and 0<total<=LIMIT
 if bits%8:assert not raw[-1]&((1<<(8-bits%8))-1)
 pos=0
 def bit():
  nonlocal pos
  assert pos<bits
  b=(raw[pos//8]>>(7-pos%8))&1;pos+=1;return b
 def positive(max_width):
  zeros=0
  while not bit():
   zeros+=1;assert zeros<max_width
  v=1
  for _ in range(zeros):v=(v<<1)|bit()
  return v
 prev=seen=weighted=0
 ranks={p:(n*p+99)//100 for p in (50,95,99)}
 tails={}
 for _ in range(k):
  v=prev+positive(34);count=positive(64)
  assert prev<v<=MAX_CALL_NS and 0<count<=n-seen and 0<v*count<=total-weighted
  for p,rank in ranks.items():
   if seen<rank<=seen+count:
    assert p not in tails;tails[p]=v
  seen+=count;weighted+=v*count;prev=v
 assert seen==n and weighted==total and pos==bits and set(tails)==set(ranks)
 return {f'p{p}_ns':v for p,v in tails.items()}
def parse(raw,g,mode):
 assert type(raw) is bytes and type(g) is int and g in GROUPS and mode in ORDER and 0<len(raw)+len(READY)<=min(CAP,WIRE[g])
 pos=0
 def line():
  nonlocal pos
  end=raw.find(b'\n',pos);assert pos<=end and end-pos<=4096
  data=raw[pos:end];pos=end+1
  assert data.isascii() and b'\r' not in data
  return data.decode('ascii')
 assert line()==f'WPR_CONTROL_START {g} {mode}'
 records={};api_total=direct_total=0;payload_sum=0
 for c in GROUPS[g]:
  for api in (0,1):
   f=line().split(' ');assert len(f)==13 and f[0]=='WPR_CONTROL_CLASS'
   ci,ai,n,a,d,triples,rows,digest=map(uint,f[1:9]);q=CASES[c]
   assert (ci,ai,n,triples,rows,digest,f[9])==(c,api,calls(c,api),q['triples'],q['rows'],q['digest'],q['plan'])
   k,bits,length=map(uint,f[10:13]);assert 0<k<=n and 0<bits<=2*n+1465000 and length==(bits+7)//8 and pos+length<len(raw)
   payload=raw[pos:pos+length];pos+=length;assert raw[pos:pos+1]==b'\n';pos+=1
   payload_sum+=length
   tails=gamma_hist(payload,bits,n,k,a);assert 0<a<=d<=LIMIT
   records[(c,api)]={'calls':n,'api_ns':a,'direct_ns':d,'qps':n*10**9/a,'direct_qps':n*10**9/d,**tails,'samples':n,'distinct':k,'gamma_bits':bits,'payload_sha256':hashlib.sha256(payload).hexdigest(),'triples':triples,'rows':rows,'digest':digest,'plan':f[9]}
   api_total+=a;direct_total+=d
 f=line().split(' ');assert len(f)==3 and f[:2]==['WPR_CONTROL_END','LIVE_STORES'];whole=uint(f[2])
 assert pos==len(raw) and 0<api_total<=direct_total<=whole<=LIMIT and len(raw)+len(READY)-payload_sum<=32768 and payload_sum+32768<=WIRE[g]
 return {'mode':mode,'group':g,'records':records,'native_whole_ns':whole,'api_total_ns':api_total,'direct_total_ns':direct_total,'exact_all_call_marginal_histogram':True,'chronology_preserved':False}
def compare(arms,g):
    assert type(g) is int and g in GROUPS and len(arms)==4 and [a['mode'] for a in arms]==list(ORDER) and all(a['group']==g and set(a['records'])=={(c,k) for c in GROUPS[g] for k in (0,1)} for a in arms)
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
    pairs=[];adverse=False
    for old,new in ((arms[0],arms[1]),(arms[3],arms[2])):
        records={}
        for (c,api),a in old['records'].items():
            b=new['records'][(c,api)]
            adverse|=a['api_ns']*100<b['api_ns']*95 or a['direct_ns']*100<b['direct_ns']*95
            tails={k:b[k]/a[k] for k in ('p50_ns','p95_ns','p99_ns')}
            adverse|=any(b[k]*100>a[k]*105 for k in tails)
            assert not CASES[c]['primary']
            records[f'{c}:{api}']={'api_qps_ratio':a['api_ns']/b['api_ns'],'direct_qps_ratio':a['direct_ns']/b['direct_ns'],**tails}
        resource={k:new[k]/old[k] for k in ('rss','hwm','aggregate_rss','native_whole_ns','guard_ns','outer_ns')}
        adverse|=any(new[k]*100>old[k]*105 for k in resource)
        pairs.append({'classes':records,'resource':resource})
    return {'status':'HOLD_ADVERSE' if adverse else 'CONTROL_REVIEW_ONLY','ratios':pairs,'all_individual_api_tails':True,'exact_all_call_marginals':True,'chronology_preserved':False,'no_automatic_merge':True}

def encode_runs(runs):
 chunks=[];prev=0
 def put(x):
  assert type(x) is int and x>0
  b=bin(x)[2:];chunks.append('0'*(len(b)-1)+b)
 for value,count in runs:
  assert value>prev
  put(value-prev);put(count);prev=value
 bits=''.join(chunks);length=len(bits);bits+='0'*((-length)%8)
 return bytes(int(bits[i:i+8],2) for i in range(0,len(bits),8)),length
def synthetic(g,mode,ns):
 data=[f'WPR_CONTROL_START {g} {mode}\n'.encode()];whole=0
 for c in GROUPS[g]:
  for api in (0,1):
   q=CASES[c];n=calls(c,api);raw,bits=encode_runs([(ns,n)]);a=n*ns;d=a+1;whole+=d
   data.extend([f"WPR_CONTROL_CLASS {c} {api} {n} {a} {d} {q['triples']} {q['rows']} {q['digest']} {q['plan']} 1 {bits} {len(raw)}\n".encode(),raw,b'\n'])
 data.append(f'WPR_CONTROL_END LIVE_STORES {whole}\n'.encode());return b''.join(data)
def reject(fn):
 try:fn()
 except (AssertionError,ValueError,KeyError):return
 raise AssertionError('accepted malformed control receipt')
def selftest():
 valid=short=adverse=negative=0
 # A multiset with repeated values exercises exact quantile boundaries and wide durations.
 runs=[(1,49),(2,1),(500,45),(10000,3),(2**33,2)]
 raw,bits=encode_runs(runs);n=sum(c for _,c in runs);total=sum(v*c for v,c in runs)
 assert gamma_hist(raw,bits,n,len(runs),total)=={'p50_ns':2,'p95_ns':500,'p99_ns':2**33}
 reject(lambda:gamma_hist(raw+b'\0',bits,n,len(runs),total));negative+=1
 reject(lambda:gamma_hist(raw,bits,n,len(runs),total+1));negative+=1
 reject(lambda:gamma_hist(raw,bits,n+1,len(runs),total));negative+=1
 reject(lambda:gamma_hist(raw,bits,n,len(runs)-1,total));negative+=1
 reject(lambda:gamma_hist(raw,bits-1,n,len(runs),total));negative+=1
 reject(lambda:gamma_hist(b'\x00',8,1,1,1));negative+=1
 reject(lambda:gamma_hist(b'\xff',2,1,1,1));negative+=1
 reject(lambda:gamma_hist(raw,True,n,len(runs),total));negative+=1
 for invalid in (1,2,-1,7,True,'0'):
  reject(lambda:parse(b'x',invalid,'off'));negative+=1
 for g in GROUPS:
  arms=[]
  for m in ORDER:
   raw=synthetic(g,m,4000 if m=='off' else 3999);a=parse(raw,g,m)
   a.update(guard_ns=LIMIT,outer_ns=LIMIT,rss=1,hwm=1,aggregate_rss=2);arms.append(a);valid+=1
   reject(lambda:parse(raw+b'x',g,m));negative+=1
   reject(lambda:parse(raw,g,'on' if m=='off' else 'off'));negative+=1
   reject(lambda:parse(raw.replace(b'WPR_CONTROL_CLASS',b'WPR_CONTROL_CLASX',1),g,m));negative+=1
  # Uniform 4000 ns is too short in the smallest categories. Make adequate
  # fixture with 10,000 ns (16,384 calls >=163.84ms) in every mode.
  arms=[]
  for m in ORDER:
   a=parse(synthetic(g,m,10000 if m=='off' else 9999),g,m)
   a.update(guard_ns=LIMIT,outer_ns=LIMIT,rss=1,hwm=1,aggregate_rss=2);arms.append(a)
  assert compare(arms,g)['status']=='CONTROL_REVIEW_ONLY'
  for key in ('rss','hwm','aggregate_rss'):
   b=copy.deepcopy(arms);b[1][key]*=2;assert compare(b,g)['status']=='HOLD_ADVERSE';adverse+=1
  b=copy.deepcopy(arms);k=next(iter(b[1]['records']));b[1]['records'][k]['p99_ns']*=2;assert compare(b,g)['status']=='HOLD_ADVERSE';adverse+=1
  b=copy.deepcopy(arms);b[0]['outer_ns']=1;reject(lambda:compare(b,g));negative+=1
  arms=[]
  for m in ORDER:
   a=parse(synthetic(g,m,1),g,m);a.update(guard_ns=LIMIT,outer_ns=LIMIT,rss=1,hwm=1,aggregate_rss=2);arms.append(a)
  assert compare(arms,g)=={'status':'HOLD_INSUFFICIENT','ratios':None};short+=1
 return dict(pure=True,valid=valid,short=short,adverse=adverse,negatives=negative,native=False)
if __name__=='__main__':print(json.dumps(selftest(),sort_keys=True))
