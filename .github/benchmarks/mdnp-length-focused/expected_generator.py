"""Independent exact focused receipt expectations. Pure source, no native."""
import json,sys
oracle={};exec(sys.argv[1],oracle)
cert=json.loads(sys.argv[2]);assert oracle['specs']()==cert
routes={'del':[1,1,0,0,3,0,0],'ins':[1,1,0,0,0,0,0],'two_del':[1,1,0,0,6,0,0],'del_ins':[1,2,0,0,3,0,0],
'negative':[0,0,1,1,3,1,1],'none':[0]*7,'callback_cancel':[0,0,1,1,0,0,0],
'post_cancel':[0,0,1,1,3,1,0],'ordinary_cancel':[1,1,0,0,0,0,0],'clone_cancel':[1,0,0,0,0,0,0]}
routes={k:v+[0,0,0] for k,v in routes.items()}
for k in ('negative','callback_cancel','post_cancel'):routes[k][7]=1
routes['negative'][9]=1
routes['cold_reject']=routes['del'][:7]+[1,1,0]
expect=[]
def add(name,off,on=None,d=0,a=0,r0=0,r1=None,bound=65535):
 expect.append({'id':len(expect)+1,'name':name,'off':routes[off]+[d,a,r0,65535],'on':routes[on or off]+[d,a,r0 if r1 is None else r1,bound]})
def maxiri(rows):
 return max(len(t.encode()) for row in rows for t in row if t.startswith('<') and t.endswith('>'))
small=maxiri(oracle['small']);assert maxiri(oracle['dense'])==26 and maxiri(oracle['sparse'])==28
for j,c in enumerate(cert):
 for k,(d,a) in enumerate(c['counts']):
  baseline='del_ins' if j==18 else 'two_del' if j==17 else 'ins' if j==19 or (j in (9,12,16) and k==1) else 'del'
  on='negative' if j in (7,10) else baseline
  add(c['label']+'_'+str(k),baseline,on,d,a,bound={'dense':26,'sparse':28,'small':small,'emptied':small}[c['kind']])
for kind in ('dense','sparse'):
 for n in (4095,4096,4097):
  add('size_'+kind+'_'+str(n),'del','del' if n<4096 else 'negative',bound=26 if kind=='dense' else 28)
for i in range(3):add('large_missing_'+str(i),'del','negative',bound=26)
for name in ('equal_length_missing','short_missing'):add(name,'del',bound=26)
L=len('<urn:arbitrary:'+'x'*100+'>')
add('insert_cross_ceiling','ins',a=1,bound=26)
add('equal_long_missing','del',bound=L)
add('longer_arbitrary_missing','del','negative',bound=L)
add('delete_highest_known','del',d=1,bound=L)
add('orphan_ceiling_stays','del',bound=L)
add('old_root_ceiling_retained','del','negative',bound=26)
add('known_long_escaped_alias','del',d=1,bound=L)
add('literal_fallback','del','cold_reject',bound=26);add('utf8_fallback','del','cold_reject',bound=26)
add('insert_255','ins',a=1,bound=26)
add('miss_256_before_saturation','del','negative',bound=255)
add('insert_256','ins',a=1,bound=255)
add('saturated_missing','del',bound=256)
add('known_256','del',d=1,bound=256)
for name in ('unsupported_where','malformed','pre_cancel'):add(name,'none',r0=1)
add('clone_bad_alloc','clone_cancel',r0=1,bound=26)
add('ordinary_callback_cancel','ordinary_cancel',r0=1,bound=26)
add('proof_callback_cancel','ordinary_cancel','callback_cancel',r0=1,bound=26)
add('proof_post_cancel','del','post_cancel',r0=0,r1=1,bound=26)
add('proof_mismatch_no_replay','del','callback_cancel',r0=0,r1=1,bound=26)
add('large_owner_freeze_stage','del',d=1,bound=28)
add('large_owner_missing','del','negative',bound=28)
add('large_owner_novel_insert','ins',a=1,bound=28)
add('large_owner_inserted_known','del',d=1,bound=len('<urn:owner:'+'n'*100+'>'))
P=len('<urn:persisted:'+'k'*95+'>')
add('eager_snapshot_missing','del','negative',bound=P)
add('eager_snapshot_known','del',d=1,bound=P)
W=len('<urn:wal:'+'w'*140+'>')
add('eager_wal_missing','del','negative',bound=W)
add('eager_wal_known','del',d=1,bound=W)
add('disk_not_admitted','none',r0=1)
assert len(expect)==82 and sum(x['on'][2] for x in expect)==20 # admit includes two cancelled and mismatch paths
# Small graph branch receives the previous 77 exact cases unchanged except the newly proven route.
for x in expect:
 name=x['name']; old=x['on']
 if x['id']<=40:
  j,k=divmod(x['id']-1,2);c=cert[j]
  before=c['initial_count']+sum(a-d for d,a in c['counts'][:k]);gate=int(before<4096)
 else:gate=int(name in ('size_dense_4095','size_sparse_4095'))
 accepted=int(x['id'] in (7,8))
 if accepted:old=routes['negative']+old[10:]
 x['off']=x['off'][:10]+[0,0]+x['off'][10:]
 x['on']=old[:10]+[gate,accepted]+old[10:]
