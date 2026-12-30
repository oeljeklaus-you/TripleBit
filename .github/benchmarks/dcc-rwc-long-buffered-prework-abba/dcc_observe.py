"""DCC arm proof oracle only; no CLI, controller launch, authorization or benchmark."""
import errno,math,os,select,stat
import recovery_guard as g
import prework_guard as h
import domain_chunk_timing_receipts as b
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
def verify_arm(spec,ret,out,elapsed):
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
    NEED(h.validate_completion(ret,raw,marker,stdout,stderr,gate,elapsed)==d and spec.prework_protocol==h.PREWORK_PROTOCOL,'exact separately observed prework proof and source-pinned protocol')
    result=verify_receipts(stdout,stderr,spec.mode)
    NEED(result==d['result'] and result['verified'] is True and result['wire_format']=='dcc-rwc-compact-le-v1' and result['raw_stdout_bytes']==len(stdout) and result['raw_receipt_frames']==36879 and result['samples']==36864 and result['stdout_sha256']==g.sha(stdout) and result['body_stdout_sha256']==g.sha(stdout[len(h.PREWORK_READY):]) and result['prework_marker_sha256']==g.sha(h.PREWORK_READY),'independent strict DCC receipt oracle')
    verify_exit_race(d,ready,exe,stdout,stderr,gate)
    return d,result,g.sha(raw),g.sha(marker)

def verify_receipts(stdout,stderr,mode):
    NEED(type(stdout) is bytes and type(stderr) is bytes and stderr==b'' and stdout.startswith(h.PREWORK_READY) and mode in ('OFF','ON'),'exact prework marker and empty stderr')
    # Independent fixed wire bound, not splitlines(): arbitrary binary hash and
    # duration bytes may contain LF, CR, NUL, or any other value.
    actual_bytes=774480 if mode=='OFF' else 774479
    NEED(len(stdout)==actual_bytes<=g.OUTPUT_MAX,'exact compact wire byte count')
    classes=b.parse(stdout,mode)
    NEED(len(classes)==12 and [x['cls'] for x in classes]==list(range(12)) and all(x['count']==3072 for x in classes),'exact compact class/sample inventory')
    NEED(all(type(x['class_wall_ns']) is int and type(x['total_ns']) is int and 0<x['total_ns']<=x['class_wall_ns']<180000000000 and type(x['enough_sampled_time']) is bool and x['enough_sampled_time']==(x['total_ns']>=100000000 and x['class_wall_ns']>=100000000) for x in classes),'independently bound class wall and measured serial API duration evidence')
    samples=sum(x['count'] for x in classes)
    frames=1+1+len(classes)+samples+1  # READY, MODE, 12 class headers, raw samples, DONE
    NEED(samples==36864 and frames==36879,'exact complete compact DCC workload')
    return {'verified':True,'mode':mode,'wire_format':'dcc-rwc-compact-le-v1','raw_stdout_bytes':len(stdout),'samples':samples,'classes':classes,'raw_receipt_frames':frames,'stdout_sha256':g.sha(stdout),'body_stdout_sha256':g.sha(stdout[len(h.PREWORK_READY):]),'prework_marker_sha256':g.sha(h.PREWORK_READY)}
