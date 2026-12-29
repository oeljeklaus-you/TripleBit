"""Future private T-receipt verifier/model, no native execution here.

Schema verifies complete Q provenance, exact target work and raw stamps;
source-order expected counters are a separately identified hypothesis.
"""
import json,copy,pathlib
D=pathlib.Path(__file__).resolve().parent
WORK=set('cursor_resets merge_admitted merge_bucket_calls merge_candidate_nonzero merge_other_pulls merge_matches fallback_candidate_nonzero selected_buckets range_calls cursor_emitted describe_calls describe_buckets degree_calls degree_compressed_calls degree_code_bytes iterator_calls iterator_code_bytes'.split())
PROFILE=set('planned_strategy actual_strategy workers plan_patterns runtime_patterns solutions output_rows estimated_rows plan_so_chunks plan_os_chunks probe_opens probe_rows probe_chunks probe_decoded_bytes column_batches column_input_rows column_selected_rows profile_elapsed_ns profile_planning_ns profile_scan_ns profile_project_ns profile_output_ns profile_other_ns'.split())
PHASES=('input_read','before_arm','action_enter','parsed','query_done','action_exit','deadline_returned','before_flush','after_flush')
WINDOWS={'input_to_arm':(0,1),'arm_to_action':(1,2),'parse_and_allow':(2,3),
         'query_profile_and_build_result':(3,4),'action_tail':(4,5),'deadline_finish_and_return':(5,6),
         'post_deadline_to_flush':(6,7),'flush':(7,8),'inside_worker_after_input':(0,8)}
def need(ok,msg):
    if not ok:raise ValueError(msg)
def uint(x):return type(x) is int and x>=0
def verify_receipt(m,sequence,version,mode,omit=False):
    need(set(m)=={'kind','sequence','version','output_bytes','marks','non_describe','describe','profile'} and m['kind']=='adaptive-tail-trace-v1','receipt schema')
    need(m['sequence']==sequence and m['version']==version and m['output_bytes']==3587,'Q/epoch/version/expected output size identity')
    need(mode in ('off','on'),'macro mode')
    for k in ('describe','non_describe'):
        need(set(m[k])==WORK and all(uint(x) for x in m[k].values()),'bounded work counter schema')
    p=m['profile'];need(set(p)==PROFILE and all(uint(x) for x in p.values()),'profile schema')
    need(p['actual_strategy']==2 and p['workers']==1 and p['runtime_patterns']==1 and p['output_rows']==256 and p['solutions']==256
        and p['probe_opens']==1 and p['probe_rows']==256 and p['probe_chunks']==512 and p['column_batches']==4
        and p['column_input_rows']==256 and p['column_selected_rows']==256,'actual single eager serial cursor/profile proof')
    d=m['describe'];r=m['non_describe']
    need(r['selected_buckets']==512 and r['range_calls']==512 and r['cursor_emitted']==256,'actual original scan work proof')
    if omit:
        need(p['plan_patterns']==0 and all(x==0 for x in d.values()),'mitigation must eliminate actual explanatory pass only')
    else:
        need(p['planned_strategy']==2 and p['plan_patterns']==1 and p['plan_so_chunks']+p['plan_os_chunks']==512
            and d['describe_calls']==1 and d['describe_buckets']==512 and d['selected_buckets']==512
            and d['range_calls']==0 and d['cursor_emitted']==0,'actual duplicated explanatory pass proof')
    for w in ([r] if omit else [d,r]):
        if mode=='on':
            need(w['merge_matches']==512 and w['merge_candidate_nonzero']==512 and w['fallback_candidate_nonzero']==0,'admitted exact merge work')
        else:
            need(w['merge_matches']==0 and w['merge_candidate_nonzero']==0 and w['fallback_candidate_nonzero']==512,'baseline exact fallback work')
    stamps=m['marks'];need(len(stamps)==len(PHASES),'fixed stamp inventory')
    keys={'wall_valid','cpu_valid','wall_ns','calling_thread_cpu_ns'}
    for s in stamps:need(set(s)==keys and all(uint(x) for x in s.values()) and s['wall_valid'] in (0,1) and s['cpu_valid'] in (0,1),'bounded stamp schema')
    def series(flag,key):
        if not all(s[flag] for s in stamps):return None
        a=[s[key] for s in stamps];need(a==sorted(a),'clock monotonicity '+key);return a
    wall=series('wall_valid','wall_ns');cpu=series('cpu_valid','calling_thread_cpu_ns')
    receipt={'windows':{k:{'wall_ns':None if wall is None else wall[j]-wall[i],
            'calling_thread_cpu_ns':None if cpu is None else cpu[j]-cpu[i]} for k,(i,j) in WINDOWS.items()},
             'wall_attribution_available':wall is not None,'cpu_attribution_available':cpu is not None,
             'profile_probe':{k:p[k] for k in ('actual_strategy','workers','runtime_patterns','solutions','output_rows','probe_opens','probe_rows','probe_chunks','probe_decoded_bytes','column_batches','column_input_rows','column_selected_rows')},
             'description_performed':not omit,'source_order_model_match':None}
    # Check the narrow source-order compression hypothesis without rewriting
    # runtime claims if it fails. Actual probe semantics still verified above.
    hyp=[]
    for w in ([r] if omit else [d,r]):
        if mode=='on':
            hyp.append(w['merge_other_pulls']==512 and w['iterator_code_bytes']==1024 and w['degree_calls']==0)
        else:
            hyp.append(w['degree_calls']==1536 and w['degree_code_bytes']==393984 and w['iterator_code_bytes']==512)
    receipt['source_order_model_match']=all(hyp)
    return receipt
