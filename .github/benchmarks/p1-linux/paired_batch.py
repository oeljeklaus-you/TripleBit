"""Observe exactly four fresh guarded processes in matched OFF/ON/ON/OFF order."""
from __future__ import annotations
import argparse, errno, hashlib, importlib, json, math, os, pathlib, select, stat, subprocess, sys, time
import recovery_guard as g
import ci_admission as c
NEED=g.need
def read_native(path,limit):
    fd=os.open(path,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW)
    with os.fdopen(fd,'rb') as f:
        a=os.fstat(f.fileno());NEED(stat.S_ISREG(a.st_mode) and 0<=a.st_size<=limit,'bounded native file')
        data=f.read(limit+1);b=os.fstat(f.fileno())
        NEED(len(data)==a.st_size and all(getattr(a,n)==getattr(b,n) for n in ('st_size','st_dev','st_ino','st_mtime_ns','st_ctime_ns')),'stable exact native bytes')
        return data
def verify_exit_race(d,ready,exe,stdout,stderr,gate):
    # Independently bind the narrow race exception to the already verified
    # live identity and the exact native capture. Never accept a missing proof.
    q=d['exit_race'];NEED(q is None or (type(q) is dict and set(q)=={'exception','identity_before_missing','phase','pidfd_number','pidfd_fdinfo','pidfd_poll_events','pidfd_initial_poll_events','pidfd_wait_reason','pidfd_wait_ms','pidfd_wait_start_elapsed_s','pidfd_wait_elapsed_s','pidfd_fdinfo_before_wait','pidfd_fdinfo_after_ready','waited_pid','wait_status','remaining_owned_children','drained_eof','stdout_sha256','stderr_sha256','status_sha256','stdout_bytes','stderr_bytes','post_reap_sample','complete'}),'explicit null or strict complete exit-race schema')
    if q is None:return
    ident=ready['identity']
    NEED(q['complete'] is True and exe['identity']==ident and ready['pidfd_positive'] is True and exe['pidfd_positive'] is True and exe['exec_status_eof'] is True,'race follows exact positive live exec')
    NEED(q['identity_before_missing']==ident and type(q['waited_pid']) is int and q['waited_pid']==ident['pid'] and type(q['wait_status']) is int and q['wait_status']==0 and d['child_reaped'] is True and d['exitcode']==0,'race exact same child waitpid zero')
    NEED(q['remaining_owned_children']==[] and d['remaining_owned_children']==[] and d['cleanup_errors']==[] and d['cleanup_oserrors']==[],'race confirmed empty cleanup')
    NEED(q['stdout_sha256']==g.sha(stdout) and q['stderr_sha256']==g.sha(stderr) and q['status_sha256']==g.sha(gate) and type(q['stdout_bytes']) is int and q['stdout_bytes']==len(stdout) and type(q['stderr_bytes']) is int and q['stderr_bytes']==len(stderr),'race exact drained native output proof')
    pid=ident['pid'];ex=q['exception']
    NEED(q['phase']=='executed' and type(ex) is dict and ex=={'errno':errno.ENOENT,'path':f'/proc/{pid}/exe','type':'FileNotFoundError'} and type(ex['errno']) is int,'only exact post-exec proc exe ENOENT')
    fd=q['pidfd_number'];info=q['pidfd_fdinfo'];events=q['pidfd_poll_events']
    NEED(type(fd) is int and fd>=0 and type(info) is str and info.isascii() and 0<len(info)<=65536 and '\0' not in info,'exact bounded same PIDFD evidence')
    matches=[line.split() for line in info.splitlines() if line.startswith('Pid:')]
    NEED(matches==[['Pid:',str(pid)]] and events==[[fd,select.POLLIN]] and type(events[0][0]) is int and type(events[0][1]) is int,'same PIDFD readable before exact waitpid')
    initial=q['pidfd_initial_poll_events'];why=q['pidfd_wait_reason'];ms=q['pidfd_wait_ms'];start=q['pidfd_wait_start_elapsed_s'];spent=q['pidfd_wait_elapsed_s']
    NEED(type(initial) is list and (initial==[] or initial==[[fd,select.POLLIN]]) and (not initial or type(initial[0][0]) is int and type(initial[0][1]) is int),'only initial empty or exact same PIDFD POLLIN')
    NEED(q['pidfd_fdinfo_after_ready']==info and type(q['pidfd_fdinfo_after_ready']) is str,'same bounded PIDFD identity after readiness before waitpid')
    NEED(type(ms) is int and type(spent) in (int,float) and math.isfinite(spent),'exact bounded wait record')
    cutoff=g.DEADLINE-g.CLEANUP_RESERVE
    if initial:
        NEED(why=='immediate-ready' and ms==0 and start is None and spent==0 and q['pidfd_fdinfo_before_wait'] is None,'no readiness wait after immediate POLLIN')
    else:
        NEED(why=='exe-enoent-before-pidfd-ready' and type(start) in (int,float) and math.isfinite(start) and 0<=start<cutoff and q['pidfd_fdinfo_before_wait']==info and type(q['pidfd_fdinfo_before_wait']) is str,'single narrow readiness wait on same pre-wait PIDFD')
        NEED(1<=ms<=50 and ms==min(50,math.floor((cutoff-start)*1000)) and 0<spent<=ms/1000 and start+spent<cutoff,'single measured wait within 50ms and unchanged reserve')
    NEED(q['drained_eof']==['status','stderr','stdout'] and gate==b'' and q['status_sha256']==g.sha(b''),'fully drained native descriptors with no exec error')
    x=q['post_reap_sample'];NEED(type(x) is dict and set(x)=={'elapsed_s','rss','workspace','tmp','scratch'},'exact post-reap resource sample')
    NEED(type(x['elapsed_s']) in (int,float) and math.isfinite(x['elapsed_s']) and 0<=x['elapsed_s']<g.DEADLINE-g.CLEANUP_RESERVE and x['elapsed_s']<=d['elapsed_s']<g.DEADLINE,'post-reap sample within unchanged deadline and reserve')
    NEED(bool(initial) or start+spent<=x['elapsed_s'],'bounded readiness wait completed before post-reap sample')
    NEED(all(type(x[k]) is int for k in ('rss','workspace','tmp','scratch')) and 0<x['rss']<=d['peak_aggregate_rss']<=g.RSS_MAX and x['workspace']>=d['workspace_free_min']>=g.WORK_MIN and x['tmp']>=d['tmp_free_min']>=g.TMP_MIN and 0<=x['scratch']<=d['scratch_peak']<=g.SCRATCH_MAX,'post-reap sample independently inside original resource bounds')
