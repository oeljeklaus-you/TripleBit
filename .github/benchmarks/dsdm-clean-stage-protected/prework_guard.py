"""Separate source-pinned B1 pre-work I/O guard layered on exact v3 mechanism.

No command-line entry, no arbitrary input and no runtime authorization. Common
v3 resource, PIDFD, cleanup and exit-readiness functions remain byte-identical.
"""
from __future__ import annotations
import ctypes, dataclasses, errno, fcntl, math, os, pathlib, resource, select, selectors, shutil, stat, time
import recovery_guard as g
from recovery_guard import (MIB, AS_SOFT, AS_HARD, RSS_MAX, WORK_MIN, TMP_MIN, SCRATCH_MAX,
    OUTPUT_MAX, DEADLINE, CLEANUP_RESERVE, POLL, EXIT_READINESS_REVISION, Hold, need, sha,
    canon, read_regular, logical_size, os_error_detail, write_new, completion_check,
    proc_bytes, proc_children, proc_identity, proc_fds, proc_limits, check_pidfd,
    cpu_ticks, hash_fd, elf_interp, allocator_env, fd_identity, child_main)
BASE_GUARD_SHA='1d750c5428655ecdbb38b92d3bfaf441d81297abaa8305c0622cd046c29b5ef0'
PREWORK_PROTOCOL='b1-main-entry-grant-eof-v1'
PREWORK_REVISION='source-pinned-prework-grant-eof-fd-zombie-v2'
FD_EXIT_REVISION='owned-fd-eacces-immediate-pidfd-zombie-v1'
PREWORK_READY=b'B1_WORKLOAD_READY_V1\n'
PREWORK_GRANT=b'G'

def require_base_guard():
    return need(sha(read_regular(pathlib.Path(g.__file__),MIB,BASE_GUARD_SHA))==BASE_GUARD_SHA,'exact original v3 base guard')

def proc_fd_flags(pid,n):
    rows=[x.split() for x in proc_bytes(f'/proc/{pid}/fdinfo/{n}').decode('ascii').splitlines() if x.startswith('flags:')]
    need(len(rows)==1 and len(rows[0])==2,'exact actual descriptor flags')
    return int(rows[0][1],8)

def pregrant_prefix(stdout,stderr,eof,ack_sent,work_granted):
    """Pure strict prefix gate: status EOF may be unordered with output marker."""
    need(type(ack_sent) is bool and type(work_granted) is bool,'exact prework state flags')
    if work_granted:
        need(ack_sent,'cannot grant work before exec ACK')
        return True
    need(not stderr and not ({'stdout','stderr'}&set(eof)),'no native stderr or stream EOF before workload grant')
    if ack_sent:
        need(PREWORK_READY.startswith(bytes(stdout)),'only exact bounded READY prefix before workload grant')
    else:
        need(not stdout,'no native stdout before exec ACK')
    return True

def fd_denied_admission(exc,pid,observed,identity,phase,executed,reaped,cleanup,granted,ready,positive_exec,positive_prework,actual_exe,limits):
    """Only exact owned FD-directory denial after positive live proof and grant."""
    detail=os_error_detail(exc)
    need(type(exc) is PermissionError and detail=={'errno':errno.EACCES,'path':f'/proc/{pid}/fd','type':'PermissionError'},'only exact owned /proc/PID/fd EACCES')
    need(type(pid) is int and pid>0 and identity is not None and observed==identity and pid==identity.pid and phase=='executed' and executed is True and reaped is False and cleanup is False and granted is True,'actual prior live exec and granted workload only, not preexec/cleanup')
    ident=dataclasses.asdict(identity)
    need(type(ready) is dict and type(positive_exec) is dict and type(positive_prework) is dict and ready['identity']==positive_exec['identity']==positive_prework['identity']==ident and ready['pidfd_positive'] is True and positive_exec['pidfd_positive'] is True and positive_exec['exec_status_eof'] is True and positive_prework['status_eof'] is True and positive_prework['grant_hex']=='47' and type(positive_prework['grant_written_bytes']) is int and positive_prework['grant_written_bytes']==1 and positive_prework['writer_closed'] is True and type(positive_prework['writer_close_errno']) is int and positive_prework['writer_close_errno']==errno.EBADF,'actual prior exact live identity and prework grant+EOF')
    need(type(limits) in (list,tuple) and type(actual_exe) in (list,tuple) and all(type(v) is int for v in (*limits,*actual_exe)) and ready['limits']==positive_exec['limits']==list(limits)==[AS_SOFT,AS_HARD] and positive_exec['actual_exe']==list(actual_exe)==[identity.dev,identity.ino],'fresh exact exe inode and limits before FD enumeration denial')
    return detail

def fd_zombie_stat(raw,pid,identity):
    """Require actual unreaped Z state, same start/session/group, no inference."""
    need(type(raw) is str and raw.isascii() and 0<len(raw)<=65536 and '\0' not in raw,'bounded actual proc stat')
    b=raw.encode('ascii');pos=b.rfind(b')');need(pos>=0,'actual proc stat layout');f=b[pos+2:].split()
    need(len(f)>19 and int(b.split(b' ',1)[0])==pid and f[0]==b'Z','actual owned unreaped zombie Z, never live state')
    seen=g.Identity(pid,int(f[19]),int(f[3]),int(f[2]),identity.dev,identity.ino)
    need(seen==identity,'same actual zombie PID/start/SID/PGID')
    return dataclasses.asdict(seen)

