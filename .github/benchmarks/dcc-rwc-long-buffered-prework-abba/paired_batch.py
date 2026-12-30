"""Fixed DCC ABBA, independently observe each fresh bounded controller."""
import argparse,subprocess,sys,time
import recovery_guard as g
import dcc_admission as c
import dcc_adapter as a
import dcc_observe as oracle
import domain_chunk_timing_receipts as receipt
def evaluate(classes):
    checks=[]
    g.need(len(classes)==12 and [x['cls'] for x in classes]==list(range(12)),'exact class ordering')
    for x in classes:
        adequate=x['adequate_duration'];pairs=x['pairs_percent']
        per_arm=x['observed_per_arm']
        g.need(type(per_arm) is list and len(per_arm)==4 and all(v['count']==3072 and 0<v['total_ns']<=v['class_wall_ns']<180000000000 for v in per_arm),'all four exact compact counts/API sum/class wall')
        g.need(type(adequate) is bool and adequate==all(v['total_ns']>=c.CONTROLS['min_timed_ns'] and v['class_wall_ns']>=c.CONTROLS['min_class_wall_ns'] for v in per_arm),'independent all-four API and class wall floors')
        if not adequate:
            checks.append({'cls':x['cls'],'pass':False,'reason':'insufficient sampled time','repeated_benefit':False})
            continue
        g.need(type(pairs) is list and len(pairs)==2,'exact matched pair metrics')
        ok=all(p['p50_ns']<=5 and p['p95_ns']<=5 and p['p99_ns']<=5 and p['qps']>=-5 for p in pairs)
        eligible=x['cls'] in c.CONTROLS['eligible_so']+c.CONTROLS['eligible_os']
        benefit=eligible and (all(p['qps']>=5 for p in pairs) or all(p['p95_ns']<=-5 for p in pairs))
        checks.append({'cls':x['cls'],'pass':ok,'repeated_benefit':benefit})
    so=any(v['repeated_benefit'] for v in checks if v['cls'] in c.CONTROLS['eligible_so'])
    os=any(v['repeated_benefit'] for v in checks if v['cls'] in c.CONTROLS['eligible_os'])
    return {'pass':all(v['pass'] for v in checks) and so and os,'all_controls_pass':all(v['pass'] for v in checks),'repeat_benefit_so':so,'repeat_benefit_os':os,'checks':checks,'predeclared_controls':c.CONTROLS}
def execute(workspace,plan_sha,observed_sha,provider_sha):
    w,proof=c.root_paths(workspace);approval=c.expected_approval(w,plan_sha,observed_sha,provider_sha)
    g.need(not proof.exists() and not proof.is_symlink() and not (w/'dcc-exclusive.lock').exists() and all(not (w/f'dcc-arm-{i}').exists() for i in range(4)),'fresh one-attempt exact ABBA inventory')
    raw=g.canon(approval)+b'\n';approval_sha=g.sha(raw);proof.mkdir(mode=0o700);g.write_new(proof/'approval.json',raw);g.need(g.read_regular(proof/'approval.json',g.MIB,approval_sha)==raw,'exact reviewed envelope')
    g.write_new(proof/'batch-attempt.json',g.canon({'kind':'dcc-batch-attempt-v1','approval_sha256':approval_sha,'plan_sha256':plan_sha,'provider_sha256':provider_sha,'prework_observed_sha256':observed_sha,'ci':approval['ci']})+b'\n')
    arms=[];end=time.monotonic()+4*g.DEADLINE
    for i,mode in enumerate(c.SEQUENCE):
        spec=a.Adapter(mode,w,plan_sha,approval_sha,observed_sha,provider_sha)
        g.need(spec.verify_ordinary_ci() is True and spec.verify_runtime_approval() is True and g.logical_size((w,))<=g.SCRATCH_MAX,'actual gate/source full scratch cap')
        t=time.monotonic();remaining=end-t;g.need(remaining>0,'full ABBA deadline')
        cmd=[sys.executable,'-B','/bench-code/arm_runner.py','--workspace',str(w),'--index',str(i),'--plan-sha256',plan_sha,'--approval-sha256',approval_sha,'--prework-observed-sha256',observed_sha,'--provider-sha256',provider_sha]
        child=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=min(g.DEADLINE,remaining),check=False);elapsed=time.monotonic()-t
        g.need(child.returncode==0 and not child.stderr and 0<len(child.stdout)<=g.MIB and 0<elapsed<g.DEADLINE and time.monotonic()<end,'actual normal bounded independent controller return')
        ret=g.unique_json(child.stdout);g.need(child.stdout==g.canon(ret)+b'\n','exact canonical actual return')
        d,res,terminal,marker=oracle.verify_arm(spec,ret,w/f'dcc-arm-{i}',elapsed)
        event={'kind':'dcc-arm-observed-v1','index':i,'mode':mode,'guard_pass':True,'approval_sha256':approval_sha,'provider_sha256':provider_sha,'prework_observed_sha256':observed_sha,'actual_normal_return':True,'ci':approval['ci'],'terminal_sha256':terminal,'completion_candidate_sha256':marker,'returned_stdout_sha256':g.sha(child.stdout),'classes':res['classes'],'raw_stdout_sha256':res['stdout_sha256'],'peak_aggregate_rss':d['peak_aggregate_rss'],'controller_elapsed_s':elapsed,'exit_readiness_revision':d['exit_readiness_revision'],'exit_race':d['exit_race'],'prework_evidence_sha256':g.sha(g.canon(d['positive_prework'])),'native_resource_evidence':{k:d[k] for k in ('quiet_cpu_samples','scratch_peak','workspace_free_min','tmp_free_min')}}
        raw=g.canon(event)+b'\n';path=proof/f'arm-{i}-observed.json';g.write_new(path,raw);g.need(g.read_regular(path,g.MIB)==raw and g.logical_size((w,))<=g.SCRATCH_MAX,'exact observed receipt, persisted arm and full scratch')
        arms.append(event)
    classes=receipt.summarize(arms);result={'kind':'dcc-rwc-long-compact-prework-guarded-abba-v1','final_event':'ABBA_PASS','scope':c.SCOPE,'arms':arms,'classes':classes,'performance_control_result':evaluate(classes),'plan_sha256':plan_sha,'approval_sha256':approval_sha,'provider_sha256':provider_sha,'prework_observed_sha256':observed_sha,'ci':approval['ci']}
    raw=g.canon(result)+b'\n';p=proof/'result.json';g.write_new(p,raw);g.need(g.read_regular(p,g.MIB)==raw and time.monotonic()<end,'exact complete bounded summary')
    sys.stdout.buffer.write(raw);sys.stdout.buffer.flush()
def main():
    p=argparse.ArgumentParser();p.add_argument('--workspace',required=True);p.add_argument('--plan-sha256',required=True);p.add_argument('--prework-observed-sha256',required=True);p.add_argument('--provider-sha256',required=True);a=p.parse_args();execute(a.workspace,a.plan_sha256,a.prework_observed_sha256,a.provider_sha256)
if __name__=='__main__':main()
