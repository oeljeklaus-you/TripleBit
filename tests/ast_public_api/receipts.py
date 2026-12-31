"""Fixed public parse+SELECT private memo receipt; pure only, no native runner."""
import json,re,hashlib,sys,pathlib,functools,copy
from collections import defaultdict,Counter
READY=b'B1_WORKLOAD_READY_V1\n'
CAP=1048576
LIMIT=175_000_000_000
FLOOR=100_000_000
MAX_CALL=10_000_000_000
WARM=256
LONG=131072
CYCLES=61440
COUNTS=(LONG,)*5+(16384,16384,CYCLES*3)
TARGETS={0,4}
LABELS=('repeat','alternate','zipf','unique','sparse','dense','skew','read-after-write')
MODES=('OFF','ON','ON','OFF')
MASK=2**64-1
def v(n):return f'<urn:ast:v{n:06d}>'
def p(n):return f'<urn:ast:p{n}>'
def need(x):
 if not x:raise ValueError('exact AST API receipt mismatch')
def fixture(g):
 if g<4:e=[(i,0,8+i) for i in range(8)]
 elif g==4:e=[(i,i%8,(i+1)%8192) for i in range(8192)]
 elif g==5:e=[(layer*64+a,b%8,(1-layer)*64+b) for layer in range(2) for a in range(64) for b in range(64)]
 elif g==6:e=[(s,p,o) for h in range(8) for i in range(512) for s,p,o in ((h,i%8,8+h*512+i),(8+h*512+i,(i+1)%8,h))]
 else:e=[]
 need(len(e)==len(set(e))== (8 if g<4 else 8192 if g<7 else 0));return e
def trace(g,n):
 state=0x625fd1b7
 for i in range(WARM+n):
  if g==1:k=i%2
  elif g==2:
   state^=(state<<13)&0xffffffff;state^=state>>17;state^=(state<<5)&0xffffffff
   r=state%255
   for k,w in enumerate((128,64,32,16,8,4,2,1)):
    if r<w:break
    r-=w
  elif g==3:k=i
  else:k=0
  yield k
def fnv(h,raw):
 for c in raw:h=((h^c)*1099511628211)&MASK
 return h
def row_wire(rows):
 return b''.join(b''.join(c.encode('ascii')+b'\0' for c in row)+b'\xff' for row in rows)+b'\xfe'
@functools.lru_cache(maxsize=8)
def expected(g):
 e=fixture(g);n=COUNTS[g];h=14695981039346656037;row_count=0;version=changes=0
 if g<7:
  keys=list(trace(g,n));timed=keys[WARM:];hits=sum(keys[i]==keys[i-1] for i in range(WARM,len(keys)))
  all_hits=sum(keys[i]==keys[i-1] for i in range(1,len(keys)))
  if g>=4:
   adj=defaultdict(list)
   for s,p,o in e:adj[s,p].append(o)
   r=sorted((v(m),v(x)) for m in adj[0,0] for x in adj[m,1])
   need(len(r)=={4:1,5:64,6:64}[g])
   wires={0:row_wire(r)};rows_per=len(r)
  else:
   wires={k:row_wire([(v(8+k),)]) for k in range(8)};rows_per=1
  for k in timed:
   h=fnv(h,wires[0 if g==3 else k]);row_count+=rows_per
  diag=[len(keys),all_hits,len(keys)-all_hits,len(keys)-all_hits,len(keys)-all_hits-1]
  counts=[n,0,0,0]
  extra={'timed_hits':hits,'timed_misses':n-hits,'timed_key_histogram':{str(k):n for k,n in sorted(Counter(timed).items())} if g==2 else None}
 else:
  state=False;all_updates=0
  for i in range(WARM+CYCLES):
   target=i%4<2;changed=target!=state;state=target;version+=changed;all_updates+=changed
   if i>=WARM:
    changes+=changed
    h=fnv(h,version.to_bytes(8,'little')+int(changed and target).to_bytes(8,'little')+int(changed and not target).to_bytes(8,'little'))
    w=row_wire([(v(8),)] if target else [])
    h=fnv(h,w);h=fnv(h,w);row_count+=2*target
  need(version==30848 and changes==30720 and not state)
  total=WARM+CYCLES;diag=[2*total,total,total,total,total-1]
  counts=[30720,30720,CYCLES,CYCLES];extra={'timed_hits':CYCLES,'timed_misses':CYCLES,'timed_key_histogram':None}
 need(sum(counts)==n)
 return {'group':g,'label':LABELS[g],'trips':len(e),'samples':n,'warmups':WARM if g<7 else WARM*3,'category_counts':counts,'digest':str(h),'version':version,'rows':row_count,'changes':changes,'target':g in TARGETS,'diag_expected':diag,**extra,'raw_upper':n*5+65536}