def fd_exit_terminal(disk,stdout,stderr,status):
    """Strict separate v4 FD-denial evidence. Existing base v3 remains unchanged."""
    need(disk.get('fd_exit_revision')==FD_EXIT_REVISION and 'fd_exit_race' in disk and disk['failure'] is None and disk['failure_oserror'] is None and disk['cleanup_errors']==disk['cleanup_oserrors']==disk['remaining_owned_children']==[] and disk['child_reaped'] is True and disk['exitcode']==0 and disk['phase']=='pass','distinct FD-denial proof revision and successful exact cleanup')
    x=disk['fd_exit_race']
    if x is None:return True
    need(disk['exit_race'] is None and type(x) is dict and set(x)=={'exception','identity_before_denied','phase','fresh_exe','fresh_limits','denied_elapsed_s','pidfd_number','pidfd_fdinfo','pidfd_poll_events','pidfd_ready_elapsed_s','zombie_stat','zombie_identity','zombie_observed_elapsed_s','pidfd_fdinfo_after_ready','owned_before_wait','child_tasks_before_wait','descendants_before_wait','waited_pid','wait_status','waited_elapsed_s','remaining_owned_children','drained_eof','stdout_sha256','stderr_sha256','status_sha256','stdout_bytes','stderr_bytes','post_reap_sample','complete'},'exact distinct FD-directory denial record, no simultaneous ENOENT path')
    ready=disk['positive_preexec'];exe=disk['positive_exec'];pre=disk['positive_prework'];i=g.Identity(**x['identity_before_denied']);p=i.pid
    d=x['exception'];need(d=={'errno':errno.EACCES,'path':f'/proc/{p}/fd','type':'PermissionError'},'exact recorded owned FD-directory EACCES')
    exc=PermissionError(d['errno'],'record verification',d['path'])
    fd_denied_admission(exc,p,i,i,x['phase'],True,False,False,True,ready,exe,pre,x['fresh_exe'],x['fresh_limits'])
    fd=x['pidfd_number'];info=x['pidfd_fdinfo'];need(type(fd) is int and fd>=0 and fd==pre['pidfd_number'] and type(info) is str and info==x['pidfd_fdinfo_after_ready']==pre['pidfd_fdinfo'],'same actual prework and post-denial bound PIDFD')
    g.exit_pidfd_binding(info.encode('ascii'),p)
    ev=x['pidfd_poll_events'];need(type(ev) is list and len(ev)==1 and type(ev[0]) is list and len(ev[0])==2 and all(type(v) is int for v in ev[0]),'canonical exact poll frame')
    g.exit_poll_ready(fd,[tuple(ev[0])])
    need(fd_zombie_stat(x['zombie_stat'],p,i)==x['zombie_identity']==dataclasses.asdict(i),'actual unreaped zombie exact identity')
    need(x['owned_before_wait']==[p] and type(x['owned_before_wait'][0]) is int and x['child_tasks_before_wait']==[p] and type(x['child_tasks_before_wait'][0]) is int and x['descendants_before_wait']==[],'sole owned task, no descendants before reap')
    g.exit_wait_zero(p,x['waited_pid'],x['wait_status'])
    need(x['remaining_owned_children']==[] and x['drained_eof']==['status','stderr','stdout'] and x['complete'] is True,'actual exact owner reaped, no descendants, full EOF')
    need(x['stdout_sha256']==sha(stdout)==disk['stdout_sha256'] and x['stderr_sha256']==sha(stderr)==disk['stderr_sha256'] and x['status_sha256']==sha(status)==disk['gate_status_sha256'] and type(x['stdout_bytes']) is int and type(x['stderr_bytes']) is int and x['stdout_bytes']==len(stdout)==disk['stdout_bytes'] and x['stderr_bytes']==len(stderr)==disk['stderr_bytes'] and len(stdout)+len(stderr)<=OUTPUT_MAX and stderr==status==b'','exact bounded drained native receipt')
    s=x['post_reap_sample'];need(type(s) is dict and set(s)=={'elapsed_s','rss','workspace','tmp','scratch'},'exact post-reap resource sample')
    times=[x[n] for n in ('denied_elapsed_s','pidfd_ready_elapsed_s','zombie_observed_elapsed_s','waited_elapsed_s')]+[s['elapsed_s']]
    need(all(type(v) in (float,int) and math.isfinite(v) for v in times) and pre['writer_close_elapsed_s']<=times[0]<=times[1]<=times[2]<=times[3]<=times[4]<DEADLINE-CLEANUP_RESERVE and times[-1]<=disk['elapsed_s']<DEADLINE,'ordered actual denial, immediate poll, zombie, zero reap and sample before cleanup reserve')
    need(all(type(s[k]) is int for k in ('rss','workspace','tmp','scratch')) and 0<s['rss']<=disk['peak_aggregate_rss']<=RSS_MAX and WORK_MIN<=disk['workspace_free_min']<=s['workspace'] and TMP_MIN<=disk['tmp_free_min']<=s['tmp'] and 0<=s['scratch']<=disk['scratch_peak']<=SCRATCH_MAX,'unchanged exact post-reap caps')
    return True

