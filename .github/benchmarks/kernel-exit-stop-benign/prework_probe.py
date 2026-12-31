"""Fixed benign pre-work qualification; standalone positive pre-work gate with actual build pins.
No arbitrary executable/argv and no self-created approval. Import is static.
"""
from __future__ import annotations
import argparse, dataclasses, io, math, os, pathlib, stat, time, zipfile
import recovery_guard as g
import trace_prework_guard as h
import prework_guard as prior
import benign_probe as normal
import default_scope_observer as dso
import default_scope_capture as ds

CODE=pathlib.Path('/bench-code')
SOURCE_SHA='251f099dba9d280f12cbd3e040132f25919cef0e85eb05f35fe41b96bbddc890'
BASE_SHA='1d750c5428655ecdbb38b92d3bfaf441d81297abaa8305c0622cd046c29b5ef0'
PREWORK_SHA='8ea27072ef3a58ceb7165fd4b7cf30f424a2c4f940648746e0421a21924728a5'
NORMAL_SUPPORT_SHA='e0c1e8e7dd116c2fcf3b7f5793874bf27229149e2e950e6f87f24704dad073b4'
AUTH_REF='independent-linux-ci-kernel-exit-stop-benign-default16-20261231-v1'
SCOPE='one standalone harmless source-pinned kernel-exit-stop probe; no DB/network/benchmark; 3s sleep after exact grant+EOF'
BINARY=pathlib.Path('/bench/prework-benign-input/benign_prework')
ARGV=[str(BINARY)]
DONE=b'B1_PREWORK_BENIGN_PASS_V1\n'
FLAGS=['-O2','-std=c++20','-Wall','-Wextra','-Werror','-fno-lto']
LIMITS=normal.LIMITS
need=g.need
@dataclasses.dataclass(frozen=True)
class Paths:
    workspace:pathlib.Path
    @classmethod
    def from_arg(cls,v):
        p=normal.Paths.from_arg(v).workspace
        return cls(p)
    @property
    def proof(self):return self.workspace/'prework-probe-proof'
    @property
    def approval(self):return self.proof/'approval.json'
    @property
    def attempt(self):return self.proof/'attempt-once.json'
    @property
    def input(self):return self.workspace/'prework-benign-input'
    @property
    def output(self):return self.workspace/'prework-probe-run1'
    @property
    def lock(self):return self.workspace/'prework-probe-exclusive.lock'

def source_pins(launcher_sha):
    need(g.shape(launcher_sha) and pathlib.Path(__file__).resolve(strict=True)==CODE/'prework_probe.py' and pathlib.Path(g.__file__).resolve(strict=True)==CODE/'recovery_guard.py' and pathlib.Path(h.__file__).resolve(strict=True)==CODE/'trace_prework_guard.py' and pathlib.Path(prior.__file__).resolve(strict=True)==CODE/'prework_guard.py' and pathlib.Path(dso.__file__).resolve(strict=True)==CODE/'default_scope_observer.py' and pathlib.Path(ds.__file__).resolve(strict=True)==CODE/'default_scope_capture.py' and os.statvfs(CODE).f_flag&os.ST_RDONLY,'exact reviewed read-only source mount')
    for n,digest in [('recovery_guard.py',BASE_SHA),('trace_prework_guard.py',PREWORK_SHA),('prework_guard.py','614349d5284c5e1cb0335d86b887f619c8a37c7dbb90494b1335437373f6f16d'),('kernel_exit_observer.py','adef82c308ecf3c3ae9c898d9ae936121bac1cbed7ee79348710ce17f689e0bc'),('benign_prework.cpp',SOURCE_SHA),('benign_probe.py',NORMAL_SUPPORT_SHA),('default_scope_observer.py','730d44df1a5280b2ada8d32cdbcd7b54f9d3c59d3b215a102953e7858b6bc421'),('default_scope_capture.py','46148791a2bf24b1798405a8b7bc11bfa1edcb9b4778539d3832146e6236d996'),('prework_probe.py',launcher_sha)]:g.read_regular(CODE/n,g.MIB,digest)
    return True

