"""One exact selected ABBA or setup diagnostic, independent bounded controller return."""
import argparse,subprocess,sys,time,os,pathlib
import recovery_guard as g
import eeie_admission as c
import eeie_adapter as a
import eeie_observe as oracle
import eeie_resident_bench_receipts as receipt
import eeie_scope as scope
import live_expiry as live
def summarize(arms,selected):
    seq=selected['sequence'];bundle=int(selected['group']);work,group=scope.workload(bundle)
    g.need([a['mode'] for a in arms]==seq and len(arms)==4,'exact selected ABBA sequence')
    plan,raw=receipt.load_plan(pathlib.Path(__file__).resolve(strict=True).parent/'eeie-resident-bench-plan.json')
    g.need(g.sha(raw)=='bdbc7d13b220096a30a1cfcba6dd9aedf03dabec1aacca4f6ed65cd59f484db8','exact fixed workload plan')
    spec=plan['groups'][group]['classes']
    g.need(all(a['bundle']==bundle and a['work']==work and a['group']==group and a['timed_queries']==sum(c['calls'] for c in spec) and len(a['classes'])==len(spec) for a in arms),'exact fixed group/work and counts')
    rows=[a['classes'] for a in arms]
    g.need(all([(c['label'],c['calls'],c['target'],c['plan_wire'],c['row_wire']) for c in a]==[(c['label'],c['calls'],c['target'],c['plan_wire'],c['row_wire']) for c in spec] for a in rows),'exact predeclared lexical and plan wire')
    # Whole arm is measured guard wall, not a fabricated native workload clock.
    # It covers setup, grant, work, normal-return and guard receipt; no retained
    # live-store RSS claim because fixtures destruct before actual exit.
    whole=[{'wall_ns':int(a['guard_elapsed_s']*1e9),'peak_rss_bytes':a['peak_aggregate_rss']} for a in arms]
    dec=receipt.decisions(rows,whole)
    for i,c in enumerate(dec['classes']):
        c['absolute_api_ns']=[a[i]['api_ns'] for a in rows]
        c['absolute_call_wall_ns']=[a[i]['call_wall_ns'] for a in rows]
        c['absolute_direct_wall_ns']=[a[i]['direct_wall_ns'] for a in rows]
    adequate=all(c['adequate'] for c in dec['classes'])
    decision={'policy':scope.DECISION,'bundle':bundle,'work':work,'group':group,'guard_wall_ns':[x['wall_ns'] for x in whole],'aggregate_peak_rss_bytes':[x['peak_rss_bytes'] for x in whole],'whole_pairs':dec['whole_pairs'],'status':'PASS_REVIEW_ONLY' if dec['pass'] else 'HOLD_INADEQUATE' if not adequate else 'HOLD_PERFORMANCE_OR_RESOURCES','old_disk_and_prb_performance_hold':True,'no_automatic_merge':True}
    return dec['classes'],decision

def observed_event(i,mode,approval,approval_sha,provider_sha,observed_sha,returned,d,res,terminal,marker,elapsed,arm_expiry,inner,finish_expiry,launch_expiry,child_finish_expiry,validated_expiry,attempt_raw,launch_raw,child_finish_raw):
    event={'kind':'eeie-arm-observed-v1','index':i,'mode':mode,'guard_pass':True,'approval_sha256':approval_sha,'provider_sha256':provider_sha,'prework_observed_sha256':observed_sha,'actual_normal_return':True,'ci':approval['ci'],'terminal_sha256':terminal,'completion_candidate_sha256':marker,'returned_stdout_sha256':g.sha(returned),'classes':res['classes'],'bundle':res['bundle'],'work':res['work'],'group':res['group'],'direct_class_sum_ns':res['direct_class_sum_ns'],'timed_queries':res['timed_queries'],'raw_stdout_sha256':res['stdout_sha256'],'peak_aggregate_rss':d['peak_aggregate_rss'],'controller_elapsed_s':elapsed,'guard_elapsed_s':d['elapsed_s'],'expiry_admission':arm_expiry,'expiry_inner_admission':inner,'expiry_finish':finish_expiry,'expiry_child_launch':launch_expiry,'expiry_child_finish':child_finish_expiry,'expiry_validated':validated_expiry,'expiry_child_attempt_sha256':g.sha(attempt_raw),'expiry_child_launch_sha256':g.sha(launch_raw),'expiry_child_finish_sha256':g.sha(child_finish_raw),'exit_readiness_revision':d['exit_readiness_revision'],'exit_race':d['exit_race'],'fd_exit_revision':d['fd_exit_revision'],'fd_exit_race':d['fd_exit_race'],'ptrace_revision':d['ptrace_revision'],'ptrace_evidence_sha256':g.sha(g.canon([d[k] for k in ('ptrace_attach','ptrace_exit_stop','ptrace_continue','ptrace_actions')])),'ptrace_actions':d['ptrace_actions'],'prework_evidence_sha256':g.sha(g.canon(d['positive_prework'])),'native_resource_evidence':{k:d[k] for k in ('quiet_cpu_samples','scratch_peak','workspace_free_min','tmp_free_min')}}
    return event