def prework_terminal(disk,stdout,stderr,status):
    """Pure positive proof; caller must independently observe actual return0."""
    need(g.exit_race_terminal(disk) is True,'exact v3 terminal and late-exit proof')
    need(disk.get('typed_native_failure') is None and len(disk['quiet_cpu_samples'])==5 and all(type(v) in (float,int) and math.isfinite(v) and 0<=v<=25 for v in disk['quiet_cpu_samples']),'actual five quiet samples and no typed failure')
    need(type(disk['elapsed_s']) in (float,int) and math.isfinite(disk['elapsed_s']) and 0<disk['elapsed_s']<DEADLINE and all(type(disk[k]) is int for k in ('peak_aggregate_rss','workspace_free_min','tmp_free_min','scratch_peak')) and 0<disk['peak_aggregate_rss']<=RSS_MAX and disk['workspace_free_min']>=WORK_MIN and disk['tmp_free_min']>=TMP_MIN and 0<=disk['scratch_peak']<=SCRATCH_MAX,'actual unchanged resource and deadline evidence')
    need(disk.get('prework_revision')==PREWORK_REVISION and type(disk.get('positive_prework')) is dict,'exact new prework-aware terminal')
    p=disk['positive_prework'];expected={'protocol','marker_sha256','marker_bytes','marker_elapsed_s','exec_verified_elapsed_s','last_live_sample_elapsed_s','identity','positive_exec_sha256','status_eof','child_tasks','remaining_child_descendants','pidfd_number','pidfd_fdinfo','pidfd_poll_events','stdin_identity','stdin_access_mode','stdin_blocking','parent_writer_fd','parent_writer_identity','parent_writer_access_mode','parent_writer_blocking','tracked_parent_pipe_fds','grant_hex','grant_written_bytes','grant_elapsed_s','writer_closed','writer_close_errno','writer_close_elapsed_s'}
    need(set(p)==expected and p['protocol']==PREWORK_PROTOCOL and p['marker_sha256']==sha(PREWORK_READY) and type(p['marker_bytes']) is int and p['marker_bytes']==len(PREWORK_READY),'exact prework marker proof')
    ready=disk['positive_preexec'];exe=disk['positive_exec'];ident=ready['identity'];pid=ident['pid']
    need(type(ident) is dict and set(ident)=={'pid','start','sid','pgid','dev','ino'} and all(type(v) is int and v>=0 for v in ident.values()) and type(pid) is int and pid>0 and ident==exe['identity']==p['identity'] and ident['sid']==ident['pgid']==pid and ident['start']>0 and exe['actual_exe']==[ident['dev'],ident['ino']] and ready['limits']==exe['limits']==[AS_SOFT,AS_HARD] and ready['pidfd_positive'] is True and exe['pidfd_positive'] is True and exe['exec_status_eof'] is True and p['status_eof'] is True and g.shape(ready['ready_frame_sha256']) and p['positive_exec_sha256']==sha(canon(exe)),'exact positive preexec, live exec, inode, limits and status EOF before workload grant')
    rfd=ready['expected_fds'];efd=exe['expected_fds']
    need(rfd==ready['observed_fds'] and efd==exe['observed_fds'] and len(rfd)==6 and set(efd)=={'0','1','2'} and efd=={k:rfd[k] for k in efd},'positive exact six-FD preexec and three-FD exec')
    need(all(type(k) is str and k.isdigit() and type(v) is list and len(v)==4 and all(type(x) is int and x>=0 for x in v) for k,v in rfd.items()),'canonical complete FD identity')
    extras={k:v for k,v in rfd.items() if k not in efd};pinned=[v for v in extras.values() if v[:2]==[ident['dev'],ident['ino']]]
    need(len(pinned)==1 and pinned[0][2:]==[stat.S_IFREG,os.O_CLOEXEC] and all(v[3]==os.O_CLOEXEC for v in extras.values()) and all(v[3]==0 for v in efd.values()),'pinned executable FD and exact close-on-exec evidence')
    need(p['child_tasks']==[pid] and type(p['child_tasks'][0]) is int and p['remaining_child_descendants']==[],'only main task before grant, no descendants')
    pf=p['pidfd_number'];info=p['pidfd_fdinfo']
    need(type(pf) is int and pf>=0 and type(info) is str and info.isascii() and 0<len(info)<=65536 and p['pidfd_poll_events']==[],'same actual live PIDFD not exit-ready before workload grant')
    g.exit_pidfd_binding(info.encode('ascii'),pid)
    if disk['exit_race'] is not None:
        need(disk['exit_race']['pidfd_number']==pf and disk['exit_race']['pidfd_fdinfo']==info,'same actual PIDFD across prework grant and narrow late exit')
    read_pipe=p['stdin_identity'];writer=p['parent_writer_identity'];fd=p['parent_writer_fd']
    need(type(read_pipe) is list and len(read_pipe)==4 and read_pipe==efd['0'] and read_pipe[2:]==[stat.S_IFIFO,0] and all(type(x) is int and x>=0 for x in read_pipe),'exact child stdin pipe identity')
    need(type(writer) is list and len(writer)==4 and writer[:3]==read_pipe[:3] and writer[3]==os.O_CLOEXEC and all(type(x) is int and x>=0 for x in writer) and type(fd) is int and fd>2 and str(fd) not in rfd,'matching sole parent pipe writer excluded from child FD map')
    need(type(p['stdin_access_mode']) is int and p['stdin_access_mode']==os.O_RDONLY and type(p['parent_writer_access_mode']) is int and p['parent_writer_access_mode']==os.O_WRONLY and p['stdin_blocking'] is True and p['parent_writer_blocking'] is True and p['tracked_parent_pipe_fds']==[fd] and type(p['tracked_parent_pipe_fds'][0]) is int,'exact blocking one-way pipe access and sole tracked writer')
    need(p['grant_hex']==PREWORK_GRANT.hex() and type(p['grant_written_bytes']) is int and p['grant_written_bytes']==1 and p['writer_closed'] is True and type(p['writer_close_errno']) is int and p['writer_close_errno']==errno.EBADF,'exact one granted byte, actual writer closure enables EOF')
    times=[p[k] for k in ('marker_elapsed_s','exec_verified_elapsed_s','last_live_sample_elapsed_s','grant_elapsed_s','writer_close_elapsed_s')]
    need(all(type(x) in (int,float) and math.isfinite(x) for x in times) and 0<times[0]<=times[1]<=times[2]<=times[3]<=times[4]<DEADLINE-CLEANUP_RESERVE and times[4]<=disk['elapsed_s']<DEADLINE,'actual ordered marker, exec, live sample, grant and EOF under original deadline')
    # The helper's exact source proves no graph/seeds/threads/body until one
    # grant then EOF. Raw marker+body are preserved, never synthesize receipts.
    need(type(stdout) is bytes and type(stderr) is bytes and type(status) is bytes and stdout.startswith(PREWORK_READY) and len(stdout)>len(PREWORK_READY) and len(stdout)+len(stderr)<=OUTPUT_MAX and stderr==status==b'','exact bounded marker and native body, no stderr/status')
    need(disk['stdout_sha256']==sha(stdout) and disk['stdout_bytes']==len(stdout) and disk['stderr_sha256']==sha(stderr) and disk['stderr_bytes']==0 and disk['gate_status_sha256']==sha(status),'native raw output and status digests')
    need(type(disk['result']) is dict and disk['result'].get('verified') is True,'unchanged exact workload receipt adapter PASS')
    need(fd_exit_terminal(disk,stdout,stderr,status) is True,'exact separate FD-directory exit proof')
    return True