def verify_arm(a,spec,ret,out,elapsed):
    NEED(type(ret) is dict and ret.get('final_event')=='PASS' and 0<elapsed<g.DEADLINE,'actual bounded result')
    raw=g.read_regular(out/'terminal.json',g.MIB);marker=g.read_regular(out/'completion.json',4096);d=g.unique_json(raw)
    NEED(raw==g.canon({**ret,'final_event':'PASS_PENDING_COMPLETION_MARKER'})+b'\n' and marker==g.canon({'kind':'new-guard-completion-candidate-v1','terminal_sha256':g.sha(raw),'completion_candidate':True})+b'\n','exact disk candidate and returned evidence')
    NEED(d['kind']=='new-guard-recovery-candidate-v1' and d['original_guard_recovered'] is False and d['scope']==spec.scope and d['phase']=='pass' and d['failure'] is None and d['cleanup_errors']==[] and d['remaining_owned_children']==[] and d['child_reaped'] is True and d['exitcode']==0 and d['typed_native_failure'] is None,'actual complete normal validated arm and cleanup')
    NEED(d.get('exit_readiness_revision')=='pidfd-single-bounded-wait-v3' and 'exit_race' in d and 'failure_oserror' in d and 'cleanup_oserrors' in d and d['failure_oserror'] is None and d['cleanup_oserrors']==[],'explicit v3 corrected terminal fields and no OS error')
    NEED(g.exit_race_terminal(d) is True,'exact corrected exit-race terminal proof')
    NEED(len(d['quiet_cpu_samples'])==5 and all(type(v) in (float,int) and math.isfinite(v) and 0<=v<=25 for v in d['quiet_cpu_samples']),'exact five quiet samples')
    NEED(0<d['elapsed_s']<g.DEADLINE and 0<d['peak_aggregate_rss']<=g.RSS_MAX and d['workspace_free_min']>=g.WORK_MIN and d['tmp_free_min']>=g.TMP_MIN and 0<=d['scratch_peak']<=g.SCRATCH_MAX,'actual unchanged resource evidence')
    ready=d['positive_preexec'];exe=d['positive_exec'];ident=ready['identity'];st=spec.binary.stat()
    NEED(ident==exe['identity'] and ident['sid']==ident['pgid']==ident['pid']>0 and ident['start']>0 and (ident['dev'],ident['ino'])==(st.st_dev,st.st_ino) and exe['actual_exe']==[st.st_dev,st.st_ino],'actual exact pinned native inode/process')
    NEED(ready['limits']==exe['limits']==[g.AS_SOFT,g.AS_HARD] and ready['pidfd_positive'] is True and exe['pidfd_positive'] is True and exe['exec_status_eof'] is True and g.shape(ready['ready_frame_sha256']),'positive exact limits, PIDFD and exec')
    pre=ready['expected_fds'];post=exe['expected_fds'];NEED(pre==ready['observed_fds'] and post==exe['observed_fds'] and len(pre)==6 and set(post)=={'0','1','2'} and post=={k:pre[k] for k in post},'positive complete descriptor evidence')
    extra={k:v for k,v in pre.items() if k not in post};pinned=[v for v in extra.values() if v[:2]==[st.st_dev,st.st_ino]]
    NEED(len(pinned)==1 and pinned[0][2:]==[stat.S_IFREG,os.O_CLOEXEC] and all(v[3]==os.O_CLOEXEC for v in extra.values()) and all(v[3]==0 for v in post.values()),'pinned descriptor and close-on-exec')
    stdout=read_native(out/'native.stdout',g.OUTPUT_MAX);stderr=read_native(out/'native.stderr',g.OUTPUT_MAX);gate=read_native(out/'gate-status.partial',g.OUTPUT_MAX)
    NEED(not stderr and not gate and len(stdout)==d['stdout_bytes']>0 and d['stderr_bytes']==0 and g.sha(stdout)==d['stdout_sha256'] and g.sha(stderr)==d['stderr_sha256'] and g.sha(gate)==d['gate_status_sha256'],'exact bounded native output')
    result=g.unique_json(g.canon(a.verify_receipts(stdout,stderr)))
    NEED(result==d['result'] and result['verified'] is True and result['validated']==512 and result['triple_edits']==1024 and result['lane_versions']==[160]*4,'independent strict receipt oracle')
    verify_exit_race(d,ready,exe,stdout,stderr,gate)
    return d,result,g.sha(raw),g.sha(marker)
