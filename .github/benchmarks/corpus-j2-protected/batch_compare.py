"""Pure matched ordinary initial-build pilot metrics; no runtime admission.
Inputs require the future independently authenticated and raw-verified guarded batch.
Both native receivers retain ordinary wire mode0; external macro roles are separate.
"""
from fractions import Fraction
from math import ceil
import historical_role_identity as identity
import historical_external_review as external

ORDER=('control','candidate','candidate','control')
PAIRS=((0,1),(3,2))
CLASSES=(4,5)
COUNTS={4:6990,5:23811}
ORDINAL_COUNTS=[91174,6990,8,6841,6990,23811,8569,592,11922,0]
SAMPLES=64
FLOOR=100_000_000
RSS_MAX=1<<30
CAP_NS=180_000_000_000
BATCH_NS=720_000_000_000
MACROS={'TRIPLEBIT_PRIVATE_INITIAL_BUILD_GROUP_MEMO','TRIPLEBIT_PRIVATE_INITIAL_BUILD_RESTART_RESERVE'}

def need(x,m):
    if not x:raise ValueError(m)

def exact_pos(n,cap):
    return type(n) is int and 0<n<=cap

def percentile(raw,p):
    return sorted(raw)[ceil(Fraction(len(raw)*p,100))-1]

def ratio(v):
    return [v.numerator,v.denominator]

def metric(x):
    n=x['samples_ns']
    need(type(n) is list and len(n)==SAMPLES and all(exact_pos(v,CAP_NS-1) for v in n),'all exact positive raw nanos')
    s=sum(n);w=x['direct_wall_ns']
    need(type(x['id']) is int and x['id'] in CLASSES and exact_pos(x['api_sum_ns'],CAP_NS-1) and exact_pos(w,CAP_NS-1) and s==x['api_sum_ns'] and s<=w and type(x['accepted']) is int and x['accepted']==SAMPLES and type(x['warmups']) is int and x['warmups']==16 and type(x['rows']) is int and x['rows']==COUNTS[x['id']],'exact counts, sums and direct wall')
    adequate=s>=FLOOR and w>=FLOOR
    need(type(x['adequate']) is bool and x['adequate']==adequate,'exact floor disclosure')
    return {'api_ns':s,'wall_ns':w,'p50_ns':percentile(n,50),'p95_ns':percentile(n,95),'p99_ns':percentile(n,99),'adequate':adequate}