def validate_group_arms(arms,seq):
    g.need(len({x['terminal_sha256'] for x in arms})==len(seq) and all(0<x['guard_elapsed_s']<=x['controller_elapsed_s']<g.DEADLINE and 0<sum(r['api_ns'] for r in x['classes'])<=sum(r['call_wall_ns'] for r in x['classes'])<=sum(r['direct_wall_ns'] for r in x['classes'])==x['direct_class_sum_ns']<=int(x['guard_elapsed_s']*1e9) for x in arms),'actual serial class wall and API within guarded elapsed')
    return True
def execute(workspace,plan_sha,observed_sha,provider_sha):
    batch_expiry=live.require_live('batch')
    w,proof=c.root_paths(workspace);approval=c.expected_approval(w,plan_sha,observed_sha,provider_sha);seq=approval['sequence'];selected=approval['selection']
    g.need(approval['expiry_chain'][-1]['observed_utc_epoch_ns']<=batch_expiry['observed_utc_epoch_ns'],'actual batch after same-job benign proof')
    g.need(not proof.exists() and not proof.is_symlink() and not (w/'eeie-exclusive.lock').exists() and all(not (w/f'eeie-arm-{i}').exists() for i in range(len(seq))),'fresh one-attempt exact ABBA inventory')
    raw=g.canon(approval)+b'\n';approval_sha=g.sha(raw);proof.mkdir(mode=0o700);c.write_sealed(proof/'approval.json',raw,g.MIB)
    c.write_sealed(proof/'batch-attempt.json',g.canon({'kind':'eeie-batch-attempt-v1','approval_sha256':approval_sha,'plan_sha256':plan_sha,'provider_sha256':provider_sha,'prework_observed_sha256':observed_sha,'ci':approval['ci'],'expiry_admission':batch_expiry,'expiry_chain_sha256':approval['expiry_chain_sha256']})+b'\n',4096)
    arms=[];end=time.monotonic()+len(seq)*g.DEADLINE;previous_utc=batch_expiry['observed_utc_epoch_ns']
    for i,mode in enumerate(seq):
        spec=a.Adapter(mode,w,plan_sha,approval_sha,observed_sha,provider_sha,i)
        g.need(spec.verify_ordinary_ci() is True and spec.verify_runtime_approval() is True and g.logical_size((w,))<=g.SCRATCH_MAX,'actual gate/source full scratch cap')
        arm_expiry=live.require_live('arm')
        g.need(arm_expiry['observed_utc_epoch_ns']>=previous_utc,'actual UTC nondecreasing before arm')
        t=time.monotonic();remaining=end-t;g.need(remaining>0,'full ABBA deadline')
        cmd=[sys.executable,'-B','/bench-code/arm_runner.py','--workspace',str(w),'--index',str(i),'--plan-sha256',plan_sha,'--approval-sha256',approval_sha,'--prework-observed-sha256',observed_sha,'--provider-sha256',provider_sha]
        env={k:os.environ[k] for k in ('PATH','LANG','LC_ALL','TZ','GITHUB_ACTIONS','GITHUB_RUN_ID','GITHUB_RUN_ATTEMPT','GITHUB_SHA','GITHUB_JOB') if k in os.environ};child=subprocess.run(cmd,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=min(g.DEADLINE,remaining),check=False);elapsed=time.monotonic()-t
        finish_expiry=live.require_live('finish')
        g.need(child.returncode==0 and not child.stderr and 0<len(child.stdout)<=g.MIB and 0<elapsed<g.DEADLINE and time.monotonic()<end,'actual normal bounded independent controller return')
        attempt_raw=c.sealed_read(proof/f'arm-{i}-attempt.json',4096)
        launch_raw=c.sealed_read(proof/f'arm-{i}-launch.json',4096)
        child_finish_raw=c.sealed_read(proof/f'arm-{i}-finish.json',4096)
        inner,launch_expiry,child_finish_expiry=c.validate_child_expiry_files(i,mode,approval['ci'],approval_sha,provider_sha,observed_sha,child.stdout,attempt_raw,launch_raw,child_finish_raw)
        previous_utc=c.validate_arm_expiry_chain([arm_expiry,inner,launch_expiry,child_finish_expiry,finish_expiry],previous_utc)
        ret=g.unique_json(child.stdout);g.need(child.stdout==g.canon(ret)+b'\n','exact canonical actual return')
        c.guard_evidence(w/f'eeie-arm-{i}')
        c.write_sealed(proof/f'arm-{i}-normal-return.json',child.stdout,g.MIB)
        d,res,terminal,marker=oracle.verify_arm(spec,ret,w/f'eeie-arm-{i}',elapsed)
        validated_expiry=live.require_live('finish')
        g.need(validated_expiry['observed_utc_epoch_ns']>=previous_utc,'actual post-arm validation strictly before expiry')
        previous_utc=validated_expiry['observed_utc_epoch_ns']
        event=observed_event(i,mode,approval,approval_sha,provider_sha,observed_sha,child.stdout,d,res,terminal,marker,elapsed,arm_expiry,inner,finish_expiry,launch_expiry,child_finish_expiry,validated_expiry,attempt_raw,launch_raw,child_finish_raw)
        raw=g.canon(event)+b'\n';path=proof/f'arm-{i}-observed.json';c.write_sealed(path,raw,g.MIB);g.need(g.logical_size((w,))<=g.SCRATCH_MAX,'exact observed receipt, persisted arm and full scratch')
        arms.append(event)
    validate_group_arms(arms,seq)
    classes,decision_result=summarize(arms,selected)
    result_expiry=live.require_live('finish')
    g.need(result_expiry['observed_utc_epoch_ns']>=previous_utc,'actual final UTC after last arm')
    result={'kind':'eeie-resident-kernel-exit-guarded-group-v1','final_event':'GROUP_GUARD_PASS','scope':c.SCOPE,'selection':selected,'arms':arms,'classes':classes,'performance_decision':decision_result,'expiry_chain':approval['expiry_chain'],'expiry_chain_sha256':approval['expiry_chain_sha256'],'expiry_file_sha256':approval['expiry_file_sha256'],'expiry_batch_admission':batch_expiry,'expiry_finish':result_expiry,'plan_sha256':plan_sha,'approval_sha256':approval_sha,'provider_sha256':provider_sha,'prework_observed_sha256':observed_sha,'ci':approval['ci']}
    g.need(live.require_live('finish')['observed_utc_epoch_ns']>=result_expiry['observed_utc_epoch_ns'],'strict actual current UTC before immutable final result')
    raw=g.canon(result)+b'\n';p=proof/'result.json';c.write_sealed(p,raw,g.MIB);g.need(time.monotonic()<end,'exact complete bounded summary')
    sys.stdout.buffer.write(raw);sys.stdout.buffer.flush()
def main():
    p=argparse.ArgumentParser();p.add_argument('--workspace',required=True);p.add_argument('--plan-sha256',required=True);p.add_argument('--prework-observed-sha256',required=True);p.add_argument('--provider-sha256',required=True);a=p.parse_args();execute(a.workspace,a.plan_sha256,a.prework_observed_sha256,a.provider_sha256)
if __name__=='__main__':main()
