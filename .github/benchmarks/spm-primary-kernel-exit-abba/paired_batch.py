"""Fixed SPM ABBA, independently observe each fresh bounded controller."""
import argparse,subprocess,sys,time,os
import recovery_guard as g
import spm_admission as c
import spm_adapter as a
import spm_observe as oracle
import spm_primary_select_receipts as receipt
import live_expiry as live
def summarize(arms):
    g.need([a['mode'] for a in arms]==c.SEQUENCE,'exact ABBA order')
    result=[]
    for i,fixture in enumerate(receipt.CASES):
        name=fixture["name"]
        rows=[a['classes'][i] for a in arms]
        g.need(all(x['label']==name and x['samples']==fixture['samples'] and x['rows']==fixture['rows'] and x['bag_hash']==fixture['bag_hash'] for x in rows),'exact matched classes')
        def pair(off,on):
            z=rows[off];y=rows[on]
            return {'off_index':off,'on_index':on,'qps_ratio':y['api_qps']/z['api_qps'],
                    'wall_qps_ratio':y['class_wall_qps']/z['class_wall_qps'],'p50_change_pct':100*(y['p50_ns']/z['p50_ns']-1),'p95_change_pct':100*(y['p95_ns']/z['p95_ns']-1),
                    'p99_change_pct':100*(y['p99_ns']/z['p99_ns']-1),
                    'primary_improvement':z['total_api_ns']*10>=y['total_api_ns']*11 and y['p95_ns']*10<=z['p95_ns']*9,
                    'no_material_regression':z['total_api_ns']*20>=y['total_api_ns']*19 and y['p50_ns']*20<=z['p50_ns']*21 and y['p95_ns']*20<=z['p95_ns']*21 and z['class_wall_ns']*20>=y['class_wall_ns']*19,
                    'p99_tail_review':y['p99_ns']*20>z['p99_ns']*21}
        sufficient=all(x['sufficient'] for x in rows)
        result.append({'class':i,'name':name,'all_four_sufficient_time':sufficient,
                       'raw_total_api_ns':[x['total_api_ns'] for x in rows],'raw_direct_wall_ns':[x['class_wall_ns'] for x in rows],'pairs':[pair(0,1),pair(3,2)] if sufficient else []})
    return result
def decision(classes,arms):
    g.need(len(classes)==7 and [x['class'] for x in classes]==list(range(7)),'exact predeclared evaluation classes')
    insufficient=[x['class'] for x in classes if not x['all_four_sufficient_time']]
    wins=[x['class'] for x in classes if x['class'] in c.DECISION['primary_classes'] and x['all_four_sufficient_time'] and all(p['primary_improvement'] for p in x['pairs'])]
    regressions=[x['class'] for x in classes if x['all_four_sufficient_time'] and not all(p['no_material_regression'] for p in x['pairs'])]
    tail_review=[x['class'] for x in classes if x['all_four_sufficient_time'] and any(p['p99_tail_review'] for p in x['pairs'])]
    g.need(len(arms)==4 and all(type(a['peak_aggregate_rss']) is int and a['peak_aggregate_rss']>0 for a in arms),'exact all4 RSS')
    rss=[a['peak_aggregate_rss'] for a in arms]
    rss_regression=any(rss[on]*20>rss[off]*21 for off,on in ((0,1),(3,2)))
    state=('NO_MERGE_REGRESSION' if regressions or rss_regression else 'HOLD_INSUFFICIENT_TIME' if insufficient else
           'NO_MERGE_NO_PRIMARY_BENEFIT' if set(wins)!=set(c.DECISION["primary_classes"]) else 'HOLD_P99_REVIEW' if tail_review else 'INTEGRATION_REVIEW_ELIGIBLE')
    return {'policy':c.DECISION,'status':state,'insufficient_classes':insufficient,'primary_wins':wins,
            'regression_classes':regressions,'rss_bytes':rss,'rss_regression':rss_regression,'p99_review_classes':tail_review,'no_automatic_merge':True}
