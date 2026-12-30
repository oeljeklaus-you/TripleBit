"""One-owner same-graph single-arena feasibility diagnostic (Linux CI only).

This public-fixture runner requires prior observed benign gate proof in the
same job, pinned guard/probe/adapter/runner code, and existing actual build/CI
artifacts. Each native arm is a fresh guarded Python controller. No artifact
retrieval, no build/publish, no automatic retries. The parent launches only
six fixed diagnostic arms under its predetermined conditional schedule. No timing comparison.
"""
from __future__ import annotations
import argparse, io, json, math, os, pathlib, re, stat, subprocess, sys, time, zipfile
import recovery_guard as g
import prework_guard as h
import samegraph_adapter as a
from samegraph_ci_probe_verify import verify_probe
import samegraph_parent_observer as parent_observer

SOURCE_FILES=('same_graph_baseline.cpp','model.py','inputs.json','qualify.py','same-graph-baseline-validation.yml','base-CMakeLists.txt')
MODES=('frozen-off','frozen-on')
SHAPES=('above',)
PIN_ENV={
 'TRIPLEBIT_CI_GUARD_SHA256':'recovery_guard.py',
 'TRIPLEBIT_CI_SG_REVIEWED_PLAN_SHA256':'reviewed-plan.json',
 'TRIPLEBIT_CI_SG_PREWORK_GUARD_SHA256':'prework_guard.py',
 'TRIPLEBIT_CI_SG_PREWORK_LAUNCHER_SHA256':'prework_probe.py',
 'TRIPLEBIT_CI_SG_PREWORK_OBSERVER_SHA256':'observe_prework_probe.py',
 'TRIPLEBIT_CI_SG_PREWORK_SOURCE_SHA256':'benign_prework.cpp',
 'TRIPLEBIT_CI_PROBE_SHA256':'benign_probe.py',
 'TRIPLEBIT_CI_SAMEGRAPH_ADAPTER_SHA256':'samegraph_adapter.py',
 'TRIPLEBIT_CI_SAMEGRAPH_PROBE_VERIFY_SHA256':'samegraph_ci_probe_verify.py',
 'TRIPLEBIT_CI_SAMEGRAPH_RUNNER_SHA256':'samegraph_ci_runner.py',
 'TRIPLEBIT_CI_SAMEGRAPH_PARENT_OBSERVER_SHA256':'samegraph_parent_observer.py',
}
CI_ENV=('GITHUB_RUN_ID','GITHUB_RUN_ATTEMPT','GITHUB_SHA','GITHUB_JOB','GITHUB_ACTIONS')
NEED=g.need
HERE=pathlib.Path(__file__).resolve().parent

def pins():
    for key,name in PIN_ENV.items():
        digest=os.environ.get(key,'')
        NEED(g.shape(digest),'required independently pinned source '+name)
        g.read_regular(HERE/name,g.MIB,digest)
    return {k:os.environ[k] for k in PIN_ENV}

def strict_workspace(arg):
    p=pathlib.Path(arg)
    NEED(p==pathlib.Path('/bench') and p.is_dir() and not p.is_symlink() and p.resolve(strict=True)==p,'canonical existing dedicated CI scratch directory')
    return p

def ci_child_env():
    # No repository tokens, provider credentials, loader overrides or other
    # inherited workflow secrets enter the tightly scoped native process.
    NEED(os.confstr('CS_GNU_LIBC_VERSION')=='glibc 2.41','same Linux runtime glibc 2.41')
    NEED(all(k in os.environ for k in CI_ENV) and os.environ['GITHUB_ACTIONS']=='true','exact standard CI context')
    return {'PATH':'/usr/bin:/bin','LANG':'C.UTF-8','LC_ALL':'C.UTF-8','TZ':'UTC','PYTHONDONTWRITEBYTECODE':'1',**{k:os.environ[k] for k in CI_ENV},**pins(),'TRIPLEBIT_CI_SG_PREWORK_OBSERVED_SHA256':os.environ['TRIPLEBIT_CI_SG_PREWORK_OBSERVED_SHA256']}

