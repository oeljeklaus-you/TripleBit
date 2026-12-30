"""One fixed B1 ABBA only after actual new pair provider+same-job harmless gate."""
import argparse,sys,subprocess,time
import recovery_guard as g
import prework_guard as h
import b1_prework_admission as c
import b1_prework_observe as oracle
import b1_adapter as a
def summary(arms):
    g.need(len(arms)==4 and [v['mode'] for v in arms]==c.SEQUENCE,'complete fixed ABBA')
    e=[tuple(x) for v in arms for x in v['result']['lane_epochs']];g.need(len(e)==16 and len(set(e))==16 and all(any(x) for x in e),'16 distinct exact nonzero lane epochs')
    pairs=[]
    for off,on in ((arms[0],arms[1]),(arms[3],arms[2])):
        x,y=off['result'],on['result'];pairs.append({'off_arm':off['index'],'on_arm':on['index'],'throughput_ratio_on_over_off':y['commits_per_second']/x['commits_per_second'],'p50_ratio_on_over_off':y['api_ns']['p50_ns']/x['api_ns']['p50_ns'],'p95_ratio_on_over_off':y['api_ns']['p95_ns']/x['api_ns']['p95_ns'],'p99_ratio_on_over_off':y['api_ns']['p99_ns']/x['api_ns']['p99_ns'],'aggregate_peak_rss_ratio_on_over_off':on['peak_aggregate_rss']/off['peak_aggregate_rss']})
    return {'kind':'b1-prework-paired-ci-benchmark-v1','final_event':'ABBA_PASS','scope':'four independent volatile graphs, existing-ID edits; not same-graph concurrent writers, not durable or query throughput','arms':arms,'pairs':pairs,'interpretation':'two matched synthetic repetitions; observed sample percentiles and supervisor+native aggregate peak RSS, no universal claim'}
def execute(workspace,plan_sha,observed_sha):
    w,proof=c.root_paths(workspace);approval=c.expected_approval(w,plan_sha,observed_sha,a.SOURCE,a.PAIR,a.PROVIDER_SHA)
    g.need(not proof.exists() and not proof.is_symlink() and not (w/'b1-exclusive.lock').exists() and all(not (w/f'b1-arm-{i}').exists() for i in range(4)),'fresh one-attempt exact ABBA inventory')
    raw=g.canon(approval)+b'\n';approval_sha=g.sha(raw);proof.mkdir(mode=0o700);g.write_new(proof/'approval.json',raw);g.need(g.read_regular(proof/'approval.json',g.MIB,approval_sha)==raw,'exact reviewed runtime envelope')
    g.write_new(proof/'batch-attempt.json',g.canon({'kind':'b1-prework-batch-attempt-v1','approval_sha256':approval_sha,'plan_sha256':plan_sha,'prework_observed_sha256':observed_sha,'ci':approval['ci']})+b'\n')
    arms=[];end=time.monotonic()+4*g.DEADLINE
    for i,mode in enumerate(c.SEQUENCE):
        spec=a.Adapter(mode,w,plan_sha,approval_sha,observed_sha)
        g.need(spec.prework_protocol==h.PREWORK_PROTOCOL and spec.verify_ordinary_ci() is True and spec.verify_runtime_approval() is True and g.logical_size((w,))<=g.SCRATCH_MAX,'actual same-job positive prework, exact prior ordinary CI, full batch scratch cap')
        t=time.monotonic();remaining=end-t;g.need(remaining>0,'full ABBA bound')
        cmd=[sys.executable,'-B','/bench-code/arm_runner.py','--workspace',str(w),'--index',str(i),'--plan-sha256',plan_sha,'--approval-sha256',approval_sha,'--prework-observed-sha256',observed_sha]
        child=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=min(g.DEADLINE,remaining),check=False);elapsed=time.monotonic()-t
        g.need(child.returncode==0 and not child.stderr and 0<len(child.stdout)<=g.MIB and 0<elapsed<g.DEADLINE and time.monotonic()<end,'actual normal bounded independent controller return')
        ret=g.unique_json(child.stdout);g.need(child.stdout==g.canon(ret)+b'\n','exact canonical actual return')
        d,res,terminal,marker=oracle.verify_arm(spec,ret,w/f'b1-arm-{i}',elapsed)
        event={'kind':'b1-prework-arm-observed-v1','index':i,'mode':mode,'approval_sha256':approval_sha,'prework_observed_sha256':observed_sha,'actual_normal_return':True,'ci':approval['ci'],'terminal_sha256':terminal,'completion_candidate_sha256':marker,'returned_stdout_sha256':g.sha(child.stdout),'result':res,'peak_aggregate_rss':d['peak_aggregate_rss'],'controller_elapsed_s':elapsed,'exit_readiness_revision':d['exit_readiness_revision'],'exit_race':d['exit_race'],'prework_evidence_sha256':g.sha(g.canon(d['positive_prework'])),'native_resource_evidence':{k:d[k] for k in ('quiet_cpu_samples','scratch_peak','workspace_free_min','tmp_free_min')}}
        raw=g.canon(event)+b'\n';path=proof/f'arm-{i}-observed.json';g.write_new(path,raw);g.need(g.read_regular(path,g.MIB)==raw and g.logical_size((w,))<=g.SCRATCH_MAX,'exact observed receipt/persisted arm/full scratch')
        arms.append(event)
    result=summary(arms);result.update({'plan_sha256':plan_sha,'approval_sha256':approval_sha,'prework_observed_sha256':observed_sha,'ci':approval['ci']});raw=g.canon(result)+b'\n'
    path=proof/'result.json';g.write_new(path,raw);g.need(g.read_regular(path,g.MIB)==raw and time.monotonic()<end,'exact bounded four-arm result')
    sys.stdout.buffer.write(raw);sys.stdout.buffer.flush()
def main():
    p=argparse.ArgumentParser();p.add_argument('--workspace',required=True);p.add_argument('--plan-sha256',required=True);p.add_argument('--prework-observed-sha256',required=True);x=p.parse_args();execute(x.workspace,x.plan_sha256,x.prework_observed_sha256)
if __name__=='__main__':main()
