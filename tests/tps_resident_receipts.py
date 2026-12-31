"""Exact fixed new TPS resident planner workload. Pure receiver, no native executable invocation."""
import base64,hashlib,json,math,struct,copy,sys,re
CAP=1048576
LIMIT=175_000_000_000
SAMPLES=4096
PREDS=4103
TRIPLES=4634
COUNTS=(8,8,8,1,1,256,256)
CASES=(
 ("full-so",0,(0,1),True),("full-os",0,(2,0),True),
 ("budget-so",1,(0,1),True),("budget-os",1,(2,0),True),
 ("no-stats",2,(0,1),False),("partial-dense",3,(5,6),False),
 ("three-patterns",0,(0,1,2),False),("dense",0,(5,6),False),
 ("same-predicate",0,(0,0),False),("tiny",0,(3,4),False))
GROUPS=((0,1,2,3),(4,5,6),(7,8,9),(0,1,2,3),(4,5,6),(7,8,9))
def selected(mode,p):return mode==0 or (mode==1 and p in (0,1,2,5,6)) or (mode==3 and p==5)
def ncall(group,c):return 262144 if group<3 else 8192 if c in (5,7) else 131072 if c==9 else 65536
def iri(x):return '<urn:tps:'+x+'>'
def leaf(p,k):return iri(f'leaf:{p}:{k}')
def rows(c):
 _,mode,ps,_=CASES[c];n=min(COUNTS[p] for p in ps)
 return sorted((leaf(ps[0],k),leaf(ps[1],k)) for k in range(n))
def plan(c):
 _,mode,ps,_=CASES[c];n=COUNTS[ps[0]];assert all(COUNTS[p]==n for p in ps)
 # Source exact equal-row, unique equal-key sets: modal shared key identical,
 # joined_rows=1+(n-1)^2/(n-1)=n if n>1, row tie first eligible (0,1).
 # probes= n*(1+log2(1+n))>=2n, no oversized peak, so MergeJoin, first none.
 # Partial mode p5 only or no stats leaves estimate absent and equal-size merge.
 est=f'0:1:{n}' if all(selected(mode,p) for p in ps) else '-'
 fields=[]
 for p in ps:
  stat=f'{n}:1' if selected(mode,p) else '-'
  so,oo=(0,1) if p==2 else (1,0)
  fields.append(f'{n},{so},{oo},{stat},{stat}')
 return ';'.join([f'6,1,-,{est},{len(ps)},0',*fields])
def work(c):
 _,_,ps,_=CASES[c];n=COUNTS[ps[0]];k=len(ps)
 return f'0,0,{k},{k*n},0,{k}'
