"""One exact PFR arm with consumed one-attempt marker and actual current proof."""
import argparse,sys
import recovery_guard as g
import prework_guard as h
import pfr_admission as c
import pfr_adapter as a
import pfr_group as groups
def execute(workspace,index,plan_sha,approval_sha,observed):
    w,proof=c.root_paths(workspace);g.need(type(index) is int and 0<=index<4,'fixed exact ABBA index')
    mode=c.SEQUENCE[index];spec=a.Adapter(mode,w,plan_sha,approval_sha,observed)
    g.need(spec.prework_protocol==h.PREWORK_PROTOCOL and spec.verify_runtime_approval() is True and spec.verify_ordinary_ci() is True,'actual same-job harmless gate, exact qualified source')
    expected={'approval.json','batch-attempt.json'}|{f'arm-{j}-{s}.json' for j in range(index) for s in ('attempt','observed')}
    g.need({p.name for p in proof.iterdir()}==expected,'fresh exact sequential inventory')
    ci=c.benign.ci_context();group=groups.group_from_ci(ci);g.need(spec.group==group,'exact bound group')
    for j in range(index):
        old=g.unique_json(g.read_regular(proof/f'arm-{j}-observed.json',g.MIB))
        g.need(old['kind']=='pfr-prework-arm-observed-v1' and old['group']==group and old['index']==j and old['mode']==c.SEQUENCE[j] and old['approval_sha256']==approval_sha and old['prework_observed_sha256']==observed and old['actual_normal_return'] is True and old['ci']==ci and old['result']['verified'] is True and old['result']['group']==group and old['result']['validated']==groups.CALLS[group],'actual prior exact sequential accepted arms')
    marker=proof/f'arm-{index}-attempt.json'
    raw=g.canon({'kind':'pfr-prework-arm-attempt-v1','group':group,'index':index,'mode':mode,'approval_sha256':approval_sha,'prework_observed_sha256':observed,'ci':ci})+b'\n'
    g.write_new(marker,raw);g.need(g.read_regular(marker,4096)==raw,'exact consumed once arm')
    result=h.run_prework_arm(w,w/f'pfr-arm-{index}',spec,w/'pfr-exclusive.lock')
    g.need(result['final_event']=='PASS','actual guarded positive native completion')
    sys.stdout.buffer.write(g.canon(result)+b'\n');sys.stdout.buffer.flush()
def main():
    p=argparse.ArgumentParser();p.add_argument('--workspace',required=True);p.add_argument('--index',type=int,choices=range(4),required=True);p.add_argument('--plan-sha256',required=True);p.add_argument('--approval-sha256',required=True);p.add_argument('--prework-observed-sha256',required=True);x=p.parse_args()
    execute(x.workspace,x.index,x.plan_sha256,x.approval_sha256,x.prework_observed_sha256)
if __name__=='__main__':main()