def execute(workspace,plan_sha,observed_sha,provider_sha):
    batch_expiry=live.require_live('batch')
    w,proof=c.root_paths(workspace);approval=c.expected_approval(w,plan_sha,observed_sha,provider_sha)
    g.need(approval['expiry_chain'][-1]['observed_utc_epoch_ns']<=batch_expiry['observed_utc_epoch_ns'],'actual batch after same-job benign proof')
    g.need(not proof.exists() and not proof.is_symlink() and not (w/'spm-exclusive.lock').exists() and all(not (w/f'spm-arm-{i}').exists() for i in range(4)),'fresh one-attempt exact ABBA inventory')
    raw=g.canon(approval)+b'\n';approval_sha=g.sha(raw);proof.mkdir(mode=0o700);g.write_new(proof/'approval.json',raw);g.need(g.read_regular(proof/'approval.json',g.MIB,approval_sha)==raw,'exact reviewed envelope')
    g.write_new(proof/'batch-attempt.json',g.canon({'kind':'spm-batch-attempt-v1','approval_sha256':approval_sha,'plan_sha256':plan_sha,'provider_sha256':provider_sha,'prework_observed_sha256':observed_sha,'ci':approval['ci'],'expiry_admission':batch_expiry})+b'\n')
    arms=[];end=time.monotonic()+4*g.DEADLINE;previous_utc=batch_expiry['observed_utc_epoch_ns']
    for i,mode in enumerate(c.SEQUENCE):
        spec=a.Adapter(mode,w,plan_sha,approval_sha,observed_sha,provider_sha)
        g.need(spec.verify_ordinary_ci() is True and spec.verify_runtime_approval() is True and g.logical_size((w,))<=g.SCRATCH_MAX,'actual gate/source full scratch cap')
        arm_expiry=live.require_live('arm')
        g.need(arm_expiry['observed_utc_epoch_ns']>=previous_utc,'actual UTC nondecreasing before arm')
        t=time.monotonic();remaining=end-t;g.need(remaining>0,'full ABBA deadline')
        cmd=[sys.executable,'-B','/bench-code/arm_runner.py','--workspace',str(w),'--index',str(i),'--plan-sha256',plan_sha,'--approval-sha256',approval_sha,'--prework-observed-sha256',observed_sha,'--provider-sha256',provider_sha]
        env={k:os.environ[k] for k in ('PATH','LANG','LC_ALL','TZ','GITHUB_ACTIONS','GITHUB_RUN_ID','GITHUB_RUN_ATTEMPT','GITHUB_SHA','GITHUB_JOB') if k in os.environ};child=subprocess.run(cmd,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=min(g.DEADLINE,remaining),check=False);elapsed=time.monotonic()-t
        finish_expiry=live.require_live('finish')
        g.need(child.returncode==0 and not child.stderr and 0<len(child.stdout)<=g.MIB and 0<elapsed<g.DEADLINE and time.monotonic()<end,'actual normal bounded independent controller return')
        attempt=g.unique_json(g.read_regular(proof/f'arm-{i}-attempt.json',4096))
        inner=attempt['expiry_admission'];g.need(attempt['index']==i and attempt['mode']==mode and inner==live.evaluate('arm',inner['observed_utc_epoch_ns']) and arm_expiry['observed_utc_epoch_ns']<=inner['observed_utc_epoch_ns']<=finish_expiry['observed_utc_epoch_ns'],'actual ordered host/child UTC gate timing')
        previous_utc=finish_expiry['observed_utc_epoch_ns']
        ret=g.unique_json(child.stdout);g.need(child.stdout==g.canon(ret)+b'\n','exact canonical actual return')
        d,res,terminal,marker=oracle.verify_arm(spec,ret,w/f'spm-arm-{i}',elapsed)
        event={'kind':'spm-arm-observed-v1','index':i,'mode':mode,'guard_pass':True,'approval_sha256':approval_sha,'provider_sha256':provider_sha,'prework_observed_sha256':observed_sha,'actual_normal_return':True,'ci':approval['ci'],'terminal_sha256':terminal,'completion_candidate_sha256':marker,'returned_stdout_sha256':g.sha(child.stdout),'classes':res['classes'],'raw_stdout_sha256':res['stdout_sha256'],'peak_aggregate_rss':d['peak_aggregate_rss'],'controller_elapsed_s':elapsed,'guard_elapsed_s':d['elapsed_s'],'expiry_admission':arm_expiry,'expiry_inner_admission':inner,'expiry_finish':finish_expiry,'exit_readiness_revision':d['exit_readiness_revision'],'exit_race':d['exit_race'],'fd_exit_revision':d['fd_exit_revision'],'fd_exit_race':d['fd_exit_race'],'ptrace_revision':d['ptrace_revision'],'ptrace_evidence_sha256':g.sha(g.canon([d[k] for k in ('ptrace_attach','ptrace_exit_stop','ptrace_continue','ptrace_actions')])),'ptrace_actions':d['ptrace_actions'],'prework_evidence_sha256':g.sha(g.canon(d['positive_prework'])),'native_resource_evidence':{k:d[k] for k in ('quiet_cpu_samples','scratch_peak','workspace_free_min','tmp_free_min')}}
        raw=g.canon(event)+b'\n';path=proof/f'arm-{i}-observed.json';g.write_new(path,raw);g.need(g.read_regular(path,g.MIB)==raw and g.logical_size((w,))<=g.SCRATCH_MAX,'exact observed receipt, persisted arm and full scratch')
        arms.append(event)
    g.need(len({x['terminal_sha256'] for x in arms})==4 and all(0<x['guard_elapsed_s']<=x['controller_elapsed_s']<g.DEADLINE and 0<sum(r['total_api_ns'] for r in x['classes'])<=sum(r['class_wall_ns'] for r in x['classes'])<=int(x['guard_elapsed_s']*1e9) for x in arms),'actual serial class wall and API within guarded elapsed')
    classes=summarize(arms)
    result_expiry=live.require_live('finish')
    g.need(result_expiry['observed_utc_epoch_ns']>=previous_utc,'actual final UTC after last arm')
    result={'kind':'spm-kernel-exit-guarded-abba-v1','final_event':'ABBA_PASS','scope':c.SCOPE,'arms':arms,'classes':classes,'performance_decision':decision(classes,arms),'expiry_finish':result_expiry,'plan_sha256':plan_sha,'approval_sha256':approval_sha,'provider_sha256':provider_sha,'prework_observed_sha256':observed_sha,'ci':approval['ci']}
    raw=g.canon(result)+b'\n';p=proof/'result.json';g.write_new(p,raw);g.need(g.read_regular(p,g.MIB)==raw and time.monotonic()<end,'exact complete bounded summary')
    sys.stdout.buffer.write(raw);sys.stdout.buffer.flush()
def main():
    p=argparse.ArgumentParser();p.add_argument('--workspace',required=True);p.add_argument('--plan-sha256',required=True);p.add_argument('--prework-observed-sha256',required=True);p.add_argument('--provider-sha256',required=True);a=p.parse_args();execute(a.workspace,a.plan_sha256,a.prework_observed_sha256,a.provider_sha256)
if __name__=='__main__':main()
