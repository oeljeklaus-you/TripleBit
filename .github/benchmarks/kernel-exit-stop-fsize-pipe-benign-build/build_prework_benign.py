"""Build-only fixed harmless prework probe. No product/native execution.
Run only in an independently reviewed CI build job; never in the timing job.
"""
from __future__ import annotations
import argparse, hashlib, json, os, pathlib, re, stat, struct, subprocess
import verify_build as independent
SOURCE_SHA='4738a8ddd52e6ddc57ae3f8ddeaf328426671bd452f721b98da46e2816f7a0e6'
PROTOCOL='b1-main-entry-grant-eof-v1'
FLAGS=['-O2','-std=c++20','-Wall','-Wextra','-Werror','-fno-lto']
BRANCH='refs/heads/validation/kernel-exit-stop-fsize-pipe-benign-build-only-20270101-v2'
def need(x,m):
    if not x:raise ValueError(m)
def sha(b):return hashlib.sha256(b).hexdigest()
def read(path,limit):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as f:
        a=os.fstat(f.fileno());need(stat.S_ISREG(a.st_mode) and 0<a.st_size<=limit,'bounded regular bytes')
        b=f.read(limit+1);z=os.fstat(f.fileno());need(len(b)==a.st_size and all(getattr(a,k)==getattr(z,k) for k in ('st_size','st_dev','st_ino','st_mtime_ns','st_ctime_ns')),'stable file')
        return b
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler-sha256',required=True);x=ap.parse_args()
    ci={k:os.environ.get(v) for k,v in [('run_id','GITHUB_RUN_ID'),('run_attempt','GITHUB_RUN_ATTEMPT'),('head_sha','GITHUB_SHA'),('job','GITHUB_JOB')]}
    need(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('GITHUB_REF')==BRANCH and ci['run_attempt']=='1' and ci['job']=='benign-build-only' and type(ci['run_id']) is str and re.fullmatch(r'[1-9][0-9]{0,19}',ci['run_id']) and type(ci['head_sha']) is str and re.fullmatch(r'[0-9a-f]{40}',ci['head_sha']),'fresh branch-only benign build scope')
    need(ci==independent.ci_identity() and independent.source_scope(ci),'exact repository, first-created event and source closure before compiler/version')
    source=pathlib.Path(__file__).resolve(strict=True).with_name('benign_prework.cpp')
    raw=read(source,65536);need(sha(raw)==SOURCE_SHA,'exact approved source')
    compiler=pathlib.Path('/usr/bin/g++').resolve(strict=True);comp=read(compiler,32*1024**2)
    need(x.compiler_sha256==independent.COMPILER_SHA and sha(comp)==x.compiler_sha256 and os.access(compiler,os.X_OK),'exact reviewed fixed compiler')
    vr=subprocess.run([str(compiler),'--version'],check=True,timeout=10,capture_output=True)
    version=vr.stdout.decode('utf-8').splitlines()[0];need(not vr.stderr and version==independent.COMPILER_VERSION,'exact bounded compiler version')
    temp=pathlib.Path(os.environ['RUNNER_TEMP']).resolve(strict=True);out=temp/'fsize-pipe-benign-build';need(not out.exists() and not out.is_symlink(),'fresh build-only output');out.mkdir(mode=0o700)
    binary=out/'benign_prework'
    # Only compiler; generated helper is never executed here.
    subprocess.run([str(compiler),*FLAGS,str(source),'-o',str(binary)],cwd=out,check=True,timeout=60)
    need(sha(read(source,65536))==SOURCE_SHA and sha(read(compiler,32*1024**2))==x.compiler_sha256,'unchanged source/compiler after build')
    b=read(binary,16*1024**2);st=binary.stat()
    need(b[:6]==b'\x7fELF\x02\x01' and len(b)>=64 and struct.unpack_from('<H',b,18)[0]==62 and st.st_mode&0o111 and not st.st_mode&(stat.S_ISUID|stat.S_ISGID),'exact harmless x86-64 ELF')
    proof={'kind':'fsize-pipe-benign-build-only-v1','source_sha256':SOURCE_SHA,'source_bytes':len(raw),'protocol':PROTOCOL,'expected_stdout_bytes':774481,'expected_stdout_sha256':'2e1a592b7b974951904892cf9c2ba0e522b9ac202d673041b89bb92b25533f97','flags':FLAGS,'compiler':{'sha256':x.compiler_sha256,'version':version},'binary':{'sha256':sha(b),'size':len(b)},'ci':ci,'native_executed':False,'benchmark_executed':False,'product_native_executed':False,'data_acquired':False,'runtime_authority':False,'performance_claim':False}
    raw_proof=(json.dumps(proof,sort_keys=True,indent=2)+'\n').encode();(out/'build-proof.json').write_bytes(raw_proof)
    (out/'SHA256SUMS').write_text(f'{sha(b)}  benign_prework\n{sha(raw_proof)}  build-proof.json\n')
    need({p.name for p in out.iterdir()}=={'benign_prework','build-proof.json','SHA256SUMS'},'exact build-only artifact member inventory')
    independent.verify(out,ci)
    print(json.dumps(proof,sort_keys=True),flush=True)
if __name__=='__main__':main()
