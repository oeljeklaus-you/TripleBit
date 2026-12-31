"""Exact finite stable-maps custody qualification; no generic executable entry."""
from prework_guard import *
import prework_guard as prior
import finite_kernel_exit_observer as oracle
import smf_fd_scope as smf
import platform, struct
import default_scope_capture as ds
import default_scope_observer as dso
def verify_maps_witness(d):
    m=d['stable_maps'];need(type(m) is dict and set(m)=={'kind','owner_uid','initial','last','stop','samples'} and m['kind']==smf.REVISION and type(m['owner_uid']) is int and m['owner_uid']==os.getuid()>0 and type(m['samples']) is int and m['samples']>0,'actual owner and bounded positive maps sample witness')
    ident=d['positive_exec']['identity'];pf=d['positive_prework']['pidfd_number'];pre=d['positive_preexec']['observed_fds'];start=m['initial'];last=m['last'];stop=m['stop']
    need(smf.verify(start,ident,pf,pre,m['owner_uid'],True) is True and smf.verify(stop,ident,pf,pre,m['owner_uid'],False,start) is True and smf.verify(last,ident,pf,pre,m['owner_uid'],False,stop) is True,'exact initial, stopped and final current maps metadata')
    e=d['positive_exec'];p=d['positive_prework'];x=d['ptrace_exit_stop']
    need(start['fdmap_before']==e['expected_fds']==e['observed_fds']==stop['fdmap_before']==last['fdmap_before']==x['proc_fds'] and start['pidfd_info_before']==p['pidfd_fdinfo']==x['fdinfo'],'actual exact stable descriptor from pre-G through kernel stop')
    need(0<p['marker_elapsed_s']<=start['elapsed_s']<=p['exec_verified_elapsed_s']<=p['grant_elapsed_s']<=p['writer_close_elapsed_s']<=x['wait_elapsed_s']<=stop['elapsed_s']<=last['elapsed_s']<=x['elapsed_s']<d['elapsed_s']<DEADLINE,'actual marker, maps admission, G+EOF, stop metadata and unchanged cleanup order')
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
    need(rfd==ready['observed_fds'] and efd==exe['observed_fds'] and len(rfd)==6 and set(efd)=={'0','1','2','3'} and all(efd[k]==rfd[k] for k in ('0','1','2')),'positive exact six-FD preexec and three inherited stdio plus independently pinned maps FD')
    need(all(type(k) is str and k.isdigit() and type(v) is list and len(v)==4 and all(type(x) is int and x>=0 for x in v) for k,v in rfd.items()),'canonical complete FD identity')
    extras={k:v for k,v in rfd.items() if k not in ('0','1','2')};pinned=[v for v in extras.values() if v[:2]==[ident['dev'],ident['ino']]]
    need(len(pinned)==1 and pinned[0][2:]==[stat.S_IFREG,os.O_CLOEXEC] and all(v[3]==os.O_CLOEXEC for v in extras.values()) and all(efd[k][3]==0 for k in ('0','1','2')) and efd['3'][3]==os.O_CLOEXEC,'pinned executable FD and exact close-on-exec evidence')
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
    need(disk['fd_exit_race'] is None and disk['exit_race'] is None and fd_exit_terminal(disk,stdout,stderr,status) is True,'no exit race exemption for exact stable descriptor proof')
    verify_maps_witness(disk)
    need(oracle.verify(disk,stdout,stderr,status) is True,'exact independent fixed finite kernel exit proof')
    return True

def validate_completion(returned,terminal_bytes,marker_bytes,stdout,stderr,status,elapsed):
    """Independent envelope validation only after actual observed launcher return."""
    need(type(returned) is dict and returned.get('final_event')=='PASS' and type(elapsed) in (int,float) and math.isfinite(elapsed) and 0<elapsed<DEADLINE,'actual normal bounded controller return')
    disk=g.unique_json(terminal_bytes);marker=g.unique_json(marker_bytes)
    need(terminal_bytes==canon({**returned,'final_event':'PASS_PENDING_COMPLETION_MARKER'})+b'\n' and marker_bytes==canon({'kind':'new-guard-completion-candidate-v1','terminal_sha256':sha(terminal_bytes),'completion_candidate':True})+b'\n' and type(marker) is dict,'exact return, terminal, and candidate marker readback')
    need(prework_terminal(disk,stdout,stderr,status) is True,'exact independent prework terminal')
    return disk

