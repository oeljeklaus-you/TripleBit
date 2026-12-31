"""Build-only fixed harmless prework probe. No product/native execution.
Run only in an independently reviewed CI build job; never in the timing job.
"""
from __future__ import annotations
import argparse, hashlib, json, os, pathlib, re, stat, struct, subprocess
SOURCE_SHA='21aa98d3521bba7732500a254f6ecf4fe2da7a8621eb6b4e4f82607cb72c516e'
PROTOCOL='b1-main-entry-grant-eof-v1'
SCOPE='stable-maps-fd3-harmless-v1'
FLAGS=['-O2','-std=c++20','-Wall','-Wextra','-Werror','-fno-lto']
BRANCH='refs/heads/validation/stable-maps-benign-compile-fortify-20261231'
def need(x,m):
    if not x:raise ValueError(m)
def sha(b):return hashlib.sha256(b).hexdigest()
def read(path,limit):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as f:
        a=os.fstat(f.fileno());need(stat.S_ISREG(a.st_mode) and 0<a.st_size<=limit,'bounded regular bytes')
        b=f.read(limit+1);z=os.fstat(f.fileno());need(len(b)==a.st_size and all(getattr(a,k)==getattr(z,k) for k in ('st_size','st_dev','st_ino','st_mtime_ns','st_ctime_ns')),'stable file')
        return b
