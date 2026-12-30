"""Exactly one same-job one caller resident SELECT ABBA, no partial ratios."""
import argparse,sys,subprocess,time
import recovery_guard as g
import prework_guard as h
import pfr_admission as c
import pfr_adapter as a
import pfr_observe as observer
import pfr_receipts as receipt
import pfr_group as groups
def execute(workspace,plan_sha,observed_sha):
    w,proof=c.root_paths(workspace);approval=c.expected_approval(w,plan_sha,observed_sha)
    g.need(not proof.exists() and not proof.is_symlink() and not (w/'pfr-exclusive.lock').exists() and all(not (w/f'pfr-arm-{i}').exists() for i in range(4)),'exact one-attempt fresh batch')
    raw=g.canon(approval)+b'\n';approval_sha=g.sha(raw);proof.mkdir(mode=0o700);g.write_new(proof/'approval.json',raw);g.need(g.read_regular(proof/'approval.json',g.MIB,approval_sha)==raw,'exact reviewed approval')
    group=groups.group_from_ci(approval['ci']);g.need(approval['group']==group,'exact bound group')
    g.write_new(proof/'batch-attempt.json',g.canon({'kind':'pfr-prework-batch-attempt-v1','group':group,'approval_sha256':approval_sha,'plan_sha256':plan_sha,'prework_observed_sha256':observed_sha,'ci':approval['ci']})+b'\n')
    arms=[];end=time.monotonic()+4*g.DEADLINE
    for i,mode in enumerate(c.SEQUENCE):
        spec=a.Adapter(mode,w,plan_sha,approval_sha,observed_sha)
        g.need(spec.group==group and spec.prework_protocol==h.PREWORK_PROTOCOL and spec.verify_ordinary_ci() is True and spec.verify_runtime_approval() is True and g.logical_size((w,))<=g.SCRATCH_MAX,'exact source and current real gate plus scratch bound')
        t=time.monotonic();remain=end-t;g.need(remain>0,'bounded 4-arm total')
        cmd=[sys.executable,'-B','/bench-code/arm_runner.py','--workspace',str(w),'--index',str(i),'--plan-sha256',plan_sha,'--approval-sha256',approval_sha,'--prework-observed-sha256',observed_sha]
        child=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=min(g.DEADLINE,remain),check=False);elapsed=time.monotonic()-t
        g.need(child.returncode==0 and not child.stderr and 0<len(child.stdout)<=g.MIB and 0<elapsed<g.DEADLINE and time.monotonic()<end,'actual independent normal bounded return')
        ret=g.unique_json(child.stdout);g.need(child.stdout==g.canon(ret)+b'\n','exact canonical actual return')
        d,res,terminal,marker=observer.verify_arm(spec,ret,w/f'pfr-arm-{i}',elapsed)
        event={'kind':'pfr-prework-arm-observed-v1','group':group,'index':i,'mode':mode,'approval_sha256':approval_sha,'prework_observed_sha256':observed_sha,'actual_normal_return':True,'ci':approval['ci'],'terminal_sha256':terminal,'completion_candidate_sha256':marker,'returned_stdout_sha256':g.sha(child.stdout),'result':res,'peak_aggregate_rss':d['peak_aggregate_rss'],'controller_elapsed_s':elapsed,'exit_readiness_revision':d['exit_readiness_revision'],'exit_race':d['exit_race'],'prework_evidence_sha256':g.sha(g.canon(d['positive_prework'])),'native_resource_evidence':{k:d[k] for k in ('quiet_cpu_samples','scratch_peak','workspace_free_min','tmp_free_min')}}
        raw=g.canon(event)+b'\n';path=proof/f'arm-{i}-observed.json';g.write_new(path,raw);g.need(g.read_regular(path,g.MIB)==raw and g.logical_size((w,))<=g.SCRATCH_MAX,'exact observed arm record and scratch cap')
        arms.append(event)
    result=receipt.summary_group(group,arms);result.update({'final_event':('ABBA_PASS' if result['performance_pass'] else 'ABBA_HOLD_PERFORMANCE_CRITERIA') if result['timing_adequate'] else 'ABBA_HOLD_INSUFFICIENT_DURATION','plan_sha256':plan_sha,'approval_sha256':approval_sha,'prework_observed_sha256':observed_sha,'ci':approval['ci'],'interpretation':'fixed per-group exact matched resident public SELECT, 64 batch-total samples and exact every-query frequency per class, new 3x fixed queries per class, 6144/12288-query batch units; no cross-run comparison, no cross-group aggregates; aggregate supervisor+native peak RSS, every class at least 100ms and predeclared class targets/controls, genuine individual query P99 <=105% or HOLD'})
    raw=g.canon(result)+b'\n';path=proof/'result.json';g.write_new(path,raw);g.need(g.read_regular(path,g.MIB)==raw and time.monotonic()<end,'actual complete bounded 4-arm result')
    sys.stdout.buffer.write(raw);sys.stdout.buffer.flush()
def main():
    p=argparse.ArgumentParser();p.add_argument('--workspace',required=True);p.add_argument('--plan-sha256',required=True);p.add_argument('--prework-observed-sha256',required=True);x=p.parse_args()
    execute(x.workspace,x.plan_sha256,x.prework_observed_sha256)
if __name__=='__main__':main()
