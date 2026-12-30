"""Pure exact source/work oracle for future DPC single-owner stage benchmark. No native."""
import dataclasses,json,functools
N=128
@dataclasses.dataclass(frozen=True)
class Shape:
 name:str
 sizes:tuple[int,...]
 target:int=0
 hub:bool=False
 variant:str='toggle'
SHAPES=(
 Shape('single-dominant',(8193,)),
 Shape('dominant-cold',(8193,)+(128,)*7),
 Shape('hub-dominant',(8193,)+(128,)*7,hub=True),
 Shape('half-boundary',(4096,4096)),
 Shape('threshold-below',(4095,)),
 Shape('cold-target',(8193,)+(128,)*7,target=1),
 Shape('many-small',(128,)*40,target=0),
 Shape('novel-term',(8193,)+(128,)*7,variant='novel'),
 Shape('duplicate-noop',(8193,)+(128,)*7,variant='duplicate'),
 Shape('missing-noop',(8193,)+(128,)*7,variant='missing'),
 Shape('b1-two-op',(8193,)+(128,)*7,variant='swap'),
)
def term(role,p,i):return f'<urn:dpc-match:{role}:{p}:{i}>'
def row(f,p,i):return (term('s',p,0 if f.hub else i),term('p',p,0),term('o',p,i))
def nt(r):return ' '.join(r)+' . '
def body(op,r):return ('INSERT DATA { ' if op=='I' else 'DELETE DATA { ')+nt(r)+'}'
def novel(f,k):return (term('s',f.target,100000+k),term('p',f.target,0),term('o',f.target,100000+k))
def swap(f,k):
 old=row(f,f.target,k);fresh=(old[0],old[1],row(f,f.target,k+128)[2]);return old,fresh