def validate_completion(returned,terminal_bytes,marker_bytes,stdout,stderr,status,elapsed):
    """Independent envelope validation only after actual observed launcher return."""
    need(type(returned) is dict and returned.get('final_event')=='PASS' and type(elapsed) in (int,float) and math.isfinite(elapsed) and 0<elapsed<DEADLINE,'actual normal bounded controller return')
    disk=g.unique_json(terminal_bytes);marker=g.unique_json(marker_bytes)
    need(terminal_bytes==canon({**returned,'final_event':'PASS_PENDING_COMPLETION_MARKER'})+b'\n' and marker_bytes==canon({'kind':'new-guard-completion-candidate-v1','terminal_sha256':sha(terminal_bytes),'completion_candidate':True})+b'\n' and type(marker) is dict,'exact return, terminal, and candidate marker readback')
    need(prework_terminal(disk,stdout,stderr,status) is True,'exact independent prework terminal')
    return disk

class PreworkState(g.GateState):
    def __init__(self,start):
        super().__init__(start);self.work_granted=False
    def grant_prework(self,proof,now):
        need(self.phase=='executed' and self.executed and not self.work_granted and self.start<=now<self.end-CLEANUP_RESERVE and proof['grant_hex']==PREWORK_GRANT.hex() and proof['grant_written_bytes']==1 and proof['writer_closed'] is True and proof['writer_close_errno']==errno.EBADF,'positive live exec and actual grant+EOF before any work')
        self.work_granted=True
    def finish(self,*args,**kwargs):
        need(self.work_granted,'no PASS without actual prework grant and EOF')
        return super().finish(*args,**kwargs)

