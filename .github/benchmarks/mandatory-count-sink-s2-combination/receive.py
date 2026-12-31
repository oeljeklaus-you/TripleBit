"""Hard draft pure model and receipt-only parser. Never launches anything."""
import hashlib,json
CAP=65536
def need(x,w):
 if not x:raise ValueError(w)
def spec():
 # Independently derive graph-set semantics; not a record of native execution.
 h,p,q,a='h','p','q','anchor'
 rs={(f's{i}',a,f'o{i}') for i in range(8192)}
 rs|={(h,p,f'a{i}') for i in range(128)}
 rs|={(h,q,'"7"^^integer' if i==7 else f'b{i}') for i in range(128)}
 assert len(rs)==8448 and len(set(v for t in rs for v in t))+1==16645
 ops=[(True,('s0',a,'o1')),(True,(h,p,'"7"^^integer')),(False,(h,q,'b127')),(True,(h,q,'b127')),(True,(h,p,'fresh-iri')),(True,(h,q,'"fresh"@en')),(False,(h,p,'fresh-iri')),(True,(h,q,'"fresh"@en')),(False,(h,p,'absent')),(True,(h,p,'fresh-iri'))]
 terms=set(v for t in rs for v in t)
 scenes=[];stages=[]
 def counts(g):
  n=len({o for s,pred,o in g if s==h and pred==p});m=len({o for s,pred,o in g if s==h and pred==q})
  eligible=min(n,m)>=128 and max(n,m)//min(n,m)<16
  return {'n':n,'m':m,'count':n*m,'eligible':eligible,'triples':len(g)}
 scenes.append(counts(rs))
 for i,(insert,t) in enumerate(ops,1):
  known=all(x in terms for x in t)
  changed=t not in rs if insert else t in rs
  if changed:
   if insert:rs.add(t);terms.update(t)
   else:rs.remove(t)
  stages.append({'index':i,'inserted':int(insert and changed),'deleted':int(not insert and changed),'triples':len(rs),'dictionary_slots':len(terms)+1,'all_request_terms_known_before':known,'source_predicted_s2_route':('freeze-inline' if i==1 else 'materialize-re-freeze' if insert and changed and not known else 'share-existing' if changed else 'return-original')})
  scenes.append(counts(rs))
 assert len(scenes)==11 and [s['index'] for s in stages if s['source_predicted_s2_route']=='materialize-re-freeze']==[5,6]
 return {'scenes':scenes,'stages':stages,'generation_reads':22,'count_receipts':110,'stage_receipts':10,'full_graph_bag_checks':32,'predicted_not_instrumented':True}
