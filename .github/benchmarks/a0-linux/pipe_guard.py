"""Distinct v3-based bounded input runtime proposal.

No generic CLI. Common recovery_guard.py remains byte-identical. The approved
fixed cat probe is not product CI and the product adapter must additionally
validate actual same-job output and input probe observations before fork.
"""
from __future__ import annotations

import ctypes, dataclasses, fcntl, hashlib, math, os, pathlib, resource, selectors, shutil, stat, time
import recovery_guard as g
import a0_input as a
import echo_protocol as echo
import pipe_proof as proof

COMMON_SHA='1d750c5428655ecdbb38b92d3bfaf441d81297abaa8305c0622cd046c29b5ef0'
PIPE_REVISION='bounded-immutable-stdin-v1'
CAT_KIND='fixed-cat-input-probe-v1'
A0_KIND='a0-qualified-1024-input-v1'
need=g.need
proc_children=g.proc_children
proc_rss=g.proc_rss
proc_identity=g.proc_identity
proc_limits=g.proc_limits
proc_fds=g.proc_fds
check_pidfd=g.check_pidfd
fd_identity=g.fd_identity
cpu_ticks=g.cpu_ticks
hash_fd=g.hash_fd
elf_interp=g.elf_interp
allocator_env=g.allocator_env
child_main=g.child_main
sha=g.sha
AS_HARD=g.AS_HARD
AS_SOFT=g.AS_SOFT
MIB=g.MIB

