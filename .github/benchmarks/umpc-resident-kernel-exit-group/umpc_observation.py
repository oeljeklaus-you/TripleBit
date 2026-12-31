"""Exact monotone all-call receipt and live Store retained memory adapter."""
import hashlib,re
import umpc_resident_receipts as receipt
READY=b'B1_WORKLOAD_READY_V1\n'
import umpc_scope as scope
AS_SOFT=268435456
RSS_MAX=1073741824
def need(v,msg):
    if not v:raise ValueError(msg)
def sha(v):return hashlib.sha256(v).hexdigest()
def exact_receipt(stdout,stderr,mode,group):
    need(__debug__ and type(group) is int and 7<=group<14 and mode in scope.GROUPS[str(group)] and type(stdout) is bytes and type(stderr) is bytes and stderr==b'' and 0<len(stdout)<=receipt.CAP and stdout.startswith(READY),'fixed exact bounded stdout')
    fixture_group=group-7;comparison=scope.COMPARISONS[str(group)]
    need(scope.NATIVE_GROUPS[str(group)]==fixture_group and comparison=='incremental','exact independent scoped receipt fixture mapping')
    v=receipt.parse(stdout,fixture_group,mode); expected=receipt.GROUPS[fixture_group]
    need(set(v['classes'])==set(expected) and v['store_retained_at_exit'] is True and v['exact_all_call_marginal_histograms'] is True,'exact retained class inventory')
    classes=[]
    for c in expected:
        q=v['classes'][c];n=receipt.COUNTS[c];m={k:q[k] for k in ('API','WALL','DIRECT')}
        need(all(m[k]['n']==n for k in m) and 0<m['API']['sum_ns']<=m['WALL']['sum_ns']<=m['DIRECT']['sum_ns'],'fixed counts and nested times')
        classes.append({'index':c,'n':n,'profile':{**{k:q[k] for k in ('label','rows','plan','work')},'target':q['end_to_end_target'] and comparison=='end-to-end'},'metrics':m})
    return {'verified':True,'mode':mode,'group':group,'classes':classes,'timed_queries':sum(x['n'] for x in classes),'direct_class_sum_ns':v['measured_intervals_sum_ns'],'whole_wall_ns':v['native_whole_ns'],'operation':'SELECT','stdout_sha256':sha(stdout),'body_stdout_sha256':sha(stdout[len(READY):]),'prework_marker_sha256':sha(READY),'live_stores_footer':True}
def memory_from_verified_exit(raw_status,aggregate_at_stop,peak_aggregate,child_vms):
    """Only after exact independent kernel-stop identity verifier succeeds.
    Raw Linux proc status belongs to exact normal-exit child, not supervisor.
    No process inspection/actions or grants here.
    """
    need(type(raw_status) is str and raw_status.isascii() and 0<len(raw_status)<=65536,'bounded exact raw child status')
    def kb(key):
        # Collect every exact named row first, including malformed/zero rows.
        # Parsing only matching positives would silently hide duplicate errors.
        fields=[line for line in raw_status.splitlines() if line.startswith(key+':')]
        need(len(fields)==1,'unique named '+key)
        tokens=fields[0].split()
        need(len(tokens)==3 and tokens[0]==key+':' and tokens[2]=='kB' and re.fullmatch(r'[1-9][0-9]*',tokens[1]) is not None,'canonical positive kB '+key)
        return int(tokens[1])*1024
    rss,hwm,vms=kb('VmRSS'),kb('VmHWM'),kb('VmSize')
    need(type(child_vms) is int and child_vms==vms and 0<rss<=hwm<=AS_SOFT and rss<=vms<=AS_SOFT,'exact stopped child memory within original AS bound')
    need(type(aggregate_at_stop) is type(peak_aggregate) is int and rss<=aggregate_at_stop<=peak_aggregate<=RSS_MAX,'original aggregate resource cap and stop cross-check')
    return {'retained_child_rss':rss,'whole_process_child_peak_hwm':hwm,'stopped_child_vms':vms,'aggregate_at_stop':aggregate_at_stop,'peak_aggregate_rss':peak_aggregate}
