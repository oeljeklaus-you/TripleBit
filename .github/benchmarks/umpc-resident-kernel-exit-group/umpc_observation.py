"""Exact AST fixed binary-wire receipt and clock/memory envelope, pure only."""
import hashlib,math,re,pathlib,json
import umpc_resident_receipts as receipt
import umpc_scope as scope
READY=receipt.READY
ORDER=('old','direct','direct','old')
AS_SOFT=268435456
RSS_MAX=1073741824
PLAN_SHA='6e7cba07d76f9412349d5adc029d121dd1fa437d2bb94da5f952574725f3af68'
def need(v,msg):
    if not v:raise ValueError(msg)
def sha(v):return hashlib.sha256(v).hexdigest()
def exact_plan():
    raw=(pathlib.Path(__file__).resolve(strict=True).parent/'ast-fixed-plan.json').read_bytes()
    need(sha(raw)==PLAN_SHA,'exact static compiled fixed source plan')
    plan=json.loads(raw)
    need(type(plan) is dict and plan['kind']=='ast-public-api-memo-fixed-v1' and plan['arms']==list(receipt.MODES) and plan['native'] is False and len(plan['classes'])==8,'fixed plan scope')
    return plan
def operation(group):return 'PUBLIC_PARSE_SELECT' if group<7 else 'PRIVATE_STAGE_AND_PUBLIC_PARSE_SELECT'
def exact_receipt(stdout,stderr,mode,group):
    need(__debug__ and type(group) is int and 0<=group<8 and type(mode) is str and mode in ORDER and type(stdout) is bytes and type(stderr) is bytes and stderr==b'' and 0<len(stdout)<=receipt.CAP and stdout.startswith(READY),'fixed exact bounded binary stdout')
    plan=exact_plan();v=receipt.parse(stdout,group,scope.MODE_ARG[mode],plan)
    need(v['mode']==scope.MODE_ARG[mode] and v['calls']==plan['classes'][group]['samples'] and 0<v['native_sum_ns']<=v['direct_ns']<175000000000,'exact raw class and disjoint API sums within direct wall')
    return {**v,'mode':mode,'native_mode':v['mode'],'verified':True,'operation':operation(group),'warmups':plan['classes'][group]['warmups'],'source_fixture_and_warmup_exact_before_timed_class':True,'stdout_sha256':sha(stdout),'body_stdout_sha256':sha(stdout[len(READY):]),'prework_marker_sha256':sha(READY),'cli_transport_claim':False}
def memory_from_verified_exit(raw_status,aggregate_at_stop,peak_aggregate,child_vms):
    need(type(raw_status) is str and raw_status.isascii() and 0<len(raw_status)<=65536,'bounded stopped child proc record')
    def kb(key):
        fields=[line for line in raw_status.splitlines() if line.startswith(key+':')]
        need(len(fields)==1,'unique named '+key)
        tokens=fields[0].split()
        need(len(tokens)==3 and tokens[0]==key+':' and tokens[2]=='kB' and re.fullmatch(r'[1-9][0-9]*',tokens[1]) is not None,'canonical positive kB '+key)
        return int(tokens[1])*1024
    rss,hwm,vms=kb('VmRSS'),kb('VmHWM'),kb('VmSize')
    need(type(child_vms) is int and child_vms==vms and 0<rss<=hwm<=AS_SOFT and rss<=vms<=AS_SOFT,'exact stopped child resource evidence within original AS')
    need(type(aggregate_at_stop) is type(peak_aggregate) is int and rss<=aggregate_at_stop<=peak_aggregate<=RSS_MAX,'exact aggregate cap')
    return {'stopped_child_rss_not_retained_graph':rss,'child_peak_hwm':hwm,'stopped_child_vms':vms,'aggregate_at_stop':aggregate_at_stop,'peak_aggregate_rss':peak_aggregate}