tail=expect[77:];expect=expect[:77]
def smalladd(name,off,on=None,d=0,a=0,r0=0,r1=None,bound=24,gate=1,accepted=0):
 add(name,off,on,d,a,r0,r1,bound)
 x=expect[-1];x['off']=x['off'][:10]+[0,0]+x['off'][10:];x['on']=x['on'][:10]+[gate,accepted]+x['on'][10:]
smalladd('small_empty_all_three','del',bound=0)
smalladd('small_size1_all_three','del','negative',accepted=1)
for name in ('small_one_long','small_two_long'):smalladd(name,'del')
for name in ('small_long_literal_fallback','small_long_utf8_fallback'):smalladd(name,'del','cold_reject',accepted=1)
smalladd('small_escaped_known_canonical','del')
smalladd('small_escaped_absent_canonical','del','negative',accepted=1)
for name in ('small_variable_data','small_malformed_data'):smalladd(name,'none',r0=1,bound=65535,gate=0)
smalladd('small_insert_all_three','ins',a=1)
smalladd('small_multi_all_three','del_ins')
smalladd('small_two_delete_rows','two_del')
H=len('<urn:history:'+'h'*90+'>')
smalladd('small_history_insert','ins',a=1)
smalladd('small_history_delete','del',d=1,bound=H)
smalladd('small_history_conservative','del',bound=H)
smalladd('small_old_root_bound','del','negative',accepted=1)
smalladd('small_saturated_insert','ins',a=1)
smalladd('small_saturated_all_three','del',bound=256)
smalladd('small_all_three_size_4095','del','negative',bound=26,accepted=1)
smalladd('small_all_three_size_4096','del','negative',bound=26,gate=0)
smalladd('small_pre_cancel','none',r0=1,bound=65535,gate=0)
smalladd('small_clone_bad_alloc','clone_cancel',r0=1)
smalladd('small_proof_callback_cancel','ordinary_cancel','callback_cancel',r0=1,accepted=1)
smalladd('small_proof_post_cancel','del','post_cancel',r0=0,r1=1,accepted=1)
smalladd('small_proof_mismatch_no_replay','del','callback_cancel',r0=0,r1=1,accepted=1)
assert len(expect)==103
for x in tail:x['id']=len(expect)+1;expect.append(x)
assert len(expect)==108 and all(len(x['off'])==16 and len(x['on'])==16 for x in expect)
print(json.dumps(expect,sort_keys=True,separators=(',',':'))+'\n',end='')
