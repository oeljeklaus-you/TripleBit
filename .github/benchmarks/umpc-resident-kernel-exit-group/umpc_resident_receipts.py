"""RootSeedReuse fixed prospective receipt, complete individual timings; no native."""
import base64,copy,json,re
CAP=1048576
LIMIT=175_000_000_000
READY=b'B1_WORKLOAD_READY_V1\n'
# label,k,width,requested,route,seed,calls,dense,skew,target
CASES=(
 ('chain-2',2,1,2,6,None,32768,False,False,False),
 ('chain-7',7,1,2,5,0,32768,False,False,True),
 ('chain-8',8,1,2,5,0,32768,False,False,True),
 ('chain-16',16,1,2,5,0,32768,False,False,True),
 ('chain-32',32,1,2,5,0,32768,False,False,True),
 ('chain-33',33,1,2,5,0,32768,False,False,True),
 ('skew',32,1,2,5,1,32768,False,True,True),
 ('indexed',8,1,2,4,1,32768,False,False,True),
 ('dense',8,2,2,5,0,2048,True,False,True),
 ('worker1',8,1,1,5,0,32768,False,False,False),
 ('old-pin',8,1,2,5,0,32768,False,False,True),
 ('new-pin',8,2,2,5,0,32768,False,False,True),
 ('distinct',8,1,2,5,0,16384,False,False,False),
 ('limit1',8,1,2,5,0,16384,False,False,False),
 ('offset1',8,1,2,5,0,16384,False,False,False),
 ('ask',8,1,2,5,0,16384,False,False,False),
 ('missing',8,1,2,0,None,16384,False,False,False),
 ('zero-first',8,1,2,5,None,16384,False,False,False),
 ('zero-last',8,1,2,5,None,16384,False,False,False),
 ('disjoint',8,1,2,5,0,16384,False,False,False),
)
GROUPS=((0,1),(2,3),(4,5),(6,7),(8,9),(10,11),(12,13,14,15),(16,17,18,19))
def calls(c):return CASES[c][6]
def vertex(i,l=0):return f'<urn:upc:v:{i}:{l}>'
def rows(c):
 _,k,w,_,_,_,_,dense,_,_=CASES[c]
 if c==7:return [(vertex(0),)]
 if c==15:return [('true',)]
 if c==14 or c>=16:return []
 if not dense:return [(vertex(k,j),vertex(0,j),vertex(0,j)) for j in range(w)]
 return [tuple(vertex(i,(mask>>(k-i))&1) for i in range(k+1)) for mask in range(1<<(k+1))]
def digest(c):
 h=14695981039346656037
 for row in sorted(rows(c)):
  for col in row:
   for b in col.encode('ascii')+b'\0':h=((h^b)*1099511628211)&((1<<64)-1)
  h=((h^255)*1099511628211)&((1<<64)-1)
 return h
def triples(c):
 _,k,w,_,_,_,_,d,s,_=CASES[c]
 return 39 if c==7 else 9 if c in (17,18) else k*(w*w if d else w)+(31 if s else 0)
def plan(c):
 _,_,_,_,route,seed,*_=CASES[c]
 return f'{route},{0 if c==16 else 1},{"-" if seed is None else seed},-'
def integer(s):
 assert re.fullmatch(r'0|[1-9][0-9]{0,19}',s)
 x=int(s);assert x<=2**64-1
 return x
def leb(x):
 assert type(x) is int and 0<x<=10**10
 out=bytearray()
 while x>=128:out.append((x&127)|128);x>>=7
 out.append(x)
 return bytes(out)
def decode(s,n):
 raw=base64.b64decode(s,validate=True);assert base64.b64encode(raw).decode()==s and n<=len(raw)<=n*5
 out=[];p=0
 while p<len(raw):
  start=p;v=0
  for i in range(5):
   assert p<len(raw)
   b=raw[p];p+=1;v|=(b&127)<<(7*i)
   if not b&128:break
  else:raise AssertionError('unterminated')
  assert 0<v<=10**10 and raw[start:p]==leb(v)
  out.append(v);assert len(out)<=n
 assert len(out)==n
 return out
