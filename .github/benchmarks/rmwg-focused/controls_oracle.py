"""Fixed RMWG focused fixture/route certificate; pure source only, no native."""
import hashlib,json
from struct import pack
from bisect import bisect_left
from random import Random
from collections import Counter
import json
R=Random(0x524d5747);B=1024;I=8;MAX=2**32-1
def encid(n,role):
 a=[]
 while True:
  a.append((n&127)|role);n>>=7
  if not n:return bytes(a)
def encode(rows,role):
 chunks=[]
 for i in range(0,len(rows),B):
  pairs=rows[i:i+B];data=bytearray();rest=[];offset=[]
  for j,(k,v) in enumerate(pairs):
   offset.append(len(data))
   if j%I==0:rest.append(len(data))
   delta=v-k;data+=encid(k,role)+encid(-2*delta-1 if delta<0 else 2*delta,role^128)
  offset.append(len(data));chunks.append((pairs,bytes(data),rest,offset))
 return chunks
def readid(data,at,role):
 v=0;s=0
 while True:
  assert at<len(data) and data[at]&128==role
  v|=(data[at]&127)<<s;at+=1;s+=7
  if at==len(data) or data[at]&128!=role:return v,at
def decode(data,at,role):
 k,at=readid(data,at,role);z,at=readid(data,at,role^128)
 return (k,k+(-(z>>1)-1 if z&1 else z>>1)),at
