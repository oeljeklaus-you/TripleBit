"""One fixed separately authorized harmless qualification, no generic launch.
Requires exact first-created reviewed workflow, fixed source/provider and actual outer return."""
import os,pathlib,stat,sys,subprocess,time,math
import recovery_guard as g
import trace_prework_guard as h
import fsize_receipt as fsize
import provider as p
import live_expiry as expiry
CODE=pathlib.Path('/bench-code');WORK=pathlib.Path('/bench')
INPUT=WORK/'fsize-benign-input';BINARY=INPUT/'benign_prework'
PROOF=WORK/'fsize-probe-proof';OUTPUT=WORK/'fsize-probe-run1';LOCK=WORK/'fsize-probe-exclusive.lock'
APPROVAL=PROOF/'approval.json';ATTEMPT=PROOF/'attempt-once.json'
AUTH='independent-linux-ci-kernel-exit-stop-fsize-pipe-benign-20270101-v3'
LIMITS={'as_soft':268435456,'as_hard':1073741824,'fsize_soft':65536,'fsize_hard':65536,'aggregate_rss':1073741824,'output_max':1048576,'status_max':4096,'deadline_s':180,'cleanup_reserve_s':5,'future_batch_s':720,'workspace_min':5368709120,'tmp_min':2147483648,'scratch_max':1342177280,'quiet_samples':5,'quiet_each_cpu_max_pct':25}
ALLOC={'mode':'single-arena','host_libc':'glibc 2.41','child_override':{'GLIBC_TUNABLES':'glibc.malloc.arena_max=1'}}
def need(ok,msg):g.need(ok,msg)
def source_context():
    pins=os.environ.get('FSIZE_SOURCE_PINS_SHA')
    need(pathlib.Path(__file__).resolve(strict=True)==CODE/'qualification.py' and WORK.resolve(strict=True)==WORK and WORK.is_dir() and not WORK.is_symlink() and os.getuid()!=0 and os.getgid()!=0,'exact nonroot code and workspace')
    files=p.source_pins(CODE,pins,True)
    for module,name in ((g,'recovery_guard.py'),(h,'trace_prework_guard.py'),(p,'provider.py'),(fsize,'fsize_receipt.py'),(expiry,'live_expiry.py'),(h.prior,'prework_guard.py'),(h.oracle,'kernel_exit_observer.py'),(p.static,'static_build_receipt.py')):
        need(pathlib.Path(module.__file__).resolve(strict=True)==CODE/name,'exact imported source identity')
    need(h.PREWORK_PROTOCOL=='b1-main-entry-grant-eof-v1' and g.AS_SOFT==LIMITS['as_soft'] and g.AS_HARD==LIMITS['as_hard'] and g.RSS_MAX==LIMITS['aggregate_rss'] and g.OUTPUT_MAX==LIMITS['output_max'] and g.DEADLINE==LIMITS['deadline_s'] and g.CLEANUP_RESERVE==LIMITS['cleanup_reserve_s'] and g.WORK_MIN==LIMITS['workspace_min'] and g.TMP_MIN==LIMITS['tmp_min'] and g.SCRATCH_MAX==LIMITS['scratch_max'] and fsize.FSIZE==65536,'exact original physical limits plus hard child FSIZE')
    return pins,files
def actual_binary():
    need(BINARY.resolve(strict=True)==BINARY and not BINARY.is_symlink() and os.confstr('CS_GNU_LIBC_VERSION')=='glibc 2.41','exact fixed benign inode and reviewed loader environment')
    fd=os.open(BINARY,os.O_RDONLY|os.O_CLOEXEC|os.O_NOFOLLOW)
    try:
        digest,st=g.hash_fd(fd,16*g.MIB)
        need((digest,st.st_size)==(p.MEMBERS['benign_prework']['sha256'],p.MEMBERS['benign_prework']['bytes']) and stat.S_ISREG(st.st_mode) and stat.S_IMODE(st.st_mode)==0o500 and not st.st_mode&(stat.S_ISUID|stat.S_ISGID),'exact new raw executable and private mode')
        interp=g.elf_interp(fd).rstrip(b'\0').decode('ascii')
        need(interp=='/lib64/ld-linux-x86-64.so.2','exact reviewed ELF interpreter')
        g.allocator_env(os.environ,'single-arena','glibc 2.41')
        return {'path':str(BINARY),'sha256':digest,'size':st.st_size,'dev':st.st_dev,'ino':st.st_ino,'elf_interp':interp}
    finally:os.close(fd)
