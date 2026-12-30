"""One exact selected ABBA or setup diagnostic, independent bounded controller return."""
import argparse,subprocess,sys,time,os
import recovery_guard as g
import prb_admission as c
import prb_adapter as a
import prb_observe as oracle
import prb_resident_receipts as receipt
import prb_scope as scope
import live_expiry as live
def summarize(arms,selected):
    seq=selected['sequence'];group=selected['group']
    g.need([a['mode'] for a in arms]==seq,'exact selected sequence')
    plan,_=receipt.load_plan();scenes=[x for x in plan['classes'] if group!='setup' or x['prepare_eligible']]
    g.need(len(scenes)==(29 if group=='setup' else 41),'exact selected classes')
    g.need(all(len(a['classes'])==len(scenes) and a['actual_sample_pairs']==len(scenes)*2048 and a['actual_calls']==(1146880 if group=='setup' else 1933312) for a in arms),'exact fixed counts each arm')
    classes=[];inadequate=[]
    for i,s in enumerate(scenes):
        rows=[a['classes'][i] for a in arms]
        g.need(all(x['name']==s['name'] and x['route']==s['route'] and x['calls']==s['calls'] and x['rows']==s['rows'] and x['prepare_eligible']==s['prepare_eligible'] and x['adverse_control']==s['adverse_control'] and x['sample_count']==2048 for x in rows),'exact matched class')
        enough=all(x['adequate'] is True for x in rows)
        if not enough:inadequate.append(s['name'])
        classes.append({'name':s['name'],'all_adequate':enough,'raw_api_ns':[x['api_sum_ns'] for x in rows],'raw_call_wall_ns':[x['call_wall_sum_ns'] for x in rows],'raw_class_wall_ns':[x['class_wall_ns'] for x in rows],'pairs':[]})
    decision={'policy':scope.DECISION,'group':group,'all_class_adequate':not inadequate,'inadequate_classes':inadequate,'regression_classes':[],'primary_wins':[],'whole_arm_pairs':[],'prior_hold_preserved':True,'original_disk_and_40_performance_hold':True,'no_automatic_merge':True}
    if inadequate:
        decision['status']='HOLD_INSUFFICIENT_TIME';return classes,decision
    if group=='setup':
        decision['status']='SETUP_DIAGNOSTIC_ADEQUATE_NO_RATIO'
        return classes,decision
    def match(off,on):
        result={'qps_ratio':off['class_wall_ns']/on['class_wall_ns'],'api_sum_ratio':on['api_sum_ns']/off['api_sum_ns'],'call_wall_sum_ratio':on['call_wall_sum_ns']/off['call_wall_sum_ns'],'class_wall_ratio':on['class_wall_ns']/off['class_wall_ns']}
        safe=off['class_wall_ns']*20>=on['class_wall_ns']*19 and on['class_wall_ns']*20<=off['class_wall_ns']*21 and on['api_sum_ns']*20<=off['api_sum_ns']*21 and on['call_wall_sum_ns']*20<=off['call_wall_sum_ns']*21
        for k in ('sampled_api_percentiles','sampled_call_wall_percentiles'):
            ratios={}
            for q in ('p50_ns','p95_ns','p99_ns'):
                x,y=off[k][q],on[k][q];safe=safe and y*20<=x*21;ratios[q]=y/x
            result[k+'_ratio']=ratios
        primary=off['class_wall_ns']*10>=on['class_wall_ns']*11 and all(on[k]['p95_ns']*10<=off[k]['p95_ns']*9 for k in ('sampled_api_percentiles','sampled_call_wall_percentiles'))
        return {**result,'no_material_regression':safe,'primary_improvement':primary}
    for i,s in enumerate(scenes):
        rows=[a['classes'][i] for a in arms];pairs=[match(rows[0],rows[1]),match(rows[3],rows[2])];classes[i]['pairs']=pairs
        if not all(x['no_material_regression'] for x in pairs):decision['regression_classes'].append(s['name'])
        if group=='prepared' and s['prepare_eligible'] and not s['adverse_control'] and all(x['primary_improvement'] for x in pairs):decision['primary_wins'].append(s['name'])
    external_regression=False
    for i,j in ((0,1),(3,2)):
        off,on=arms[i],arms[j]
        ratios={'off_index':i,'on_index':j,'native_wall_ratio':on['native_wall_ns']/off['native_wall_ns'],'guard_wall_ratio':on['guard_elapsed_s']/off['guard_elapsed_s'],'controller_wall_ratio':on['controller_elapsed_s']/off['controller_elapsed_s'],'peak_aggregate_rss_ratio':on['peak_aggregate_rss']/off['peak_aggregate_rss']}
        safe=on['native_wall_ns']*20<=off['native_wall_ns']*21 and on['peak_aggregate_rss']*20<=off['peak_aggregate_rss']*21 and ratios['guard_wall_ratio']<=1.05 and ratios['controller_wall_ratio']<=1.05
        ratios['no_material_regression']=safe;external_regression|=not safe;decision['whole_arm_pairs'].append(ratios)
    decision['external_regression']=external_regression
    if decision['regression_classes'] or external_regression:decision['status']='NO_MERGE_REGRESSION'
    elif group=='prepared' and len(decision['primary_wins'])!=28:decision['status']='NO_MERGE_NO_PRIMARY_BENEFIT'
    else:decision['status']='SCOPED_GROUP_REVIEW_ELIGIBLE'
    return classes,decision
