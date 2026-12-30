"""Pure exact decision model for future protected SPIP ABBA; no execution authority."""
import spip_timing_receipts as receipt
SEQUENCE=['OFF','ON','ON','OFF']
POLICY={'min_total_api_ns_each_class_each_arm':100000000,'primary_classes':[0,1,2],
'primary_both_pairs_stage_rate_ratio_at_least':[11,10],'primary_both_pairs_p95_ratio_at_most':[9,10],
'all_both_pairs_stage_rate_ratio_at_least':[19,20],'all_both_pairs_p95_ratio_at_most':[21,20],
'p99_ratio_above_for_review':[6,5],'strict_adoption_p99_ratio_above_for_review':[21,20],'no_automatic_merge':True}
def compare(arms):
    receipt.need([a['mode'] for a in arms]==SEQUENCE,'exact ABBA order')
    classes=[]
    for cls,name in enumerate(receipt.NAMES):
        rows=[a['classes'][cls] for a in arms];n=receipt.SAMPLES[cls]
        receipt.need(all(x['class']==cls and x['name']==name and x['samples']==x['accepted_stages']==n for x in rows),'exact identical successful stages')
        receipt.need(all((x['generations'],x['inserted'],x['deleted'])==(rows[0]['generations'],rows[0]['inserted'],rows[0]['deleted']) for x in rows),'exact generation and edit receipt totals')
        def pair(off,on):
            z=rows[off];y=rows[on]
            return {'off_index':off,'on_index':on,'accepted_stage_rate_ratio':z['total_api_ns']/y['total_api_ns'],
                    'p50_change_pct':100*(y['p50_ns']/z['p50_ns']-1),'p95_change_pct':100*(y['p95_ns']/z['p95_ns']-1),'p99_change_pct':100*(y['p99_ns']/z['p99_ns']-1),
                    'primary_improvement':z['total_api_ns']*10>=y['total_api_ns']*11 and y['p95_ns']*10<=z['p95_ns']*9,
                    'no_material_regression':z['total_api_ns']*20>=y['total_api_ns']*19 and y['p95_ns']*20<=z['p95_ns']*21,
                    'p99_tail_review':y['p99_ns']*5>z['p99_ns']*6,'strict_adoption_p99_tail_review':y['p99_ns']*20>z['p99_ns']*21}
        sufficient=all(x['total_api_ns']>=POLICY['min_total_api_ns_each_class_each_arm'] for x in rows)
        classes.append({'class':cls,'name':name,'all_four_sufficient_time':sufficient,
                        'raw_total_api_ns':[x['total_api_ns'] for x in rows],'pairs':[pair(0,1),pair(3,2)] if sufficient else []})
    insufficient=[x['class'] for x in classes if not x['all_four_sufficient_time']]
    primary=[x['class'] for x in classes if x['class'] in POLICY['primary_classes'] and x['all_four_sufficient_time'] and all(p['primary_improvement'] for p in x['pairs'])]
    regressions=[x['class'] for x in classes if x['all_four_sufficient_time'] and not all(p['no_material_regression'] for p in x['pairs'])]
    tails=[x['class'] for x in classes if x['all_four_sufficient_time'] and any(p['p99_tail_review'] for p in x['pairs'])]
    strict_tails=[x['class'] for x in classes if x['all_four_sufficient_time'] and any(p['strict_adoption_p99_tail_review'] for p in x['pairs'])]
    state=('NO_MERGE_REGRESSION' if regressions else 'HOLD_INSUFFICIENT_TIME' if insufficient else 'NO_MERGE_NO_PRIMARY_BENEFIT' if not primary else 'HOLD_P99_REVIEW' if tails else 'HOLD_STRICT_P99_REVIEW' if strict_tails else 'INTEGRATION_REVIEW_ELIGIBLE')
    return {'classes':classes,'performance_decision':{'policy':POLICY,'status':state,'insufficient_classes':insufficient,'primary_wins':primary,'regression_classes':regressions,'p99_review_classes':tails,'strict_adoption_p99_review_classes':strict_tails,'no_automatic_merge':True}}
def model():
    import copy
    arms=[]
    for m in SEQUENCE:
        rows=[]
        for i,n in enumerate(receipt.SAMPLES):
            win=(i==2 and m=='ON')
            rows.append({'class':i,'name':receipt.NAMES[i],'samples':n,'accepted_stages':n,'generations':n,'inserted':n//2,'deleted':n//2,
                         'total_api_ns':130000000 if win else 150000000,'p50_ns':90 if win else 100,'p95_ns':90 if win else 100,'p99_ns':90 if win else 100})
        arms.append({'mode':m,'classes':rows})
    assert compare(arms)['performance_decision']['status']=='INTEGRATION_REVIEW_ELIGIBLE'
    z=copy.deepcopy(arms);z[1]['classes'][6]['total_api_ns']=99999999;v=compare(z);assert v['performance_decision']['status']=='HOLD_INSUFFICIENT_TIME' and v['classes'][6]['pairs']==[] and not v['classes'][6]['all_four_sufficient_time']
    z=copy.deepcopy(arms);z[1]['classes'][2]['p95_ns']=106;assert compare(z)['performance_decision']['status']=='NO_MERGE_REGRESSION'
    z=copy.deepcopy(arms);z[1]['classes'][2]['p99_ns']=121;assert compare(z)['performance_decision']['status']=='HOLD_P99_REVIEW'
    z=copy.deepcopy(arms);z[1]['classes'][2]['p99_ns']=106;assert compare(z)['performance_decision']['status']=='HOLD_STRICT_P99_REVIEW'
    z=copy.deepcopy(arms);z[1]['classes'][2]['total_api_ns']=150000000;assert compare(z)['performance_decision']['status']=='NO_MERGE_NO_PRIMARY_BENEFIT'
    z=copy.deepcopy(arms);z[1]['classes'][5]['p99_ns']=106;assert compare(z)['performance_decision']['status']=='HOLD_STRICT_P99_REVIEW'
    z=copy.deepcopy(arms);z[1]['classes'][3]['total_api_ns']=99999999;v=compare(z);assert v['performance_decision']['status']=='HOLD_INSUFFICIENT_TIME' and v['classes'][3]['pairs']==[]
    print('Pure SPIP predeclared benchmark decision model PASS; no native')
if __name__=='__main__':model()