def summary(lane,arms):
    NEED(len(arms)==4 and [a['mode'] for a in arms]==c.SEQUENCE,'complete fixed ABBA')
    epochs=[tuple(e) for a in arms for e in a['result']['lane_epochs']];NEED(len(epochs)==16 and len(set(epochs))==16 and all(any(e) for e in epochs),'distinct nonzero lane epochs across all arms')
    pairs=[]
    for off,on in ((arms[0],arms[1]),(arms[3],arms[2])):
        o,n=off['result'],on['result'];pairs.append({'off_arm':off['index'],'on_arm':on['index'],'throughput_ratio_on_over_off':n['commits_per_second']/o['commits_per_second'],'p50_ratio_on_over_off':n['api_ns']['p50_ns']/o['api_ns']['p50_ns'],'p95_ratio_on_over_off':n['api_ns']['p95_ns']/o['api_ns']['p95_ns'],'p99_ratio_on_over_off':n['api_ns']['p99_ns']/o['api_ns']['p99_ns'],'aggregate_peak_rss_ratio_on_over_off':on['peak_aggregate_rss']/off['peak_aggregate_rss']})
    return {'kind':'paired-ci-benchmark-v1','final_event':'ABBA_PASS','lane':lane,'scope':'four independent volatile graphs, existing-ID edits; not same-graph concurrent writers, not durable or query throughput','arms':arms,'pairs':pairs,'interpretation':'two matched synthetic repetitions, observed sample percentiles only; memory is supervisor plus native peak RSS, no universal claim'}