def trial(rows,blocks,position,target,role):
 c=position//B;row=position%B+1;end=len(blocks[c][0]);current_key=rows[position][0]
 if target<=current_key or target-current_key<64:return False,None,0
 prior=blocks[c][0];bi=c+1;be=len(blocks);selected=c;first=row
 if prior[-1][0]<target:
  remaining=end-row
  if remaining<64:
   if bi==be:return False,None,0
   nxt=blocks[bi][0]
   if nxt[-1][0]>=target or len(nxt)<64-remaining:return False,None,0
  base=bi;lo=base;hi=be;width=1
  while lo<hi:
   span=hi-base;probe=base+min(width-1,span-1)
   if blocks[probe][0][-1][0]>=target:hi=probe+1;break
   lo=probe+1
   if lo==hi:break
   width=span if width>=span-width else width*2
  while lo<hi:
   mid=lo+(hi-lo)//2
   if blocks[mid][0][-1][0]<target:lo=mid+1
   else:hi=mid
  if lo==be:return True,len(rows),len(rows)-position-1
  selected=lo;first=0
 else:
  proof=((row+64-1+I-1)//I)*I
  if proof>=end or prior[proof][0]>=target:return False,None,0
  first=proof+1
 pairs,data,rest,offset=blocks[selected]
 assert first<len(pairs)
 def anchor(r):
  assert r%I==0
  return decode(data,rest[r//I],role)[0][0]
 lo=(first+I-1)//I;hi=(len(pairs)+I-1)//I
 while lo<hi:
  mid=lo+(hi-lo)//2
  if anchor(mid*I)<target:lo=mid+1
  else:hi=mid
 finish=min(len(pairs),lo*I)
 found=first if lo==0 else max(first,(lo-1)*I)
 def restore(r):
  off=rest[r//I]
  for _ in range(r%I):_,off=decode(data,off,role)
  assert off==offset[r]
  return off
 if found<finish:
  off=restore(found)
  while found<finish:
   pair,off=decode(data,off,role)
   if pair[0]>=target:break
   found+=1
 assert found<len(pairs)
 off=restore(found);pair,after=decode(data,off,role)
 assert pair==pairs[found] and after==offset[found+1]
 absolute=selected*B+found
 return True,absolute,absolute-position-1
def seq(a,b):return [(k,i+1) for i,k in enumerate(range(a,b+1))]
def tail_case(extra,rem):
 a=seq(1,B+extra);pos=B-rem-1;common=a[pos-1][0]
 b=[(common,1)]+[(B+extra+128+i,i+2) for i in range(len(a)-1)]
 return [a,b]
cases=[
 ('sparse_late_SO', [seq(1,2048),seq(1900,3947)],[0,0]),
 ('sparse_late_mixed', [seq(1,2048),seq(1900,3947)],[0,128]),
 ('sparse_late_OS', [seq(1,2048),seq(1900,3947)],[128,128]),
 ('dense_aligned', [seq(1,1025),seq(1,1025)],[0,128]),
 ('dense_alternating', [[(2*j+1,j+1) for j in range(2048)],[(2*j+2,j+1) for j in range(2048)]],[0,128]),
 ('sparse_alternating', [[(128*j+1,j+1) for j in range(128)],[(128*j+65,j+1) for j in range(128)]],[128,0]),
 ('inblock_63', [seq(1,1024),seq(65,1088)],[0,0]),
 ('inblock_64', [seq(1,1024),seq(66,1089)],[0,128]),
 ('tail_1_plus_1',tail_case(1,1),[0,128]),
 ('tail_0_plus_63',tail_case(63,0),[128,0]),
 ('tail_1_plus_63',tail_case(63,1),[0,128]),
 ('tail_0_plus_64',tail_case(64,0),[128,128]),
]
# Shared target key spans last restart anchors of one block and next block.
# Preserve first equal key, all 25 distinct leaf rows and order.
a=seq(1,1020)+[(2000,1021+i) for i in range(25)]+[(2100+i,1046+i) for i in range(100)]
b=[(2000,1)]+[(2200+i,i+2) for i in range(len(a)-1)]
cases.append(('duplicate_restart_block',[a,b],[0,128]))
# Numeric hub IDs >16384, not synthetic max Id, with concrete anchor dictionary.
cases.append(('high_ID_three_stream',[seq(16000,18047),seq(17500,19547),seq(17000,19047)],[128,0,128]))
# K16 root has >256 rows for one hot hub, balanced global counts. Others have
# one matching hub and padding after, no second oversized group.
n=257;hot=5000
streams=[[(hot,j+1) for j in range(n)]+[(hot+1000+j,n+j+1) for j in range(100)]]
for i in range(15):streams.append([(hot,1)]+[(hot+2000+j,j+2) for j in range(n+99)])
cases.append(('streamed_singleton_peers',streams,[0 if i%2==0 else 128 for i in range(16)]))
def encode_rows(streams):
 # Preintern hub/leaf integer tokens through all used endpoints in ascending
 # anchor input order. C488 assigns token1->1, anchor predicate->2, token j>=2->j+1.
 mid=max(max(k,v) for s in streams for k,v in s)
 def ident(x):return x if x==1 else x+1
 return [[(ident(k),ident(v)) for k,v in s] for s in streams],mid
def gather(streams,roles,accelerated):
 # Model only convergence and ordinary group collection, then exact generic
 # group candidate order by (size,index) for independent leaves.
 from itertools import product
 encoded=[encode(s,role) for s,role in zip(streams,roles)]
 pos=[0]*len(streams);blocked=[0]*len(streams);target=1
 out=[];metrics=Counter();witness=[]
 while True:
  converged=True
  for i,s in enumerate(streams):
   while pos[i]<len(s) and s[pos[i]][0]<target:
    current=s[pos[i]][0]
    if accelerated and target>blocked[i] and target-current>=64:
     metrics['attempts']+=1;ok,j,skip=trial(s,encoded[i],pos[i],target,roles[i])
     if ok:
      metrics['admitted']+=1;metrics['skipped']+=skip
      if j==len(s):metrics['exhaust']+=1
      wit=(i,pos[i],target,j,skip);witness.append(wit);pos[i]=j;continue
     metrics['declined']+=1
     c=pos[i]//B;rem=len(encoded[i][c][0])-(pos[i]%B+1);mx=encoded[i][c][0][-1][0]
     if mx<target and rem<64 and c+1<len(encoded[i]):mx=encoded[i][c+1][0][-1][0]
     blocked[i]=mx
    pos[i]+=1;metrics['sequential_advance']+=1
   if pos[i]==len(s):return out,dict(metrics),witness
   if s[pos[i]][0]>target:target=s[pos[i]][0];converged=False
  if not converged:continue
  groups=[]
  for i,s in enumerate(streams):
   first=pos[i]
   while pos[i]<len(s) and s[pos[i]][0]==target:pos[i]+=1
   groups.append(s[first:pos[i]])
  # Per_input original 4096/K; if exactly one stream, root order first
  # and singleton peers fixed. Fixture has no multi-stream explosion.
  cap=4096//len(streams);over=[i for i,g in enumerate(groups) if len(g)>cap]
  assert len(over)<=1
  order=sorted(range(len(groups)),key=lambda i:(len(groups[i]),i))
  if over:order=[over[0]]+[x for x in order if x!=over[0]]
  for vals in product(*(groups[i] for i in order)):
   leaves=[0]*len(groups)
   for i,v in zip(order,vals):leaves[i]=v[1]
   out.append((target,*leaves))
  if target==2**32-1:return out,dict(metrics),witness
  target+=1
def sha_rows(rows):
 h=hashlib.sha256();h.update(b'RMWG_ORDERED_IDS_V1\0')
 for row in rows:
  h.update(pack('<I',len(row)))
  for x in row:h.update(pack('<I',x))
 return h.hexdigest()
def sha_lexical(rows,projection=None):
 h=hashlib.sha256();h.update(b'RMWG_ORDERED_LEXICAL_V1\0')
 for row in rows:
  chosen=row if projection is None else tuple(row[i] for i in projection)
  h.update(pack('<I',len(chosen)))
  for x in chosen:
   assert x!=2 # anchor predicate never projected
   token=x if x==1 else x-1
   term=('<urn:rmwg:e%05d>'%token).encode()
   h.update(pack('<I',len(term)));h.update(term)
 return h.hexdigest()
def control_expectations():
  by_name={name:gather(encode_rows(streams)[0],roles,False)[0] for name,streams,roles in cases}
  s=by_name['sparse_late_mixed']; d=by_name['duplicate_restart_block']; w=by_name['streamed_singleton_peers']
  def record(rows,ordered=True):
    return {'rows':len(rows),'ordered':ordered,'ids_sha256':sha_rows(rows if ordered else sorted(rows)),'lexical_sha256':sha_lexical(rows if ordered else sorted(rows))}
  control={}
  for k in ('worker2','profile','forced_indexed','distinct','subquery','from_named','graph_named'):
    control[k]=record(s,False)
  control['explain']=None;control['ask']={'matched':True}
  control['limit']=record(s[:1]);control['offset']=record(s[1:]);control['order_desc']=record(s[::-1])
  control['filter']=record(s[:1]);control['repeated_leaf']=record([]);control['bound_endpoint']=record([(s[0][0],s[0][2])])
  control['K1']=record([(1,1),(3,3)])
  control['K33']=record([(1,)*34,(3,)*34],False)
  control['default_dataset_delegate']=record(s)
  control['repeated_projection']=record([(r[0],r[0]) for r in d]);control['omitted_projection']=record([(r[0],r[2]) for r in w])
  control['missing_predicate']=record([]);control['pre_cancel']=record([])
  callback={k:record(rows[:n]) for k,rows,n in [('cancel_first',s,1),('cancel_mid',s,75),('cancel_last',s,149),('cancel_duplicate_13',d,13),('throw_first',s,1),('throw_duplicate_13',d,13)]}
  injection={k:record([]) for k in ('Header','ProofAnchor','Prefix','FinalNext')}
  recovery={k:record(by_name['inblock_64'] if k=='ProofAnchor' else s) for k in injection}
  return {'schema':'RMWG_CONTROL_EXPECTED_V1','pure_only':True,'control':control,'callback':callback,'injection':injection,'recovery':recovery}
if __name__=='__main__':print(json.dumps(control_expectations(),sort_keys=True,separators=(',',':')))
