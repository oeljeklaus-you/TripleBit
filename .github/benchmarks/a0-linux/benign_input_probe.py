"""Distinct fixed cat I/O gate only. No product runtime or timing claim.
Requires externally reviewed exact source pins and a positive actual same-job
common sleep gate. Import does not open a native process or executable.
"""
from __future__ import annotations
import argparse,dataclasses,os,pathlib,re,stat,time
import recovery_guard as g
import benign_probe as common
import observe_probe as common_observer
import pipe_guard as pg
import pipe_proof as pp
import echo_protocol as echo
import a0_input as a

AUTHORIZATION_REF='independent-linux-ci-bounded-input-gate-only-v1'
SCOPE='one fixed benign cat bounded-input gate; synthetic exact echo only; no DB/network/writes by child; no performance or product CI claim'
BINARY=pathlib.Path('/usr/bin/cat')
ARGV=['/usr/bin/cat']
LIMITS=common.LIMITS
ALLOCATOR='single-arena'
GUARD_SHA=pg.COMMON_SHA
FIXED_SOURCES={
    'recovery_guard.py':GUARD_SHA,
    'benign_probe.py':'e0c1e8e7dd116c2fcf3b7f5793874bf27229149e2e950e6f87f24704dad073b4',
    'observe_probe.py':'c6b40835cbc77241711fdf48d37847bf98c4fc61de7431de43ac45b8f44c921a',
    'pipe_guard.py':'8f7e16382d2b9f3f9d21ec48e3a65b24e11d5e284895b93f1721bf7d553be4f2',
    'pipe_proof.py':'ed6ed2a615f79b03416a77dc4253e0685c2985a7e72394b9d4903faeca2cf427',
    'echo_protocol.py':'e814370f3c7f478b501295e59f5d3f890fdf8f194df4e3a66dfddbdf8bdf9951',
    'a0_input.py':'fa2f6b078a15b9f1d8ba60fbc95a5170643c312e044a6eed336cbcb273bcf6ec',
    'a0_receipts.py':'1d43f246f152d9b1a01d746e823e0f3c6528611abb7633b0cbf65b50de50a23c',
}
EXTERNAL_SOURCES={'benign_input_probe.py','prepare_input_probe_approval.py','observe_input_probe.py'}
need=g.need

@dataclasses.dataclass(frozen=True)
class Paths:
    workspace:pathlib.Path
    @classmethod
    def from_arg(cls,value):return cls(common.Paths.from_arg(value).workspace)
    @property
    def proof(self):return self.workspace/'input-gate-probe-proof'
    @property
    def approval(self):return self.proof/'approval.json'
    @property
    def attempt(self):return self.proof/'attempt-once.json'
    @property
    def output(self):return self.workspace/'input-gate-probe-run1'
    @property
    def lock(self):return self.workspace/'input-gate-probe-exclusive.lock'
    @property
    def observed(self):return self.workspace/'input-gate-probe-observed.json'

def check_source_shape(pins):
    need(type(pins) is dict and set(pins)==set(FIXED_SOURCES)|EXTERNAL_SOURCES and all(g.shape(v) for v in pins.values()) and all(pins[k]==v for k,v in FIXED_SOURCES.items()),'exact reviewed helper and external source pin set')
    return pins

def check_sources(pins):
    pins=check_source_shape(pins)
    root=pathlib.Path('/bench-code')
    need(root.resolve(strict=True)==root and root.is_dir() and not root.is_symlink() and os.statvfs(root).f_flag&os.ST_RDONLY,'actual read-only source root')
    for name,digest in pins.items():g.read_regular(root/name,g.MIB,digest)
    for mod in (g,common,common_observer,pg,pp,echo,a,a.r):
        p=pathlib.Path(mod.__file__).resolve(strict=True);need(p.parent==root and p.name in pins,'exact imported sibling source')
    need(pathlib.Path(__file__).resolve(strict=True)==root/'benign_input_probe.py','exact input launcher')
    return pins

