"""Source-only J2 comparison scaffold. Inputs MUST come from future reviewed independent exact raw guard verifier.
No provider fetch, native invocation, file access, or runtime admission. This pure comparator alone cannot qualify an arm."""
from fractions import Fraction
from math import ceil
from hashlib import sha256
ORDER=(0,1,1,0)
CLASSES=(4,5)
COUNTS={4:6990,5:23811}
SAMPLES=64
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
    s=sum(n);w=x['direct_wall_ns'];need(s==x['api_sum_ns'] and s<=w<CAP_NS and x['accepted']==SAMPLES and x['warmups']==16 and x['rows']==COUNTS[x['id']],'exact counts, sums and direct wall')
    adequate=s>=FLOOR and w>=FLOOR
    need(type(x['adequate']) is bool and x['adequate']==adequate,'exact floor disclosure')
    return {'api_ns':s,'wall_ns':w,'p50_ns':percentile(n,50),'p95_ns':percentile(n,95),'p99_ns':percentile(n,99),'adequate':adequate}
def decision(arms,batch_elapsed_ns):
    """Strict numerical outcome after future independent raw verification; not a verifier itself."""
    need(len(arms)==4 and exact_pos(batch_elapsed_ns,BATCH_NS),'exact full ABBA and aggregate deadline')
    for i,a in enumerate(arms):
        # Expected API receiver output plus explicit actual resource record from future independent guard.
        need(a['mode']==ORDER[i] and a['actual_count']==128 and exact_pos(a['build_ns'],CAP_NS-1) and exact_pos(a['charged_peak_rss_bytes'],RSS_MAX),'exact mode/positive build and charged resource witness')
        need([x['id'] for x in a['classes']]==list(CLASSES),'exact ordered two classes')
        need(a['full_ordinal_correctness']['ordinal_total']==156897 and a['full_ordinal_correctness']['counts']==[91174,6990,8,6841,6990,23811,8569,592,11922,0],'full preclock ordinal verification scope (raw proof separate)')
    need(all(arms[0]['classes'][i]['plan']==arms[3]['classes'][i]['plan'] and arms[1]['classes'][i]['plan']==arms[2]['classes'][i]['plan'] for i in range(2)),'same-mode actual full canonical plan reproducibility')
    pairs=((0,1),(3,2))
    # Peak charged RSS is arm-wide; compare each adjacent pair separately, no pooled per-class claim.
    rss=[Fraction(arms[on]['charged_peak_rss_bytes'],arms[off]['charged_peak_rss_bytes']) for off,on in pairs]
    rss_ok=all(v<=Fraction(105,100) for v in rss)
    report=[];all_controls=True
    for i,c in enumerate(CLASSES):
        raw=[metric(a['classes'][i]) for a in arms];adequate=all(x['adequate'] for x in raw)
        details=[];ok=adequate;target=adequate and c==5
        if adequate:
            for oi,ni in pairs:
                o,n=raw[oi],raw[ni]
                ratios={'api_qps':Fraction(o['api_ns'],n['api_ns']),'wall_qps':Fraction(o['wall_ns'],n['wall_ns'])}
                ratios.update({k:Fraction(n[k],o[k]) for k in ('p50_ns','p95_ns','p99_ns')})
                ctrl=all(ratios[k]>=Fraction(95,100) for k in ('api_qps','wall_qps')) and all(ratios[k]<=Fraction(105,100) for k in ('p50_ns','p95_ns','p99_ns'))
                ok &= ctrl
                if c==5:target &= ratios['api_qps']>=Fraction(110,100) and ratios['p95_ns']<=Fraction(90,100)
                details.append({'pair':[oi,ni],'ratios':{k:[v.numerator,v.denominator] for k,v in ratios.items()},'control_pass':ctrl})
        # No pool, no ratio for inadequate class; complete raw times remain required.
        all_controls &= ok
        report.append({'id':c,'role':'bound-star-control' if c==4 else 'eligible-path-target','all_four_adequate':adequate,'raw_metrics':raw,'pairs':details,'control_pass':ok,'target_pass':target})
    return {'classes':report,'build_ns_individual':[a['build_ns'] for a in arms],'charged_peak_rss_bytes_individual':[a['charged_peak_rss_bytes'] for a in arms],'charged_rss_ratios':[[x.numerator,x.denominator] for x in rss],'rss_control_pass':rss_ok,'decision':'CANDIDATE_TARGET_ONLY' if all_controls and rss_ok and report[1]['target_pass'] else 'HOLD','no_cross_host_pool':True,'not_runtime_admission':True}