def compare_direct(arms,g):
    # Exact same category/sum/row/version/whole timing gates as the original
    # parser compare, except both admitted helpers are ON and intended gains
    # are only the previously declared true 100% miss groups.
    need([x['mode'] for x in arms]==list(ORDER) and all(x['native_mode']=='ON' and x['group']==g and x['calls']==receipt.COUNTS[g] for x in arms),'exact ON roles')
    need(all(0<x['native_sum_ns']<=x['direct_ns']<=x['guard_ns']<=x['outer_ns']<180_000_000_000 and type(x['aggregate_rss']) is int and 0<x['aggregate_rss']<=1073741824 for x in arms),'exact nested clock/aggregate bound')
    need(sum(x['outer_ns'] for x in arms)<720_000_000_000,'original batch bound')
    for x in arms:
        need(set(x['categories'])==set(arms[0]['categories']) and all(x[k]==arms[0][k] for k in ('digest','row_count','version','changes')),'exact same accepted categories and results')
    if not all(x['direct_ns']>=receipt.FLOOR and all(k['sum_ns']>=receipt.FLOOR for k in x['categories'].values()) for x in arms):return {'status':'HOLD_INADEQUATE','pairs':[],'ratios':None}
    pairs=[];adverse=False;target=True
    for old,new in ((arms[0],arms[1]),(arms[3],arms[2])):
        records={}
        for k,a in old['categories'].items():
            b=new['categories'][k];need(a['calls']==b['calls'],'exact matched accepted category counts')
            adverse |= a['sum_ns']*100<b['sum_ns']*95 or any(b[p]*100>a[p]*105 for p in ('p50_ns','p95_ns','p99_ns'))
            if g in scope.DECISION['primary_groups']:target &= a['sum_ns']*100>=b['sum_ns']*110 and b['p95_ns']*100<=a['p95_ns']*90
            records[k]={'qps_ratio':a['sum_ns']/b['sum_ns'],**{p:b[p]/a[p] for p in ('p50_ns','p95_ns','p99_ns')}}
        adverse |= old['direct_ns']*100<new['direct_ns']*95 or new['aggregate_rss']*100>old['aggregate_rss']*105
        if g in scope.DECISION['primary_groups']:target &= old['direct_ns']*100>=new['direct_ns']*110
        pairs.append({'categories':records,'direct_qps_ratio':old['direct_ns']/new['direct_ns'],'aggregate_rss_ratio':new['aggregate_rss']/old['aggregate_rss']})
    return {'status':'HOLD_ADVERSE' if adverse else 'HOLD_TARGET' if not target else 'REVIEW_ONLY' if g in scope.DECISION['primary_groups'] else 'CONTROL_REVIEW_ONLY','pairs':pairs,'scope':'direct emplacement versus old temporary move, both AST memo ON; public API only, not CLI/transport/default'}
def summarize(arms,group):
    need(__debug__ and type(group) is int and 0<=group<8 and len(arms)==4 and tuple(a['mode'] for a in arms)==ORDER,'fixed same-host ABBA')
    p=exact_plan();adapted=[]
    for a in arms:
        x=a['receipt'];need(x['mode']==a['mode'] and x['group']==group and x['native_mode']==scope.MODE_ARG[a['mode']] and x['verified'] is True and x['calls']==p['classes'][group]['samples'] and x['warmups']==p['classes'][group]['warmups'] and x['source_fixture_and_warmup_exact_before_timed_class'] is True and x['cli_transport_claim'] is False,'exact accepted fixture, warmups, class and no transport claim')
        guard=int(a['guard_elapsed_s']*1e9);outer=int(a['controller_elapsed_s']*1e9)
        adapted.append({**x,'mode':a['mode'],'guard_ns':guard,'outer_ns':outer,'aggregate_rss':a['memory']['peak_aggregate_rss']})
    result=compare_direct(adapted,group)
    # Preserve raw absolute metrics for all arms even when adequacy fails.
    summary={'group':group,'operation':operation(group),'classes':[{'group':group,'label':p['classes'][group]['label'],'category_counts':p['classes'][group]['category_counts'],'arms':[{'mode':x['mode'],'categories':x['categories'],'direct_ns':x['direct_ns'],'calls':x['calls'],'digest':x['digest'],'row_count':x['row_count'],'version':x['version'],'changes':x['changes']} for x in adapted]}],'decision':result,'memory':[a['memory'] for a in arms],'rss_adoption_metric':'aggregate_peak_rss','child_rss_is_not_retained_graph':True,'no_automatic_merge':True,'no_cli_transport_claim':True}
    return json.loads(json.dumps(summary,sort_keys=True))
