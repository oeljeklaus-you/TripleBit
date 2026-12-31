"""HARD source-only B1 x MCS exact lexical model and receipt parser.
No OS, native/compiler, timing, ref, or launch authority.
"""
import hashlib,json,functools,struct
CAP=65536
U64=(1<<64)-1
ROLES={(b,m) for b in (0,1) for m in (0,1)}
def need(x,w):
 if not x:raise ValueError(w)
def iri(name):return '<urn:b1m:'+name+'>'
def slot(name,i):return iri(f'{name}{i:04d}')
def number(i):return f'"{i}"^^<http://www.w3.org/2001/XMLSchema#integer>'
a,p,q,r=map(iri,('a','p','q','r'))
def checksum(bag):
 # Compact FNV-1a receipt, not cryptographic or an exact equality substitute.
 # Native compares entire lexical bags; receiver independently regenerates them.
 h=14695981039346656037
 def feed(buf):
  nonlocal h
  for x in buf:h=((h^x)*1099511628211)&U64
 def word(n):feed(struct.pack('<Q',n))
 word(len(bag))
 for row in bag:
  word(len(row))
  for term in row:
   b=term.encode('ascii');word(len(b));feed(b)
 return f'{h:016x}'
def ordered_seed():
 out=[]
 for i in range(4096):
  out.extend([(slot('s',i),a,slot('alt',i)),(slot('s',i),p,slot('o',i))])
  if i<512:out.extend([(slot('s',i),q,number(7) if i==7 else slot('q',i)),(slot('o',i),r,slot('r',i))])
 out.extend((slot('x',i),a,slot('y',i)) for i in range(2048))
 return out
def ops():
 old=(slot('s',511),p,slot('o',511));new=(slot('s',512),p,slot('alt',511))
 c=(slot('s',1023),p,slot('o',1023));d=(slot('s',1025),p,slot('alt',1025))
 return [(None,(slot('x',0),a,slot('y',1))),
  (old,new),(new,old),(c,d),(d,c),
  ((slot('s',123),p,slot('alt',123)),(slot('s',0),p,slot('o',0))),
  ((slot('s',0),p,slot('o',0)),(slot('s',0),p,iri('fresh'))),
  ((slot('s',1),p,slot('o',1)),(slot('s',1),p,number(7))),
  ((slot('s',2),p,slot('o',2)),None),(old,new)]
def direction_plan(rows,old,new,ids,rev):
 # Pure source-derived B1 rank admission only. Native diagnostic not present.
 pair=lambda t:(ids[t[2]],ids[t[0]]) if rev else (ids[t[0]],ids[t[2]])
 ordered=sorted(map(pair,rows));blocks=[ordered[i:i+1024] for i in range(0,len(ordered),1024)]
 x,y=pair(old),pair(new)
 candidates=lambda z:[i for i,t in enumerate(blocks) if t[0][0]<=z[0]<=t[-1][0]]
 first,second=candidates(x),candidates(y)
 if len(first)!=1 or len(second)>1:return 'key-span'
 i=first[0]
 if x not in blocks[i] or y in blocks[i]:return 'missing-or-duplicate'
 replace=sorted(set(blocks[i])-{x}|{y})
 if len(replace)!=len(blocks[i]) or (i and blocks[i-1][-1]>=replace[0]) or (i+1<len(blocks) and replace[-1]>=blocks[i+1][0]):return 'neighbor-rank'
 assert [v for j,t in enumerate(blocks) for v in (replace if j==i else t)]==sorted(set(ordered)-{x}|{y})
 return f'block{i}'
def predicted(rs,ids,frozen,old,new):
 if not frozen:return 'unfrozen-base'
 if old is None or new is None:return 'one-op'
 if not all(t.startswith('<') and t.endswith('>') for t in old+new):return 'non-iri'
 if not all(t in ids for t in old+new):return 'novel-term'
 rows={t for t in rs if t[1]==old[1]}
 if old[1]!=new[1] or old==new:return 'different-predicate-or-identical'
 if not 4096<=len(rows)<=65536:return 'bucket-size'
 z=[direction_plan(rows,old,new,ids,k) for k in (False,True)]
 return 'admit-'+z[0]+'-'+z[1] if all(t.startswith('block') for t in z) else 'fallback-'+z[0]+'-'+z[1]
