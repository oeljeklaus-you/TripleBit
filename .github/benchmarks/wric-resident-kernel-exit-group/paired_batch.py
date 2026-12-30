"""One exact selected ABBA or setup diagnostic, independent bounded controller return."""
import argparse,subprocess,sys,time,os
import recovery_guard as g
import wric_admission as c
import wric_adapter as a
import wric_observe as oracle
import wri_compact_resident_receipts as receipt
import wric_scope as scope
import live_expiry as live
def summarize(arms,selected):
    seq=selected['sequence'];bundle=int(selected['group'])
    g.need([a['mode'] for a in arms]==seq and len(arms)==4,'exact selected ABBA sequence')
    spec=receipt.SPEC['bundles'][bundle]
    g.need(all(a['bundle']==bundle and a['timed_queries']==spec['samples'] and len(a['classes'])==len(spec['cases']) for a in arms),'exact frozen bundle and counts')
    results=[];static=('id','name','target','planned_wri_admit','n','rows','bag_hash','strategy','opens','scan_rows','chunks','decoded_bytes')
    for i,(cid,n) in enumerate(spec['cases']):
        group=[a['classes'][i] for a in arms];g.need(all(x['id']==cid and x['n']==n and all(x[k]==group[0][k] for k in static) for x in group),'exact same native work/profile scope')
        enough=all(x['api_ns']>=receipt.MIN_NS and x['call_wall_ns']>=receipt.MIN_NS and x['class_wall_ns']>=receipt.MIN_NS for x in group)
        record={'name':group[0]['name'],'target':group[0]['target'],'adequate':enough,'api_ns':[x['api_ns'] for x in group],'class_wall_ns':[x['class_wall_ns'] for x in group],'pass_gate':False,'pairs':[]}
        if enough:
            for old,new in ((0,1),(3,2)):
                a,b=group[old]['metrics'],group[new]['metrics'];delta={k:b[k]/a[k]-1 for k in a}
                control=delta['qps']>=-0.05 and delta['wall_qps']>=-0.05 and all(delta[k]<=0.05 for k in ('p50','p95','p99','wall_p50','wall_p95','wall_p99'))
                target=not record['target'] or (delta['qps']>=0.05 and delta['p95']<=-0.05)
                record['pairs'].append({'original':a,'compact':b,'delta':delta,'pass_gate':control and target})
            record['pass_gate']=all(x['pass_gate'] for x in record['pairs'])
        results.append(record)
    rss=[x['peak_aggregate_rss'] for x in arms];rss_review=any(rss[on]*100>rss[off]*105 for off,on in ((0,1),(3,2)))
    adequate=all(x['adequate'] for x in results)
    status='PASS_REVIEW_ONLY' if all(x['pass_gate'] for x in results) and not rss_review else ('HOLD_INADEQUATE' if not adequate else ('HOLD_RSS_REVIEW' if rss_review else 'HOLD_PERFORMANCE'))
    decision={'policy':scope.DECISION,'bundle':bundle,'rss_review':rss_review,'aggregate_rss_bytes':rss,'status':status,'old_original_wri_performance_hold':True,'no_automatic_merge':True}
    return results,decision
def observed_event(i,mode,approval,approval_sha,provider_sha,observed_sha,returned,d,res,terminal,marker,elapsed,arm_expiry,inner,finish_expiry,launch_expiry,child_finish_expiry,validated_expiry,attempt_raw,launch_raw,child_finish_raw):
    event={'kind':'wric-arm-observed-v1','index':i,'mode':mode,'guard_pass':True,'approval_sha256':approval_sha,'provider_sha256':provider_sha,'prework_observed_sha256':observed_sha,'actual_normal_return':True,'ci':approval['ci'],'terminal_sha256':terminal,'completion_candidate_sha256':marker,'returned_stdout_sha256':g.sha(returned),'classes':res['classes'],'bundle':res['bundle'],'native_wall_ns':res['total_wall_ns'],'timed_queries':res['timed_queries'],'raw_stdout_sha256':res['stdout_sha256'],'peak_aggregate_rss':d['peak_aggregate_rss'],'controller_elapsed_s':elapsed,'guard_elapsed_s':d['elapsed_s'],'expiry_admission':arm_expiry,'expiry_inner_admission':inner,'expiry_finish':finish_expiry,'expiry_child_launch':launch_expiry,'expiry_child_finish':child_finish_expiry,'expiry_validated':validated_expiry,'expiry_child_attempt_sha256':g.sha(attempt_raw),'expiry_child_launch_sha256':g.sha(launch_raw),'expiry_child_finish_sha256':g.sha(child_finish_raw),'exit_readiness_revision':d['exit_readiness_revision'],'exit_race':d['exit_race'],'fd_exit_revision':d['fd_exit_revision'],'fd_exit_race':d['fd_exit_race'],'ptrace_revision':d['ptrace_revision'],'ptrace_evidence_sha256':g.sha(g.canon([d[k] for k in ('ptrace_attach','ptrace_exit_stop','ptrace_continue','ptrace_actions')])),'ptrace_actions':d['ptrace_actions'],'prework_evidence_sha256':g.sha(g.canon(d['positive_prework'])),'native_resource_evidence':{k:d[k] for k in ('quiet_cpu_samples','scratch_peak','workspace_free_min','tmp_free_min')}}
    return event
