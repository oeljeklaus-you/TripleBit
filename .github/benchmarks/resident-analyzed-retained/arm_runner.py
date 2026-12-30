"""Fresh isolated controller for one exact reviewed REE arm."""
import argparse,sys
import live_expiry as live
import recovery_guard as g
import combo_trace_prework_guard as h
import combo_resident_admission as c
import combo_resident_adapter as a
def execute(workspace,index,plan_sha,approval_sha,observed_sha,provider_sha):
    w,proof=c.root_paths(workspace);g.need(type(index) is int and 0<=index<4,'exact arm index')
    mode=c.SEQUENCE[index];spec=a.Adapter(mode,w,plan_sha,approval_sha,observed_sha,provider_sha,index)
    g.need(spec.verify_runtime_approval() is True and spec.verify_ordinary_ci() is True,'actual scoped admission')
    expected={'approval.json','batch-attempt.json'}|{f'arm-{j}-{s}.json' for j in range(index) for s in ('attempt','launch','finish','observed')}
    g.need({p.name for p in proof.iterdir()}==expected,'fresh sequential attempt inventory')
    ci=c.benign.ci_context()
    for j in range(index):
        v=g.unique_json(g.read_regular(proof/f'arm-{j}-observed.json',g.MIB))
        g.need(v['kind']=='resident-arm-observed-v1' and v['index']==j and v['mode']==c.SEQUENCE[j] and v['approval_sha256']==approval_sha and v['provider_sha256']==provider_sha and v['prework_observed_sha256']==observed_sha and v['actual_normal_return'] is True and v['ci']==ci and v['receipt']['bundle']==spec.bundle and v['receipt']['mode']==c.SEQUENCE[j] and v['receipt']['verified'] is True,'all prior arms actual successful exact receipt')
    arm_expiry=live.require_live('arm')
    p=proof/f'arm-{index}-attempt.json';raw=g.canon({'kind':'resident-arm-attempt-v1','index':index,'mode':mode,'approval_sha256':approval_sha,'provider_sha256':provider_sha,'prework_observed_sha256':observed_sha,'ci':ci,'expiry_admission':arm_expiry})+b'\n'
    g.write_new(p,raw);g.need(g.read_regular(p,4096)==raw,'exact one consumed attempt')
    attempt_sha=g.sha(raw)
    launch_expiry=live.require_live('arm')
    g.need(arm_expiry['observed_utc_epoch_ns']<=launch_expiry['observed_utc_epoch_ns'],'actual UTC before child guard launch')
    lp=proof/f'arm-{index}-launch.json'
    launch_raw=g.canon({'kind':'resident-arm-launch-expiry-v1','index':index,'mode':mode,'attempt_sha256':attempt_sha,'ci':ci,'expiry_launch':launch_expiry})+b'\n'
    g.write_new(lp,launch_raw);g.need(g.read_regular(lp,4096,g.sha(launch_raw))==launch_raw,'exact pre-guard immutable child launch expiry')
    live.require_live('arm')
    result=h.run_prework_arm(w,w/f'resident-arm-{index}',spec,w/'resident-exclusive.lock')
    finish_expiry=live.require_live('finish')
    g.need(result['final_event']=='PASS' and launch_expiry['observed_utc_epoch_ns']<=finish_expiry['observed_utc_epoch_ns'],'actual bounded guard PASS strictly before earliest expiry')
    returned=g.canon(result)+b'\n'
    fp=proof/f'arm-{index}-finish.json'
    finish_raw=g.canon({'kind':'resident-arm-finish-expiry-v1','index':index,'mode':mode,'attempt_sha256':attempt_sha,'launch_sha256':g.sha(launch_raw),'returned_stdout_sha256':g.sha(returned),'ci':ci,'expiry_finish':finish_expiry})+b'\n'
    g.write_new(fp,finish_raw);g.need(g.read_regular(fp,4096,g.sha(finish_raw))==finish_raw,'exact actual normal child finish expiry')
    sys.stdout.buffer.write(returned);sys.stdout.buffer.flush()
def main():
    p=argparse.ArgumentParser();p.add_argument('--workspace',required=True);p.add_argument('--index',required=True,type=int,choices=range(4));p.add_argument('--plan-sha256',required=True);p.add_argument('--approval-sha256',required=True);p.add_argument('--prework-observed-sha256',required=True);p.add_argument('--provider-sha256',required=True);a=p.parse_args();execute(a.workspace,a.index,a.plan_sha256,a.approval_sha256,a.prework_observed_sha256,a.provider_sha256)
if __name__=='__main__':main()
