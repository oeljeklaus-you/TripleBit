"""Fixed prospective S0 clean seam overhead receipt. Pure verification, no native."""
import base64,copy,hashlib,json,re,struct
CAP=1048576
LIMIT=175_000_000_000
SAMPLES=4096
CASES=(
 ('chain2-control',2,1,False,False,False,False,524288),
 ('chain7-control',7,1,False,False,False,False,131072),
 ('chain8',8,1,False,False,False,False,131072),
 ('chain16',16,1,False,False,False,False,65536),
 ('chain32',32,1,False,False,False,False,32768),
 ('chain33-control',33,1,False,False,False,False,32768),
 ('chain8-width2',8,2,False,False,False,False,65536),
 ('chain8-dense2',8,2,True,False,False,False,4096),
 ('chain32-skew',32,1,False,True,False,False,32768),
)
GROUPS=((0,1,2),(3,4,5),(6,7,8))
READY=b'B1_WORKLOAD_READY_V1\n'
def calls(c):return CASES[c][-1]
def vertex(i,l):return f'<urn:upc:v:{i}:{l}>'
def expected_rows(c):
 _,k,w,dense,_,_,_,_=CASES[c]
 if not dense:return [(vertex(k,j),vertex(0,j),vertex(0,j)) for j in range(w)]
 return [tuple(vertex(i,(mask>>(k-i))&1) for i in range(k+1)) for mask in range(1<<(k+1))]
def digest(c):
 h=14695981039346656037
 for row in expected_rows(c):
  for col in row:
   for v in col.encode('ascii')+b'\0':h=((h^v)*1099511628211)&((1<<64)-1)
  h=((h^255)*1099511628211)&((1<<64)-1)
 return h
def triples(c):
 _,k,w,d,s,_,_,_=CASES[c]
 return k*(w*w if d else w)+(31 if s else 0)
def plan(c):
 _,k,w,d,s,a,_,_=CASES[c]
 fields=[f'{6 if k==2 else 5},1,{"-" if k==2 else 1 if s else 0},{"0:1:1" if a else "-"},{k},0']
 for i in range(k):
  n=32 if s and i==0 else w*w if d else w
  so,os=(0,1) if k==2 and i==0 else (1,0)
  stat='1:1' if a else '-'
  fields.append(f'{n},{so},{os},{stat},{stat}')
 return ';'.join(fields)
def integer(s):
 assert re.fullmatch(r'0|[1-9][0-9]{0,19}',s)
 x=int(s);assert x<=2**64-1
 return x
