"""Exact isolated focused APDR native correctness only, no timing or performance hooks."""
import argparse, hashlib, io, json, os, pathlib, re, shlex, shutil, subprocess, tarfile, tempfile
P=pathlib.Path
BASE='c488ccf8c06819e51d739878225f368909c0ad56'
TREE='109d22dd74be764bb604a05f738b98ec49ecacb1'
BRANCH='validation/apdr-focused-20261230'
SRC='src/storage/apdr_test.hpp';HELPER='tests/private_apdr/oracle.cpp'
OLD={'src/storage/scan.cpp': '57f1d8f80a81c98c6dbd8db47a265d57da942c16', 'src/storage/storage.cpp': '53b7a5ec5a3d52245b5b4560a3bad394d9118c8d'}
NEW={'src/storage/scan.cpp': 'b7f29e214f62fec6a8d906d5e47ba45952160f1a', 'src/storage/storage.cpp': 'f087fa0c1fa2f070b30c3e709c9ba886864c1fef', 'src/storage/apdr_test.hpp': 'cc6c80a369d77083cd4e4a0dcbd0d17257ee8b58'}
MACRO='-DTRIPLEBIT_PRIVATE_ALREADY_PAID_DEGREE_REJECT=1'
HOOK='-DTRIPLEBIT_APDR_WORK_COUNTERS=1'
OPTIONAL=['-DTRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY=1','-DTRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA=1','-DTRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION=1']
CHANGES=set(NEW)|{HELPER,'tests/private_apdr/qualify.py','tests/private_apdr/inputs.json','.github/workflows/apdr-focused-linux.yml','.github/workflows/ci.yml'}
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
    macros=[HOOK]+([MACRO] if mode.endswith('on') else [])+(OPTIONAL if mode.startswith('max-') else [])
    flags=(' '.join(macros)+(' -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer' if san else '')).strip()
    kind='Debug' if san else 'Release'
    run(['cmake','-S',src,'-B',build,'-G','Unix Makefiles',f'-DCMAKE_BUILD_TYPE:STRING={kind}','-DBUILD_TESTING:BOOL=OFF','-DTRIPLEBIT_INSTALL_MEMORY_EXPLORER:BOOL=OFF','-DCMAKE_EXPORT_COMPILE_COMMANDS:BOOL=ON',f'-DCMAKE_CXX_COMPILER:FILEPATH={compiler}',f'-DCMAKE_CXX_FLAGS:STRING={flags}','-DCMAKE_CXX_COMPILER_LAUNCHER:STRING=','-DCMAKE_EXE_LINKER_FLAGS:STRING='],src)
    cache=read(build/'CMakeCache.txt').decode().splitlines()
    need(f'CMAKE_CXX_FLAGS:STRING={flags}' in cache and f'CMAKE_BUILD_TYPE:STRING={kind}' in cache and 'BUILD_TESTING:BOOL=OFF' in cache,'exact uniform feature and sanitizer flags')
    db=json.loads(read(build/'compile_commands.json'));shown={}
    for e in db:
        f=P(e['file']).resolve(strict=True).relative_to(src).as_posix()
        tokens=e.get('arguments') or shlex.split(e['command'])
        need([x for x in tokens if 'TRIPLEBIT_PRIVATE_' in x or 'TRIPLEBIT_APDR_WORK_COUNTERS' in x]==macros,'exact consistent header ABI feature macros, every TU')
        need(f not in shown,'one compile command per translation unit')
        for flag in ('-fsanitize=address,undefined','-fno-omit-frame-pointer'):
            need((flag in tokens)==san,'uniform exact sanitizer policy')
        shown[f]=True
    expected_tus={p for p in NEW if p.endswith('.cpp')}|{HELPER,'tests/frozen_dictionary.cpp'}
    need(expected_tus<=set(shown),f'actual all changed core/test translation units: missing={sorted(expected_tus-set(shown))}')
    need(blob(read(src/SRC))==NEW[SRC],'exact pinned header in source export (not a standalone translation unit)')
    targets=['apdr_oracle']+(['apdr_frozen_regression'] if mode.startswith('max-') else [])
    run(['cmake','--build',build,'--parallel','2','--target',*targets],build,timeout=900)
    env=dict(os.environ)
    if san:env.update(ASAN_OPTIONS='detect_leaks=1:halt_on_error=1:abort_on_error=1',UBSAN_OPTIONS='halt_on_error=1:print_stacktrace=1')
    out,err=run([build/'apdr_oracle'],build,timeout=240,env=env)
    need(not err,'empty native/sanitizer stderr')
    lines=out.decode('ascii').splitlines()
    need(lines[-2:]==['APDR_EXTRA PASS compressed reuse variable missing cancellation singleton pin','APDR_ORACLE PASS 26 exact groups'],'complete native oracle')
    need('APDR_RANGE_CONTROLS PASS 22 exact groups' in lines,'exact original control inventory')
    layout=re.fullmatch(r'APDR_LAYOUT ([1-9][0-9]*) ([1-9][0-9]*)',lines[0])
    need(layout is not None,'actual ABI layout receipt')
    expected=['hub-so']*4+['hub-os']*4+['hub-so','tiny-hit','tiny-miss','tiny-single','tiny-full']
    for direction in ('SO','OS'):
        expected+=['two-late','two-early']*2+['one','one','empty','wide-single','wide-full']
    expected+=['wah-negative-candidate','wah-positive','reuse-negative','reuse-positive','variable-predicate']+['missing-posting']*3
    counts=[]
    for line in lines[1:-2]:
        if line.startswith('APDR_COUNTS '):
            tok=line.split()
            need(len(tok)==14 and all(re.fullmatch(r'0|[1-9][0-9]{0,12}',x) for x in tok[2:]),'canonical counter receipt')
            counts.append([tok[1],*map(int,tok[2:])])
    need([x[0] for x in counts]==expected,'all 39 ordered exact counted cases')
    # The fixture asserts exact bag, orientation, plan, degree accesses and
    # admission for every individual case. Keep raw counters for pair proof.
    for x in counts:
        need(x[9]==1,'one cursor reset per counted case')
    if mode.startswith('max-'):
        frozen,stderr=run([build/'apdr_frozen_regression'],build,timeout=300,env=env)
        need(frozen==b'PASS frozen dictionary threshold, exact retained generations, novel fallback, blank, endpoint delta, block pair and durable roundtrip\n' and not stderr,'max combo existing B1/P1/Frozen regression')
        print('APDR_MAX_FROZEN_REGRESSION '+frozen.decode().strip(),flush=True)
    receipt={'sizeof_block':int(layout[1]),'alignof_block':int(layout[2]),'counts':counts,'exact_groups':26,'range_controls':22}
    print(f'APDR_{"SANITIZER_" if san else "PRODUCT_"}{mode.upper()} '+json.dumps(receipt,sort_keys=True,separators=(',',':')),flush=True)
    print(lines[-1],flush=True)
    return receipt