class PipeDriver(g.Driver):
    """Independent driver. Only fixed A0 schedules or exact benign echo.
    No generic caller-supplied transcript, command line, or protocol factory.
    """
    def __init__(self,workspace,root,spec):
        super().__init__(workspace,root,spec)
        self.input_pin=None;self.cell=None;self.session=None;self.stdin_writer=None
        self.input_evidence={};self.input_cleanup_pin=None
        self.sent=0;self.sent_hash=hashlib.sha256();self.write_calls=0;self.read_calls=0
        self._cleanup_mode=False;self.schedule_start=None;self.schedule_end=None
    def select_cell(self):
        kind=self.spec.protocol_kind
        if kind==CAT_KIND:
            need(pathlib.Path(self.spec.binary)==pathlib.Path('/usr/bin/cat') and self.spec.argv==['/usr/bin/cat'] and self.spec.cell_name=='fixed-echo-two','fixed benign cat only')
            return echo.EchoCell()
        need(kind==A0_KIND and self.spec.mode in ('off','on') and self.spec.cell_name in a.SCHEDULE_PINS,'exact A0 cell')
        binary=pathlib.Path(self.spec.binary)
        need(binary.name=='a0-worker-'+self.spec.mode and self.spec.argv==[str(binary)],'exact A0 qualified worker argv')
        return a.build_cell(self.spec.cell_name)
    def _pipe_pair(self,stdin_r,stdin_w):
        r=g.fd_identity(stdin_r,False);w=g.fd_identity(stdin_w)
        need(r[:3]==w[:3] and r[2]==stat.S_IFIFO and r[3]==0 and w[3]==os.O_CLOEXEC,'same FIFO dev/inode and exact child/parent flags')
        need((fcntl.fcntl(stdin_r,fcntl.F_GETFL)&os.O_ACCMODE)==os.O_RDONLY and (fcntl.fcntl(stdin_w,fcntl.F_GETFL)&os.O_ACCMODE)==os.O_WRONLY,'actual read/write pipe ends')
        return r,w
    def _verify_pin(self):
        need(self.input_pin is not None,'actual held input')
        pin=self.input_pin.verify()
        need(fcntl.fcntl(self.input_pin.fd,fcntl.F_GETFD)&fcntl.FD_CLOEXEC and (fcntl.fcntl(self.input_pin.fd,fcntl.F_GETFL)&os.O_ACCMODE)==os.O_RDONLY,'parent retained immutable CLOEXEC read-only fd')
        return pin
    def _verify_writer(self):
        need(self.stdin_writer is not None and self.stdin_writer in self.openfds and g.fd_identity(self.stdin_writer)==tuple(self.input_evidence['parent_writer_fd_identity']),'exact parent write-end fd identity')
        flags=fcntl.fcntl(self.stdin_writer,fcntl.F_GETFL)
        need(flags&os.O_NONBLOCK and flags&os.O_ACCMODE==os.O_WRONLY,'actual nonblocking parent write-only fd')
    def _close_writer_verified(self):
        need(self.session is not None and self.session.state=='end' and not self.session.writer_closed and not self.reaped,'terminal protocol permits input closure')
        self._verify_writer();self.close(self.stdin_writer);self.stdin_writer=None
        self.session.write_closed(time.monotonic())
    def _sync_writer(self):
        if self.stdin_writer is None:
            need(self.session.writer_closed,'verified writer closure');return
        need(not self.reaped,'no writing after actual child reap')
        if self.session.state=='end':
            self._close_writer_verified();return
        self._verify_writer()
        try:key=self.sel.get_key(self.stdin_writer)
        except KeyError:key=None
        if self.session.state in ('send','sending'):
            if key is None:self.sel.register(self.stdin_writer,selectors.EVENT_WRITE,'stdin')
            else:need(key.data=='stdin' and key.events==selectors.EVENT_WRITE,'exact write readiness registration')
        elif key is not None:self.sel.unregister(self.stdin_writer)
    def _make_session(self):
        need(self.state.executed is True and self.exec_evidence and self.ready_evidence and self.state.phase=='executed','actual positive exec prior to protocol')
        self.input_evidence['after_exec']=self._verify_pin()
        self._verify_writer()
        need(self.expected_post[0]==tuple(self.input_evidence['child_stdin_fd_identity']) and self.exec_evidence['observed_fds'][0]==self.expected_post[0],'actual child fd0 pipe identity')
        now=time.monotonic();deadline=self.state.end-g.CLEANUP_RESERVE
        self.session=echo.EchoSession(self.cell,deadline,now) if self.spec.protocol_kind==CAT_KIND else a.Session(self.cell,self.spec.mode,deadline,now)
        need(not self.err and 'stdout' not in self.eof and 'stderr' not in self.eof,'live output before protocol admission')
        if self.out:self.session.feed(bytes(self.out),now)
        self._sync_writer()
    def _io_sample(self):
        # g.Driver.sample keeps exact v3 identity, limits, descendant, FD and
        # capped actual RSS/disk checks. Its narrow exit recovery may drain
        # remaining read pipes by calling this override while already reaped.
        if self.reaped:return self.post_reap_sample()
        return self.sample()
    def _write(self,fd):
        need(not self.reaped and fd==self.stdin_writer and self.state.executed is True and self.exec_evidence is not None and self.session.state in ('send','sending'),'one actually active immutable request')
        self._verify_writer()
        now=time.monotonic()
        if self.spec.protocol_kind==A0_KIND and self.schedule_start is None:
            need(self.sent==0 and self.session.seq==0,'first exact seed write starts schedule');self.schedule_start=now
        data=self.session.next_bytes(now)
        if self.spec.protocol_kind==CAT_KIND:data=data[:echo.WRITE_CHUNK]
        need(0<len(data)<=a.REQUEST_LIMIT and self.sent+len(data)<=len(self.cell.stream) and data==self.cell.stream[self.sent:self.sent+len(data)],'exact immutable untransmitted stream prefix')
        try:n=os.write(fd,data)
        except BlockingIOError:
            self.session.would_block(time.monotonic());return
        # EPIPE, other errors, zero writes and timeouts HOLD; no retry.
        now=time.monotonic()
        need(type(n) is int and 0<n<=len(data),'actual positive bounded write')
        self.sent_hash.update(data[:n]);self.sent+=n;self.write_calls+=1;self.session.wrote(n,now)
        self._sync_writer()
    def _read(self,fd,kind):
        need(kind in ('stdout','stderr','status'),'known read pipe')
        try:b=os.read(fd,echo.READ_CHUNK if self.spec.protocol_kind==CAT_KIND and kind=='stdout' else 65536)
        except BlockingIOError:return
        now=time.monotonic()
        if not b:
            self.eof.add(kind);self.close(fd)
            if kind!='status':self.session.eof(kind,now)
            return
        buf={'stdout':self.out,'stderr':self.err,'status':self.status}[kind]
        limit=4096 if kind=='status' else g.OUTPUT_MAX
        need(len(buf)+len(b)<=limit,'bounded capture')
        if kind!='status':need(len(self.out)+len(self.err)+len(b)<=g.OUTPUT_MAX,'unchanged aggregate output cap')
        buf.extend(b)
        if kind=='stderr':self.session.feed_stderr(b,now)
        elif kind=='stdout':
            self.read_calls+=1;self.session.feed(b,now)
            if self.spec.protocol_kind==A0_KIND and self.session.state=='done':
                need(self.schedule_start is not None and self.schedule_end is None and now>self.schedule_start,'last exact END concludes complete schedule');self.schedule_end=now
        else:raise g.Hold('exec status data after positive exec')
        if not self.reaped:self._sync_writer()
    def pump(self,timeout=g.POLL):
        if self.session is None or self._cleanup_mode:
            # During preexec or bounded failure drain use original read-only
            # pump, with no live stdin writer registered.
            return super().pump(timeout)
        self.session.advance(time.monotonic())
        self._sync_writer()
        need(0<=timeout<=g.POLL,'unchanged bounded pump period')
        for key,mask in self.sel.select(timeout):
            fd=key.fd;kind=key.data
            if kind=='pidfd':continue
            self._io_sample()
            # Parent v3 narrow owned exit recovery may already have drained
            # and unregistered this exact read descriptor. No resumed input.
            if fd not in self.openfds:continue
            self.session.advance(time.monotonic())
            if kind=='stdin':
                need(mask==selectors.EVENT_WRITE and not self.reaped,'positive actual write readiness')
                self._write(fd)
            else:
                need(mask==selectors.EVENT_READ,'actual read readiness')
                self._read(fd,kind)
            self._io_sample()
        self.session.advance(time.monotonic())
    def _protocol_complete(self):
        p=self.session.proof(time.monotonic())
        need(self.stdin_writer is None and self.sent==len(self.cell.stream) and self.sent_hash.hexdigest()==self.cell.sha256 and self.write_calls>0 and self.read_calls>=0,'actual exact all writes and verified stdin close')
        need(p['input_sha256']==self.cell.sha256 and p['stdout_sha256']==g.sha(self.out) and p['stdout_bytes']==len(self.out) and p['stderr_bytes']==len(self.err)==0 and bytes(self.session.raw)==bytes(self.out),'protocol proof vs entire actual captured streams')
        self.input_evidence['after_receipts']=self._verify_pin()
        need(self.input_evidence['before_fork']==self.input_evidence['after_exec']==self.input_evidence['after_receipts'],'same immutable input identity before/after')
        wall=None
        if self.spec.protocol_kind==A0_KIND:
            need(self.schedule_start is not None and self.schedule_end is not None,'actual complete first-write-to-END wall')
            wall=self.schedule_end-self.schedule_start
            need(0<wall<g.DEADLINE-g.CLEANUP_RESERVE and wall>=math.fsum(x['elapsed_s'] for x in p['samples']),'nonoverlapping actual per-request intervals fit full schedule wall')
        else:need(self.schedule_start is None and self.schedule_end is None,'benign qualification not timed')
        self.input_evidence.update({'schedule_wall_s':wall,'actual_written_bytes':self.sent,'actual_written_sha256':self.sent_hash.hexdigest(),'actual_positive_write_calls':self.write_calls,'actual_positive_stdout_read_calls':self.read_calls,'writer_closed':True})
        return p
    def cleanup(self):
        self._cleanup_mode=True
        # No additional input on failure or after completion; original
        # PIDFD-scoped cleanup and original bounded capture are retained.
        if self.stdin_writer is not None:
            try:self.close(self.stdin_writer);self.stdin_writer=None
            except BaseException as exc:
                self.cleanup_errors.append(repr(exc));self.cleanup_oserrors.extend([g.os_error_detail(exc)] if isinstance(exc,OSError) else [])
        try:return super().cleanup()
        finally:
            if self.input_pin is not None:
                try:
                    self.input_cleanup_pin=self._verify_pin()
                    if 'after_receipts' in self.input_evidence:need(self.input_cleanup_pin==self.input_evidence['after_receipts'],'immutable input held through cleanup')
                except BaseException as exc:
                    self.cleanup_errors.append(repr(exc));self.cleanup_oserrors.extend([g.os_error_detail(exc)] if isinstance(exc,OSError) else [])
                finally:
                    try:self.input_pin.close()
                    except BaseException as exc:
                        self.cleanup_errors.append(repr(exc));self.cleanup_oserrors.extend([g.os_error_detail(exc)] if isinstance(exc,OSError) else [])

    def execute(self):
        # Exact separate input scope and reviewed adapter are prerequisites.
        need(len(os.listdir('/proc/self/task'))==1 and not proc_children(os.getpid()),'single-threaded exclusive supervisor')
        need(ctypes.CDLL(None,use_errno=True).prctl(36,1,0,0,0)==0,'subreaper')
        resource.setrlimit(resource.RLIMIT_AS,(AS_HARD,AS_HARD));need(resource.getrlimit(resource.RLIMIT_AS)==(AS_HARD,AS_HARD),'supervisor AS cap')
        need(self.spec.verify_ordinary_ci() is True and self.spec.verify_runtime_approval() is True and self.spec.verify_provenance() is True,'exact ordinary CI, explicit new guard approval, and source/artifact admission')
        need(self.spec.verify_output_probe() is True,'same-job independently observed output-only gate')
        if self.spec.protocol_kind==A0_KIND:need(self.spec.verify_input_probe() is True,'same-job independently observed bounded-input gate')
        self.cell=self.select_cell();self.input_pin=a.InputPin.materialize(self.root/'input',self.cell)
        self.input_evidence['before_fork']=self._verify_pin()
        quiet=[]
        for _ in range(5):
            self.sample();before=cpu_ticks();t=time.monotonic();time.sleep(1);after=cpu_ticks();need(time.monotonic()-t>=1 and after[0]>before[0] and 0<=after[1]-before[1]<=after[0]-before[0],'complete one-second CPU measurement')
            quiet.append(100*(1-(after[1]-before[1])/(after[0]-before[0])))
        self.state.quiet(quiet,self.sample());self.quiet_samples=quiet
        self.execfd=self.fd(os.open(self.spec.binary,os.O_RDONLY|os.O_CLOEXEC|os.O_NOFOLLOW));h,st=hash_fd(self.execfd,16*MIB)
        need(h==self.spec.binary_sha and st.st_size==self.spec.binary_size and st.st_mode&0o111 and not st.st_mode&(stat.S_ISUID|stat.S_ISGID),'exact executable file/inode');elf_interp(self.execfd)
        libc=os.confstr('CS_GNU_LIBC_VERSION');env=allocator_env(os.environ,self.spec.allocator,libc)
        ack_r,ack_w=self.pipe();status_r,status_w=self.pipe();out_r,out_w=self.pipe();err_r,err_w=self.pipe();stdinfd,self.stdin_writer=self.pipe();os.set_blocking(self.stdin_writer,False)
        r,w=self._pipe_pair(stdinfd,self.stdin_writer);self.input_evidence.update({'child_stdin_fd_identity':list(r),'parent_writer_fd_identity':list(w)});self._verify_writer()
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
        self.status.clear();need(os.write(ack_w,b'G')==1,'positive ACK sent');self.close(ack_w)
        while 'status' not in self.eof:
            need(not self.poll_exit(),'child exited before verified exec');self.sample();self.pump();need(not self.status,'exec status error')
        need(not self.poll_exit(),'early exit after exec EOF')
        exe=os.stat(f'/proc/{pid}/exe');fdobs=proc_fds(pid);expected_post={k:v for k,v in expected_fds.items() if k in (0,1,2)};self.expected_post=expected_post
        observed=proc_identity(pid,st.st_dev,st.st_ino);limits=proc_limits(pid)
        self.state.exec(observed,limits,fdobs==expected_post,(exe.st_dev,exe.st_ino),check_pidfd(self.pidfd,pid),True,self.sample())
        self.exec_evidence={'identity':dataclasses.asdict(observed),'limits':list(limits),'expected_fds':expected_post,'observed_fds':fdobs,'actual_exe':[exe.st_dev,exe.st_ino],'pidfd_positive':True,'exec_status_eof':True}
        # Immutable parent fd never appears in actual positive child inventory.
        p=self.input_evidence['before_fork']
        need(all(v[:2]!=(p['dev'],p['ino']) for v in self.ready_evidence['observed_fds'].values()) and all(v[:2]!=(p['dev'],p['ino']) for v in self.exec_evidence['observed_fds'].values()),'parent input file FD not inherited')
        self._make_session()
        while not self.reaped or not {'stdout','stderr'}<=self.eof:
            self.pump();self.poll_exit();self.sample()
        need(self.code==0,'native nonzero exit');again,st2=hash_fd(self.execfd,16*MIB);need(again==h and (st2.st_dev,st2.st_ino)==(st.st_dev,st.st_ino),'unchanged pinned executable after native')
        need(self.spec.verify_provenance() is True,'unchanged exact source/artifact proof')
        protocol=self._protocol_complete()
        result=self.spec.verify_receipts(bytes(self.out),bytes(self.err),protocol);need(type(result) is dict and result.get('verified') is True,'exact receipt adapter proof')
        need(result.get('protocol')==protocol,'adapter retained exact independent protocol proof')
        self.state.finish(self.code,{'stdout','stderr','status'}<=self.eof,True,proc_children(os.getpid()),self.reaped,self.sample(cleanup=True))
        return result