def row_wire(c):return ';'.join(','.join(s.encode('ascii').hex() for s in row) for row in rows(c)) or '-'
def model():
 actual=set()
 for p,n in enumerate(COUNTS):
  for k in range(n):
   s,o=iri(f'key:{k}'),leaf(p,k)
   if p==2:s,o=o,s
   actual.add((s,iri(f'hot:{p}'),o))
 for i in range(4096):actual.add((iri(f'cold-s:{i}'),iri(f'cold:{i}'),iri(f'cold-o:{i}')))
 assert len(actual)==TRIPLES and len({p for _,p,_ in actual})==PREDS
 assert sum(selected(0,p) for p in range(PREDS))==PREDS
 assert sum(selected(1,p) for p in range(PREDS))==5 and sum(selected(3,p) for p in range(PREDS))==1
 for c in range(len(CASES)):
  _,_,ps,_=CASES[c];rels=[]
  for p in ps:
   rels.append({(s if p!=2 else o,o if p!=2 else s) for s,pred,o in actual if pred==iri(f'hot:{p}')})
  got=sorted((l,r) for k,l in rels[0] for q,r in rels[1] if k==q and (len(ps)==2 or any(z==k for z,_ in rels[2])))
  assert got==rows(c) and len(got)==len(set(got))
 # Exact per-class framing upper from fixed literals and canonical <=20-digit
 # clock fields. 4096 samples *2 uint32 durations, padded base64 exactly.
 # Include HEADER/READY/whole line and all fixed plan, bag and work wires.
 bounds=[]
 for g,ids in enumerate(GROUPS):
  start=f'TPS_START {g} off {TRIPLES} {PREDS} '+('EXPLAIN' if g<3 else 'SELECT')+'\n'
  end='TPS_END LIVE_STORES '+'9'*20+'\n'
  bound=len(b'B1_WORKLOAD_READY_V1\n')+len(start)+len(end)
  for c in ids:
   l=f'TPS_CLASS {c} {ncall(g,c)} {SAMPLES} '+('9'*20+' ')*3+plan(c)+' '+work(c)+' '+row_wire(c)+' '
   bound+=len(l)+4*((SAMPLES*8+2)//3)+1
  assert bound<=CAP;bounds.append(bound)
 return {'triples':TRIPLES,'predicates':PREDS,'cases':[{'id':c,'label':label,'mode':mode,'patterns':list(ps),'target':target,'plan':plan(c),'work':work(c),'exact_rows':len(rows(c)),'bag_sha256':hashlib.sha256(row_wire(c).encode()).hexdigest()} for c,(label,mode,ps,target) in enumerate(CASES)],'groups':[{'id':g,'kind':'Explain' if g<3 else 'Select','calls':[(c,ncall(g,c)) for c in ids],'samples_per_class':SAMPLES,'raw_bound':bounds[g]} for g,ids in enumerate(GROUPS)],'frame_bounds':bounds,'native':False}
def integer(v):
 assert re.fullmatch(r'0|[1-9][0-9]{0,19}',v) is not None
 return int(v)
def metrics(v,total,n):
 assert len(v)==SAMPLES and n>=SAMPLES and all(x>0 for x in v)
 assert sum(v)+(n-SAMPLES)<=total<=LIMIT
 o=sorted(v)
 return {'calls':n,'samples':SAMPLES,'sum_ns':total,'qps':n*1e9/total,**{f'sampled_p{p}_ns':o[(SAMPLES*p+99)//100-1] for p in (50,95,99)}}
def parse(raw,g,mode):
 assert type(g) is int and 0<=g<6 and mode in ('off','on') and type(raw) is bytes and 0<len(raw)+len(b'B1_WORKLOAD_READY_V1\n')<=CAP
 assert raw.endswith(b'\n') and b'\r' not in raw
 lines=raw.decode('ascii').split('\n')[:-1];ids=GROUPS[g];assert len(lines)==2+len(ids)
 assert lines[0]==f'TPS_START {g} {mode} {TRIPLES} {PREDS} '+('EXPLAIN' if g<3 else 'SELECT')
 out={};direct_sum=0;api_sum=0;wall_sum=0
 for line,c in zip(lines[1:-1],ids):
  f=line.split(' ');assert len(f)==11 and f[:4]==['TPS_CLASS',str(c),str(ncall(g,c)),str(SAMPLES)]
  n=ncall(g,c);a,w,d=map(integer,f[4:7]);assert 0<a<=w<=d<=LIMIT and f[7:10]==[plan(c),work(c),row_wire(c)]
  b=base64.b64decode(f[10],validate=True);assert len(b)==SAMPLES*8 and base64.b64encode(b).decode()==f[10]
  pairs=list(struct.iter_unpack('<II',b));aa=[x for x,y in pairs];ww=[y for x,y in pairs]
  assert all(0<x<=y for x,y in pairs)
  assert 0<=a-sum(aa)<=w-sum(ww) # exact unsampled API sum cannot exceed unsampled call-wall sum
  out[c]={'API':metrics(aa,a,n),'WALL':metrics(ww,w,n),'DIRECT':{'calls':n,'sum_ns':d,'qps':n*1e9/d},'plan':f[7],'work':f[8],'bag':f[9]}
  direct_sum+=d;api_sum+=a;wall_sum+=w
 f=lines[-1].split(' ');assert len(f)==3 and f[:2]==['TPS_END','LIVE_STORES'];whole=integer(f[2])
 assert 0<api_sum<=wall_sum<=direct_sum<=whole<=LIMIT
 return {'group':g,'mode':mode,'classes':out,'native_whole_ns':whole}
def compare(arms,g):
 assert [x['mode'] for x in arms]==['off','on','on','off'] and all(x['group']==g and set(x['classes'])==set(GROUPS[g]) for x in arms)
 for x in arms:
  assert type(x['outer_ns']) is int and x['native_whole_ns']<=x['outer_ns']<=180_000_000_000
  assert all(type(x[k]) is int and x[k]>0 for k in ('rss','hwm','aggregate_rss'))
  for c in GROUPS[g]:
   q=x['classes'][c];assert (q['plan'],q['work'],q['bag'])==(plan(c),work(c),row_wire(c)) and all(q[k]['calls']==ncall(g,c) for k in ('API','WALL','DIRECT'))
 if not all(x['classes'][c][k]['sum_ns']>=100_000_000 for x in arms for c in GROUPS[g] for k in ('API','WALL','DIRECT')):return {'status':'HOLD_INSUFFICIENT','ratios':None}
 pairs=[];adverse=False;target=True
 for old,new in ((arms[0],arms[1]),(arms[3],arms[2])):
  records={}
  for c in GROUPS[g]:
   records[c]={}
   for clock in ('API','WALL','DIRECT'):
    a,b=old['classes'][c][clock],new['classes'][c][clock]
    q=a['sum_ns']/b['sum_ns'];tails={k:b[k]/a[k] for k in ('sampled_p50_ns','sampled_p95_ns','sampled_p99_ns')} if clock!='DIRECT' else {}
    adverse|=a['sum_ns']*100<b['sum_ns']*95 or any(b[k]*100>a[k]*105 for k in tails)
    if CASES[c][3]:target&=a['sum_ns']*100>=b['sum_ns']*110 and (clock=='DIRECT' or b['sampled_p95_ns']*100<=a['sampled_p95_ns']*90)
    records[c][clock]={'qps_ratio':q,**tails}
  memory={}
  for k in ('rss','hwm','aggregate_rss'):
   a,b=old[k],new[k];adverse|=b*100>a*105;memory[k]=b/a
  whole={k:new[k]/old[k] for k in ('native_whole_ns','outer_ns')}
  adverse|=any(new[k]*100>old[k]*105 for k in whole)
  pairs.append({'classes':records,'memory':memory,'whole_diagnostic':whole})
 return {'status':'HOLD_ADVERSE' if adverse else 'HOLD_TARGET' if not target else 'REVIEW_ONLY','pairs':pairs,'tail_scope':'4096 fixed evenly spaced individual samples per class, not full distribution'}
def synthetic(g,mode,ns=1):
 b=base64.b64encode(struct.pack('<II',ns,ns)*SAMPLES).decode()
 lines=[f'TPS_START {g} {mode} {TRIPLES} {PREDS} '+('EXPLAIN' if g<3 else 'SELECT')]
 total=0
 for c in GROUPS[g]:
  n=ncall(g,c);t=n*ns;total+=t+1
  lines.append(f'TPS_CLASS {c} {n} {SAMPLES} {t} {t} {t+1} {plan(c)} {work(c)} {row_wire(c)} {b}')
 lines.append(f'TPS_END LIVE_STORES {total}')
 return ('\n'.join(lines)+'\n').encode()
def selftest():
 r=model();passes=rejects=0
 for g in range(6):
  for mode in ('off','on'):
   raw=synthetic(g,mode);good=parse(raw,g,mode);passes+=1
   ls=raw.decode().splitlines();f=ls[1].split()
   mut=[]
   for k,value in ((4,'0'),(5,str(int(f[4])-1)),(6,str(int(f[5])-1)),(7,f[7].replace(',1,',',0,',1)),(8,'0,0,0,0,0,0'),(9,'00'),(10,f[10][:-4])):
    bad=f.copy();bad[k]=value;mut.append([ls[0],' '.join(bad),*ls[2:]])
   bad=f.copy();bad[4]=str(int(f[4])-1);mut.append([ls[0],' '.join(bad),*ls[2:]]) # impossible unsampled positive totals
   mut.append(ls[:-1]+['TPS_END LIVE_STORES 1'])
   for bad in mut:
    try:parse(('\n'.join(bad)+'\n').encode(),g,mode)
    except (AssertionError,ValueError):rejects+=1
    else:raise AssertionError('bad synthetic evidence')
   arms=[dict(parse(synthetic(g,x),g,x),outer_ns=LIMIT,rss=100,hwm=100,aggregate_rss=100) for x in ('off','on','on','off')]
   assert compare(arms,g)=={'status':'HOLD_INSUFFICIENT','ratios':None}
 # Complete sufficient synthetic comparator paths; no actual timing.
 for g in range(6):
  arms=[dict(parse(synthetic(g,x,20000 if x=='off' else 15000),g,x),outer_ns=LIMIT,rss=100,hwm=100,aggregate_rss=100) for x in ('off','on','on','off')]
  assert compare(arms,g)['status']=='REVIEW_ONLY'
  bad=copy.deepcopy(arms);bad[1]['rss']=106;assert compare(bad,g)['status']=='HOLD_ADVERSE'
  bad=copy.deepcopy(arms);c=GROUPS[g][0];bad[1]['classes'][c]['API']['sampled_p99_ns']=22000;assert compare(bad,g)['status']=='HOLD_ADVERSE'
  if any(CASES[c][3] for c in GROUPS[g]):
   flat=[dict(parse(synthetic(g,x,20000),g,x),outer_ns=LIMIT,rss=100,hwm=100,aggregate_rss=100) for x in ('off','on','on','off')]
   assert compare(flat,g)['status']=='HOLD_TARGET'
 print(json.dumps({'model':r,'synthetic_accepts':passes,'rejects':rejects,'comparator_sufficient_review_only':6,'adverse_rejects':12,'target_holds':2,'native':False},sort_keys=True))
if __name__=='__main__':selftest()
