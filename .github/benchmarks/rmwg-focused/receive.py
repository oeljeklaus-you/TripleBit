"""RMWG focused receiver draft. No process, files or provider. Strict typed receipt replay."""
import re
MAX=(1<<64)-1
ORDER=('sparse_late_SO','sparse_late_mixed','sparse_late_OS','dense_aligned','dense_alternating','sparse_alternating','inblock_63','inblock_64','tail_1_plus_1','tail_0_plus_63','tail_1_plus_63','tail_0_plus_64','duplicate_restart_block','high_ID_three_stream','streamed_singleton_peers','low_ID_three_stream','high_ID_no_prefix','thin_initial_gap','late_gap_no_prefix','initial_exhaust','cross_exhaust','cross_duplicate_target','worker2','profile','explain','forced_indexed','ask','distinct','limit','offset','order_desc','filter','repeated_leaf','bound_endpoint','subquery','from_named','graph_named','K1','K33','default_dataset_delegate','repeated_projection','omitted_projection','missing_predicate','pre_cancel','escaped_predicate','missing_projection','skew_indexed','cancel_first','cancel_mid','cancel_last','cancel_duplicate_13','throw_first','throw_duplicate_13','reentrant','inject_Header','post_Header','inject_ProofAnchor','post_ProofAnchor','inject_Prefix','post_Prefix','inject_FinalNext','post_FinalNext','star_oversized_crossing','star_wide_tie','star_wide_distinct','star_conservative_chain','star_header_four','star_header_five','star_wide_tie_permutation','star_wide_distinct_permutation','star_cancel_first','star_throw_first','star_cancel_mid','star_throw_mid','star_cancel_last','star_throw_last','star_reentrant_replace')
def need(ok,msg):
 if not ok: raise ValueError(msg)
def u(text,maxval=MAX):
 need(type(text) is str and re.fullmatch(r'0|[1-9][0-9]{0,19}',text) is not None,'unsigned syntax')
 n=int(text);need(n<=maxval,'unsigned bound');return n
def tup(text,n,maxval=MAX):
 xs=text.split(',');need(len(xs)==n,'tuple width');return [u(x,maxval) for x in xs]
def matrix(text,width,maxrows):
 if text=='':return []
 xs=text.split(';');need(len(xs)<=maxrows,'matrix rows')
 return [tup(x,width) for x in xs]