def output_probe(paths,pins,ci,expected=None):
    obs=common_observer.verify_observed_probe(paths.workspace,GUARD_SHA,pins['benign_probe.py'],pins['observe_probe.py'],ci)
    digest=g.sha(g.read_regular(paths.workspace/common_observer.OBSERVED,g.MIB))
    need(obs['ci']==ci and obs['returncode']==0 and (expected is None or digest==expected),'same-job positive actual common output probe')
    return digest

def approval_schema(raw,digest,pins):
    pins=check_source_shape(pins)
    need(g.shape(digest) and g.sha(raw)==digest,'independently pinned approval bytes')
    x=g.unique_json(raw)
    need(type(x) is dict and set(x)=={'kind','authorization_ref','scope','one_attempt','explicit_root_review','ordinary_ci_exemption','ci','sources','output_probe_sha256','binary','argv','allocator','limits','input'},'strict distinct input probe approval schema')
    need(x['kind']=='benign-input-gate-root-approval-v1' and x['authorization_ref']==AUTHORIZATION_REF and x['scope']==SCOPE and x['one_attempt'] is True and x['explicit_root_review'] is True and x['ordinary_ci_exemption']=='benign-input-probe-only-not-product' and common.valid_ci(x['ci']) and x['sources']==pins and g.shape(x['output_probe_sha256']),'actual separate scope and reviewed CI binding')
    cell=echo.EchoCell()
    need(x['argv']==ARGV and x['allocator']=={'mode':ALLOCATOR,'host_libc':'glibc 2.41','child_override':{'GLIBC_TUNABLES':'glibc.malloc.arena_max=1'}} and x['limits']==LIMITS and x['input']=={'cell':cell.name,'sha256':cell.sha256,'bytes':len(cell.stream)},'exact fixed benign input and original limits')
    b=x['binary']
    need(type(b) is dict and set(b)=={'path','sha256','size','dev','ino','elf_interp'} and b['path']==str(BINARY) and g.shape(b['sha256']) and type(b['size']) is int and 0<b['size']<=16*g.MIB and type(b['dev']) is int and b['dev']>=0 and type(b['ino']) is int and b['ino']>0 and b['elf_interp'] in ('/lib64/ld-linux-x86-64.so.2','/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2'),'fixed actual cat identity')
    return x

class InputProbe:
    protocol_kind=pg.CAT_KIND;cell_name='fixed-echo-two'
    def __init__(self,x,approval_sha,pins,paths):
        self.x=x;self.approval_sha=approval_sha;self.pins=pins;self.paths=paths
        self.binary=BINARY;self.binary_sha=x['binary']['sha256'];self.binary_size=x['binary']['size']
        self.argv=ARGV.copy();self.allocator=ALLOCATOR;self.scope=SCOPE;self.artifact_roots=(paths.proof,)
    def verify_runtime_approval(self):
        need(check_sources(self.pins)==self.pins and common.ci_context()==self.x['ci'],'immutable exact same-job sources and CI')
        raw=g.read_regular(self.paths.approval,g.MIB,self.approval_sha)
        need(approval_schema(raw,self.approval_sha,self.pins)==self.x,'unchanged approval binding')
        return True
    def verify_output_probe(self):
        need(output_probe(self.paths,self.pins,self.x['ci'],self.x['output_probe_sha256'])==self.x['output_probe_sha256'],'actual same-job output probe unchanged')
        return True
    def verify_ordinary_ci(self):
        need(self.protocol_kind==pg.CAT_KIND and self.binary==BINARY and self.argv==ARGV and self.scope==SCOPE and self.x['ordinary_ci_exemption']=='benign-input-probe-only-not-product' and self.verify_runtime_approval() is True,'fixed benign-only CI exemption')
        return True
    def verify_provenance(self):
        need(self.verify_runtime_approval() is True and self.verify_output_probe() is True and self.binary==BINARY and self.argv==ARGV and self.allocator==ALLOCATOR,'exact benign scope')
        need(BINARY.resolve(strict=True)==BINARY and not BINARY.is_symlink(),'fixed nonsymlink cat')
        fd=os.open(BINARY,os.O_RDONLY|os.O_CLOEXEC|os.O_NOFOLLOW)
        try:
            h,st=g.hash_fd(fd,16*g.MIB);b=self.x['binary']
            need((h,st.st_size,st.st_dev,st.st_ino)==(b['sha256'],b['size'],b['dev'],b['ino']) and stat.S_ISREG(st.st_mode) and st.st_mode&0o111 and not st.st_mode&(stat.S_ISUID|stat.S_ISGID),'actual reviewed cat executable identity')
            need(g.elf_interp(fd).rstrip(b'\0').decode('ascii')==b['elf_interp'] and os.confstr('CS_GNU_LIBC_VERSION')=='glibc 2.41','actual exact ELF/glibc')
            g.allocator_env(os.environ,ALLOCATOR,'glibc 2.41')
        finally:os.close(fd)
        return True
    @staticmethod
    def verify_receipts(stdout,stderr,protocol):
        need(pp.validate_echo(stdout,stderr,protocol),'independent exact harmless echo verification')
        return {'verified':True,'probe_only':True,'protocol':protocol,'product_native_executed':False,'product_ci_pass':False,'performance_claim':False}