def scene(rs):
 out={'triples':len(rs),'graph_checksum':checksum(sorted(rs)),'joins':[]}
 pp=[t for t in rs if t[1]==p]
 assert len(pp) in (4095,4096)
 for ori,pred in enumerate((q,r)):
  other={}
  for h,k,b in rs:
   if k==pred:other.setdefault(h,[]).append(b)
  assert sum(map(len,other.values()))==512
  idx=0 if ori==0 else 2
  joined=sorted((t[idx],t[2-idx],v) for t in pp for v in other.get(t[idx],[]))
  c=len(joined);leaves=len({x[1] for x in joined});hubs=len({x[0] for x in joined})
  assert c>0 and c==leaves==hubs
  out['joins'].append({'rows':c,'checksum':checksum(joined),'values':[c,c,c,c,leaves,hubs]})
 return out
@functools.lru_cache(maxsize=1)
def spec():
 order=ordered_seed();rs=set(order);ids={}
 for t in order:
  for x in t:
   if x not in ids:ids[x]=len(ids)+1
 assert len(order)==len(rs)==11264 and len(ids)+1==17413
 scenes=[scene(rs)];stages=[];frozen=False
 for i,(old,new) in enumerate(ops(),1):
  prediction=predicted(rs,ids,frozen,old,new)
  deleted=int(old in rs);inserted=int(new is not None and new not in (rs-{old}))
  if old in rs:rs.remove(old)
  if new is not None:
   for x in new:
    if x not in ids:ids[x]=len(ids)+1
   rs.add(new)
  if deleted or inserted:frozen=True
  stages.append({'index':i,'deleted':deleted,'inserted':inserted,'triples':len(rs),'dictionary_slots':len(ids)+1,'source_predicted_b1_on':prediction})
  scenes.append(scene(rs))
 assert [x['index'] for x in stages if x['source_predicted_b1_on'].startswith('admit-')]==[2,3]
 assert [(x['joins'][0]['rows'],x['joins'][1]['rows']) for x in scenes]==[(512,512),(512,512),(511,511),(512,512),(512,512),(512,512),(512,512),(512,511),(512,510),(511,509),(510,508)]
 assert [s['source_predicted_b1_on'] for s in stages]==['unfrozen-base','admit-block0-block0','admit-block0-block0','fallback-neighbor-rank-neighbor-rank','fallback-neighbor-rank-neighbor-rank','fallback-missing-or-duplicate-missing-or-duplicate','novel-term','non-iri','one-op','bucket-size']
 return {'scenes':scenes,'stages':stages,'seed_slots':17413,'snapshot_count':11,'generation_reads':22,'count_receipts':264,'join_bag_receipts':44,'full_graph_bag_receipts':32,'stage_receipts':10,'source_predicted_not_instrumented':True}
def numeric(tok):
 need(all(x.isascii() and x.isdecimal() and 0<len(x)<=20 and str(int(x))==x and int(x)<=U64 for x in tok),'canonical uint64')
 return tuple(map(int,tok))
