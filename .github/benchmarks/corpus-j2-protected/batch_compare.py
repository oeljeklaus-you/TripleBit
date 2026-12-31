"""Source-only historical COUNT comparison scaffold. Inputs MUST come from future reviewed independent exact raw guard verifier; candidate mandatory COUNT sink is not yet a production optimization.
No provider fetch, native invocation, file access, or runtime admission. Fixed historical external roles only; both child receipts are ordinary wire0."""
from fractions import Fraction
from math import ceil
from hashlib import sha256
import historical_role_identity as identity
import historical_external_review as external
import uniprot_count_path_receipts as receipts
ORDER=identity.ORDER
CLASSES=tuple(range(10,16))
COUNTS=receipts.ROWS
TARGETS=receipts.TARGETS
SAMPLES=768
FLOOR=100_000_000
RSS_MAX=1<<30
CAP_NS=180_000_000_000
BATCH_NS=720_000_000_000
def need(x,m):
    if not x:raise ValueError(m)
def exact_pos(n,cap):return type(n) is int and 0<n<=cap
def percentile(raw,p):
    return sorted(raw)[ceil(Fraction(len(raw)*p,100))-1]
def metric(x):
    n=x['samples_ns'];need(type(n) is list and len(n)==SAMPLES and all(exact_pos(v,CAP_NS-1) for v in n),'all exact positive raw nanos')
    s=sum(n);w=x['direct_wall_ns'];need(type(x['api_sum_ns']) is int and type(w) is int and s==x['api_sum_ns'] and s<=w<CAP_NS and type(x['accepted']) is int and x['accepted']==SAMPLES and type(x['warmups']) is int and x['warmups']==16 and x['logical_input_rows']==COUNTS[x['id']] and x['emitted_rows_per_call']==1 and x['scalar']==receipts.scalar(COUNTS[x['id']]).decode(),'exact counts, sums and direct wall')
    adequate=s>=FLOOR and w>=FLOOR
    need(type(x['adequate']) is bool and x['adequate']==adequate,'exact floor disclosure')
    return {'api_ns':s,'wall_ns':w,'p50_ns':percentile(n,50),'p95_ns':percentile(n,95),'p99_ns':percentile(n,99),'adequate':adequate}
