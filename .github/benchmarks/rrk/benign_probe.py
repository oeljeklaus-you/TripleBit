"""Fixed benign CI qualification only; no database or performance result.
Importing this module does not open a process or a system executable. The
launcher requires an independently authorized, pinned public CI record.
"""
from __future__ import annotations
import argparse, dataclasses, os, pathlib, re, stat, time
import recovery_guard as g

@dataclasses.dataclass(frozen=True)
class Paths:
    workspace: pathlib.Path
    @classmethod
    def from_arg(cls, value):
        p=pathlib.Path(value)
        g.need(p==pathlib.Path('/bench') and p==p.resolve(strict=True) and p.is_dir() and not p.is_symlink() and len(p.parts)>1,'canonical dedicated workspace')
        return cls(p)
    @property
    def proof(self):return self.workspace/'gate-probe-proof'
    @property
    def approval(self):return self.proof/'approval.json'
    @property
    def attempt(self):return self.proof/'attempt-once.json'
    @property
    def output(self):return self.workspace/'gate-probe-run1'
    @property
    def lock(self):return self.workspace/'gate-probe-exclusive.lock'

AUTHORIZATION_REF='independent-linux-ci-exit-readiness-gate-only-v1'
BINARY=pathlib.Path('/usr/bin/sleep')
ARGV=('/usr/bin/sleep','3')
ALLOCATOR='single-arena'
GUARD_SHA='1d750c5428655ecdbb38b92d3bfaf441d81297abaa8305c0622cd046c29b5ef0'
SCOPE='one harmless positive gate-only /usr/bin/sleep 3; no DB/network/writes; no product performance or CI claim'
LIMITS={'as_soft':g.AS_SOFT,'as_hard':g.AS_HARD,'aggregate_rss':g.RSS_MAX,'workspace_min':g.WORK_MIN,'tmp_min':g.TMP_MIN,'scratch_max':g.SCRATCH_MAX,'output_max':g.OUTPUT_MAX,'deadline_s':180,'quiet_samples':5,'quiet_each_cpu_max_pct':25,'cleanup_reserve_s':5}
need=g.need

def valid_ci(x):
    return type(x) is dict and set(x)=={'run_id','run_attempt','head_sha','job'} and type(x['run_id']) is str and re.fullmatch(r'[1-9][0-9]{0,19}',x['run_id']) is not None and x['run_attempt']=='1' and type(x['head_sha']) is str and g.shape(x['head_sha'],40) and type(x['job']) is str and re.fullmatch(r'[A-Za-z0-9_-]{1,100}',x['job']) is not None

def ci_context():
    """Actual public CI correlation and unprivileged/no-network runtime check."""
    x={'run_id':os.environ.get('GITHUB_RUN_ID'),'run_attempt':os.environ.get('GITHUB_RUN_ATTEMPT'),'head_sha':os.environ.get('GITHUB_SHA'),'job':os.environ.get('GITHUB_JOB')}
    need(os.environ.get('GITHUB_ACTIONS')=='true' and valid_ci(x),'reviewed GitHub Actions first-attempt context')
    need(os.getuid()==os.geteuid()!=0 and os.getgid()==os.getegid()!=0 and 0 not in os.getgroups(),'unprivileged runner identity')
    rows=g.proc_bytes('/proc/self/status').decode('ascii').splitlines()
    def field(name):
        hits=[line.split() for line in rows if line.startswith(name+':')]
        need(len(hits)==1 and len(hits[0])==2,'actual process privilege field')
        return hits[0][1]
    need(field('NoNewPrivs')=='1' and all(re.fullmatch(r'0+',field(name)) for name in ('CapEff','CapPrm','CapAmb')),'no new privileges and zero effective/permitted/ambient capabilities')
    net=g.proc_bytes('/proc/self/net/dev').decode('ascii').splitlines()
    need(len(net)==3 and net[2].split(':',1)[0].strip()=='lo','isolated network namespace loopback only')
    return x