def approval_schema(raw,approval_sha,launcher_sha):
    need(g.shape(approval_sha) and g.sha(raw)==approval_sha and g.shape(launcher_sha),'actual externally reviewed benign approval digest')
    x=g.unique_json(raw);required={'kind','one_attempt','authorization_ref','scope','ci','explicit_root_review','base_guard_sha256','prework_guard_sha256','launcher_sha256','source_sha256','build_proof_sha256','binary','build_artifact','argv','allocator','limits','protocol','ordinary_ci_exemption','default_scope'}
    need(type(x) is dict and set(x)==required,'strict benign prework approval schema')
    need(x['kind']=='benign-prework-kernel-exit-root-approval-v1' and x['one_attempt'] is True and x['explicit_root_review'] is True and x['authorization_ref']==AUTH_REF and x['scope']==SCOPE and normal.valid_ci(x['ci']) and x['base_guard_sha256']==BASE_SHA and x['prework_guard_sha256']==PREWORK_SHA and x['launcher_sha256']==launcher_sha and x['source_sha256']==SOURCE_SHA and x['protocol']==h.PREWORK_PROTOCOL and x['ordinary_ci_exemption']=='benign-prework-only-not-product' and x['argv']==ARGV and x['allocator']=={'mode':'default','host_libc':'glibc 2.41','child_override':{}} and x['default_scope']=={'stack_soft':16777216,'stack_hard':'unlimited','env_prefixes':['MALLOC_','GLIBC_','LD_']} and x['limits']==LIMITS and g.shape(x['build_proof_sha256']),'exact authorized harmless separate prework scope and original caps')
    b=x['binary'];need(type(b) is dict and set(b)=={'path','sha256','size','dev','ino','elf_interp'} and b['path']==str(BINARY) and g.shape(b['sha256']) and type(b['size']) is int and 0<b['size']<=16*g.MIB and type(b['dev']) is int and b['dev']>=0 and type(b['ino']) is int and b['ino']>0 and b['elf_interp'] in ('/lib64/ld-linux-x86-64.so.2','/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2'),'actual independently approved fixed benign binary')
    a=x['build_artifact'];need(type(a) is dict and set(a)=={'run_id','job_id','head_sha','job_name','artifact_id','zip_sha256','zip_size'} and all(type(a[k]) is int and a[k]>0 for k in ('run_id','job_id','artifact_id')) and g.shape(a['head_sha'],40) and a['job_name']=='benign-build-only' and g.shape(a['zip_sha256']) and type(a['zip_size']) is int and 0<a['zip_size']<=32*g.MIB,'actual authenticated build-only provider artifact pin')
    need(a=={'run_id':52883470375,'job_id':163717615753,'head_sha':'a30caf61ef15fb8a60347f24b99ade0a9108ea71','job_name':'benign-build-only','artifact_id':18296255932,'zip_sha256':'5ae3e003d24c7019a8fc982a2fb4326c9133125eeceb9c5983732a4673519087','zip_size':3871} and x['build_proof_sha256']=='cc5fcf9437e6ef7f34cb5853a59b3ba0aed3cfa7c9ba4ba436d8f54c74ec231d' and (b['sha256'],b['size'])==('c34fcbb31861303a09025bc2ec8411770c0a17e610ac7970d3e6f824ec70f445',16352),'exact renewed artifact and same fixed binary')
    return x

def validate_build(raw,x):
    need(g.sha(raw)==x['build_proof_sha256'],'actual independently reviewed benign build proof bytes')
    p=g.unique_json(raw);a=x['build_artifact'];b=x['binary']
    need(type(p) is dict and set(p)=={'kind','source_sha256','protocol','flags','compiler','binary','ci','native_executed','benchmark_executed','product_native_executed'},'exact benign build-only proof')
    need(p['kind']=='b1-prework-benign-build-only-v1' and p['source_sha256']==SOURCE_SHA and p['protocol']==h.PREWORK_PROTOCOL and p['flags']==FLAGS and p['binary']=={'sha256':b['sha256'],'size':b['size']} and p['ci']=={'run_id':str(a['run_id']),'run_attempt':'1','head_sha':a['head_sha'],'job':a['job_name']} and p['native_executed'] is False and p['benchmark_executed'] is False and p['product_native_executed'] is False,'exact pinned source, binary, build-only CI and no native run')
    c=p['compiler'];need(type(c) is dict and set(c)=={'sha256','version'} and g.shape(c['sha256']) and type(c['version']) is str and 0<len(c['version'])<=256,'actual root-reviewed compiler proof')
    return True