class TraceDriver(prior.PreworkDriver):
    def __init__(self,workspace,root,spec,diagnostic):
        super().__init__(workspace,root,spec)
        self.diagnostic=diagnostic;self.diagnostic_wait_event=None
        self.trace_attach=None;self.trace_stop=None;self.trace_continue=None;self.trace_actions=[];self.cleaning=False
        self.ptrace=None;self.trace_cont_admitted=False
        self.default_scope_before=None;self.default_scope_after=None;self.default_scope_records=[]
        self.maps_initial=None;self.maps_stop=None;self.maps_last=None;self.maps_samples=0
    def recover_exe_exit_race(self,exc,observed,cleanup):raise exc
    def recover_fd_directory_exit(self,exc,observed,cleanup,actual_exe,limits):raise exc
    def sample(self,cleanup=False):
        # Base complete FD/RSS/disk/quiet checks unchanged. Additional exact maps metadata.
        # Never recover any ENOENT/EACCES, even if subsequent inventory would look valid.
        if self.state.executed and not self.reaped:
            q=smf.capture(self.pid,self.pidfd,self.identity,self.ready_evidence['expected_fds'],self.state.start,False,self.maps_last)
            self.maps_last=q;self.maps_samples+=1
        return super().sample(cleanup)
    def cleanup(self):
        self.cleaning=True
        return super().cleanup()
    def raw_call(self,request):
        # Exactly four requests; no arbitrary caller-controlled pid or data.
        need(not self.cleaning and self.pid==self.identity.pid and not self.reaped and check_pidfd(self.pidfd,self.pid) and proc_children(os.getpid())=={self.pid},'exact owned child and bound PIDFD')
        allowed=(oracle.SEIZE,oracle.GETSIGINFO,oracle.GETEVENTMSG,oracle.CONT)
        need(len(self.trace_actions)<4 and request==allowed[len(self.trace_actions)],'exact one ordered trace request')
        label=0;buf=None;arg=0
        if request==oracle.SEIZE:arg=oracle.OPTIONS;label=arg
        elif request==oracle.GETSIGINFO:buf=(ctypes.c_ubyte*128)();arg=ctypes.addressof(buf);label='siginfo-output'
        elif request==oracle.GETEVENTMSG:buf=(ctypes.c_ubyte*8)();arg=ctypes.addressof(buf);label='eventmsg-output'
        need(self.ptrace is not None and (request==oracle.SEIZE or self.trace_stop is not None) and (request!=oracle.CONT or self.trace_cont_admitted is True),'kernel exit stop and completed live proof before read/continue')
        ctypes.set_errno(0)
        ret=self.ptrace(request,self.pid,None,arg);err=ctypes.get_errno()
        self.trace_actions.append({'request':request,'pid':self.pid,'addr':0,'data':label,'return':ret,'errno':err,'elapsed_s':time.monotonic()-self.state.start})
        need(ret==0 and err==0,'ptrace request denied or failed; HOLD without privilege change')
        return bytes(buf) if buf is not None else None
    def snapshot(self,stopped):
        p=self.pid;parent=os.getpid()
        info=proc_bytes(f'/proc/self/fdinfo/{self.pidfd}').decode('ascii')
        g.exit_pidfd_binding(info.encode('ascii'),p)
        poller=select.poll();poller.register(self.pidfd,select.POLLIN);events=poller.poll(0)
        tasks=[int(t) for t in os.listdir(f'/proc/{p}/task')];desc=sorted(proc_children(p));owned=sorted(proc_children(parent))
        observed=proc_identity(p,self.identity.dev,self.identity.ino);need(observed==self.identity and events==[] and tasks==owned==[p] and desc==[],'exact live traced identity, sole owned task, no descendants')
        f=proc_fds(p);limits=proc_limits(p);rawstat=proc_bytes(f'/proc/{p}/stat').decode('ascii');rawstatus=proc_bytes(f'/proc/{p}/status').decode('ascii')
        oracle.raw_state(rawstat,rawstatus,dataclasses.asdict(observed),parent,stopped)
        expected=self.expected_post if stopped else self.ready_evidence['expected_fds']
        need(f==expected and limits==(AS_SOFT,AS_HARD),'exact complete current FD map and limits')
        evidence={'identity':dataclasses.asdict(observed),'pidfd':self.pidfd,'fdinfo':info,'pidfd_poll':[],'tasks':tasks,'owned':owned,'desc':desc,'proc_fds':f,'limits':list(limits),'proc_stat':rawstat,'proc_status':rawstatus}
        if stopped:
            inode=os.stat(f'/proc/{p}/exe');need((inode.st_dev,inode.st_ino)==(observed.dev,observed.ino),'exact actual stopped executable')
            evidence['exe']=[inode.st_dev,inode.st_ino]
            self.maps_stop=smf.capture(self.pid,self.pidfd,self.identity,self.ready_evidence['expected_fds'],self.state.start,False,self.maps_last)
            self.maps_last=self.maps_stop
        return evidence
    def attach_owned(self):
        need(platform.machine()=='x86_64' and platform.system()=='Linux' and ctypes.sizeof(ctypes.c_ulong)==8,'exact reviewed x86_64 Linux trace ABI')
        need(self.state.phase=='ready' and not self.preexec_ack_sent and not self.state.work_granted,'no G before trace attach')
        ptrace=ctypes.CDLL(None,use_errno=True).ptrace;ptrace.restype=ctypes.c_long
        ptrace.argtypes=[ctypes.c_ulong,ctypes.c_int,ctypes.c_void_p,ctypes.c_void_p];self.ptrace=ptrace
        self.raw_call(oracle.SEIZE)
        self.trace_attach=self.snapshot(False);self.trace_attach.update({'supervisor_pid':os.getpid(),'elapsed_s':time.monotonic()-self.state.start})
        self.sample()
    def poll_exit(self):
        if self.pid is None or self.reaped:return self.reaped
        p,s=os.waitpid(self.pid,os.WNOHANG|0x40000000)
        if p==0:return False
        self.diagnostic_wait_event={'wait_pid':p,'wait_status':s,'wait_elapsed_s':time.monotonic()-self.state.start}
        need(p==self.pid,'exact owned waitpid event')
        if os.WIFEXITED(s) or os.WIFSIGNALED(s):
            self.reaped=True;self.code=os.waitstatus_to_exitcode(s)
            if self.cleaning:return True
            raise Hold('ordinary exit before exact kernel event')
        if self.cleaning:
            # Existing cleanup sent owned PIDFD SIGKILL. Never CONT unexpected stop.
            return False
        need(self.state.work_granted and self.trace_attach is not None and self.trace_stop is None and s==oracle.STOP and os.WIFSTOPPED(s) and os.WSTOPSIG(s)==5,'only exact kernel PTRACE_EVENT_EXIT after G')
        self.trace_stop={'wait_pid':p,'wait_status':s,'wait_elapsed_s':time.monotonic()-self.state.start}
        self.diagnostic_wait_event=dict(self.trace_stop)
        self.diagnostic.stage('kernel-exit-stop',self,dict(self.trace_stop))
        return True
    def stream_proof(self):
        streams=(bytes(self.out),bytes(self.err),bytes(self.status))
        return {'stream_hashes':[sha(v) for v in streams],'stream_sizes':[len(v) for v in streams]}
    def sample_proof(self,s):
        return {'elapsed_s':s.now-self.state.start,'rss':s.rss,'workspace':s.workspace,'tmp':s.tmp,'scratch':s.scratch}
    def finish_kernel_exit(self):
        x=self.trace_stop
        need(x is not None and not self.reaped and self.state.work_granted,'actual stopped kernel exit event')
        sig=self.raw_call(oracle.GETSIGINFO);msg=self.raw_call(oracle.GETEVENTMSG)
        need(oracle.raw_event(x['wait_pid'],x['wait_status'],sig.hex(),msg.hex()),'exact raw kernel exit event')
        x.update({'siginfo_hex':sig.hex(),'eventmsg_hex':msg.hex()})
        x.update(self.snapshot(True))
        need(x['fdinfo']==self.positive_prework['pidfd_fdinfo'],'same actual PIDFD through prework and traced stop')
        ds.capture(self,'kernel-exit-stop')
        # Child cannot produce more userspace data. Explicitly drain all pipes to EAGAIN.
        for key in list(self.sel.get_map().values()):
            if key.data=='pidfd':continue
            need(key.data in ('stdout','stderr'),'status EOF already verified')
            b={'stdout':self.out,'stderr':self.err}[key.data]
            while True:
                need(time.monotonic()<self.state.end-CLEANUP_RESERVE,'bounded stopped output drain')
                try:chunk=os.read(key.fd,65536)
                except BlockingIOError:break
                need(chunk and len(self.out)+len(self.err)+len(chunk)<=OUTPUT_MAX,'no early EOF or excess at exit stop');b.extend(chunk)
        need(self.eof=={'status'} and not self.status,'exact status-only EOF at stopped event')
        result=self.spec.verify_receipts(bytes(self.out),bytes(self.err));need(result.get('verified') is True,'exact complete finite receipt before CONT')
        # Stricter aggregate virtual bound while no workload can run after kernel exit.
        child_vms=oracle.raw_state(x['proc_stat'],x['proc_status'],self.exec_evidence['identity'],os.getpid(),True)
        cap=AS_HARD-child_vms
        parent_status=proc_bytes('/proc/self/status').decode('ascii')
        rows=[line.split() for line in parent_status.splitlines() if line.startswith('VmSize:')]
        need(len(rows)==1 and rows[0][2]=='kB' and 0<child_vms<=AS_SOFT and int(rows[0][1])*1024<cap,'strict aggregate virtual budget')
        resource.setrlimit(resource.RLIMIT_AS,(cap,cap));need(resource.getrlimit(resource.RLIMIT_AS)==(cap,cap),'only lower supervisor AS limit for exit')
        x.update(self.stream_proof());x.update({'eof':sorted(self.eof),'drained_to_eagain':True,'receipt_sha256':sha(canon(result)),'supervisor_as':list(resource.getrlimit(resource.RLIMIT_AS)),'child_vms':child_vms,'sample':self.sample_proof(self.sample()),'elapsed_s':time.monotonic()-self.state.start})
        need(time.monotonic()<self.state.end-CLEANUP_RESERVE,'original reserve before sole final CONT')
        self.trace_cont_admitted=True;self.raw_call(oracle.CONT)
        # Only actual kernel teardown follows; no volatile live FD denial is accepted.
        z={};self.trace_continue=z
        before=proc_bytes(f'/proc/self/fdinfo/{self.pidfd}');need(before.decode('ascii')==x['fdinfo'],'same PIDFD before final wait')
        start=time.monotonic();budget=g.exit_wait_budget_ms(start-self.state.start)
        poller=select.poll();poller.register(self.pidfd,select.POLLIN);ev=poller.poll(budget);elapsed=time.monotonic()-start
        g.exit_wait_interval(start-self.state.start,budget,elapsed);g.exit_poll_ready(self.pidfd,ev)
        after=proc_bytes(f'/proc/self/fdinfo/{self.pidfd}');need(after==before and check_pidfd(self.pidfd,self.pid),'same PIDFD after actual readiness')
        p,s=os.waitpid(self.pid,os.WNOHANG|0x40000000)
        if p!=0:self.diagnostic_wait_event={'wait_pid':p,'wait_status':s,'wait_elapsed_s':time.monotonic()-self.state.start}
        if p==self.pid and (os.WIFEXITED(s) or os.WIFSIGNALED(s)):self.reaped=True;self.code=os.waitstatus_to_exitcode(s)
        g.exit_wait_zero(self.pid,p,s)
        z.update({'fdinfo_before':before.decode('ascii'),'fdinfo_after':after.decode('ascii'),'poll_ms':budget,'poll_started_s':start-self.state.start,'poll_elapsed_s':elapsed,'pidfd_events':[list(v) for v in ev],'wait_pid':p,'wait_status':s,'wait_elapsed_s':time.monotonic()-self.state.start})
        while self.eof!={'status','stdout','stderr'}:
            self.pump();self.post_reap_sample()
        need(self.stream_proof()=={k:x[k] for k in ('stream_hashes','stream_sizes')} and not proc_children(os.getpid()),'unchanged exact output and no descendants after kernel exit')
        z.update(self.stream_proof());z.update({'eof':sorted(self.eof),'owned':sorted(proc_children(os.getpid())),'sample':self.sample_proof(self.post_reap_sample())})

    def execute(self):
        # Adapter selection and authorization remain outside this mechanism.
        need(len(os.listdir('/proc/self/task'))==1 and not proc_children(os.getpid()),'single-threaded exclusive supervisor')
        need(ctypes.CDLL(None,use_errno=True).prctl(36,1,0,0,0)==0,'subreaper')
        resource.setrlimit(resource.RLIMIT_AS,(AS_HARD,AS_HARD));need(resource.getrlimit(resource.RLIMIT_AS)==(AS_HARD,AS_HARD),'supervisor AS cap')
        need(self.spec.verify_ordinary_ci() is True and self.spec.verify_runtime_approval() is True and self.spec.verify_provenance() is True,'exact ordinary CI, explicit new guard approval, and source/artifact admission')
        need(self.spec.allocator=='default','distinct exact default allocator scope');self.default_scope_before=ds.supervisor()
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
        self.attach_owned()
        ds.capture(self,'preexec')
        self.status.clear();need(os.write(ack_w,b'G')==1,'positive exec ACK sent');self.close(ack_w);self.preexec_ack_sent=True;self.trace_attach['preexec_ack_elapsed_s']=time.monotonic()-self.state.start
        while 'status' not in self.eof or bytes(self.out)!=PREWORK_READY:
            need(not self.poll_exit(),'child exited before verified prework exec');self.sample();self.pump();need(not self.status,'exec status error')
        need(not self.poll_exit() and bytes(self.out)==PREWORK_READY and not self.err and not ({'stdout','stderr'}&self.eof) and not self.status,'exact live prework marker and status EOF')
        marker_time=time.monotonic()-self.state.start
        exe=os.stat(f'/proc/{pid}/exe')
        self.maps_initial=smf.capture(pid,self.pidfd,self.identity,expected_fds,self.state.start,True)
        self.maps_last=self.maps_initial
        expected_post={int(k):tuple(v) for k,v in self.maps_initial['fdmap_before'].items()}
        fdobs=proc_fds(pid);self.expected_post=expected_post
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
        ds.capture(self,'live-before-grant')
        need(time.monotonic()<self.state.end-CLEANUP_RESERVE and not self.poll_exit(),'same live child and original deadline after scope verification before grant')
        write_count=os.write(work_w,PREWORK_GRANT);grant_time=time.monotonic()-self.state.start
        need(write_count==len(PREWORK_GRANT),'exact one-byte workload grant')
        self.close(work_w);close_time=time.monotonic()-self.state.start
        try:os.fstat(work_w)
        except OSError as exc:need(exc.errno==errno.EBADF,'actual closed prework writer')
        else:raise Hold('prework writer still open')
        need(work_w not in self.openfds,'closed sole prework writer, actual stdin EOF enabled')
        self.positive_prework={'protocol':PREWORK_PROTOCOL,'marker_sha256':sha(PREWORK_READY),'marker_bytes':len(PREWORK_READY),'marker_elapsed_s':marker_time,'exec_verified_elapsed_s':exec_time,'last_live_sample_elapsed_s':sample.now-self.state.start,'identity':dataclasses.asdict(observed),'positive_exec_sha256':sha(canon(self.exec_evidence)),'status_eof':True,'child_tasks':[pid],'remaining_child_descendants':[],'pidfd_number':self.pidfd,'pidfd_fdinfo':info.decode('ascii'),'pidfd_poll_events':[],'stdin_identity':read_pipe,'stdin_access_mode':flags&os.O_ACCMODE,'stdin_blocking':not bool(flags&os.O_NONBLOCK),'parent_writer_fd':work_w,'parent_writer_identity':write_pipe,'parent_writer_access_mode':writer_flags&os.O_ACCMODE,'parent_writer_blocking':not bool(writer_flags&os.O_NONBLOCK),'tracked_parent_pipe_fds':tracked_pipe_fds,'grant_hex':PREWORK_GRANT.hex(),'grant_written_bytes':write_count,'grant_elapsed_s':grant_time,'writer_closed':True,'writer_close_errno':errno.EBADF,'writer_close_elapsed_s':close_time}
        self.state.grant_prework(self.positive_prework,time.monotonic())
        self.diagnostic.stage('grant-eof',self,{'positive_prework_sha256':sha(canon(self.positive_prework)),'grant_hex':self.positive_prework['grant_hex'],'grant_written_bytes':self.positive_prework['grant_written_bytes'],'writer_closed':self.positive_prework['writer_closed'],'writer_close_errno':self.positive_prework['writer_close_errno'],'grant_elapsed_s':self.positive_prework['grant_elapsed_s'],'writer_close_elapsed_s':self.positive_prework['writer_close_elapsed_s'],'positive_exec_sha256':self.positive_prework['positive_exec_sha256'],'pidfd_info_sha256':sha(self.positive_prework['pidfd_fdinfo'].encode('ascii')),'fd3_identity':self.exec_evidence['observed_fds'][3]})
        while self.trace_stop is None:
            self.pump()
            if not self.poll_exit():self.sample()
        self.finish_kernel_exit()
        self.default_scope_after=ds.supervisor()
        need(self.code==0,'native nonzero exit');again,st2=hash_fd(self.execfd,16*MIB);need(again==h and (st2.st_dev,st2.st_ino)==(st.st_dev,st.st_ino),'unchanged pinned executable after native')
        need(self.spec.verify_provenance() is True,'unchanged exact source/artifact proof')
        result=self.spec.verify_receipts(bytes(self.out),bytes(self.err));need(type(result) is dict and result.get('verified') is True,'exact receipt adapter proof')
        self.state.finish(self.code,{'stdout','stderr','status'}<=self.eof,True,proc_children(os.getpid()),self.reaped,self.sample(cleanup=True))
        return result