def allrows(f):return {row(f,p,i) for p,n in enumerate(f.sizes) for i in range(n)}
def script(f):
 old=row(f,f.target,0)
 if f.variant=='toggle':return [[('D' if i%2==0 else 'I',old)] for i in range(N)]
 if f.variant=='novel':return [[('I' if i%2==0 else 'D',novel(f,i//2))] for i in range(N)]
 if f.variant=='duplicate':return [[('I',old)] for i in range(N)]
 if f.variant=='missing':return [[('D',novel(f,0))] for i in range(N)]
 if f.variant=='swap':return [[('D',a),('I',b)] for a,b in (swap(f,k) for k in range(N))]
 raise ValueError(f.variant)
def bitmap(rows,universe):
 b=bytearray((len(universe)+7)//8);i={r:n for n,r in enumerate(universe)}
 for r in rows:b[i[r]//8]|=1<<(i[r]%8)
 return bytes(b)
def shape(f):
 original=allrows(f); assert len(original)==sum(f.sizes)
 edits=script(f); universe=sorted(original|{r for ops in edits for _,r in ops})
 live=set(original);dict_terms=set(t for r in original for t in r);recs=[];logical_admitted=0;coarse_defer=0;existing=novel_count=0
 # Warm a different last row by delete then insert, exact originally present terms. Measured work starts afterward; preserve graph.
 warm=row(f,len(f.sizes)-1,f.sizes[-1]-1);assert warm in live;live.remove(warm);live.add(warm);assert live==original
 for i,ops in enumerate(edits):
  before=len(live);target_count=sum(r[1]==term('p',f.target,0) for r in live);ins=delete=0;oldterms=len(dict_terms)
  for op,r in ops:
   if op=='I':ins+=int(r not in live);live.add(r);dict_terms.update(r)
   else:delete+=int(r in live);live.discard(r)
  req='; '.join(body(op,r) for op,r in ops);assert len(req.encode())<512
  # Broad source pre-admission hypothesis only; actual exact route not a timing counter.
  defer=len(ops)==1 and before>=4096
  admit=defer and target_count>=4096 and target_count*2>=before
  if defer:coarse_defer+=1
  if admit:logical_admitted+=1
  if len(dict_terms)>oldterms:novel_count+=1
  else:existing+=1
  b=bitmap(live,universe);assert sum(x.bit_count() for x in b)==len(live)
  recs.append({'id':i,'request':req,'deleted':delete,'inserted':ins,'rows':len(live),'bitmap':b.hex(),'source_gate_hypothesis':admit})
  assert ins+delete<=2
 k=sum(x['deleted']+x['inserted']>0 for x in recs)
 assert k==(0 if f.variant in ('duplicate','missing') else N)
 # Worst case ASCII: header bound 256, one line per stage (id latency deleted inserted rows all <=uint64, plus hex), one baseline and final exact bitmap each, final witness.
 output_bound=256+(N+2)*(6*21+2*len(bitmap(original,universe)))+256
 assert output_bound<1024*1024
 return dict(name=f.name,sizes=f.sizes,hub=f.hub,target=f.target,variant=f.variant,initial_rows=len(original),universe=len(universe),bitmap_bytes=len(bitmap(original,universe)),samples=N,changed=k,deleted=sum(x['deleted'] for x in recs),inserted=sum(x['inserted'] for x in recs),coarse_defer_geometry=coarse_defer,borrow_geometry_hypothesis=logical_admitted,new_term_insert_requests=novel_count,existing_requests=existing,final_rows=len(live),wire_upper_bound=output_bound)
# Only these five cases are compiled into the first helper.
PRIMARY=('dominant-cold','cold-target','many-small','duplicate-noop','missing-noop')
@functools.lru_cache(maxsize=5)
def expected_receipt(name):
 f=next(x for x in SHAPES if x.name==name and x.name in PRIMARY)
 initial=allrows(f);ops=script(f);universe=sorted(initial|{r for edit in ops for _,r in edit});live=set(initial);records=[]
 for i,edit in enumerate(ops):
  assert len(edit)==1
  op,r=edit[0];delete=insert=0
  if op=='I':insert=int(r not in live);live.add(r)
  else:delete=int(r in live);live.discard(r)
  records.append((i,delete,insert,len(live),bitmap(live,universe).hex()))
 return dict(name=name,universe=len(universe),old=(len(initial),bitmap(initial,universe).hex()),final=(len(live),bitmap(live,universe).hex()),records=records)
def parse_receipt(raw,name):
 import re
 assert type(raw) is bytes and len(raw)<=1024*1024 and raw.endswith(b'\n') and b'\r' not in raw
 exact=expected_receipt(name);lines=raw.decode('ascii').splitlines()
 assert len(lines)==N+5
 assert lines[:3]==['SG_WORKLOAD_READY_V1',f"DPC_MATCH_V1 {name} {N} {exact['universe']} {exact['old'][0]}",f"OLD {exact['old'][0]} {exact['old'][1]}"]
 times=[];deleted=inserted=0
 for line,want in zip(lines[3:3+N],exact['records']):
  m=re.fullmatch(r'S (0|[1-9][0-9]*) ([1-9][0-9]{0,19}) (0|1) (0|1) (0|[1-9][0-9]*) ([0-9a-f]+)',line);assert m
  i,ns,d,a,n=map(int,m.groups()[:5]);assert ns<=2**64-1 and (i,d,a,n,m[6])==want
  times.append(ns);deleted+=d;inserted+=a
 assert lines[3+N]==f"FINAL {exact['final'][0]} {exact['final'][1]}"
 m=re.fullmatch(r'DPC_MATCH_PASS 128 ([1-9][0-9]{0,19})',lines[-1]);assert m
 wall=int(m[1]);assert sum(times)<=wall<=2**64-1
 changed=sum(d+a>0 for _,d,a,_,_ in exact['records'])
 assert changed in (0,N)
 return dict(shape=name,latencies_ns=times,verification_inclusive_wall_ns=wall,api_sum_ns=sum(times),samples=N,changed=changed,deleted=deleted,inserted=inserted)
def model_test():
 import hashlib
 outcomes={}
 for name in PRIMARY:
  e=expected_receipt(name);lines=['SG_WORKLOAD_READY_V1',f"DPC_MATCH_V1 {name} {N} {e['universe']} {e['old'][0]}",f"OLD {e['old'][0]} {e['old'][1]}"]
  for i,d,a,n,b in e['records']:lines.append(f"S {i} {1000+i} {d} {a} {n} {b}")
  lines.extend([f"FINAL {e['final'][0]} {e['final'][1]}","DPC_MATCH_PASS 128 1000000"])
  raw=('\n'.join(lines)+'\n').encode('ascii');q=parse_receipt(raw,name)
  assert q['changed']==(0 if 'noop' in name else N)
  bad=[raw+b'extra\n',raw.replace(b'SG_WORKLOAD_READY_V1',b'wrong',1),raw.replace(b'S 0 1000 ',b'S 1 1000 ',1),raw.replace(b'S 0 1000 ',b'S 0 0 ',1),raw.replace(b'DPC_MATCH_PASS 128 1000000',b'DPC_MATCH_PASS 128 1',1),raw.replace(b'FINAL ',b'OLD ',1)]
  # Flip one actual bitmap bit in the first S record; all other fields intact.
  wrong=lines.copy();wrong[3]=wrong[3][:-1]+('1' if wrong[3][-1]=='0' else '0');bad.append(('\n'.join(wrong)+'\n').encode())
  for b in bad:
   try:parse_receipt(b,name)
   except (AssertionError,ValueError):pass
   else:raise AssertionError('malformed accepted')
  outcomes[name]={'synthetic_parser_test':True,'synthetic_wire_bytes':len(raw),'rejected_mutations':len(bad),'exact_sample_count':len(q['latencies_ns']),'changed':q['changed'],'deleted':q['deleted'],'inserted':q['inserted'],'fixture_fingerprint':hashlib.sha256(json.dumps(e,sort_keys=True,separators=(',',':')).encode()).hexdigest()}
 return dict(kind='pure model, no native timing',all_write_plan=[shape(f) for f in SHAPES],primary=outcomes)
if __name__=='__main__':
 print(json.dumps(model_test(),sort_keys=True,indent=2))
