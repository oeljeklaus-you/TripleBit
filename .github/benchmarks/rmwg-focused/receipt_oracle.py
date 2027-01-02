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
class Injected(Exception):pass
def trial(rows,blocks,position,target,role,metrics,inject=None):
 def stop(stage):
  if inject==stage:raise Injected(stage)
 def header(i):
  stop('Header')
  metrics['headers']+=1;return blocks[i][0]
 c=position//B;row=position%B+1;end=len(blocks[c][0]);current_key=rows[position][0]
 if target<=current_key or target-current_key<64:return False,None,0
 prior=blocks[c][0];bi=c+1;be=len(blocks)
 if prior[-1][0]>=target or end-row<64 or bi==be:return False,None,0
 prior=header(c)
 base=bi;lo=base;hi=be;width=1
 while lo<hi:
  span=hi-base;probe=base+min(width-1,span-1)
  if header(probe)[-1][0]>=target:hi=probe+1;break
  lo=probe+1
  if lo==hi:break
  width=span if width>=span-width else width*2
 while lo<hi:
  mid=lo+(hi-lo)//2
  if header(mid)[-1][0]<target:lo=mid+1
  else:hi=mid
 if lo==be:return True,len(rows),len(rows)-position-1
 selected=lo;first=0
 header(selected)
 pairs,data,rest,offset=blocks[selected]
 assert first<len(pairs)
 def anchor(r):
  assert r%I==0
  pair,after=decode(data,rest[r//I],role)
  metrics['search_anchors']+=1;metrics['search_bytes']+=after-rest[r//I]
  return pair[0]
 lo=(first+I-1)//I;hi=(len(pairs)+I-1)//I
 while lo<hi:
  mid=lo+(hi-lo)//2
  if anchor(mid*I)<target:lo=mid+1
  else:hi=mid
 finish=min(len(pairs),lo*I)
 found=first if lo==0 else max(first,(lo-1)*I)
 def restore(r):
  off=rest[r//I]
  for _ in range(r%I):
   stop('Prefix')
   start=off;_,off=decode(data,off,role);metrics['prefix_decodes']+=1;metrics['prefix_bytes']+=off-start
  assert off==offset[r]
  return off
 if found<finish:
  off=restore(found)
  while found<finish:
   start=off;pair,off=decode(data,off,role);metrics['finish_decodes']+=1;metrics['finish_bytes']+=off-start
   if pair[0]>=target:break
   found+=1
 assert found<len(pairs)
 off=restore(found);stop('FinalNext');pair,after=decode(data,off,role)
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
# New initial-prefix-only holdouts, all balanced resident streams.
cases.extend([
 ('low_ID_three_stream',[seq(1000,3047),seq(2500,4547),seq(2000,4047)],[128,0,128]),
 ('high_ID_no_prefix',[seq(16000,17024),seq(16000,17024)],[0,128]),
 ('thin_initial_gap',[[(100*i+1,i+1) for i in range(64)],seq(10000,10063)],[0,128]),
 ('late_gap_no_prefix',[[(1,1)]+[(1000+i,i+2) for i in range(2047)],[(1,1)]+[(2500+i,i+2) for i in range(2047)]],[128,0]),
 ('initial_exhaust',[seq(1,65),seq(1000,1064)],[0,128]),
 ('cross_exhaust',[seq(1,1025),seq(2000,3024)],[0,128]),
 ('cross_duplicate_target',[seq(1,1024)+[(2000,1025+i) for i in range(25)]+[(2100+i,1050+i) for i in range(100)],[(2000,1)]+[(2200+i,i+2) for i in range(1148)]],[0,128]),
])
# New fixtures separate from original 22; exact C++ generated sources.
b=[(1900,i+1) for i in range(1400)]+[(1901+i,1401+i) for i in range(648)]
cases.append(('star_oversized_crossing',[seq(1,2048),b,seq(1900,3947)],[0,128,0]))
def wide(x,y,z):
 a=seq(1,1024)+[(1900,1025+i) for i in range(x)]
 b=[(1900,i+1) for i in range(y)]
 c=[(1900,i+1) for i in range(z)]
 a += [(3000+i,1025+x+i) for i in range(2048-len(a))]
 b += [(6000+i,1+y+i) for i in range(2048-len(b))]
 c += [(9000+i,1+z+i) for i in range(2048-len(c))]
 return [a,b,c]
cases.extend([('star_wide_tie',wide(3,2,2),[0,128,0]),('star_wide_distinct',wide(3,2,4),[128,0,128])])
b=[(1900+i,i+1) for i in range(1023)]+[(2923,1024),(2923,1025)]+[(2924+i,1026+i) for i in range(1022)]+[(3946,2048),(3946,2049)]+[(3947+i,2050+i) for i in range(1023)]
cases.extend([('star_conservative_chain',[seq(1,3072),b,seq(1900,4971)],[0,128,0]),('star_header_four',[seq(1,4096),seq(3900,7995)],[0,128]),('star_header_five',[seq(1,5120),seq(4900,10019)],[128,0])])
def root_trace(streams,roles,anchors,stop_at=None):
 k=len(streams);out={'inputs':[],'headers':[],'buckets':[0]*3,'reads':0,'selected':False}
 if not 2<=k<=3 or not all(streams):return out
 cap=4096//k;small=min(map(len,streams));large=max(map(len,streams));target=max(s[0][0] for s in streams)
 for i,(s,role) in enumerate(zip(streams,roles)):
  out['reads']+=1
  if i==stop_at:return out
  blocks=encode(s,role);out['buckets'][i]=len(blocks)
  if not 1<=len(blocks)<=4:return out
  chain=upper=prev=total=0
  for j,(pairs,raw,rest,offset) in enumerate(blocks):
   lo,hi=pairs[0][0],pairs[-1][0];n=len(pairs)
   out['headers'].append([i,j,lo,hi,n,int(role==128),len(raw),len(rest)])
   chain=chain+n if total and prev==lo else n
   if chain>cap:return out
   upper=max(upper,chain);prev=hi;total+=n
  assert total==len(s)
  out['inputs'].append([anchors+2+i,s[0][0],blocks[0][0][-1][0],len(blocks[0][0]),upper,total,int(len(blocks)>1),int(role==128)])
 out['selected']=large//small<16 and any(len(s)>B and s[B-1][0]<target and target-s[0][0]>=64 for s in streams)
 return out
def encode_rows(streams):
 # Preintern hub/leaf integer tokens through all used endpoints in ascending
 # anchor input order. C488 assigns token1->1, anchor predicate->2, token j>=2->j+1.
 mid=max(max(k,v) for s in streams for k,v in s)
 def ident(x):return x if x==1 else x+1
 return [[(ident(k),ident(v)) for k,v in s] for s in streams],mid
def eligible(streams):
 if not 2<=len(streams)<=3 or not all(streams) or max(map(len,streams))//min(map(len,streams))>=16:return False
 cap=4096//len(streams)
 for s in streams:
  if (len(s)+B-1)//B>4:return False
  chain=prev=0
  for at in range(0,len(s),B):
   block=s[at:at+B]
   chain=chain+len(block) if at and prev==block[0][0] else len(block)
   if chain>cap:return False
   prev=block[-1][0]
 target=max(s[0][0] for s in streams)
 return any(len(s)>B and s[B-1][0]<target and target-s[0][0]>=64 for s in streams)

def gather(streams,roles,accelerated,max_outputs=None,inject=None):
 # Model only convergence and ordinary group collection, then exact generic
 # group candidate order by (size,index) for independent leaves.
 from itertools import product
 encoded=[encode(s,role) for s,role in zip(streams,roles)]
 pos=[0]*len(streams);blocked=[0]*len(streams);target=1
 out=[];metrics=Counter();witness=[]
 def next_decode(i,j):
  if j>=len(streams[i]):return
  off=encoded[i][j//B][3];metrics['next_rows']+=1;metrics['next_bytes']+=off[j%B+1]-off[j%B]
 for i in range(len(streams)):next_decode(i,0)
 if accelerated and eligible(streams):
  prefix_target=max(s[0][0] for s in streams)
  if prefix_target-min(s[0][0] for s in streams)>=64:
   for i,s in enumerate(streams):
    if prefix_target-s[0][0]<64:continue
    metrics['attempts']+=1
    try:ok,j,skip=trial(s,encoded[i],0,prefix_target,roles[i],metrics,inject)
    except Injected:return out,dict(metrics),witness
    if ok:
     metrics['admitted']+=1;metrics['skipped']+=skip
     if j==len(s):metrics['exhaust']+=1
     witness.append((i,0,prefix_target,j,skip));pos[i]=j;next_decode(i,j)
     if j==len(s):break
    else:metrics['declined']+=1
 while True:
  converged=True
  for i,s in enumerate(streams):
   while pos[i]<len(s) and s[pos[i]][0]<target:
    pos[i]+=1;next_decode(i,pos[i]);metrics['sequential_advance']+=1
   if pos[i]==len(s):return out,dict(metrics),witness
   if s[pos[i]][0]>target:target=s[pos[i]][0];converged=False
  if not converged:continue
  groups=[]
  for i,s in enumerate(streams):
   first=pos[i]
   while pos[i]<len(s) and s[pos[i]][0]==target:
    pos[i]+=1;next_decode(i,pos[i])
   groups.append(s[first:pos[i]])
  # Per_input original 4096/K; if exactly one stream, root order first
  # and singleton peers fixed. Fixture has no multi-stream explosion.
  cap=4096//len(streams);over=[i for i,g in enumerate(groups) if len(g)>cap]
  assert len(over)<=1
  order=sorted(range(len(groups)),key=lambda i:(len(groups[i]),i))
  if over:order=[over[0]]+[x for x in order if x!=over[0]]
  if accelerated and eligible(streams):
   metrics['root_groups']+=1
   h=metrics.get('root_hash',14695981039346656037)
   for x in (target,len(groups),*[len(g) for g in groups],*order):
    for j in range(8):h=((h^((x>>(8*j))&255))*1099511628211)&((1<<64)-1)
   metrics['root_hash']=h
  for vals in product(*(groups[i] for i in order)):
   leaves=[0]*len(groups)
   for i,v in zip(order,vals):leaves[i]=v[1]
   out.append((target,*leaves))
   if max_outputs is not None and len(out)==max_outputs:return out,dict(metrics),witness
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
def fingerprint(rows):
 h=14695981039346656037
 for row in rows:
  for x in (len(row),*row):
   for j in range(4):h=((h^((x>>(8*j))&255))*1099511628211)&((1<<64)-1)
 return str(h)
counts=['sequential_advance','attempts','declined','admitted','exhaust','skipped','headers','proof_anchors','proof_bytes','search_anchors','search_bytes','prefix_decodes','prefix_bytes','finish_decodes','finish_bytes','next_rows','next_bytes']
by_name={name:(encode_rows(streams)[0],roles,encode_rows(streams)[1]) for name,streams,roles in cases}
def physical_witness(w,streams,roles):
 i,held,target,selected,skip=w
 packed=encode(streams[i],roles[i]);old=held//B;old_row=held%B+1
 old_state=[old+1,old_row,len(packed[old][0]),packed[old][3][old_row]]
 if selected==len(streams[i]):new_state=[len(packed),len(packed[old][0]),len(packed[old][0]),len(packed[old][1])]
 else:
  new=selected//B;new_row=selected%B+1;new_state=[new+1,new_row,len(packed[new][0]),packed[new][3][new_row]]
 return list(w)+old_state+new_state
def physical(name,on,max_outputs=None,inject=None):
 streams,roles,anchors=by_name[name]
 rows,metrics,witness=gather(streams,roles,on,max_outputs,inject)
 return {'eligible':int(on and eligible(streams)),'count':len(rows),'fingerprint':fingerprint(rows),'counters':[metrics.get(k,0) for k in counts],
 'witnesses':[physical_witness(w,streams,roles) for w in witness[:8]],'roles':[[2 if role==128 else 0,anchors+2+i] for i,role in enumerate(roles)],
 'patterns':len(roles),'root_group_events':metrics.get('root_groups',0),'root_group_hash':str(metrics.get('root_hash',14695981039346656037))}
def expected_receipts():
 out={}
 for on in (False,True):
  arr={}
  for name in by_name: arr[name]=physical(name,on)
  s=gather(*by_name['sparse_late_mixed'][:2],False)[0]
  d=gather(*by_name['duplicate_restart_block'][:2],False)[0]
  w=gather(*by_name['streamed_singleton_peers'][:2],False)[0]
  # Exact c488 QueryPlan::Strategy ABI: Empty0, Identity1, SerialScan2,
  # ParallelScan3, IndexedJoin4, SemiJoin5, MergeJoin6, ParallelJoin7, Algebra8.
  # Hook observes only execute_query runtime strategy, not outer algebra plan.
  baseline=physical('sparse_late_mixed',False)
  first=physical('sparse_late_mixed',False,1)
  def control(id,rows,bag=False,status='ok',route=None,metrics=None,roles=None,plan=-1):
   assert route is not None
   arr[id]={'count':len(rows),'fingerprint':fingerprint(sorted(rows) if bag else rows),'status':status,'control':True,
       'route':route,'counters':metrics if metrics is not None else [0]*17,
       'roles':roles if roles is not None else [],'witnesses':[],'plan':plan}
  def natural_control(id,rows,bag=False,status='ok',workers=1,provenance=1,slots=3,trace=baseline,plan=-1):
   control(id,rows,bag,status,[1,1,6,1,0,workers,provenance,2,slots,2,0,0,0],trace['counters'],trace['roles'],plan)
  natural_control('worker2',s,True,workers=2)
  natural_control('profile',s,True,provenance=0,plan=6)
  control('explain',[],route=[1,1,6,1,0,1,0,2,3,0,0,0,0],plan=6)
  control('forced_indexed',s,True,route=[1,1,4,0,0,1,0,2,3,0,0,0,0],plan=4)
  natural_control('ask',[],status='ask1',provenance=0,trace=first)
  natural_control('distinct',s,True)
  natural_control('limit',s[:1],trace=first)
  natural_control('offset',s[1:])
  # ORDER/FILTER outer public Store call: algebra invokes one resident basic_group.
  # No stats -> no filter_probe binding. Both full ordinary merge scans, but
  # execute_basic is not natural_store_select even though public provenance remains.
  natural_control('order_desc',list(reversed(s)))
  natural_control('filter',s[:1])
  # Shared repeated leaf makes every group fail the equality, but original merge
  # still collects all aligned groups and advances exactly as full reference.
  natural_control('repeated_leaf',[],slots=2)
  # One-bound stream estimate1 vs 2048, ratio>=16 -> IndexedJoin, no MergeInput.
  control('bound_endpoint',[(s[0][0],s[0][2])],route=[1,1,4,0,0,1,1,2,2,0,0,0,0])
  # Both subquery and outer remaining step are single algebra scans, neither
  # enters execute_query. Public select provenance remains set before delegation.
  control('subquery',s,True,route=[0,0,0,0,0,0,1,0,0,0,0,0,0])
  # Dataset::run directly uses algebra; one resident two-pattern basic_group,
  # no public Store select hook for FROM/named GRAPH.
  natural_control('from_named',s,True,provenance=0)
  natural_control('graph_named',s,True,provenance=0)
  control('K1',[(1,1),(3,3)],route=[1,1,2,0,0,1,1,1,2,0,0,0,0])
  # K33 actual MergeJoin, fixed registration array too small: no cursor role
  # matrix and no physical scan metrics, not a fabricated non-merge plan.
  control('K33',[(1,)*34,(3,)*34],True,route=[1,1,6,1,0,1,1,33,34,33,0,0,0])
  control('missing_predicate',[],route=[1,1,0,0,0,1,1,2,3,0,0,0,0])
  # Public hook sets provenance before execute_query first cancelled check.
  control('pre_cancel',[],status='cancel',route=[0,0,0,0,0,0,1,0,0,0,0,0,0])
  arr['default_dataset_delegate']=physical('sparse_late_mixed',on)
  arr['repeated_projection']=physical('duplicate_restart_block',False);arr['repeated_projection']['fingerprint']=fingerprint([(r[0],r[0]) for r in d])
  arr['omitted_projection']=physical('streamed_singleton_peers',False);arr['omitted_projection']['fingerprint']=fingerprint([(r[0],r[2]) for r in w])
  natural_control('escaped_predicate',s)
  skew,_=encode_rows([seq(1,2048),seq(1900,1900)])
  skew_rows=gather(skew,[0,128],False)[0]
  control('skew_indexed',skew_rows,True,route=[1,1,4,0,0,1,1,2,3,0,0,0,0])
  control('missing_projection',[],status='bad_projection',route=[0,0,0,0,0,0,1,0,0,0,0,0,0])
  arr['reentrant']=physical('sparse_late_mixed',on)
  for id,name,n in [('cancel_first','sparse_late_mixed',1),('cancel_mid','sparse_late_mixed',75),('cancel_last','sparse_late_mixed',149),('cancel_duplicate_13','duplicate_restart_block',13),('throw_first','sparse_late_mixed',1),('throw_duplicate_13','duplicate_restart_block',13)]:
   arr[id]=physical(name,on,n);arr[id]['status']='throw' if id.startswith('throw') else 'cancel'
  for stage in ('Header','ProofAnchor','Prefix','FinalNext'):
   name='inblock_64' if stage=='ProofAnchor' else 'sparse_late_mixed'
   if stage=='ProofAnchor':
    arr['inject_'+stage]=physical(name,False);arr['inject_'+stage]['status']='declined'
   elif on:
    arr['inject_'+stage]=physical(name,True,inject=stage);arr['inject_'+stage]['status']='cancel';arr['inject_'+stage]['injected']=1;arr['inject_'+stage]['stage']={'Header':1,'ProofAnchor':2,'Prefix':4,'FinalNext':6}[stage]
   else:
    arr['inject_'+stage]={'count':0,'fingerprint':fingerprint([]),'status':'not_applicable','not_applicable':True}
   arr['post_'+stage]=physical(name,on)
  for id,name,projection,nested in [('star_wide_tie_permutation','star_wide_tie',[2,0,3,1],0),('star_wide_distinct_permutation','star_wide_distinct',[3,2,0,1],0),('star_reentrant_replace','star_wide_distinct',[3,2,0,1],3)]:
   arr[id]=physical(name,on);rr=gather(*by_name[name][:2],False)[0]
   arr[id]['fingerprint']=fingerprint([tuple(row[i] for i in projection) for row in rr])
  for name,cut in [('first',1),('mid',6),('last',12)]:
   for flag in ('cancel','throw'):
    arr['star_'+flag+'_'+name]=physical('star_wide_tie',on,cut);arr['star_'+flag+'_'+name]['status']=flag
  for id,e in arr.items():
   if e.get('not_applicable'):
    e.update(route=[0]*13,counters=[0]*17,roles=[],witnesses=[],plan=-1)
   elif not e.get('control'):
    n=e['patterns'];e.update(route=([0,0,0,0,1,1,1,n,n+1,n,1,e.get('injected',0),e.get('stage',0)] if e['eligible'] else [1,1,6,1,0,1,1,n,n+1,n,1,e.get('injected',0),e.get('stage',0)]),plan=-1)
  for id,e in arr.items():
   pre=reads=dispatch=nested=0
   trace={'inputs':[],'headers':[],'buckets':[0]*3,'reads':0,'selected':False}
   if id=='reentrant':nested=e['count']
   if id=='star_reentrant_replace':nested=3
   if on and not e.get('not_applicable'):
    if not e.get('control'):
     pre=1
     aliases={'default_dataset_delegate':'sparse_late_mixed','reentrant':'sparse_late_mixed','repeated_projection':'duplicate_restart_block','omitted_projection':'streamed_singleton_peers',
      'cancel_first':'sparse_late_mixed','cancel_mid':'sparse_late_mixed','cancel_last':'sparse_late_mixed','cancel_duplicate_13':'duplicate_restart_block','throw_first':'sparse_late_mixed','throw_duplicate_13':'duplicate_restart_block',
      'star_wide_tie_permutation':'star_wide_tie','star_wide_distinct_permutation':'star_wide_distinct','star_reentrant_replace':'star_wide_distinct'}
     for stage in ('Header','ProofAnchor','Prefix','FinalNext'):
      for prefix in ('inject_','post_'):aliases[prefix+stage]='inblock_64' if stage=='ProofAnchor' else 'sparse_late_mixed'
     for suffix in ('first','mid','last'):
      for flag in ('cancel','throw'):aliases['star_'+flag+'_'+suffix]='star_wide_tie'
     name=aliases.get(id,id)
     if id not in ('repeated_projection','omitted_projection'):
      trace=root_trace(*by_name[name])
     assert trace['selected']==bool(e['eligible']),(id,trace['selected'],e['eligible'])
     dispatch=e['eligible'];reads=trace['reads']
    elif id in ('distinct','limit','offset','order_desc','filter','repeated_leaf','bound_endpoint','subquery','missing_predicate','pre_cancel','escaped_predicate','missing_projection','skew_indexed','K1','K33'):
     pre=1
     if id=='missing_predicate':trace=root_trace(*by_name['sparse_late_mixed'],stop_at=1)
     elif id=='escaped_predicate':trace=root_trace(*by_name['sparse_late_mixed'],stop_at=0)
     elif id=='skew_indexed':
      streams,anchor=encode_rows([seq(1,2048),seq(1900,1900)]);trace=root_trace(streams,[0,128],anchor)
     reads=trace['reads']
   e['route'] += [pre,reads,dispatch,nested]
   e['root_meta']=[len(trace['inputs']),len(trace['headers']),e.pop('root_group_events',0),e.pop('root_group_hash','14695981039346656037'),dispatch]
   e['root_bucket_counts']=trace['buckets'];e['root_inputs']=trace['inputs'];e['root_headers']=trace['headers']

  out['on' if on else 'off']=arr
 return out
def compact_certificate(full):
 # Canonical source compression only; no runtime record is dropped.
 # Defaults are expanded by independently recomputing full expected receipts.
 defaults={'root_meta':[0,0,0,'14695981039346656037',0],'root_bucket_counts':[0,0,0],'root_inputs':[],'root_headers':[]}
 return {role:{id:{k:v for k,v in e.items() if k not in defaults or v!=defaults[k]} for id,e in rows.items()} for role,rows in full.items()}
if __name__=='__main__':print(json.dumps(compact_certificate(expected_receipts()),sort_keys=True,separators=(',',':')))
