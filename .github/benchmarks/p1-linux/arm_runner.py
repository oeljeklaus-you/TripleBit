"""Single isolated matched arm; no arbitrary command, path or mode."""
from __future__ import annotations
import argparse, importlib, pathlib, sys
import recovery_guard as g
import ci_admission as c
def execute(workspace,lane,index,plan_sha,approval_sha,observed_sha):
    work,proof=c.root_paths(workspace,lane)
    g.need(type(index) is int and 0<=index<4,'fixed ABBA index')
    mode=c.SEQUENCE[index]
    a=importlib.import_module(lane+'_adapter')
    spec=a.Adapter(mode,work,plan_sha,approval_sha,observed_sha)
    g.need(spec.verify_runtime_approval() is True,'actual admitted batch')
    marker=proof/(f'arm-{index}-attempt.json')
    prev={p.name for p in proof.iterdir()}
    expected={'approval.json','batch-attempt.json'}|{f'arm-{j}-{s}.json' for j in range(index) for s in ('attempt','observed')}
    g.need(prev==expected,'fresh exact sequential arm inventory')
    for j in range(index):
        old=g.unique_json(g.read_regular(proof/f'arm-{j}-observed.json',g.MIB))
        g.need(old['kind']=='paired-ci-arm-observed-v1' and old['lane']==lane and old['index']==j and old['mode']==c.SEQUENCE[j] and old['approval_sha256']==approval_sha and old['actual_normal_return'] is True and old['ci']==c.benign.ci_context(),'all previous arms actual positive bounded sequential returns')
    attempt=g.canon({'kind':'paired-ci-arm-attempt-v1','lane':lane,'index':index,'mode':mode,'approval_sha256':approval_sha,'probe_observed_sha256':observed_sha,'ci':c.benign.ci_context()})+b'\n'
    g.write_new(marker,attempt);g.need(g.read_regular(marker,4096)==attempt,'one attempt only')
    out=work/f'{lane}-arm-{index}'
    ret=g.run_arm(work,out,spec,work/f'{lane}-exclusive.lock')
    g.need(ret['final_event']=='PASS','guarded arm normal positive completion')
    sys.stdout.buffer.write(g.canon(ret)+b'\n');sys.stdout.buffer.flush()
def main():
    p=argparse.ArgumentParser();p.add_argument('--workspace',required=True);p.add_argument('--lane',choices=sorted(c.PAIR),required=True);p.add_argument('--index',type=int,choices=range(4),required=True);p.add_argument('--plan-sha256',required=True);p.add_argument('--approval-sha256',required=True);p.add_argument('--probe-observed-sha256',required=True);x=p.parse_args()
    execute(x.workspace,x.lane,x.index,x.plan_sha256,x.approval_sha256,x.probe_observed_sha256)
if __name__=='__main__':main()