class PreworkDriver(g.Driver):
    """Only exact reviewed adapters for PREWORK_PROTOCOL; inherits v3 monitor/cleanup."""
    def __init__(self,workspace,root,spec):
        super().__init__(workspace,root,spec)
        self.state=PreworkState(self.state.start);self.preexec_ack_sent=False
        self.positive_prework=None;self.work_w=None;self.fd_exit_race=None
    def pump(self,timeout=POLL):
        super().pump(timeout)
        pregrant_prefix(self.out,self.err,self.eof,self.preexec_ack_sent,self.state.work_granted)
    def recover_exe_exit_race(self,exc,observed,cleanup):
        need(self.state.work_granted and self.positive_prework is not None,'no late-exit recovery before actual workload grant/EOF')
        return super().recover_exe_exit_race(exc,observed,cleanup)

    def sample(self,cleanup=False):
        # Exact base monitor, with one distinct post-grant FD-directory case.
        parent=os.getpid();children=proc_children(parent);expected=set() if self.pid is None or self.reaped else {self.pid}
        need(children==expected,'exclusive exact owned child inventory')
        rss=g.proc_rss(parent);desc=set()
        if expected:
            need(self.pidfd is not None and check_pidfd(self.pidfd,self.pid),'positive live child PIDFD')
            if self.identity is not None:
                observed=proc_identity(self.pid,self.identity.dev,self.identity.ino);need(observed==self.identity,'PID reuse or session change')
                if self.state.executed:
                    # Original v3 exact executable symlink path unchanged.
                    try:exe=os.stat(f'/proc/{self.pid}/exe')
                    except FileNotFoundError as exc:
                        return self.recover_exe_exit_race(exc,observed,cleanup)
                    limits=proc_limits(self.pid)
                    actual_exe=(exe.st_dev,exe.st_ino)
                    try:fds=proc_fds(self.pid)
                    except PermissionError as exc:
                        # Never catch other proc operations, individual FD paths
                        # or live permission denial. No EACCES wait or retry.
                        return self.recover_fd_directory_exit(exc,observed,cleanup,actual_exe,limits)
                    g.live_exec_check(self.identity,observed,limits,self.expected_post,fds,actual_exe,check_pidfd(self.pidfd,self.pid))
            desc=proc_children(self.pid);need(not desc,'unexpected owned descendant');rss+=g.proc_rss(self.pid)
        s=g.Sample(time.monotonic(),rss,shutil.disk_usage(self.workspace).free,shutil.disk_usage('/tmp').free,logical_size((*self.spec.artifact_roots,self.root),self.scratch_identities),tuple(sorted(desc)),True)
        self.state.check(s,cleanup);return s

    def recover_fd_directory_exit(self,exc,observed,cleanup,actual_exe,limits):
        need(self.fd_exit_race is None and self.exit_race is None,'only one owned exit transition')
        self.fd_exit_race={'exception':os_error_detail(exc),'complete':False}
        fd_denied_admission(exc,self.pid,observed,self.identity,self.state.phase,self.state.executed,self.reaped,cleanup,self.state.work_granted,self.ready_evidence,self.exec_evidence,self.positive_prework,actual_exe,limits)
        now=time.monotonic();need(now<self.state.end-CLEANUP_RESERVE,'actual denied sample before unchanged cleanup reserve')
        self.fd_exit_race.update({'identity_before_denied':dataclasses.asdict(observed),'phase':self.state.phase,'fresh_exe':list(actual_exe),'fresh_limits':list(limits),'denied_elapsed_s':now-self.state.start})
        need(self.pidfd is not None and self.pidfd==self.positive_prework['pidfd_number'] and check_pidfd(self.pidfd,self.pid),'same actual prior PIDFD before immediate poll')
        fdinfo=proc_bytes(f'/proc/self/fdinfo/{self.pidfd}');g.exit_pidfd_binding(fdinfo,self.pid)
        need(fdinfo.decode('ascii')==self.positive_prework['pidfd_fdinfo'],'same exact prework PIDFD')
        self.fd_exit_race.update({'pidfd_number':self.pidfd,'pidfd_fdinfo':fdinfo.decode('ascii')})
        poller=select.poll();poller.register(self.pidfd,select.POLLIN);events=poller.poll(0)
        self.fd_exit_race['pidfd_poll_events']=[list(row) for row in events]
        g.exit_poll_ready(self.pidfd,events)  # no wait for EACCES
        now=time.monotonic();need(now<self.state.end-CLEANUP_RESERVE,'actual immediate readiness in reserve')
        self.fd_exit_race['pidfd_ready_elapsed_s']=now-self.state.start
        zraw=proc_bytes(f'/proc/{self.pid}/stat').decode('ascii')
        zombie=fd_zombie_stat(zraw,self.pid,self.identity)
        now=time.monotonic();need(now<self.state.end-CLEANUP_RESERVE,'actual zombie proof in reserve')
        self.fd_exit_race.update({'zombie_stat':zraw,'zombie_identity':zombie,'zombie_observed_elapsed_s':now-self.state.start})
        need(check_pidfd(self.pidfd,self.pid),'same actual PIDFD before waitpid')
        after=proc_bytes(f'/proc/self/fdinfo/{self.pidfd}');g.exit_pidfd_binding(after,self.pid);need(after==fdinfo,'unchanged exact PIDFD after immediate readiness')
        owned=proc_children(os.getpid());tasks=os.listdir(f'/proc/{self.pid}/task');desc=proc_children(self.pid)
        need(owned=={self.pid} and tasks==[str(self.pid)] and not desc,'sole unreaped owner/task and no descendants')
        self.fd_exit_race.update({'pidfd_fdinfo_after_ready':after.decode('ascii'),'owned_before_wait':sorted(owned),'child_tasks_before_wait':[int(t) for t in tasks],'descendants_before_wait':sorted(desc)})
        need(time.monotonic()<self.state.end-CLEANUP_RESERVE,'actual zero waitpid before unchanged cleanup reserve')
        p,status=os.waitpid(self.pid,os.WNOHANG)
        self.fd_exit_race.update({'waited_pid':p,'wait_status':status,'waited_elapsed_s':time.monotonic()-self.state.start})
        if p==self.pid:self.reaped=True;self.code=os.waitstatus_to_exitcode(status)
        g.exit_wait_zero(self.pid,p,status)
        need(self.reaped and self.code==0,'actual exact normal zero exit')
        s=self.post_reap_sample()
        while not {'stdout','stderr','status'}<=self.eof:
            self.pump();s=self.post_reap_sample()
        need(self.eof=={'stdout','stderr','status'} and not self.status and not proc_children(os.getpid()),'drain all exact capped streams and no adopted descendants')
        s=self.post_reap_sample()
        self.fd_exit_race.update({'remaining_owned_children':[],'drained_eof':sorted(self.eof),'stdout_sha256':sha(self.out),'stderr_sha256':sha(self.err),'status_sha256':sha(self.status),'stdout_bytes':len(self.out),'stderr_bytes':len(self.err),'post_reap_sample':{'elapsed_s':s.now-self.state.start,'rss':s.rss,'workspace':s.workspace,'tmp':s.tmp,'scratch':s.scratch},'complete':True})
        return s

    def execute(self):
        # Adapter selection and authorization remain outside this mechanism.
        need(len(os.listdir('/proc/self/task'))==1 and not proc_children(os.getpid()),'single-threaded exclusive supervisor')
        need(ctypes.CDLL(None,use_errno=True).prctl(36,1,0,0,0)==0,'subreaper')
        resource.setrlimit(resource.RLIMIT_AS,(AS_HARD,AS_HARD));need(resource.getrlimit(resource.RLIMIT_AS)==(AS_HARD,AS_HARD),'supervisor AS cap')
        need(self.spec.verify_ordinary_ci() is True and self.spec.verify_runtime_approval() is True and self.spec.verify_provenance() is True,'exact ordinary CI, explicit new guard approval, and source/artifact admission')
        quiet=[]
        for _ in range(5):
            self.sample();before=cpu_ticks();t=time.monotonic();time.sleep(1);after=cpu_ticks();need(time.monotonic()-t>=1 and after[0]>before[0] and 0<=after[1]-before[1]<=after[0]-before[0],'complete one-second CPU measurement')
            quiet.append(100*(1-(after[1]-before[1])/(after[0]-before[0])))
        self.state.quiet(quiet,self.sample());self.quiet_samples=quiet
        self.execfd=self.fd(os.open(self.spec.binary,os.O_RDONLY|os.O_CLOEXEC|os.O_NOFOLLOW));h,st=hash_fd(self.execfd,16*MIB)
        need(h==self.spec.binary_sha and st.st_size==self.spec.binary_size and st.st_mode&0o111 and not st.st_mode&(stat.S_ISUID|stat.S_ISGID),'exact executable file/inode');elf_interp(self.execfd)
        libc=os.confstr('CS_GNU_LIBC_VERSION');env=allocator_env(os.environ,self.spec.allocator,libc)
        ack_r,ack_w=self.pipe();status_r,status_w=self.pipe();out_r,out_w=self.pipe();err_r,err_w=self.pipe()
        stdinfd,work_w=self.pipe();self.work_w=work_w
        read_pipe=fd_identity(stdinfd,False);write_pipe=fd_identity(work_w)
        need(read_pipe[:3]==write_pipe[:3] and read_pipe[2]==stat.S_IFIFO and read_pipe[3]==0 and write_pipe[3]==os.O_CLOEXEC,'fresh same dedicated prework pipe')
        need((fcntl.fcntl(stdinfd,fcntl.F_GETFL)&os.O_ACCMODE)==os.O_RDONLY and (fcntl.fcntl(work_w,fcntl.F_GETFL)&os.O_ACCMODE)==os.O_WRONLY and not (fcntl.fcntl(stdinfd,fcntl.F_GETFL)&os.O_NONBLOCK) and not (fcntl.fcntl(work_w,fcntl.F_GETFL)&os.O_NONBLOCK),'exact blocking one-way prework pipe')
        expected_fds={0:fd_identity(stdinfd,False),1:fd_identity(out_w,False),2:fd_identity(err_w,False),ack_r:fd_identity(ack_r),status_w:fd_identity(status_w),self.execfd:fd_identity(self.execfd)}
        need(len(expected_fds)==6,'distinct expected descriptor inventory');self.sample();pid=os.fork()
        if pid==0:child_main(self.execfd,ack_r,status_w,out_w,err_w,stdinfd,self.spec.argv,env,self.root)
        self.pid=pid;self.pidfd=self.fd(os.pidfd_open(pid,0));check_pidfd(self.pidfd,pid)
        for fd in (ack_r,status_w,out_w,err_w,stdinfd):self.close(fd)
        for fd,kind in ((status_r,'status'),(out_r,'stdout'),(err_r,'stderr'),(self.pidfd,'pidfd')):
            os.set_blocking(fd,False) if kind!='pidfd' else None;self.sel.register(fd,selectors.EVENT_READ,kind)
        while b'\n' not in self.status:
            need(not self.poll_exit() and 'status' not in self.eof and not self.out and not self.err,'early EOF/exit/output before READY');self.sample();self.pump()
        identity=self.ready_frame();need(identity.pid==pid and (identity.dev,identity.ino)==(st.st_dev,st.st_ino),'ready child and executable pin');self.identity=identity
        observed=proc_identity(pid,st.st_dev,st.st_ino);fdobs=proc_fds(pid)
        limits=proc_limits(pid);self.state.ready(identity,observed,limits,expected_fds,fdobs,check_pidfd(self.pidfd,pid),self.sample())
        self.ready_evidence={'identity':dataclasses.asdict(observed),'limits':list(limits),'expected_fds':expected_fds,'observed_fds':fdobs,'ready_frame_sha256':sha(self.status),'pidfd_positive':True}
        again,st2=hash_fd(self.execfd,16*MIB);need(again==h and (st2.st_dev,st2.st_ino)==(st.st_dev,st.st_ino),'exact pinned executable before ACK')
        self.status.clear();need(os.write(ack_w,b'G')==1,'positive exec ACK sent');self.close(ack_w);self.preexec_ack_sent=True
        while 'status' not in self.eof or bytes(self.out)!=PREWORK_READY:
            need(not self.poll_exit(),'child exited before verified prework exec');self.sample();self.pump();need(not self.status,'exec status error')
        need(not self.poll_exit() and bytes(self.out)==PREWORK_READY and not self.err and not ({'stdout','stderr'}&self.eof) and not self.status,'exact live prework marker and status EOF')
        marker_time=time.monotonic()-self.state.start
        exe=os.stat(f'/proc/{pid}/exe');fdobs=proc_fds(pid);expected_post={k:v for k,v in expected_fds.items() if k in (0,1,2)};self.expected_post=expected_post
        observed=proc_identity(pid,st.st_dev,st.st_ino);limits=proc_limits(pid)
        self.state.exec(observed,limits,fdobs==expected_post,(exe.st_dev,exe.st_ino),check_pidfd(self.pidfd,pid),True,self.sample())
        self.exec_evidence={'identity':dataclasses.asdict(observed),'limits':list(limits),'expected_fds':expected_post,'observed_fds':fdobs,'actual_exe':[exe.st_dev,exe.st_ino],'pidfd_positive':True,'exec_status_eof':True}
        exec_time=time.monotonic()-self.state.start
        # Source-pinned helper is blocked before run() until the sole writer
        # receives one byte then closes. Exact live checks are mandatory here,
        # never retry an inaccessible or inconsistent FD observation.
        need(self.preexec_ack_sent and not self.state.work_granted and bytes(self.out)==PREWORK_READY and not self.err,'no prework grant or body before live exec')
        sample=self.sample()
        tasks=os.listdir(f'/proc/{pid}/task');need(tasks==[str(pid)] and not proc_children(pid),'only main task and no descendants before prework grant')
        info=proc_bytes(f'/proc/self/fdinfo/{self.pidfd}');g.exit_pidfd_binding(info,pid)
        poller=select.poll();poller.register(self.pidfd,select.POLLIN);events=poller.poll(0)
        need(events==[] and check_pidfd(self.pidfd,pid) and proc_children(os.getpid())=={pid},'same live owned PIDFD not readable for exit before grant')
        flags=proc_fd_flags(pid,0);writer_flags=fcntl.fcntl(work_w,fcntl.F_GETFL)
        tracked_pipe_fds=sorted(f for f in self.openfds if fd_identity(f)[:2]==read_pipe[:2])
        need((flags&os.O_ACCMODE)==os.O_RDONLY and not (flags&os.O_NONBLOCK) and tracked_pipe_fds==[work_w] and work_w in self.openfds and fd_identity(work_w)==write_pipe and (writer_flags&os.O_ACCMODE)==os.O_WRONLY and not (writer_flags&os.O_NONBLOCK),'same source-pinned blocking stdin and sole tracked parent writer before grant')
        need(work_w>2 and work_w not in expected_fds and expected_post[0]==read_pipe,'distinct closed-in-child writer and exact live stdin FD')
        need(time.monotonic()<self.state.end-CLEANUP_RESERVE and not self.poll_exit(),'live process and original deadline before grant')
        write_count=os.write(work_w,PREWORK_GRANT);grant_time=time.monotonic()-self.state.start
        need(write_count==len(PREWORK_GRANT),'exact one-byte workload grant')
        self.close(work_w);close_time=time.monotonic()-self.state.start
        try:os.fstat(work_w)
        except OSError as exc:need(exc.errno==errno.EBADF,'actual closed prework writer')
        else:raise Hold('prework writer still open')
        need(work_w not in self.openfds,'closed sole prework writer, actual stdin EOF enabled')
        self.positive_prework={'protocol':PREWORK_PROTOCOL,'marker_sha256':sha(PREWORK_READY),'marker_bytes':len(PREWORK_READY),'marker_elapsed_s':marker_time,'exec_verified_elapsed_s':exec_time,'last_live_sample_elapsed_s':sample.now-self.state.start,'identity':dataclasses.asdict(observed),'positive_exec_sha256':sha(canon(self.exec_evidence)),'status_eof':True,'child_tasks':[pid],'remaining_child_descendants':[],'pidfd_number':self.pidfd,'pidfd_fdinfo':info.decode('ascii'),'pidfd_poll_events':[],'stdin_identity':read_pipe,'stdin_access_mode':flags&os.O_ACCMODE,'stdin_blocking':not bool(flags&os.O_NONBLOCK),'parent_writer_fd':work_w,'parent_writer_identity':write_pipe,'parent_writer_access_mode':writer_flags&os.O_ACCMODE,'parent_writer_blocking':not bool(writer_flags&os.O_NONBLOCK),'tracked_parent_pipe_fds':tracked_pipe_fds,'grant_hex':PREWORK_GRANT.hex(),'grant_written_bytes':write_count,'grant_elapsed_s':grant_time,'writer_closed':True,'writer_close_errno':errno.EBADF,'writer_close_elapsed_s':close_time}
        self.state.grant_prework(self.positive_prework,time.monotonic())
        while not self.reaped or not {'stdout','stderr'}<=self.eof:
            self.pump();self.poll_exit();self.sample()
        need(self.code==0,'native nonzero exit');again,st2=hash_fd(self.execfd,16*MIB);need(again==h and (st2.st_dev,st2.st_ino)==(st.st_dev,st.st_ino),'unchanged pinned executable after native')
        need(self.spec.verify_provenance() is True,'unchanged exact source/artifact proof')
        result=self.spec.verify_receipts(bytes(self.out),bytes(self.err));need(type(result) is dict and result.get('verified') is True,'exact receipt adapter proof')
        self.state.finish(self.code,{'stdout','stderr','status'}<=self.eof,True,proc_children(os.getpid()),self.reaped,self.sample(cleanup=True))
        return result

