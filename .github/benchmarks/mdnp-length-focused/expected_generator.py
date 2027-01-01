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
print(json.dumps(expect,sort_keys=True,separators=(',',':'))+'\n',end='')
