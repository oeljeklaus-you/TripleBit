"""Distinct synthetic-only sealed corpus witness. Source-only; no CLI or runtime approval."""
from prework_guard import *
import trace_prework_guard as old
import river_corpus_observer as oracle
import river_reference_binding as reference_binding
import platform,hashlib
import river_transport_codec as codec
# Only fixed exact corpus bytes through one known opaque transport. No arbitrary pathname/descriptor.
INPUT_FD=198
PAYLOAD_SIZE=20343535
PAYLOAD_SHA='c59cdd427a869ad4708ed069214b75d6285ad39db976994626a1fab1f154aad7'
PREWORK_PROTOCOL='sealed-memfd-fixed-riverbench-typed-r-d-c-close-g-eof-v1'
PREWORK_READY=b'TB_DB_CORPUS_READY_V1\n'
DIGEST=b'TB_DB_CORPUS_DIGEST_COMPLETE_V1\n'
CLOSED=b'TB_DB_CORPUS_CLOSED_V1\n'
DONE=b'TB_RIVERBENCH_TYPED_CORRECTNESS_PASS_V1 count=82424\n'
SCOPE='one fixed sealed RiverBench Digital Agenda 1.0.3 typed historical timed arm, 20343535 bytes only; no network/write'
MFD_FLAGS=0x000b # CLOEXEC|ALLOW_SEALING|NOEXEC_SEAL; Linux UAPI.
SEALS=0x002f # F_SEAL_EXEC|WRITE|GROW|SHRINK|SEAL.
PINS={'recovery_guard.py':'1d750c5428655ecdbb38b92d3bfaf441d81297abaa8305c0622cd046c29b5ef0','prework_guard.py':'614349d5284c5e1cb0335d86b887f619c8a37c7dbb90494b1335437373f6f16d','trace_prework_guard.py':'d2cb783bf51910747e6cce79c39da5be6ac497f8846fea63165c61119951adcb','kernel_exit_observer.py':'adef82c308ecf3c3ae9c898d9ae936121bac1cbed7ee79348710ce17f689e0bc'}
def require_base_guard():
    for name,h in PINS.items():g.read_regular(pathlib.Path(__file__).resolve().parent/name,MIB,h)
    return True
def prove_closed(fd):
    try:fcntl.fcntl(fd,fcntl.F_GETFD)
    except OSError as exc:need(exc.errno==errno.EBADF,'actual EBADF for closed descriptor')
    else:raise Hold('descriptor remains live')
def exact_record(fd,offset,seals,access,verify):
    s=os.fstat(fd);flags=fcntl.fcntl(fd,fcntl.F_GETFL);ff=fcntl.fcntl(fd,fcntl.F_GETFD);seal=fcntl.fcntl(fd,fcntl.F_GET_SEALS)
    need(stat.S_ISREG(s.st_mode) and stat.S_IMODE(s.st_mode)==0o400 and s.st_size==PAYLOAD_SIZE and s.st_ino>0 and type(s.st_blocks) is int and s.st_blocks>=0 and oracle.exact_access_flags(flags,access) and ff==fcntl.FD_CLOEXEC and seal==seals and os.lseek(fd,0,os.SEEK_CUR)==offset,'exact owned sealed corpus descriptor')
    proof=verify(fd);after=os.fstat(fd)
    attrs=('st_dev','st_ino','st_mode','st_size','st_mtime_ns','st_ctime_ns','st_blocks')
    need(proof['sha256']==PAYLOAD_SHA and proof['bytes']==PAYLOAD_SIZE and proof['lf']==codec.RAW_LF and proof['last_byte']==10 and all(getattr(s,k)==getattr(after,k) for k in attrs) and os.lseek(fd,0,os.SEEK_CUR)==offset,'exact immutable streaming bytes and unchanged offset')
    return dict(dev=s.st_dev,ino=s.st_ino,mode=s.st_mode,size=s.st_size,mtime_ns=s.st_mtime_ns,ctime_ns=s.st_ctime_ns,blocks=s.st_blocks,flags=flags,fdflags=ff,seals=seal,offset=offset,sha256=proof['sha256'])
