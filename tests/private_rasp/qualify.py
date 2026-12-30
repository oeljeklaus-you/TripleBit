"""Exact private focused Linux correctness/diagnostic pair; no timing benchmark."""
import argparse, hashlib, io, json, os, pathlib, shutil, subprocess, tarfile, tempfile,re
P=pathlib.Path
BASE='0e58d233a9469933db5e0aff179f9ef7f19d9efb'
TREE='47d22c65cc9ac9dabc5cc8e8cc2f2e115667732d'
BRANCH='validation/rasp-focused-linux-oracle-fix-20261230'
SRC='src/storage/scan.cpp';HELPER='tests/private_rasp/cursor_oracle.cpp';MACRO='-DTRIPLEBIT_PRIVATE_RASP_RESTART_PREDICTION=1'
BASE_SCAN='57f1d8f80a81c98c6dbd8db47a265d57da942c16';NEW_SCAN='06e79a018b5dde147d465cafbe5e66164c927742'
CHANGED={SRC,HELPER,'tests/private_rasp/qualify.py','tests/private_rasp/inputs.json','.github/workflows/rasp-focused-linux.yml','.github/workflows/ci.yml'}
MIB=1048576
def need(x,why):
    if not x:raise RuntimeError(why)
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def canon(x):return json.dumps(x,sort_keys=True,separators=(',',':')).encode()
def read(p,n=32*MIB):
    need(p.is_file() and not p.is_symlink() and p.stat().st_size<=n,'bounded regular file')
    b=p.read_bytes();need(len(b)==p.stat().st_size,'stable file length');return b
def run(args,cwd,timeout=120,env=None):
    r=subprocess.run(list(map(str,args)),cwd=cwd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=False,timeout=timeout,env=env)
    need(r.returncode==0 and len(r.stdout)+len(r.stderr)<=32*MIB,f"command failure {args[:3]} {r.stderr[-8192:]!r}")
    return r.stdout,r.stderr
def git(root,*a):return run(['git',*a],root)[0]
def tree(root,rev):
    out={}
    for r in git(root,'ls-tree','-rz','--full-tree',rev).split(b'\0'):
        if not r:continue
        meta,raw=r.split(b'\t',1);mode,kind,oid=meta.decode().split();p=raw.decode()
        need(kind=='blob' and mode in ('100644','100755') and p not in out,'exact tree leaves')
        out[p]=(mode,oid)
    return out
def export(root,src,head,leaves):
    seen=set()
    raw=git(root,'archive','--format=tar',head)
    with tarfile.open(fileobj=io.BytesIO(raw),mode='r:') as t:
        for e in t:
            if e.isdir():continue
            q=P(e.name);need(e.isfile() and not q.is_absolute() and '..' not in q.parts and e.name in leaves and e.name not in seen and e.size<=32*MIB,'safe exact source archive')
            f=t.extractfile(e);need(f is not None,'regular source');b=f.read()
            need(len(b)==e.size and blob(b)==leaves[e.name][1],'exact source blob')
            p=src/q;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b);p.chmod(0o755 if leaves[e.name][0]=='100755' else 0o644);seen.add(e.name)
    need(seen==set(leaves),'complete source export')
def overlay(scan):
    # Exact test-only diagnostic anchor counting. No persisted product change.
    s=scan.decode()
    marker='namespace {\n'
    need(s.count(marker)==1,'one anchor diagnostic namespace')
    s=s.replace(marker,marker+'thread_local std::uint64_t rasp_diagnostic_anchor_probes = 0;\n',1)
    marker='}  // namespace\n\nstd::size_t Graph::scan_chunk_count'
    need(s.count(marker)==1,'one diagnostic accessor site')
    s=s.replace(marker,''' }  // namespace
extern "C" void triplebit_rasp_reset_anchor_probes() noexcept { rasp_diagnostic_anchor_probes = 0; }
extern "C" std::uint64_t triplebit_rasp_read_anchor_probes() noexcept { return rasp_diagnostic_anchor_probes; }

std::size_t Graph::scan_chunk_count''',1)
    needle='return before(block.at(i * interval, stats_));'
    need(s.count(needle)==2,'both default and ON ordinary anchor lambdas')
    s=s.replace(needle,'++rasp_diagnostic_anchor_probes; '+needle)
    needle='++probes;\n                return block.at(anchor_index * interval, stats_).first;'
    need(s.count(needle)==1,'exact ON predicted anchor site')
    s=s.replace(needle,'++probes;\n                ++rasp_diagnostic_anchor_probes;\n                return block.at(anchor_index * interval, stats_).first;')
    return s.encode()
