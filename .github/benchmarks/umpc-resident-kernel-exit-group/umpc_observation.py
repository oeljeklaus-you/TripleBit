"""Pure fixed UMPC receipt and retained child memory adapter. No launch/admission authority."""
import hashlib,math,re
import umpc_resident_receipts as receipt
READY=b'B1_WORKLOAD_READY_V1\n'
ORDER=('off','on','on','off')
AS_SOFT=268435456
RSS_MAX=1073741824
def need(v,msg):
    if not v:raise ValueError(msg)
def sha(v):return hashlib.sha256(v).hexdigest()
def exact_receipt(stdout,stderr,mode,group):
    need(__debug__,'receiver assertions must be enabled')
    need(type(group) is int and 0<=group<5 and mode in ORDER and type(stdout) is bytes and type(stderr) is bytes and stderr==b'' and 0<len(stdout)<=receipt.CAP and stdout.startswith(READY),'fixed exact bounded stdout')
    v=receipt.parse(stdout[len(READY):],group,mode)
    expected=receipt.GROUPS[group]
    need(set(v['preflight'])==set(v['metrics'])==set(range(len(expected))),'exact class inventory')
    classes=[]
    for i,(scene,api,n) in enumerate(expected):
        m=v['metrics'][i];p=v['preflight'][i]
        need(all(m[k]['n']==n for k in ('API','WALL','DIRECT')) and all(type(m[k]['sum_ns']) is int and m[k]['sum_ns']>0 for k in ('API','WALL','DIRECT')),'fixed measured count and positive exact sums')
        need(0<m['API']['sum_ns']<=m['WALL']['sum_ns']<=m['DIRECT']['sum_ns'],'nested time proof')
        classes.append({'index':i,'scene':scene,'api':api,'n':n,'profile':p,'metrics':m})
    return {'verified':True,'mode':mode,'group':group,'classes':classes,'timed_queries':sum(n for _,_,n in expected),'direct_class_sum_ns':sum(c['metrics']['DIRECT']['sum_ns'] for c in classes),'whole_wall_ns':v['whole_wall_ns'],'operation':v['operation'],'stdout_sha256':sha(stdout),'body_stdout_sha256':sha(stdout[len(READY):]),'prework_marker_sha256':sha(READY),'live_stores_footer':True}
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
    need(__debug__ and type(group) is int and 0<=group<5 and type(arms) is list and len(arms)==4 and tuple(a['mode'] for a in arms)==ORDER,'exact fixed same-host ABBA roles')
    expected=receipt.GROUPS[group]; adapted=[]
    for a in arms:
        need(a['group']==group and a['operation']==receipt.OPERATION[group] and a['verified'] is True and a['live_stores_footer'] is True and len(a['classes'])==len(expected) and a['timed_queries']==sum(n for _,_,n in expected),'exact group receipt')
        need(type(a['direct_class_sum_ns']) is int and 0<a['direct_class_sum_ns']<=a['whole_wall_ns']<=int(a['guard_elapsed_s']*1e9) and type(a['whole_wall_ns']) is int and math.isfinite(a['guard_elapsed_s']) and 0<a['guard_elapsed_s']<180,'actual native class intervals inside original elapsed')
        need(a['direct_class_sum_ns']==sum(c['metrics']['DIRECT']['sum_ns'] for c in a['classes']),'unaltered direct class sum')
        for i,(scene,api,n) in enumerate(expected):
            c=a['classes'][i];need((c['index'],c['scene'],c['api'],c['n'])==(i,scene,api,n),'exact class identity')
        adapted.append({'mode':a['mode'],'operation':a['operation'],'whole_wall_ns':a['whole_wall_ns'],'metrics':{i:c['metrics'] for i,c in enumerate(a['classes'])},'preflight':{i:c['profile'] for i,c in enumerate(a['classes'])},'rss':a['memory']['retained_child_rss'],'hwm':a['memory']['whole_process_child_peak_hwm']})
    decision=receipt.compare(adapted,group)
    # Preserve the existing receiver gate, no alternative partial ratios.
    summary={'group':group,'operation':receipt.OPERATION[group],'whole_wall_ns':[a['whole_wall_ns'] for a in arms],'classes':[{'scene':scene,'api':api,'n':n,'profile':[a['classes'][i]['profile'] for a in arms],'api_ns':[a['classes'][i]['metrics']['API']['sum_ns'] for a in arms],'wall_ns':[a['classes'][i]['metrics']['WALL']['sum_ns'] for a in arms],'direct_ns':[a['classes'][i]['metrics']['DIRECT']['sum_ns'] for a in arms]} for i,(scene,api,n) in enumerate(expected)],'decision':decision,'memory':[a['memory'] for a in arms],'aggregate_resource_disclosed_not_retained':True,'old_budget8_hold':True,'no_automatic_merge':True}
    # Canonical JSON needs text keys for class IDs in nested receiver result.
    import json
    return json.loads(json.dumps(summary,sort_keys=True))