def model():
 # All values are exact ints/strings; generator output must never pass through floating-point JSON.
 return {'kind':'ast-public-api-memo-fixed-v1','source':'d9f07e96d0e9422614f5dd3d222c769992e588a3','scope':'public parse+SELECT callback materialization and private eager stage; no CLI, deadline, transport, HTTP or durable claim','arms':list(MODES),'floor_ns':FLOOR,'target_gain_pct':10,'adverse_pct':5,'classes':[expected(g) for g in range(8)],'output_cap':CAP,'native':False}
def uint(x):
 need(re.fullmatch(r'0|[1-9][0-9]{0,19}',x) is not None)
 k=int(x);need(k<=MASK);return k
def decode(raw,n):
 need(type(raw) is bytes and 0<n<=CYCLES*3 and 0<len(raw)<=n*5)
 out=[];pos=0
 while len(out)<n:
  val=0
  for i in range(5):
   need(pos<len(raw));b=raw[pos];pos+=1;val|=(b&127)<<(7*i)
   if b<128:
    need((i==0 or b!=0) and 0<val<=MAX_CALL);out.append(val);break
  else:raise ValueError('overlong raw duration')
 need(pos==len(raw));return out
def categories(g):
 if g<7:return [0]*COUNTS[g]
 return [cat for i in range(CYCLES) for cat in (i%2,2,3)]