def _decision_model(bound_arms,batch_elapsed_ns):
    """Numerical outcome after independent raw verification; not runtime admission."""
    need(type(bound_arms) is list and len(bound_arms)==4 and exact_pos(batch_elapsed_ns,BATCH_NS),'exact full expanded ABBA and aggregate deadline')
    arms=[]
    for i,bound in enumerate(bound_arms):
        need(type(bound) is dict and set(bound)=={'coordinate','receipt'},'explicit independently verified coordinate and receipt')
        c=bound['coordinate'];role=ORDER[i];s=identity.SOURCE[role];p=identity.ACTUAL_STATIC_PINS;pin=p['binaries'][role]
        need(type(c) is dict and c['kind']=='mandatory-count-sink-arm-coordinate-v1' and type(c['index']) is int and c['index']==i and c['role']==role and type(c['wire_mode']) is int and c['wire_mode']==0 and type(c['sink_macro_mode']) is int and c['sink_macro_mode']==identity.SINK_MODE[role] and c['source_commit']==s['commit'] and c['source_tree']==s['tree'] and c['binary_sha256']==pin['sha256'] and type(c['binary_bytes']) is int and c['binary_bytes']==pin['bytes'] and c['pair_artifact_id']==p['artifact_id'] and c['pair_artifact_sha256']==p['zip']['sha256'],'exact per-index role/source/binary/artifact and wire0')
        arms.append(bound['receipt'])
    for i,a in enumerate(arms):
        need(type(a['mode']) is int and a['mode']==0 and type(a['actual_count']) is int and a['actual_count']==4608 and type(a['warmup_count']) is int and a['warmup_count']==96 and a['role']==ORDER[i] and exact_pos(a['build_ns'],CAP_NS-1) and exact_pos(a['charged_peak_rss_bytes'],RSS_MAX),'exact six classes, warmups and charged resource')
        need(a['untimed_controls']==[{'id':cid,'scalar':receipts.scalar(n).decode()} for cid,n in receipts.UNTIMED.items()],'exact three untimed typed control results')
        need([x['id'] for x in a['classes']]==list(CLASSES),'exact ordered six COUNT classes')
        lower=a['build_ns']+sum(x['direct_wall_ns'] for x in a['classes'])
        need(type(a['aggregate_native_lower_bound_ns']) is int and lower==a['aggregate_native_lower_bound_ns'] and 0<lower<=175_000_000_000,'exact raw-derived serial lower bound')
        for x in a['classes']:
            cid=x['id'];role=ORDER[i];factor=cid==10;p=x['plan'];q=x['profile'];expected=receipts.operators(cid,role)
            need(p['strategy']==8 and p['workers']==1 and type(p['factorized']) is bool and p['factorized']==factor and p['route']==receipts.route(cid,role) and p['operators']==[op.decode() for op in expected] and p['sha256']==receipts.expected_plan_sha(cid,role),'exact role-specific plan')
            need(q['actual_strategy']==8 and q['workers']==1 and q['output_rows']==1 and q['aggregate_input_rows']==COUNTS[cid] and q['aggregate_groups']==1 and (q['bgp_subplans'],q['bgp_rows'],q['count_batches'])==receipts.counters(cid,role) and q['timing_claim'] is False,'exact role-specific counters, not timed')
            resident=(q['scan_opens'],q['scanned_rows'],q['chunks'],q['decoded_bytes'],q['disk_reads'],q['disk_hits'])
            need(all(type(v) is int for v in resident),'typed resident work')
            if cid<=13:need(resident==(2,45468,46,210446,0,0),'exact original path physical work')
            else:
                opens,scanned,chunks,decoded,dreads,dhits=resident
                need(dreads==dhits==0 and 0<opens<=2+28980+16488 and 0<chunks<=29*opens and 0<scanned<=1024*chunks and 2*scanned<=decoded<=65536*chunks,'bounded new control actual resident work')
        need(a['full_ordinal_correctness']['ordinal_total']==156897 and a['full_ordinal_correctness']['counts']==[91174,6990,8,6841,6990,23811,8569,592,11922,0],'full preclock ordinal scope')
    # Both controls and targets preserve exact all-four physical/logical work
    # except the deliberately optimized count-batch counter.
    for j,cid in enumerate(CLASSES):
        profiles=[a['classes'][j]['profile'] for a in arms]
        expected={k:v for k,v in profiles[0].items() if k!='count_batches'}
        need(all({k:v for k,v in p.items() if k!='count_batches'}==expected for p in profiles),'same-class physical and logical work')
        need(all(arms[a]['classes'][j]['plan']==arms[b]['classes'][j]['plan'] and arms[a]['classes'][j]['profile']==arms[b]['classes'][j]['profile'] for a,b in ((0,3),(1,2))),'same-role plan/profile reproducible')
    raws=[[metric(a['classes'][j]) for a in arms] for j in range(len(CLASSES))]
    under=[{'arm':i,'class':cid} for cid,raw in zip(CLASSES,raws) for i,z in enumerate(raw) if not z['adequate']]
    report=[{'id':cid,'role':'mandatory-count-sink-target' if cid in TARGETS else 'nontarget-control','raw_metrics':raw,'all_four_adequate':all(z['adequate'] for z in raw)} for cid,raw in zip(CLASSES,raws)]
    out={'classes':report,'build_ns_individual':[a['build_ns'] for a in arms],'charged_peak_rss_bytes_individual':[a['charged_peak_rss_bytes'] for a in arms],'underfloor':under,'ratios':None,'decision':'HOLD_UNDERFLOOR','wire_mode':0,'same_source_private_count_sink_only':True,'production_change':False,'historical_hold_preserved':True,'no_cross_host_pool':True,'not_runtime_admission':True,'performance_claim':False}
    if under:return out
    failures=[];ratios=[];rss=[]
    for oi,ni in ((0,1),(3,2)):
        for cid,raw in zip(CLASSES,raws):
            a,b=raw[oi],raw[ni];target=cid in TARGETS
            q={'api_qps':Fraction(a['api_ns'],b['api_ns']),'wall_qps':Fraction(a['wall_ns'],b['wall_ns'])}
            q.update({k:Fraction(b[k],a[k]) for k in ('p50_ns','p95_ns','p99_ns')})
            for k in ('api_qps','wall_qps'):
                if q[k]<Fraction(110 if target else 95,100):failures.append([oi,ni,cid,k])
            for k in ('p50_ns','p95_ns','p99_ns'):
                if q[k]>Fraction(90 if target and k=='p95_ns' else 105,100):failures.append([oi,ni,cid,k])
            ratios.append({'pair':[oi,ni],'class':cid,'ratios':{k:[v.numerator,v.denominator] for k,v in q.items()}})
        q=Fraction(arms[ni]['charged_peak_rss_bytes'],arms[oi]['charged_peak_rss_bytes'])
        rss.append({'pair':[oi,ni],'charged_rss_ratio':[q.numerator,q.denominator]})
        if q>Fraction(105,100):failures.append([oi,ni,'charged_peak_rss_bytes'])
    out.update(ratios=ratios,charged_rss_ratios=rss,failures=failures,decision='HOLD_REGRESSION' if failures else 'EXPANDED_MANDATORY_COUNT_SINK_TARGET_CLASSES_ONLY')
    return out

def decision(arms,batch_elapsed_ns):
    # Actual external first-ref source context and independent raw guard
    # verification are mandatory; numeric result alone is not admission.
    context=external.require_authenticated_review()
    need(type(arms) is list and all(a['coordinate']['runtime_source_sha256']==context['sha256'] and a['coordinate']['ci']==context['record']['ci'] for a in arms),'exact same actual reviewed source context for independent comparison')
    return _decision_model(arms,batch_elapsed_ns)
