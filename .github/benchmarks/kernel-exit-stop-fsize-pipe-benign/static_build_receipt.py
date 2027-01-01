"""Independent exact static-only gate. Never executes generated ELF."""
from __future__ import annotations
import os,pathlib,stat,hashlib,json,re,struct,sys,subprocess
SOURCE_SHA='4738a8ddd52e6ddc57ae3f8ddeaf328426671bd452f721b98da46e2816f7a0e6'
SOURCE_BYTES=1680
COMPILER_SHA='fd8730a05275b1f8a149b7df3e38ef67cf7a21ec817a706206955cd2929b900b'
COMPILER_VERSION='x86_64-linux-gnu-g++-15 (Ubuntu 15.2.0-16ubuntu1) 15.2.0'
BRANCH='refs/heads/validation/kernel-exit-stop-fsize-pipe-benign-build-only-20270101-v2'
FLAGS=['-O2','-std=c++20','-Wall','-Wextra','-Werror','-fno-lto']
PROTOCOL='b1-main-entry-grant-eof-v1'
EXPECTED_BYTES=774481
EXPECTED_SHA='2e1a592b7b974951904892cf9c2ba0e522b9ac202d673041b89bb92b25533f97'
BASE='c488ccf8c06819e51d739878225f368909c0ad56'
BASE_TREE='109d22dd74be764bb604a05f738b98ec49ecacb1'
BASE_CI_SHA='8a5e2cf9550dc39caa5bdaa1e2d15cd6ce17590b037d3d8c17399ccefba824f4'
BASE_CI_BYTES=43905
REPOSITORY='oeljeklaus-you/TripleBit'
FOLDER='.github/benchmarks/kernel-exit-stop-fsize-pipe-benign-build'
WORKFLOW='.github/workflows/kernel-exit-stop-fsize-pipe-benign-build-only.yml'
ALLOWED=sorted(['M\t.github/workflows/ci.yml','A\t'+WORKFLOW,*['A\t'+FOLDER+'/'+n for n in ('benign_prework.cpp','build_prework_benign.py','verify_build.py')]])
MEMBER=16*1024**2
def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def strict(raw):
    def pairs(rows):
        d={}
        for k,v in rows:
            need(k not in d,'duplicate JSON key');d[k]=v
        return d
    def bad(x):raise ValueError('nonfinite JSON')
    return json.loads(raw,object_pairs_hook=pairs,parse_constant=bad)
def read(path,limit):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as f:
        a=os.fstat(f.fileno());need(stat.S_ISREG(a.st_mode) and 0<a.st_size<=limit,'bounded regular file')
        raw=f.read(limit+1);z=os.fstat(f.fileno())
        need(len(raw)==a.st_size and all(getattr(a,k)==getattr(z,k) for k in ('st_size','st_dev','st_ino','st_mtime_ns','st_ctime_ns')),'stable raw file')
        return raw
def first_event(raw,head):
    need(type(head) is str and re.fullmatch('[0-9a-f]{40}',head) is not None and head!='0'*40,'exact nonzero head')
    v=strict(raw)
    need(type(v) is dict and v.get('created') is True and v.get('deleted') is False and v.get('forced') is False and v.get('before')=='0'*40 and v.get('after')==head and v.get('ref')==BRANCH and type(v.get('repository')) is dict and v['repository'].get('full_name')==REPOSITORY,'exact repository and first-created push only')
    return True
def ci_identity():
    ci={k:os.environ.get(v) for k,v in [('run_id','GITHUB_RUN_ID'),('run_attempt','GITHUB_RUN_ATTEMPT'),('head_sha','GITHUB_SHA'),('job','GITHUB_JOB')]}
    need(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('GITHUB_REPOSITORY')==REPOSITORY and os.environ.get('GITHUB_REF')==BRANCH and ci['job']=='benign-build-only' and ci['run_attempt']=='1' and type(ci['run_id']) is str and re.fullmatch('[1-9][0-9]{0,19}',ci['run_id']) is not None,'exact reviewed CI identity')
    first_event(read(pathlib.Path(os.environ['GITHUB_EVENT_PATH']),2*1024**2),ci['head_sha'])
    return ci