def run_prework_arm(workspace,output,spec,coordination_lock,diagnostic):
    """Strict orchestrator. Never called by model; no generic CLI.
    Caller must be a dedicated fresh process with actual external slot approval.
    `spec` is a reviewed exact adapter, never user-supplied arbitrary script.
    """
    require_base_guard()
    import finite_adapter as adapter
    import finite_provider as provider
    import finite_scope as scope
    need(type(spec) is adapter.Adapter and spec.mode in scope.ROLES and spec.scope==oracle.SCOPE and spec.prework_protocol==PREWORK_PROTOCOL,'exact fixed finite stable maps adapter')
    selected=provider.selection(pathlib.Path('/bench'));need(spec.mode in selected['sequence'],'exact selected qualification role')
    need(spec.mode=='U-S-diagnostic' and selected['group']=='u-diagnostic' and diagnostic.binding['role']==spec.mode and diagnostic.binding['index']==0,'one distinct fixed diagnostic arm')
    kind,mode,shape=scope.ROLES[spec.mode]
    expected=pathlib.Path('/bench/finite-artifacts')/(kind+'-binary')
    pin=provider.pins()['binaries'][kind]
    need(spec.binary==expected and spec.argv==[str(expected),mode,shape] and spec.artifact_roots==(expected.parent,) and spec.binary_sha==pin['sha256'] and spec.binary_size==pin['size'] and spec.allocator=='default','exact private finite binary, pin, argv and allocator')
    workspace=pathlib.Path(workspace).resolve(strict=True);output=pathlib.Path(output)
    need(not output.exists() and not output.is_symlink() and output.parent.resolve(strict=True).is_relative_to(workspace),'fresh output under workspace')
    output=output.parent.resolve(strict=True)/output.name
    for d in spec.artifact_roots:
        raw=pathlib.Path(d).absolute();d=raw.resolve(strict=True);need(raw==d and d.is_relative_to(workspace) and not output.is_relative_to(d) and not d.is_relative_to(output),'disjoint artifact/output roots')
    lockpath=pathlib.Path(coordination_lock);need(lockpath.parent.resolve(strict=True).is_relative_to(workspace) and not lockpath.is_symlink(),'private coordination lock scope')
    lock=os.open(lockpath,os.O_CREAT|os.O_RDWR|os.O_CLOEXEC|os.O_NOFOLLOW,0o600)
    try:
        need(stat.S_ISREG(os.fstat(lock).st_mode),'regular lock file');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        output.mkdir(mode=0o700);d=TraceDriver(workspace,output,spec,diagnostic);result=None;failure=None;failure_oserror=None;remaining=None
        try:
            diagnostic.stage('driver-ready',d)
            result=d.execute()
        except BaseException as e:
            failure=repr(e);failure_oserror=os_error_detail(e)
            diagnostic.first_error(e,'execute-before-cleanup',d)
        finally:
            try:remaining=d.cleanup()
            except BaseException as e:
                diagnostic.first_error(e,'cleanup',d)
                d.cleanup_errors.append(repr(e));d.cleanup_oserrors.extend([os_error_detail(e)] if isinstance(e,OSError) else [])
        if failure is None and d.state.phase!='pass':failure='no positive PASS state'
        if d.cleanup_errors or remaining!=[] or (d.pid is not None and not d.reaped):failure=(failure or '')+'; owned cleanup HOLD'
        try:
            write_new(output/'native.stdout',d.out);write_new(output/'native.stderr',d.err);write_new(output/'gate-status.partial',d.status)
            if failure is None:
                scope_raw=canon(ds.witness(d))+b'\n';write_new(output/'default-scope.json',scope_raw)
                need(read_regular(output/'default-scope.json',MIB)==scope_raw,'exact actual default scope witness readback')
            now=time.monotonic();need(now<d.state.end,'180s overall guard including cleanup/capture')
            need(shutil.disk_usage(workspace).free>=WORK_MIN and shutil.disk_usage('/tmp').free>=TMP_MIN and logical_size((*spec.artifact_roots,output),d.scratch_identities)<=SCRATCH_MAX,'final disk gates')
        except BaseException as e:
            diagnostic.first_error(e,'post-cleanup-capture',d)
            failure=(failure or '')+'; '+repr(e);failure_oserror=failure_oserror or os_error_detail(e)
        terminal={'kind':'new-guard-recovery-candidate-v1','original_guard_recovered':False,'scope':spec.scope,'final_event':'HOLD' if failure else 'PASS','failure':failure,'failure_oserror':failure_oserror,'exit_readiness_revision':EXIT_READINESS_REVISION,'prework_revision':PREWORK_REVISION,'fd_exit_revision':FD_EXIT_REVISION,'fd_exit_race':d.fd_exit_race,'positive_prework':d.positive_prework,'stable_maps':{'kind':smf.REVISION,'owner_uid':os.getuid(),'initial':d.maps_initial,'last':d.maps_last,'stop':d.maps_stop,'samples':d.maps_samples},'ptrace_revision':oracle.REVISION,'ptrace_attach':d.trace_attach,'ptrace_exit_stop':d.trace_stop,'ptrace_continue':d.trace_continue,'ptrace_actions':d.trace_actions,'exit_race':d.exit_race,'cleanup_oserrors':d.cleanup_oserrors,'phase':d.state.phase,'quiet_cpu_samples':d.quiet_samples,'positive_preexec':d.ready_evidence,'positive_exec':d.exec_evidence,'result':result if failure is None else None,'typed_native_failure':spec.diagnose_failure(bytes(d.out),bytes(d.err)) if failure and d.code==2 and hasattr(spec,'diagnose_failure') else None,'cleanup_errors':d.cleanup_errors,'remaining_owned_children':remaining,'child_reaped':d.reaped,'exitcode':d.code,'stdout_sha256':sha(d.out),'stderr_sha256':sha(d.err),'stdout_bytes':len(d.out),'stderr_bytes':len(d.err),'gate_status_sha256':sha(d.status),'peak_aggregate_rss':d.state.peak,'workspace_free_min':d.state.min_work,'tmp_free_min':d.state.min_tmp,'scratch_peak':d.state.peak_scratch,'elapsed_s':time.monotonic()-d.state.start}
        if failure is None:
            try:
                prework_terminal(g.unique_json(canon(terminal)),bytes(d.out),bytes(d.err),bytes(d.status))
                dso.verify_scope(read_regular(output/'default-scope.json',MIB),g.unique_json(canon(terminal)))
            except BaseException as e:
                diagnostic.first_error(e,'post-cleanup-terminal-validation',d)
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
