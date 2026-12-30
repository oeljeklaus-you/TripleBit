"""Exact all-four same-host V1a class reducer. Does not launch any native process."""
from receipt_oracle import COHORTS
import math
SCHEDULE=('off','on','on','off')
def need(v,msg):
    if not v:raise ValueError(msg)
def summarize(cohort,arms):
    need(cohort in COHORTS and len(arms)==4 and [x['mode'] for x in arms]==list(SCHEDULE),'four predeclared arms')
    classes=[]
    for name,n in COHORTS[cohort]:
        samples=[a['result']['classes'][name] for a in arms]
        fields=('count','rows','hash','requested_workers','actual_preclock_workers','preclock_strategy','stages','probe','parallel')
        see=lambda s:tuple(s[k] for k in fields)
        need(all(see(s)==see(samples[0]) for s in samples) and samples[0]['count']==n,'exact common work/control receipts')
        enough=all(s['adequate'] and s['api_ns']>=100_000_000 and s['wall_ns']>=100_000_000 for s in samples)
        pairs=[]
        if enough:
            for off,on in ((samples[0],samples[1]),(samples[3],samples[2])):
                pairs.append({'qps_gain_pct':100*(off['api_ns']/on['api_ns']-1),
                              'p50_regression_pct':100*(on['p50_ns']/off['p50_ns']-1),
                              'p95_regression_pct':100*(on['p95_ns']/off['p95_ns']-1),
                              'p99_regression_pct':100*(on['p99_ns']/off['p99_ns']-1),
                              'wall_regression_pct':100*(on['wall_ns']/off['wall_ns']-1)})
        adverse=enough and any(p['qps_gain_pct']<-5 or p['p95_regression_pct']>5 or p['p99_regression_pct']>5 or p['wall_regression_pct']>5 for p in pairs)
        status='HOLD-inadequate' if not enough else 'HOLD-adverse' if adverse else 'no-material-adverse'
        classes.append({'class':name,'status':status,'all_four_api_wall_adequate':enough,'comparisons':pairs,'raw_arms':samples,
                        'p99_precision':'max-of-64' if n==64 else 'nearest-rank-full-samples'})
    rss=[a['peak_aggregate_rss'] for a in arms]
    need(all(type(x) is int and 0<x<=1024**3 for x in rss),'actual positive bounded RSS')
    rss_pairs=[{'off':rss[0],'on':rss[1]},{'off':rss[3],'on':rss[2]}]
    adverse_rss=any(p['on']-p['off']>max(8*1024**2,p['off']*0.10) for p in rss_pairs)
    return {'cohort':cohort,'classes':classes,'rss_bytes':rss,'rss_pairs':rss_pairs,'rss_review':adverse_rss,'cohort_no_material_adverse':all(c['status']=='no-material-adverse' for c in classes) and not adverse_rss,'auto_merge':False,'scope':'same host within cohort, exact API latency/QPS, no cross-host pooling; all eight cohorts independently required'}
