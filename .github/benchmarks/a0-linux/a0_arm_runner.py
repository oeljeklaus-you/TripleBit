"""Fixed first-attempt sequential A0 arm runner; no arbitrary executable."""
from __future__ import annotations
import argparse,sys
import recovery_guard as g
import a0_admission as c
import a0_input as a
import pipe_guard as pg

def execute(workspace,cell,index,plan_sha,approval_sha,observed_sha):
    work,proof=c.paths(workspace,cell)
    g.need(type(index) is int and 0<=index<4,'fixed ABBA index')
    spec=c.Adapter(workspace,cell,index,plan_sha,approval_sha,observed_sha)
    g.need(spec.verify_runtime_approval() is True,'actual exact admitted batch')
    expected={'approval.json','batch-attempt.json'}|{f'arm-{j}-{s}.json' for j in range(index) for s in ('attempt','observed')}
    g.need({p.name for p in proof.iterdir()}==expected,'fresh exact sequential arm inventory')
    for j in range(index):
        v=g.unique_json(g.read_regular(proof/f'arm-{j}-observed.json',g.MIB))
        g.need(v['kind']=='a0-ci-arm-observed-v1' and v['cell']==cell and v['index']==j and v['mode']==c.SEQUENCE[j] and
               v['approval_sha256']==approval_sha and v['input_probe_observed_sha256']==observed_sha and v['actual_normal_return'] is True and v['ci']==c.common.ci_context(),'all previous arms actual positive bounded sequential returns')
    attempt=g.canon({'kind':'a0-ci-arm-attempt-v1','cell':cell,'index':index,'mode':spec.mode,'approval_sha256':approval_sha,'input_probe_observed_sha256':observed_sha,'ci':c.common.ci_context()})+b'\n'
    path=proof/f'arm-{index}-attempt.json';g.write_new(path,attempt);g.need(g.read_regular(path,4096)==attempt,'one attempt only')
    out=work/f'a0-{cell}-arm-{index}'
    ret=pg.run_pipe_arm(work,out,spec,work/f'a0-{cell}-exclusive.lock')
    g.need(ret['final_event']=='PASS','guarded native arm normal complete positive return')
    sys.stdout.buffer.write(g.canon(ret)+b'\n');sys.stdout.buffer.flush()
def main():
    p=argparse.ArgumentParser();p.add_argument('--workspace',required=True);p.add_argument('--cell',choices=sorted(a.SCHEDULE_PINS),required=True);p.add_argument('--index',type=int,choices=range(4),required=True);p.add_argument('--plan-sha256',required=True);p.add_argument('--approval-sha256',required=True);p.add_argument('--input-probe-observed-sha256',required=True);x=p.parse_args()
    execute(x.workspace,x.cell,x.index,x.plan_sha256,x.approval_sha256,x.input_probe_observed_sha256)
if __name__=='__main__':main()