def expected_approval():
    pins,files=source_context();ci,provider_sha,ci_sha=p.verify_input(INPUT,pins)
    return {'kind':'fsize-pipe-benign-root-approval-v1','one_attempt':True,'authorization_ref':AUTH,'scope':fsize.SCOPE,'explicit_first_ref_review':True,'ci':ci,'provider_sha256':provider_sha,'ci_sha256':ci_sha,'source_pins_sha256':pins,'guard_sha256':files['trace_prework_guard.py']['sha256'],'base_guard_sha256':files['recovery_guard.py']['sha256'],'launcher_sha256':files['qualification.py']['sha256'],'receipt_sha256':files['fsize_receipt.py']['sha256'],'build_proof_sha256':p.MEMBERS['build-proof.json']['sha256'],'binary':actual_binary(),'build_artifact':p.expected_provider(),'argv':[str(BINARY)],'allocator':ALLOC,'limits':LIMITS,'protocol':h.PREWORK_PROTOCOL,'ordinary_ci_exemption':'new-standalone-harmless-build-only-not-product','performance_claim':False}
def approval_schema(raw,approval_sha):
    need(p.digest(approval_sha) and g.sha(raw)==approval_sha and raw==p.canon(expected_approval())+b'\n','exact fixed independently authorized scope and current actual artifact/CI proof')
    return p.strict(raw)
class Adapter:
    prework_protocol=h.PREWORK_PROTOCOL
    def __init__(self,x,approval_sha):
        self.x=x;self.approval_sha=approval_sha;self.binary=BINARY;self.binary_sha=x['binary']['sha256'];self.binary_size=x['binary']['size'];self.argv=[str(BINARY)];self.allocator='single-arena';self.artifact_roots=(PROOF,INPUT);self.scope=fsize.SCOPE
    def verify_runtime_approval(self):
        need(approval_schema(g.read_regular(APPROVAL,g.MIB,self.approval_sha),self.approval_sha)==self.x,'exact one fixed harmless runtime scope')
        return True
    def verify_ordinary_ci(self):
        need(self.verify_runtime_approval() and self.x['ordinary_ci_exemption']=='new-standalone-harmless-build-only-not-product' and self.x['build_artifact']==p.expected_provider(),'exact independently authenticated compile-only provider; no false product CI claim')
        return True
    def verify_provenance(self):
        expiry.require_live('finish')
        need(self.verify_runtime_approval() is True and actual_binary()==self.x['binary'],'same actual ELF/inode and provider')
        return True
    @staticmethod
    def verify_receipts(stdout,stderr):return fsize.receipt(stdout,stderr)
def read_capture(path,limit):
    fd=os.open(path,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW)
    with os.fdopen(fd,'rb') as f:
        a=os.fstat(f.fileno());need(stat.S_ISREG(a.st_mode) and 0<=a.st_size<=limit,'bounded capture regular')
        raw=f.read(limit+1);b=os.fstat(f.fileno());need(len(raw)==a.st_size and all(getattr(a,k)==getattr(b,k) for k in ('st_size','st_dev','st_ino','st_mtime_ns','st_ctime_ns')),'stable exact capture')
        return raw
def launch(approval_sha):
    source_context();need(PROOF.resolve(strict=True)==PROOF and {n.name for n in PROOF.iterdir()}=={'approval.json'} and not OUTPUT.exists() and not OUTPUT.is_symlink() and not LOCK.exists() and not LOCK.is_symlink(),'fresh exact one harmless attempt')
    x=approval_schema(g.read_regular(APPROVAL,g.MIB,approval_sha),approval_sha)
    spec=Adapter(x,approval_sha);need(spec.verify_runtime_approval() is True and spec.verify_ordinary_ci() is True,'exact approval and build proof')
    before=expiry.require_live('arm')
    attempt={'kind':'fsize-pipe-benign-attempt-once-v1','approval_sha256':approval_sha,'provider_sha256':x['provider_sha256'],'source_pins_sha256':x['source_pins_sha256'],'ci_sha256':x['ci_sha256'],'expiry_before':before}
    p.write_new(ATTEMPT,p.canon(attempt)+b'\n')
    ret=h.run_prework_arm(WORK,OUTPUT,spec,LOCK)
    expiry.require_live('finish');need(ret['final_event']=='PASS','only actual normal positive guard return')
    # Outer independent observer, not this launcher, accepts normal completion.
    sys.stdout.buffer.write(p.canon(ret)+b'\n');sys.stdout.buffer.flush()