def metrics(v,total,n):
 assert len(v)==n and sum(v)==total<=LIMIT
 o=sorted(v)
 return {'calls':n,'sum_ns':total,'qps':n*10**9/total,**{f'p{p}_ns':o[(n*p+99)//100-1] for p in (50,95,99)}}
def parse(raw,g,mode):
 assert type(g) is int and 0<=g<len(GROUPS) and mode in ('off','on') and type(raw) is bytes and 0<len(raw)+len(READY)<=CAP
 assert raw.endswith(b'\n') and b'\r' not in raw
 lines=raw.decode('ascii').split('\n')[:-1];ids=GROUPS[g];assert len(lines)==len(ids)+2 and lines[0]==f'RSR_TIMING_START {g} {mode}'
 out={};direct=api=wall=0
 for line,c in zip(lines[1:-1],ids):
  f=line.split(' ');n=calls(c);assert len(f)==12 and f[:3]==['RSR_TIMING_CLASS',str(c),str(n)]
  a,w,d=map(integer,f[3:6]);assert 0<a<=w<=d<=LIMIT
  assert f[6:10]==[str(triples(c)),str(len(rows(c))),str(digest(c)),plan(c)]
  aa,ww=decode(f[10],n),decode(f[11],n);assert all(x<=y for x,y in zip(aa,ww))
  out[c]={'API':metrics(aa,a,n),'WALL':metrics(ww,w,n),'DIRECT':{'calls':n,'sum_ns':d,'qps':n*10**9/d},'plan':plan(c),'rows':len(rows(c)),'digest':digest(c)}
  api+=a;wall+=w;direct+=d
 f=lines[-1].split(' ');assert len(f)==3 and f[:2]==['RSR_TIMING_END','LIVE_STORES'];whole=integer(f[2])
 assert 0<api<=wall<=direct<=whole<=LIMIT
 return {'group':g,'mode':mode,'classes':out,'native_whole_ns':whole}
def compare(arms,g):
 assert [x['mode'] for x in arms]==['off','on','on','off'] and all(x['group']==g and set(x['classes'])==set(GROUPS[g]) for x in arms)
 for x in arms:
  assert type(x['outer_ns']) is int and type(x['guard_ns']) is int and x['native_whole_ns']<=x['guard_ns']<=x['outer_ns']<=180_000_000_000
  assert all(type(x[k]) is int and x[k]>0 for k in ('rss','hwm','aggregate_rss'))
  assert sum(x['classes'][c]['DIRECT']['sum_ns'] for c in GROUPS[g])<=x['native_whole_ns']
  for c in GROUPS[g]:
   q=x['classes'][c];assert (q['plan'],q['rows'],q['digest'])==(plan(c),len(rows(c)),digest(c)) and all(q[k]['calls']==calls(c) for k in ('API','WALL','DIRECT'))
 if not all(x['classes'][c][k]['sum_ns']>=100_000_000 for x in arms for c in GROUPS[g] for k in ('API','WALL','DIRECT')):return {'status':'HOLD_INSUFFICIENT','ratios':None}
 pairs=[];adverse=False;target=True
 for old,new in ((arms[0],arms[1]),(arms[3],arms[2])):
  records={}
  for c in GROUPS[g]:
   records[c]={}
   for clock in ('API','WALL','DIRECT'):
    a,b=old['classes'][c][clock],new['classes'][c][clock]
    q=a['sum_ns']/b['sum_ns'];tails={k:b[k]/a[k] for k in ('p50_ns','p95_ns','p99_ns')} if clock!='DIRECT' else {}
    adverse|=a['sum_ns']*100<b['sum_ns']*95 or any(b[k]*100>a[k]*105 for k in tails)
    if CASES[c][-1]:target&=a['sum_ns']*100>=b['sum_ns']*110 and (clock=='DIRECT' or b['p95_ns']*100<=a['p95_ns']*90)
    records[c][clock]={'qps_ratio':q,**tails}
  memory={}
  for k in ('rss','hwm','aggregate_rss'):
   a,b=old[k],new[k];adverse|=b*100>a*105;memory[k]=b/a
  whole={k:new[k]/old[k] for k in ('native_whole_ns','guard_ns','outer_ns')}
  adverse|=any(new[k]*100>old[k]*105 for k in whole)
  pairs.append({'classes':records,'memory':memory,'whole_diagnostic':whole})
 return {'status':'HOLD_ADVERSE' if adverse else 'HOLD_TARGET' if not target else 'REVIEW_ONLY','pairs':pairs,'tail_scope':'complete full individual API and WALL durations, nearest-rank'}
def model():
 bounds=[]
 for g,ids in enumerate(GROUPS):
  n=sum(calls(c) for c in ids);bound=8*((n*5+2)//3)+8192;assert n<=65536 and bound<=CAP;bounds.append(bound)
 assert sorted(c for ids in GROUPS for c in ids)==list(range(len(CASES)))
 return {'cases':[dict(zip(('label','k','width','requested_workers','natural_route','seed','calls','dense','skew','target'),r))|{'id':c,'rows':len(rows(c)),'triples':triples(c),'digest':digest(c),'plan':plan(c)} for c,r in enumerate(CASES)],'groups':[{'id':g,'calls':[(c,calls(c)) for c in ids],'raw_bound':bounds[g]} for g,ids in enumerate(GROUPS)],'native':False,'donor':False,'persisted_reload_timing':False,'actual_contention_timing':False,'tail_scope':'full individual API and WALL durations'}
def synthetic(g,mode,v=60000):
 lines=[f'RSR_TIMING_START {g} {mode}'];total=0
 for c in GROUPS[g]:
  n=calls(c);t=n*v;total+=t+1;enc=base64.b64encode(leb(v)*n).decode()
  lines.append(f'RSR_TIMING_CLASS {c} {n} {t} {t} {t+1} {triples(c)} {len(rows(c))} {digest(c)} {plan(c)} {enc} {enc}')
 lines.append(f'RSR_TIMING_END LIVE_STORES {total}')
 return ('\n'.join(lines)+'\n').encode()
def padded(g,mode,v):
 x=parse(synthetic(g,mode,v),g,mode)
 return dict(x,guard_ns=LIMIT,outer_ns=LIMIT,rss=100,hwm=100,aggregate_rss=100)
def reject(fn):
 try:fn()
 except (AssertionError,ValueError):return
 raise AssertionError('accepted mutant')
def selftest():
 r=model();ok=bad=0
 for g in range(8):
  for mode in ('off','on'):
   raw=synthetic(g,mode);parse(raw,g,mode);ok+=1
   ls=raw.decode().splitlines();f=ls[1].split()
   for k,val in ((3,'0'),(4,str(int(f[3])-1)),(5,str(int(f[4])-1)),(6,'0'),(7,'999'),(8,'18446744073709551616'),(9,'7,8,-,-'),(10,f[10][:-4]),(11,'gAA=')):
    z=f.copy();z[k]=val;reject(lambda:parse(('\n'.join([ls[0],' '.join(z),*ls[2:]])+'\n').encode(),g,mode));bad+=1
   reject(lambda:parse(('\n'.join(ls[:-1]+['RSR_TIMING_END LIVE_STORES 1'])+'\n').encode(),g,mode));bad+=1
  assert compare([padded(g,m,1) for m in ('off','on','on','off')],g)=={'status':'HOLD_INSUFFICIENT','ratios':None}
  arms=[padded(g,m,80000 if m=='off' else 60000) for m in ('off','on','on','off')]
  assert compare(arms,g)['status']=='REVIEW_ONLY'
  altered=copy.deepcopy(arms);altered[1]['rss']=106;assert compare(altered,g)['status']=='HOLD_ADVERSE'
  altered=copy.deepcopy(arms);altered[1]['classes'][GROUPS[g][0]]['API']['p99_ns']=85000;assert compare(altered,g)['status']=='HOLD_ADVERSE'
  expected='HOLD_TARGET' if any(CASES[c][-1] for c in GROUPS[g]) else 'REVIEW_ONLY'
  assert compare([padded(g,m,80000) for m in ('off','on','on','off')],g)['status']==expected
 print(f'RSR pure {ok} valid {bad} malformed, 8 adequate/8 short/16 adverse/8 target-or-controls; native false')
if __name__=='__main__':selftest()