def _decision_model(bound_arms,batch_elapsed_ns):
    """Numeric result only, after separate exact immutable provider/guard/raw verification."""
    need(identity.ORDER==ORDER and type(identity.MACRO) is str and identity.MACRO in MACROS and identity.MACRO_VALUE=={'control':0,'candidate':1} and all(type(v) is int for v in identity.MACRO_VALUE.values()),'fixed matched external macro roles')
    need(type(identity.SOURCE) is dict and set(identity.SOURCE)=={'control','candidate'} and identity.SOURCE['control']['commit']==identity.SOURCE['candidate']['commit'] and identity.SOURCE['control']['tree']==identity.SOURCE['candidate']['tree'],'same exact current source for both roles')
    p=identity.ACTUAL_STATIC_PINS
    need(type(p) is dict and type(p['binaries']) is dict and set(p['binaries'])=={'control','candidate'} and p['binaries']['control']['sha256']!=p['binaries']['candidate']['sha256'],'actual independent matched static pair mandatory')
    need(type(bound_arms) is list and len(bound_arms)==4 and exact_pos(batch_elapsed_ns,BATCH_NS),'exact full matched initial-build ABBA and aggregate deadline')
    arms=[]
    for i,bound in enumerate(bound_arms):
        need(type(bound) is dict and set(bound)=={'coordinate','receipt'},'explicit separately verified coordinate plus unchanged raw receipt')
        c=bound['coordinate'];role=ORDER[i];s=identity.SOURCE[role];pin=p['binaries'][role]
        need(type(c) is dict and c['kind']=='initial-build-arm-coordinate-v1' and type(c['index']) is int and c['index']==i and c['role']==role and type(c['wire_mode']) is int and c['wire_mode']==0 and c['macro_name']==identity.MACRO and type(c['macro_value']) is int and c['macro_value']==identity.MACRO_VALUE[role] and c['source_commit']==s['commit'] and c['source_tree']==s['tree'] and c['binary_sha256']==pin['sha256'] and type(c['binary_bytes']) is int and c['binary_bytes']==pin['bytes'] and c['pair_artifact_id']==p['artifact_id'] and c['pair_artifact_sha256']==p['zip']['sha256'],'exact independently verified per-index role/macro/source/binary/artifact and ordinary wire0')
        arms.append(bound['receipt'])
    for a in arms:
        need(type(a['mode']) is int and a['mode']==0 and type(a['actual_count']) is int and a['actual_count']==128 and exact_pos(a['build_ns'],CAP_NS-1) and exact_pos(a['charged_peak_rss_bytes'],RSS_MAX),'exact ordinary wire0/positive build and charged resource witness')
        need(type(a['classes']) is list and [x['id'] for x in a['classes']]==list(CLASSES) and all(type(x['id']) is int for x in a['classes']),'exact ordered two classes')
        need(type(a['full_ordinal_correctness']['ordinal_total']) is int and a['full_ordinal_correctness']['ordinal_total']==156897 and a['full_ordinal_correctness']['counts']==ORDINAL_COUNTS and all(type(v) is int for v in a['full_ordinal_correctness']['counts']),'full preclock ordinal verification scope (raw proof separate)')
    need(all(arms[j]['classes'][i]['plan']==arms[0]['classes'][i]['plan'] for i in range(2) for j in range(1,4)),'exact same-role and cross-role canonical plan reproducibility for build-only change')
    # The unchanged raw receiver separately verifies complete clock, grant/reap, resource and ordinal scope.
    build=[a['build_ns'] for a in arms]
    build_adequate=all(v>=FLOOR for v in build)
    build_pairs=[];build_target=build_adequate
    if build_adequate:
        for oi,ni in PAIRS:
            v=Fraction(build[ni],build[oi]);passed=v<=Fraction(90,100)
            build_target &= passed
            build_pairs.append({'pair':[oi,ni],'candidate_over_control_duration':ratio(v),'target_pass':passed})
    rss=[Fraction(arms[ni]['charged_peak_rss_bytes'],arms[oi]['charged_peak_rss_bytes']) for oi,ni in PAIRS]
    rss_ok=all(v<=Fraction(105,100) for v in rss)
    report=[];all_controls=True
    for i,c in enumerate(CLASSES):
        raw=[metric(a['classes'][i]) for a in arms];adequate=all(x['adequate'] for x in raw)
        details=[];ok=adequate
        if adequate:
            for oi,ni in PAIRS:
                o,n=raw[oi],raw[ni]
                ratios={'api_qps':Fraction(o['api_ns'],n['api_ns']),'wall_qps':Fraction(o['wall_ns'],n['wall_ns'])}
                ratios.update({k:Fraction(n[k],o[k]) for k in ('p50_ns','p95_ns','p99_ns')})
                ctrl=all(ratios[k]>=Fraction(95,100) for k in ('api_qps','wall_qps')) and all(ratios[k]<=Fraction(105,100) for k in ('p50_ns','p95_ns','p99_ns'))
                ok &= ctrl
                details.append({'pair':[oi,ni],'ratios':{k:ratio(v) for k,v in ratios.items()},'control_pass':ctrl})
        all_controls &= ok
        report.append({'id':c,'role':'bound-star-control' if c==4 else 'bound-path-control','all_four_adequate':adequate,'raw_metrics':raw,'pairs':details,'control_pass':ok})
    return {
        'classes':report,'read_controls_pass':all_controls,
        'build_ns_individual':build,'build_all_four_adequate':build_adequate,'build_pairs':build_pairs,'build_target_pass':build_target,
        'build_observations_per_role':2,'build_has_no_percentiles':True,
        'charged_peak_rss_bytes_individual':[a['charged_peak_rss_bytes'] for a in arms],
        'charged_rss_ratios':[ratio(v) for v in rss],'rss_control_pass':rss_ok,
        'decision':'BUILD_PILOT_TARGET_ONLY' if build_target and all_controls and rss_ok else 'HOLD',
        'wire_mode':0,'macro_name':identity.MACRO,'matched_private_mode_control_only':True,
        'no_stock_default_claim':True,'no_global_read_claim':True,'no_cross_host_pool':True,'not_runtime_admission':True
    }

def decision(arms,batch_elapsed_ns):
    # Actual external first-ref reviewed context and independent raw guard verification
    # are mandatory; the numeric result alone is never operational authorization.
    context=external.require_authenticated_review()
    need(type(arms) is list and all(a['coordinate']['runtime_source_sha256']==context['sha256'] and a['coordinate']['ci']==context['record']['ci'] for a in arms),'exact same actual reviewed source context for independent comparison')
    return _decision_model(arms,batch_elapsed_ns)