# Pure external approval/terminal schema validation. No actual OS observation.
def approval_schema(raw,sha,launcher_sha):
    need(g.shape(sha) and g.sha(raw)==sha and g.shape(launcher_sha),'independently pinned approval bytes')
    x=g.unique_json(raw)
    need(type(x) is dict and set(x)=={'kind','scope','one_attempt','authorization_ref','ci','explicit_root_review','guard_sha256','launcher_sha256','ordinary_ci_exemption','binary','argv','allocator','limits'},'strict probe approval schema')
    need(x['kind']=='benign-gate-only-root-approval-v1' and x['scope']==SCOPE and x['one_attempt'] is True and x['explicit_root_review'] is True and x['authorization_ref']==AUTHORIZATION_REF and valid_ci(x['ci']),'explicit scoped root/user approval record')
    need(x['guard_sha256']==GUARD_SHA and x['launcher_sha256']==launcher_sha and x['ordinary_ci_exemption']=='benign-probe-only-not-product' and x['argv']==list(ARGV) and x['allocator']=={'mode':ALLOCATOR,'host_libc':'glibc 2.41','child_override':{'GLIBC_TUNABLES':'glibc.malloc.arena_max=1'}} and x['limits']==LIMITS,'exact reviewed benign scope and unchanged guard limits')
    b=x['binary'];need(type(b) is dict and set(b)=={'path','sha256','size','dev','ino','elf_interp'} and b['path']==str(BINARY) and g.shape(b['sha256']) and type(b['size']) is int and 0<b['size']<=16*g.MIB and type(b['dev']) is int and b['dev']>=0 and type(b['ino']) is int and b['ino']>0 and b['elf_interp'] in ('/lib64/ld-linux-x86-64.so.2','/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2'),'actual independently preverified benign ELF identity')
    return x

class BenignProbe:
    """Fixed harmless adapter. Ordinary CI exemption cannot select another binary/argv."""
    def __init__(self,x,approval_sha,launcher_sha,paths):
        self.x=x;self.approval_sha=approval_sha;self.launcher_sha=launcher_sha;self.paths=paths;self.binary=BINARY;self.binary_sha=x['binary']['sha256'];self.binary_size=x['binary']['size'];self.argv=list(ARGV);self.allocator=ALLOCATOR;self.artifact_roots=(paths.proof,);self.scope=SCOPE
    def verify_runtime_approval(self):
        raw=g.read_regular(self.paths.approval,g.MIB,self.approval_sha)
        need(approval_schema(raw,self.approval_sha,self.launcher_sha)==self.x and ci_context()==self.x['ci'],'unchanged explicit CI approval and environment')
        need(g.sha(g.read_regular(pathlib.Path(g.__file__),g.MIB,GUARD_SHA))==GUARD_SHA and g.sha(g.read_regular(pathlib.Path(__file__),g.MIB,self.launcher_sha))==self.launcher_sha,'immutable reviewed guard and launcher');return True
    def verify_ordinary_ci(self):
        # Only this fixed system sleep process is exempt. Product CI remains unchanged.
        need(self.binary==BINARY and self.argv==list(ARGV) and self.scope==SCOPE and self.x['ordinary_ci_exemption']=='benign-probe-only-not-product' and self.verify_runtime_approval() is True,'explicit benign-only ordinary CI exemption');return True
    def verify_provenance(self):
        # This actual executable read/ELF check is performed only after valid approval.
        need(self.verify_runtime_approval() is True and self.binary==BINARY and self.argv==list(ARGV) and self.allocator==ALLOCATOR,'exact benign adapter')
        need(BINARY.resolve(strict=True)==BINARY and not BINARY.is_symlink(),'fixed non-symlink benign path')
        fd=os.open(BINARY,os.O_RDONLY|os.O_CLOEXEC|os.O_NOFOLLOW)
        try:
            hashed,st=g.hash_fd(fd,16*g.MIB);b=self.x['binary']
            need((hashed,st.st_size,st.st_dev,st.st_ino)==(b['sha256'],b['size'],b['dev'],b['ino']) and stat.S_ISREG(st.st_mode) and st.st_mode&0o111 and not st.st_mode&(stat.S_ISUID|stat.S_ISGID),'exact approved benign executable bytes/inode/modes')
            need(g.elf_interp(fd).rstrip(b'\0').decode('ascii')==b['elf_interp'] and os.confstr('CS_GNU_LIBC_VERSION')=='glibc 2.41','exact approved ELF/glibc');g.allocator_env(os.environ,ALLOCATOR,'glibc 2.41')
        finally:os.close(fd)
        return True
    @staticmethod
    def verify_receipts(stdout,stderr):
        need(stdout==stderr==b'','benign sleep must produce empty stdout and stderr')
        return {'verified':True,'probe_only':True,'stdout_empty':True,'stderr_empty':True,'product_native_executed':False,'product_ci_pass':False,'performance_claim':False}


