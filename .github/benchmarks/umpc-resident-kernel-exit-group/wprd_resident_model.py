"""Independent finite RDF join/set + public-plan shape model. No native execution."""
import json,itertools,collections,hashlib,pathlib
P=pathlib.Path(__file__).resolve().parent
def term(kind,i):return f'<urn:wpr:{kind}:{i}>'
def digest(rows):
 h=14695981039346656037
 for row in rows:
  for v in row:
   for c in v.encode()+b'\0':h=(h^c)*1099511628211&((1<<64)-1)
  h=(h^255)*1099511628211&((1<<64)-1)
 return h
CASES=[
 ('star2',2,'star',True,81920,81920),
 ('star16',16,'star',True,32768,32768),
 ('star32',32,'star',True,16384,16384),
 ('chain16',16,'chain',True,32768,32768),
 ('chain32',32,'chain',True,16384,16384),
 ('reversed16',16,'reverse',True,32768,32768),
 ('no-stats',16,'star',False,32768,32768),
 ('star33',33,'star',True,16384,16384),
 ('strict-second-winner',3,'skew',True,16384,16384),
 ('dense8',8,'dense',True,65536,4096),
]
GROUPS=[[0],[1],[2],[3,4],[5,6],[7,8],[9]]
def build(n,shape):
 edges=[];preds=[]
 for i in range(n):
  a,b=(i,i+1) if shape=='chain' else (0,i+1)
  if shape=='reverse' and i%2:a,b=b,a
  edges.append((a,b));rows=[(term('v',a),term('v',b))]
  if shape=='skew' and i<2:rows += [(term('v',0),term('extra',100*i+k)) for k in range(7)]
  if shape=='dense':rows += [(term('v',0),term('dense',i))]
  preds.append(rows)
 return edges,preds
def solve(edges,preds,projection):
 partial=[{}]
 for (a,b),pairs in zip(edges,preds):
  out=[]
  for row in partial:
   for s,o in pairs:
    if (a in row and row[a]!=s) or (b in row and row[b]!=o):continue
    assert a!=b
    out.append({**row,a:s,b:o})
  partial=out
 return sorted(tuple(row[v] for v in projection) for row in partial)
def model():
 cases=[]
 for j,(label,k,shape,stats,explain_n,select_n) in enumerate(CASES):
  edges,preds=build(k,shape);proj=(edges[0][0],edges[-1][1],edges[0][0]);rows=solve(edges,preds,proj)
  shared=[(a,b) for a in range(k) for b in range(a+1,k) if len(set(edges[a])&set(edges[b]))==1] if stats and 2<=k<=32 else []
  eligible=len(shared);winners=2 if shape=='skew' else int(bool(shared))
  if not shared:pair='-'
  elif shape=='skew':pair='2:0:8'
  elif shape=='dense':pair='0:1:4'
  else:pair='0:1:1'
  route=5 if shape=='chain' else 6;seed='0' if route==5 else '-'
  plan=f'{route},1,{seed},{pair},{k},0'
  for i,(edge,rr) in enumerate(zip(edges,preds)):
   so,os=(0,1) if shape=='reverse' and i%2 else (1,0)
   def ep(index):
    count=collections.Counter(x[index] for x in rr)
    return f'{len(count)}:{max(count.values())}' if stats else '-'
   plan+=f';{len(rr)},{so},{os},{ep(0)},{ep(1)}'
  cases.append(dict(id=j,label=label,k=k,shape=shape,stats=stats,triples=sum(map(len,preds)),rows=len(rows),digest=digest(rows),projection=list(proj),eligible_pairs=eligible,route_winners=winners,plan=plan,explain_calls=explain_n,select_calls=select_n,primary=label in ('star16','star32')))
 assert [x['rows'] for x in cases]==[1]*8+[64,256]
 groups=[]
 for i,ids in enumerate(GROUPS):
  n=sum(cases[j]['explain_calls']+cases[j]['select_calls'] for j in ids)
  # 5 bytes for each positive duration <=10^10 ns (34 bits), <=819200 bytes plus strict framing.
  cap=n*5+32768
  assert cap<=1048576
  groups.append(dict(id=i,cases=ids,calls=n,wire_worst=cap))
 return dict(kind='wprd-natural-resident-fixed-plan-v1',cases=cases,groups=groups,api=['EXPLAIN','SELECT'],warmups_per_api=128,floor_ns=100000000,target_min_pct=10,adverse_max_pct=5,raw_count='all individual API-call nanoseconds via canonical unsigned LEB128; direct wall separately; no sampled percentiles',native=False)
if __name__=='__main__':
 p=model();(P/'wprd_resident_plan.json').write_text(json.dumps(p,sort_keys=True,separators=(',',':'))+'\n')
 print([(x['label'],x['rows'],x['eligible_pairs'],x['route_winners']) for x in p['cases']]);print([(x['id'],x['wire_worst']) for x in p['groups']])