def run_prework_arm(workspace,output,spec,coordination_lock):
    """Strict orchestrator. Never called by model; no generic CLI.
    Caller must be a dedicated fresh process with actual external slot approval.
    `spec` is a reviewed exact adapter, never user-supplied arbitrary script.
    """
    require_base_guard();need(getattr(spec,'prework_protocol',None)==PREWORK_PROTOCOL,'exact reviewed prework adapter protocol')
    workspace=pathlib.Path(workspace).resolve(strict=True);output=pathlib.Path(output)
    need(not output.exists() and not output.is_symlink() and output.parent.resolve(strict=True).is_relative_to(workspace),'fresh output under workspace')
    output=output.parent.resolve(strict=True)/output.name
    for d in spec.artifact_roots:
        raw=pathlib.Path(d).absolute();d=raw.resolve(strict=True);need(raw==d and d.is_relative_to(workspace) and not output.is_relative_to(d) and not d.is_relative_to(output),'disjoint artifact/output roots')
    lockpath=pathlib.Path(coordination_lock);need(lockpath.parent.resolve(strict=True).is_relative_to(workspace) and not lockpath.is_symlink(),'private coordination lock scope')
    lock=os.open(lockpath,os.O_CREAT|os.O_RDWR|os.O_CLOEXEC|os.O_NOFOLLOW,0o600)
    try:
        need(stat.S_ISREG(os.fstat(lock).st_mode),'regular lock file');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        output.mkdir(mode=0o700);d=PreworkDriver(workspace,output,spec);result=None;failure=None;failure_oserror=None;remaining=None
        try:result=d.execute()
        except BaseException as e:failure=repr(e);failure_oserror=os_error_detail(e)
        finally:
            try:remaining=d.cleanup()
            except BaseException as e:d.cleanup_errors.append(repr(e));d.cleanup_oserrors.extend([os_error_detail(e)] if isinstance(e,OSError) else [])
        if failure is None and d.state.phase!='pass':failure='no positive PASS state'
        if d.cleanup_errors or remaining!=[] or (d.pid is not None and not d.reaped):failure=(failure or '')+'; owned cleanup HOLD'
        try:
            write_new(output/'native.stdout',d.out);write_new(output/'native.stderr',d.err);write_new(output/'gate-status.partial',d.status)
            now=time.monotonic();need(now<d.state.end,'180s overall guard including cleanup/capture')
            need(shutil.disk_usage(workspace).free>=WORK_MIN and shutil.disk_usage('/tmp').free>=TMP_MIN and logical_size((*spec.artifact_roots,output),d.scratch_identities)<=SCRATCH_MAX,'final disk gates')
        except BaseException as e:failure=(failure or '')+'; '+repr(e);failure_oserror=failure_oserror or os_error_detail(e)
        terminal={'kind':'new-guard-recovery-candidate-v1','original_guard_recovered':False,'scope':spec.scope,'final_event':'HOLD' if failure else 'PASS','failure':failure,'failure_oserror':failure_oserror,'exit_readiness_revision':EXIT_READINESS_REVISION,'prework_revision':PREWORK_REVISION,'fd_exit_revision':FD_EXIT_REVISION,'fd_exit_race':d.fd_exit_race,'positive_prework':d.positive_prework,'exit_race':d.exit_race,'cleanup_oserrors':d.cleanup_oserrors,'phase':d.state.phase,'quiet_cpu_samples':d.quiet_samples,'positive_preexec':d.ready_evidence,'positive_exec':d.exec_evidence,'result':result if failure is None else None,'typed_native_failure':spec.diagnose_failure(bytes(d.out),bytes(d.err)) if failure and d.code==2 and hasattr(spec,'diagnose_failure') else None,'cleanup_errors':d.cleanup_errors,'remaining_owned_children':remaining,'child_reaped':d.reaped,'exitcode':d.code,'stdout_sha256':sha(d.out),'stderr_sha256':sha(d.err),'stdout_bytes':len(d.out),'stderr_bytes':len(d.err),'gate_status_sha256':sha(d.status),'peak_aggregate_rss':d.state.peak,'workspace_free_min':d.state.min_work,'tmp_free_min':d.state.min_tmp,'scratch_peak':d.state.peak_scratch,'elapsed_s':time.monotonic()-d.state.start}
        if failure is None:
            try:prework_terminal(g.unique_json(canon(terminal)),bytes(d.out),bytes(d.err),bytes(d.status))
            except BaseException as e:
                failure=repr(e);terminal['failure']=failure;terminal['failure_oserror']=os_error_detail(e);terminal['result']=None;terminal['final_event']='HOLD'
        # PASS exists only as the actual returned result after exact marker/readback
        # and deadline. Disk marker is deliberately a *candidate*, not standalone PASS.
        # The CI controller must observe normal completion + returned result and verify files;
        # a missing return/crash/late marker is HOLD, never infer PASS from disk.
        terminal['final_event']='HOLD' if failure else 'PASS_PENDING_COMPLETION_MARKER'
        raw=canon(terminal)+b'\n';write_new(output/'terminal.json',raw)
        need(read_regular(output/'terminal.json',MIB)==raw,'terminal readback')
        if failure is None:
            need(time.monotonic()<d.state.end and not proc_children(os.getpid()) and d.reaped,'final cleanup/deadline before marker')
            marker=canon({'kind':'new-guard-completion-candidate-v1','terminal_sha256':sha(raw),'completion_candidate':True})+b'\n'
            markerpath=output/'completion.json'
            try:
                write_new(markerpath,marker);actual_raw=read_regular(output/'terminal.json',MIB);actual_marker=read_regular(markerpath,4096);remaining_now=proc_children(os.getpid());completion_check(d.state.end,time.monotonic(),remaining_now,d.reaped,raw,actual_raw,marker,actual_marker)
            except BaseException:
                # Invalidate marker, confirm absent, preserve pending terminal as HOLD.
                if markerpath.exists():markerpath.unlink()
                need(not markerpath.exists(),'completion marker invalidated');raise
            terminal['final_event']='PASS'
        return terminal
    finally:os.close(lock)