def parse(raw,b1,mcs):
 need(type(raw) is bytes and 0<len(raw)<=CAP and raw.endswith(b'\n'),'bounded canonical stdout')
 need(type(b1) is int and type(mcs) is int and (b1,mcs) in ROLES,'exact supported role')
 lines=raw[:-1].decode('ascii','strict').split('\n')
 need(len(lines)==352 and lines[-1]==f'B1M_TERMINAL {b1} {mcs} 10 11 32 44 264 1','exact closed inventory')
 d=spec();result=[];i=serial=0
 def take():
  nonlocal i
  need(i<len(lines)-1,'bounded exact record');x=lines[i];i+=1;return x
 def graph(g):
  nonlocal serial
  s=d['scenes'][g]
  need(take()==f"B1M_GRAPH {serial} {g} {s['triples']} {s['graph_checksum']}",'exact full typed graph checksum/size receipt');serial+=1
 def visit(v):
  s=d['scenes'][v%11]
  for ori,j in enumerate(s['joins']):
   count=j['rows']
   need(take()==f"B1M_BAG {v} {ori} {count} {j['checksum']}",'exact ordinary joined lexical bag checksum/size receipt')
   for k,val in enumerate(j['values']):
    tok=take().split(' ')
    need(tok[:4]==['B1M_COUNT',str(v),str(ori),str(k)] and len(tok)==18,'exact query ordinal/shape')
    row=numeric(tok[4:]);value,rp,rr,sub,br,inputs,groups,opens,scanned,chunks,decoded,dr,dh,batches=row
    route=2*mcs if k<3 else 1 if k==3 else 0
    need((value,rp,rr)==(val,route,route),'typed scalar and exact natural route')
    need(min(opens,scanned,chunks,decoded)>0 and dr==dh==0,'resident scan evidence')
    expected_batches=count//64+int(count%64!=0) if rr==0 and k<4 else 0
    want=(0,0,count,1,0) if rr==1 else (1,count,count,1,expected_batches)
    need((sub,br,inputs,groups,batches)==want,'closed exact logical and generic count batch receipt')
    result.append(row)
 graph(0);visit(0)
 for g,s in enumerate(d['stages'],1):
  need(take()==f"B1M_STAGE {g} {s['deleted']} {s['inserted']} {s['triples']}",'exact stage delta')
  graph(g-1);graph(g);visit(g)
 need(take()=='B1M_CANCEL 1','exact pre-cancel rejection')
 for g in range(11):graph(g);visit(g+11)
 need(i==351 and serial==32 and len(result)==264,'exact terminal placement')
 need(result[:132]==result[132:],'all retained generations repeat exact profile counters')
 return result
def verify(roles):
 need(type(roles) is dict and set(roles)==ROLES,'exact fixed S2=1 four role packets')
 parsed={r:parse(v,*r) for r,v in roles.items()}
 for mcs in (0,1):need(parsed[(0,mcs)]==parsed[(1,mcs)],'B1 canonical read results and physical counters equivalent for fixed MCS')
 for b in (0,1):
  for i,(off,on) in enumerate(zip(parsed[(b,0)],parsed[(b,1)])):
   k=i%6
   if k<3:need(off[0]==on[0] and off[3:13]==on[3:13],'MCS target exact same logical and physical scan work')
   else:need(off==on,'factor and DISTINCT control exact unchanged')
 return {'status':'PURE_MODEL_OR_FUTURE_RAW_RECEIPT_ONLY','roles':4,'stages':40,'count_receipts':1056,'join_bag_receipts':176,'graph_bag_receipts':128,'retained_generations_per_role':11,'b1_route_telemetry':False,'benchmark':False,'native_authority':False}
