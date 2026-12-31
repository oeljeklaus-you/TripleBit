"""Single fixed controller launch. Never emits GROUP_GUARD_PASS or performance ratios."""
import argparse, subprocess, sys, time, os
import recovery_guard as g
import finite_admission as c
import finite_adapter as a
import finite_observe as oracle
import finite_first_error as d
import finite_first_error_admission as da
import finite_first_error_verify as verify
import live_expiry as live
def execute(workspace,plan_sha,observed_sha,provider_sha,diag_sha):
    da.verify_plan(workspace,plan_sha,diag_sha)
    batch_expiry=live.require_live('batch')
    w,proof=c.root_paths(workspace);approval=c.expected_approval(w,plan_sha,observed_sha,provider_sha)
    g.need(approval['expiry_chain'][-1]['observed_utc_epoch_ns']<=batch_expiry['observed_utc_epoch_ns'],'actual batch after same-job benign proof')
    seq=approval['sequence'];g.need(seq==['U-S-diagnostic','U-M-diagnostic','U-P-diagnostic'] and approval['selection']['group']=='u-diagnostic','only fixed retained diagnostic group; no M/P launch')
    outer=da.outer_path(w)
    g.need(not proof.exists() and not proof.is_symlink() and not outer.exists() and not outer.is_symlink() and not (w/'finite-exclusive.lock').exists() and all(not (w/f'finite-arm-{i}').exists() and not (w/f'finite-arm-{i}').is_symlink() for i in range(len(seq))),'fresh one diagnostic attempt inventory')
    raw=g.canon(approval)+b'\n';approval_sha=g.sha(raw);proof.mkdir(mode=0o700);c.write_sealed(proof/'approval.json',raw,g.MIB)
    c.write_sealed(proof/'batch-attempt.json',g.canon({'kind':'finite-batch-attempt-v1','approval_sha256':approval_sha,'plan_sha256':plan_sha,'provider_sha256':provider_sha,'prework_observed_sha256':observed_sha,'ci':approval['ci'],'expiry_admission':batch_expiry,'expiry_chain_sha256':approval['expiry_chain_sha256']})+b'\n',4096)
    spec=a.Adapter(d.ROLE,w,plan_sha,approval_sha,observed_sha,provider_sha)
    g.need(spec.verify_ordinary_ci() is True and spec.verify_runtime_approval() is True,'actual gate/source')
    initial_scratch=g.logical_size((w,))
    g.need(initial_scratch<=g.SCRATCH_MAX and initial_scratch+d.CHILD_TOTAL+d.OUTER_TOTAL<=g.SCRATCH_MAX,'full original scratch cap includes bounded evidence reservation')
    arm_expiry=live.require_live('arm')
    g.need(arm_expiry['observed_utc_epoch_ns']>=batch_expiry['observed_utc_epoch_ns'],'actual UTC nondecreasing before diagnostic arm')
    binding=da.binding(approval_sha,provider_sha,observed_sha,diag_sha,approval['ci'])
    cmd=[sys.executable,'-B','/bench-code/finite_first_error_arm.py','--workspace',str(w),'--plan-sha256',plan_sha,'--approval-sha256',approval_sha,'--prework-observed-sha256',observed_sha,'--provider-sha256',provider_sha,'--diagnostic-plan-sha256',diag_sha]
    env={k:os.environ[k] for k in ('PATH','LANG','LC_ALL','TZ','GITHUB_ACTIONS','GITHUB_RUN_ID','GITHUB_RUN_ATTEMPT','GITHUB_SHA','GITHUB_JOB') if k in os.environ}
    # Existing fixed per-arm maximum, including added launch marker time.
    # No new grace, no additional process, no change to subprocess kill/reap.
    t=time.monotonic();end=t+g.DEADLINE
    outer.mkdir(mode=0o700)
    launch_sha=d.outer_record(outer,'launch',binding,{'argv':cmd,'start_monotonic_s':t,'deadline_s':g.DEADLINE,'initial_scratch':initial_scratch})
    dispatch=time.monotonic();remaining=end-dispatch;g.need(remaining>0,'original one-arm deadline')
    requested=min(g.DEADLINE,remaining)
    try:
        child=subprocess.run(cmd,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=requested,check=False)
    except subprocess.TimeoutExpired as exc:
        try:
            payload=d.timeout_payload(exc,requested,t,dispatch,end,cmd)
            d.outer_record(outer,'timeout',binding,{**payload,'launch_sha256':launch_sha})
        except BaseException:pass
        raise
    elapsed=time.monotonic()-t
    finish_expiry=live.require_live('finish')
    g.need(child.returncode==0 and not child.stderr and 0<len(child.stdout)<=g.MIB and 0<elapsed<g.DEADLINE and time.monotonic()<end,'actual normal bounded independent controller return')
    attempt_raw=c.sealed_read(proof/'arm-0-attempt.json',4096);launch_raw=c.sealed_read(proof/'arm-0-launch.json',4096);finish_raw=c.sealed_read(proof/'arm-0-finish.json',4096)
    inner,launch_expiry,child_finish_expiry=c.validate_child_expiry_files(0,d.ROLE,approval['ci'],approval_sha,provider_sha,observed_sha,child.stdout,attempt_raw,launch_raw,finish_raw)
    c.validate_arm_expiry_chain([arm_expiry,inner,launch_expiry,child_finish_expiry,finish_expiry],batch_expiry['observed_utc_epoch_ns'])
    ret=g.unique_json(child.stdout);g.need(child.stdout==g.canon(ret)+b'\n','actual canonical normal return')
    verify.seal_completed_native(w/'finite-arm-0')
    c.write_sealed(proof/'arm-0-normal-return.json',child.stdout,g.MIB)
    result,receipt,terminal,marker=oracle.verify_arm(spec,ret,w/'finite-arm-0',elapsed)
    verified=verify.verify_child_records(proof,w/'finite-arm-0',{**binding,'outer_launch_sha256':launch_sha,'child_launch_sha256':g.sha(launch_raw),'child_attempt_sha256':g.sha(attempt_raw)},t,require_complete=True)
    g.need(verified['first_error'] is None and result['positive_prework']==ret['positive_prework'] and verified['grant']['payload']['event']['positive_prework_sha256']==g.sha(g.canon(result['positive_prework'])) and verified['stop']['payload']['event']=={k:result['ptrace_exit_stop'][k] for k in ('wait_pid','wait_status','wait_elapsed_s')},'actual diagnostics match independently verified full native witness')
    finish=live.require_live('finish')
    g.need(finish['observed_utc_epoch_ns']>=finish_expiry['observed_utc_epoch_ns'] and time.monotonic()<end and g.logical_size((w,))<=g.SCRATCH_MAX,'unchanged final deadline, resource and expiry')
    # Diagnostic only, never qualification even if the arm happened to complete.
    sys.stdout.buffer.write(g.canon({'kind':'finite-first-error-observed-v1','classification':'DIAGNOSTIC_COMPLETE_ARM_ONLY','qualification':False,'performance_claim':False,'prior_protected_hold':True,'terminal_sha256':terminal,'completion_candidate_sha256':marker,'returned_stdout_sha256':g.sha(child.stdout),'proof_sha256':verified['last_sha256'],'ci':approval['ci'],'role':d.ROLE})+b'\n')
    sys.stdout.buffer.flush()
def main():
    p=argparse.ArgumentParser()
    for n in ('workspace','plan-sha256','prework-observed-sha256','provider-sha256','diagnostic-plan-sha256'):p.add_argument('--'+n,required=True)
    q=p.parse_args();execute(q.workspace,q.plan_sha256,q.prework_observed_sha256,q.provider_sha256,q.diagnostic_plan_sha256)
if __name__=='__main__':main()