def parse(role,raw,expected):
 need(role in ('off','on') and type(raw) is bytes and 0<len(raw)<=65536,'role/receipt bound')
 need(raw.endswith(b'\n') and all(x in (9,10) or 32<=x<=126 for x in raw),'strict ASCII printable/TAB/LF closure')
 parts=raw.split(b'\n')
 need(len(parts)==80 and parts[-1]==b'','literal LF record closure')
 lines=[line.decode('ascii') for line in parts[:-1]]
 need(len(lines)==79 and lines[0]=='RMWG_START '+role and lines[-1]=='RMWG_TERMINAL 77','receipt envelope')
 need(set(expected)==set(ORDER),'expected roster')
 out={}
 for id,line in zip(ORDER,lines[1:-1]):
  f=line.split('\t');need(len(f)==14 and f[0]=='RMWG_CASE' and f[1]==id,'case envelope/order')
  e=expected[id];status=e.get('status','ok')
  need(f[2]==status and u(f[3],4096)==e['count'] and str(u(f[4]))==e['fingerprint'],'terminal/full-row comparison fingerprint')
  plan=-1 if f[5]=='-1' else u(f[5],8)
  need(plan==e['plan'],'exact plan strategy enum')
  route=tup(f[6],17);metrics=tup(f[7],17);roles=matrix(f[8],2,32);witness=matrix(f[9],13,8)
  seen,calls,strategy,merge,eligible,workers,provenance,patterns,slots,scans,dictchecks,injected,stage,preflight,headers,dispatched,nested=route
  need(seen in (0,1) and merge in (0,1) and eligible in (0,1) and provenance in (0,1) and
       calls<=8192 and strategy<=8 and workers<=64 and patterns<=64 and slots<=128 and scans<=64 and dictchecks<=1 and injected<=1 and stage<=6 and preflight<=1 and headers<=3*preflight and dispatched==eligible and nested<=4096,'route ranges')
  need(len(roles)==(scans if scans<=32 else 0) and all(x[0] in (0,2) and x[1]>0 for x in roles),'role matrix')
  need((seen==1)==(calls>0),'route seen')
  need(metrics[2]+metrics[3]<=metrics[1] and metrics[4]<=metrics[3] and metrics[5]>=64*metrics[3],'physical accounting')
  need(len(witness)==min(8,metrics[3]) and all(w[0]<scans and w[3]>w[1] and w[4]==w[3]-w[1]-1 and w[4]>=64 and 0<w[6]<=w[7]<=1024 and 0<w[8]<=10240 and 0<w[10]<=w[11]<=1024 and 0<w[12]<=10240 for w in witness),'witness positions')
  meta=tup(f[10],5);buckets=tup(f[11],3);inputs=matrix(f[12],8,3);headers_raw=matrix(f[13],8,12)
  root_inputs,root_headers,group_events,group_hash,graph_match=meta
  need(root_inputs==len(inputs)<=3 and root_headers==len(headers_raw)<=12 and group_events<=4096 and graph_match==dispatched and all(x<=5 for x in buckets),'closed explicit bounded root proof')
  need(all(x[0]>0 and 0<x[1]<=x[2] and 0<x[3]<=1024 and 0<x[4]<=4096//max(2,scans) and x[5]>=x[3] and x[6] in (0,1) and x[7] in (0,1) for x in inputs),'exact bounded root input ranges')
  need(all(x[0]<3 and x[1]<4 and 0<x[2]<=x[3] and 0<x[4]<=1024 and x[5] in (0,1) and 2*x[4]<=x[6]<=10*x[4] and x[7]==(x[4]-1)//8+1 for x in headers_raw),'actual ordered header ranges')
  need([root_inputs,root_headers,group_events,str(group_hash),graph_match]==e['root_meta'] and buckets==e['root_bucket_counts'] and inputs==e['root_inputs'] and headers_raw==e['root_headers'],'exact observed private bounded-star proof and group order digest')
  # Every case uses exact source-derived route and physical receipt.
  # No arbitrary same-enum identity, fake zero unsupported route or loose
  # ordinary counters. Enum 6 is MergeJoin; enum 4 is IndexedJoin.
  projected=route[:]
  if e.get('preflight_optional'):
   need(preflight in (0,1) and headers==dispatched==0,'bounded parser-route preflight only');projected[13]=e['route'][13]
  need(projected==e['route'],'exact source-derived route')
  need(metrics==e['counters'] and roles==e['roles'] and witness==e['witnesses'],'physical decoder/cursor/witness exact')
  if e.get('not_applicable'):
   need(not any(route) and not any(metrics) and not roles and not witness,'OFF injection no invocation')
  elif e.get('control'):
   need(eligible==0 and injected==0 and stage==0 and not any(metrics[1:15]) and not witness,'unsupported route no accelerated work')
  else:
   n=e['patterns']
   want=[0,0,0,0,1,1,1,n,n+1,n,1,e.get('injected',0),e.get('stage',0)] if e['eligible'] else [1,1,6,1,0,1,1,n,n+1,n,1,e.get('injected',0),e.get('stage',0)]
   need(route[:13]==want,'actual generic natural MergeJoin or separate proved private root with no generic plan event')
  out[id]={'status':f[2],'count':u(f[3]),'fingerprint':f[4],'plan':plan,'route':route,'counters':metrics,'roles':roles,'witnesses':witness,'root_meta':[root_inputs,root_headers,group_events,str(group_hash),graph_match],'root_bucket_counts':buckets,'root_inputs':inputs,'root_headers':headers_raw}
 return out
def compare(off,on):
 need(tuple(off)==tuple(on)==ORDER,'both ordered roles')
 for id in ORDER:
  a,b=off[id],on[id]
  need((a['count'],a['fingerprint'])==(b['count'],b['fingerprint']),'role same exact reference')
  if id.startswith('inject_') and id!='inject_ProofAnchor':
   need(a['status']=='not_applicable' and b['status']=='cancel','injection inverse');continue
  need(a['status']==b['status'] and a['plan']==b['plan'],'role status/plan')
  if b['route'][15]==0:
   # Root preflight may differ, but all declined controls retain the original
   # actual plan/route and exact ordinary physical/callback counters.
   need(a['route'][:13]==b['route'][:13] and a['route'][16]==b['route'][16] and
        a['counters']==b['counters'] and a['roles']==b['roles'] and a['witnesses']==b['witnesses'],
        'exact stable ordinary control receipt')
  else:
   need(a['route'][2]==6 and b['route'][:4]==[0,0,0,0] and a['roles']==b['roles'] and b['route'][4]==1 and b['root_meta'][4]==1,'old actual MergeJoin and separately proved private root topology; no invented generic plan')
 return True