def config(src,b,compiler,mode,san):
    flags=(MACRO if mode=='on' else '')+(' -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer' if san else '')
    flags=flags.strip();kind='Debug' if san else 'Release'
    run(['cmake','-S',src,'-B',b,'-G','Unix Makefiles',f'-DCMAKE_BUILD_TYPE:STRING={kind}','-DBUILD_TESTING:BOOL=OFF','-DTRIPLEBIT_INSTALL_MEMORY_EXPLORER:BOOL=OFF','-DCMAKE_EXPORT_COMPILE_COMMANDS:BOOL=ON',f'-DCMAKE_CXX_COMPILER:FILEPATH={compiler}',f'-DCMAKE_CXX_FLAGS:STRING={flags}','-DCMAKE_CXX_COMPILER_LAUNCHER:STRING=','-DCMAKE_EXE_LINKER_FLAGS:STRING='],src)
    cache=read(b/'CMakeCache.txt').decode().splitlines()
    need(f'CMAKE_CXX_FLAGS:STRING={flags}' in cache and f'CMAKE_BUILD_TYPE:STRING={kind}' in cache and 'BUILD_TESTING:BOOL=OFF' in cache,'exact feature build flags')
    # Validate every configured TU receives one consistent mode.
    db=json.loads(read(b/'compile_commands.json'));shown={}
    for e in db:
        f=P(e['file']).resolve(strict=True).relative_to(src).as_posix()
        import shlex
        tokens=e.get('arguments') or shlex.split(e['command'])
        need([x for x in tokens if 'TRIPLEBIT_PRIVATE_RASP_RESTART_PREDICTION' in x]==([MACRO] if mode=='on' else []),'exact uniform feature macro')
        shown[f]=True
    need(SRC in shown and HELPER in shown,'configured core and test helper')
def inventory(b):
    objs={f.relative_to(b).as_posix():sha(read(f)) for f in (b/'CMakeFiles/triplebit_core.dir').rglob('*.o')}
    need(len(objs)==21,'exact built core object inventory');return objs
def execute(b,target,san):
    run(['cmake','--build',b,'--parallel','2','--target',target],b,timeout=900)
    env=dict(os.environ)
    if san:env.update(ASAN_OPTIONS='detect_leaks=1:halt_on_error=1:abort_on_error=1',UBSAN_OPTIONS='halt_on_error=1:print_stacktrace=1')
    out,err=run([b/target],b,timeout=240,env=env)
    need(not err and out.endswith(b'\n'),'complete native correctness stdout and clean stderr')
    text=out.decode();lines=text.splitlines()
    need(len([l for l in lines if l.startswith('PASS ')])==1 and any(l.startswith('DISK_WAL exact ') for l in lines),'actual exact resident and disk/WAL native controls')
    need(len([l for l in lines if l.startswith('SCENE ')])==5,'actual all five native scene outputs')
    return lines
def interpret(lines):
    anchors={};controls={};sem=[];scene={}
    for l in lines:
        if l.startswith('ANCHOR '):
            m=re.fullmatch(r'ANCHOR ([1-5]) SO ([0-9]+) OS ([0-9]+) BOTH ([0-9]+)',l);need(m is not None and m[1] not in anchors,'native distinct anchor record')
            anchors[m[1]]=list(map(int,m.groups()[1:]))
        elif l.startswith('ANCHOR_CONTROL '):
            m=re.fullmatch(r'ANCHOR_CONTROL (DISK_WAL|FULL) ([0-9]+)',l);need(m is not None and m[1] not in controls,'native exact negative-control anchor record');controls[m[1]]=int(m[2])
        elif l.startswith('SCENE '):
            m=re.fullmatch(r'SCENE ([1-5]) SO decoded_bytes=([0-9]+) rows=([0-9]+) OS decoded_bytes=([0-9]+) rows=([0-9]+) BOTH decoded_bytes=([0-9]+) rows=([0-9]+)',l)
            need(m is not None and m[1] not in scene,'native exact scene record');scene[m[1]]=list(map(int,m.groups()[1:]))
        else:
            need(l.startswith(('PASS ','DISK_WAL exact ')),'only exact expected native lines');sem.append(l)
    need(len(scene)==5 and len(sem)==2,'all native rows and semantic controls')
    return {'scene':scene,'semantic':sem,'anchors':anchors,'negative_controls':controls}
def mode_build(src,b,compiler,mode,san,scan):
    config(src,b,compiler,mode,san)
    baseline=execute(b,'rasp_cursor_oracle',san);normal=interpret(baseline)
    need(not normal['anchors'] and not normal['negative_controls'],'uninstrumented product native correctness only')
    print('PRODUCT_'+mode.upper()+' '+canon(normal).decode(),flush=True)
    if san:return normal,None
    before=inventory(b);diagnostic=overlay(scan);(src/SRC).write_bytes(diagnostic)
    try:
        data=interpret(execute(b,'rasp_cursor_diagnostic',False));after=inventory(b)
        diffs={n for n in before if before[n]!=after[n]}
        need(diffs=={'CMakeFiles/triplebit_core.dir/src/storage/scan.cpp.o'},'only test-overlay scan object recompiled differs')
        need(data['scene']==normal['scene'] and data['semantic']==normal['semantic'] and set(data['anchors'])=={'1','2','3','4','5'} and set(data['negative_controls'])=={'FULL','DISK_WAL'},'diagnostic exact product semantics/profile and complete probes')
        need(data['negative_controls']['FULL']==0,'unbound range baseline skipped anchors')
        print('DIAGNOSTIC_'+mode.upper()+' '+canon(data).decode(),flush=True)
        return normal,data
    finally:(src/SRC).write_bytes(scan)