def scope_model(head,parents,parent_tree,status,changes,diffcheck,base_ci,actual_ci):
    need(type(head) is str and re.fullmatch('[0-9a-f]{40}',head) is not None and head!='0'*40,'exact candidate head')
    need(type(parents) is bytes and parents==(head+' '+BASE+'\n').encode(),'exact sole reviewed parent; no merge')
    need(parent_tree==(BASE_TREE+'\n').encode() and status==b'' and diffcheck==b'','exact parent tree and clean worktree/diff')
    need(type(changes) is bytes and sorted(changes.decode('ascii','strict').splitlines())==ALLOWED,'exact complete status and path closure')
    need(type(base_ci) is bytes and len(base_ci)==BASE_CI_BYTES and sha(base_ci)==BASE_CI_SHA,'exact old CI bytes')
    old=b'on:\n  push:\n  pull_request:\n'
    new=b'on:\n  push:\n    branches-ignore:\n      - '+BRANCH.removeprefix('refs/heads/').encode()+b'\n  pull_request:\n'
    need(base_ci.count(old)==1 and type(actual_ci) is bytes and actual_ci==base_ci.replace(old,new,1) and actual_ci.count(new)==1 and actual_ci.replace(new,old,1)==base_ci,'exact sole branch exclusion and inverse')
    return True
def source_scope(ci):
    need(ci==ci_identity(),'independent actual first-created CI identity before compilation')
    repo=pathlib.Path(__file__).resolve(strict=True).parents[3]
    def git(*args):
        return subprocess.check_output(['/usr/bin/git',*args],cwd=repo,timeout=10)
    need(git('rev-parse','HEAD')==(ci['head_sha']+'\n').encode(),'exact actual HEAD')
    base_ci=git('show',BASE+':.github/workflows/ci.yml')
    actual_ci=read(repo/'.github/workflows/ci.yml',65536)
    scope_model(ci['head_sha'],git('rev-list','--parents','-n','1','HEAD'),git('rev-parse',BASE+'^{tree}'),git('status','--porcelain','--untracked-files=all'),git('diff','--name-status','--no-renames','HEAD^','HEAD'),git('diff','--check','HEAD^','HEAD'),base_ci,actual_ci)
    raw=read(repo/FOLDER/'benign_prework.cpp',65536);need(len(raw)==SOURCE_BYTES and sha(raw)==SOURCE_SHA,'exact helper source bytes before compile')
    return True
def elf(raw,mode):
    need(type(raw) is bytes and 64<=len(raw)<=MEMBER and raw[:6]==b'\x7fELF\x02\x01' and raw[6]==1 and type(mode) is int and mode&0o111 and not mode&(stat.S_ISUID|stat.S_ISGID),'exact bounded ordinary x86-64 executable')
    et,em,vers,entry,phoff,shoff,flags,ehsize,phsize,phnum,shsize,shnum,shstr=struct.unpack_from('<HHIQQQIHHHHHH',raw,16)
    need(et==3 and em==62 and vers==1 and ehsize==64 and phsize==56 and 0<phnum<=64 and phoff>=64 and phoff+phsize*phnum<=len(raw),'exact ELF64 x86-64 PIE header')
    interp=[];stack=[];dynamic=[]
    for i in range(phnum):
        kind,fl,off,vaddr,paddr,filesz,memsz,align=struct.unpack_from('<IIQQQQQQ',raw,phoff+56*i)
        need(off<=len(raw) and filesz<=len(raw)-off,'bounded ELF segment')
        if kind==3:interp.append(raw[off:off+filesz])
        elif kind==0x6474e551:stack.append(fl)
        elif kind==2:dynamic.append(raw[off:off+filesz])
    need(interp==[b'/lib64/ld-linux-x86-64.so.2\0'] and len(stack)==1 and stack[0]&1==0 and len(dynamic)==1 and len(dynamic[0])>0,'expected loader, non-executable stack and dynamic table')
    table=dynamic[0]
    need(len(table)>0 and len(table)%16==0,'bounded ELF dynamic entries')
    tags=[struct.unpack_from('<qQ',table,k)[0] for k in range(0,len(table),16)]
    need(0 in tags and 15 not in tags and 29 not in tags,'no RPATH/RUNPATH')
    return {'size':len(raw),'sha256':sha(raw)}
