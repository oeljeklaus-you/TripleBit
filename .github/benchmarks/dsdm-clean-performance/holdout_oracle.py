"""Pure predeclared tiny-dispatch holdout oracle; no native, compiler, ref, data or timing."""
import hashlib,json
def require(c,m):
 if not c:raise ValueError(m)
def sha(b):return hashlib.sha256(b).hexdigest()
def term(n):return f'<urn:dsdm:v{n:08d}>'
def row(t):return f'{term(t[0])} <urn:dsdm:p{t[1]}> {term(t[2])} .'
def bag(rs):return ''.join(row(t)+'\n' for t in sorted(rs)).encode('ascii')
def op(ins,rows):return (ins,tuple(sorted(rows)))
def text(ops):return '; '.join(('INSERT DATA { ' if ins else 'DELETE DATA { ')+''.join(row(t)+' ' for t in rows)+'}' for ins,rows in ops)
def sparse(n,p=0):return {(i,p,i) for i in range(n)}
def sample_ord(n):
 out=sorted(2*((2*j+1)*(n//2)//1024)+p for p in (0,1) for j in range(512))
 require(len(out)==len(set(out))==1024 and out[-1]<n,'fixed samples');return out
def case(name,group,n,seed,ops0,ops1,target=False):
 return dict(name=name,group=group,count=n,seed=seed,requests=(ops0,ops1),target=target)
D=lambda *rs:op(False,rs)
I=lambda *rs:op(True,rs)
dense={(s,0,o) for s in range(64) for o in range(64)}-{(63,0,63)}
big=sparse(4096)|{(0,1,0),(1,1,1)}
many={(i,i%8,i) for i in range(4095)}
CASES=(
 case('H01_tiny64_changed','H1',8192,sparse(64),[D((0,0,0))],[I((0,0,0))],True),
 case('H02_tiny64_writer_known_noop','H1',32768,sparse(64),[I((0,0,0))],[D((0,0,1))],True),
 case('H03_tiny64_multiop_change_noop','H1',8192,sparse(64),[D((0,0,0)),I((0,0,1)),I((1,0,1)),D((0,0,2))],[D((0,0,1)),I((0,0,0)),I((1,0,1)),D((0,0,2))]),
 case('H04_boundary_up_4095_4096','H2',1024,sparse(4095),[I((0,0,1)),D((0,0,1))],[I((0,0,2)),D((0,0,2))]),
 case('H05_boundary_down_4096_4095','H2',1024,sparse(4096),[D((0,0,0)),I((0,0,0))],[D((1,0,1)),I((1,0,1))]),
 case('H06_dense_bucket_below_boundary','H2',1024,dense,[I((63,0,63))],[D((63,0,63))]),
 case('H07_jump_cross_multiop','H3',1024,sparse(4094),[I((0,0,1),(0,0,2)),I((0,0,3)),D((0,0,1),(0,0,2),(0,0,3))],[I((1,0,0),(1,0,2)),I((1,0,3)),D((1,0,0),(1,0,2),(1,0,3))]),
 case('H08_tiny_bucket_large_graph','H3',1024,big,[D((0,1,0))],[I((0,1,0))]),
 case('H09_many_predicates_boundary','H3',1024,many,[I((0,1,1)),D((0,1,1))],[I((0,2,2)),D((0,2,2))]),
 case('H10_boundary_known_noop','H4',2048,sparse(4096),[I((0,0,0))],[D((0,0,1))]),
 case('H11_tiny_unknown_delete','H4',32768,sparse(64),[D((999999,0,0))],[D((0,0,999999))]),
)
def certificate(c):
 base=set(c['seed']);n=c['count'];pairs=c['requests'];cur=set(base);texts=[text(ops) for ops in pairs]
 nodes=sorted({v for s,p,o in base for v in (s,o)})
 anchors={(v,9,v) for v in nodes}
 anchor_chunks=[sorted(anchors)[i:i+128] for i in range(0,len(anchors),128)]
 anchor_requests=[text((D(*a),)) for a in anchor_chunks]
 # Same exact source/ABI conservative upper for plain triples; add fixed per-operation charge for multiop.
 parser=[]
 for ops,s in zip(pairs,texts):
  k=sum(len(r) for _,r in ops)
  upper=64*len(s.encode('ascii'))+k*(4*512+8*(20+13))+len(ops)*(4*(1024+128+512)+2*128)
  require(upper<4194304 and k*58<4194304,'bounded op parser and stage')
  parser.append(upper)
 for a,s in zip(anchor_chunks,anchor_requests):
  require(1<=len(a)<=128 and len(s)==15+58*len(a) and 64*len(s)+len(a)*(4*512+8*(20+13))+4*(1024+128+512)+2*128<=778944,'unchanged anchor bound')
 receipts=hashlib.sha256();routes=hashlib.sha256();Dtot=Itot=0;legacy=stage=0;first=[]
 for i in range(n):
  d=a=0;trace=[]
  for j,(ins,rs) in enumerate(pairs[i%2]):
   before=len(cur);changes=0
   for r in rs:
    if ins and r not in cur:cur.add(r);changes+=1
    elif not ins and r in cur:cur.remove(r);changes+=1
   if ins:a+=changes
   else:d+=changes
   after=len(cur)
   route='legacy' if before<4096 else 'stage'
   legacy+=route=='legacy';stage+=route=='stage'
   trace.append([j,before,after,changes,int(ins),route])
   routes.update(f'{i}|{j}|{before}|{after}|{changes}|{int(ins)}|{route}\n'.encode())
  Dtot+=d;Itot+=a
  receipts.update(f'{i}|{d}|{a}|{len(texts[i%2])}|'.encode()+texts[i%2].encode()+b'\n')
  if i<2 or i>=n-2:first.append([i,d,a,trace])
 require(cur==base,'stable final canonical graph')
 return {'name':c['name'],'group':c['group'],'target':c['target'],'attempts':n,'warmup':32,'sample_count':1024,'initial_count':len(base),'final_count':len(cur),'initial_sha256':sha(bag(base)),'final_sha256':sha(bag(cur)),'ordered_request_receipt_sha256':receipts.hexdigest(),'outer_route_model_sha256':routes.hexdigest(),'sample_ordinals_sha256':sha((' '.join(map(str,sample_ord(n)))+'\n').encode()),'anchor_count':len(anchors),'anchor_chunks':[len(a) for a in anchor_chunks],'anchor_input_sha256':sha(bag(anchors)+bag(base)),'anchor_requests_sha256':sha(('\n'.join(anchor_requests)+'\n').encode()),'parser_upper':parser,'deleted':Dtot,'inserted':Itot,'requests':texts,'baseline_model_stage_callbacks':legacy+stage,'candidate_model_legacy_callbacks':legacy,'candidate_model_stage_callbacks':stage,'trace_edges':first}
def main():
 cs=[certificate(c) for c in CASES]
 groups={k:{'classes':len([x for x in cs if x['group']==k]),'work_per_arm':sum(x['attempts'] for x in cs if x['group']==k),'samples_per_arm':sum(x['sample_count'] for x in cs if x['group']==k)} for k in ('H1','H2','H3','H4')}
 return {'kind':'tiny-dispatch independent predeclared holdout oracle model, not actual native/timing','groups':groups,'classes':cs,'no_native':True,'no_compiler':True,'no_ref':True,'no_data':True,'no_timing':True}
if __name__=='__main__':raise SystemExit(78)