def child_input_info(pid,identity,offset=None):
    raw=proc_bytes(f'/proc/{pid}/fdinfo/{INPUT_FD}').decode('ascii')
    flags,pos,ino=oracle.parse_fdinfo(raw)
    s=os.stat(f'/proc/{pid}/fd/{INPUT_FD}')
    actual=(s.st_dev,s.st_ino,stat.S_IFMT(s.st_mode),flags&os.O_CLOEXEC)
    need(actual==identity and stat.S_IMODE(s.st_mode)==0o400 and s.st_size==PAYLOAD_SIZE and type(s.st_blocks) is int and s.st_blocks>=0 and ino==s.st_ino and oracle.exact_access_flags(flags,os.O_RDONLY) and 0<=pos<=PAYLOAD_SIZE and (offset is None or pos==offset),'exact live readonly child input identity/flags/position')
    return {'identity':list(actual),'mode':s.st_mode,'size':s.st_size,'blocks':s.st_blocks,'offset':pos,'flags':flags,'raw_fdinfo':raw}
def child_input_main(execfd,ack_r,status_w,stdout_w,stderr_w,stdinfd,ro,argv,env,cwd):
    # Exact child_main with only fixed additional inherited descriptor.
    try:
        os.setsid();os.chdir(cwd);resource.setrlimit(resource.RLIMIT_AS,(AS_SOFT,AS_HARD))
        prove_closed(INPUT_FD)
        os.dup2(stdinfd,0,inheritable=True);os.dup2(stdout_w,1,inheritable=True);os.dup2(stderr_w,2,inheritable=True);os.dup2(ro,INPUT_FD,inheritable=True)
        keep={0,1,2,execfd,ack_r,status_w,INPUT_FD}
        for n in os.listdir('/proc/self/fd'):
            f=int(n)
            if f not in keep:
                try:os.close(f)
                except OSError as exc:
                    if exc.errno!=errno.EBADF:raise
        st=os.fstat(execfd);id=proc_identity(os.getpid(),st.st_dev,st.st_ino)
        ready=canon({'ready':True,'identity':dataclasses.asdict(id),'limits':list(resource.getrlimit(resource.RLIMIT_AS))})+b'\n'
        need(len(ready)<=1024 and os.write(status_w,ready)==len(ready),'ready frame write')
        need(os.read(ack_r,2)==b'G','exact positive parent ACK');os.close(ack_r)
        need(os.execve in os.supports_fd,'descriptor execve required');os.execve(execfd,argv,env)
    except BaseException as exc:
        try:os.write(status_w,canon({'preexec_error':type(exc).__name__,'message':str(exc)[:240]})+b'\n')
        except BaseException:pass
        os._exit(125)
def execution_wire(evidence):
    # The native live FD maps use integer keys; the persisted JSON wire uses decimal strings.
    # Exactly one representation is hashed. Do not mutate live FD maps or accept alternative hashes.
    need(type(evidence) is dict and set(evidence)=={'identity','limits','expected_fds','observed_fds','actual_exe','pidfd_positive','exec_status_eof'},'exact live execution evidence schema')
    wire=dict(evidence)
    for name in ('expected_fds','observed_fds'):
        fdmap=evidence[name]
        need(type(fdmap) is dict and all(type(k) is int for k in fdmap) and set(fdmap)=={0,1,2,INPUT_FD},'exact live integer FD map before wire normalization')
        wire[name]={str(k):v for k,v in fdmap.items()}
    need(wire['expected_fds']==wire['observed_fds'],'exact observed and expected FD map before hashing')
    return g.unique_json(canon(wire))

def prework_terminal(d,stdout,stderr,status,mode,bound):
    need(oracle.prework_terminal(d,stdout,stderr,status,mode,bound) and oracle.verify(d,stdout,stderr,status,mode,bound) and oracle.verify_input(d,stdout,stderr,status,mode,bound),'exact independent protected input, receipt and exit')
    # Correctness-only: preserve actual enclosing G-to-kernel-stop and guard bounds,
    # without inventing native timer measurements or a performance claim.
    grant=d['positive_prework']['grant_elapsed_s'];stop=d['ptrace_exit_stop']['wait_elapsed_s']
    need(type(grant) in (int,float) and type(stop) in (int,float) and math.isfinite(grant) and math.isfinite(stop) and 0<grant<stop<=d['elapsed_s']<DEADLINE,'actual positive enclosing grant/stop/guard order')
    return True
def validate_completion(returned,terminal_bytes,marker_bytes,stdout,stderr,status,elapsed,mode,bound):
    need(type(returned) is dict and returned.get('final_event')=='PASS' and type(elapsed) in (int,float) and math.isfinite(elapsed) and 0<elapsed<DEADLINE,'actual normal bounded controller return')
    disk=g.unique_json(terminal_bytes);marker=g.unique_json(marker_bytes)
    need(terminal_bytes==canon(disk)+b'\n' and terminal_bytes==canon({**returned,'final_event':'PASS_PENDING_COMPLETION_MARKER'})+b'\n' and marker_bytes==canon({'kind':'new-guard-completion-candidate-v1','terminal_sha256':sha(terminal_bytes),'completion_candidate':True})+b'\n' and type(marker) is dict,'exact return and completion candidate bytes')
    need(prework_terminal(disk,stdout,stderr,status,mode,bound) and disk['elapsed_s']<=elapsed,'independent corpus proof and actual guard elapsed within launcher')
    return disk