def validate_artifact_zip(path,x):
    a=x['build_artifact'];b=x['binary'];raw=g.read_regular(path/'artifact.zip',32*g.MIB,a['zip_sha256'])
    need(len(raw)==a['zip_size'],'exact approved provider ZIP size')
    files={'benign_prework':g.read_regular(path/'benign_prework',16*g.MIB,b['sha256']),'build-proof.json':g.read_regular(path/'build-proof.json',g.MIB,x['build_proof_sha256']),'SHA256SUMS':g.read_regular(path/'SHA256SUMS',4096)}
    need(len(files['benign_prework'])==b['size'],'exact pinned benign byte size')
    expected=''.join(f'{g.sha(files[n])}  {n}\n' for n in ('benign_prework','build-proof.json')).encode()
    need(files['SHA256SUMS']==expected,'canonical exact benign checksum file')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        need(len(z.infolist())==3 and set(z.namelist())==set(files),'exact flat benign provider ZIP inventory')
        for i in z.infolist():
            need(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1 and 0<i.file_size<=16*g.MIB and i.file_size==len(files[i.filename]) and z.read(i)==files[i.filename],'exact safe bounded provider member bytes')
    return validate_build(files['build-proof.json'],x)


class BenignPrework:
    prework_protocol=h.PREWORK_PROTOCOL
    def __init__(self,x,approval_sha,launcher_sha,paths):
        self.x=x;self.approval_sha=approval_sha;self.launcher_sha=launcher_sha;self.paths=paths;self.binary=BINARY;self.binary_sha=x['binary']['sha256'];self.binary_size=x['binary']['size'];self.argv=list(ARGV);self.allocator='default';self.artifact_roots=(paths.proof,paths.input);self.scope=SCOPE
    def verify_runtime_approval(self):
        need(approval_schema(g.read_regular(self.paths.approval,g.MIB,self.approval_sha),self.approval_sha,self.launcher_sha)==self.x and normal.ci_context()==self.x['ci'] and source_pins(self.launcher_sha) is True,'exact approved separate benign prework scope')
        return True
    def verify_ordinary_ci(self):
        need(self.binary==BINARY and self.argv==ARGV and self.scope==SCOPE and self.x['ordinary_ci_exemption']=='benign-prework-only-not-product' and self.verify_runtime_approval() is True,'explicit benign-only exemption never product')
        return True
    def verify_provenance(self):
        need(self.verify_runtime_approval() is True and self.paths.input.resolve(strict=True)==self.paths.input and {p.name for p in self.paths.input.iterdir()}=={'benign_prework','build-proof.json','SHA256SUMS','artifact.zip'},'exact standalone benign artifact input inventory')
        need(validate_artifact_zip(self.paths.input,self.x) is True,'exact approved provider ZIP and build proof')
        b=self.x['binary'];need(BINARY.resolve(strict=True)==BINARY and not BINARY.is_symlink(),'exact fixed benign executable')
        fd=os.open(BINARY,os.O_RDONLY|os.O_CLOEXEC|os.O_NOFOLLOW)
        try:
            digest,st=g.hash_fd(fd,16*g.MIB)
            need((digest,st.st_size,st.st_dev,st.st_ino)==(b['sha256'],b['size'],b['dev'],b['ino']) and stat.S_ISREG(st.st_mode) and st.st_mode&0o111 and not st.st_mode&(stat.S_ISUID|stat.S_ISGID),'exact approved benign ELF and inode')
            need(g.elf_interp(fd).rstrip(b'\0').decode('ascii')==b['elf_interp'] and os.confstr('CS_GNU_LIBC_VERSION')=='glibc 2.41','exact approved benign loader')
            g.allocator_env(os.environ,self.allocator,'glibc 2.41');ds.supervisor()
        finally:os.close(fd)
        return True
    @staticmethod
    def verify_receipts(stdout,stderr):
        need(stdout==h.PREWORK_READY+DONE and stderr==b'','exact harmless marker plus post-grant completion')
        return {'verified':True,'probe_only':True,'marker_sha256':g.sha(h.PREWORK_READY),'stdout_sha256':g.sha(stdout),'exact_benign_body':True,'product_native_executed':False,'product_ci_pass':False,'performance_claim':False}

def read_capture(path,limit):
    fd=os.open(path,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW)
    with os.fdopen(fd,'rb') as f:
        a=os.fstat(f.fileno());need(stat.S_ISREG(a.st_mode) and 0<=a.st_size<=limit,'bounded capture regular')
        raw=f.read(limit+1);b=os.fstat(f.fileno());need(len(raw)==a.st_size and all(getattr(a,k)==getattr(b,k) for k in ('st_size','st_dev','st_ino','st_mtime_ns','st_ctime_ns')),'stable exact capture')
        return raw

