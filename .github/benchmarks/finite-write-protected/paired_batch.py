"""One exact selected ABBA or setup diagnostic, independent bounded controller return."""
import argparse,subprocess,sys,time,os,math
import recovery_guard as g
import prework_guard as h
import finite_admission as c
import finite_adapter as a
import finite_observe as oracle
import finite_receipts as receipt
import finite_scope as scope
import live_expiry as live
def summarize(arms,selected):
    seq=selected['sequence'];group=selected['group'];g.need([a['mode'] for a in arms]==seq and seq==scope.GROUPS[group],'exact one selected finite group')
    rows=[a['receipt'] for a in arms];shape=scope.ROLES[seq[0]][2];diagnostic=group.endswith('-diagnostic')
    g.need(all(r['shape']==shape and r['diagnostic']==diagnostic and r['count']==128 and r['accepted_count']==256 for r in rows),'exact fixed shape, receipt and work all arms')
    raw={'shape':shape,'raw_burst_ns':[r['burst_ns'] for r in rows],'raw_class_wall_ns':[r['total_ns'] for r in rows],'actual_accepted':[r['accepted_count'] for r in rows],'actual_builds':[r['build_count'] for r in rows],'actual_stales':[r['stale_count'] for r in rows],'peak_aggregate_rss':[a['peak_aggregate_rss'] for a in arms],'all_adequate':all(r['adequate'] for r in rows)}
    decision={'policy':scope.DECISION,'group':group,'all_class_adequate':raw['all_adequate'],'prior_stock_owner_hold':True,'prior_actual_allocation_failure_hold':True,'no_automatic_merge':True}
    if diagnostic:
        raw['absolute_diagnostic']=[receipt.diagnostic_summary(r) for r in rows]
        decision['status']='DIAGNOSTIC_ABSOLUTE_ONLY' if raw['all_adequate'] else 'DIAGNOSTIC_INADEQUATE_NO_RATIO'
        decision['comparison_ratio']=None
    else:
        baseline=scope.ROLES[seq[0]][1]
        comparison=receipt.compare(rows,baseline,raw['peak_aggregate_rss'])
        raw['comparison']=comparison;decision['status']=comparison['decision']
    return [raw],decision
def observed_event(i,mode,approval,approval_sha,provider_sha,observed_sha,returned,d,res,terminal,marker,elapsed,arm_expiry,inner,finish_expiry,launch_expiry,child_finish_expiry,validated_expiry,attempt_raw,launch_raw,child_finish_raw):
    return {'kind':'finite-arm-observed-v1','index':i,'mode':mode,'guard_pass':True,'approval_sha256':approval_sha,'provider_sha256':provider_sha,'prework_observed_sha256':observed_sha,'actual_normal_return':True,'ci':approval['ci'],'terminal_sha256':terminal,'completion_candidate_sha256':marker,'returned_stdout_sha256':g.sha(returned),'receipt':res,'default_scope_sha256':res['default_scope_sha256'],'raw_stdout_sha256':res['stdout_sha256'],'peak_aggregate_rss':d['peak_aggregate_rss'],'controller_elapsed_s':elapsed,'guard_elapsed_s':d['elapsed_s'],'expiry_admission':arm_expiry,'expiry_inner_admission':inner,'expiry_finish':finish_expiry,'expiry_child_launch':launch_expiry,'expiry_child_finish':child_finish_expiry,'expiry_validated':validated_expiry,'expiry_child_attempt_sha256':g.sha(attempt_raw),'expiry_child_launch_sha256':g.sha(launch_raw),'expiry_child_finish_sha256':g.sha(child_finish_raw),'exit_readiness_revision':d['exit_readiness_revision'],'exit_race':d['exit_race'],'fd_exit_revision':d['fd_exit_revision'],'fd_exit_race':d['fd_exit_race'],'ptrace_revision':d['ptrace_revision'],'ptrace_evidence_sha256':g.sha(g.canon([d[k] for k in ('ptrace_attach','ptrace_exit_stop','ptrace_continue','ptrace_actions')])),'ptrace_actions':d['ptrace_actions'],'prework_evidence_sha256':g.sha(g.canon(d['positive_prework'])),'native_resource_evidence':{k:d[k] for k in ('quiet_cpu_samples','scratch_peak','workspace_free_min','tmp_free_min')}}
