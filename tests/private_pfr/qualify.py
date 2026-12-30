"""Exact isolated focused PFR native correctness only, no timing or performance hooks."""
import argparse, hashlib, io, json, os, pathlib, re, shlex, shutil, subprocess, tarfile, tempfile
P=pathlib.Path
BASE='c488ccf8c06819e51d739878225f368909c0ad56'
TREE='109d22dd74be764bb604a05f738b98ec49ecacb1'
BRANCH='validation/pfr-focused-range-first-20261230'
SRC='src/storage/graph.hpp';HELPER='tests/private_pfr/oracle.cpp'
OLD={'src/storage/graph.hpp':'597cec6b4f2e830e7920150bee26806b444e2dd9','src/storage/storage.cpp':'53b7a5ec5a3d52245b5b4560a3bad394d9118c8d','src/storage/scan.cpp':'57f1d8f80a81c98c6dbd8db47a265d57da942c16','src/storage/snapshot.cpp':'fc8329302a1c93db32e651ebcd4153dcadd6b75b'}
NEW={'src/storage/graph.hpp':'663ff7a959011818c9911385dca3743d4aa6a240','src/storage/storage.cpp':'6c02e918f1b7abbb1fffe0d34f1d2995eb63c028','src/storage/scan.cpp':'215ca51fb50d49b447009ad76b48057d15159392','src/storage/snapshot.cpp':'3654fe7bd6a645459337ebc97145d03aa29595b9'}
MACRO='-DTRIPLEBIT_PRIVATE_PAIR_FENCE_ROUTING=1'
COMBO=[MACRO,'-DTRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY=1','-DTRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA=1','-DTRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION=1']
CHANGES=set(NEW)|{HELPER,'tests/private_pfr/qualify.py','tests/private_pfr/inputs.json','.github/workflows/pfr-focused-linux.yml','.github/workflows/ci.yml'}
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
    macros=[] if mode=='off' else COMBO if mode=='max' else [MACRO]
    flags=(' '.join(macros)+(' -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer' if san else '')).strip()
    kind='Debug' if san else 'Release'
    run(['cmake','-S',src,'-B',build,'-G','Unix Makefiles',f'-DCMAKE_BUILD_TYPE:STRING={kind}','-DBUILD_TESTING:BOOL=OFF','-DTRIPLEBIT_INSTALL_MEMORY_EXPLORER:BOOL=OFF','-DCMAKE_EXPORT_COMPILE_COMMANDS:BOOL=ON',f'-DCMAKE_CXX_COMPILER:FILEPATH={compiler}',f'-DCMAKE_CXX_FLAGS:STRING={flags}','-DCMAKE_CXX_COMPILER_LAUNCHER:STRING=','-DCMAKE_EXE_LINKER_FLAGS:STRING='],src)
    cache=read(build/'CMakeCache.txt').decode().splitlines()
    need(f'CMAKE_CXX_FLAGS:STRING={flags}' in cache and f'CMAKE_BUILD_TYPE:STRING={kind}' in cache and 'BUILD_TESTING:BOOL=OFF' in cache,'exact uniform feature and sanitizer flags')
    db=json.loads(read(build/'compile_commands.json'));shown={}
    for e in db:
        f=P(e['file']).resolve(strict=True).relative_to(src).as_posix()
        tokens=e.get('arguments') or shlex.split(e['command'])
        need([x for x in tokens if 'TRIPLEBIT_PRIVATE_' in x]==macros,'exact consistent header ABI feature macros, every TU')
        need(f not in shown,'one compile command per translation unit')
        for flag in ('-fsanitize=address,undefined','-fno-omit-frame-pointer'):
            need((flag in tokens)==san,'uniform exact sanitizer policy')
        shown[f]=True
    expected_tus={p for p in NEW if p.endswith('.cpp')}|{HELPER,'tests/frozen_dictionary.cpp'}
    need(expected_tus<=set(shown),f'actual all changed core/test translation units: missing={sorted(expected_tus-set(shown))}')
    need(blob(read(src/SRC))==NEW[SRC],'exact pinned header in source export (not a standalone translation unit)')
    targets=['pfr_oracle']+(['pfr_frozen_regression'] if mode=='max' else [])
    run(['cmake','--build',build,'--parallel','2','--target',*targets],build,timeout=900)
    env=dict(os.environ)
    if san:env.update(ASAN_OPTIONS='detect_leaks=1:halt_on_error=1:abort_on_error=1',UBSAN_OPTIONS='halt_on_error=1:print_stacktrace=1')
    out,err=run([build/'pfr_oracle'],build,timeout=240,env=env)
    need(not err,'empty native/sanitizer stderr')
    lines=out.decode('ascii').splitlines()
    need(len(lines)==(33 if mode=='off' else 41) and lines[-1]=='PFR_ORACLE PASS 26 exact groups','exact full focused oracle receipt')
    layout=re.fullmatch(r'PFR_LAYOUT ([1-9][0-9]*) ([1-9][0-9]*)',lines[0])
    need(layout is not None,'actual ABI layout receipt')
    work=[];at=1
    for orientation in ('SO','OS'):
      for found in (0,1):
       for early in (0,1):
        for unavailable in ((0,) if mode=='off' else (0,1)):
          tok=lines[at].split(' ');at+=1
          need(len(tok)==7 and tok[:4]==['PFR_WORK',orientation,str(found),str(unavailable)],'exact ordered orientation/membership/fallback work receipt')
          need(all(re.fullmatch(r'0|[1-9][0-9]{0,8}',x) for x in tok[4:]),'canonical bounded work counters')
          key_range,chunks,decoded=map(int,tok[4:])
          need(key_range>=4,'actual multi-block natural high-degree endpoints')
          if mode=='off' or unavailable:need(chunks==key_range,'ordinary key-only work exact')
          else:need(chunks<=1 and (not found or chunks==1),'at most one exact routed chunk')
          work.append({'orientation':orientation,'found':found,'early':early,'unavailable':unavailable,'key_range':key_range,'chunks':chunks,'decoded':decoded})
    expected=[('PFR_RANGE','tiny-hit','SO',1,1),('PFR_RANGE','tiny-miss','SO',0,0),
              ('PFR_SCAN','tiny-single','SO',2,1),('PFR_SCAN','tiny-full','SO',3,1)]
    for orientation in ('SO','OS'):
        for found in (0,1):
            for early in (0,1):
                expected.append(('PFR_RANGE','two-early' if early else 'two-late',orientation,found,2))
        for found in (0,1):expected.append(('PFR_RANGE','one',orientation,found,1))
        expected.extend([('PFR_RANGE','empty',orientation,0,0),('PFR_SCAN','wide-single',orientation,4097,5),
                         ('PFR_SCAN','wide-full',orientation,10241,11)])
    need(len(expected)==22,'complete predeclared control inventory')
    controls=[]
    for tag,label,orientation,count,span in expected:
        tok=lines[at].split(' ');at+=1
        need(len(tok)==7 and tok[:3]==[tag,label,orientation] and
             all(re.fullmatch(r'0|[1-9][0-9]{0,8}',x) for x in tok[3:]),'exact range/scan control receipt')
        a,b,c,d=map(int,tok[3:])
        if tag=='PFR_RANGE':
            need(a==count and b==span,'exact control truth and primary range')
            need(c==span if mode=='off' or span<=1 else c<=1 and (not count or c==1),'exact routed/fallback chunks')
            controls.append({'tag':tag,'label':label,'orientation':orientation,'rows':a,'span':b,'chunks':c,'decoded':d})
        else:
            need(a==span and b==span and d==count,'exact unchanged ordinary scan route and rows')
            controls.append({'tag':tag,'label':label,'orientation':orientation,'rows':d,'span':a,'chunks':b,'decoded':c})
    need(lines[at]=='PFR_RANGE_CONTROLS PASS 22 exact groups' and at+1==len(lines)-1,'complete exact refined control inventory')
    if mode=='max':
        frozen,stderr=run([build/'pfr_frozen_regression'],build,timeout=300,env=env)
        need(frozen==b'PASS frozen dictionary threshold, exact retained generations, novel fallback, blank, endpoint delta, block pair and durable roundtrip\n' and not stderr,'max combo existing B1/P1/Frozen regression')
        print('PFR_MAX_FROZEN_REGRESSION '+frozen.decode().strip(),flush=True)
    receipt={'sizeof_block':int(layout[1]),'alignof_block':int(layout[2]),'work':work,'exact_groups':26,'range_controls':controls,'exact_range_groups':22}
    print(f'PFR_{"SANITIZER_" if san else "PRODUCT_"}{mode.upper()} '+json.dumps(receipt,sort_keys=True,separators=(',',':')),flush=True)
    print(lines[-1],flush=True)
    return receipt