def validate_completion(returned,terminal,marker,stdout,stderr,status,x,elapsed):
    d=h.validate_completion(returned,terminal,marker,stdout,stderr,status,elapsed)
    b=x['binary'];need(d['scope']==SCOPE and d['positive_exec']['actual_exe']==[b['dev'],b['ino']] and d['result']==BenignPrework.verify_receipts(stdout,stderr),'same actual approved benign inode and exact harmless receipt')
    return {'kind':'benign-prework-kernel-exit-verification-v1','final_event':'PREWORK_PROBE_PASS','scope':SCOPE,'terminal_sha256':g.sha(terminal),'completion_candidate_sha256':g.sha(marker),'prework_evidence_sha256':g.sha(g.canon(d['positive_prework'])),'ptrace_revision':d['ptrace_revision'],'kernel_exit_stop_observed':True,'ptrace_evidence_sha256':g.sha(g.canon([d[k] for k in ('ptrace_attach','ptrace_exit_stop','ptrace_continue','ptrace_actions')])),'build_proof_sha256':x['build_proof_sha256'],'positive_prework':True,'product_native_executed':False,'product_ci_pass':False,'performance_claim':False}

def main():
    p=argparse.ArgumentParser(description='One explicitly approved harmless prework qualification')
    p.add_argument('--workspace',required=True);p.add_argument('--approval-sha256',required=True);a=p.parse_args();paths=Paths.from_arg(a.workspace)
    launcher_sha=g.sha(g.read_regular(pathlib.Path(__file__),g.MIB));source_pins(launcher_sha)
    need(paths.proof.resolve(strict=True)==paths.proof and {n.name for n in paths.proof.iterdir()}=={'approval.json'} and not paths.output.exists() and not paths.output.is_symlink() and not paths.lock.exists() and not paths.lock.is_symlink(),'fresh exact single benign prework attempt')
    x=approval_schema(g.read_regular(paths.approval,g.MIB,a.approval_sha256),a.approval_sha256,launcher_sha);need(normal.ci_context()==x['ci'],'exact current independently approved CI context')
    spec=BenignPrework(x,a.approval_sha256,launcher_sha,paths);need(spec.verify_runtime_approval() is True,'actual independent root approval and strict v3+prework controls')
    attempt=g.canon({'kind':'benign-prework-attempt-once-v1','approval_sha256':a.approval_sha256,'prework_guard_sha256':PREWORK_SHA,'launcher_sha256':launcher_sha})+b'\n';g.write_new(paths.attempt,attempt);need(g.read_regular(paths.attempt,4096)==attempt,'actual consumed once marker')
    t=time.monotonic()
    try:
        ret=h.run_prework_arm(paths.workspace,paths.output,spec,paths.lock);raw=g.read_regular(paths.output/'terminal.json',g.MIB);marker=g.read_regular(paths.output/'completion.json',4096)
        caps=[read_capture(paths.output/n,g.OUTPUT_MAX) for n in ('native.stdout','native.stderr','gate-status.partial')]
        result=validate_completion(ret,raw,marker,*caps,x,time.monotonic()-t)
        scope_raw=g.read_regular(paths.output/'default-scope.json',g.MIB);dso.verify_scope(scope_raw,g.unique_json(raw));result['default_scope_sha256']=g.sha(scope_raw)
        result.update({'approval_sha256':a.approval_sha256,'prework_guard_sha256':PREWORK_SHA,'launcher_sha256':launcher_sha,'attempt_sha256':g.sha(attempt),'ci':x['ci']})
        vr=g.canon(result)+b'\n';g.write_new(paths.output/'probe-verification.json',vr);need(g.read_regular(paths.output/'probe-verification.json',g.MIB)==vr and time.monotonic()-t<g.DEADLINE,'bounded exact prework verification readback')
        print(vr.decode(),end='',flush=True)
    except BaseException as exc:
        hold={'kind':'benign-prework-kernel-exit-verification-v1','final_event':'PREWORK_PROBE_HOLD','scope':SCOPE,'failure':repr(exc),'ci':x['ci'],'approval_sha256':a.approval_sha256,'product_native_executed':False,'product_ci_pass':False,'performance_claim':False}
        try:g.write_new(paths.proof/'hold.json',g.canon(hold)+b'\n')
        except BaseException:pass
        print(g.canon(hold).decode(),flush=True);raise SystemExit(1)

if __name__=='__main__':main()