def metrics(vals):
 n=len(vals);need(n>0)
 vals=sorted(vals);s=sum(vals)
 return {'calls':n,'sum_ns':s,'qps':n*1e9/s,**{f'p{p}_ns':vals[(n*p+99)//100-1] for p in (50,95,99)}}
def parse(raw,g,mode,plan):
 need(type(g) is int and 0<=g<8 and mode in MODES and type(raw) is bytes and raw.startswith(READY) and len(raw)<=CAP)
 head,sep,tail=raw[len(READY):].partition(b'\n');need(sep and len(head)<=4096)
 f=head.decode('ascii').split(' ');need(len(f)==15 and f[:3]==['AST_API_V1',str(g),mode])
 n,warm,s0,s1,s2,s3,direct,digest,version,rows,changes,size=map(uint,f[3:]); ex=plan['classes'][g]
 need((n,warm,str(digest),version,rows,changes)==(ex['samples'],ex['warmups'],ex['digest'],ex['version'],ex['rows'],ex['changes']))
 need(size<=921600 and tail[size:]==b'\nAST_API_PASS\n' and len(tail)>=size)
 ds=decode(tail[:size],n);cat=categories(g);need(len(cat)==n)
 vals=[[x for x,k in zip(ds,cat) if k==i] for i in range(4)]
 need([len(x) for x in vals]==ex['category_counts'] and [sum(x) for x in vals]==[s0,s1,s2,s3])
 need(0<sum(ds)<=direct<LIMIT and len(raw)-size<=65536)
 return {'group':g,'mode':mode,'categories':{str(i):metrics(x) for i,x in enumerate(vals) if x},'direct_ns':direct,'calls':n,'native_sum_ns':sum(ds),'row_count':rows,'version':version,'changes':changes,'digest':str(digest)}
def compare(arms,g):
 need([x['mode'] for x in arms]==list(MODES) and all(x['group']==g and x['calls']==COUNTS[g] for x in arms))
 need(all(0<x['native_sum_ns']<=x['direct_ns']<=x['guard_ns']<=x['outer_ns']<180_000_000_000 and type(x['aggregate_rss']) is int and 0<x['aggregate_rss']<=1073741824 for x in arms))
 need(sum(x['outer_ns'] for x in arms)<720_000_000_000)
 for x in arms:
  need(set(x['categories'])==set(arms[0]['categories']) and all(x[k]==arms[0][k] for k in ('digest','row_count','version','changes')))
 if not all(x['direct_ns']>=FLOOR and all(c['sum_ns']>=FLOOR for c in x['categories'].values()) for x in arms):return {'status':'HOLD_INADEQUATE','pairs':[]}
 pair=[];adverse=False;target=True
 for old,new in ((arms[0],arms[1]),(arms[3],arms[2])):
  records={}
  for k,a in old['categories'].items():
   b=new['categories'][k];need(a['calls']==b['calls'])
   adverse |= a['sum_ns']*100<b['sum_ns']*95 or any(b[p]*100>a[p]*105 for p in ('p50_ns','p95_ns','p99_ns'))
   if g in TARGETS:target &= a['sum_ns']*100>=b['sum_ns']*110 and b['p95_ns']*100<=a['p95_ns']*90
   records[k]={'qps_ratio':a['sum_ns']/b['sum_ns'],**{p:b[p]/a[p] for p in ('p50_ns','p95_ns','p99_ns')}}
  adverse|=old['direct_ns']*100<new['direct_ns']*95 or new['aggregate_rss']*100>old['aggregate_rss']*105
  pair.append({'categories':records,'direct_qps_ratio':old['direct_ns']/new['direct_ns'],'aggregate_rss_ratio':new['aggregate_rss']/old['aggregate_rss']})
 return {'status':'HOLD_ADVERSE' if adverse else 'HOLD_TARGET' if not target else 'REVIEW_ONLY','pairs':pair,'scope':'private memo on public parse+SELECT; not CLI/transport/default'}
def uleb(x):
 need(0<x<=MAX_CALL);b=bytearray()
 while x>=128:b.append((x&127)|128);x>>=7
 b.append(x);return bytes(b)
def synthetic(g,mode,plan,value):
 ex=plan['classes'][g];n=ex['samples'];wire=uleb(value)*n
 sums=[value*c for c in ex['category_counts']]
 head=['AST_API_V1',str(g),mode,str(n),str(ex['warmups']),*map(str,sums),str(n*value+1),ex['digest'],str(ex['version']),str(ex['rows']),str(ex['changes']),str(len(wire))]
 return READY+(' '.join(head)+'\n').encode()+wire+b'\nAST_API_PASS\n'
def selftest(plan):
 # Synthetic duration wires only; never native. Every fixed category known.
 rejects=0
 need(plan==model())
 for g in range(8):
  for modes in (MODES,):
   arms=[]
   for mode in modes:
    value=4000 if mode=='OFF' or g not in TARGETS else 3000
    a=parse(synthetic(g,mode,plan,value),g,mode,plan);a.update(guard_ns=2_000_000_000,outer_ns=3_000_000_000,aggregate_rss=100)
    arms.append(a)
   # Some C5/6 samples with 4000ns deliberately below 100ms, use fixed larger pure number for adequate case.
   short=compare(arms,g)
   if g in (5,6):need(short['status']=='HOLD_INADEQUATE')
   else:need(short['status']=='REVIEW_ONLY')
   adeq=[]
   for mode in modes:
    value=20000 if mode=='OFF' or g not in TARGETS else 15000
    a=parse(synthetic(g,mode,plan,value),g,mode,plan);a.update(guard_ns=16_000_000_000,outer_ns=20_000_000_000,aggregate_rss=100);adeq.append(a)
   need(compare(adeq,g)['status']=='REVIEW_ONLY')
   bad=copy.deepcopy(adeq);bad[1]['aggregate_rss']=106;need(compare(bad,g)['status']=='HOLD_ADVERSE')
   bad=copy.deepcopy(adeq);k=next(iter(bad[1]['categories']));bad[1]['categories'][k]['p99_ns']=bad[0]['categories'][k]['p99_ns']*106//100;need(compare(bad,g)['status']=='HOLD_ADVERSE')
  raw=synthetic(g,'OFF',plan,1000)
  for mutant in (raw+b'x',raw.replace(b'AST_API_V1',b'AST_IPA_V1',1),raw.replace(b'AST_API_PASS',b'AST_API_FAIL',1),raw.replace(b'OFF',b'ON',1)):
   try:parse(mutant,g,'OFF',plan)
   except (ValueError,UnicodeError):rejects+=1
   else:raise AssertionError('malformed raw accepted')
 for x,n in ((b'\x00',1),(b'\x81\x00',1),(b'\x80'*5,1),(b'\x01\x01',1),(b'\xff\xff\xff\xff\x7f',1)):
  try:decode(x,n)
  except ValueError:rejects+=1
  else:raise AssertionError('malformed ULEB accepted')
 return {'synthetic_only':True,'groups':8,'mutants_rejected':rejects,'native':False}
if __name__=='__main__':
 cmd=sys.argv[1]
 if cmd=='model':print(json.dumps(model(),sort_keys=True,separators=(',',':')))
 elif cmd=='selftest':print(json.dumps(selftest(json.loads(pathlib.Path(sys.argv[2]).read_text())),sort_keys=True))
 else:raise SystemExit('fixed model/selftest only')
