"""Prospective external FCR four-group numeric gate. Accepts already exact independently raw-bound group receipts only; no actual execution."""
import math
def need(ok,msg):
    if not ok:raise ValueError(msg)
def analyze(groups,roster):
    need(type(groups) is list and len(groups)==4 and type(roster) is list and len(roster)==22,'exact four groups /22 roster')
    need([g['group'] for g in groups]==list(range(4)) and len({g['runner_id'] for g in groups})==4,'exact ordered distinct runners')
    need(sum(e['target'] is True for e in roster)==6 and sum(e['target'] is False for e in roster)==16,'exact targets/controls')
    findings=[];passed=0;memory=0
    for g in groups:
        need(type(g) is dict and set(g)=={'group','runner_id','raw_physical_verified','pairs','rss_kib'} and type(g['group']) is int and type(g['runner_id']) is int and g['runner_id']>0 and g['raw_physical_verified'] is True,'exact already-verified group provenance')
        rss=g['rss_kib'];need(type(rss) is list and len(rss)==4 and all(type(x) is int and 0<x<=1048576 for x in rss),'exact RSS KiB arm witness')
        for pi,(off,on) in enumerate(((rss[0],rss[1]),(rss[3],rss[2]))):
            ratio=on/off;memory+=1
            if ratio>1.05:findings.append({'group':g['group'],'pair':pi,'metric':'RSS','ratio':ratio})
        ratio=max(rss[1],rss[2])/max(rss[0],rss[3]);memory+=1
        if ratio>1.05:findings.append({'group':g['group'],'pair':'groupmax','metric':'RSS','ratio':ratio})
        need(type(g['pairs']) is list and len(g['pairs'])==2,'exact pair roster')
        for pi,p in enumerate(g['pairs']):
            need(type(p) is list and len(p)==22,'exact all classes')
            for e,row in zip(roster,p):
                need(type(row) is dict and set(row)=={'id','target','valid','ratios'} and row['id']==e['id'] and row['target'] is e['target'] and type(row['valid']) is bool,'exact class identity')
                ident={'group':g['group'],'pair':pi,'class':row['id'],'target':row['target']}
                if not row['valid']:
                    need(row['ratios'] is None,'underfloor null ratios');findings.append({**ident,'metric':'underfloor'});continue
                q=row['ratios'];need(type(q) is dict and set(q)=={'api_qps_ratio','wall_qps_ratio','p50_ratio','p95_ratio','p99_ratio'} and all(type(v) in (int,float) and math.isfinite(v) and v>0 for v in q.values()),'exact finite ratios')
                before=len(findings)
                for metric,threshold in [('api_qps_ratio',1.10 if e['target'] else .95),('wall_qps_ratio',1.10 if e['target'] else .95)]:
                    if q[metric]<threshold:findings.append({**ident,'metric':metric,'ratio':q[metric],'threshold':threshold})
                for metric,threshold in [('p50_ratio',1.05),('p95_ratio',.95 if e['target'] else 1.05),('p99_ratio',1.05)]:
                    if q[metric]>threshold:findings.append({**ident,'metric':metric,'ratio':q[metric],'threshold':threshold})
                if len(findings)==before:passed+=1
    need(memory==12,'exact 4 groups x (2 pair+1 max) memory comparisons')
    return {'status':'PASS_NUMERIC' if not findings and passed==176 else 'HOLD_NUMERIC','comparisons':176,'pass_count':passed,'memory_comparisons':memory,'findings':findings}