def model(b1,mcs):
 # Invented scan values only; graph/join/typed semantics independently exact.
 d=spec();lines=[];serial=0
 def graph(g):
  nonlocal serial
  s=d['scenes'][g];lines.append(f"B1M_GRAPH {serial} {g} {s['triples']} {s['graph_checksum']}");serial+=1
 def visit(v):
  for ori,j in enumerate(d['scenes'][v%11]['joins']):
   c=j['rows'];lines.append(f"B1M_BAG {v} {ori} {c} {j['checksum']}")
   for k,val in enumerate(j['values']):
    rr=2*mcs if k<3 else 1 if k==3 else 0
    row=(val,rr,rr,0 if rr==1 else 1,0 if rr==1 else c,c,1,2,512,2,776,0,0,(c//64+int(c%64!=0)) if rr==0 and k<4 else 0)
    lines.append(f'B1M_COUNT {v} {ori} {k} '+' '.join(map(str,row)))
 graph(0);visit(0)
 for g,s in enumerate(d['stages'],1):
  lines.append(f"B1M_STAGE {g} {s['deleted']} {s['inserted']} {s['triples']}")
  graph(g-1);graph(g);visit(g)
 lines.append('B1M_CANCEL 1')
 for g in range(11):graph(g);visit(g+11)
 lines.append(f'B1M_TERMINAL {b1} {mcs} 10 11 32 44 264 1')
 return ('\n'.join(lines)+'\n').encode('ascii')
def selftest():
 roles={(b,m):model(b,m) for b,m in ROLES};verify(roles)
 x=roles[(1,1)];lines=x.decode().splitlines();n=0
 def replace_line(raw,prefix,field,val):
  out=[]
  for l in raw.decode().splitlines():
   t=l.split(' ')
   if l.startswith(prefix):t[field]=str(val)
   out.append(' '.join(t))
  return ('\n'.join(out)+'\n').encode()
 bad=[x+b'\n',x[:-1],x.replace(b'B1M_TERMINAL 1 1',b'B1M_TERMINAL 0 1'),x.replace(b'B1M_CANCEL 1',b'B1M_CANCEL 0'),replace_line(x,'B1M_GRAPH 0 ',4,'0000000000000000'),replace_line(x,'B1M_GRAPH 31 ',3,1),replace_line(x,'B1M_BAG 0 0 ',4,'0000000000000000'),replace_line(x,'B1M_BAG 21 1 ',3,1),replace_line(x,'B1M_STAGE 2 ',2,0),replace_line(x,'B1M_COUNT 0 0 0 ',4,1),replace_line(x,'B1M_COUNT 0 0 0 ',5,0),replace_line(x,'B1M_COUNT 0 0 0 ',7,0),replace_line(x,'B1M_COUNT 0 0 0 ',17,1),replace_line(x,'B1M_COUNT 0 0 4 ',17,1),replace_line(x,'B1M_COUNT 0 0 0 ',11,0),replace_line(x,'B1M_COUNT 0 0 0 ',15,1),replace_line(x,'B1M_COUNT 0 0 0 ',12,1<<64),replace_line(x,'B1M_COUNT 0 0 0 ',12,'0512'),replace_line(x,'B1M_COUNT 11 0 0 ',12,513)]
 for y in bad:
  try:parse(y,1,1)
  except ValueError:n+=1
  else:raise AssertionError('bad local receipt accepted')
 # Four-role symmetric impossible generic batches and DISTINCT inputs cannot pass.
 def mutate(raw,kind):
  out=[]
  for l in raw.decode().splitlines():
   t=l.split(' ')
   if t[0]=='B1M_COUNT':
    k=int(t[3])
    if kind=='zero_generic' and k<3:t[-1]='0'
    if kind=='distinct_zero' and k>=4:t[7:11]=['0','0','0','0']
    if kind=='factor_nonzero' and k==3:t[7]='1'
    if kind=='scan_drift':t[12]='513'
   out.append(' '.join(t))
  return ('\n'.join(out)+'\n').encode()
 for kind in ('zero_generic','distinct_zero','factor_nonzero','scan_drift'):
  packet={r:mutate(v,kind) if (kind!='zero_generic' or r[1]==0) and (kind!='scan_drift' or r==(1,1)) else v for r,v in roles.items()}
  try:verify(packet)
  except ValueError:n+=1
  else:raise AssertionError('complete invalid model accepted '+kind)
 try:verify({r:v for r,v in roles.items() if r!=(1,1)})
 except ValueError:n+=1
 else:raise AssertionError('missing role accepted')
 return {'negative_models_rejected':n,'four_roles':verify(roles),'model_pins':{f'{b}{m}':{'bytes':len(x),'sha256':hashlib.sha256(x).hexdigest()} for (b,m),x in sorted(roles.items())},'source_only':True}
if __name__=='__main__':raise SystemExit(78)
