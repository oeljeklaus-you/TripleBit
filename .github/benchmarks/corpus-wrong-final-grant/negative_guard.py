"""Single fixed negative synthetic witness driver. No positive grant or arbitrary byte/target."""
import sys
sys.path.insert(1,'/bench-code')
from corpus_guard import *
import corpus_guard as positive
import negative_observer as oracle
import struct
NEG_SCOPE=oracle.NEG_SCOPE
NEG_PROTOCOL=oracle.NEG_PROTOCOL
NEG_RESULT=oracle.NEG_RESULT
NEG_PENDING=oracle.NEG_PENDING
class NegativeDriver(positive.CorpusDriver):
    def __init__(self,workspace,root,spec):
        super().__init__(workspace,root,spec)
        self.negative_grant=None
        self.negative_intent=None
        self.negative_intent_sha256=None
        self.negative_armed=False
        self.negative_continued=False
    def pump(self,timeout=POLL):
        if not self.negative_armed:
            return super().pump(timeout)
        g.Driver.pump(self,timeout)
        need(not self.err and not self.status and bytes(self.out)==PREWORK_READY+CLOSED,'no extra/error/positive output after fixed wrong final grant')
        if not self.negative_continued:
            need(self.eof=={'status'},'status-only EOF before admitted negative CONT')
    def poll_exit(self):
        if self.pid is None or self.reaped:return self.reaped
        p,s=os.waitpid(self.pid,os.WNOHANG|0x40000000)
        if p==0:return False
        need(p==self.pid,'exact owned waitpid event')
        if os.WIFEXITED(s) or os.WIFSIGNALED(s):
            self.reaped=True;self.code=os.waitstatus_to_exitcode(s)
            if self.cleaning:return True
            raise Hold('ordinary exit before exact negative kernel event')
        if self.cleaning:return False
        need(self.negative_armed and not self.state.work_granted and self.negative_grant is not None and self.trace_attach is not None and self.trace_stop is None and s==oracle.STOP and os.WIFSTOPPED(s) and os.WSTOPSIG(s)==5,'only exact kernel exit event observed after X writer close')
        self.trace_stop={'wait_pid':p,'wait_status':s,'wait_elapsed_s':time.monotonic()-self.state.start}
        return True
    def post_reap_sample(self):
        need(self.reaped and self.code==2 and not proc_children(os.getpid()) and self.negative_continued,'exact owned typed2 normal exit before final sample')
        return self.sample()
    def finish_kernel_exit(self):
        x=self.trace_stop
        need(x is not None and not self.reaped and stat.S_IMODE((self.root/'negative-intent.json').lstat().st_mode)==0o400 and self.negative_intent_sha256==sha(read_regular(self.root/'negative-intent.json',MIB)) and self.negative_armed and not self.state.work_granted and self.negative_grant is not None,'actual stopped kernel exit event')
        sig=self.raw_call(oracle.GETSIGINFO);msg=self.raw_call(oracle.GETEVENTMSG)
        need(oracle.raw_event(x['wait_pid'],x['wait_status'],sig.hex(),msg.hex()),'exact raw kernel exit event')
        x.update({'siginfo_hex':sig.hex(),'eventmsg_hex':msg.hex()})
        x.update(self.snapshot(True))
        need(x['fdinfo']==self.negative_grant['pidfd_fdinfo'],'same actual PIDFD through prework and traced stop')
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
        result=oracle.receipts(bytes(self.out),bytes(self.err));need(self.spec.verify_receipts(bytes(self.out),bytes(self.err))==result and self.input_phase=='closed' and self.input_absent and self.ro not in self.openfds and self.corpus['parent_closed_errno']==errno.EBADF,'exact synthetic receipt and capability closure before CONT')
        # Stricter aggregate virtual bound while no workload can run after kernel exit.
        child_vms=oracle.raw_state(x['proc_stat'],x['proc_status'],self.exec_evidence['identity'],os.getpid(),True)
        cap=AS_HARD-child_vms
        parent_status=proc_bytes('/proc/self/status').decode('ascii')
        rows=[line.split() for line in parent_status.splitlines() if line.startswith('VmSize:')]
        need(len(rows)==1 and rows[0][2]=='kB' and 0<child_vms<=AS_SOFT and int(rows[0][1])*1024<cap,'strict aggregate virtual budget')
        resource.setrlimit(resource.RLIMIT_AS,(cap,cap));need(resource.getrlimit(resource.RLIMIT_AS)==(cap,cap),'only lower supervisor AS limit for exit')
        x.update(self.stream_proof());x.update({'eof':sorted(self.eof),'drained_to_eagain':True,'receipt_sha256':sha(canon(result)),'supervisor_as':list(resource.getrlimit(resource.RLIMIT_AS)),'child_vms':child_vms,'sample':self.sample_proof(self.sample()),'elapsed_s':time.monotonic()-self.state.start})
        need(time.monotonic()<self.state.end-CLEANUP_RESERVE,'original reserve before sole final CONT')
        self.trace_cont_admitted=True;self.raw_call(oracle.CONT);self.negative_continued=True
        # Only actual kernel teardown follows; no volatile live FD denial is accepted.
        z={};self.trace_continue=z
        before=proc_bytes(f'/proc/self/fdinfo/{self.pidfd}');need(before.decode('ascii')==x['fdinfo'],'same PIDFD before final wait')
        start=time.monotonic();budget=g.exit_wait_budget_ms(start-self.state.start)
        poller=select.poll();poller.register(self.pidfd,select.POLLIN);ev=poller.poll(budget);elapsed=time.monotonic()-start
        g.exit_wait_interval(start-self.state.start,budget,elapsed);g.exit_poll_ready(self.pidfd,ev)
        after=proc_bytes(f'/proc/self/fdinfo/{self.pidfd}');need(after==before and check_pidfd(self.pidfd,self.pid),'same PIDFD after actual readiness')
        p,s=os.waitpid(self.pid,os.WNOHANG|0x40000000)
        if p==self.pid and (os.WIFEXITED(s) or os.WIFSIGNALED(s)):self.reaped=True;self.code=os.waitstatus_to_exitcode(s)
        need(p==self.pid and type(s) is int and s==0x200 and os.WIFEXITED(s) and os.WEXITSTATUS(s)==2,'exact owned normal typed2 refusal reap')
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
        self.page_size=os.sysconf('SC_PAGE_SIZE')
        need(type(self.page_size) is int and 4096<=self.page_size<=65536 and self.page_size&(self.page_size-1)==0,'actual bounded power-of-two OS page size')
        self.rounded_bytes=((len(PAYLOAD)+self.page_size-1)//self.page_size)*self.page_size
        self.charge_bytes=self.rounded_bytes;self.corpus.update({'page_size':self.page_size,'rounded_bytes':self.rounded_bytes})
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
        need(oracle.exact_access_flags(fcntl.fcntl(stdinfd,fcntl.F_GETFL),os.O_RDONLY,regular=False) and oracle.exact_access_flags(fcntl.fcntl(work_w,fcntl.F_GETFL),os.O_WRONLY,regular=False),'exact blocking one-way prework pipe')
        ro=self.create_corpus();prove_closed(INPUT_FD)
        expected_fds={0:fd_identity(stdinfd,False),1:fd_identity(out_w,False),2:fd_identity(err_w,False),ack_r:fd_identity(ack_r),status_w:fd_identity(status_w),self.execfd:fd_identity(self.execfd)}
        need(INPUT_FD not in expected_fds and ro not in expected_fds,'distinct input capability and existing descriptors');expected_fds[INPUT_FD]=fd_identity(ro,False)
        need(len(expected_fds)==7,'exact seven preexec descriptors');self.sample();pid=os.fork()
        if pid==0:child_input_main(self.execfd,ack_r,status_w,out_w,err_w,stdinfd,ro,self.spec.argv,env,self.root)
        self.pid=pid;self.pidfd=self.fd(os.pidfd_open(pid,0));check_pidfd(self.pidfd,pid)
        for fd in (ack_r,status_w,out_w,err_w,stdinfd):self.close(fd)
        for fd,kind in ((status_r,'status'),(out_r,'stdout'),(err_r,'stderr'),(self.pidfd,'pidfd')):
            os.set_blocking(fd,False) if kind!='pidfd' else None;self.sel.register(fd,selectors.EVENT_READ,kind)
        while b'\n' not in self.status:
            need(not self.poll_exit() and 'status' not in self.eof and not self.out and not self.err,'early EOF/exit/output before READY');self.sample();self.pump()
        identity=self.ready_frame();need(identity.pid==pid and (identity.dev,identity.ino)==(st.st_dev,st.st_ino),'ready child and executable pin');self.identity=identity
        observed=proc_identity(pid,st.st_dev,st.st_ino);fdobs=proc_fds(pid)
        self.corpus['preexec_fdinfo']=child_input_info(pid,fdobs[INPUT_FD],0);self.corpus['preexec_parent']=self.parent_input(0)
        self.corpus['preexec_roles']={'executable':self.execfd,'ack_read':ack_r,'status_write':status_w,'stdin':0,'stdout':1,'stderr':2,'input':INPUT_FD}
        self.corpus['preexec_raw_fds']={str(k):proc_bytes(f'/proc/{pid}/fdinfo/{k}').decode('ascii') for k in fdobs}
        rf={str(k):list(v) for k,v in fdobs.items()};ef={k:v for k,v in rf.items() if k in ('0','1','2','198')}
        need(oracle.preexec_inventory(rf,ef,dataclasses.asdict(observed),self.corpus['preexec_roles'],self.corpus['preexec_raw_fds']) and self.corpus['preexec_raw_fds']['198']==self.corpus['preexec_fdinfo']['raw_fdinfo'],'actual exact source-known roles and raw flags before ACK')
        limits=proc_limits(pid);self.state.ready(identity,observed,limits,expected_fds,fdobs,check_pidfd(self.pidfd,pid),self.sample())
        self.ready_evidence={'identity':dataclasses.asdict(observed),'limits':list(limits),'expected_fds':expected_fds,'observed_fds':fdobs,'ready_frame_sha256':sha(self.status),'pidfd_positive':True}
        again,st2=hash_fd(self.execfd,16*MIB);need(again==h and (st2.st_dev,st2.st_ino)==(st.st_dev,st.st_ino),'exact pinned executable before ACK')
        self.attach_owned()
        self.status.clear();need(os.write(ack_w,b'G')==1,'positive exec ACK sent');self.close(ack_w);self.preexec_ack_sent=True;self.trace_attach['preexec_ack_elapsed_s']=time.monotonic()-self.state.start
        while 'status' not in self.eof or bytes(self.out)!=PREWORK_READY:
            need(not self.poll_exit(),'child exited before verified prework exec');self.sample();self.pump();need(not self.status,'exec status error')
        need(not self.poll_exit() and bytes(self.out)==PREWORK_READY and not self.err and not ({'stdout','stderr'}&self.eof) and not self.status,'exact live prework marker and status EOF')
        marker_time=time.monotonic()-self.state.start
        exe=os.stat(f'/proc/{pid}/exe');fdobs=proc_fds(pid);expected_post={k:v for k,v in expected_fds.items() if k in (0,1,2,INPUT_FD)};self.expected_post=expected_post
        observed=proc_identity(pid,st.st_dev,st.st_ino);limits=proc_limits(pid)
        self.state.exec(observed,limits,fdobs==expected_post,(exe.st_dev,exe.st_ino),check_pidfd(self.pidfd,pid),True,self.sample())
        self.exec_evidence={'identity':dataclasses.asdict(observed),'limits':list(limits),'expected_fds':expected_post,'observed_fds':fdobs,'actual_exe':[exe.st_dev,exe.st_ino],'pidfd_positive':True,'exec_status_eof':True}
        exec_time=time.monotonic()-self.state.start
        self.corpus['exec_fdinfo']=child_input_info(pid,fdobs[INPUT_FD],0);self.corpus['exec_parent']=self.parent_input(0)
        # Source-pinned helper is blocked before run() until the sole writer
        # receives one byte then closes. Exact live checks are mandatory here,
        # never retry an inaccessible or inconsistent FD observation.
        need(self.preexec_ack_sent and not self.state.work_granted and bytes(self.out)==PREWORK_READY and not self.err,'no R or X or positive body before live exec')
        sample=self.sample()
        tasks=os.listdir(f'/proc/{pid}/task');need(tasks==[str(pid)] and not proc_children(pid),'only main task and no descendants before prework grant')
        info=proc_bytes(f'/proc/self/fdinfo/{self.pidfd}');g.exit_pidfd_binding(info,pid)
        poller=select.poll();poller.register(self.pidfd,select.POLLIN);events=poller.poll(0)
        need(events==[] and check_pidfd(self.pidfd,pid) and proc_children(os.getpid())=={pid},'same live owned PIDFD not readable for exit before grant')
        flags=proc_fd_flags(pid,0);writer_flags=fcntl.fcntl(work_w,fcntl.F_GETFL)
        tracked_pipe_fds=sorted(f for f in self.openfds if fd_identity(f)[:2]==read_pipe[:2])
        need(oracle.exact_access_flags(flags,os.O_RDONLY,regular=False) and tracked_pipe_fds==[work_w] and work_w in self.openfds and fd_identity(work_w)==write_pipe and oracle.exact_access_flags(writer_flags,os.O_WRONLY,regular=False),'same source-pinned blocking stdin and sole tracked parent writer before grant')
        need(work_w>2 and work_w not in expected_fds and expected_post[0]==read_pipe,'distinct closed-in-child writer and exact live stdin FD')
        need(time.monotonic()<self.state.end-CLEANUP_RESERVE and not self.poll_exit(),'live process and original deadline before grant')
        self.corpus['read_snapshot']=self.live_input_checkpoint(expected_post,0)
        self.corpus['read_writer']={'fd':work_w,'identity':write_pipe,'tracked':tracked_pipe_fds,'stdin_flags':flags,'writer_flags':writer_flags}
        self.corpus['R_written']=os.write(work_w,b'R');need(self.corpus['R_written']==1,'exact one synthetic read grant')
        self.corpus['R_elapsed_s']=time.monotonic()-self.state.start;self.input_phase='reading'
        while bytes(self.out)!=PREWORK_READY+CLOSED:
            need(not self.poll_exit(),'child exits before exact close marker');self.sample();self.pump()
        need(not self.poll_exit() and not self.err and self.eof=={'status'} and not self.status,'exact live closed marker and status EOF')
        self.corpus['closed_marker_elapsed_s']=time.monotonic()-self.state.start
        normal={k:v for k,v in expected_post.items() if k!=INPUT_FD}
        self.corpus['close_snapshot']=self.live_input_checkpoint(normal,None)
        self.corpus['closed_parent']=self.parent_input(len(PAYLOAD))
        need(self.input_absent,'actual exact FD deletion observed');self.close(ro);self.corpus['parent_closed_elapsed_s']=time.monotonic()-self.state.start
        prove_closed(ro);need(ro not in self.openfds,'parent capability removed')
        self.corpus['parent_closed_errno']=errno.EBADF;self.input_phase='closed';self.expected_post=normal
        # Fresh exact original live checks after independently verified closure, before negative X.
        sample=self.sample()
        need(self.corpus['read_snapshot']['snapshot']['fdinfo']==self.corpus['close_snapshot']['snapshot']['fdinfo']==info.decode('ascii'),'same actual PIDFD across R and closure')
        need(proc_fds(pid)==normal and proc_fd_flags(pid,0)==flags and fcntl.fcntl(work_w,fcntl.F_GETFL)==writer_flags and fd_identity(work_w)==write_pipe and sorted(f for f in self.openfds if fd_identity(f)[:2]==read_pipe[:2])==[work_w] and not self.poll_exit(),'exact restored original FD map and sole writer before G')
        need(time.monotonic()<self.state.end-CLEANUP_RESERVE,'unchanged negative deadline')
        self.negative_intent=g.unique_json(canon({'kind':'fixed-wrong-final-grant-intent-v1','protocol':NEG_PROTOCOL,'identity':dataclasses.asdict(observed),'positive_exec_sha256':sha(canon(execution_wire(self.exec_evidence))),'close_snapshot_sha256':sha(canon(g.unique_json(canon(self.corpus['close_snapshot'])))),'pidfd':self.pidfd,'pidfd_fdinfo':info.decode('ascii'),'closed_parent_offset':len(PAYLOAD),'closed_parent_errno':errno.EBADF,'writer_fd':work_w,'writer_identity':write_pipe,'tracked_parent_pipe_fds':tracked_pipe_fds,'valid_G_written':False,'wrong_grant_hex':'58','expected_wait_raw':0x200,'intent_elapsed_s':time.monotonic()-self.state.start}))
        intent=canon(self.negative_intent)+b'\n';path=self.root/'negative-intent.json';write_new(path,intent);path.chmod(0o400);need(read_regular(path,MIB)==intent,'immutable actual intent persisted before X');self.negative_intent_sha256=sha(intent)
        # Recheck exact live scope and caps after durable intent, before the sole wrong byte.
        sample=self.sample()
        need(proc_fds(pid)==normal and proc_limits(pid)==(AS_SOFT,AS_HARD) and proc_fd_flags(pid,0)==flags and fcntl.fcntl(work_w,fcntl.F_GETFL)==writer_flags and fd_identity(work_w)==write_pipe and sorted(f for f in self.openfds if fd_identity(f)[:2]==read_pipe[:2])==[work_w] and proc_bytes(f'/proc/self/fdinfo/{self.pidfd}')==info and check_pidfd(self.pidfd,pid) and not self.poll_exit() and time.monotonic()<self.state.end-CLEANUP_RESERVE,'fresh exact live negative checkpoint after persisted intent')
        write_count=os.write(work_w,b'X');grant_time=time.monotonic()-self.state.start
        need(write_count==1,'exact one-byte wrong final grant X')
        self.close(work_w);close_time=time.monotonic()-self.state.start
        try:os.fstat(work_w)
        except OSError as exc:need(exc.errno==errno.EBADF,'actual closed prework writer')
        else:raise Hold('prework writer still open')
        need(work_w not in self.openfds,'closed sole prework writer, actual stdin EOF enabled')
        self.negative_grant={'protocol':NEG_PROTOCOL,'marker_sha256':sha(PREWORK_READY),'marker_bytes':len(PREWORK_READY),'marker_elapsed_s':marker_time,'exec_verified_elapsed_s':exec_time,'last_live_sample_elapsed_s':sample.now-self.state.start,'identity':dataclasses.asdict(observed),'positive_exec_sha256':sha(canon(execution_wire(self.exec_evidence))),'status_eof':True,'child_tasks':[pid],'remaining_child_descendants':[],'pidfd_number':self.pidfd,'pidfd_fdinfo':info.decode('ascii'),'pidfd_poll_events':[],'stdin_identity':read_pipe,'stdin_access_mode':flags&os.O_ACCMODE,'stdin_blocking':not bool(flags&os.O_NONBLOCK),'parent_writer_fd':work_w,'parent_writer_identity':write_pipe,'parent_writer_access_mode':writer_flags&os.O_ACCMODE,'parent_writer_blocking':not bool(writer_flags&os.O_NONBLOCK),'tracked_parent_pipe_fds':tracked_pipe_fds,'grant_hex':'58','grant_written_bytes':write_count,'grant_elapsed_s':grant_time,'writer_closed':True,'writer_close_errno':errno.EBADF,'writer_close_elapsed_s':close_time,'valid_G_written':False,'positive_grant_called':False,'grant_before_close_snapshot_sha256':sha(canon(g.unique_json(canon(self.corpus['close_snapshot']))))}
        need(self.state.phase=='executed' and self.state.executed and not self.state.work_granted and self.positive_prework is None and self.negative_grant['grant_written_bytes']==1 and self.negative_grant['writer_closed'] is True and self.negative_grant['writer_close_errno']==errno.EBADF,'negative armed after X and sole writer close; never positive grant');self.negative_armed=True
        while self.trace_stop is None:
            self.pump()
            if not self.poll_exit():self.sample()
        self.finish_kernel_exit()
        need(self.code==2,'typed refusal exact normal exit2');again,st2=hash_fd(self.execfd,16*MIB);need(again==h and (st2.st_dev,st2.st_ino)==(st.st_dev,st.st_ino),'unchanged pinned executable after native')
        need(self.spec.verify_provenance() is True,'unchanged exact source/artifact proof')
        result=self.spec.verify_receipts(bytes(self.out),bytes(self.err));need(type(result) is dict and result.get('verified_refusal') is True,'exact receipt adapter proof')
        self.state.check(self.sample(cleanup=True),cleanup=True)
        need(self.state.phase=='executed' and self.negative_armed and self.negative_continued and not self.state.work_granted and self.positive_prework is None and self.code==2 and self.eof=={'stdout','stderr','status'} and not proc_children(os.getpid()) and self.reaped,'exact negative complete, no positive phase');self.state.phase='negative-complete'
        return result

def negative_terminal(d,stdout,stderr,status):
    return oracle.negative_terminal(d,stdout,stderr,status) and oracle.verify(d,stdout,stderr,status) and oracle.verify_input(d,stdout,stderr,status)
def validate_completion(returned,terminal_bytes,marker_bytes,stdout,stderr,status,elapsed):
    need(type(returned) is dict and returned.get('final_event')==NEG_RESULT and type(elapsed) in (int,float) and math.isfinite(elapsed) and 0<elapsed<DEADLINE,'actual normal bounded negative controller return')
    disk=g.unique_json(terminal_bytes);marker=g.unique_json(marker_bytes)
    need(terminal_bytes==canon(disk)+b'\n' and terminal_bytes==canon({**returned,'final_event':NEG_PENDING})+b'\n' and marker_bytes==canon({'kind':'fixed-negative-completion-candidate-v1','terminal_sha256':sha(terminal_bytes),'completion_candidate':True})+b'\n' and type(marker) is dict,'exact negative return and candidate bytes')
    need(negative_terminal(disk,stdout,stderr,status),'independent negative raw proof')
    return disk
def run_negative_arm(workspace,output,spec,coordination_lock):
    """Strict orchestrator. Never called by model; no generic CLI.
    Caller must be a dedicated fresh process with actual external slot approval.
    `spec` is a reviewed exact adapter, never user-supplied arbitrary script.
    """
    positive.require_base_guard();need(getattr(spec,'prework_protocol',None)==NEG_PROTOCOL and spec.scope==NEG_SCOPE and spec.binary==pathlib.Path('/bench/corpus-benign-input/benign_input') and spec.argv==[str(spec.binary)],'exact fixed harmless-only kernel exit adapter')
    workspace=pathlib.Path(workspace).resolve(strict=True);output=pathlib.Path(output)
    need(not output.exists() and not output.is_symlink() and output.parent.resolve(strict=True).is_relative_to(workspace),'fresh output under workspace')
    output=output.parent.resolve(strict=True)/output.name
    for d in spec.artifact_roots:
        raw=pathlib.Path(d).absolute();d=raw.resolve(strict=True);need(raw==d and d.is_relative_to(workspace) and not output.is_relative_to(d) and not d.is_relative_to(output),'disjoint artifact/output roots')
    lockpath=pathlib.Path(coordination_lock);need(lockpath.parent.resolve(strict=True).is_relative_to(workspace) and not lockpath.is_symlink(),'private coordination lock scope')
    lock=os.open(lockpath,os.O_CREAT|os.O_RDWR|os.O_CLOEXEC|os.O_NOFOLLOW,0o600)
    try:
        need(stat.S_ISREG(os.fstat(lock).st_mode),'regular lock file');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        output.mkdir(mode=0o700);d=NegativeDriver(workspace,output,spec);result=None;failure=None;failure_oserror=None;remaining=None
        try:result=d.execute()
        except BaseException as e:failure=repr(e);failure_oserror=os_error_detail(e)
        finally:
            try:remaining=d.cleanup()
            except BaseException as e:d.cleanup_errors.append(repr(e));d.cleanup_oserrors.extend([os_error_detail(e)] if isinstance(e,OSError) else [])
        if failure is None and d.state.phase!='negative-complete':failure='no negative-complete state'
        if d.cleanup_errors or remaining!=[] or (d.pid is not None and not d.reaped):failure=(failure or '')+'; owned cleanup HOLD'
        try:
            write_new(output/'native.stdout',d.out);write_new(output/'native.stderr',d.err);write_new(output/'gate-status.partial',d.status)
            now=time.monotonic();need(now<d.state.end,'180s overall guard including cleanup/capture')
            need(shutil.disk_usage(workspace).free>=WORK_MIN and shutil.disk_usage('/tmp').free>=TMP_MIN and logical_size((*spec.artifact_roots,output),d.scratch_identities)+d.charge_bytes<=SCRATCH_MAX,'final disk gates')
        except BaseException as e:failure=(failure or '')+'; '+repr(e);failure_oserror=failure_oserror or os_error_detail(e)
        terminal={'kind':'fixed-negative-guard-recovery-candidate-v1','original_guard_recovered':False,'scope':spec.scope,'final_event':'HOLD' if failure else NEG_RESULT,'failure':failure,'failure_oserror':failure_oserror,'exit_readiness_revision':EXIT_READINESS_REVISION,'prework_revision':PREWORK_REVISION,'fd_exit_revision':FD_EXIT_REVISION,'fd_exit_race':d.fd_exit_race,'positive_prework':d.positive_prework,'negative_grant':d.negative_grant,'negative_intent':d.negative_intent,'negative_intent_sha256':d.negative_intent_sha256,'negative_work_granted':d.state.work_granted,'negative_protocol':NEG_PROTOCOL,'corpus_capability':d.corpus,'ptrace_revision':oracle.REVISION,'ptrace_attach':d.trace_attach,'ptrace_exit_stop':d.trace_stop,'ptrace_continue':d.trace_continue,'ptrace_actions':d.trace_actions,'exit_race':d.exit_race,'cleanup_oserrors':d.cleanup_oserrors,'phase':d.state.phase,'quiet_cpu_samples':d.quiet_samples,'positive_preexec':d.ready_evidence,'positive_exec':d.exec_evidence,'result':result if failure is None else None,'typed_native_failure':spec.diagnose_failure(bytes(d.out),bytes(d.err)) if failure and d.code==2 and hasattr(spec,'diagnose_failure') else None,'cleanup_errors':d.cleanup_errors,'remaining_owned_children':remaining,'child_reaped':d.reaped,'exitcode':d.code,'stdout_sha256':sha(d.out),'stderr_sha256':sha(d.err),'stdout_bytes':len(d.out),'stderr_bytes':len(d.err),'gate_status_sha256':sha(d.status),'peak_aggregate_rss':d.state.peak,'workspace_free_min':d.state.min_work,'tmp_free_min':d.state.min_tmp,'scratch_peak':d.state.peak_scratch,'elapsed_s':time.monotonic()-d.state.start}
        # Persist and return the same canonical JSON wire representation (all FD keys strings).
        terminal=g.unique_json(canon(terminal))
        if failure is None:
            try:negative_terminal(terminal,bytes(d.out),bytes(d.err),bytes(d.status))
            except BaseException as e:
                failure=repr(e);terminal['failure']=failure;terminal['failure_oserror']=os_error_detail(e);terminal['result']=None;terminal['final_event']='HOLD'
        # REFUSAL exists only as the actual returned result after exact marker/readback
        # and deadline. Disk marker is deliberately a *candidate*, not standalone PASS.
        # The CI controller must observe normal completion + returned result and verify files;
        # a missing return/crash/late marker is HOLD, never infer refusal from disk.
        terminal['final_event']='HOLD' if failure else NEG_PENDING
        raw=canon(terminal)+b'\n';write_new(output/'terminal.json',raw)
        need(read_regular(output/'terminal.json',MIB)==raw,'terminal readback')
        if failure is None:
            need(time.monotonic()<d.state.end and not proc_children(os.getpid()) and d.reaped,'final negative cleanup/deadline before marker')
            marker=canon({'kind':'fixed-negative-completion-candidate-v1','terminal_sha256':sha(raw),'completion_candidate':True})+b'\n'
            markerpath=output/'completion.json'
            try:
                write_new(markerpath,marker);actual_raw=read_regular(output/'terminal.json',MIB);actual_marker=read_regular(markerpath,4096);remaining_now=proc_children(os.getpid());completion_check(d.state.end,time.monotonic(),remaining_now,d.reaped,raw,actual_raw,marker,actual_marker)
            except BaseException:
                # Invalidate marker, confirm absent, preserve pending terminal as HOLD.
                if markerpath.exists():markerpath.unlink()
                need(not markerpath.exists(),'completion marker invalidated');raise
            terminal['final_event']=NEG_RESULT
        return terminal
    finally:os.close(lock)
