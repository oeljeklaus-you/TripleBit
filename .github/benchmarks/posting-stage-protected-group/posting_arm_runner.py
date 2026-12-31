"""Fresh isolated controller for one exact reviewed UMPC resident arm."""
import argparse,sys
import recovery_guard as g
import posting_trace_prework_guard as h
import posting_admission as c
import posting_adapter as a
import live_expiry as live
def execute(workspace,index,plan_sha,approval_sha,observed_sha,provider_sha):
    from posting_provider import require_frozen_authority
    require_frozen_authority()
    w,proof=c.root_paths(workspace);seq=c.sequence(w);g.need(type(index) is int and 0<=index<len(seq),'exact group arm index')
    mode=seq[index];spec=a.Adapter(mode,w,plan_sha,approval_sha,observed_sha,provider_sha,index)
    g.need(spec.verify_runtime_approval() is True and spec.verify_ordinary_ci() is True,'actual scoped admission')
    expected={'approval.json','batch-attempt.json'}|{f'arm-{j}-{s}.json' for j in range(index) for s in ('attempt','launch','finish','normal-return','observed')}
    g.need({p.name for p in proof.iterdir()}==expected,'fresh sequential attempt inventory')
    ci=c.benign.ci_context()
    for j in range(index):
        v=g.unique_json(c.sealed_read(proof/f'arm-{j}-observed.json',g.MIB))
        g.need(v['kind']=='s0-arm-observed-v1' and v['index']==j and v['mode']==seq[j] and v['approval_sha256']==approval_sha and v['provider_sha256']==provider_sha and v['prework_observed_sha256']==observed_sha and v['actual_normal_return'] is True and v['ci']==ci,'all prior arms actual successful exact receipt')
    arm_expiry=live.require_live('arm')
    p=proof/f'arm-{index}-attempt.json';raw=g.canon({'kind':'s0-arm-attempt-v1','index':index,'mode':mode,'approval_sha256':approval_sha,'provider_sha256':provider_sha,'prework_observed_sha256':observed_sha,'ci':ci,'expiry_admission':arm_expiry})+b'\n'
    c.write_sealed(p,raw,4096)
    attempt_sha=g.sha(raw)
    launch_expiry=live.require_live('arm')
    g.need(arm_expiry['observed_utc_epoch_ns']<=launch_expiry['observed_utc_epoch_ns'],'actual UTC before child guard launch')
    lp=proof/f'arm-{index}-launch.json'
    launch_raw=g.canon({'kind':'s0-arm-launch-expiry-v1','index':index,'mode':mode,'attempt_sha256':attempt_sha,'ci':ci,'expiry_launch':launch_expiry})+b'\n'
    c.write_sealed(lp,launch_raw,4096)
    live.require_live('arm')
    result=h.run_prework_arm(w,w/f's0-arm-{index}',spec,w/'s0-exclusive.lock')
    finish_expiry=live.require_live('finish')
    g.need(result['final_event']=='PASS' and launch_expiry['observed_utc_epoch_ns']<=finish_expiry['observed_utc_epoch_ns'],'actual bounded guard PASS strictly before earliest expiry')
    c.guard_evidence(w/f's0-arm-{index}',seal=True)
    returned=g.canon(result)+b'\n'
    fp=proof/f'arm-{index}-finish.json'
    finish_raw=g.canon({'kind':'s0-arm-finish-expiry-v1','index':index,'mode':mode,'attempt_sha256':attempt_sha,'launch_sha256':g.sha(launch_raw),'returned_stdout_sha256':g.sha(returned),'ci':ci,'expiry_finish':finish_expiry})+b'\n'
    c.write_sealed(fp,finish_raw,4096)
    sys.stdout.buffer.write(returned);sys.stdout.buffer.flush()
def main():
    p=argparse.ArgumentParser();p.add_argument('--workspace',required=True);p.add_argument('--index',required=True,type=int,choices=range(4));p.add_argument('--plan-sha256',required=True);p.add_argument('--approval-sha256',required=True);p.add_argument('--prework-observed-sha256',required=True);p.add_argument('--provider-sha256',required=True);a=p.parse_args();execute(a.workspace,a.index,a.plan_sha256,a.approval_sha256,a.prework_observed_sha256,a.provider_sha256)
if __name__=='__main__':main()