def main():
    p=argparse.ArgumentParser();p.add_argument('--manifest-sha256',required=True);p.add_argument('--task',choices=('focused-pair','sanitizer-pair','max-combo'),required=True);a=p.parse_args()
    root=P.cwd().resolve();head=git(root,'rev-parse','HEAD').decode().strip()
    need(os.environ.get('GITHUB_REF')=='refs/heads/'+BRANCH and os.environ.get('GITHUB_SHA')==head and os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('RUNNER_OS')=='Linux','exact isolated first-attempt branch')
    need(git(root,'rev-list','--parents','-n1',head).decode().split()==[head,BASE] and git(root,'rev-parse',BASE+'^{tree}').decode().strip()==TREE,'exact sole parent')
    old=tree(root,BASE);new=tree(root,head);change={n for n in old.keys()|new.keys() if old.get(n)!=new.get(n)}
    need(change==CHANGES and all(old[n][1]==h for n,h in OLD.items()) and all(new[n][1]==h for n,h in NEW.items()),'only exact product and focused validation changes')
    ci=git(root,'show',BASE+':.github/workflows/ci.yml')
    need(read(root/'.github/workflows/ci.yml')==ci.replace(b'  push:\n',f'  push:\n    branches-ignore: [{BRANCH}]\n'.encode(),1),'only ordinary branch exclusion')
    need(not git(root,'status','--porcelain','--untracked-files=all'),'exact clean checkout')
    manifest=read(root/'tests/private_apdr/inputs.json');need(sha(manifest)==a.manifest_sha256,'exact input manifest')
    m=json.loads(manifest);need(set(m['files'])==set(NEW)|{HELPER,'tests/private_apdr/qualify.py'} and m['native_cases']==26 and m['range_controls']==22,'exact focused inputs')
    for n,h in m['files'].items():need(sha(read(root/n))==h and blob(read(root/n))==new[n][1],'fully pinned input bytes')
    compiler=P(shutil.which('c++') or '').resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix='apdr-focused-',dir=P(os.environ['RUNNER_TEMP'])) as td:
        work=P(td).resolve();src=work/'source';src.mkdir();export(root,src,head,new)
        original=read(src/'CMakeLists.txt')
        fragment=f'\nadd_executable(apdr_oracle {HELPER})\ntarget_include_directories(apdr_oracle PRIVATE "${{CMAKE_CURRENT_SOURCE_DIR}}/src")\ntarget_link_libraries(apdr_oracle PRIVATE triplebit_core OpenSSL::Crypto)\n'.encode()
        fragment+=b'\nadd_executable(apdr_frozen_regression tests/frozen_dictionary.cpp)\ntarget_include_directories(apdr_frozen_regression PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")\ntarget_link_libraries(apdr_frozen_regression PRIVATE triplebit_core OpenSSL::Crypto)\n'
        (src/'CMakeLists.txt').write_bytes(original+fragment)
        receipts={}
        modes=('max-off','max-on') if a.task=='max-combo' else ('off','on')
        for mode in modes:
            receipts[mode]=mode_build(src,work/mode,mode,compiler,a.task=='sanitizer-pair')
        off,on=(receipts[mode] for mode in modes)
        need((off['sizeof_block'],off['alignof_block'])==(on['sizeof_block'],on['alignof_block']),'exact unchanged block ABI')
        negatives={'tiny-miss','empty','wah-negative-candidate','reuse-negative'}
        for before,after in zip(off['counts'],on['counts'],strict=True):
            need(before[:5]==after[:5] and before[9]==after[9] and before[12]==after[12],'exact same two degree accesses, intersection, opens, and rows')
            if before[0] in negatives:
                need(before[5:7]==[0,1] and after[5:9]==[1,0,0,0] and after[10:12]==[0,0],'exact one range removed, physical zero')
            else:
                need(before==after,'every non-admitted control physically unchanged')
        print('APDR_PAIRED_CONTROL PASS exact bag/degree/header/chunk/byte/row and ABI receipts',flush=True)
        need(read(src/'CMakeLists.txt')==original+fragment,'fixed ephemeral CMake fragment')
        for n,(_,oid) in new.items():
            need(blob(original if n=='CMakeLists.txt' else read(src/n))==oid,'source unchanged during focused builds')
    print('APDR_NATIVE_CORRECTNESS_ONLY timing_executed=false',flush=True)
if __name__=='__main__':main()