def main():
    p=argparse.ArgumentParser();p.add_argument('--manifest-sha256',required=True);p.add_argument('--task',required=True,choices=('focused-pair','sanitizer-on'));a=p.parse_args()
    root=P.cwd().resolve();head=git(root,'rev-parse','HEAD').decode().strip()
    need(os.environ.get('GITHUB_REF')=='refs/heads/'+BRANCH and os.environ.get('GITHUB_SHA')==head and os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('RUNNER_OS')=='Linux','exact isolated first attempt')
    need(git(root,'rev-list','--parents','-n1',head).decode().split()==[head,BASE] and git(root,'rev-parse',BASE+'^{tree}').decode().strip()==TREE,'exact sole product parent')
    old=tree(root,BASE);new=tree(root,head);change={n for n in old.keys()|new.keys() if old.get(n)!=new.get(n)}
    need(change==CHANGED and old[SRC][1]==BASE_SCAN and new[SRC][1]==NEW_SCAN,'only exact product and focused validation delta')
    inp=read(root/'tests/private_rasp/inputs.json');need(sha(inp)==a.manifest_sha256,'pinned inputs');m=json.loads(inp)
    for n,h in m['files'].items():need(sha(read(root/n))==h and blob(read(root/n))==new[n][1],'exact reviewed source helper and qualifier')
    need(read(root/'.github/workflows/ci.yml')==git(root,'show',BASE+':.github/workflows/ci.yml').replace(b'  push:\n',f'  push:\n    branches-ignore: [{BRANCH}]\n'.encode(),1),'only validation branch ordinary exclusion')
    need(not git(root,'status','--porcelain','--untracked-files=all'),'clean exact checkout')
    with tempfile.TemporaryDirectory(prefix='rasp-focused-',dir=os.environ['RUNNER_TEMP']) as d:
        work=P(d).resolve();src=work/'source';src.mkdir();export(root,src,head,new)
        original=read(src/'CMakeLists.txt');scan=read(src/SRC)
        frag=f'\nadd_executable(rasp_cursor_oracle {HELPER})\ntarget_include_directories(rasp_cursor_oracle PRIVATE "${{CMAKE_CURRENT_SOURCE_DIR}}/src")\ntarget_link_libraries(rasp_cursor_oracle PRIVATE triplebit_core)\nadd_executable(rasp_cursor_diagnostic {HELPER})\ntarget_include_directories(rasp_cursor_diagnostic PRIVATE "${{CMAKE_CURRENT_SOURCE_DIR}}/src")\ntarget_compile_definitions(rasp_cursor_diagnostic PRIVATE RASP_DIAGNOSTIC_ORACLE=1)\ntarget_link_libraries(rasp_cursor_diagnostic PRIVATE triplebit_core)\n'.encode()
        (src/'CMakeLists.txt').write_bytes(original+frag)
        compiler=P(shutil.which('c++') or '').resolve(strict=True)
        if a.task=='sanitizer-on':
            mode_build(src,work/'sanitizer',compiler,'on',True,scan)
            print('RASP_SANITIZER_ON PASS exact native correctness, no timing',flush=True)
        else:
            off,od=mode_build(src,work/'off',compiler,'off',False,scan)
            on,nd=mode_build(src,work/'on',compiler,'on',False,scan)
            need(off['semantic']==on['semantic'],'exact OFF ON native semantic summary')
            for k,v in off['scene'].items():
                w=on['scene'][k];need(v[1]==w[1] and v[3]==w[3] and v[5]==w[5] and v[4]==w[4],'same row counts and both-bound decoded bytes')
            need(od['negative_controls']==nd['negative_controls'] and all(od['anchors'][k][2]==nd['anchors'][k][2] for k in od['anchors']),'all full/both-bound/disk/WAL anchor counts unchanged')
            # No timing or claim; diagnostic anchor evidence alone may fail
            # to justify further work. Report exact counts regardless.
            print('RASP_ACTUAL_DIAGNOSTIC '+canon({'off':od['anchors'],'on':nd['anchors'],'negative_controls':od['negative_controls'],'any_target_reduction':any(nd['anchors'][k][i]<od['anchors'][k][i] for k in od['anchors'] for i in (0,1)),'native_correctness':True,'timing_executed':False}).decode(),flush=True)
        (src/'CMakeLists.txt').write_bytes(original)
        for n,(_,oid) in new.items():need(blob(read(src/n))==oid,'exact source restored after diagnostic')
if __name__=='__main__':main()
