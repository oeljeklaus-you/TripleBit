"""HARD source-only exact tiny callback receipt model. No native authority."""
import json,hashlib
TABLE=json.loads("[[\"tiny_changed\",1,1,2,[[2,1,1,0],[1,2,1,1]]],[\"tiny_known_noop\",0,0,2,[[2,2,0,1],[2,2,0,0]]],[\"up_cross\",1,2,4096,[[4095,4096,1,1],[4096,4097,1,1],[4097,4096,1,0]]],[\"down_cross\",2,3,4097,[[4096,4095,1,0],[4095,4094,1,0],[4094,4095,1,1],[4095,4096,1,1],[4096,4097,1,1]]],[\"jump_up_multirow\",0,3,4097,[[4094,4096,2,1],[4096,4097,1,1]]],[\"jump_down_multirow\",3,1,4095,[[4097,4094,3,0],[4094,4095,1,1]]],[\"exact_boundary_noop\",1,0,4095,[[4096,4096,0,1],[4096,4096,0,0],[4096,4095,1,0]]],[\"tiny_bucket_large_graph\",1,1,4098,[[4098,4097,1,0],[4097,4098,1,1]]],[\"tiny_graph_many_buckets\",1,1,4095,[[4095,4096,1,1],[4096,4095,1,0]]],[\"novel_at_threshold\",0,2,4097,[[4095,4096,1,1],[4096,4097,1,1],[4097,4097,0,0]]],[\"duplicate_request_rows\",0,2,4097,[[4095,4096,1,1],[4096,4097,1,1]]],[\"empty_staged_buffers\",0,2,4097,[[4095,4096,1,1],[4096,4097,1,1]]],[\"multi_predicate_callback\",2,2,4096,[[4096,4098,2,1],[4098,4096,2,0]]],[\"tiny_unknown_delete\",0,0,2,[[2,2,0,0],[2,2,0,0]]],[\"tiny_empty_graph\",1,1,0,[[0,1,1,1],[1,0,1,0]]]]")
def need(v,m):
    if not v:raise ValueError(m)
def model(role):
    need(type(role) is int and role in (0,1),'exact DSDM role')
    lines=[];total=0
    for name,d,i,final,trace in TABLE:
        for ordinal,(before,after,changed,insertion) in enumerate(trace):
            need(after-before==(changed if insertion else -changed),'exact callback arithmetic')
            stage=int(role==1 and before>=4096)
            lines.append(f'TINY_ROUTE {name} {ordinal} {before} {after} {changed} {insertion} {stage}')
            total+=1
        need(sum(x[2] for x in trace if not x[3])==d and sum(x[2] for x in trace if x[3])==i and trace[-1][1]==final,'exact total receipt')
        lines.append(f'TINY_CASE {name} {d} {i} {final} {len(trace)}')
    need(len(TABLE)==15 and total==36,'exact case and callback counts')
    lines+=['TINY_CANCEL 1 0',f'TINY_TERMINAL {role} 15 36 1']
    return ('\n'.join(lines)+'\n').encode('ascii')
def receive(raw,role):
    need(type(raw) is bytes and 0<len(raw)<=65536 and raw==model(role),'exact closed source-only raw receipt')
    return {'role':role,'cases':15,'callbacks':36,'cancel':True,'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'native_authority':False}
if __name__=='__main__':raise SystemExit(78)