def validate_completion(returned,raw,marker,x,elapsed):
    """Pure independent positive proof. A disk candidate marker alone is insufficient."""
    need(type(returned) is dict and returned.get('final_event')=='PASS' and elapsed<180 and elapsed>=0,'actual normal controller return within deadline')
    disk=g.unique_json(raw);m=g.unique_json(marker)
    need(disk==g.unique_json(g.canon({**returned,'final_event':'PASS_PENDING_COMPLETION_MARKER'})) and m=={'kind':'new-guard-completion-candidate-v1','terminal_sha256':g.sha(raw),'completion_candidate':True},'exact provisional terminal and completion marker readback')
    need(disk['kind']=='new-guard-recovery-candidate-v1' and disk['original_guard_recovered'] is False and disk['scope']==SCOPE and disk['failure'] is None and disk['phase']=='pass' and disk['cleanup_errors']==[] and disk['remaining_owned_children']==[] and disk['child_reaped'] is True and disk['exitcode']==0 and disk['result']==BenignProbe.verify_receipts(b'',b''),'positive exact gate-only result, cleanup, zero native exit')
    need(g.exit_race_terminal(disk) is True,'independent exact v3 normal or bounded recovered owned-exit proof')
    need(disk['stdout_bytes']==disk['stderr_bytes']==0 and disk['stdout_sha256']==disk['stderr_sha256']==g.sha(b'') and disk['typed_native_failure'] is None,'exact empty output proof')
    cpu=disk['quiet_cpu_samples'];need(len(cpu)==5 and all(type(y) in (int,float) and 0<=y<=25 for y in cpu),'actual five quiet samples')
    need(0<disk['elapsed_s']<180 and 0<disk['peak_aggregate_rss']<=g.RSS_MAX and disk['workspace_free_min']>=g.WORK_MIN and disk['tmp_free_min']>=g.TMP_MIN and 0<=disk['scratch_peak']<=g.SCRATCH_MAX,'actual original bounds')
    ready=disk['positive_preexec'];exe=disk['positive_exec'];b=x['binary']
    need(type(ready) is dict and type(exe) is dict and ready['identity']==exe['identity'] and ready['limits']==exe['limits']==[g.AS_SOFT,g.AS_HARD] and ready['pidfd_positive'] is True and exe['pidfd_positive'] is True and exe['exec_status_eof'] is True and g.shape(ready['ready_frame_sha256']),'positive actual preexec/exec/PIDFD/limits')
    ident=ready['identity'];need(set(ident)=={'pid','start','sid','pgid','dev','ino'} and type(ident['pid']) is int and ident['pid']>0 and ident['start']>0 and ident['sid']==ident['pgid']==ident['pid'] and (ident['dev'],ident['ino'])==(b['dev'],b['ino']) and exe['actual_exe']==[b['dev'],b['ino']],'exact approved live PID/session/start and executable inode')
    rfd=ready['expected_fds'];efd=exe['expected_fds'];need(rfd==ready['observed_fds'] and efd==exe['observed_fds'] and len(rfd)==6 and set(efd)=={'0','1','2'} and efd=={k:rfd[k] for k in ('0','1','2')},'complete actual preexec/postexec FD inventory')
    need(all(re.fullmatch(r'0|[1-9][0-9]*',k) is not None and type(v) is list and len(v)==4 and all(type(z) is int and z>=0 for z in v) for k,v in rfd.items()),'canonical recorded FD identity')
    extra={k:v for k,v in rfd.items() if k not in ('0','1','2')};pinned=[v for v in extra.values() if v[:2]==[b['dev'],b['ino']]]
    need(len(pinned)==1 and pinned[0][2:]==[stat.S_IFREG,os.O_CLOEXEC] and all(v[3]==os.O_CLOEXEC for v in extra.values()) and all(v[3]==0 for v in efd.values()),'pinned executable FD and close-on-exec evidence')
    return {'kind':'benign-gate-only-verification-v1','final_event':'GATE_PROBE_PASS','scope':SCOPE,'terminal_sha256':g.sha(raw),'completion_candidate_sha256':g.sha(marker),'positive_pidfd_preexec_exec':True,'empty_stdout_stderr':True,'owned_children_remaining':[],'child_reaped':True,'product_native_executed':False,'product_ci_pass':False,'performance_claim':False}


