"""One dedicated U-S-diagnostic controller, original admission required."""
import argparse, sys, math
import recovery_guard as g
import finite_admission as c
import finite_adapter as a
import finite_first_error as d
import finite_first_error_admission as da
import finite_first_error_guard as h
import live_expiry as live
def execute(workspace,plan_sha,approval_sha,observed_sha,provider_sha,diag_sha):
    da.verify_plan(workspace,plan_sha,diag_sha)
    w,proof=c.root_paths(workspace);seq=c.sequence(w)
    g.need(seq==['U-S-diagnostic','U-M-diagnostic','U-P-diagnostic'],'retained provider group, only index zero admitted by diagnostic plan')
    index=d.INDEX;mode=d.ROLE;spec=a.Adapter(mode,w,plan_sha,approval_sha,observed_sha,provider_sha)
    g.need(spec.verify_runtime_approval() is True and spec.verify_ordinary_ci() is True,'actual original scoped admission plus diagnostic plan')
    g.need({p.name for p in proof.iterdir()}=={'approval.json','batch-attempt.json'},'fresh exact index zero inventory')
    ci=c.benign.ci_context();binding=da.binding(approval_sha,provider_sha,observed_sha,diag_sha,ci)
    outer=da.outer_path(w)
    g.need(d.owner_directory(outer)==outer and {p.name for p in outer.iterdir()}=={'launch.json'},'single sealed outer launch')
    outer_raw=c.sealed_read(outer/'launch.json',d.OUTER_LIMIT);v=g.unique_json(outer_raw)
    g.need(outer_raw==g.canon(v)+b'\n' and set(v)=={'kind','stage','binding','payload'} and v['kind']=='finite-first-error-outer-v1' and v['stage']=='launch' and v['binding']==binding,'exact parent launch binding')
    p=v['payload'];expected=[sys.executable,'-B','/bench-code/finite_first_error_arm.py','--workspace',str(w),'--plan-sha256',plan_sha,'--approval-sha256',approval_sha,'--prework-observed-sha256',observed_sha,'--provider-sha256',provider_sha,'--diagnostic-plan-sha256',diag_sha]
    g.need(set(p)=={'argv','start_monotonic_s','deadline_s','initial_scratch'} and p['argv']==expected and p['deadline_s']==g.DEADLINE and type(p['start_monotonic_s']) in (int,float) and math.isfinite(p['start_monotonic_s']) and p['start_monotonic_s']>0,'fixed argv, original outer deadline')
    arm_expiry=live.require_live('arm')
    raw=g.canon({'kind':'finite-arm-attempt-v1','index':index,'mode':mode,'approval_sha256':approval_sha,'provider_sha256':provider_sha,'prework_observed_sha256':observed_sha,'ci':ci,'expiry_admission':arm_expiry})+b'\n'
    c.write_sealed(proof/'arm-0-attempt.json',raw,4096);attempt_sha=g.sha(raw)
    launch_expiry=live.require_live('arm')
    g.need(arm_expiry['observed_utc_epoch_ns']<=launch_expiry['observed_utc_epoch_ns'],'actual UTC before child guard launch')
    launch_raw=g.canon({'kind':'finite-arm-launch-expiry-v1','index':index,'mode':mode,'attempt_sha256':attempt_sha,'ci':ci,'expiry_launch':launch_expiry})+b'\n'
    c.write_sealed(proof/'arm-0-launch.json',launch_raw,4096)
    child_binding={**binding,'outer_launch_sha256':g.sha(outer_raw),'child_launch_sha256':g.sha(launch_raw),'child_attempt_sha256':attempt_sha}
    recorder=d.Recorder(proof,w/'finite-arm-0',child_binding,p['start_monotonic_s'],p['initial_scratch'])
    try:
        live.require_live('arm')
        recorder.stage('guard-entry',payload={'launch_sha256':g.sha(launch_raw),'attempt_sha256':attempt_sha})
        result=h.run_prework_arm(w,w/'finite-arm-0',spec,w/'finite-exclusive.lock',recorder)
        finish_expiry=live.require_live('finish')
        g.need(result['final_event']=='PASS' and launch_expiry['observed_utc_epoch_ns']<=finish_expiry['observed_utc_epoch_ns'],'actual bounded guard return strictly before earliest expiry')
        # Old exact native inventory remains strict; only one separately bounded diagnostic directory is permitted.
        from finite_first_error_verify import seal_completed_native
        seal_completed_native(w/'finite-arm-0')
        returned=g.canon(result)+b'\n'
        finish_raw=g.canon({'kind':'finite-arm-finish-expiry-v1','index':index,'mode':mode,'attempt_sha256':attempt_sha,'launch_sha256':g.sha(launch_raw),'returned_stdout_sha256':g.sha(returned),'ci':ci,'expiry_finish':finish_expiry})+b'\n'
        c.write_sealed(proof/'arm-0-finish.json',finish_raw,4096)
        sys.stdout.buffer.write(returned);sys.stdout.buffer.flush()
    except BaseException as e:
        recorder.first_error(e,'guard-call-boundary')
        raise
def main():
    p=argparse.ArgumentParser()
    for n in ('workspace','plan-sha256','approval-sha256','prework-observed-sha256','provider-sha256','diagnostic-plan-sha256'):p.add_argument('--'+n,required=True)
    q=p.parse_args();execute(q.workspace,q.plan_sha256,q.approval_sha256,q.prework_observed_sha256,q.provider_sha256,q.diagnostic_plan_sha256)
if __name__=='__main__':main()
