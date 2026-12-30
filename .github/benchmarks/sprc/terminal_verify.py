"""Exact previous independent normal exit and regular empty-capture verification."""
import math,os,stat
import recovery_guard as g
need=g.need

def verify_exit_race_terminal(disk):
    # Explicit v3 evidence: old recovered terminals lack bounded-wait fields and must not
    # be admitted. A regular normal exit is allowed only with explicit null;
    # a recovered proc-exe disappearance requires the exact guarded evidence.
    need(type(disk) is dict and disk.get('exit_readiness_revision')=='pidfd-single-bounded-wait-v3' and 'exit_race' in disk and 'failure_oserror' in disk and 'cleanup_oserrors' in disk,'explicit current v3 terminal exit/error evidence')
    need(disk['failure_oserror'] is None and disk['cleanup_oserrors']==[],'no OS failure/cleanup error on successful terminal')
    need(disk.get('failure') is None and disk.get('phase')=='pass' and type(disk.get('exitcode')) is int and disk['exitcode']==0 and disk.get('child_reaped') is True and disk.get('remaining_owned_children')==[] and disk.get('cleanup_errors')==[],'actual successful terminal and exact cleanup')
    need(0<disk['elapsed_s']<g.DEADLINE and 0<disk['peak_aggregate_rss']<=g.RSS_MAX and disk['workspace_free_min']>=g.WORK_MIN and disk['tmp_free_min']>=g.TMP_MIN and 0<=disk['scratch_peak']<=g.SCRATCH_MAX,'exact final unchanged resource caps and deadline')
    need(g.exit_race_terminal(disk) is True,'strict current guard normal-exit-race proof')
    race=disk['exit_race']
    if race is not None:
        expected={'exception','identity_before_missing','phase','pidfd_number','pidfd_fdinfo','pidfd_poll_events','pidfd_initial_poll_events','pidfd_wait_reason','pidfd_wait_ms','pidfd_wait_start_elapsed_s','pidfd_wait_elapsed_s','pidfd_fdinfo_before_wait','pidfd_fdinfo_after_ready','waited_pid','wait_status','remaining_owned_children','drained_eof','stdout_sha256','stderr_sha256','status_sha256','stdout_bytes','stderr_bytes','post_reap_sample','complete'}
        need(type(race) is dict and set(race)==expected and race['complete'] is True and race['identity_before_missing']==disk['positive_exec']['identity']==disk['positive_preexec']['identity'],'actual complete race proof bound to previously proven exec identity')
        ident=race['identity_before_missing'];pid=ident['pid'];fd=race['pidfd_number']
        need(type(pid) is int and pid>0 and type(fd) is int and fd>=0 and race['phase']=='executed' and race['exception']=={'errno':2,'path':f'/proc/{pid}/exe','type':'FileNotFoundError'},'exact post-positive-exec exe ENOENT on owned pid')
        need(disk['positive_exec']['pidfd_positive'] is True and disk['positive_exec']['exec_status_eof'] is True and disk['positive_preexec']['pidfd_positive'] is True,'positive earlier PIDFD and exec proof still required')
        fdinfo=race['pidfd_fdinfo'];need(type(fdinfo) is str and 0<len(fdinfo.encode('ascii'))<=65536,'bounded actual pidfd fdinfo')
        pid_rows=[x.split() for x in fdinfo.splitlines() if x.startswith('Pid:')]
        need(pid_rows==[['Pid:',str(pid)]] and race['pidfd_poll_events']==[[fd,1]] and all(type(v) is int for v in race['pidfd_poll_events'][0]),'same readable PIDFD identity, exact POLLIN event')
        # No relaxation of live PIDFD checks. Only the terminal owned-exe ENOENT
        # path may record either already-ready or one bounded <=50 ms wait,
        # retaining the same raw fdinfo before/after; no workload resumes.
        initial=race['pidfd_initial_poll_events'];reason=race['pidfd_wait_reason'];ms=race['pidfd_wait_ms'];start=race['pidfd_wait_start_elapsed_s'];spent=race['pidfd_wait_elapsed_s']
        need(type(initial) is list and initial in ([],[[fd,1]]) and all(type(row) is list and all(type(v) is int for v in row) for row in initial) and race['pidfd_fdinfo_after_ready']==fdinfo and type(ms) is int and type(spent) in (int,float) and math.isfinite(spent),'exact initial/final same-PIDFD readiness proof')
        if initial==[[fd,1]]:
            need(reason=='immediate-ready' and ms==0 and start is None and spent==0 and race['pidfd_fdinfo_before_wait'] is None,'exact immediate-ready zero-wait path')
        else:
            need(reason=='exe-enoent-before-pidfd-ready' and race['pidfd_fdinfo_before_wait']==fdinfo and type(start) in (int,float) and math.isfinite(start) and 0<=start<g.DEADLINE-g.CLEANUP_RESERVE,'exact single bounded-wait precondition within resource deadline')
            need(ms==min(50,math.floor((g.DEADLINE-g.CLEANUP_RESERVE-start)*1000)) and 1<=ms<=50 and 0<spent<=ms/1000 and start+spent<g.DEADLINE-g.CLEANUP_RESERVE,'exact one <=50 ms PIDFD readiness wait, never consumes cleanup reserve')

        need(type(race['waited_pid']) is int and race['waited_pid']==pid and type(race['wait_status']) is int and race['wait_status']==0 and race['remaining_owned_children']==[] and race['drained_eof']==['status','stderr','stdout'],'exact same child waitpid zero, no owned descendants, complete output EOF')
        need(race['stdout_sha256']==disk['stdout_sha256'] and race['stderr_sha256']==disk['stderr_sha256'] and race['status_sha256']==disk['gate_status_sha256']==g.sha(b'') and race['stdout_bytes']==disk['stdout_bytes'] and race['stderr_bytes']==disk['stderr_bytes'] and all(type(race[k]) is int and race[k]>=0 for k in ('stdout_bytes','stderr_bytes')) and race['stdout_bytes']+race['stderr_bytes']<=g.OUTPUT_MAX,'exact drained output hashes and byte counts bound to terminal')
        ps=race['post_reap_sample'];need(type(ps) is dict and set(ps)=={'elapsed_s','rss','workspace','tmp','scratch'},'exact post-reap sample inventory')
        need(type(ps['elapsed_s']) in (float,int) and math.isfinite(ps['elapsed_s']) and 0<=ps['elapsed_s']<g.DEADLINE-g.CLEANUP_RESERVE and ps['elapsed_s']<=disk['elapsed_s']<g.DEADLINE and all(type(ps[k]) is int for k in ('rss','workspace','tmp','scratch')) and 0<ps['rss']<=disk['peak_aggregate_rss']<=g.RSS_MAX and ps['workspace']>=disk['workspace_free_min']>=g.WORK_MIN and ps['tmp']>=disk['tmp_free_min']>=g.TMP_MIN and 0<=ps['scratch']<=disk['scratch_peak']<=g.SCRATCH_MAX,'exact post-reap resource check and reserve retained')
        need(start is None or start+spent<=ps['elapsed_s'],'bounded wait ends before actual post-reap sample')
    return True

def empty_capture(path):
    fd=os.open(path,os.O_RDONLY|os.O_CLOEXEC|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        b=os.fstat(fd);need(stat.S_ISREG(b.st_mode) and b.st_size==0 and os.read(fd,1)==b'','exact empty capture')
        c=os.fstat(fd);need((b.st_dev,b.st_ino,b.st_size,b.st_mtime_ns,b.st_ctime_ns)==(c.st_dev,c.st_ino,c.st_size,c.st_mtime_ns,c.st_ctime_ns),'stable capture')
    finally:os.close(fd)
    return b''