def validate_group_arms(arms,seq):
    g.need([x['mode'] for x in arms]==seq and len({x['terminal_sha256'] for x in arms})==len(seq) and all(0<x['guard_elapsed_s']<=x['controller_elapsed_s']<g.DEADLINE and 0<x['receipt']['burst_ns']<=x['receipt']['total_ns']<=int(x['guard_elapsed_s']*1e9) and g.shape(x['default_scope_sha256']) for x in arms),'actual fixed serial burst/wall, scope and resource bounds')
    return True

def validate_milestones(directory,observed):
    hashes={};records={}
    terminal=g.unique_json(c.sealed_read(directory/'terminal.json',g.MIB))
    scope_raw=c.sealed_read(directory/'default-scope.json',g.MIB);actual_scope=g.unique_json(scope_raw)
    streams=[c.sealed_read(directory/n,g.OUTPUT_MAX,allow_empty=True) for n in ('native.stdout','native.stderr','gate-status.partial')]
    keys={'kind','stage','mode','elapsed_s','phase','work_granted','pid','pidfd','reaped','exitcode','preexec','exec','prework','ptrace_attach','ptrace_stop','ptrace_continue','ptrace_actions','last_wait_event','scope_before','scope_records','quiet_cpu_samples','resource_so_far','streams','eof','captured_stderr_hex','captured_status_hex','primary_error','partial_only','performance_claim'}
    for stage in ('prework','exit-stop'):
        name='diagnostic-'+stage+'.json';raw=c.sealed_read(directory/name,65536);q=g.unique_json(raw)
        g.need(set(q)==keys and raw==g.canon(q)+b'\n' and q['kind']=='finite-first-failure-diagnostic-v1' and q['stage']==stage and q['mode']=='U-M-official' and q['partial_only'] is True and q['performance_claim'] is False and q['primary_error'] is None and q['work_granted'] is True and q['phase']=='executed' and q['reaped'] is False and q['exitcode'] is None and q['pid']==terminal['positive_prework']['identity']['pid'] and q['pidfd']==terminal['positive_prework']['pidfd_number'] and q['preexec']==terminal['positive_preexec'] and q['exec']==terminal['positive_exec'] and q['prework']==terminal['positive_prework'] and q['ptrace_attach']==terminal['ptrace_attach'] and len(q['ptrace_actions'])==1 and q['ptrace_actions'][0]==terminal['ptrace_actions'][0],'exact already-observed diagnostic facts, not a timing claim')
        g.need(type(q['elapsed_s']) in (int,float) and math.isfinite(q['elapsed_s']) and 0<q['elapsed_s']<terminal['elapsed_s']<g.DEADLINE,'diagnostic milestone inside original deadline')
        g.need(q['scope_before']==actual_scope['supervisor_before'] and q['scope_records']==actual_scope['records'][:2] and q['quiet_cpu_samples']==terminal['quiet_cpu_samples'] and q['eof']==['status'] and q['captured_stderr_hex']==q['captured_status_hex']=='','exact inherited scope/quiet/status evidence')
        g.need(set(q['streams'])=={'stream_hashes','stream_sizes'} and len(q['streams']['stream_sizes'])==len(q['streams']['stream_hashes'])==3 and all(type(n) is int and 0<=n<=len(raw_stream) and g.sha(raw_stream[:n])==digest for n,digest,raw_stream in zip(q['streams']['stream_sizes'],q['streams']['stream_hashes'],streams)),'diagnostic captures are exact prefixes of complete native bytes')
        r=q['resource_so_far'];g.need(set(r)=={'peak_rss','workspace_min','tmp_min','scratch_peak'} and all(type(x) is int for x in r.values()) and 0<r['peak_rss']<=terminal['peak_aggregate_rss']<=g.RSS_MAX and r['workspace_min']>=terminal['workspace_free_min']>=g.WORK_MIN and r['tmp_min']>=terminal['tmp_free_min']>=g.TMP_MIN and 0<=r['scratch_peak']<=terminal['scratch_peak']<=g.SCRATCH_MAX,'recorded resources inside original caps')
        hashes[name]=g.sha(raw);records[stage]=q
    a0=records['prework'];a1=records['exit-stop'];x=terminal['ptrace_exit_stop']
    w=a1['last_wait_event'];g.need(type(w) is dict and set(w)=={'pid','raw_status','elapsed_s'} and type(w['pid']) is int and type(w['raw_status']) is int and type(w['elapsed_s']) in (int,float) and math.isfinite(w['elapsed_s']),'exact already-observed wait schema and integer identity')
    g.need(a0['ptrace_stop'] is None and a0['ptrace_continue'] is None and a0['last_wait_event'] is None and a1['ptrace_continue'] is None and a1['ptrace_stop']=={k:x[k] for k in ('wait_pid','wait_status','wait_elapsed_s')} and w['pid']==x['wait_pid'] and w['raw_status']==x['wait_status'] and 0<terminal['positive_prework']['writer_close_elapsed_s']<=a0['elapsed_s']<=w['elapsed_s']<=x['wait_elapsed_s']<=a1['elapsed_s']<=x['elapsed_s']<terminal['elapsed_s'],'actual G+EOF, then wait and stop before existing stop proof/CONT')
    r0,r1=a0['resource_so_far'],a1['resource_so_far'];g.need(r0['peak_rss']<=r1['peak_rss'] and r0['scratch_peak']<=r1['scratch_peak'] and r0['workspace_min']>=r1['workspace_min'] and r0['tmp_min']>=r1['tmp_min'],'actual monotone cumulative resource evidence')
    q0,q1=a0['streams'],a1['streams'];g.need(q0['stream_sizes']==[len(h.PREWORK_READY),0,0] and q0['stream_hashes']==[g.sha(h.PREWORK_READY),g.sha(b''),g.sha(b'')] and all(a<=b for a,b in zip(q0['stream_sizes'],q1['stream_sizes'])),'exact marker and monotone buffered capture')
    g.need(observed['terminal_sha256']==g.sha(c.sealed_read(directory/'terminal.json',g.MIB)),'diagnostic records tied to actual completed terminal')
    return hashes