def empty_regular(path):
    fd=os.open(path,os.O_RDONLY|os.O_CLOEXEC|os.O_NOFOLLOW)
    try:
        st=os.fstat(fd);need(stat.S_ISREG(st.st_mode) and st.st_size==0 and os.read(fd,1)==b'','exact empty regular output file')
    finally:os.close(fd)


def main():
    # No arbitrary argv/path/executable parameter. Root supplies only the exact
    # independent approval digest; launch is deliberately one attempt.
    ap=argparse.ArgumentParser(description='One independently approved harmless gate-only sleep3 probe')
    ap.add_argument('--workspace',required=True);ap.add_argument('--approval-sha256',required=True);args=ap.parse_args();paths=Paths.from_arg(args.workspace)
    source=pathlib.Path(__file__).resolve(strict=True);need(source==pathlib.Path('/bench-code/benign_probe.py') and pathlib.Path(g.__file__).resolve(strict=True)==source.with_name('recovery_guard.py'),'fixed read-only CI source paths')
    launcher_sha=g.sha(g.read_regular(pathlib.Path(__file__),g.MIB));g.read_regular(pathlib.Path(g.__file__),g.MIB,GUARD_SHA)
    need(paths.proof.is_dir() and not paths.proof.is_symlink() and paths.proof.resolve(strict=True)==paths.proof and {p.name for p in paths.proof.iterdir()}=={'approval.json'} and not paths.output.exists() and not paths.output.is_symlink() and not paths.lock.exists() and not paths.lock.is_symlink(),'fresh exact one-attempt approval inventory')
    x=approval_schema(g.read_regular(paths.approval,g.MIB,args.approval_sha256),args.approval_sha256,launcher_sha);need(ci_context()==x['ci'],'exact independently authorized CI context')
    # Persist the consumption marker before any actual executable/OS probe. No
    # automatic retry, even when preflight fails; leave marker and HOLD evidence.
    attempt=g.canon({'kind':'benign-gate-only-attempt-once-v1','approval_sha256':args.approval_sha256,'guard_sha256':GUARD_SHA,'launcher_sha256':launcher_sha})+b'\n';g.write_new(paths.attempt,attempt);need(g.read_regular(paths.attempt,4096)==attempt,'one attempt marker readback')
    t=time.monotonic();verification=None
    try:
        spec=BenignProbe(x,args.approval_sha256,launcher_sha,paths);returned=g.run_arm(paths.workspace,paths.output,spec,paths.lock)
        raw=g.read_regular(paths.output/'terminal.json',g.MIB);marker=g.read_regular(paths.output/'completion.json',4096)
        for n in ('native.stdout','native.stderr'):empty_regular(paths.output/n)
        verification=validate_completion(returned,raw,marker,x,time.monotonic()-t)
        verification.update({'approval_sha256':args.approval_sha256,'guard_sha256':GUARD_SHA,'launcher_sha256':launcher_sha,'attempt_sha256':g.sha(attempt),'ci':x['ci']})
        # Actual returned GATE_PROBE_PASS requires this final readback too. Disk
        # record alone is not sufficient; root observes normal exit and stdout.
        vr=g.canon(verification)+b'\n';g.write_new(paths.output/'probe-verification.json',vr);need(g.read_regular(paths.output/'probe-verification.json',g.MIB)==vr and time.monotonic()-t<180,'positive verification readback before deadline')
        print(g.canon(verification).decode(),flush=True)
    except BaseException as e:
        hold={'kind':'benign-gate-only-verification-v1','final_event':'GATE_PROBE_HOLD','scope':SCOPE,'failure':repr(e),'ci':x['ci'],'approval_sha256':args.approval_sha256,'product_native_executed':False,'product_ci_pass':False,'performance_claim':False}
        try:g.write_new(paths.proof/'hold.json',g.canon(hold)+b'\n')
        except BaseException:pass
        print(g.canon(hold).decode(),flush=True);raise SystemExit(1)

if __name__=='__main__':main()