class CorpusDriver(old.TraceDriver):
    def __init__(self,workspace,root,spec):
        super().__init__(workspace,root,spec)
        self.page_size=None;self.rounded_bytes=None;self.charge_bytes=0;self.backing_observed=False
        self.corpus={'read_samples':[],'charge_checks':[],'hash_passes':[]};self.input_phase='before-r';self.input_absent=False;self.input_offset=0;self.ro=None
    def streaming_cadence(self):
        # Fixed original full resource/live FD sample, no recursive verification.
        self.sample();start=time.monotonic()-self.state.start
        points=[{'sample_index':len(self.corpus['charge_checks'])-1,'complete_elapsed_s':start,'steps':0}]
        steps=0
        def tick(final=False):
            nonlocal steps
            if not final:steps+=1
            now=time.monotonic()-self.state.start
            need(now-points[-1]['complete_elapsed_s']<=POLL and now<DEADLINE-CLEANUP_RESERVE,'bounded streaming cadence/deadline before sample')
            if final or steps-points[-1]['steps']>=16 or now-points[-1]['complete_elapsed_s']>=POLL/2:
                self.sample();done=time.monotonic()-self.state.start
                need(done-points[-1]['complete_elapsed_s']<=POLL,'bounded full sample completion to completion while streaming')
                points.append({'sample_index':len(self.corpus['charge_checks'])-1,'complete_elapsed_s':done,'steps':steps})
            return points
        return tick
    def hash_pass(self,fd,name):
        tick=self.streaming_cadence();digest=hashlib.sha256();n=lf=0;last=None;chunks=0
        while n<PAYLOAD_SIZE:
            request=min(codec.CHUNK,PAYLOAD_SIZE-n);raw=os.pread(fd,request,n)
            need(len(raw)==request,'exact full immutable regular pread; no retry')
            digest.update(raw);n+=len(raw);lf+=raw.count(b'\n');last=raw[-1];chunks+=1;tick()
        need(os.pread(fd,1,n)==b'','actual independent parent EOF');tick()
        proof={'name':name,'sha256':digest.hexdigest(),'bytes':n,'lf':lf,'last_byte':last,'chunks':chunks,'eof':True,'cadence':tick(True)}
        need(chunks==codec.RAW_CHUNKS and proof['sha256']==PAYLOAD_SHA and lf==codec.RAW_LF and last==10,'exact fixed streaming parent digest')
        self.corpus['hash_passes'].append(proof);return proof
    def create_corpus(self):
        need(platform.system()=='Linux' and platform.machine()=='x86_64' and resource.getrlimit(resource.RLIMIT_NOFILE)[0]>INPUT_FD,'fixed reviewed ABI and descriptor inventory')
        prove_closed(INPUT_FD)
        rw=self.fd(os.memfd_create('tb-corpus-real-dc-v1',MFD_FLAGS))
        need(rw!=INPUT_FD and fcntl.fcntl(rw,fcntl.F_GET_SEALS)==0x20,'actual MFD_NOEXEC_SEAL only')
        # No opening the data until external approval and actual same-job original proof
        # (already independently checked by execute). Compressed path is fixed.
        receipt=self.spec.transport_record()
        bound=reference_binding.validate_reference(receipt['reference'])
        need(bound==self.spec.typed_reference(),'exact verified host transport reference (no child output alias)')
        root=pathlib.Path('/bench/real-transport')
        path=root/'opaque-riverbench-digital-agenda.nt.gz'
        need(self.workspace==pathlib.Path('/bench') and root.resolve(strict=True)==root and root.is_dir() and not root.is_symlink() and path.resolve(strict=True)==path and not path.is_symlink() and path.is_file(),'exact canonical fixed opaque transport regular path')
        root_flags=os.statvfs(root).f_flag;path_flags=os.statvfs(path).f_flag
        need(oracle.readonly_transport_flags(root_flags,path_flags),'actual nested readonly mount before any compressed open')
        fd=self.fd(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK))
        st=os.fstat(fd);fd_flags=os.fstatvfs(fd).f_flag
        need(oracle.readonly_transport_flags(root_flags,path_flags,fd_flags),'actual opened opaque transport remains readonly mount')
        identity=lambda s:{k:getattr(s,k) for k in ('st_dev','st_ino','st_mode','st_size','st_mtime_ns','st_ctime_ns')}
        need(identity(st)==receipt['file_identity'] and fd!=INPUT_FD and fd!=rw,'exact fixed host transport immutable identity')
        tick=self.streaming_cadence()
        def parts():
            n=0
            while n<codec.COMPRESSED_SIZE:
                request=min(codec.CHUNK,codec.COMPRESSED_SIZE-n);b=os.read(fd,request)
                need(len(b)==request,'exact regular compressed staged read')
                n+=len(b);yield b
            need(os.read(fd,1)==b'' and identity(os.fstat(fd))==identity(st),'exact staged compressed EOF and identity')
        def emit(b):
            need(os.write(rw,b)==len(b),'exact bounded backing write; no retry')
            need(os.fstat(rw).st_blocks*512<=self.rounded_bytes,'partial backing never exceeds charged rounded data')
        try:decoded=codec.fixed_decode(parts(),emit,tick,bound['transport_reference'])
        finally:self.close(fd)
        prove_closed(fd);need(fd not in self.openfds,'actual compressed input descriptor closed before child')
        decoded['readonly_mount_flags']=[root_flags,path_flags,fd_flags];decoded['cadence']=tick(True);decoded['host_receipt_sha256']=sha(canon(receipt)+b'\n');decoded['input_fd_closed_errno']=errno.EBADF
        self.corpus['materialization']=decoded
        os.fchmod(rw,0o400);fcntl.fcntl(rw,fcntl.F_ADD_SEALS,SEALS)
        need(os.fstat(rw).st_blocks*512<=self.rounded_bytes,'sealed backing within full rounded charge before hash')
        sealed=exact_record(rw,PAYLOAD_SIZE,SEALS,os.O_RDWR,lambda f:self.hash_pass(f,'sealed'))
        need(self.corpus['hash_passes'][-1]['cadence'][0]['complete_elapsed_s']-decoded['cadence'][-1]['complete_elapsed_s']<=POLL,'no cadence reset between materialization and seal hash')
        ro=self.fd(os.open(f'/proc/self/fd/{rw}',os.O_RDONLY|os.O_CLOEXEC))
        need(ro not in (rw,INPUT_FD),'distinct exact read-only capability')
        opened=exact_record(ro,0,SEALS,os.O_RDONLY,lambda f:self.hash_pass(f,'opened'))
        need(self.corpus['hash_passes'][-1]['cadence'][0]['complete_elapsed_s']-self.corpus['hash_passes'][-2]['cadence'][-1]['complete_elapsed_s']<=POLL,'no cadence reset between adjacent sealed and opened hash')
        need(all(opened[k]==sealed[k] for k in ('dev','ino','mode','size','mtime_ns','ctime_ns','blocks','seals','sha256')),'same immutable inode after read-only reopen')
        self.close(rw);prove_closed(rw)
        self.charge_bytes=max(self.rounded_bytes,sealed['blocks']*512);self.backing_observed=True
        need(0<self.charge_bytes<=min(RSS_MAX,SCRATCH_MAX),'observed sealed backing within original caps')
        self.ro=ro;self.corpus.update({'revision':PREWORK_PROTOCOL,'mfd_flags':MFD_FLAGS,'rw_fd':rw,'ro_fd':ro,'rw_closed_errno':errno.EBADF,'sealed':sealed,'opened':opened,'observed_block_bytes':sealed['blocks']*512,'charged_bytes':self.charge_bytes})
        self.corpus['created_sample']=self.sample_proof(self.sample())
        return ro
    def parent_input(self,offset,name):
        need(self.ro in self.openfds,'owned retained read-only capability')
        z=exact_record(self.ro,offset,SEALS,os.O_RDONLY,lambda f:self.hash_pass(f,name))
        need(z['blocks']==self.corpus['sealed']['blocks'],'unchanged sealed backing allocation');return z
    def pump(self,timeout=POLL):
        g.Driver.pump(self,timeout)
        if not self.state.work_granted:
            need(not self.err and not ({'stdout','stderr'}&self.eof),'no stderr/EOF before G')
            expected=(PREWORK_READY+DIGEST+CLOSED) if self.input_phase=='closed' else (PREWORK_READY+DIGEST) if self.input_phase=='reading' else PREWORK_READY
            need(expected.startswith(bytes(self.out)) if self.preexec_ack_sent else not self.out,'exact stage marker prefix')
    def sample_raw(self,cleanup=False):
        parent=os.getpid();children=proc_children(parent);expected=set() if self.pid is None or self.reaped else {self.pid}
        need(children==expected,'exclusive exact owned child inventory')
        rss=g.proc_rss(parent);desc=set()
        if expected:
            need(self.pidfd is not None and check_pidfd(self.pidfd,self.pid),'positive live child PIDFD')
            if self.identity is not None:
                observed=proc_identity(self.pid,self.identity.dev,self.identity.ino);need(observed==self.identity,'PID reuse or session change')
                if self.state.executed:
                    exe=os.stat(f'/proc/{self.pid}/exe');limits=proc_limits(self.pid);fds=proc_fds(self.pid)
                    target=self.expected_post
                    if self.input_phase=='reading':
                        need(fds==target and INPUT_FD in fds and not self.input_absent,'full held FD map until exact C; no early removal')
                    g.live_exec_check(self.identity,observed,limits,target,fds,(exe.st_dev,exe.st_ino),check_pidfd(self.pidfd,self.pid))
                    v=None
                    if INPUT_FD in fds:
                        v=child_input_info(self.pid,fds[INPUT_FD],0 if self.input_phase=='before-r' else None)
                        need(v['blocks']==self.corpus['sealed']['blocks'] and v['offset']>=self.input_offset,'unchanged backing and monotonic live input offset');self.input_offset=v['offset']
                    if self.input_phase=='reading':
                        need(len(self.corpus['read_samples'])<64,'bounded fixed synthetic read-phase observation inventory')
                        self.corpus['read_samples'].append({'fdmap':fds,'input_fdinfo':v,'elapsed_s':time.monotonic()-self.state.start})
            desc=proc_children(self.pid);need(not desc,'unexpected owned descendant');rss+=g.proc_rss(self.pid)
        return g.Sample(time.monotonic(),rss,shutil.disk_usage(self.workspace).free,shutil.disk_usage('/tmp').free,logical_size((*self.spec.artifact_roots,self.root),self.scratch_identities),tuple(sorted(desc)),True)
    def sample(self,cleanup=False):
        raw=self.sample_raw(cleanup)
        s=dataclasses.replace(raw,rss=raw.rss+self.charge_bytes,scratch=raw.scratch+self.charge_bytes);self.state.check(s,cleanup)
        need(len(self.corpus['charge_checks'])<512,'bounded fixed harmless charge inventory')
        self.corpus['charge_checks'].append({'raw':self.sample_proof(raw),'charged':self.sample_proof(s),'cleanup':cleanup,'backing_observed':self.backing_observed,'charge_bytes':self.charge_bytes})
        return s
    def post_reap_sample(self):
        need(self.reaped and self.code==0 and not proc_children(os.getpid()),'exact owned zero exit before final sample')
        return self.sample()
    def live_input_checkpoint(self,expected,offset):
        s=self.sample()
        p=self.pid;parent=os.getpid();rawstat=proc_bytes(f'/proc/{p}/stat').decode('ascii');rawstatus=proc_bytes(f'/proc/{p}/status').decode('ascii')
        observed=proc_identity(p,self.identity.dev,self.identity.ino);inode=os.stat(f'/proc/{p}/exe');fdobs=proc_fds(p);limits=proc_limits(p)
        info=proc_bytes(f'/proc/self/fdinfo/{self.pidfd}').decode('ascii');g.exit_pidfd_binding(info.encode('ascii'),p)
        poller=select.poll();poller.register(self.pidfd,select.POLLIN);ev=poller.poll(0)
        tasks=sorted(int(t) for t in os.listdir(f'/proc/{p}/task'));owned=sorted(proc_children(parent));desc=sorted(proc_children(p))
        g.live_exec_check(self.identity,observed,limits,expected,fdobs,(inode.st_dev,inode.st_ino),check_pidfd(self.pidfd,p))
        need(ev==[] and tasks==owned==[p] and desc==[] and self.eof=={'status'} and not self.err and not self.status,'exact live owned capability checkpoint')
        oracle.raw_state(rawstat,rawstatus,dataclasses.asdict(observed),parent,False)
        cap=child_input_info(p,fdobs[INPUT_FD],offset) if INPUT_FD in expected else None
        return {'snapshot':{'identity':dataclasses.asdict(observed),'pidfd':self.pidfd,'fdinfo':info,'pidfd_poll':[],'tasks':tasks,'owned':owned,'desc':desc,'proc_fds':fdobs,'limits':list(limits),'proc_stat':rawstat,'proc_status':rawstatus,'exe':[inode.st_dev,inode.st_ino]},'input_fdinfo':cap,'sample':self.sample_proof(s),'elapsed_s':time.monotonic()-self.state.start}
    # Exact prior kernel stop, with fixed independent harmless receipt before CONT.
    def finish_kernel_exit(self):
        x=self.trace_stop
        need(x is not None and not self.reaped and self.state.work_granted,'actual stopped kernel exit event')
        sig=self.raw_call(oracle.GETSIGINFO);msg=self.raw_call(oracle.GETEVENTMSG)
        need(oracle.raw_event(x['wait_pid'],x['wait_status'],sig.hex(),msg.hex()),'exact raw kernel exit event')
        x.update({'siginfo_hex':sig.hex(),'eventmsg_hex':msg.hex()})
        x.update(self.snapshot(True))
        need(x['fdinfo']==self.positive_prework['pidfd_fdinfo'],'same actual PIDFD through prework and traced stop')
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
        result=oracle.receipts(bytes(self.out),bytes(self.err),self.spec.mode,self.spec.typed_reference());need(self.spec.verify_receipts(bytes(self.out),bytes(self.err))==result and self.input_phase=='closed' and self.input_absent and self.ro not in self.openfds and self.corpus['parent_closed_errno']==errno.EBADF,'exact synthetic receipt and capability closure before CONT')
        # Stricter aggregate virtual bound while no workload can run after kernel exit.
        child_vms=oracle.strict_child_vms(x['proc_stat'],x['proc_status'],self.exec_evidence['identity'],os.getpid())
        cap=AS_HARD-child_vms
        parent_status=proc_bytes('/proc/self/status').decode('ascii')
        need(oracle.strict_vms(parent_status)<cap,'strict aggregate virtual budget')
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
        self.page_size=os.sysconf('SC_PAGE_SIZE')
        need(type(self.page_size) is int and 4096<=self.page_size<=65536 and self.page_size&(self.page_size-1)==0,'actual bounded power-of-two OS page size')
        self.rounded_bytes=((PAYLOAD_SIZE+self.page_size-1)//self.page_size)*self.page_size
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
        self.corpus['preexec_fdinfo']=child_input_info(pid,fdobs[INPUT_FD],0);self.corpus['preexec_parent']=self.parent_input(0,'preexec')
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
        self.corpus['exec_fdinfo']=child_input_info(pid,fdobs[INPUT_FD],0);self.corpus['exec_parent']=self.parent_input(0,'exec')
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
        need(oracle.exact_access_flags(flags,os.O_RDONLY,regular=False) and tracked_pipe_fds==[work_w] and work_w in self.openfds and fd_identity(work_w)==write_pipe and oracle.exact_access_flags(writer_flags,os.O_WRONLY,regular=False),'same source-pinned blocking stdin and sole tracked parent writer before grant')
        need(work_w>2 and work_w not in expected_fds and expected_post[0]==read_pipe,'distinct closed-in-child writer and exact live stdin FD')
        need(time.monotonic()<self.state.end-CLEANUP_RESERVE and not self.poll_exit(),'live process and original deadline before grant')
        self.corpus['read_snapshot']=self.live_input_checkpoint(expected_post,0)
        self.corpus['read_writer']={'fd':work_w,'identity':write_pipe,'tracked':tracked_pipe_fds,'stdin_flags':flags,'writer_flags':writer_flags}
        self.corpus['R_written']=os.write(work_w,b'R');need(self.corpus['R_written']==1,'exact one synthetic read grant')
        self.corpus['R_elapsed_s']=time.monotonic()-self.state.start;self.input_phase='reading'
        while bytes(self.out)!=PREWORK_READY+DIGEST:
            need(not self.poll_exit(),'child exits before exact digest-complete marker');self.sample();self.pump()
        need(not self.poll_exit() and not self.err and self.eof=={'status'} and not self.status,'exact held digest marker and live status EOF')
        self.corpus['digest_marker_elapsed_s']=time.monotonic()-self.state.start
        self.corpus['digest_parent']=self.parent_input(PAYLOAD_SIZE,'digest')
        need(proc_fds(pid)==expected_post and proc_fd_flags(pid,0)==flags and fcntl.fcntl(work_w,fcntl.F_GETFL)==writer_flags and fd_identity(work_w)==write_pipe and sorted(f for f in self.openfds if fd_identity(f)[:2]==read_pipe[:2])==[work_w] and not self.poll_exit(),'exact held live map and same sole writer')
        self.corpus['digest_snapshot']=self.live_input_checkpoint(expected_post,PAYLOAD_SIZE)
        # This completion anchors the entire one-pump C window. No additional
        # proc read or sampling during the authorized close transition.
        t=self.corpus['digest_snapshot']['elapsed_s']
        need(time.monotonic()<self.state.end-CLEANUP_RESERVE and not self.poll_exit(),'original deadline before C')
        grant_time=time.monotonic()-self.state.start
        n=os.write(work_w,b'C');need(n==1,'one exact close grant')
        sent=time.monotonic()-self.state.start
        start=time.monotonic()-self.state.start
        remaining=min(POLL-(start-t),self.state.end-CLEANUP_RESERVE-time.monotonic())
        need(0<remaining<=POLL,'one existing pump within original remaining cadence')
        g.Driver.pump(self,remaining)
        end=time.monotonic()-self.state.start
        need(end-t<=POLL and bytes(self.out)==PREWORK_READY+DIGEST+CLOSED and not self.err and self.eof=={'status'} and not self.status and not self.poll_exit(),'exact CLOSED in one pump, no partial or retry')
        self.corpus['closed_marker_elapsed_s']=end
        normal={k:v for k,v in expected_post.items() if k!=INPUT_FD}
        self.expected_post=normal;self.input_phase='closed'
        self.corpus['close_snapshot']=self.live_input_checkpoint(normal,None)
        done=self.corpus['close_snapshot']['elapsed_s']
        need(0<=done-t<=POLL,'full live checkpoint completion within original 50ms cadence')
        self.corpus['C_transition']={'grant_hex':'43','written_bytes':n,'grant_elapsed_s':grant_time,'grant_written_elapsed_s':sent,'pump_count':1,'pump_start_elapsed_s':start,'pump_timeout_s':remaining,'pump_end_elapsed_s':end,'pre_complete_elapsed_s':t,'post_complete_elapsed_s':done}
        self.input_absent=True
        self.corpus['closed_parent']=self.parent_input(PAYLOAD_SIZE,'closed')
        self.close(ro);self.corpus['parent_closed_elapsed_s']=time.monotonic()-self.state.start
        prove_closed(ro);need(ro not in self.openfds,'parent capability removed')
        self.corpus['parent_closed_errno']=errno.EBADF
        # Fresh exact original grant checks after independently verified closure.
        sample=self.sample()
        need(self.corpus['read_snapshot']['snapshot']['fdinfo']==self.corpus['close_snapshot']['snapshot']['fdinfo']==info.decode('ascii'),'same actual PIDFD across R and closure')
        need(proc_fds(pid)==normal and proc_fd_flags(pid,0)==flags and fcntl.fcntl(work_w,fcntl.F_GETFL)==writer_flags and fd_identity(work_w)==write_pipe and sorted(f for f in self.openfds if fd_identity(f)[:2]==read_pipe[:2])==[work_w] and not self.poll_exit(),'exact restored original FD map and sole writer before G')
        need(time.monotonic()<self.state.end-CLEANUP_RESERVE,'unchanged G deadline')
        write_count=os.write(work_w,PREWORK_GRANT);grant_time=time.monotonic()-self.state.start
        need(write_count==len(PREWORK_GRANT),'exact one-byte workload grant')
        self.close(work_w);close_time=time.monotonic()-self.state.start
        try:os.fstat(work_w)
        except OSError as exc:need(exc.errno==errno.EBADF,'actual closed prework writer')
        else:raise Hold('prework writer still open')
        need(work_w not in self.openfds,'closed sole prework writer, actual stdin EOF enabled')
        self.positive_prework={'protocol':PREWORK_PROTOCOL,'marker_sha256':sha(PREWORK_READY),'marker_bytes':len(PREWORK_READY),'marker_elapsed_s':marker_time,'exec_verified_elapsed_s':exec_time,'last_live_sample_elapsed_s':sample.now-self.state.start,'identity':dataclasses.asdict(observed),'positive_exec_sha256':sha(canon(execution_wire(self.exec_evidence))),'status_eof':True,'child_tasks':[pid],'remaining_child_descendants':[],'pidfd_number':self.pidfd,'pidfd_fdinfo':info.decode('ascii'),'pidfd_poll_events':[],'stdin_identity':read_pipe,'stdin_access_mode':flags&os.O_ACCMODE,'stdin_blocking':not bool(flags&os.O_NONBLOCK),'parent_writer_fd':work_w,'parent_writer_identity':write_pipe,'parent_writer_access_mode':writer_flags&os.O_ACCMODE,'parent_writer_blocking':not bool(writer_flags&os.O_NONBLOCK),'tracked_parent_pipe_fds':tracked_pipe_fds,'grant_hex':PREWORK_GRANT.hex(),'grant_written_bytes':write_count,'grant_elapsed_s':grant_time,'writer_closed':True,'writer_close_errno':errno.EBADF,'writer_close_elapsed_s':close_time}
        self.state.grant_prework(self.positive_prework,time.monotonic())
        while self.trace_stop is None:
            self.pump()
            if not self.poll_exit():self.sample()
        self.finish_kernel_exit()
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
    require_base_guard();need(type(spec.mode) is int and spec.mode==0 and type(spec.role) is str and spec.role in ('riverbench-old','riverbench-current') and getattr(spec,'prework_protocol',None)==PREWORK_PROTOCOL and spec.scope==SCOPE and spec.binary==pathlib.Path('/bench/fixed-db-input/riverbench-typed-read') and spec.argv==[str(spec.binary)],'exact fixed harmless-only kernel exit adapter')
    workspace=pathlib.Path(workspace).resolve(strict=True);output=pathlib.Path(output)
    need(not output.exists() and not output.is_symlink() and output.parent.resolve(strict=True).is_relative_to(workspace),'fresh output under workspace')
    output=output.parent.resolve(strict=True)/output.name
    for d in spec.artifact_roots:
        raw=pathlib.Path(d).absolute();d=raw.resolve(strict=True);need(raw==d and d.is_relative_to(workspace) and not output.is_relative_to(d) and not d.is_relative_to(output),'disjoint artifact/output roots')
    lockpath=pathlib.Path(coordination_lock);need(lockpath.parent.resolve(strict=True).is_relative_to(workspace) and not lockpath.is_symlink(),'private coordination lock scope')
    lock=os.open(lockpath,os.O_CREAT|os.O_RDWR|os.O_CLOEXEC|os.O_NOFOLLOW,0o600)
    try:
        need(stat.S_ISREG(os.fstat(lock).st_mode),'regular lock file');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        output.mkdir(mode=0o700);d=CorpusDriver(workspace,output,spec);result=None;failure=None;failure_oserror=None;remaining=None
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
            need(shutil.disk_usage(workspace).free>=WORK_MIN and shutil.disk_usage('/tmp').free>=TMP_MIN and logical_size((*spec.artifact_roots,output),d.scratch_identities)+d.charge_bytes<=SCRATCH_MAX,'final disk gates')
        except BaseException as e:failure=(failure or '')+'; '+repr(e);failure_oserror=failure_oserror or os_error_detail(e)
        terminal={'kind':'new-guard-recovery-candidate-v1','original_guard_recovered':False,'scope':spec.scope,'final_event':'HOLD' if failure else 'PASS','failure':failure,'failure_oserror':failure_oserror,'exit_readiness_revision':EXIT_READINESS_REVISION,'prework_revision':PREWORK_REVISION,'fd_exit_revision':FD_EXIT_REVISION,'fd_exit_race':d.fd_exit_race,'positive_prework':d.positive_prework,'corpus_capability':d.corpus,'ptrace_revision':oracle.REVISION,'ptrace_attach':d.trace_attach,'ptrace_exit_stop':d.trace_stop,'ptrace_continue':d.trace_continue,'ptrace_actions':d.trace_actions,'exit_race':d.exit_race,'cleanup_oserrors':d.cleanup_oserrors,'phase':d.state.phase,'quiet_cpu_samples':d.quiet_samples,'positive_preexec':d.ready_evidence,'positive_exec':d.exec_evidence,'result':result if failure is None else None,'typed_native_failure':spec.diagnose_failure(bytes(d.out),bytes(d.err)) if failure and d.code==2 and hasattr(spec,'diagnose_failure') else None,'cleanup_errors':d.cleanup_errors,'remaining_owned_children':remaining,'child_reaped':d.reaped,'exitcode':d.code,'stdout_sha256':sha(d.out),'stderr_sha256':sha(d.err),'stdout_bytes':len(d.out),'stderr_bytes':len(d.err),'gate_status_sha256':sha(d.status),'peak_aggregate_rss':d.state.peak,'workspace_free_min':d.state.min_work,'tmp_free_min':d.state.min_tmp,'scratch_peak':d.state.peak_scratch,'elapsed_s':time.monotonic()-d.state.start}
        # Persist and return the same canonical JSON wire representation (all FD keys strings).
        terminal=g.unique_json(canon(terminal))
        if failure is None:
            try:prework_terminal(terminal,bytes(d.out),bytes(d.err),bytes(d.status),spec.mode,spec.typed_reference())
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