os_error_detail=g.os_error_detail
write_new=g.write_new
logical_size=g.logical_size
root_inventory=g.root_inventory
exit_race_terminal=g.exit_race_terminal
canon=g.canon
read_regular=g.read_regular
completion_check=g.completion_check
WORK_MIN=g.WORK_MIN
TMP_MIN=g.TMP_MIN
SCRATCH_MAX=g.SCRATCH_MAX
EXIT_READINESS_REVISION=g.EXIT_READINESS_REVISION

def run_pipe_arm(workspace,output,spec,coordination_lock):
    """Strict orchestrator. Never called by model; no generic CLI.
    Caller must be a dedicated fresh process with actual external slot approval.
    `spec` is a reviewed exact adapter, never user-supplied arbitrary script.
    """
    need(g.sha(g.read_regular(pathlib.Path(g.__file__),g.MIB,COMMON_SHA))==COMMON_SHA and g.EXIT_READINESS_REVISION=='pidfd-single-bounded-wait-v3','exact unchanged common v3 guard')
    workspace=pathlib.Path(workspace).resolve(strict=True);output=pathlib.Path(output)
    need(not output.exists() and not output.is_symlink() and output.parent.resolve(strict=True).is_relative_to(workspace),'fresh output under workspace')
    output=output.parent.resolve(strict=True)/output.name
    for d in spec.artifact_roots:
        raw=pathlib.Path(d).absolute();d=raw.resolve(strict=True);need(raw==d and d.is_relative_to(workspace) and not output.is_relative_to(d) and not d.is_relative_to(output),'disjoint artifact/output roots')
    lockpath=pathlib.Path(coordination_lock);need(lockpath.parent.resolve(strict=True).is_relative_to(workspace) and not lockpath.is_symlink(),'private coordination lock scope')
    lock=os.open(lockpath,os.O_CREAT|os.O_RDWR|os.O_CLOEXEC|os.O_NOFOLLOW,0o600)
    try:
        need(stat.S_ISREG(os.fstat(lock).st_mode),'regular lock file');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        output.mkdir(mode=0o700);d=PipeDriver(workspace,output,spec);result=None;failure=None;failure_oserror=None;remaining=None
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
        terminal={'kind':'new-guard-recovery-candidate-v1','original_guard_recovered':False,'scope':spec.scope,'final_event':'HOLD' if failure else 'PASS','failure':failure,'failure_oserror':failure_oserror,'exit_readiness_revision':EXIT_READINESS_REVISION,'exit_race':d.exit_race,'cleanup_oserrors':d.cleanup_oserrors,'phase':d.state.phase,'quiet_cpu_samples':d.quiet_samples,'positive_preexec':d.ready_evidence,'positive_exec':d.exec_evidence,'result':result if failure is None else None,'typed_native_failure':spec.diagnose_failure(bytes(d.out),bytes(d.err)) if failure and d.code==2 and hasattr(spec,'diagnose_failure') else None,'cleanup_errors':d.cleanup_errors,'remaining_owned_children':remaining,'child_reaped':d.reaped,'exitcode':d.code,'stdout_sha256':sha(d.out),'stderr_sha256':sha(d.err),'stdout_bytes':len(d.out),'stderr_bytes':len(d.err),'gate_status_sha256':sha(d.status),'peak_aggregate_rss':d.state.peak,'workspace_free_min':d.state.min_work,'tmp_free_min':d.state.min_tmp,'scratch_peak':d.state.peak_scratch,'elapsed_s':time.monotonic()-d.state.start}
        terminal.update({'input_transport_revision':PIPE_REVISION,'input_transport':d.input_evidence,'input_cleanup_pin':d.input_cleanup_pin})
        if failure is None:
            try:
                exit_race_terminal(terminal)
                need(proof.validate_transport_terminal(g.unique_json(g.canon(terminal)),d.cell,bytes(d.out),bytes(d.err)) is True,'positive independent input transport and raw proof')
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