def regular_empty(path):
    fd=os.open(path,os.O_RDONLY|os.O_CLOEXEC|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
      s=os.fstat(fd); NEED(stat.S_ISREG(s.st_mode) and s.st_size==0 and os.read(fd,1)==b'','exact empty regular file')
      t=os.fstat(fd); NEED((s.st_dev,s.st_ino,s.st_size,s.st_ctime_ns,s.st_mtime_ns)==(t.st_dev,t.st_ino,t.st_size,t.st_ctime_ns,t.st_mtime_ns),'stable empty regular file')
    finally: os.close(fd)

def setup_source(workspace):
    root=workspace/'samegraph-source';root.mkdir(mode=0o700);(root/'source').mkdir(mode=0o700)
    packaged=HERE/'source'
    for name in SOURCE_FILES:
        g.write_new(root/'source'/name,g.read_regular(packaged/'source'/name,g.MIB,a.SRC[name][1]))
    g.write_new(root/'lineage.json',g.read_regular(packaged/'lineage.json',g.MIB,a.LINEAGE_SHA))
    g.write_new(root/'ordinary-actual-green.json',g.read_regular(packaged/'ordinary-actual-green.json',g.MIB,a.ORDINARY_SHA))
    a.verify_ordinary_pin(root/'ordinary-actual-green.json',a.ORDINARY_SHA)
    return root

def materialize(workspace,archive,source):
    raw=g.read_regular(pathlib.Path(archive),32*g.MIB,a.ZIP_SHA);NEED(len(raw)==a.ZIP_SIZE,'exact provider archive size')
    root=workspace/'samegraph-artifact';root.mkdir(mode=0o700)
    expect={**{k:(v['sha256'],v['size']) for k,v in a.BINARIES.items()},'manifest.json':(a.MANIFEST_SHA,None),'SHA256SUMS':(a.SUMS_SHA,None)}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        NEED(len(z.infolist())==len(expect) and set(z.namelist())==set(expect),'exact flat member inventory')
        for info in z.infolist():
            name=info.filename; digest,size=expect[name]
            NEED(not info.is_dir() and not stat.S_ISLNK(info.external_attr>>16) and not info.flag_bits&1 and 0<info.file_size<=16*g.MIB and (size is None or info.file_size==size),'bounded regular exact artifact member')
            data=z.read(info);NEED(g.sha(data)==digest and len(data)==info.file_size,'exact member bytes and digest')
            g.write_new(root/name,data)
            if name in a.BINARIES: os.chmod(root/name,0o700)
    g.write_new(root/'artifact.zip',raw)
    a.check_artifact(root,a.validate_source(source))
    return root

def actual_approval(workspace,source,probe):
    observed=verify_probe(workspace)
    NEED(observed==probe,'same unchanged separately observed job gate')
    record={
      'kind':'samegraph-prework-single-arena-ci-reviewed-observation-v1','guard_sha256':os.environ['TRIPLEBIT_CI_GUARD_SHA256'],'prework_guard_sha256':a.PREWORK_GUARD_SHA,'plan_sha256':a.verify_reviewed_plan(),
      'adapter_sha256':os.environ['TRIPLEBIT_CI_SAMEGRAPH_ADAPTER_SHA256'],
      'runner_sha256':os.environ['TRIPLEBIT_CI_SAMEGRAPH_RUNNER_SHA256'],'parent_observer_sha256':os.environ['TRIPLEBIT_CI_SAMEGRAPH_PARENT_OBSERVER_SHA256'],
      'ordinary_sha256':a.ORDINARY_SHA,'manifest_sha256':a.MANIFEST_SHA,
      'scope':a.DIAG_SCOPE,'allocator':a.DIAG_ALLOCATOR,'diagnostic_schedule':a.DIAG_SCHEDULE,
      'probe_observation_sha256':observed['observation_sha256'],
      'probe_terminal_sha256':observed['terminal_sha256'],
      'probe_completion_sha256':observed['completion_candidate_sha256'],
      'prework_probe_observation_sha256':observed['prework_observation_sha256'],'prework_probe_terminal_sha256':observed['prework_terminal_sha256'],'prework_probe_completion_sha256':observed['prework_completion_sha256'],'prework_probe_evidence_sha256':observed['prework_evidence_sha256'],
      'ci':observed['ci']}
    dst=source/'samegraph-ci-admission.json';raw=g.canon(record)+b'\n';g.write_new(dst,raw)
    NEED(g.read_regular(dst,g.MIB,g.sha(raw))==raw,'immutable actual same-job admission record')
    return g.sha(raw)

def task_key(mode,shape,kind,n,occurrence=1):
    return f'{shape}-{kind}-n{n}-{mode}-a{occurrence}'

def schedule():
    # Distinct fixed feasibility schedule. Both fresh above typed controls
    # precede OFF/ON N4. Both N4 positive completions must precede N8.
    # No repeat, no old failed throughput baseline, no replay/ratio claim.
    return [(m,'above','controls',1,1) for m in MODES]+[(m,'above','grid',n,1) for n in (4,8) for m in MODES]

def completed_names(results):
    names=[]
    for p in sorted(results.iterdir()):
       NEED(p.is_dir() and not p.is_symlink() and (p/'samegraph-observed-completion.json').is_file(),'all prior arms must be positively observed complete')
       names.append(p.name)
    return names

def previous_attested(path):
    att=path/'samegraph-observed-completion.json';raw=g.read_regular(att,g.MIB)
    return path,att,g.sha(raw)

def prior_for(workspace,mode,shape,kind,n):
    result_root=workspace/'samegraph-results'
    control=None;anchor=None
    if kind!='controls': control=previous_attested(result_root/task_key(mode,shape,'controls',1))
    NEED(kind in ('controls','grid'),'only distinct feasibility arms')
    return control,anchor

def task_from_json(raw):
    x=g.unique_json(raw); NEED(type(x) is list and len(x)==5 and type(x[3]) is int and type(x[4]) is int and tuple(x) in schedule(),'fixed predeclared arm')
    return tuple(x)

def controller(workspace,arm_key,approval_sha):
    """Invoked by parent in a fresh Python process; one guarded native arm."""
    pins();a.verify_reviewed_plan();verify_probe(workspace)
    NEED(g.shape(approval_sha),'admission digest')
    mode,shape,kind,n,occurrence=arm_key
    root=workspace/'samegraph-results'
    target=root/task_key(*arm_key)
    prior=completed_names(root)
    expected=[task_key(*t) for t in schedule()[:schedule().index(arm_key)]]
    NEED(set(prior)==set(expected),'precise sequence: no missing, repeated or post-HOLD arm')
    NEED(not target.exists() and not target.is_symlink(),'fresh arm output')
    controls,anchor=prior_for(workspace,mode,shape,kind,n)
    source=workspace/'samegraph-source';artifact=workspace/'samegraph-artifact'
    if kind=='grid' and n==8:
        # N8 is admitted only after both actual same-job, same-allocator N4
        # arms were positively observed with exact full semantic receipts.
        # No historical default-allocator or incomplete HOLD can serve here.
        m=a.load_model(source,'above');a.fixture_check(m,a.validate_source(source),'above')
        for n4mode in MODES:
            d,att,digest=previous_attested(root/task_key(n4mode,'above','grid',4))
            raw,actual=a.prior_arm(d,att,digest,n4mode,'above','grid',4,a.ORDINARY_SHA,approval_sha)
            verified=a.grid(m,4,raw)
            NEED(verified['verified'] is True and verified['counts']['accepted']==128 and all(verified[k]==actual[k] for k in ('counts','accepted_ids','expected_final_bag_sha256','raw_attempts')),'actual complete prior same-arena N4 semantic feasibility')
    spec=a.Adapter(mode,shape,kind,n,artifact,source,source/'ordinary-actual-green.json',a.ORDINARY_SHA,source/'samegraph-ci-admission.json',approval_sha,control=controls,anchor=anchor,probe_workspace=workspace,additional_roots=tuple(root/p for p in prior))
    terminal=h.run_prework_arm(workspace,target,spec,workspace/'samegraph-exclusive.lock')
    # Parent independently records the actual return and reviews all files.
    print(g.canon(terminal).decode('ascii'),flush=True)
    return 0 if terminal.get('final_event')=='PASS' else 2

def observe_arm(workspace,arm_key,approval_sha,completed,actual_elapsed):
    mode,shape,kind,n,occurrence=arm_key;target=workspace/'samegraph-results'/task_key(*arm_key)
    # Fresh controller result alone cannot authorize next arm: independently
    # verify normal process exit and exact provisional files and receipt bytes.
    NEED(completed.returncode==0 and not completed.stderr and 0<len(completed.stdout)<=8*g.MIB and completed.stdout.endswith(b'\n') and completed.stdout.count(b'\n')==1,'actual normal controller return')
    returned=g.unique_json(completed.stdout)
    NEED(returned.get('final_event')=='PASS','actual returned PASS')
    raw=g.read_regular(target/'terminal.json',g.MIB);disk=g.unique_json(raw)
    NEED(g.canon({**returned,'final_event':'PASS_PENDING_COMPLETION_MARKER'})+b'\n'==raw,'exact returned and persisted provisional terminal')
    marker=g.read_regular(target/'completion.json',4096)
    NEED(g.unique_json(marker)=={'kind':'new-guard-completion-candidate-v1','terminal_sha256':g.sha(raw),'completion_candidate':True},'exact provisional completion')
    NEED(disk.get('failure') is None and disk.get('child_reaped') is True and disk.get('remaining_owned_children')==[] and disk.get('cleanup_errors')==[] and disk.get('exitcode')==0 and disk.get('phase')=='pass','actual exact cleanup and successful native exit')
    NEED(0<disk['elapsed_s']<g.DEADLINE and 0<disk['peak_aggregate_rss']<=g.RSS_MAX and disk['workspace_free_min']>=g.WORK_MIN and disk['tmp_free_min']>=g.TMP_MIN and 0<=disk['scratch_peak']<=g.SCRATCH_MAX,'actual unchanged resource bounds')
    NEED(len(disk['quiet_cpu_samples'])==5 and all(type(v) in (int,float) and 0<=v<=25 for v in disk['quiet_cpu_samples']),'exact five quiet samples')
    ready,exe=disk['positive_preexec'],disk['positive_exec']
    NEED(type(ready) is dict and type(exe) is dict and ready['identity']==exe['identity'] and ready['limits']==exe['limits']==[g.AS_SOFT,g.AS_HARD] and ready['pidfd_positive'] is True and exe['pidfd_positive'] is True and exe['exec_status_eof'] is True,'positive PIDFD/preexec/exec identity')
    rfd=ready['expected_fds'];efd=exe['expected_fds'];ident=ready['identity']
    st=(workspace/'samegraph-artifact'/a.MODES[mode]).stat()
    NEED(set(ident)=={'pid','start','sid','pgid','dev','ino'} and ident['pid']>0 and ident['start']>0 and ident['sid']==ident['pgid']==ident['pid'] and (ident['dev'],ident['ino'])==(st.st_dev,st.st_ino) and exe['actual_exe']==[st.st_dev,st.st_ino] and g.shape(ready['ready_frame_sha256']),'same positively observed source inode/session')
    NEED(rfd==ready['observed_fds'] and efd==exe['observed_fds'] and len(rfd)==6 and set(efd)=={'0','1','2'} and efd=={k:rfd[k] for k in ('0','1','2')},'positive complete FD maps')
    NEED(all(re.fullmatch(r'0|[1-9][0-9]*',k) is not None and type(v) is list and len(v)==4 and all(type(z) is int and z>=0 for z in v) for k,v in rfd.items()),'canonical recorded fd identities')
    extra=[v for k,v in rfd.items() if k not in ('0','1','2')]
    NEED(sum(v[:2]==[st.st_dev,st.st_ino] and v[2:]==[stat.S_IFREG,os.O_CLOEXEC] for v in extra)==1 and all(v[3]==os.O_CLOEXEC for v in extra) and all(v[3]==0 for v in efd.values()),'exact pinned executable fd and close-on-exec readback')
    NEED(a.verify_exit_race_terminal(disk),'independent strict explicit normal-exit or recovered race evidence')
    stdout=g.read_regular(target/'native.stdout',g.OUTPUT_MAX,disk['stdout_sha256']);regular_empty(target/'native.stderr')
    NEED(h.validate_completion(returned,raw,marker,stdout,b'',a.empty_capture(target/'gate-status.partial'),actual_elapsed)==disk,'independent exact SG prework live proof and actual normal return')
    NEED(disk['stderr_sha256']==g.sha(b'') and disk['stdout_bytes']==len(stdout) and disk['stderr_bytes']==0,'exact actual raw output')
    # Re-run adapter receipt oracle independently in the parent (not native).
    control,anchor=prior_for(workspace,mode,shape,kind,n)
    source=workspace/'samegraph-source';artifact=workspace/'samegraph-artifact'
    spec=a.Adapter(mode,shape,kind,n,artifact,source,source/'ordinary-actual-green.json',a.ORDINARY_SHA,source/'samegraph-ci-admission.json',approval_sha,control=control,anchor=anchor,probe_workspace=workspace)
    NEED(spec.verify_ordinary_ci() is True and spec.verify_runtime_approval() is True and spec.verify_provenance() is True,'independent actual context/readback')
    result=spec.verify_receipts(stdout,b'')
    NEED(g.canon(result)==g.canon(disk['result']),'independent exact receipt/result equality')
    att={'kind':'samegraph-prework-single-arena-ci-observed-completion-v1','returned_pass_observed':True,'terminal_sha256':g.sha(raw),'completion_sha256':g.sha(marker),'stdout_sha256':g.sha(stdout),'stderr_sha256':g.sha(b''),'source':a.S,'mode':mode,'shape':shape,'workload':kind,'n':n,'ordinary_sha256':a.ORDINARY_SHA,'approval_sha256':approval_sha,'allocator':a.DIAG_ALLOCATOR,'diagnostic_schedule':a.DIAG_SCHEDULE}
    ar=g.canon(att)+b'\n';g.write_new(target/'samegraph-observed-completion.json',ar)
    check=a.prior_arm(target,target/'samegraph-observed-completion.json',g.sha(ar),mode,shape,kind,n,a.ORDINARY_SHA,approval_sha)
    NEED(check[0]==a.body_only(stdout) and g.canon(check[1])==g.canon(result),'positive actual attestation readback')
    return result,disk

def summaries(results,stage):
    need_count={'N4-both':4,'N8-both':6}
    NEED(stage in need_count and len(results)==need_count[stage] and [x[0] for x in results]==schedule()[:need_count[stage]],'exact predeclared completed feasibility prefix')
    rows=[]
    for key,result,disk,telemetry in results:
        mode,shape,kind,n,occ=key
        NEED(result['verified'] is True and result['allocator']==a.DIAG_ALLOCATOR and result['diagnostic_schedule']==a.DIAG_SCHEDULE and telemetry['allocator_requested']==a.DIAG_ALLOCATOR and telemetry['native_live_allocator_env_mismatch'] is False,'exact approved diagnostic identity and no observed environment mismatch')
        row={'mode':mode,'shape':shape,'kind':kind,'n':n,'occurrence':occ,'allocator':a.DIAG_ALLOCATOR,'peak_aggregate_rss_bytes':disk['peak_aggregate_rss'],'parent_memory_observation':telemetry}
        if kind=='controls':
            row.update(typed_outcomes=result['control_outcomes'])
        else:
            NEED(result['offered']==512 and result['counts']['accepted']==512//n and len(result['accepted_ids'])==512//n and result.get('expected_final_bag_sha256') is not None,'actual exact old/new and accepted script evidence')
            row.update(offered=result['offered'],status_counts=result['counts'],oom_count=0,accepted_ids=result['accepted_ids'],expected_final_bag_sha256=result['expected_final_bag_sha256'],raw_work_wall_ns=result['raw_wall_ns'],observed_offers_per_s=result['offered_per_s'],observed_successful_commits_per_s=result['accepted_per_s'],all_offered_api_ns=result['all_offered'],successful_commit_api_ns=result['success_only'],successful_commits_exact=512//n,metric_scope='one historical owner; independent arm descriptions only, no ratios or multiwriter claim')
        rows.append(row)
    return {'kind':'samegraph-prework-single-arena-feasibility-v1','stage':stage,'scope':a.DIAG_SCOPE,'allocator':a.DIAG_ALLOCATOR,'diagnostic_schedule':a.DIAG_SCHEDULE,'physical_or_virtual_cause_proven':False,'full_schedule_complete':stage=='N8-both','comparison_allowed':False,'timing_claim_allowed':False,'rows':rows}

def persist_parent_observation(workspace,key,collector):
    target=workspace/'samegraph-results'/task_key(*key)
    terminal=None
    tp=target/'terminal.json'
    if tp.is_file() and not tp.is_symlink():
        terminal=g.unique_json(g.read_regular(tp,g.MIB))
    record=collector.report(terminal)
    if target.is_dir() and not target.is_symlink():
        raw=g.canon(record)+b'\n';g.write_new(target/'parent-memory-observation.json',raw)
        NEED(g.read_regular(target/'parent-memory-observation.json',g.MIB,g.sha(raw))==raw,'exact readback optional outer-parent diagnostics')
    return record

def write_summary(workspace,rows,stage):
    out=summaries(rows,stage);raw=g.canon(out)+b'\n'
    name='samegraph-n4-feasibility.json' if stage=='N4-both' else 'samegraph-complete-summary.json'
    g.write_new(workspace/name,raw)
    NEED(g.read_regular(workspace/name,g.MIB,g.sha(raw))==raw,'exact diagnostic-only summary readback')
    print('SAMEGRAPH_FEASIBILITY '+stage+' '+g.sha(raw),flush=True)


def run(workspace,archive):
    pins();a.verify_reviewed_plan();env=ci_child_env();probe=verify_probe(workspace)
    archive=pathlib.Path(archive)
    NEED(archive==pathlib.Path('/bench-input/samegraph.zip') and archive.resolve(strict=True)==archive and os.statvfs(archive.parent).f_flag&os.ST_RDONLY,'fixed existing original provider ZIP read-only mount')
    NEED({p.name for p in workspace.iterdir()}=={'prework-probe-proof','prework-probe-run1','prework-probe-exclusive.lock','prework-probe-observed.json','prework-observer-normal-return.json','prework-benign-input'},'exact dedicated scratch inventory before workload')
    NEED(not any((workspace/n).exists() or (workspace/n).is_symlink() for n in ('samegraph-source','samegraph-artifact','samegraph-results','samegraph-complete-summary.json','samegraph-n4-feasibility.json','samegraph-run-hold.json')),'fresh one-schedule workspace')
    source=setup_source(workspace); materialize(workspace,archive,source);approval=actual_approval(workspace,source,probe)
    (workspace/'samegraph-results').mkdir(mode=0o700);rows=[]
    for key in schedule():
        text=g.canon(list(key)).decode('ascii')
        print('ARM_BEGIN '+task_key(*key),flush=True)
        args=[sys.executable,'-B',str(HERE/'samegraph_ci_runner.py'),'--workspace',str(workspace),'--controller-arm',text,'--approval-sha256',approval]
        start=time.monotonic()
        completed,collector=parent_observer.capture(args,env,workspace,workspace/'samegraph-artifact'/a.MODES[key[0]])
        actual_elapsed=time.monotonic()-start;NEED(0<actual_elapsed<180,'whole observed controller arm within same 180s ceiling')
        telemetry=persist_parent_observation(workspace,key,collector)
        # Native failure or positive live allocator-env mismatch always stops.
        # Lack of optional samples is not claimed as evidence or used to
        # override the exact guard's independent normal-return requirement.
        if completed.returncode!=0 or telemetry['native_live_allocator_env_mismatch']:
            raw={'kind':'samegraph-prework-single-arena-diag-arm-hold-v1','arm':task_key(*key),'allocator':a.DIAG_ALLOCATOR,'diagnostic_schedule':a.DIAG_SCHEDULE,'returncode':completed.returncode,'controller_stdout_sha256':g.sha(completed.stdout),'controller_stderr_sha256':g.sha(completed.stderr),'completed_prior_arms':len(rows),'parent_memory_observation':telemetry,'comparison_allowed':False,'performance_claim_allowed':False}
            target=workspace/'samegraph-results'/task_key(*key)
            tp=target/'terminal.json'
            raw['partial_grid_receipts']=None
            if key[2]=='grid' and tp.is_file() and not tp.is_symlink():
                # Diagnostic only. Raw partial body is never PASS, no speed ratio.
                try:
                    t=g.unique_json(g.read_regular(tp,g.MIB));out=g.read_regular(target/'native.stdout',g.OUTPUT_MAX,t['stdout_sha256']);err=g.read_regular(target/'native.stderr',g.OUTPUT_MAX,t['stderr_sha256'])
                    NEED(t.get('positive_exec') and t.get('positive_prework') and t['positive_prework'].get('grant_written_bytes')==1 and t['positive_prework'].get('writer_closed') is True and t['child_reaped'] is True and t['exitcode']==1 and t['stdout_bytes']==len(out) and t['stderr_bytes']==len(err),'actual caught product HOLD after recorded positive grant only')
                    m=a.load_model(source,'above');a.fixture_check(m,a.validate_source(source),'above')
                    partial=a.typed_grid_failure(a.body_only(out,err),err,m,key[3])
                    if partial is not None:raw['partial_grid_receipts']={**partial,'timing_claim_allowed':False,'exact_final_bag_verified':False,'partial_only':True}
                except (g.Hold,ValueError,KeyError,OSError):pass
            g.write_new(workspace/'samegraph-run-hold.json',g.canon(raw)+b'\n')
            raise g.Hold('diagnostic arm HOLD; no next arm')
        result,disk=observe_arm(workspace,key,approval,completed,actual_elapsed)
        print('ARM_OBSERVED '+task_key(*key),flush=True)
        rows.append((key,result,disk,telemetry))
        if len(rows)==4:write_summary(workspace,rows,'N4-both')
    NEED(len(rows)==len(schedule())==6,'complete distinct conditional schedule')
    write_summary(workspace,rows,'N8-both')
    return 0

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--workspace',required=True);p.add_argument('--archive');p.add_argument('--controller-arm');p.add_argument('--approval-sha256')
    opts=p.parse_args();workspace=strict_workspace(opts.workspace)
    if opts.controller_arm is None:
       NEED(opts.archive is not None and opts.approval_sha256 is None,'exact parent invocation')
       return run(workspace,opts.archive)
    NEED(opts.archive is None and opts.approval_sha256 is not None,'exact controller invocation')
    return controller(workspace,task_from_json(opts.controller_arm.encode()),opts.approval_sha256)

if __name__=='__main__':sys.exit(main())
