"""Exact isolated focused BFC native correctness only, no timing or performance hooks."""
import argparse, hashlib, io, json, os, pathlib, shlex, shutil, subprocess, tarfile, tempfile
P=pathlib.Path
BASE='0e58d233a9469933db5e0aff179f9ef7f19d9efb'
TREE='47d22c65cc9ac9dabc5cc8e8cc2f2e115667732d'
BRANCH='validation/bfc-focused-linux-20261230'
SRC='src/query/algebra.cpp';HELPER='tests/private_bfc/oracle.cpp'
OLD='75e0698d0219202fc8224f30b7c150a4bb46d258';NEW='0b2dd74ead2a53d43dec62f3633dd375fa025deb'
MACRO='-DTRIPLEBIT_PRIVATE_BRIDGE_FACTORIZED_COUNT=1'
CHANGES={SRC,HELPER,'tests/private_bfc/qualify.py','tests/private_bfc/inputs.json','.github/workflows/bfc-focused-linux.yml','.github/workflows/ci.yml'}
MIB=1048576
def need(x,why):
    if not x:raise RuntimeError(why)
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def read(p,n=32*MIB):
    need(p.is_file() and not p.is_symlink() and p.stat().st_size<=n,'bounded regular file')
    b=p.read_bytes();need(len(b)==p.stat().st_size,'stable file length');return b
def run(args,cwd,timeout=120,env=None):
    r=subprocess.run(list(map(str,args)),cwd=cwd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=False,timeout=timeout,env=env)
    need(r.returncode==0 and len(r.stdout)+len(r.stderr)<=32*MIB,f'command failed {args[:3]} {r.stderr[-8192:]!r}')
    return r.stdout,r.stderr
def git(root,*a):return run(['git',*a],root)[0]
def tree(root,rev):
    out={}
    for r in git(root,'ls-tree','-rz','--full-tree',rev).split(b'\0'):
        if not r:continue
        meta,raw=r.split(b'\t',1);mode,kind,oid=meta.decode().split();p=raw.decode()
        need(kind=='blob' and mode in ('100644','100755') and p not in out,'exact regular tree leaves')
        out[p]=(mode,oid)
    return out
def export(root,src,rev,leaves):
    seen=set();raw=git(root,'archive','--format=tar',rev)
    with tarfile.open(fileobj=io.BytesIO(raw),mode='r:') as t:
        for e in t:
            if e.isdir():continue
            q=P(e.name);need(e.isfile() and not q.is_absolute() and '..' not in q.parts and e.name in leaves and e.name not in seen and e.size<=32*MIB,'safe exact source archive')
            f=t.extractfile(e);need(f is not None,'regular source file');b=f.read()
            need(len(b)==e.size and blob(b)==leaves[e.name][1],'exact source blob')
            p=src/q;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b);p.chmod(0o755 if leaves[e.name][0]=='100755' else 0o644);seen.add(e.name)
    need(seen==set(leaves),'complete safe source export')
def mode_build(src,build,mode,compiler,san=False):
    flags=(MACRO if mode=='on' else '')+(' -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer' if san else '')
    flags=flags.strip();kind='Debug' if san else 'Release'
    run(['cmake','-S',src,'-B',build,'-G','Unix Makefiles',f'-DCMAKE_BUILD_TYPE:STRING={kind}','-DBUILD_TESTING:BOOL=OFF','-DTRIPLEBIT_INSTALL_MEMORY_EXPLORER:BOOL=OFF','-DCMAKE_EXPORT_COMPILE_COMMANDS:BOOL=ON',f'-DCMAKE_CXX_COMPILER:FILEPATH={compiler}',f'-DCMAKE_CXX_FLAGS:STRING={flags}','-DCMAKE_CXX_COMPILER_LAUNCHER:STRING=','-DCMAKE_EXE_LINKER_FLAGS:STRING='],src)
    cache=read(build/'CMakeCache.txt').decode().splitlines()
    need(f'CMAKE_CXX_FLAGS:STRING={flags}' in cache and f'CMAKE_BUILD_TYPE:STRING={kind}' in cache and 'BUILD_TESTING:BOOL=OFF' in cache,'exact feature and sanitizer flags')
    db=json.loads(read(build/'compile_commands.json'));shown={}
    for e in db:
        f=P(e['file']).resolve(strict=True).relative_to(src).as_posix()
        tokens=e.get('arguments') or shlex.split(e['command'])
        need([x for x in tokens if 'TRIPLEBIT_PRIVATE_BRIDGE_FACTORIZED_COUNT' in x]==([MACRO] if mode=='on' else []),'exact consistent product and helper feature macro')
        shown[f]=True
    need(SRC in shown and HELPER in shown,'actual core and test helper source identities')
    run(['cmake','--build',build,'--parallel','2','--target','bfc_oracle'],build,timeout=900)
    env=dict(os.environ)
    if san:env.update(ASAN_OPTIONS='detect_leaks=1:halt_on_error=1:abort_on_error=1',UBSAN_OPTIONS='halt_on_error=1:print_stacktrace=1')
    out,err=run([build/'bfc_oracle'],build,timeout=240,env=env)
    need(out==b'BFC_ORACLE PASS 108 exact cases\n' and not err,'actual full exact oracle output and no sanitizer stderr')
    print(f'BFC_{"SANITIZER_" if san else "PRODUCT_"}{mode.upper()} {out.decode().strip()}',flush=True)