def summarize(arms,group):
    need(__debug__ and type(group) is int and 7<=group<14 and len(arms)==4 and [a['mode'] for a in arms]==scope.GROUPS[str(group)],'fixed same-host roles')
    fixture_group=group-7;comparison=scope.COMPARISONS[str(group)]
    need(scope.NATIVE_GROUPS[str(group)]==fixture_group and comparison=='incremental','exact independent scoped receipt fixture mapping')
    expected=receipt.GROUPS[fixture_group];adapted=[]
    for a in arms:
        need(a['group']==group and a['operation']=='SELECT' and a['verified'] is True and a['live_stores_footer'] is True and [c['index'] for c in a['classes']]==list(expected),'exact group receipt')
        need(a['timed_queries']==sum(receipt.COUNTS[c] for c in expected) and a['direct_class_sum_ns']==sum(x['metrics']['DIRECT']['sum_ns'] for x in a['classes']),'exact counts/direct sum')
        need(type(a['whole_wall_ns']) is int and 0<a['direct_class_sum_ns']<=a['whole_wall_ns']<=int(a['guard_elapsed_s']*1e9)<=int(a['controller_elapsed_s']*1e9)<180000000000,'native WHOLE inside guard inside external')
        for x in a['classes']:
            c=x['index'];q=x['profile'];need(x['n']==receipt.COUNTS[c] and q['label']==receipt.LABELS[c] and q['target']==(comparison=='end-to-end' and c in receipt.TARGETS) and q['rows']==receipt.ROWS[c] and q['plan']==receipt.PLAN[c],'exact lexical/plan scope')
        mem=a['memory'];adapted.append({'mode':a['mode'],'group':fixture_group,'classes':{x['index']:{**x['metrics'],**x['profile']} for x in a['classes']}})
    adequate=all(x['metrics'][k]['sum_ns']>=receipt.FLOOR for a in arms for x in a['classes'] for k in ('API','WALL','DIRECT'))
    decision=receipt.decide(adapted,fixture_group,comparison) if adequate else {'comparison':comparison,'status':'HOLD_INSUFFICIENT','ratios':None,'query_only_pass':False,'performance_claim':False}
    pairs=[]
    for i,j in (((0,1),(3,2)) if adequate else ()):
        off,on=arms[i],arms[j];mm=off['memory'];nn=on['memory']
        memory_ok=all(nn[k]*100<=mm[k]*105 for k in ('retained_child_rss','whole_process_child_peak_hwm','peak_aggregate_rss'))
        whole_ok=on['whole_wall_ns']*100<=off['whole_wall_ns']*105 and int(on['guard_elapsed_s']*1e9)*100<=int(off['guard_elapsed_s']*1e9)*105 and int(on['controller_elapsed_s']*1e9)*100<=int(off['controller_elapsed_s']*1e9)*105
        pairs.append({'off':i,'on':j,'memory_pass':memory_ok,'whole_pass':whole_ok})
    decision['external_pairs']=pairs;decision['all_group_pass']=adequate and decision['query_only_pass'] and all(x['memory_pass'] and x['whole_pass'] for x in pairs)
    if adequate:decision['status']=('REVIEW_ONLY' if comparison=='end-to-end' and any(i in receipt.TARGETS for i in expected) else 'CONTROL_REVIEW_ONLY') if decision['all_group_pass'] else 'HOLD_QUERY_OR_ADVERSE'
    decision['no_pooling']=True
    summary={'group':group,'comparison':comparison,'native_group':fixture_group,'operation':'SELECT','whole_wall_ns':[a['whole_wall_ns'] for a in arms],'classes':[{'class':c,'n':receipt.COUNTS[c],'profile':[a['classes'][i]['profile'] for a in arms],'api_ns':[a['classes'][i]['metrics']['API']['sum_ns'] for a in arms],'wall_ns':[a['classes'][i]['metrics']['WALL']['sum_ns'] for a in arms],'direct_ns':[a['classes'][i]['metrics']['DIRECT']['sum_ns'] for a in arms]} for i,c in enumerate(expected)],'decision':decision,'memory':[a['memory'] for a in arms],'aggregate_resource_distinct_from_retained':True,'no_automatic_merge':True}
    import json
    return json.loads(json.dumps(summary,sort_keys=True))