def replay(returned,terminal,marker,stdout,stderr,status,x,elapsed):
    need(type(elapsed) in (float,int) and math.isfinite(elapsed) and 0<elapsed<180,'bounded actual launcher return')
    d=h.validate_completion(returned,terminal,marker,stdout,stderr,status,elapsed)
    need(d['scope']==fsize.SCOPE and d['positive_exec']['actual_exe']==[x['binary']['dev'],x['binary']['ino']] and p.canon(d['result'])==p.canon(fsize.receipt(stdout,stderr)) and fsize.verify(d,stdout,stderr,status) is True,'exact new inode and independently replayed FSIZE receipt')
    return {'kind':'fsize-pipe-benign-independent-observed-v1','verified':True,'product_native_executed':False,'product_ci_pass':False,'performance_claim':False,'kernel_exit_stop_observed':True,'scope':fsize.SCOPE,'stdout_bytes':len(stdout),'stdout_sha256':g.sha(stdout),'terminal_sha256':g.sha(terminal),'completion_sha256':g.sha(marker),'fsize_proof_sha256':g.sha(p.canon(d['fsize_pipe'])),'prework_proof_sha256':g.sha(p.canon(d['positive_prework'])),'ptrace_evidence_sha256':g.sha(p.canon([d[k] for k in ('ptrace_attach','ptrace_exit_stop','ptrace_continue','ptrace_actions')])),'source_pins_sha256':x['source_pins_sha256'],'provider_sha256':x['provider_sha256'],'build_proof_sha256':x['build_proof_sha256'],'ci':x['ci']}
def observe():
    source_context();expiry.require_live('batch')
    need(not PROOF.exists() and not OUTPUT.exists() and not LOCK.exists() and not PROOF.is_symlink() and not OUTPUT.is_symlink() and not LOCK.is_symlink(),'fresh distinct prior-style one-arm paths')
    PROOF.mkdir(mode=0o700);x=expected_approval();raw=p.canon(x)+b'\n';p.write_new(APPROVAL,raw);approval_sha=g.sha(raw)
    # This concrete envelope is generated only in the separately root/user-approved
    # first-created workflow scope. It does not self-authorize arbitrary code.
    started=time.monotonic()
    try:
        r=subprocess.run([sys.executable,'-B',str(CODE/'qualification.py'),'--launch',approval_sha],cwd=CODE,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=180,check=False)
        elapsed=time.monotonic()-started
        need(r.returncode==0 and r.stderr==b'' and 0<len(r.stdout)<=g.OUTPUT_MAX and 0<elapsed<180,'actual normal bounded launcher return')
        ret=p.strict(r.stdout);need(r.stdout==p.canon(ret)+b'\n','exact actual returned canonical bytes')
        need({v.name for v in PROOF.iterdir()}=={'approval.json','attempt-once.json'} and {v.name for v in OUTPUT.iterdir()}=={'terminal.json','completion.json','native.stdout','native.stderr','gate-status.partial'},'exact one attempt and raw result inventory')
        attempt=g.read_regular(ATTEMPT,4096);a=p.strict(attempt);need(attempt==p.canon(a)+b'\n' and set(a)=={'kind','approval_sha256','provider_sha256','source_pins_sha256','ci_sha256','expiry_before'} and a['kind']=='fsize-pipe-benign-attempt-once-v1' and a['approval_sha256']==approval_sha and a['provider_sha256']==x['provider_sha256'] and a['source_pins_sha256']==x['source_pins_sha256'] and a['ci_sha256']==x['ci_sha256'] and a['expiry_before']==expiry.evaluate('arm',a['expiry_before']['observed_utc_epoch_ns']),'exact actual consumed approval and expiry')
        terminal=g.read_regular(OUTPUT/'terminal.json',g.MIB);marker=g.read_regular(OUTPUT/'completion.json',4096)
        caps=[read_capture(OUTPUT/n,g.OUTPUT_MAX) for n in ('native.stdout','native.stderr','gate-status.partial')]
        result=replay(ret,terminal,marker,*caps,x,elapsed);after=expiry.require_live('finish')
        need(after['observed_utc_epoch_ns']>=a['expiry_before']['observed_utc_epoch_ns'] and expected_approval()==x and time.monotonic()-started<180,'unchanged actual approval and expiry before final receipt')
        result.update({'approval_sha256':approval_sha,'attempt_sha256':g.sha(attempt),'launcher_stdout_sha256':g.sha(r.stdout),'launcher_elapsed_s':elapsed,'expiry_after':after})
        p.write_new(WORK/'fsize-launcher-normal-return.json',r.stdout)
        out=p.canon(result)+b'\n';p.write_new(WORK/'fsize-observed.json',out)
        need(time.monotonic()-started<180,'overall exact independent normal return before 180s')
        sys.stdout.buffer.write(out);sys.stdout.buffer.flush()
    except BaseException as exc:
        hold={'kind':'fsize-pipe-benign-qualification-HOLD-v1','failure':repr(exc)[:500],'approval_sha256':approval_sha,'native_authority':False,'performance_claim':False}
        try:p.write_new(PROOF/'hold.json',p.canon(hold)+b'\n')
        except BaseException:pass
        raise
if __name__=='__main__':
    if sys.argv==[sys.argv[0],'--observe']:observe()
    elif len(sys.argv)==3 and sys.argv[1]=='--launch' and p.digest(sys.argv[2]):launch(sys.argv[2])
    else:raise ValueError('fixed observer or exact one approval launch only')