def verify_diagnostic_final(workspace,plan_sha,observed_sha,provider_sha):
    w,proof=c.root_paths(workspace);expected=c.expected_approval(workspace,plan_sha,observed_sha,provider_sha)
    ap=c.sealed_read(proof/'approval.json',g.MIB);approval_sha=g.sha(ap);g.need(ap==g.canon(expected)+b'\n','rederived exact original admission')
    rraw=c.sealed_read(proof/'result.json',g.MIB);r=g.unique_json(rraw);g.need(rraw==g.canon(r)+b'\n' and rraw==c.sealed_read(w/'finite-batch-return.json',g.MIB),'exact independent actual normal wrapper')
    g.need(set(r)=={'kind','final_event','scope','selection','arms','diagnostic_milestone_hashes','no_performance_claim','expiry_chain','expiry_chain_sha256','expiry_file_sha256','expiry_batch_admission','expiry_finish','plan_sha256','approval_sha256','provider_sha256','prework_observed_sha256','ci'} and r['scope']==c.SCOPE and r['kind']=='finite-write-diagnostic-one-arm-v1' and r['final_event']=='DIAGNOSTIC_ONLY_COMPLETE' and r['no_performance_claim'] is True and r['approval_sha256']==approval_sha and len(r['arms'])==1 and r['selection']['group']=='u-pm','no comparison, exactly one diagnostic')
    for key in ('ci','selection','provider_sha256','plan_sha256','prework_observed_sha256','expiry_chain','expiry_chain_sha256','expiry_file_sha256'):g.need(r[key]==expected[key],'exact diagnostic approval binding')
    g.need(c.expiry_chain(w)==(expected['expiry_chain'],expected['expiry_file_sha256']),'exact seven host/probe records')
    obsraw=c.sealed_read(proof/'arm-0-observed.json',g.MIB);ev=g.unique_json(obsraw);g.need(obsraw==g.canon(ev)+b'\n' and ev==r['arms'][0],'exact observed wrapper')
    braw=c.sealed_read(proof/'batch-attempt.json',4096);br=g.unique_json(braw)
    g.need(braw==g.canon(br)+b'\n' and br=={'kind':'finite-batch-attempt-v1','approval_sha256':approval_sha,'plan_sha256':plan_sha,'provider_sha256':provider_sha,'prework_observed_sha256':observed_sha,'ci':expected['ci'],'expiry_admission':r['expiry_batch_admission'],'expiry_chain_sha256':expected['expiry_chain_sha256']},'exact once-only batch')
    t=r['expiry_batch_admission'];g.need(t==live.evaluate('batch',t['observed_utc_epoch_ns']) and t['observed_utc_epoch_ns']>=expected['expiry_chain'][-1]['observed_utc_epoch_ns'],'batch chronology')
    ai,la,fi=[c.sealed_read(proof/f'arm-0-{s}.json',4096,ev[f'expiry_child_{s}_sha256']) for s in ('attempt','launch','finish')]
    returned=c.sealed_read(proof/'arm-0-normal-return.json',g.MIB,ev['returned_stdout_sha256']);ret=g.unique_json(returned);g.need(returned==g.canon(ret)+b'\n','normal return canonical bytes')
    inner,launch,finish=c.validate_child_expiry_files(0,'U-M-official',expected['ci'],approval_sha,provider_sha,observed_sha,returned,ai,la,fi)
    prev=c.validate_arm_expiry_chain([ev['expiry_admission'],inner,launch,finish,ev['expiry_finish']],t['observed_utc_epoch_ns'])
    v=ev['expiry_validated'];g.need(v==live.evaluate('finish',v['observed_utc_epoch_ns']) and v['observed_utc_epoch_ns']>=prev,'validated after finish')
    directory=w/'finite-arm-0';c.guard_evidence(directory)
    spec=a.Adapter('U-M-official',w,plan_sha,approval_sha,observed_sha,provider_sha);g.need(spec.verify_provenance() is True,'unchanged exact source/ordinary/scope/ELF proof')
    d,res,terminal,marker=oracle.verify_arm(spec,ret,directory,ev['controller_elapsed_s'])
    actual=observed_event(0,'U-M-official',expected,approval_sha,provider_sha,observed_sha,returned,d,res,terminal,marker,ev['controller_elapsed_s'],ev['expiry_admission'],inner,ev['expiry_finish'],launch,finish,v,ai,la,fi)
    g.need(actual==ev and validate_group_arms([actual],['U-M-official']) is True and r['diagnostic_milestone_hashes']==validate_milestones(directory,actual) and {p.name for p in proof.iterdir()}=={'approval.json','batch-attempt.json','result.json','arm-0-attempt.json','arm-0-launch.json','arm-0-finish.json','arm-0-normal-return.json','arm-0-observed.json'},'exact single complete arm and milestone replay')
    out=c.sealed_read(w/'expiry-batch-finish.json',4096);outer=g.unique_json(out);finish=r['expiry_finish'];g.need(out==(c.json.dumps(outer,sort_keys=True)+'\n').encode() and outer==live.evaluate('finish',outer['observed_utc_epoch_ns']) and finish==live.evaluate('finish',finish['observed_utc_epoch_ns']) and v['observed_utc_epoch_ns']<=finish['observed_utc_epoch_ns']<=outer['observed_utc_epoch_ns']<=live.require_live('finish')['observed_utc_epoch_ns'],'exact final/outer actual chronology')
    return True

