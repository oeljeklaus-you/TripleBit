"""Source-only historical COUNT comparison scaffold. Inputs MUST come from future reviewed independent exact raw guard verifier; candidate mandatory COUNT sink is not yet a production optimization.
No provider fetch, native invocation, file access, or runtime admission. Fixed historical external roles only; both child receipts are ordinary wire0."""
from fractions import Fraction
from math import ceil
from hashlib import sha256
import historical_role_identity as identity
import historical_external_review as external
import uniprot_count_path_receipts as receipts
ORDER=identity.ORDER
CLASSES=(10,11)
COUNTS={10:23811,11:23811}
SAMPLES=768
SCALAR='"23811"^^<http://www.w3.org/2001/XMLSchema#integer>'
FALLBACK=['basic-graph-pattern','aggregate','select-expression']
FACTOR=['factorized-star-count',*FALLBACK]
FLOOR=100_000_000
RSS_MAX=1<<30
CAP_NS=180_000_000_000
BATCH_NS=720_000_000_000
def need(x,m):
    if not x:raise ValueError(m)
def sha(x):return sha256(x).hexdigest()
def exact_pos(n,cap):return type(n) is int and 0<n<=cap
def percentile(raw,p):
    return sorted(raw)[ceil(Fraction(len(raw)*p,100))-1]
def metric(x):
    n=x['samples_ns'];need(len(n)==SAMPLES and all(exact_pos(v,CAP_NS-1) for v in n),'all exact positive raw nanos')
    s=sum(n);w=x['direct_wall_ns'];need(s==x['api_sum_ns'] and s<=w<CAP_NS and x['accepted']==SAMPLES and x['warmups']==16 and x['logical_input_rows']==COUNTS[x['id']] and x['emitted_rows_per_call']==1 and x['scalar']==SCALAR,'exact counts, sums and direct wall')
    adequate=s>=FLOOR and w>=FLOOR
    need(type(x['adequate']) is bool and x['adequate']==adequate,'exact floor disclosure')
    return {'api_ns':s,'wall_ns':w,'p50_ns':percentile(n,50),'p95_ns':percentile(n,95),'p99_ns':percentile(n,99),'adequate':adequate}
