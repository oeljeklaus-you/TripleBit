"""Strict receipt verifier; pure Python, no native product run.
Input must already come from the externally qualified unchanged guard.
Passing this parser alone is NOT a guard proof.
"""
import collections, hashlib, io, json, math, re, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
MANIFEST_SHA='c99f31b1d97413dfd1651c3b30d8d6b50352d295bd471eb0aa5a7788330b670b'
CAP=1024*1024
READY=b'B1_WORKLOAD_READY_V1\n'
IDS=('out','in','hit','miss_known','chain2_bag','chain2_distinct','broad')
P=b'<urn:tb-density:p0>'
IRI=re.compile(rb'<urn:tb-density:v([0-9]{4})>')
def need(x,why):
 if not x:raise ValueError(why)
def sha(b):return hashlib.sha256(b).hexdigest()
def fnv(b):
 h=14695981039346656037
 for c in b:h=((h^c)*1099511628211)&((1<<64)-1)
 return h
def load_manifest():
 raw=(ROOT/'DENSITY-PILOT-MANIFEST.json').read_bytes()
 need(sha(raw)==MANIFEST_SHA,'exact manifest SHA')
 return json.loads(raw)['datasets']
def number(x,limit=(1<<64)-1):
 need(re.fullmatch(rb'0|[1-9][0-9]{0,19}',x) is not None,'canonical integer')
 n=int(x);need(n<=limit,'integer bound');return n
def exact_receipt(raw,stderr,cls):
 need(type(cls) is int and 0<=cls<8 and type(raw) is bytes and type(stderr) is bytes,'receipt type/class')
 need(len(raw)<=CAP and not stderr,'receipt output bound/empty stderr')
 d=load_manifest()[cls];f=io.BytesIO(raw)
 def line():
  s=f.readline(1024);need(s.endswith(b'\n') and len(s)<1024,'bounded line')
  return s[:-1].split(b' ')
 def fields(prefix,n):
  t=line();need(len(t)==len(prefix)+n and t[:len(prefix)]==prefix,'exact frame')
  return t[len(prefix):]
 def payload(n):
  b=f.read(n);need(len(b)==n and f.read(1)==b'\n','exact payload framing');return b
 need(f.read(len(READY))==READY,'prework READY prefix')
 need(fields([b'DENSITY_V1'],2)==[str(cls).encode(),d['id'].encode()],'exact graph label')
 hwm=[]
 def rss(x):
  n=number(x,1024*1024);need(n>0 and (not hwm or n>=hwm[-1]),'positive monotonic Linux HWM');hwm.append(n);return n
 initial=rss(fields([b'HWM',b'start'],1)[0])
 e,b,h=map(number,fields([b'INPUT'],3));need((e,b)==(d['triples'],d['data_bytes']),'input cardinality/bytes')
 pre=rss(fields([b'HWM',b'prebuild'],1)[0]);built=rss(fields([b'HWM',b'built'],1)[0]);rel=rss(fields([b'HWM',b'fixture_released'],1)[0])
 result={};broad=None
 for i,key in enumerate(IDS):
  t=fields([b'Q'],5);need(t[:2]==[str(i).encode(),key.encode()],'fixed query order/ID')
  qn,n,bn=map(number,t[2:]);expected=d['queries'][key]
  need(qn<=512 and n<=8192 and bn<=376832 and (n,bn)==(expected['rows'],expected['result_bytes']),'exact query shape')
  q=payload(qn);need(q==expected['sparql'].encode() and sha(q+b'\n')==expected['query_sha256'],'exact query text')
  bag=payload(bn);need(sha(bag)==expected['lexical_bag_sha256'],'exact independent lexical bag SHA')
  rows=bag.splitlines(keepends=True);need(len(rows)==n and all(r.endswith(b'\n') for r in rows) and rows==sorted(rows),'sorted full bag boundaries/count')
  if key=='broad':broad=rows
  t=fields([b'HWM',b'query'],3);need(number(t[0])==i,'query HWM index')
  result[key]={'rows':n,'bytes':bn,'query_sha256':sha(q+b'\n'),'bag_sha256':sha(bag),'process_hwm_materialized_kib':rss(t[1]),'process_hwm_released_kib':rss(t[2])}
 t=fields([b'DONE'],4);need(list(map(number,t[:3]))==[cls,7,e],'complete graph receipt');end=rss(t[3]);need(f.read()==b'','no trailing output')
 # Reconstruct the exact sorted asserted triples from actual broad result,
 # independently derive endpoint density and degrees, not native's label.
 edges=[];nt=[]
 for r in broad:
  a,b=r[:-1].split(b'\t');ma,mb=IRI.fullmatch(a),IRI.fullmatch(b)
  need(ma and mb,'broad exact lexical endpoint');x,y=int(ma[1]),int(mb[1]);need(x!=y,'loop-free input')
  edges.append((x,y));nt.append(a+b' '+P+b' '+b+b' .\n')
 data=b''.join(nt)
 need(len(edges)==e and edges==sorted(set(edges)) and len(data)==d['data_bytes'] and sha(data)==d['data_sha256'] and fnv(data)==h,'actual graph, reconstructed exact source SHA and native input FNV')
 S={a for a,b in edges};O={b for a,b in edges};U=S|O
 def dist(m):
  c=collections.Counter(m);v=sorted(c[x] for x in U)
  def rank(p):return v[math.ceil(p*len(v))-1]
  return {'active':sum(x>0 for x in v),'zero':sum(x==0 for x in v),'p50':rank(.5),'p95':rank(.95),'p99':rank(.99),'max':max(v),'mean':sum(v)/len(v)}
 actual={'triples':e,'distinct_subjects':len(S),'distinct_objects':len(O),'distinct_resources':len(U),'distinct_predicates':1,'s_o_intersection':len(S&O),'directed_pair_density':e/(len(U)*(len(U)-1)),'predicate_endpoint_matrix_fill':e/(len(S)*len(O)),'out_degree_all_vertices':dist(a for a,b in edges),'in_degree_all_vertices':dist(b for a,b in edges)}
 need(all(d[key]==v for key,v in actual.items()),'independently derived graph density/degree metrics')
 return {'schema':'density-correctness-only-v1','id':d['id'],'class':cls,'data_sha256':sha(data),'input_bytes':len(data),'topology':actual,'exact_queries':result,'process_hwm_kib':{'start':initial,'prebuild':pre,'built':built,'fixture_released':rel,'end':end},'raw_bytes':len(raw),'raw_sha256':sha(raw),'retained_rss':None,'persistent_storage_bytes':None,'external_guard_proof':None,'timing':None}
if __name__=='__main__':
 need(len(sys.argv)==4,'usage CLASS STDOUT STDERR')
 c=int(sys.argv[1]);print(json.dumps(exact_receipt(Path(sys.argv[2]).read_bytes(),Path(sys.argv[3]).read_bytes(),c),sort_keys=True,indent=2))