def metrics(vals,total,n):
 assert len(vals)==SAMPLES and n>=SAMPLES and all(x>0 for x in vals)
 assert sum(vals)+(n-SAMPLES)<=total<=LIMIT
 o=sorted(vals)
 return {'calls':n,'samples':SAMPLES,'sum_ns':total,'qps':n*10**9/total,**{f'sampled_p{p}_ns':o[(SAMPLES*p+99)//100-1] for p in (50,95,99)}}
def parse(raw,g,mode):
 assert type(g) is int and 0<=g<len(GROUPS) and mode in ('old','seam') and type(raw) is bytes and 0<len(raw)+len(READY)<=CAP
 assert raw.endswith(b'\n') and b'\r' not in raw
 lines=raw.decode('ascii').split('\n')[:-1];ids=GROUPS[g];assert len(lines)==2+len(ids)
 assert lines[0]==f'S0_TIMING_START {g} {mode}'
 out={};direct_sum=api_sum=wall_sum=0
 for line,c in zip(lines[1:-1],ids):
  f=line.split(' ');n=calls(c)
  assert len(f)==12 and f[:4]==['S0_TIMING_CLASS',str(c),str(n),str(SAMPLES)]
  a,w,d=map(integer,f[4:7]);assert 0<a<=w<=d<=LIMIT
  assert f[7:11]==[str(triples(c)),str(len(expected_rows(c))),str(digest(c)),plan(c)]
  b=base64.b64decode(f[11],validate=True);assert len(b)==SAMPLES*8 and base64.b64encode(b).decode()==f[11]
  pairs=list(struct.iter_unpack('<II',b));aa=[x for x,y in pairs];ww=[y for x,y in pairs]
  assert all(0<x<=y for x,y in pairs) and 0<=a-sum(aa)<=w-sum(ww)
  out[c]={'API':metrics(aa,a,n),'WALL':metrics(ww,w,n),'DIRECT':{'calls':n,'sum_ns':d,'qps':n*10**9/d},'plan':f[10],'rows':int(f[8]),'digest':int(f[9])}
  direct_sum+=d;api_sum+=a;wall_sum+=w
 f=lines[-1].split(' ');assert len(f)==3 and f[:2]==['S0_TIMING_END','LIVE_STORES'];whole=integer(f[2])
 assert 0<api_sum<=wall_sum<=direct_sum<=whole<=LIMIT
 return {'group':g,'mode':mode,'classes':out,'native_whole_ns':whole}
def compare(arms,g):
 assert [x['mode'] for x in arms]==['old','seam','seam','old'] and all(x['group']==g and set(x['classes'])==set(GROUPS[g]) for x in arms)
 for x in arms:
  assert type(x['outer_ns']) is int and type(x['guard_ns']) is int and x['native_whole_ns']<=x['guard_ns']<=x['outer_ns']<=180_000_000_000
  assert all(type(x[k]) is int and x[k]>0 for k in ('rss','hwm','aggregate_rss'))
  assert sum(x['classes'][c]['DIRECT']['sum_ns'] for c in GROUPS[g])<=x['native_whole_ns']
  for c in GROUPS[g]:
   q=x['classes'][c];assert (q['plan'],q['rows'],q['digest'])==(plan(c),len(expected_rows(c)),digest(c)) and all(q[k]['calls']==calls(c) for k in ('API','WALL','DIRECT'))
 if not all(x['classes'][c][k]['sum_ns']>=100_000_000 for x in arms for c in GROUPS[g] for k in ('API','WALL','DIRECT')):return {'status':'HOLD_INSUFFICIENT','ratios':None}
 pairs=[];adverse=False
 for old,new in ((arms[0],arms[1]),(arms[3],arms[2])):
  records={}
  for c in GROUPS[g]:
   records[c]={}
   for clock in ('API','WALL','DIRECT'):
    a,b=old['classes'][c][clock],new['classes'][c][clock]
    q=a['sum_ns']/b['sum_ns'];tails={k:b[k]/a[k] for k in ('sampled_p50_ns','sampled_p95_ns','sampled_p99_ns')} if clock!='DIRECT' else {}
    adverse|=a['sum_ns']*100<b['sum_ns']*95 or any(b[k]*100>a[k]*105 for k in tails)
    records[c][clock]={'qps_ratio':q,**tails}
  memory={}
  for k in ('rss','hwm','aggregate_rss'):
   a,b=old[k],new[k];adverse|=b*100>a*105;memory[k]=b/a
  whole={k:new[k]/old[k] for k in ('native_whole_ns','guard_ns','outer_ns')}
  adverse|=any(new[k]*100>old[k]*105 for k in whole)
  pairs.append({'classes':records,'memory':memory,'whole_diagnostic':whole})
 return {'status':'HOLD_BASELINE_REGRESSION' if adverse else 'PASS_BASELINE_OVERHEAD','pairs':pairs,'tail_scope':'4096 fixed evenly spaced individual samples per class, not full distribution'}
def model():
 bounds=[]
 for g,ids in enumerate(GROUPS):
  bound=len(READY)+len(f'S0_TIMING_START {g} seam\n')+len('S0_TIMING_END LIVE_STORES '+'9'*20+'\n')
  for c in ids:
   bound+=len(f'S0_TIMING_CLASS {c} {calls(c)} {SAMPLES} '+'9'*20+' '+'9'*20+' '+'9'*20+f' {triples(c)} {len(expected_rows(c))} {digest(c)} {plan(c)} ')+4*((SAMPLES*8+2)//3)+1
  assert bound<=CAP;bounds.append(bound)
 assert sorted(c for ids in GROUPS for c in ids)==list(range(len(CASES)))
 return {'cases':[{'id':c,'label':r[0],'k':r[1],'width':r[2],'dense':r[3],'skew':r[4],'analyzed_resident':r[5],'target':r[6],'calls':r[7],'exact_rows':len(expected_rows(c)),'triples':triples(c),'digest':digest(c),'plan':plan(c)} for c,r in enumerate(CASES)],'groups':[{'id':g,'calls':[(c,calls(c)) for c in ids],'samples_per_class':SAMPLES,'raw_bound':bounds[g]} for g,ids in enumerate(GROUPS)],'native':False,'persisted_reload_timing':False}
def synthetic(g,mode,ns=1):
 b=base64.b64encode(struct.pack('<II',ns,ns)*SAMPLES).decode()
 lines=[f'S0_TIMING_START {g} {mode}'];total=0
 for c in GROUPS[g]:
  n=calls(c);t=n*ns;total+=t+1
  lines.append(f'S0_TIMING_CLASS {c} {n} {SAMPLES} {t} {t} {t+1} {triples(c)} {len(expected_rows(c))} {digest(c)} {plan(c)} {b}')
 lines.append(f'S0_TIMING_END LIVE_STORES {total}')
 return ('\n'.join(lines)+'\n').encode()
def padded(g,mode,ns):
 x=parse(synthetic(g,mode,ns),g,mode)
 return dict(x,guard_ns=LIMIT,outer_ns=LIMIT,rss=100,hwm=100,aggregate_rss=100)
def reject(fn):
 try:fn()
 except (AssertionError,ValueError):return
 raise AssertionError('accepted mutant')
def selftest():
 r=model();passes=rejects=0
 for g in range(len(GROUPS)):
  for mode in ('old','seam'):
   raw=synthetic(g,mode);parse(raw,g,mode);passes+=1
   ls=raw.decode().splitlines();f=ls[1].split()
   for k,val in ((4,'0'),(5,str(int(f[4])-1)),(6,str(int(f[5])-1)),(7,'0'),(8,'0'),(9,'18446744073709551616'),(10,f[10].replace(',1,',',0,',1)),(11,f[11][:-4])):
    bad=f.copy();bad[k]=val;reject(lambda:parse(('\n'.join([ls[0],' '.join(bad),*ls[2:]])+'\n').encode(),g,mode));rejects+=1
   reject(lambda:parse(('\n'.join(ls[:-1]+['S0_TIMING_END LIVE_STORES 1'])+'\n').encode(),g,mode));rejects+=1
  arms=[padded(g,m,1) for m in ('old','seam','seam','old')]
  assert compare(arms,g)=={'status':'HOLD_INSUFFICIENT','ratios':None}
  # 30us ensures dense minimum 4096 calls passes 100ms even for ON.
  arms=[padded(g,m,40000 if m=='old' else 30000) for m in ('old','seam','seam','old')]
  assert compare(arms,g)['status']=='PASS_BASELINE_OVERHEAD'
  bad=copy.deepcopy(arms);bad[1]['rss']=106;assert compare(bad,g)['status']=='HOLD_BASELINE_REGRESSION'
  bad=copy.deepcopy(arms);bad[1]['classes'][GROUPS[g][0]]['API']['sampled_p99_ns']=43000;assert compare(bad,g)['status']=='HOLD_BASELINE_REGRESSION'
  flat=[padded(g,m,40000) for m in ('old','seam','seam','old')];assert compare(flat,g)['status']=='PASS_BASELINE_OVERHEAD'
  bad=copy.deepcopy(arms);bad[1]['guard_ns']=1;reject(lambda:compare(bad,g));rejects+=1
  # Any single clock below floor suppresses all ratios for the whole group.
  bad=copy.deepcopy(arms);bad[1]['classes'][GROUPS[g][-1]]['API']['sum_ns']=99_999_999
  assert compare(bad,g)=={'status':'HOLD_INSUFFICIENT','ratios':None}
  # Positive sample floors and API/wall unsampled invariant are unchanged; exercise independently.
  reject(lambda:metrics([2]*SAMPLES,2*SAMPLES+calls(GROUPS[g][0])-SAMPLES-1,calls(GROUPS[g][0])));rejects+=1
  c=GROUPS[g][0]; raw=synthetic(g,'old',2); ls=raw.decode().splitlines(); f=ls[1].split()
  b=base64.b64encode(struct.pack('<II',1,2)*SAMPLES).decode(); f[11]=b
  # Aggregate API and wall equal, sampled wall exceeds sampled API: unsampled API would exceed wall.
  reject(lambda:parse(('\n'.join([ls[0],' '.join(f),*ls[2:]])+'\n').encode(),g,'old'));rejects+=1
  assert sum(calls(i) for i in GROUPS[g])>0
 print(json.dumps({'model':r,'synthetic_accepts':passes,'rejects':rejects,'adequate':3,'short':3,'adverse':6,'flat_no_gain_pass':3,'native':False},sort_keys=True))
if __name__=='__main__':selftest()