def verify_disk_input(paths,cell,disk):
    with a.InputPin(paths.output/'input',cell) as pin:
        need(pin.verify()==disk['input_cleanup_pin'],'actual readonly exact input file identity after cleanup')
    stdout=g.read_regular(paths.output/'native.stdout',g.MIB,cell.sha256)
    common.empty_regular(paths.output/'native.stderr');common.empty_regular(paths.output/'gate-status.partial')
    need(pp.validate_transport_terminal(disk,cell,stdout,b'') and disk['gate_status_sha256']==g.sha(b''),'independent exact input/raw actual evidence')
    return stdout

def validate_completion(returned,raw,marker,x,elapsed):
    need(type(returned) is dict and returned.get('final_event')=='PASS' and type(elapsed) in (int,float) and 0<elapsed<180,'actual normal controller return')
    d=g.unique_json(raw)
    need(d==g.unique_json(g.canon({**returned,'final_event':'PASS_PENDING_COMPLETION_MARKER'})) and g.unique_json(marker)=={'kind':'new-guard-completion-candidate-v1','terminal_sha256':g.sha(raw),'completion_candidate':True},'exact terminal/marker readback')
    need(g.exit_race_terminal(d) is True and d['kind']=='new-guard-recovery-candidate-v1' and d['scope']==SCOPE and d['original_guard_recovered'] is False and d['typed_native_failure'] is None,'exact v3 positive bounded completion')
    cpu=d['quiet_cpu_samples'];need(len(cpu)==5 and all(type(y) in (int,float) and 0<=y<=25 for y in cpu) and 0<d['elapsed_s']<180 and 0<d['peak_aggregate_rss']<=g.RSS_MAX and d['workspace_free_min']>=g.WORK_MIN and d['tmp_free_min']>=g.TMP_MIN and 0<=d['scratch_peak']<=g.SCRATCH_MAX,'actual unchanged resource caps')
    rd=d['positive_preexec'];ed=d['positive_exec'];b=x['binary']
    need(rd['identity']==ed['identity'] and rd['limits']==ed['limits']==[g.AS_SOFT,g.AS_HARD] and rd['pidfd_positive'] is True and ed['pidfd_positive'] is True and ed['exec_status_eof'] is True and g.shape(rd['ready_frame_sha256']),'actual positive preexec/exec')
    ident=rd['identity'];need(set(ident)=={'pid','start','sid','pgid','dev','ino'} and type(ident['pid']) is int and ident['pid']>0 and type(ident['start']) is int and ident['start']>0 and ident['sid']==ident['pgid']==ident['pid'] and (ident['dev'],ident['ino'])==(b['dev'],b['ino']) and ed['actual_exe']==[b['dev'],b['ino']],'same bound actual cat identity')
    rfd=rd['observed_fds'];efd=ed['observed_fds']
    need(rfd==rd['expected_fds'] and efd==ed['expected_fds'] and len(rfd)==6 and set(efd)=={'0','1','2'} and efd=={k:rfd[k] for k in ('0','1','2')},'exact six/three actual child FDs')
    need(all(re.fullmatch(r'0|[1-9][0-9]*',k) is not None and type(v) is list and len(v)==4 and all(type(z) is int and z>=0 for z in v) for k,v in rfd.items()),'canonical recorded FD identity')
    extras={k:v for k,v in rfd.items() if k not in ('0','1','2')};pinned=[v for v in extras.values() if v[:2]==[b['dev'],b['ino']]]
    need(len(pinned)==1 and pinned[0][2:]==[stat.S_IFREG,os.O_CLOEXEC] and all(v[3]==os.O_CLOEXEC for v in extras.values()) and all(v[3]==0 for v in efd.values()),'exact pinned executable and close-on-exec extra FDs')
    c=echo.EchoCell()
    p=d['result']['protocol']
    need(pp.validate_transport_terminal(d,c,c.stream,b'') and d['result']==InputProbe.verify_receipts(c.stream,b'',p),'exact independent input transport/no product claim')
    return {'kind':'benign-input-gate-verification-v1','final_event':'INPUT_GATE_PASS','scope':SCOPE,'terminal_sha256':g.sha(raw),'completion_candidate_sha256':g.sha(marker),'input_sha256':c.sha256,'input_bytes':len(c.stream),'positive_pidfd_exec_fd0_fifo':True,'exact_parent_input_and_echo':True,'owned_children_remaining':[],'child_reaped':True,'product_native_executed':False,'product_ci_pass':False,'performance_claim':False}