def model_receipt(mode,omit=False):
    def work(is_describe):
        w={k:0 for k in WORK}
        w.update(selected_buckets=512,range_calls=0 if is_describe else 512,cursor_emitted=0 if is_describe else 256,
                 describe_calls=int(is_describe),describe_buckets=512 if is_describe else 0)
        if mode=='on':w.update(merge_matches=512,merge_candidate_nonzero=512,merge_other_pulls=512,iterator_code_bytes=1024)
        else:w.update(fallback_candidate_nonzero=512,degree_calls=1536,degree_code_bytes=393984,iterator_code_bytes=512)
        return w
    p={k:0 for k in PROFILE};p.update(planned_strategy=0 if omit else 2,actual_strategy=2,workers=1,
        plan_patterns=0 if omit else 1,runtime_patterns=1,solutions=256,output_rows=256,
        plan_so_chunks=0 if omit else 341,plan_os_chunks=0 if omit else 171,probe_opens=1,probe_rows=256,
        probe_chunks=512,probe_decoded_bytes=1234,column_batches=4,column_input_rows=256,column_selected_rows=256)
    return {'kind':'adaptive-tail-trace-v1','sequence':2,'version':25,'output_bytes':3587,
        'marks':[{'wall_valid':1,'cpu_valid':1,'wall_ns':10000*i,'calling_thread_cpu_ns':100*i} for i in range(9)],
        'non_describe':work(False),'describe':{k:0 for k in WORK} if omit else work(True),'profile':p}
def selftest():
    for mode in ('off','on'):
        for omit in (False,True):assert verify_receipt(model_receipt(mode,omit),2,25,mode,omit)['source_order_model_match']
    m=model_receipt('on');m['marks'][3]['cpu_valid']=0;m['marks'][3]['calling_thread_cpu_ns']=0
    assert not verify_receipt(m,2,25,'on')['cpu_attribution_available']
    m=model_receipt('on');m['marks'][3]['wall_valid']=0
    assert not verify_receipt(m,2,25,'on')['wall_attribution_available']
    m=model_receipt('on');m['describe']['iterator_code_bytes']=1000
    assert not verify_receipt(m,2,25,'on')['source_order_model_match']
    mutations=[
        lambda m:m.update(sequence=3),lambda m:m.update(version=24),lambda m:m.update(output_bytes=0),
        lambda m:m['profile'].update(actual_strategy=1),lambda m:m['profile'].update(workers=2),
        lambda m:m['profile'].update(output_rows=255),lambda m:m['profile'].update(probe_chunks=511),
        lambda m:m['describe'].update(describe_buckets=511),lambda m:m['non_describe'].update(merge_matches=511),
        lambda m:m['non_describe'].update(cursor_emitted=255),lambda m:m['marks'].pop(),
        lambda m:m['marks'][4].update(wall_ns=0),lambda m:m['marks'][4].update(calling_thread_cpu_ns=0),
        lambda m:m['describe'].update(degree_calls=-1)
    ]
    for mutate in mutations:
        x=model_receipt('on');mutate(x)
        try:verify_receipt(x,2,25,'on')
        except ValueError:pass
        else:raise AssertionError('receipt corruption admitted')
    try:verify_receipt(model_receipt('off'),2,25,'off',True)
    except ValueError:pass
    else:raise AssertionError('mitigation describe work not rejected')
    print('PASS trace receipt schema/paired work: 4 positive mode/mitigation combinations, optional clock missing and source hypothesis mismatch explicit, 15 negative models; no native')
if __name__=='__main__':selftest()
