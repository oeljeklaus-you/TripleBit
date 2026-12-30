"""Fixed REE ABBA, independently observe each fresh bounded controller."""
import argparse,subprocess,sys,time
import recovery_guard as g
import ree_admission as c
import ree_adapter as a
import ree_observe as oracle
import ree_root_distinct_timing_receipts as receipt
def summarize(arms):
    g.need([a['mode'] for a in arms]==c.SEQUENCE,'exact ABBA order')
    result=[]
    for i,name in enumerate(receipt.NAMES):
        rows=[a['classes'][i] for a in arms]
        g.need(all(x['class']==i and x['name']==name and x['samples']==receipt.REPEATS[i] for x in rows),'exact matched classes')
        def pair(off,on):
            z=rows[off];y=rows[on]
            return {'off_index':off,'on_index':on,'qps_ratio':y['qps']/z['qps'],
                    'p50_change_pct':100*(y['p50_ns']/z['p50_ns']-1),'p95_change_pct':100*(y['p95_ns']/z['p95_ns']-1),
                    'p99_change_pct':100*(y['p99_ns']/z['p99_ns']-1),
                    'primary_improvement':z['total_api_ns']*10>=y['total_api_ns']*11 and y['p95_ns']*10<=z['p95_ns']*9,
                    'no_material_regression':z['total_api_ns']*20>=y['total_api_ns']*19 and y['p95_ns']*20<=z['p95_ns']*21,
                    'p99_tail_review':y['p99_ns']*20>z['p99_ns']*21}
        sufficient=all(x['sufficient_time'] for x in rows)
        result.append({'class':i,'name':name,'all_four_sufficient_time':sufficient,
                       'raw_total_api_ns':[x['total_api_ns'] for x in rows],'pairs':[pair(0,1),pair(3,2)] if sufficient else []})
    return result
def decision(classes):
    g.need(len(classes)==8 and [x['class'] for x in classes]==list(range(8)),'exact predeclared evaluation classes')
    insufficient=[x['class'] for x in classes if not x['all_four_sufficient_time']]
    wins=[x['class'] for x in classes if x['class'] in c.DECISION['primary_classes'] and x['all_four_sufficient_time'] and all(p['primary_improvement'] for p in x['pairs'])]
    regressions=[x['class'] for x in classes if x['all_four_sufficient_time'] and not all(p['no_material_regression'] for p in x['pairs'])]
    tail_review=[x['class'] for x in classes if x['all_four_sufficient_time'] and any(p['p99_tail_review'] for p in x['pairs'])]
    state=('NO_MERGE_REGRESSION' if regressions else 'HOLD_INSUFFICIENT_TIME' if insufficient else
           'NO_MERGE_NO_PRIMARY_BENEFIT' if not wins else 'HOLD_P99_REVIEW' if tail_review else 'INTEGRATION_REVIEW_ELIGIBLE')
    return {'policy':c.DECISION,'status':state,'insufficient_classes':insufficient,'primary_wins':wins,
            'regression_classes':regressions,'p99_review_classes':tail_review,'no_automatic_merge':True}
