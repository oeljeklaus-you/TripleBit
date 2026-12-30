"""Fresh isolated controller for one exact reviewed DPC arm."""
import argparse,sys
import recovery_guard as g
import dpc_trace_prework_guard as h
import dpc_resident_admission as c
import dpc_resident_adapter as a
import live_expiry as live
def execute(workspace,index,plan_sha,approval_sha,observed_sha,provider_sha):
    w,proof=c.root_paths(workspace);g.need(type(index) is int and 0<=index<4,'exact arm index')
    mode=c.SEQUENCE[index];spec=a.Adapter(mode,w,plan_sha,approval_sha,observed_sha,provider_sha,index)
    g.need(spec.verify_runtime_approval() is True and spec.verify_ordinary_ci() is True,'actual scoped admission')
    expected={'approval.json','batch-attempt.json'}|{f'arm-{j}-{s}.json' for j in range(index) for s in ('attempt','start','finish','observed')}
    g.need({p.name for p in proof.iterdir()}==expected,'fresh sequential attempt inventory')
    ci=c.benign.ci_context()
    for j in range(index):
        v=g.unique_json(g.read_regular(proof/f'arm-{j}-observed.json',g.MIB))
        g.need(v['kind']=='resident-arm-observed-v1' and v['index']==j and v['mode']==c.SEQUENCE[j] and v['approval_sha256']==approval_sha and v['provider_sha256']==provider_sha and v['prework_observed_sha256']==observed_sha and v['actual_normal_return'] is True and v['ci']==ci and v['receipt']['bundle']==spec.bundle and v['receipt']['mode']==c.SEQUENCE[j] and v['receipt']['verified'] is True,'all prior arms actual successful exact receipt')
    arm_expiry=live.require_live('arm')
    p=proof/f'arm-{index}-attempt.json';raw=g.canon({'kind':'resident-arm-attempt-v1','index':index,'mode':mode,'approval_sha256':approval_sha,'provider_sha256':provider_sha,'prework_observed_sha256':observed_sha,'ci':ci,'expiry_admission':arm_expiry})+b'\n'
    g.write_new(p,raw);p.chmod(0o400);g.need(g.read_regular(p,4096)==raw,'exact one consumed attempt')
    start_expiry=live.require_live('arm');g.need(start_expiry['observed_utc_epoch_ns']>=arm_expiry['observed_utc_epoch_ns'],'actual inner start nondecreasing')
    start_path=proof/f'arm-{index}-start.json';g.write_new(start_path,g.canon(start_expiry)+b'\n');start_path.chmod(0o400)
    result=h.run_prework_arm(w,w/f'resident-arm-{index}',spec,w/'resident-exclusive.lock')
    finish_expiry=live.require_live('finish');g.need(finish_expiry['observed_utc_epoch_ns']>=start_expiry['observed_utc_epoch_ns'],'actual inner finish nondecreasing')
    finish_path=proof/f'arm-{index}-finish.json';g.write_new(finish_path,g.canon(finish_expiry)+b'\n');finish_path.chmod(0o400)
    g.need(result['final_event']=='PASS','actual bounded guard PASS')
    sys.stdout.buffer.write(g.canon(result)+b'\n');sys.stdout.buffer.flush()
def main():
    p=argparse.ArgumentParser();p.add_argument('--workspace',required=True);p.add_argument('--index',required=True,type=int,choices=range(4));p.add_argument('--plan-sha256',required=True);p.add_argument('--approval-sha256',required=True);p.add_argument('--prework-observed-sha256',required=True);p.add_argument('--provider-sha256',required=True);a=p.parse_args();execute(a.workspace,a.index,a.plan_sha256,a.approval_sha256,a.prework_observed_sha256,a.provider_sha256)
if __name__=='__main__':main()
