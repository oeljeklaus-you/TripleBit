"""Fixed physical-composite resident ABBA, independently observe each fresh bounded controller."""
import argparse,subprocess,sys,time,os
import wri_resident_provider as provider
import recovery_guard as g
import wri_resident_admission as c
import wri_resident_adapter as a
import wri_resident_observe as oracle
import wri_resident_receipts as receipt
import live_expiry as live
def execute(workspace,plan_sha,observed_sha,provider_sha):
    w,proof=c.root_paths(workspace);approval=c.expected_approval(w,plan_sha,observed_sha,provider_sha)
    batch_expiry=live.require_live('batch')
    g.need(approval['expiry_chain'][-1]['observed_utc_epoch_ns']<=batch_expiry['observed_utc_epoch_ns'],'actual batch after same-job benign proof')
    g.need(not proof.exists() and not proof.is_symlink() and not (w/'resident-exclusive.lock').exists() and all(not (w/f'resident-arm-{i}').exists() for i in range(4)),'fresh one-attempt exact ABBA inventory')
    raw=g.canon(approval)+b'\n';approval_sha=g.sha(raw);proof.mkdir(mode=0o700);g.write_new(proof/'approval.json',raw);g.need(g.read_regular(proof/'approval.json',g.MIB,approval_sha)==raw,'exact reviewed envelope')
    g.write_new(proof/'batch-attempt.json',g.canon({'kind':'resident-batch-attempt-v1','approval_sha256':approval_sha,'plan_sha256':plan_sha,'provider_sha256':provider_sha,'prework_observed_sha256':observed_sha,'ci':approval['ci'],'expiry_admission':batch_expiry,'expiry_chain_sha256':approval['expiry_chain_sha256']})+b'\n')
    p=c.plan(w,plan_sha);bundle=approval['bundle'];provider.validate_pair(w,p,bundle,materialize=True)
    arms=[];end=time.monotonic()+4*g.DEADLINE;previous_utc=batch_expiry['observed_utc_epoch_ns']
    for i,mode in enumerate(c.SEQUENCE):
        spec=a.Adapter(mode,w,plan_sha,approval_sha,observed_sha,provider_sha,i)
        g.need(spec.verify_ordinary_ci() is True and spec.verify_runtime_approval() is True and g.logical_size((w,))<=g.SCRATCH_MAX,'actual gate/source full scratch cap')
        arm_expiry=live.require_live('arm')
        g.need(arm_expiry['observed_utc_epoch_ns']>=previous_utc,'actual UTC nondecreasing before arm')
        t=time.monotonic();remaining=end-t;g.need(remaining>0,'full ABBA deadline')
        cmd=[sys.executable,'-B','/bench-code/arm_runner.py','--workspace',str(w),'--index',str(i),'--plan-sha256',plan_sha,'--approval-sha256',approval_sha,'--prework-observed-sha256',observed_sha,'--provider-sha256',provider_sha]
        env={k:os.environ[k] for k in ('PATH','LANG','LC_ALL','TZ','GITHUB_ACTIONS','GITHUB_RUN_ID','GITHUB_RUN_ATTEMPT','GITHUB_SHA','GITHUB_JOB') if k in os.environ};child=subprocess.run(cmd,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=min(g.DEADLINE,remaining),check=False);elapsed=time.monotonic()-t
        finish_expiry=live.require_live('finish')
        g.need(child.returncode==0 and not child.stderr and 0<len(child.stdout)<=g.MIB and 0<elapsed<g.DEADLINE and time.monotonic()<end,'actual normal bounded independent controller return')
        attempt_raw=g.read_regular(proof/f'arm-{i}-attempt.json',4096)
        launch_raw=g.read_regular(proof/f'arm-{i}-launch.json',4096)
        child_finish_raw=g.read_regular(proof/f'arm-{i}-finish.json',4096)
        inner,launch_expiry,child_finish_expiry=c.validate_child_expiry_files(i,mode,approval['ci'],approval_sha,provider_sha,observed_sha,child.stdout,attempt_raw,launch_raw,child_finish_raw)
        previous_utc=c.validate_arm_expiry_chain([arm_expiry,inner,launch_expiry,child_finish_expiry,finish_expiry],previous_utc)
        ret=g.unique_json(child.stdout);g.need(child.stdout==g.canon(ret)+b'\n','exact canonical actual return')
        d,res,terminal,marker=oracle.verify_arm(spec,ret,w/f'resident-arm-{i}',elapsed)
        g.need(c.validate_runtime_approval(w,plan_sha,approval_sha,observed_sha,provider_sha) is True,'actual same-job admission after each arm')
        validated_expiry=live.require_live('finish')
        g.need(validated_expiry['observed_utc_epoch_ns']>=previous_utc,'actual post-arm validation strictly before expiry')
        previous_utc=validated_expiry['observed_utc_epoch_ns']
        event={'kind':'resident-arm-observed-v1','index':i,'mode':mode,'guard_pass':True,'approval_sha256':approval_sha,'provider_sha256':provider_sha,'prework_observed_sha256':observed_sha,'actual_normal_return':True,'ci':approval['ci'],'terminal_sha256':terminal,'completion_candidate_sha256':marker,'returned_stdout_sha256':g.sha(child.stdout),'classes':res['classes'],'receipt':res,'raw_stdout_sha256':res['stdout_sha256'],'peak_aggregate_rss':d['peak_aggregate_rss'],'controller_elapsed_s':elapsed,'guard_elapsed_s':d['elapsed_s'],'exit_readiness_revision':d['exit_readiness_revision'],'exit_race':d['exit_race'],'fd_exit_revision':d['fd_exit_revision'],'fd_exit_race':d['fd_exit_race'],'ptrace_revision':d['ptrace_revision'],'ptrace_evidence_sha256':g.sha(g.canon([d[k] for k in ('ptrace_attach','ptrace_exit_stop','ptrace_continue','ptrace_actions')])),'ptrace_actions':d['ptrace_actions'],'prework_evidence_sha256':g.sha(g.canon(d['positive_prework'])),'expiry_admission':arm_expiry,'expiry_inner_admission':inner,'expiry_finish':finish_expiry,'expiry_child_launch':launch_expiry,'expiry_child_finish':child_finish_expiry,'expiry_validated':validated_expiry,'expiry_child_attempt_sha256':g.sha(attempt_raw),'expiry_child_launch_sha256':g.sha(launch_raw),'expiry_child_finish_sha256':g.sha(child_finish_raw),'native_resource_evidence':{k:d[k] for k in ('quiet_cpu_samples','scratch_peak','workspace_free_min','tmp_free_min')}}
        raw=g.canon(event)+b'\n';path=proof/f'arm-{i}-observed.json';g.write_new(path,raw);g.need(g.read_regular(path,g.MIB)==raw and g.logical_size((w,))<=g.SCRATCH_MAX,'exact observed receipt, persisted arm and full scratch')
        arms.append(event)
    g.need(len({x['terminal_sha256'] for x in arms})==4 and all(0<x['guard_elapsed_s']<=x['controller_elapsed_s']<g.DEADLINE and 0<sum(r['total_api_ns'] for r in x['classes'])<=sum(r['direct_wall_ns'] for r in x['classes'])<=x['receipt']['total_wall_ns']<=int(x['guard_elapsed_s']*1e9) for x in arms),'actual serial API and direct class wall within guarded elapsed')
    # Reparse verified native bytes after all four actual normal returns; keep raw
    # ordinal samples out of the small terminal JSON and never pool/trim.
    parsed=[]
    for i,x in enumerate(arms):
        raw=oracle.read_native(w/f'resident-arm-{i}'/'native.stdout',g.OUTPUT_MAX)
        g.need(g.sha(raw)==x['raw_stdout_sha256'],'exact independently observed raw arm')
        parsed.append(receipt.parse(raw,bundle%5,x['mode']))
    results=receipt.compare(parsed)
    rss=[x['peak_aggregate_rss'] for x in arms]
    rss_review=any(rss[on]*100>rss[off]*105 for off,on in ((0,1),(3,2)))
    adequate=all(r['adequate'] for r in results)
    status='PASS_REVIEW_ONLY' if all(r['pass_gate'] for r in results) and not rss_review else ('HOLD_INADEQUATE' if not adequate else ('HOLD_RSS_REVIEW' if rss_review else 'HOLD_PERFORMANCE'))
    decision={'classes':results,'rss_review':rss_review,'aggregate_rss_bytes':rss,'status':status,'no_automatic_merge':True}
    c.plan(w,plan_sha)
    g.need(c.validate_runtime_approval(w,plan_sha,approval_sha,observed_sha,provider_sha) is True,'exact live final admission')
    result_expiry=live.require_live('finish')
    g.need(result_expiry['observed_utc_epoch_ns']>=previous_utc,'actual final UTC after last arm')
    result={'kind':'wri-resident-kernel-exit-guarded-abba-v1','final_event':'ABBA_PASS','scope':c.SCOPE,'bundle':bundle,'arms':arms,'performance_decision':decision,'expiry_chain':approval['expiry_chain'],'expiry_chain_sha256':approval['expiry_chain_sha256'],'expiry_file_sha256':approval['expiry_file_sha256'],'expiry_batch_admission':batch_expiry,'expiry_finish':result_expiry,'class_wall_proof':'actual direct serial per-class wall measured outside API intervals; API sum and class wall each >=100ms required','plan_sha256':plan_sha,'approval_sha256':approval_sha,'provider_sha256':provider_sha,'prework_observed_sha256':observed_sha,'ci':approval['ci']}
    g.need(live.require_live('finish')['observed_utc_epoch_ns']>=result_expiry['observed_utc_epoch_ns'],'strict actual current UTC before immutable final result')
    raw=g.canon(result)+b'\n';p=proof/'result.json';g.write_new(p,raw);g.need(g.read_regular(p,g.MIB)==raw and time.monotonic()<end,'exact complete bounded summary')
    sys.stdout.buffer.write(raw);sys.stdout.buffer.flush()
def main():
    p=argparse.ArgumentParser();p.add_argument('--workspace',required=True);p.add_argument('--plan-sha256',required=True);p.add_argument('--prework-observed-sha256',required=True);p.add_argument('--provider-sha256',required=True);a=p.parse_args();execute(a.workspace,a.plan_sha256,a.prework_observed_sha256,a.provider_sha256)
if __name__=='__main__':main()