def main():
    p=argparse.ArgumentParser();p.add_argument('--manifest-sha256',required=True);p.add_argument('--task',choices=('focused-pair','sanitizer-on','max-combo'),required=True);a=p.parse_args()
    root=P.cwd().resolve();head=git(root,'rev-parse','HEAD').decode().strip()
    need(os.environ.get('GITHUB_REF')=='refs/heads/'+BRANCH and os.environ.get('GITHUB_SHA')==head and os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('RUNNER_OS')=='Linux','exact isolated first-attempt branch')
    need(git(root,'rev-list','--parents','-n1',head).decode().split()==[head,BASE] and git(root,'rev-parse',BASE+'^{tree}').decode().strip()==TREE,'exact sole parent')
    old=tree(root,BASE);new=tree(root,head);change={n for n in old.keys()|new.keys() if old.get(n)!=new.get(n)}
    need(change==CHANGES and all(old[n][1]==h for n,h in OLD.items()) and all(new[n][1]==h for n,h in NEW.items()),'only exact product and focused validation changes')
    ci=git(root,'show',BASE+':.github/workflows/ci.yml')
    need(read(root/'.github/workflows/ci.yml')==ci.replace(b'  push:\n',f'  push:\n    branches-ignore: [{BRANCH}]\n'.encode(),1),'only ordinary branch exclusion')
    need(not git(root,'status','--porcelain','--untracked-files=all'),'exact clean checkout')
    manifest=read(root/'tests/private_pfr/inputs.json');need(sha(manifest)==a.manifest_sha256,'exact input manifest')
    m=json.loads(manifest);need(set(m['files'])==set(NEW)|{HELPER,'tests/private_pfr/qualify.py'} and m['native_cases']==26 and m['range_controls']==22,'exact focused inputs')
    for n,h in m['files'].items():need(sha(read(root/n))==h and blob(read(root/n))==new[n][1],'fully pinned input bytes')
    compiler=P(shutil.which('c++') or '').resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix='pfr-focused-',dir=P(os.environ['RUNNER_TEMP'])) as td:
        work=P(td).resolve();src=work/'source';src.mkdir();export(root,src,head,new)
        original=read(src/'CMakeLists.txt')
        fragment=f'\nadd_executable(pfr_oracle {HELPER})\ntarget_include_directories(pfr_oracle PRIVATE "${{CMAKE_CURRENT_SOURCE_DIR}}/src")\ntarget_link_libraries(pfr_oracle PRIVATE triplebit_core OpenSSL::Crypto)\n'.encode()
        fragment+=b'\nadd_executable(pfr_frozen_regression tests/frozen_dictionary.cpp)\ntarget_include_directories(pfr_frozen_regression PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")\ntarget_link_libraries(pfr_frozen_regression PRIVATE triplebit_core OpenSSL::Crypto)\n'
        (src/'CMakeLists.txt').write_bytes(original+fragment)
        receipts={}
        modes=('on',) if a.task=='sanitizer-on' else ('max',) if a.task=='max-combo' else ('off','on')
        for mode in modes:
            receipts[mode]=mode_build(src,work/mode,mode,compiler,a.task=='sanitizer-on')
        if a.task=='focused-pair':
            off,on=receipts['off'],receipts['on']
            need((off['sizeof_block'],off['alignof_block'])==(on['sizeof_block'],on['alignof_block']),'actual same ABI layout')
            for before,after,missing in zip(off['work'],on['work'][::2],on['work'][1::2],strict=True):
                need(all(before[k]==after[k]==missing[k] for k in ('orientation','found','early','key_range')),'exact matched fixture/orientation/key range')
                need(before['chunks']==missing['chunks'] and before['decoded']==missing['decoded'],'exact unavailable original work')
                need(after['chunks']<=1 and after['decoded']<=before['decoded'],'exact routed no larger decode work')
            for before,after in zip(off['range_controls'],on['range_controls'],strict=True):
                need(all(before[k]==after[k] for k in ('tag','label','orientation','rows','span')),'exact matched refined controls')
                if before['tag']=='PFR_SCAN' or before['span']<=1:
                    need(before==after,'exact unchanged non-admitted chunk/decode/row work')
                else:
                    need(after['chunks']<=1 and after['decoded']<=before['decoded'],'exact two-block route no additional work')
            print('PFR_PAIRED_CONTROL PASS actual equal ABI, exact unavailable fallback, route work',flush=True)
        need(read(src/'CMakeLists.txt')==original+fragment,'fixed ephemeral CMake fragment')
        for n,(_,oid) in new.items():
            need(blob(original if n=='CMakeLists.txt' else read(src/n))==oid,'source unchanged during focused builds')
    print('PFR_NATIVE_CORRECTNESS_ONLY timing_executed=false',flush=True)
if __name__=='__main__':main()