def observed_event(i,mode,approval,approval_sha,provider_sha,observed_sha,returned,d,res,terminal,marker,elapsed,arm_expiry,inner,finish_expiry,launch_expiry,child_finish_expiry,validated_expiry,attempt_raw,launch_raw,child_finish_raw):
    event={'kind':'prb-arm-observed-v1','index':i,'mode':mode,'guard_pass':True,'approval_sha256':approval_sha,'provider_sha256':provider_sha,'prework_observed_sha256':observed_sha,'actual_normal_return':True,'ci':approval['ci'],'terminal_sha256':terminal,'completion_candidate_sha256':marker,'returned_stdout_sha256':g.sha(returned),'classes':res['classes'],'all_class_adequate':res['all_class_adequate'],'native_wall_ns':res['total_native_wall_ns'],'actual_calls':res['actual_calls'],'actual_sample_pairs':res['actual_sample_pairs'],'raw_stdout_sha256':res['stdout_sha256'],'peak_aggregate_rss':d['peak_aggregate_rss'],'controller_elapsed_s':elapsed,'guard_elapsed_s':d['elapsed_s'],'expiry_admission':arm_expiry,'expiry_inner_admission':inner,'expiry_finish':finish_expiry,'expiry_child_launch':launch_expiry,'expiry_child_finish':child_finish_expiry,'expiry_validated':validated_expiry,'expiry_child_attempt_sha256':g.sha(attempt_raw),'expiry_child_launch_sha256':g.sha(launch_raw),'expiry_child_finish_sha256':g.sha(child_finish_raw),'exit_readiness_revision':d['exit_readiness_revision'],'exit_race':d['exit_race'],'fd_exit_revision':d['fd_exit_revision'],'fd_exit_race':d['fd_exit_race'],'ptrace_revision':d['ptrace_revision'],'ptrace_evidence_sha256':g.sha(g.canon([d[k] for k in ('ptrace_attach','ptrace_exit_stop','ptrace_continue','ptrace_actions')])),'ptrace_actions':d['ptrace_actions'],'prework_evidence_sha256':g.sha(g.canon(d['positive_prework'])),'native_resource_evidence':{k:d[k] for k in ('quiet_cpu_samples','scratch_peak','workspace_free_min','tmp_free_min')}}
    return event
def validate_group_arms(arms,seq):
    g.need(len({x['terminal_sha256'] for x in arms})==len(seq) and all(0<x['guard_elapsed_s']<=x['controller_elapsed_s']<g.DEADLINE and 0<sum(r['api_sum_ns'] for r in x['classes'])<=sum(r['class_wall_ns'] for r in x['classes'])<=x['native_wall_ns']<=int(x['guard_elapsed_s']*1e9) for x in arms),'actual serial class wall and API within guarded elapsed')
    return True