def execute(workspace,plan_sha,observed_sha,provider_sha):
    w,proof=c.root_paths(workspace);approval=c.expected_approval(w,plan_sha,observed_sha,provider_sha)
    g.need(not proof.exists() and not proof.is_symlink() and not (w/'ree-exclusive.lock').exists() and all(not (w/f'ree-arm-{i}').exists() for i in range(4)),'fresh one-attempt exact ABBA inventory')
    raw=g.canon(approval)+b'\n';approval_sha=g.sha(raw);proof.mkdir(mode=0o700);g.write_new(proof/'approval.json',raw);g.need(g.read_regular(proof/'approval.json',g.MIB,approval_sha)==raw,'exact reviewed envelope')
    g.write_new(proof/'batch-attempt.json',g.canon({'kind':'ree-batch-attempt-v1','approval_sha256':approval_sha,'plan_sha256':plan_sha,'provider_sha256':provider_sha,'prework_observed_sha256':observed_sha,'ci':approval['ci']})+b'\n')
    arms=[];end=time.monotonic()+4*g.DEADLINE
    for i,mode in enumerate(c.SEQUENCE):
        spec=a.Adapter(mode,w,plan_sha,approval_sha,observed_sha,provider_sha)
        g.need(spec.verify_ordinary_ci() is True and spec.verify_runtime_approval() is True and g.logical_size((w,))<=g.SCRATCH_MAX,'actual gate/source full scratch cap')
        t=time.monotonic();remaining=end-t;g.need(remaining>0,'full ABBA deadline')
        cmd=[sys.executable,'-B','/bench-code/arm_runner.py','--workspace',str(w),'--index',str(i),'--plan-sha256',plan_sha,'--approval-sha256',approval_sha,'--prework-observed-sha256',observed_sha,'--provider-sha256',provider_sha]
        child=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=min(g.DEADLINE,remaining),check=False);elapsed=time.monotonic()-t
        g.need(child.returncode==0 and not child.stderr and 0<len(child.stdout)<=g.MIB and 0<elapsed<g.DEADLINE and time.monotonic()<end,'actual normal bounded independent controller return')
        ret=g.unique_json(child.stdout);g.need(child.stdout==g.canon(ret)+b'\n','exact canonical actual return')
        d,res,terminal,marker=oracle.verify_arm(spec,ret,w/f'ree-arm-{i}',elapsed)
        event={'kind':'ree-arm-observed-v1','index':i,'mode':mode,'guard_pass':True,'approval_sha256':approval_sha,'provider_sha256':provider_sha,'prework_observed_sha256':observed_sha,'actual_normal_return':True,'ci':approval['ci'],'terminal_sha256':terminal,'completion_candidate_sha256':marker,'returned_stdout_sha256':g.sha(child.stdout),'classes':res['classes'],'raw_stdout_sha256':res['stdout_sha256'],'peak_aggregate_rss':d['peak_aggregate_rss'],'controller_elapsed_s':elapsed,'exit_readiness_revision':d['exit_readiness_revision'],'exit_race':d['exit_race'],'fd_exit_revision':d['fd_exit_revision'],'fd_exit_race':d['fd_exit_race'],'ptrace_revision':d['ptrace_revision'],'ptrace_evidence_sha256':g.sha(g.canon([d[k] for k in ('ptrace_attach','ptrace_exit_stop','ptrace_continue','ptrace_actions')])),'ptrace_actions':d['ptrace_actions'],'prework_evidence_sha256':g.sha(g.canon(d['positive_prework'])),'native_resource_evidence':{k:d[k] for k in ('quiet_cpu_samples','scratch_peak','workspace_free_min','tmp_free_min')}}
        raw=g.canon(event)+b'\n';path=proof/f'arm-{i}-observed.json';g.write_new(path,raw);g.need(g.read_regular(path,g.MIB)==raw and g.logical_size((w,))<=g.SCRATCH_MAX,'exact observed receipt, persisted arm and full scratch')
        arms.append(event)
    classes=summarize(arms)
    result={'kind':'ree-kernel-exit-guarded-abba-v1','final_event':'ABBA_PASS','scope':c.SCOPE,'arms':arms,'classes':classes,'performance_decision':decision(classes),'plan_sha256':plan_sha,'approval_sha256':approval_sha,'provider_sha256':provider_sha,'prework_observed_sha256':observed_sha,'ci':approval['ci']}
    raw=g.canon(result)+b'\n';p=proof/'result.json';g.write_new(p,raw);g.need(g.read_regular(p,g.MIB)==raw and time.monotonic()<end,'exact complete bounded summary')
    sys.stdout.buffer.write(raw);sys.stdout.buffer.flush()
def main():
    p=argparse.ArgumentParser();p.add_argument('--workspace',required=True);p.add_argument('--plan-sha256',required=True);p.add_argument('--prework-observed-sha256',required=True);p.add_argument('--provider-sha256',required=True);a=p.parse_args();execute(a.workspace,a.plan_sha256,a.prework_observed_sha256,a.provider_sha256)
if __name__=='__main__':main()