def execute(workspace,lane,plan_sha,observed_sha):
    work,proof=c.root_paths(workspace,lane);a=importlib.import_module(lane+'_adapter')
    # No workload can be admitted without the externally supplied source plan
    # and actual same-job independent observer record from a normal launcher.
    approval=c.expected_approval(work,lane,plan_sha,observed_sha,a.PAIR,a.PROVIDER_SHA,a.RUNTIME_SCOPE)
    NEED(not proof.exists() and not proof.is_symlink() and all(not (work/f'{lane}-arm-{i}').exists() for i in range(4)) and not (work/f'{lane}-exclusive.lock').exists(),'fresh no-retry batch inventory')
    approval_bytes=g.canon(approval)+b'\n';approval_sha=g.sha(approval_bytes)
    proof.mkdir(mode=0o700);g.write_new(proof/'approval.json',approval_bytes);g.read_regular(proof/'approval.json',g.MIB,approval_sha)
    g.write_new(proof/'batch-attempt.json',g.canon({'kind':'paired-ci-batch-attempt-v1','lane':lane,'approval_sha256':approval_sha,'plan_sha256':plan_sha,'probe_observed_sha256':observed_sha,'ci':approval['ci']})+b'\n')
    arms=[];started=time.monotonic();end=started+4*g.DEADLINE
    for i,mode in enumerate(c.SEQUENCE):
        spec=a.Adapter(mode,work,plan_sha,approval_sha,observed_sha)
        NEED(spec.verify_ordinary_ci() is True and spec.verify_runtime_approval() is True,'exact actual prior CI and admission')
        # The full dedicated scratch includes all prior arms and probe evidence.
        NEED(g.logical_size((work,))<=g.SCRATCH_MAX,'whole batch scratch limit')
        t=time.monotonic();remaining=end-t;NEED(remaining>0,'bounded full ABBA')
        cmd=[sys.executable,'-B','/bench-code/arm_runner.py','--workspace',str(work),'--lane',lane,'--index',str(i),'--plan-sha256',plan_sha,'--approval-sha256',approval_sha,'--probe-observed-sha256',observed_sha]
        child=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=min(g.DEADLINE,remaining),check=False)
        elapsed=time.monotonic()-t
        NEED(child.returncode==0 and not child.stderr and 0<len(child.stdout)<=g.MIB and 0<elapsed<g.DEADLINE and time.monotonic()<end,'actual normal bounded isolated controller exit')
        ret=g.unique_json(child.stdout);NEED(child.stdout==g.canon(ret)+b'\n','exact canonical normal controller return')
        d,res,terminal,marker=verify_arm(a,spec,ret,work/f'{lane}-arm-{i}',elapsed)
        observation={'kind':'paired-ci-arm-observed-v1','lane':lane,'index':i,'mode':mode,'approval_sha256':approval_sha,'probe_observed_sha256':observed_sha,'actual_normal_return':True,'ci':approval['ci'],'terminal_sha256':terminal,'completion_candidate_sha256':marker,'returned_stdout_sha256':g.sha(child.stdout),'result':res,'peak_aggregate_rss':d['peak_aggregate_rss'],'controller_elapsed_s':elapsed,'exit_readiness_revision':d['exit_readiness_revision'],'exit_race':d['exit_race'],'native_resource_evidence':{k:d[k] for k in ('quiet_cpu_samples','scratch_peak','workspace_free_min','tmp_free_min')}}
        e=g.canon(observation)+b'\n';g.write_new(proof/f'arm-{i}-observed.json',e);NEED(g.read_regular(proof/f'arm-{i}-observed.json',g.MIB)==e,'exact observed receipt persistence')
        NEED(g.logical_size((work,))<=g.SCRATCH_MAX,'whole batch scratch limit after arm')
        arms.append(observation)
    result=summary(lane,arms);result.update({'plan_sha256':plan_sha,'approval_sha256':approval_sha,'probe_observed_sha256':observed_sha,'ci':approval['ci']})
    raw=g.canon(result)+b'\n';g.write_new(proof/'result.json',raw);NEED(g.read_regular(proof/'result.json',g.MIB)==raw and time.monotonic()<end,'complete bounded ABBA result readback')
    sys.stdout.buffer.write(raw);sys.stdout.buffer.flush()
def main():
    p=argparse.ArgumentParser();p.add_argument('--workspace',required=True);p.add_argument('--lane',choices=sorted(c.PAIR),required=True);p.add_argument('--plan-sha256',required=True);p.add_argument('--probe-observed-sha256',required=True);x=p.parse_args()
    execute(x.workspace,x.lane,x.plan_sha256,x.probe_observed_sha256)
if __name__=='__main__':main()