def main():
    p=argparse.ArgumentParser();p.add_argument('--manifest-sha256',required=True);p.add_argument('--task',choices=('focused-pair','sanitizer-on'),required=True);a=p.parse_args()
    root=P.cwd().resolve();head=git(root,'rev-parse','HEAD').decode().strip()
    need(os.environ.get('GITHUB_REF')=='refs/heads/'+BRANCH and os.environ.get('GITHUB_SHA')==head and os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('RUNNER_OS')=='Linux','exact isolated first-attempt branch')
    need(git(root,'rev-list','--parents','-n1',head).decode().split()==[head,BASE] and git(root,'rev-parse',BASE+'^{tree}').decode().strip()==TREE,'exact sole parent')
    old=tree(root,BASE);new=tree(root,head);change={n for n in old.keys()|new.keys() if old.get(n)!=new.get(n)}
    need(change==CHANGES and old[SRC][1]==OLD and new[SRC][1]==NEW,'only exact product and focused validation changes')
    ci=git(root,'show',BASE+':.github/workflows/ci.yml')
    need(read(root/'.github/workflows/ci.yml')==ci.replace(b'  push:\n',f'  push:\n    branches-ignore: [{BRANCH}]\n'.encode(),1),'only ordinary branch exclusion')
    need(not git(root,'status','--porcelain','--untracked-files=all'),'exact clean checkout')
    manifest=read(root/'tests/private_bfc/inputs.json');need(sha(manifest)==a.manifest_sha256,'exact input manifest')
    m=json.loads(manifest);need(set(m['files'])=={SRC,HELPER,'tests/private_bfc/qualify.py'} and m['native_cases']==108,'exact focused inputs')
    for n,h in m['files'].items():need(sha(read(root/n))==h and blob(read(root/n))==new[n][1],'fully pinned input bytes')
    compiler=P(shutil.which('c++') or '').resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix='bfc-focused-',dir=P(os.environ['RUNNER_TEMP'])) as td:
        work=P(td).resolve();src=work/'source';src.mkdir();export(root,src,head,new)
        original=read(src/'CMakeLists.txt')
        fragment=f'\nadd_executable(bfc_oracle {HELPER})\ntarget_include_directories(bfc_oracle PRIVATE "${{CMAKE_CURRENT_SOURCE_DIR}}/src")\ntarget_link_libraries(bfc_oracle PRIVATE triplebit_core OpenSSL::Crypto)\n'.encode()
        (src/'CMakeLists.txt').write_bytes(original+fragment)
        for mode in (('on',) if a.task=='sanitizer-on' else ('off','on')):
            mode_build(src,work/mode,mode,compiler,a.task=='sanitizer-on')
        need(read(src/'CMakeLists.txt')==original+fragment,'fixed ephemeral CMake fragment')
        for n,(_,oid) in new.items():
            need(blob(original if n=='CMakeLists.txt' else read(src/n))==oid,'source unchanged during focused builds')
    print('BFC_NATIVE_CORRECTNESS_ONLY timing_executed=false',flush=True)
if __name__=='__main__':main()