def validate_group_arms(arms,seq):
    g.need(len({x['terminal_sha256'] for x in arms})==len(seq) and all(0<x['guard_elapsed_s']<=x['controller_elapsed_s']<g.DEADLINE and 0<sum(r['api_ns'] for r in x['classes'])<=sum(r['call_wall_ns'] for r in x['classes'])<=sum(r['class_wall_ns'] for r in x['classes'])<=x['native_wall_ns']<=int(x['guard_elapsed_s']*1e9) for x in arms),'actual serial class wall and API within guarded elapsed')
    return True
def execute(workspace,plan_sha,observed_sha,provider_sha):
    batch_expiry=live.require_live('batch')
    w,proof=c.root_paths(workspace);approval=c.expected_approval(w,plan_sha,observed_sha,provider_sha);seq=approval['sequence'];selected=approval['selection']
    g.need(approval['expiry_chain'][-1]['observed_utc_epoch_ns']<=batch_expiry['observed_utc_epoch_ns'],'actual batch after same-job benign proof')
    g.need(not proof.exists() and not proof.is_symlink() and not (w/'wric-exclusive.lock').exists() and all(not (w/f'wric-arm-{i}').exists() for i in range(len(seq))),'fresh one-attempt exact ABBA inventory')
    raw=g.canon(approval)+b'\n';approval_sha=g.sha(raw);proof.mkdir(mode=0o700);c.write_sealed(proof/'approval.json',raw,g.MIB)
    c.write_sealed(proof/'batch-attempt.json',g.canon({'kind':'wric-batch-attempt-v1','approval_sha256':approval_sha,'plan_sha256':plan_sha,'provider_sha256':provider_sha,'prework_observed_sha256':observed_sha,'ci':approval['ci'],'expiry_admission':batch_expiry,'expiry_chain_sha256':approval['expiry_chain_sha256']})+b'\n',4096)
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
        c.guard_evidence(w/f'wric-arm-{i}')
        c.write_sealed(proof/f'arm-{i}-normal-return.json',child.stdout,g.MIB)
        d,res,terminal,marker=oracle.verify_arm(spec,ret,w/f'wric-arm-{i}',elapsed)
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
    result={'kind':'wric-resident-kernel-exit-guarded-group-v1','final_event':'GROUP_GUARD_PASS','scope':c.SCOPE,'selection':selected,'arms':arms,'classes':classes,'performance_decision':decision_result,'expiry_chain':approval['expiry_chain'],'expiry_chain_sha256':approval['expiry_chain_sha256'],'expiry_file_sha256':approval['expiry_file_sha256'],'expiry_batch_admission':batch_expiry,'expiry_finish':result_expiry,'plan_sha256':plan_sha,'approval_sha256':approval_sha,'provider_sha256':provider_sha,'prework_observed_sha256':observed_sha,'ci':approval['ci']}
    g.need(live.require_live('finish')['observed_utc_epoch_ns']>=result_expiry['observed_utc_epoch_ns'],'strict actual current UTC before immutable final result')
    raw=g.canon(result)+b'\n';p=proof/'result.json';c.write_sealed(p,raw,g.MIB);g.need(time.monotonic()<end,'exact complete bounded summary')
    sys.stdout.buffer.write(raw);sys.stdout.buffer.flush()
def main():
    p=argparse.ArgumentParser();p.add_argument('--workspace',required=True);p.add_argument('--plan-sha256',required=True);p.add_argument('--prework-observed-sha256',required=True);p.add_argument('--provider-sha256',required=True);a=p.parse_args();execute(a.workspace,a.plan_sha256,a.prework_observed_sha256,a.provider_sha256)
if __name__=='__main__':main()