def verify_static(elf,undefined):
    need('GNU_STACK' in elf and re.search(r'(?m)^\s*GNU_STACK\s+.*\sRW\s+0x[0-9a-f]+$',elf) and not re.search(r'\((?:RPATH|RUNPATH)\)',elf),'static NX stack and no runtime search path')
    deps=re.findall(r'\(NEEDED\).*?\[([^\]]+)\]',elf)
    need(len(deps)==len(set(deps)) and {'libstdc++.so.6','libc.so.6'}<=set(deps)<={'libstdc++.so.6','libgcc_s.so.1','libc.so.6'} and '[Requesting program interpreter: /lib64/ld-linux-x86-64.so.2]' in elf,'exact standard runtime libraries and interpreter')
    names=[]
    for line in undefined.splitlines():
        m=re.fullmatch(r'\s+[Uw]\s+([A-Za-z_][A-Za-z0-9_]*)(?:@[A-Za-z0-9_.]+)?\s*',line)
        need(m is not None,'exact static undefined symbol grammar')
        if m.group(1)=='__read_chk':need(re.fullmatch(r'\s+U\s+__read_chk@GLIBC_2\.4\s*',line) is not None,'exact observed fortified bounded read symbol/version')
        names.append(m.group(1))
    required={'open','fcntl','lseek','read','write','nanosleep','_Exit','pthread_mutex_lock','pthread_mutex_unlock'}
    # No broad wildcard: fixed expected C/C++ runtime support names only.
    allowed=required|{'__errno_location','__libc_start_main','__cxa_finalize','__cxa_begin_catch','__cxa_end_catch','__gmon_start__','__gxx_personality_v0','_Unwind_Resume','_ITM_deregisterTMCloneTable','_ITM_registerTMCloneTable','_ZSt20__throw_system_errori','__stack_chk_fail','__read_chk'}
    need(len(names)==len(set(names)) and required<=set(names)<=allowed,'exact stable read-only maps/native runtime symbol scope')
    return sorted(names)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compiler-sha256',required=True);x=ap.parse_args()
    ci={k:os.environ.get(v) for k,v in [('run_id','GITHUB_RUN_ID'),('run_attempt','GITHUB_RUN_ATTEMPT'),('head_sha','GITHUB_SHA'),('job','GITHUB_JOB')]}
    need(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('GITHUB_REF')==BRANCH and ci['run_attempt']=='1' and ci['job']=='benign-build-only' and type(ci['run_id']) is str and re.fullmatch(r'[1-9][0-9]{0,19}',ci['run_id']) and type(ci['head_sha']) is str and re.fullmatch(r'[0-9a-f]{40}',ci['head_sha']),'fresh branch-only benign build scope')
    source=pathlib.Path(__file__).resolve(strict=True).with_name('benign_prework.cpp')
    raw=read(source,65536);need(sha(raw)==SOURCE_SHA,'exact approved source')
    compiler=pathlib.Path('/usr/bin/g++').resolve(strict=True);comp=read(compiler,32*1024**2)
    need(re.fullmatch(r'[0-9a-f]{64}',x.compiler_sha256) and x.compiler_sha256=='fd8730a05275b1f8a149b7df3e38ef67cf7a21ec817a706206955cd2929b900b' and sha(comp)==x.compiler_sha256 and os.access(compiler,os.X_OK),'exact reviewed fixed compiler')
    vr=subprocess.run([str(compiler),'--version'],check=True,timeout=10,capture_output=True)
    version=vr.stdout.decode('utf-8').splitlines()[0];need(not vr.stderr and version=='x86_64-linux-gnu-g++-15 (Ubuntu 15.2.0-16ubuntu1) 15.2.0','bounded actual compiler version')
    temp=pathlib.Path(os.environ['RUNNER_TEMP']).resolve(strict=True);out=temp/'stable-maps-benign-build';need(not out.exists() and not out.is_symlink(),'fresh build-only output');out.mkdir(mode=0o700)
    binary=out/'benign_prework'
    # Only compiler; generated helper is never executed here.
    subprocess.run([str(compiler),*FLAGS,str(source),'-o',str(binary)],cwd=out,check=True,timeout=60)
    need(sha(read(source,65536))==SOURCE_SHA and sha(read(compiler,32*1024**2))==x.compiler_sha256,'unchanged source/compiler after build')
    b=read(binary,16*1024**2);st=binary.stat()
    need(b[:6]==b'\x7fELF\x02\x01' and len(b)>=64 and struct.unpack_from('<H',b,18)[0]==62 and st.st_mode&0o111 and not st.st_mode&(stat.S_ISUID|stat.S_ISGID),'exact harmless x86-64 ELF')
    need(len(b)<=65536 and struct.unpack_from('<H',b,16)[0]==3,'bounded PIE helper')
    proof={'kind':'stable-maps-benign-build-only-v1','scope':SCOPE,'source_sha256':SOURCE_SHA,'protocol':PROTOCOL,'flags':FLAGS,'compiler':{'sha256':x.compiler_sha256,'version':version},'binary':{'sha256':sha(b),'size':len(b)},'ci':ci,'native_executed':False,'benchmark_executed':False,'product_native_executed':False}
    static={}
    for name,argv in [('elf.txt',['/usr/bin/readelf','-W','-h','-l','-d']),('undefined.txt',['/usr/bin/nm','-D','-u'])]:
        tool=pathlib.Path(argv[0]).resolve(strict=True)
        v=subprocess.run([str(tool),'--version'],check=True,timeout=10,capture_output=True)
        need(not v.stderr and 0<len(v.stdout)<=4096,'exact bounded static tool identity')
        q=subprocess.run([str(tool),*argv[1:],str(binary)],check=True,timeout=10,capture_output=True)
        need(not q.stderr and 0<len(q.stdout)<=65536 and q.stdout.isascii(),'bounded static report')
        (out/name).write_bytes(q.stdout)
        static[name]={'sha256':sha(q.stdout),'size':len(q.stdout),'tool_sha256':sha(read(tool,32*1024**2)),'tool_version':v.stdout.decode('ascii').splitlines()[0],'argv':argv[1:]}
    names=verify_static((out/'elf.txt').read_text(),(out/'undefined.txt').read_text())
    proof['static']=static;proof['undefined_symbols']=sorted(names)
    raw_proof=(json.dumps(proof,sort_keys=True,indent=2)+'\n').encode();(out/'build-proof.json').write_bytes(raw_proof)
    (out/'SHA256SUMS').write_text(''.join(f'{sha((out/n).read_bytes())}  {n}\n' for n in ('benign_prework','build-proof.json','elf.txt','undefined.txt')))
    need({p.name for p in out.iterdir()}=={'benign_prework','build-proof.json','SHA256SUMS','elf.txt','undefined.txt'},'exact build-only artifact member inventory')
    print(json.dumps(proof,sort_keys=True),flush=True)
if __name__=='__main__':main()