def execute(workspace,plan_sha,observed_sha,provider_sha):
    batch_expiry=live.require_live('batch')
    w,proof=c.root_paths(workspace);approval=c.expected_approval(w,plan_sha,observed_sha,provider_sha);seq=approval['sequence'];selected=approval['selection']
    g.need(approval['expiry_chain'][-1]['observed_utc_epoch_ns']<=batch_expiry['observed_utc_epoch_ns'],'actual batch after same-job benign proof')
    g.need(not proof.exists() and not proof.is_symlink() and not (w/'prb-exclusive.lock').exists() and all(not (w/f'prb-arm-{i}').exists() for i in range(len(seq))),'fresh one-attempt exact ABBA inventory')
    raw=g.canon(approval)+b'\n';approval_sha=g.sha(raw);proof.mkdir(mode=0o700);c.write_sealed(proof/'approval.json',raw,g.MIB)
    c.write_sealed(proof/'batch-attempt.json',g.canon({'kind':'prb-batch-attempt-v1','approval_sha256':approval_sha,'plan_sha256':plan_sha,'provider_sha256':provider_sha,'prework_observed_sha256':observed_sha,'ci':approval['ci'],'expiry_admission':batch_expiry,'expiry_chain_sha256':approval['expiry_chain_sha256']})+b'\n',4096)
    arms=[];end=time.monotonic()+len(seq)*g.DEADLINE;previous_utc=batch_expiry['observed_utc_epoch_ns']
    for i,mode in enumerate(seq):
        spec=a.Adapter(mode,w,plan_sha,approval_sha,observed_sha,provider_sha)
        g.need(spec.verify_ordinary_ci() is True and spec.verify_runtime_approval() is True and g.logical_size((w,))<=g.SCRATCH_MAX,'actual gate/source full scratch cap')
        arm_expiry=live.require_live('arm')
        g.need(arm_expiry['observed_utc_epoch_ns']>=previous_utc,'actual UTC nondecreasing before arm')
        t=time.monotonic();remaining=end-t;g.need(remaining>0,'full ABBA deadline')
        cmd=[sys.executable,'-B','/bench-code/arm_runner.py','--workspace',str(w),'--index',str(i),'--plan-sha256',plan_sha,'--approval-sha256',approval_sha,'--prework-observed-sha256',observed_sha,'--provider-sha256',provider_sha]
        env={k:os.environ[k] for k in ('PATH','LANG','LC_ALL','TZ','GITHUB_ACTIONS','GITHUB_RUN_ID','GITHUB_RUN_ATTEMPT','GITHUB_SHA','GITHUB_JOB') if k in os.environ};child=subprocess.run(cmd,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=min(g.DEADLINE,remaining),check=False);elapsed=time.monotonic()-t
        finish_expiry=live.require_live('finish')
        g.need(child.returncode==0 and not child.stderr and 0<len(child.stdout)<=g.MIB and 0<elapsed<g.DEADLINE and time.monotonic()<end,'actual normal bounded independent controller return')
        attempt_raw=c.sealed_read(proof/f'arm-{i}-attempt.json',4096)
        launch_raw=c.sealed_read(proof/f'arm-{i}-launch.json',4096)
        child_finish_raw=c.sealed_read(proof/f'arm-{i}-finish.json',4096)
        inner,launch_expiry,child_finish_expiry=c.validate_child_expiry_files(i,mode,approval['ci'],approval_sha,provider_sha,observed_sha,child.stdout,attempt_raw,launch_raw,child_finish_raw)
        previous_utc=c.validate_arm_expiry_chain([arm_expiry,inner,launch_expiry,child_finish_expiry,finish_expiry],previous_utc)
        ret=g.unique_json(child.stdout);g.need(child.stdout==g.canon(ret)+b'\n','exact canonical actual return')
        c.guard_evidence(w/f'prb-arm-{i}')
        c.write_sealed(proof/f'arm-{i}-normal-return.json',child.stdout,g.MIB)
        d,res,terminal,marker=oracle.verify_arm(spec,ret,w/f'prb-arm-{i}',elapsed)
        validated_expiry=live.require_live('finish')
        g.need(validated_expiry['observed_utc_epoch_ns']>=previous_utc,'actual post-arm validation strictly before expiry')
        previous_utc=validated_expiry['observed_utc_epoch_ns']
        event=observed_event(i,mode,approval,approval_sha,provider_sha,observed_sha,child.stdout,d,res,terminal,marker,elapsed,arm_expiry,inner,finish_expiry,launch_expiry,child_finish_expiry,validated_expiry,attempt_raw,launch_raw,child_finish_raw)
        raw=g.canon(event)+b'\n';path=proof/f'arm-{i}-observed.json';c.write_sealed(path,raw,g.MIB);g.need(g.logical_size((w,))<=g.SCRATCH_MAX,'exact observed receipt, persisted arm and full scratch')
        arms.append(event)
    validate_group_arms(arms,seq)
    classes,decision_result=summarize(arms,selected)
    result_expiry=live.require_live('finish')
    g.need(result_expiry['observed_utc_epoch_ns']>=previous_utc,'actual final UTC after last arm')
    result={'kind':'prb-resident-kernel-exit-guarded-group-v1','final_event':'GROUP_GUARD_PASS','scope':c.SCOPE,'selection':selected,'arms':arms,'classes':classes,'performance_decision':decision_result,'expiry_chain':approval['expiry_chain'],'expiry_chain_sha256':approval['expiry_chain_sha256'],'expiry_file_sha256':approval['expiry_file_sha256'],'expiry_batch_admission':batch_expiry,'expiry_finish':result_expiry,'plan_sha256':plan_sha,'approval_sha256':approval_sha,'provider_sha256':provider_sha,'prework_observed_sha256':observed_sha,'ci':approval['ci']}
    g.need(live.require_live('finish')['observed_utc_epoch_ns']>=result_expiry['observed_utc_epoch_ns'],'strict actual current UTC before immutable final result')
    raw=g.canon(result)+b'\n';p=proof/'result.json';c.write_sealed(p,raw,g.MIB);g.need(time.monotonic()<end,'exact complete bounded summary')
    sys.stdout.buffer.write(raw);sys.stdout.buffer.flush()
def main():
    p=argparse.ArgumentParser();p.add_argument('--workspace',required=True);p.add_argument('--plan-sha256',required=True);p.add_argument('--prework-observed-sha256',required=True);p.add_argument('--provider-sha256',required=True);a=p.parse_args();execute(a.workspace,a.plan_sha256,a.prework_observed_sha256,a.provider_sha256)
if __name__=='__main__':main()
