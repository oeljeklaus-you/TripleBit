"""Synthetic graph specification and independent lexical oracle; no product execution."""
import hashlib,json,collections,math
from pathlib import Path
sha=lambda b:hashlib.sha256(b).hexdigest()
def iri(v):return f'<urn:tb-density:v{v:04d}>'
p='<urn:tb-density:p0>'
def reg(n,k):return [(i,(i+j)%n) for i in range(n) for j in range(1,k+1)]
def summarize(name,edges,V):
 edges=sorted(set(edges));S={a for a,b in edges};O={b for a,b in edges};U=S|O
 assert len(U)==V and not any(a==b for a,b in edges)
 E=len(edges);A=collections.defaultdict(list);B=collections.defaultdict(list)
 for a,b in edges:A[a].append(b);B[b].append(a)
 def distribution(m):
  vals=sorted(len(m[v]) for v in U)
  rank=lambda q:vals[max(0,math.ceil(q*len(vals))-1)]
  return {'active':sum(x>0 for x in vals),'zero':sum(x==0 for x in vals),'p50':rank(.5),'p95':rank(.95),'p99':rank(.99),'max':max(vals),'mean':sum(vals)/len(vals)}
 data=''.join(f'{iri(a)} {p} {iri(b)} .\n' for a,b in edges).encode()
 assert len(data)<1024*1024
 first_s,first_o=edges[0];miss=next(x for x in sorted(U) if x not in A[first_s]);assert miss in U
 queries={}
 def add(k,q,rows):
  # canonical sorted UTF8 lexical TSV full bag, one LF each, zero rows SHA empty.
  out=''.join('\t'.join(r)+'\n' for r in sorted(rows)).encode()
  queries[k]={'sparql':q,'query_sha256':sha((q+'\n').encode()),'rows':len(rows),'result_bytes':len(out),'lexical_bag_sha256':sha(out)}
 add('out',f'SELECT ?o WHERE {{ {iri(first_s)} {p} ?o }}',[(iri(o),) for o in A[first_s]])
 add('in',f'SELECT ?s WHERE {{ ?s {p} {iri(first_o)} }}',[(iri(s),) for s in B[first_o]])
 add('hit',f'SELECT ?p WHERE {{ {iri(first_s)} ?p {iri(first_o)} }}',[(p,)])
 add('miss_known',f'SELECT ?p WHERE {{ {iri(first_s)} ?p {iri(miss)} }}',[])
 bag=[(iri(y),) for x in A[first_s] for y in A[x]]
 add('chain2_bag',f'SELECT ?y WHERE {{ {iri(first_s)} {p} ?x . ?x {p} ?y }}',bag)
 add('chain2_distinct',f'SELECT DISTINCT ?y WHERE {{ {iri(first_s)} {p} ?x . ?x {p} ?y }}',sorted(set(bag)))
 add('broad',f'SELECT ?s ?o WHERE {{ ?s {p} ?o }}',[(iri(a),iri(b)) for a,b in edges])
 return {'id':name,'data_sha256':sha(data),'data_bytes':len(data),'triples':E,'distinct_subjects':len(S),'distinct_objects':len(O),'distinct_resources':V,'distinct_predicates':1,'s_o_intersection':len(S&O),'directed_pair_density':E/(V*(V-1)),'predicate_endpoint_matrix_fill':E/(len(S)*len(O)),'out_degree_all_vertices':distribution(A),'in_degree_all_vertices':distribution(B),'queries':queries}
scenes=[('eqE4096-ring4096',reg(4096,1),4096),
 ('eqE4096-regular256d16',reg(256,16),256),
 ('eqE4096-complete-bipartite64x64',[(a,b) for a in range(64) for b in range(64,128)],128),
 ('eqE4096-hot64x64-on256',[(a,(a+j)%256) for a in range(64) for j in range(1,65)],128)]
# For the hot control preserve 256 active resources, with 64 source vertices
# and all 256 destination vertices distributed uniformly in disjoint offset groups.
scenes[-1]=('eqE4096-hot64x64-on256',[(a,(a+1+4*j)%256) for a in range(64) for j in range(64)],256)
# (a+1+4*j)%256 never equals a, exactly64 destinations per source.
for k in (2,8,32,64):scenes.append((f'fixedV128-regular-degree{k}',reg(128,k),128))
manifest={'scope':'Pure deterministic synthetic graph and lexical bag oracle; no native build, CI or timing; not original paper data','generator':'sorted numeric pairs, fixed width decimal URN, UTF8 LF; no pseudorandom seed','schema_version':1,'datasets':[summarize(*s) for s in scenes]}
out=Path(__file__).with_name('DENSITY-PILOT-MANIFEST.json');out.write_text(json.dumps(manifest,indent=2,sort_keys=True)+'\n')
print(sha(out.read_bytes()))
for x in manifest['datasets']:print(x['id'],x['triples'],x['distinct_resources'],x['directed_pair_density'],x['out_degree_all_vertices']['max'],x['data_bytes'],x['queries']['chain2_bag']['rows'])