def _decision_model(bound_arms,batch_elapsed_ns):
    """Strict numerical outcome after future independent raw verification; not a verifier itself."""
    need(type(bound_arms) is list and len(bound_arms)==4 and exact_pos(batch_elapsed_ns,BATCH_NS),'exact full historical ABBA and aggregate deadline')
    arms=[]
    for i,bound in enumerate(bound_arms):
        need(type(bound) is dict and set(bound)=={'coordinate','receipt'},'explicit separately verified coordinate plus unchanged raw receipt')
        c=bound['coordinate'];role=ORDER[i];s=identity.SOURCE[role];p=identity.ACTUAL_STATIC_PINS;pin=p['binaries'][role]
        need(type(c) is dict and c['kind']=='mandatory-count-sink-arm-coordinate-v1' and type(c['index']) is int and c['index']==i and c['role']==role and type(c['wire_mode']) is int and c['wire_mode']==0 and type(c['sink_macro_mode']) is type(identity.SINK_MODE[role]) and c['sink_macro_mode']==identity.SINK_MODE[role] and c['source_commit']==s['commit'] and c['source_tree']==s['tree'] and c['binary_sha256']==pin['sha256'] and type(c['binary_bytes']) is int and c['binary_bytes']==pin['bytes'] and c['pair_artifact_id']==p['artifact_id'] and c['pair_artifact_sha256']==p['zip']['sha256'],'exact independently verified per-index external role/source/binary/artifact and ordinary wire0')
        arms.append(bound['receipt'])
    for i,a in enumerate(arms):
        # Expected API receiver output plus explicit actual resource record from future independent guard.
        need(type(a['mode']) is int and a['mode']==0 and a['actual_count']==1536 and a['role']==ORDER[i] and exact_pos(a['build_ns'],CAP_NS-1) and exact_pos(a['charged_peak_rss_bytes'],RSS_MAX),'exact ordinary wire0/positive build and charged resource witness')
        need([x['id'] for x in a['classes']]==list(CLASSES),'exact ordered two COUNT classes')
        lower=a['build_ns']+sum(x['direct_wall_ns'] for x in a['classes'])
        need(type(lower) is int and lower==a['aggregate_native_lower_bound_ns'] and 0<lower<=175000000000,'exact COUNT serial lower bound after actual independent guard')
        for x in a['classes']:
            factor=x['id']==10
            p=x['plan'];q=x['profile'];role=ORDER[i];cid=x['id']
            expected=receipts.operators(cid,role)
            need(p['strategy']==8 and p['workers']==1 and type(p['factorized']) is bool and p['factorized']==factor and p['route']==receipts.route(cid,role) and p['operators']==[op.decode() for op in expected] and p['sha256']==receipts.expected_plan_sha(cid,role),'exact role-specific COUNT plan')
            need(q['actual_strategy']==8 and q['workers']==1 and q['output_rows']==1 and q['aggregate_input_rows']==23811 and q['aggregate_groups']==1 and (q['scan_opens'],q['scanned_rows'],q['chunks'],q['decoded_bytes'],q['disk_reads'],q['disk_hits'])==(2,45468,46,210446,0,0) and (q['bgp_subplans'],q['bgp_rows'],q['count_batches'])==receipts.counters(cid,role) and q['timing_claim'] is False,'exact role-specific profile; not timed')
        need(a['full_ordinal_correctness']['ordinal_total']==156897 and a['full_ordinal_correctness']['counts']==[91174,6990,8,6841,6990,23811,8569,592,11922,0],'full preclock ordinal scope')
    need(all(a['classes'][0]['plan']==arms[0]['classes'][0]['plan'] and a['classes'][0]['profile']==arms[0]['classes'][0]['profile'] for a in arms),'factor control unchanged in all four arms')
    need(all(arms[a]['classes'][1]['plan']==arms[b]['classes'][1]['plan'] and arms[a]['classes'][1]['profile']==arms[b]['classes'][1]['profile'] for a,b in ((0,3),(1,2))),'same role class11 reproducible')
    pairs=((0,1),(3,2))
    # Peak charged RSS is arm-wide; compare each adjacent pair separately, no pooled per-class claim.
    rss=[Fraction(arms[current]['charged_peak_rss_bytes'],arms[old]['charged_peak_rss_bytes']) for old,current in pairs]
    rss_ok=all(v<=Fraction(105,100) for v in rss)
    report=[];all_controls=True
    for i,c in enumerate(CLASSES):
        raw=[metric(a['classes'][i]) for a in arms];adequate=all(x['adequate'] for x in raw)
        details=[];ok=adequate;target=adequate and c==11
        if adequate:
            for oi,ni in pairs:
                o,n=raw[oi],raw[ni]
                ratios={'api_qps':Fraction(o['api_ns'],n['api_ns']),'wall_qps':Fraction(o['wall_ns'],n['wall_ns'])}
                ratios.update({k:Fraction(n[k],o[k]) for k in ('p50_ns','p95_ns','p99_ns')})
                ctrl=all(ratios[k]>=Fraction(95,100) for k in ('api_qps','wall_qps')) and all(ratios[k]<=Fraction(105,100) for k in ('p50_ns','p95_ns','p99_ns'))
                ok &= ctrl
                if c==11:target &= ratios['api_qps']>=Fraction(110,100) and ratios['p95_ns']<=Fraction(90,100)
                details.append({'pair':[oi,ni],'ratios':{k:[v.numerator,v.denominator] for k,v in ratios.items()},'control_pass':ctrl})
        # No pool, no ratio for inadequate class; complete raw times remain required.
        all_controls &= ok
        report.append({'id':c,'role':'mandatory-count-sink-target' if c==11 else 'factorized-count-nontarget-control','all_four_adequate':adequate,'raw_metrics':raw,'pairs':details,'control_pass':ok,'target_pass':target})
    return {'classes':report,'build_ns_individual':[a['build_ns'] for a in arms],'charged_peak_rss_bytes_individual':[a['charged_peak_rss_bytes'] for a in arms],'charged_rss_ratios':[[x.numerator,x.denominator] for x in rss],'rss_control_pass':rss_ok,'decision':'MANDATORY_COUNT_SINK_TARGET_ONLY' if all_controls and rss_ok and report[1]['target_pass'] else 'HOLD','wire_mode':0,'same_source_private_count_sink_only':True,'production_change':False,'historical_hold_preserved':True,'no_cross_host_pool':True,'not_runtime_admission':True}

def decision(arms,batch_elapsed_ns):
    # Actual external first-ref source context and independent raw guard
    # verification are mandatory; numeric result alone is not admission.
    context=external.require_authenticated_review()
    need(type(arms) is list and all(a['coordinate']['runtime_source_sha256']==context['sha256'] and a['coordinate']['ci']==context['record']['ci'] for a in arms),'exact same actual reviewed source context for independent comparison')
    return _decision_model(arms,batch_elapsed_ns)
