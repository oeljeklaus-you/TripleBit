"""Exact WPR API and direct class wall receipts; no invented per-call wall category."""
import hashlib,re,json
import umpc_resident_receipts as r
import umpc_scope as scope
READY=r.READY
ORDER=('off','on','on','off')
AS_SOFT=268435456
RSS_MAX=1073741824
def need(v,msg):
    if not v:raise ValueError(msg)
def sha(v):return hashlib.sha256(v).hexdigest()
def exact_receipt(stdout,stderr,mode,group):
    need(__debug__ and type(group) is int and group in r.GROUPS and mode in ORDER and type(stdout) is bytes and type(stderr) is bytes and stderr==b'' and 0<len(stdout)<=r.CAP and stdout.startswith(READY),'fixed bounded exact binary stdout')
    v=r.parse(stdout[len(READY):],group,mode)
    expected=[(i,api) for i in r.GROUPS[group] for api in (0,1)]
    need(list(v['records'])==expected,'exact query+API inventory')
    classes=[]
    for c,api in expected:
        x=v['records'][(c,api)];n=r.calls(c,api)
        profile={k:x[k] for k in ('triples','rows','digest','plan','payload_sha256','distinct','gamma_bits')}
        classes.append({'index':c,'api':api,'n':n,'profile':profile,'metrics':{'API':{'n':n,'sum_ns':x['api_ns'],'qps':x['qps'],'p50_ns':x['p50_ns'],'p95_ns':x['p95_ns'],'p99_ns':x['p99_ns'],'samples':x['samples']},'DIRECT':{'n':n,'sum_ns':x['direct_ns'],'qps':x['direct_qps']}}})
    need(0<v['api_total_ns']<=v['direct_total_ns']<=v['native_whole_ns'] and sum(x['metrics']['DIRECT']['sum_ns'] for x in classes)==v['direct_total_ns'],'exact direct class clocks')
    return {'verified':True,'mode':mode,'group':group,'classes':classes,'timed_queries':sum(x['n'] for x in classes),'direct_class_sum_ns':v['direct_total_ns'],'whole_wall_ns':v['native_whole_ns'],'operation':'EXPLAIN_AND_SELECT','stdout_sha256':sha(stdout),'body_stdout_sha256':sha(stdout[len(READY):]),'prework_marker_sha256':sha(READY),'live_stores_footer':True}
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
    need(__debug__ and type(group) is int and group in r.GROUPS and len(arms)==4 and tuple(a['mode'] for a in arms)==ORDER,'fixed same-host ABBA')
    expected=[(i,api) for i in r.GROUPS[group] for api in (0,1)]
    adapted=[]
    for a in arms:
        need(a['group']==group and a['operation']=='EXPLAIN_AND_SELECT' and a['verified'] is True and a['live_stores_footer'] is True and [(c['index'],c['api']) for c in a['classes']]==expected,'exact group/api receipts')
        need(a['timed_queries']==sum(r.calls(c,api) for c,api in expected) and a['direct_class_sum_ns']==sum(x['metrics']['DIRECT']['sum_ns'] for x in a['classes']),'exact counts/direct sum')
        records={}
        for x in a['classes']:
            c,api=x['index'],x['api'];q=x['profile'];m=x['metrics'];n=r.calls(c,api)
            need(set(m)=={'API','DIRECT'} and x['n']==m['API']['n']==m['DIRECT']['n']==n,'only actual two clocks')
            records[(c,api)]={'calls':n,'api_ns':m['API']['sum_ns'],'direct_ns':m['DIRECT']['sum_ns'],'qps':m['API']['qps'],'direct_qps':m['DIRECT']['qps'],'p50_ns':m['API']['p50_ns'],'p95_ns':m['API']['p95_ns'],'p99_ns':m['API']['p99_ns'],'samples':m['API']['samples'],**q}
        mem=a['memory']
        adapted.append({'mode':a['mode'],'group':group,'records':records,'native_whole_ns':a['whole_wall_ns'],'api_total_ns':sum(x['api_ns'] for x in records.values()),'direct_total_ns':a['direct_class_sum_ns'],'guard_ns':int(a['guard_elapsed_s']*1e9),'outer_ns':int(a['controller_elapsed_s']*1e9),'rss':mem['retained_child_rss'],'hwm':mem['whole_process_child_peak_hwm'],'aggregate_rss':mem['peak_aggregate_rss']})
    decision=r.compare(adapted,group)
    summary={'group':group,'operation':'EXPLAIN_AND_SELECT','whole_wall_ns':[a['whole_wall_ns'] for a in arms],'classes':[{'class':c,'api':api,'n':r.calls(c,api),'profile':[a['classes'][i]['profile'] for a in arms],'api_ns':[a['classes'][i]['metrics']['API']['sum_ns'] for a in arms],'direct_ns':[a['classes'][i]['metrics']['DIRECT']['sum_ns'] for a in arms]} for i,(c,api) in enumerate(expected)],'decision':decision,'memory':[a['memory'] for a in arms],'aggregate_resource_distinct_from_retained':True,'no_automatic_merge':True,'persisted_reload_timing':False,'control_only':True,'prior_protected_run':52920988328,'prior_target_groups_not_retested':[1,2],'exact_all_call_marginals':True,'chronology_preserved':False}
    return json.loads(json.dumps(summary,sort_keys=True))