def main():
    ap=argparse.ArgumentParser(description='One distinct fixed benign bounded-input qualification')
    ap.add_argument('--workspace',required=True);ap.add_argument('--approval-sha256',required=True);ap.add_argument('--source-pins-json',required=True)
    args=ap.parse_args();paths=Paths.from_arg(args.workspace);pins=check_sources(g.unique_json(args.source_pins_json))
    need(paths.proof.is_dir() and not paths.proof.is_symlink() and paths.proof.resolve(strict=True)==paths.proof and {p.name for p in paths.proof.iterdir()}=={'approval.json'} and not paths.output.exists() and not paths.output.is_symlink() and not paths.lock.exists() and not paths.lock.is_symlink() and not paths.observed.exists() and not paths.observed.is_symlink(),'fresh input probe attempt')
    x=approval_schema(g.read_regular(paths.approval,g.MIB,args.approval_sha256),args.approval_sha256,pins)
    need(common.ci_context()==x['ci'],'same actual approved CI')
    attempt=g.canon({'kind':'benign-input-gate-attempt-once-v1','approval_sha256':args.approval_sha256,'sources':pins})+b'\n';g.write_new(paths.attempt,attempt);need(g.read_regular(paths.attempt,4096)==attempt,'attempt consumed before probing')
    t=time.monotonic()
    try:
        spec=InputProbe(x,args.approval_sha256,pins,paths)
        returned=pg.run_pipe_arm(paths.workspace,paths.output,spec,paths.lock)
        raw=g.read_regular(paths.output/'terminal.json',g.MIB);marker=g.read_regular(paths.output/'completion.json',4096)
        verification=validate_completion(returned,raw,marker,x,time.monotonic()-t)
        verify_disk_input(paths,echo.EchoCell(),g.unique_json(raw))
        verification.update({'approval_sha256':args.approval_sha256,'attempt_sha256':g.sha(attempt),'sources':pins,'ci':x['ci'],'output_probe_sha256':x['output_probe_sha256']})
        vr=g.canon(verification)+b'\n';g.write_new(paths.output/'probe-verification.json',vr);need(g.read_regular(paths.output/'probe-verification.json',g.MIB)==vr and time.monotonic()-t<180,'complete actual proof readback before deadline')
        print(vr.decode(),end='',flush=True)
    except BaseException as exc:
        hold={'kind':'benign-input-gate-verification-v1','final_event':'INPUT_GATE_HOLD','scope':SCOPE,'failure':repr(exc),'ci':x['ci'],'approval_sha256':args.approval_sha256,'product_native_executed':False,'product_ci_pass':False,'performance_claim':False}
        try:g.write_new(paths.proof/'hold.json',g.canon(hold)+b'\n')
        except BaseException:pass
        print(g.canon(hold).decode(),flush=True);raise SystemExit(1)

if __name__=='__main__':main()
