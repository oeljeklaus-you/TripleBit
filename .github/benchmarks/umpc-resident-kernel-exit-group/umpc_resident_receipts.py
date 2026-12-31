"""Pure monotone natural SELECT all-call frequency decoder and exact source fixture oracle."""
import base64,hashlib,json,sys,math
CAP=1048576
LIMIT=175_000_000_000
FLOOR=100_000_000
READY=b'B1_WORKLOAD_READY_V1\n'
ORDERS={'end-to-end':('off','adaptive','adaptive','off'),'incremental':('range','adaptive','adaptive','range')}
MODES=frozenset(('off','range','adaptive'))
GROUPS=((0,1),(2,),(3,),(4,),(5,6),(7,),(8,))
LABELS=('skew-so','full-scan','skew-os','sparse','dense','boundary','alternating','reverse-seed','degree7-8')
COUNTS=(4096,512,4096,131072,16384,4096,4096,4096,4096)
ROWS=(512,8192,512,1,256,1071,2176,512,272)
SIZES=(65536,65536,65536,65536,19919,8704,8528)
TARGETS={0,2}
PLAN=(
 '4,1,0,0,2,0;512,1,0,0,0;8192,8,0,0,0',
 '2,1,0,0,1,1;8192,8,0,0,0;column-scan',
 '4,1,0,0,2,0;512,0,1,0,0;8192,8,0,0,0',
 '4,1,0,0,2,0;1,1,0,0,0;8192,8,0,0,0',
 '4,1,0,0,2,0;16,1,0,0,0;8192,8,0,0,0',
 '4,1,0,0,2,0;32,1,0,0,0;9263,10,0,0,0',
 '4,1,0,0,2,0;256,1,0,0,0;10368,11,0,0,0',
 '4,1,1,0,2,0;8192,8,0,0,0;512,1,0,0,0',
 '4,1,0,0,2,0;64,1,0,0,0;8464,9,0,0,0')
# probe opens/rows in input pattern order; full scan one pattern.
WORK=(((1,512),(512,512)),((1,8192),),((1,512),(512,512)),((1,1),(1,1)),((1,16),(16,256)),((1,32),(32,1071)),((1,256),(256,2176)),((512,512),(1,512)),((1,64),(64,272)))
def need(x):
 if not x:raise ValueError("exact monotone receipt mismatch")
def uint(x):
 need(x.isascii() and x.isdecimal() and (x=='0' or not x.startswith('0')) and len(x)<=20)
 n=int(x);need(n<2**64);return n
def fixture(g):
 e=[]
 if g in (0,1):
  for h in range(8):
   for i in range(4096):
    v=8+h*4096+i;e.extend(((h,i%8,v),(v,(i+1)%8,h)))
  if g==1:e=[(o,p,s) for s,p,o in e]
 elif g==2:e=[(i,i%8,(i+1)%65536) for i in range(65536)]
 elif g==3:e=[(k*128+a,b%8,((k+1)%4)*128+b) for k in range(4) for a in range(128) for b in range(128)]
 elif g==4:
  e=[(0,0,100+k) for k in range(32)]
  e.extend((100+k,1,20000+j) for k in range(32) for j in range(1040 if k==8 else 1))
  e.extend((1000+k,1,22000) for k in range(8192))
  e.extend((1,2,100+k) for k in range(256))
  e.extend((100+k,3,23000+j) for k in range(256) for j in range(16 if k%2 else 1))
  e.extend((1000+k,3,24000) for k in range(8192))
 elif g==5:
  e=[(0,0,k) for k in range(1,8193)]+[(20000+k,1,512-k) for k in range(512)]
 elif g==6:
  e=[(0,0,100+k) for k in range(64)]
  e.extend((100+k,1,23000+j) for k in range(64) for j in range(7 if k%4==1 else 8 if k%4==3 else 1))
  e.extend((1000+k,1,24000) for k in range(8192))
 need(len(e)==len(set(e))==SIZES[g]);return set(e)
def rows_for(g,i,e):
 # Independent set-algebra lexical join, not planner or cursor state.
 if i==1:res={(s,o) for s,p,o in e if p==1}
 else:
  anchor=1 if i==6 else 0;p0=2 if i==6 else 0;p1=3 if i==6 else 1
  incoming=i==2;reverse=i in (2,7)
  keys={s if incoming else o for s,p,o in e if p==p0 and (o if incoming else s)==anchor}
  res={(o,s) if reverse else (s,o) for s,p,o in e if p==p1 and (o if reverse else s) in keys}
 rows=sorted((f'<urn:v:{k}>',f'<urn:v:{v}>') for k,v in res)
 need(len(rows)==ROWS[i]);return rows
def hash_rows(rows):
 h=14695981039346656037
 for row in rows:
  for col in row:
   for b in col.encode()+b'\0':h=((h^b)*1099511628211)&((1<<64)-1)
  h=((h^255)*1099511628211)&((1<<64)-1)
 return h