def parse(raw,s2,mcs):
 need(type(raw) is bytes and 0<len(raw)<=CAP and raw.endswith(b'\n'),'bounded canonical stdout')
 need(type(s2) is int and type(mcs) is int and s2 in (0,1) and mcs in (0,1),'exact role')
 lines=raw[:-1].decode('ascii','strict').split('\n')
 need(len(lines)==121 and lines[-1]==f'S2M_TERMINAL {s2} {mcs} 10 110 1','closed exact inventory')
 d=spec();result=[];i=0
 for generation in range(22):
  sc=d['scenes'][generation%11]
  if 1<=generation<=10:
   st=d['stages'][generation-1]
   need(lines[i]==f"S2M_STAGE {generation} {st['inserted']} {st['deleted']} {st['triples']}",'exact stage receipt');i+=1
  for k in range(5):
   tok=lines[i].split(' ');i+=1
   need(tok[:3]==['S2M_COUNT',str(generation),str(k)] and len(tok)==17,'exact query ordinal and shape')
   need(all(x.isascii() and x.isdecimal() and len(x)<=20 and str(int(x))==x and int(x)<2**64 for x in tok[3:]),'canonical numeric')
   row=tuple(map(int,tok[3:]));value,rp,rr,sub,brows,inputs,groups,opens,scanned,chunks,decoded,dr,dh,batches=row
   eligible=sc['eligible'];count=sc['count'];route=(2*mcs if k<3 else 1 if k==3 else 0) if eligible else 0
   need((value,rp,rr)==(sc['n'] if k==4 else count,route,route),'typed result count and route')
   need(min(opens,scanned,chunks,decoded)>0 and dr==dh==0,'resident scan evidence')
   # Closed logical profile for every exact two-pattern scalar COUNT route.
   # Generic ordinary COUNT flushes every 64 lanes plus a nonempty partial.
   # The sole DISTINCT spec is unbatched; factor and sink bypass batching.
   expected_batches=(count//64+int(count%64!=0)) if route==0 and k!=4 else 0
   if route==1:need((sub,brows,inputs,groups,batches)==(0,0,count,1,0),'factor control')
   else:need((sub,brows,inputs,groups,batches)==(1,count,count,1,expected_batches),'exact generic or mandatory logical and batch counters')
   result.append(row)
 need(i==120,'exact terminal placement')
 need(result[:55]==result[55:],'all retained snapshots must repeat exact result/route/counters')
 return result
def verify(roles):
 need(set(roles)=={(0,0),(0,1),(1,0),(1,1)},'closed 2x2 factorial roles')
 parsed={r:parse(v,*r) for r,v in roles.items()}
 for mcs in (0,1):
  need(parsed[(0,mcs)]==parsed[(1,mcs)],'S2 storage ownership must preserve every physical query counter')
 d=spec()
 for s2 in (0,1):
  for i,(off,on) in enumerate(zip(parsed[(s2,0)],parsed[(s2,1)])):
   generation,k=divmod(i,5); eligible=d['scenes'][generation%11]['eligible']
   if k<3 and eligible:need(off[0]==on[0] and off[3:13]==on[3:13],'MCS target exact logical and physical work')
   else:need(off==on,'non-target exact unchanged receipt')
 return {'status':'PURE_MODEL_OR_FUTURE_RAW_RECEIPT_ONLY','roles':4,'count_receipts':440,'stages':40,'benchmark':False,'native_authority':False}
def model(s2,mcs):
 # Invented scan metrics, not measured.
 d=spec();lines=[]
 for g in range(22):
  sc=d['scenes'][g%11];c=sc['count']
  if 1<=g<=10:
   st=d['stages'][g-1];lines.append(f"S2M_STAGE {g} {st['inserted']} {st['deleted']} {st['triples']}")
  for k in range(5):
   route=(2*mcs if k<3 else 1 if k==3 else 0) if sc['eligible'] else 0
   row=(sc['n'] if k==4 else c,route,route,0 if route==1 else 1,0 if route==1 else c,c,1,2,256,2,776,0,0,(c//64+int(c%64!=0)) if route==0 and k!=4 else 0)
   lines.append(f'S2M_COUNT {g} {k} '+' '.join(map(str,row)))
 lines.append(f'S2M_TERMINAL {s2} {mcs} 10 110 1')
 return ('\n'.join(lines)+'\n').encode()
def selftest():
 roles={(s,m):model(s,m) for s in (0,1) for m in (0,1)}
 verify(roles)
 bad=[roles[(1,1)].replace(b'S2M_COUNT 0 0 ',b'S2M_COUNT 0 1 ',1),roles[(1,1)]+b'\n',roles[(1,1)].replace(b'S2M_STAGE 1 1 0',b'S2M_STAGE 1 0 0',1),roles[(1,1)].replace(b'16384 2 2',b'16384 0 0',1),roles[(1,1)].replace(b'2 256 2 776 0 0 0',b'2 256 2 776 0 0 1',1),roles[(1,1)].replace(b'S2M_TERMINAL 1 1',b'S2M_TERMINAL 0 1',1)]
 for raw in bad:
  try:parse(raw,1,1)
  except ValueError:pass
  else:raise AssertionError('bad local receipt accepted')
 drift=roles[(1,1)].replace(b'2 256 2 776',b'2 257 2 776')
 try:verify({**roles,(1,1):drift})
 except ValueError:pass
 else:raise AssertionError('cross S2 counter drift accepted')
 # V1 accepted these complete four-role impossible receipts, including
 # identical mutations in each retained snapshot and each relevant role.
 def mutate(raw,kind):
  lines=[]
  for line in raw.decode('ascii').splitlines():
   t=line.split(' ')
   if t[0]=='S2M_COUNT':
    g,k=int(t[1]),int(t[2]);sc=spec_scenes[g%11]
    if kind=='off-zero' and k<3 and sc['eligible']:t[-1]='0'
    if kind=='off-plus-one' and k<3 and sc['eligible']:t[-1]=str(int(t[-1])+1)
    if kind=='generic-zero' and not sc['eligible']:t[6:10]=['0','0','0','0']
    if kind=='distinct-nonzero' and k==4:t[-1]='999'
   lines.append(' '.join(t))
  return ('\n'.join(lines)+'\n').encode('ascii')
 spec_scenes=spec()['scenes'];rejected=0
 for kind in ('off-zero','off-plus-one','generic-zero','distinct-nonzero'):
  packet={r:mutate(v,kind) if not kind.startswith('off-') or r[1]==0 else v for r,v in roles.items()}
  try:verify(packet)
  except ValueError:rejected+=1
  else:raise AssertionError('impossible complete logical receipt accepted: '+kind)
 return {'mutants_rejected':len(bad)+1+rejected,'role_model_pins':{f'{s}{m}':{'bytes':len(v),'sha256':hashlib.sha256(v).hexdigest()} for (s,m),v in roles.items()},'source_only':True}
if __name__=='__main__':raise SystemExit(78)