def raw_verify(files,mode,ci):
    need(type(files) is dict and set(files)=={'benign_prework','build-proof.json','SHA256SUMS'} and all(type(v) is bytes for v in files.values()),'closed three raw members')
    need(type(ci) is dict and set(ci)=={'run_id','run_attempt','head_sha','job'} and type(ci['head_sha']) is str and re.fullmatch('[0-9a-f]{40}',ci['head_sha']) is not None and ci['head_sha']!='0'*40 and ci['job']=='benign-build-only' and ci['run_attempt']=='1' and type(ci['run_id']) is str and re.fullmatch('[1-9][0-9]{0,19}',ci['run_id']) is not None,'exact typed CI proof')
    binary=elf(files['benign_prework'],mode)
    expected={'kind':'fsize-pipe-benign-build-only-v1','source_sha256':SOURCE_SHA,'source_bytes':SOURCE_BYTES,'protocol':PROTOCOL,'expected_stdout_bytes':EXPECTED_BYTES,'expected_stdout_sha256':EXPECTED_SHA,'flags':FLAGS,'compiler':{'sha256':COMPILER_SHA,'version':COMPILER_VERSION},'binary':binary,'ci':ci,'native_executed':False,'benchmark_executed':False,'product_native_executed':False,'data_acquired':False,'runtime_authority':False,'performance_claim':False}
    proof=(json.dumps(expected,sort_keys=True,indent=2)+'\n').encode()
    need(files['build-proof.json']==proof,'exact independently derived build proof; new actual binary SHA, no old ELF pin')
    want=f"{sha(files['benign_prework'])}  benign_prework\n{sha(proof)}  build-proof.json\n".encode()
    need(files['SHA256SUMS']==want,'closed exact raw checksums')
    return expected
def verify(out,ci):
    need(ci==ci_identity() and source_scope(ci),'exact independently observed CI identity and scope')
    need(type(out) is pathlib.PosixPath and out==pathlib.Path(os.environ['RUNNER_TEMP']).resolve(strict=True)/'fsize-pipe-benign-build' and out.is_dir() and not out.is_symlink() and {p.name for p in out.iterdir()}=={'benign_prework','build-proof.json','SHA256SUMS'},'exact isolated static output root')
    src=pathlib.Path(__file__).resolve(strict=True).with_name('benign_prework.cpp')
    need(len(read(src,65536))==SOURCE_BYTES and sha(read(src,65536))==SOURCE_SHA,'exact independent source recheck')
    compiler=pathlib.Path('/usr/bin/g++').resolve(strict=True);need(sha(read(compiler,32*1024**2))==COMPILER_SHA,'exact independent compiler identity')
    files={n:read(out/n,MEMBER if n=='benign_prework' else 65536) for n in ('benign_prework','build-proof.json','SHA256SUMS')}
    return raw_verify(files,(out/'benign_prework').lstat().st_mode,ci)
if __name__=='__main__':
    need(len(sys.argv)==2 and sys.argv[1] in ('--verify-only','--scope-only'),'static verification only; no executable invocation')
    if sys.argv[1]=='--scope-only':need(source_scope(ci_identity()),'precompile exact scope')
    else:print(json.dumps(verify(pathlib.Path(os.environ['RUNNER_TEMP']).resolve(strict=True)/'fsize-pipe-benign-build',ci_identity()),sort_keys=True))