def gamma_hist(raw,bits,n,k,total):
 need(0<k<=n and 0<bits and len(raw)==(bits+7)//8 and 0<total<=LIMIT)
 if bits%8:need(not raw[-1]&((1<<(8-bits%8))-1))
 pos=0
 def bit():
  nonlocal pos
  need(pos<bits);b=raw[pos//8]>>(7-pos%8)&1;pos+=1;return b
 def number():
  z=0
  while not bit():z+=1;need(z<38)
  v=1
  for _ in range(z):v=(v<<1)|bit()
  return v
 out=[];prev=0;running=0
 for _ in range(k):
  value=prev+number();count=number()
  need(prev<value<=LIMIT and 0<count<=n-len(out) and value*count<=total-running)
  out.extend([value]*count);running+=value*count;prev=value
 need(len(out)==n and running==total and pos==bits);return out
def metrics(v):
 n=len(v);s=sum(v);need(n>0 and s>0)
 return {'n':n,'sum_ns':s,'qps':n*1e9/s,**{f'p{p}_ns':v[(n*p+99)//100-1] for p in (50,95,99)}}
def parse(raw,group,mode):
 need(type(raw) is bytes and 0<len(raw)<=CAP and raw.startswith(READY) and raw.endswith(b'\n') and b'\r' not in raw and all(x==10 or 32<=x<127 for x in raw))
 need(type(group) is int and 0<=group<7 and mode in MODES)
 lines=iter(raw[len(READY):].decode('ascii').splitlines())
 def line(prefix):
  f=next(lines).split(' ');need(f[0]==prefix and all(f));return f[1:]
 need(line('MONO_START')==[str(group),mode,str(SIZES[group])])
 expected=fixture(group);ret={};total_api=total_wall=total_direct=0;payload=0
 for i in GROUPS[group]:
  f=line('MONO_PREFLIGHT');need(len(f)==6 and f[:3]==[str(i),LABELS[i],str(ROWS[i])] and uint(f[3])==hash_rows(rows_for(group,i,expected)) and f[4]==PLAN[i])
  work=[[uint(x) for x in w.split(',')] for w in f[5].split(';')]
  need(len(work)==len(WORK[i]) and all(len(w)==4 and tuple(w[:2])==want and w[2]>0 and w[3]>0 for w,want in zip(work,WORK[i])))
  f=line('MONO_CLASS');need(len(f)==3 and f[:2]==[str(i),str(COUNTS[i])]);direct=uint(f[2]);need(0<direct<LIMIT)
  vals={}
  for kind in ('API','WALL'):
   f=line('MONO_TIME');need(len(f)==7 and f[:3]==[str(i),kind,str(COUNTS[i])])
   k,total,bits=map(uint,f[3:6]);encoded=f[6];need(len(encoded)<=491520)
   b=base64.b64decode(encoded,validate=True);need(base64.b64encode(b).decode()==encoded)
   vals[kind]=gamma_hist(b,bits,COUNTS[i],k,total);payload+=len(encoded)
  # Marginal histograms are exact all-call distributions, not chronology.
  # Actual helper checks each nested invocation; sorted dominance is an
  # independent necessary distribution consistency witness.
  need(all(a<=w for a,w in zip(vals['API'],vals['WALL'])) and sum(vals['API'])<=sum(vals['WALL'])<=direct)
  total_api+=sum(vals['API']);total_wall+=sum(vals['WALL']);total_direct+=direct
  ret[i]={'label':LABELS[i],'end_to_end_target':i in TARGETS,'rows':ROWS[i],'plan':PLAN[i],'work':work,
   'API':metrics(vals['API']),'WALL':metrics(vals['WALL']),'DIRECT':{'n':COUNTS[i],'sum_ns':direct,'qps':COUNTS[i]*1e9/direct}}
 f=line('MONO_END');need(len(f)==2 and f[0]=='LIVE_STORE');whole=uint(f[1]);need(next(lines,None) is None and 0<total_api<=total_wall<=total_direct<=whole<LIMIT)
 need(len(raw)-payload<=8192)
 return {'mode':mode,'group':group,'classes':ret,'native_whole_ns':whole,'store_retained_at_exit':True,'measured_intervals_sum_ns':total_direct,'exact_all_call_marginal_histograms':True}
def decide(arms,group,comparison):
 need(comparison in ORDERS and len(arms)==4 and tuple(x['mode'] for x in arms)==ORDERS[comparison] and all(x['group']==group for x in arms))
 targets=TARGETS if comparison=='end-to-end' else set()
 out={};hold=False
 for i in GROUPS[group]:
  cs=[a['classes'][i] for a in arms];need(all(x['work']==cs[0]['work'] and x['rows']==ROWS[i] for x in cs))
  adequate=all(x[k]['sum_ns']>=FLOOR for x in cs for k in ('API','WALL','DIRECT'))
  pairs=[]
  if adequate:
   for a,b in ((0,1),(3,2)):
    off,on=cs[a],cs[b];target=i in targets
    # QPS gain >=10% target, loss <=5% controls, exact integer sums.
    ok=all((off[k]['sum_ns']*100>=on[k]['sum_ns']*110 if target else off[k]['sum_ns']*100>=on[k]['sum_ns']*95) for k in ('API','WALL','DIRECT'))
    # API and end-to-end wall P95 target decrease>=10%, controls<=5%.
    ok &= all((on[k]['p95_ns']*100<=off[k]['p95_ns']*90 if target else on[k]['p95_ns']*100<=off[k]['p95_ns']*105) for k in ('API','WALL'))
    ok &= all(on[k][p]*100<=off[k][p]*105 for k in ('API','WALL') for p in ('p50_ns','p99_ns'))
    pairs.append({'off':a,'on':b,'pass':bool(ok)})
  good=adequate and all(x['pass'] for x in pairs);hold |= not good
  out[i]={'adequate':adequate,'target':i in targets,'pairs':pairs,'pass':bool(good)}
 # The protected outer controller must independently add stopped-child
 # RSS/HWM and aggregate paired <=5% decisions, plus actual guard/UTC.
 return {'comparison':comparison,'classes':out,'query_only_pass':not hold,'requires_external_memory_guard':True,'performance_claim':False}
if __name__=='__main__':
 mode,group,path=sys.argv[1:]
 print(json.dumps(parse(open(path,'rb').read(),int(group),mode),sort_keys=True))