def execute(workspace,plan_sha,observed_sha,provider_sha):
    batch_expiry=live.require_live('batch')
    w,proof=c.root_paths(workspace);approval=c.expected_approval(w,plan_sha,observed_sha,provider_sha);seq=approval['sequence'];selected=approval['selection'];g.need(selected['group']=='u-pm' and seq==['U-M-official','U-P-official','U-P-official','U-M-official'],'one diagnostic U-M role only')
    g.need(approval['expiry_chain'][-1]['observed_utc_epoch_ns']<=batch_expiry['observed_utc_epoch_ns'],'actual batch after same-job benign proof')
    g.need(not proof.exists() and not proof.is_symlink() and not (w/'finite-exclusive.lock').exists() and all(not (w/f'finite-arm-{i}').exists() for i in range(len(seq))),'fresh one-attempt exact ABBA inventory')
    raw=g.canon(approval)+b'\n';approval_sha=g.sha(raw);proof.mkdir(mode=0o700);c.write_sealed(proof/'approval.json',raw,g.MIB)
    c.write_sealed(proof/'batch-attempt.json',g.canon({'kind':'finite-batch-attempt-v1','approval_sha256':approval_sha,'plan_sha256':plan_sha,'provider_sha256':provider_sha,'prework_observed_sha256':observed_sha,'ci':approval['ci'],'expiry_admission':batch_expiry,'expiry_chain_sha256':approval['expiry_chain_sha256']})+b'\n',4096)
    arms=[];end=time.monotonic()+len(seq)*g.DEADLINE;previous_utc=batch_expiry['observed_utc_epoch_ns']
    for i,mode in enumerate(seq[:1]):
        spec=a.Adapter(mode,w,plan_sha,approval_sha,observed_sha,provider_sha)
        g.need(spec.verify_ordinary_ci() is True and spec.verify_runtime_approval() is True and g.logical_size((w,))<=g.SCRATCH_MAX,'actual gate/source full scratch cap')
        arm_expiry=live.require_live('arm')
        g.need(arm_expiry['observed_utc_epoch_ns']>=previous_utc,'actual UTC nondecreasing before arm')
        t=time.monotonic();remaining=end-t;g.need(remaining>0,'full ABBA deadline')
        cmd=[sys.executable,'-B','/bench-code/arm_runner.py','--workspace',str(w),'--index',str(i),'--plan-sha256',plan_sha,'--approval-sha256',approval_sha,'--prework-observed-sha256',observed_sha,'--provider-sha256',provider_sha]
        env={k:os.environ[k] for k in ('PATH','LANG','LC_ALL','TZ','GITHUB_ACTIONS','GITHUB_RUN_ID','GITHUB_RUN_ATTEMPT','GITHUB_SHA','GITHUB_JOB') if k in os.environ}
        try:child=subprocess.run(cmd,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=min(g.DEADLINE,remaining),check=False)
        except subprocess.TimeoutExpired as exc:
            # Outer process still exists; persist actual timeout even if inner cleanup never returned.
            so,err=exc.stdout or b'',exc.stderr or b''
            g.need(len(so)+len(err)<=g.OUTPUT_MAX,'bounded controller timeout capture')
            record={'kind':'finite-diagnostic-controller-timeout-v1','index':i,'mode':mode,'approval_sha256':approval_sha,'ci':approval['ci'],'timeout_s':exc.timeout,'elapsed_s':time.monotonic()-t,'stdout_bytes':len(so),'stderr_bytes':len(err),'stdout_sha256':g.sha(so),'stderr_sha256':g.sha(err),'no_performance_claim':True}
            c.write_sealed(proof/'diagnostic-controller-timeout.json',g.canon(record)+b'\n',4096)
            raise
        elapsed=time.monotonic()-t
        if child.returncode!=0 or child.stderr:
            g.need(len(child.stdout)+len(child.stderr)<=g.OUTPUT_MAX,'bounded actual controller failure capture')
            for name,data in (('stdout',child.stdout),('stderr',child.stderr)):
                if data:c.write_sealed(proof/('diagnostic-controller-'+name),data,g.OUTPUT_MAX)
            err={'kind':'finite-diagnostic-controller-failure-v1','index':i,'mode':mode,'approval_sha256':approval_sha,'ci':approval['ci'],'returncode':child.returncode,'elapsed_s':elapsed,'stdout_bytes':len(child.stdout),'stderr_bytes':len(child.stderr),'stdout_sha256':g.sha(child.stdout),'stderr_sha256':g.sha(child.stderr),'no_performance_claim':True}
            c.write_sealed(proof/'diagnostic-controller-failure.json',g.canon(err)+b'\n',4096)
        finish_expiry=live.require_live('finish')
        g.need(child.returncode==0 and not child.stderr and 0<len(child.stdout)<=g.MIB and 0<elapsed<g.DEADLINE and time.monotonic()<end,'actual normal bounded independent controller return')
        attempt_raw=c.sealed_read(proof/f'arm-{i}-attempt.json',4096)
        launch_raw=c.sealed_read(proof/f'arm-{i}-launch.json',4096)
        child_finish_raw=c.sealed_read(proof/f'arm-{i}-finish.json',4096)
        inner,launch_expiry,child_finish_expiry=c.validate_child_expiry_files(i,mode,approval['ci'],approval_sha,provider_sha,observed_sha,child.stdout,attempt_raw,launch_raw,child_finish_raw)
        previous_utc=c.validate_arm_expiry_chain([arm_expiry,inner,launch_expiry,child_finish_expiry,finish_expiry],previous_utc)
        ret=g.unique_json(child.stdout);g.need(child.stdout==g.canon(ret)+b'\n','exact canonical actual return')
        c.guard_evidence(w/f'finite-arm-{i}')
        c.write_sealed(proof/f'arm-{i}-normal-return.json',child.stdout,g.MIB)
        d,res,terminal,marker=oracle.verify_arm(spec,ret,w/f'finite-arm-{i}',elapsed)
        validated_expiry=live.require_live('finish')
        g.need(validated_expiry['observed_utc_epoch_ns']>=previous_utc,'actual post-arm validation strictly before expiry')
        previous_utc=validated_expiry['observed_utc_epoch_ns']
        event=observed_event(i,mode,approval,approval_sha,provider_sha,observed_sha,child.stdout,d,res,terminal,marker,elapsed,arm_expiry,inner,finish_expiry,launch_expiry,child_finish_expiry,validated_expiry,attempt_raw,launch_raw,child_finish_raw)
        raw=g.canon(event)+b'\n';path=proof/f'arm-{i}-observed.json';c.write_sealed(path,raw,g.MIB);g.need(g.logical_size((w,))<=g.SCRATCH_MAX,'exact observed receipt, persisted arm and full scratch')
        arms.append(event)
    g.need(validate_group_arms(arms,seq[:1]) is True and len(arms)==1,'exact single diagnostic arm')
    diagnostic_hashes=validate_milestones(w/f'finite-arm-0',arms[0])
    result_expiry=live.require_live('finish')
    g.need(result_expiry['observed_utc_epoch_ns']>=previous_utc,'actual final UTC after last arm')
    result={'kind':'finite-write-diagnostic-one-arm-v1','final_event':'DIAGNOSTIC_ONLY_COMPLETE','scope':c.SCOPE,'selection':selected,'arms':arms,'diagnostic_milestone_hashes':diagnostic_hashes,'no_performance_claim':True,'expiry_chain':approval['expiry_chain'],'expiry_chain_sha256':approval['expiry_chain_sha256'],'expiry_file_sha256':approval['expiry_file_sha256'],'expiry_batch_admission':batch_expiry,'expiry_finish':result_expiry,'plan_sha256':plan_sha,'approval_sha256':approval_sha,'provider_sha256':provider_sha,'prework_observed_sha256':observed_sha,'ci':approval['ci']}
    g.need(live.require_live('finish')['observed_utc_epoch_ns']>=result_expiry['observed_utc_epoch_ns'],'strict actual current UTC before immutable final result')
    raw=g.canon(result)+b'\n';p=proof/'result.json';c.write_sealed(p,raw,g.MIB);g.need(time.monotonic()<end,'exact complete bounded summary')
    sys.stdout.buffer.write(raw);sys.stdout.buffer.flush()
def main():
    p=argparse.ArgumentParser();p.add_argument('--workspace',required=True);p.add_argument('--plan-sha256',required=True);p.add_argument('--prework-observed-sha256',required=True);p.add_argument('--provider-sha256',required=True);a=p.parse_args();execute(a.workspace,a.plan_sha256,a.prework_observed_sha256,a.provider_sha256)
if __name__=='__main__':main()
