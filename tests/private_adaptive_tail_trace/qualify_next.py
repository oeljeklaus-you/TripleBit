"""Branch-only exact source/ABI/native correctness qualification; no timed workload."""
import argparse,hashlib,importlib.util,json,os,pathlib,resource,shlex,shutil,signal,subprocess,sys,tempfile,time
sys.dont_write_bytecode=True
HERE=pathlib.Path(__file__).resolve().parent;ROOT=HERE.parents[1]
PRIOR=ROOT/'tests/private_adaptive_posting'
MIB=1024*1024
PARENT='4de1067b9bde6be06c2651b47a8ec9d391c06d2a'
PARENT_TREE='0f3b5b42941dbf54bf77c505572e0cfae521c496'
FAILED='f579039fc8f611b18a38ff6948aa013d63c18e65'
FAILED_TREE='545fa65c1d4343d024abfe6d8b9fdb2bc156e84f'
FAILED_T0='1b8d42bc8312e9fca8b01ffa0d7e709746001ac1'
FAILED_T0_TREE='ec676ed389716efd56acef73f3ddead548ca1c75'
C659='c659ad79740804313959d580304361ee31010796'
BASE_TREE='e5b4f93474c3ae36ff1c90fa969428acd4b6fa9a'
ADAPT_TREE='3034fff96ed32385f1569e31522e70837fb7611a'
ADAPT='TRIPLEBIT_EXPERIMENTAL_ADAPTIVE_POSTING_MERGE'
TRACE='TRIPLEBIT_PRIVATE_ADAPTIVE_TAIL_TRACE'
SKIP='TRIPLEBIT_EXPERIMENTAL_RUNTIME_SKIP_EAGER_DESCRIBE'
MODES={'discriminator':('validation/adaptive-tail-trace-20261229','4675866b7da762e21e168cc9d5c7aa54821c90cd',1489,TRACE,ADAPT,'adaptive-tail-trace'),
       'mitigation':('validation/adaptive-runtime-skip-describe-20261229','27cf9e31c2cd6017abe0abf0a4bf60a44a3c4e0f',1488,ADAPT,SKIP,'adaptive-runtime-skip')}
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def obj(p):
    b=p.read_bytes()
    return hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()
def checked(args,cwd=ROOT):return subprocess.check_output(list(map(str,args)),cwd=cwd,timeout=45)
def main():
    a=argparse.ArgumentParser();a.add_argument('--lane',choices=MODES,required=True);a.add_argument('--input-sha',required=True);a.add_argument('--output',required=True,type=pathlib.Path);args=a.parse_args()
    need(__debug__ and not os.environ.get('PYTHONOPTIMIZE'),'unoptimized Python')
    lane=args.lane;branch,product_tree,leaf_count,fixed,toggle,name=MODES[lane]
    need(sys.platform=='linux' and os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('GITHUB_REF')=='refs/heads/'+branch,'wrong branch/event/runner')
    head=checked(['git','rev-parse','HEAD']).decode().strip()
    need(head==os.environ.get('GITHUB_SHA'),'checkout does not match event')
    parent=checked(['git','rev-list','--parents','-n','1','HEAD']).decode().split()
    need(lane=='discriminator' and parent==[head,FAILED_T0],'wrong immediate failed T0 qualifier parent')
    need(checked(['git','rev-list','--parents','-n','1',FAILED_T0]).decode().split()==[FAILED_T0,FAILED],'failed T0 trace ancestor mismatch')
    need(checked(['git','rev-list','--parents','-n','1',FAILED]).decode().split()==[FAILED,PARENT],'failed trace ancestor mismatch')
    for rev,t in [(FAILED_T0,FAILED_T0_TREE),(FAILED,FAILED_TREE),(PARENT,PARENT_TREE),(C659,BASE_TREE)]:
        need(checked(['git','rev-parse',rev+'^{tree}']).decode().strip()==t,'pinned base tree')
    tree=checked(['git','rev-parse','HEAD^{tree}']).decode().strip()
    need(not checked(['git','status','--porcelain','--untracked-files=no']),'dirty tracked sources')
    mf=HERE/'inputs.json';need(sha(mf)==args.input_sha,'exact input manifest')
    pin=json.loads(mf.read_text());need(pin['lane']==lane and pin['parent']==PARENT and pin['parent_tree']==PARENT_TREE and pin['base_product_tree']==ADAPT_TREE and pin['product_tree']==product_tree and pin['product_leaves']==leaf_count and pin['branch']==branch,'exact manifest identity')
    need(set(pin['changes'])==set(checked(['git','diff','--name-only',PARENT,head]).decode().splitlines()),'exact changed path set')
    need(pin['forward_parent']==FAILED_T0 and pin['forward_parent_tree']==FAILED_T0_TREE and
         set(pin['forward_changes'])==set(checked(['git','diff','--name-only',FAILED_T0,head]).decode().splitlines()),
         'exact forward GRAPH rejection fixture correction paths')
    need(set(pin['files'])|{(HERE/'inputs.json').relative_to(ROOT).as_posix(),pin['workflow']}==set(pin['changes']),'manifest pin coverage')
    for n,x in pin['files'].items():
        p=ROOT/n;need(p.is_file() and not p.is_symlink() and p.stat().st_size==x['size'] and sha(p)==x['sha256'] and obj(p)==x['blob'],'changed path identity '+n)
    for n,x in pin['prior_files'].items():
        p=ROOT/n;need(p.is_file() and not p.is_symlink() and sha(p)==x,'previous qualification file drift '+n)
    sp=importlib.util.spec_from_file_location('previous_adaptive_qualification',PRIOR/'qualify.py')
    old=importlib.util.module_from_spec(sp);sp.loader.exec_module(old)
    need(old.PARENT==C659 and old.BASE_TREE==BASE_TREE and old.PRODUCT_TREE==ADAPT_TREE,'previous exact proof source')
    start=time.monotonic();deadline=start+1500
    output=args.output.resolve();rt=pathlib.Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    need(output.parent==rt and not output.exists(),'fresh artifact output')
    scope=pathlib.Path(tempfile.mkdtemp(prefix='triplebit-'+name+'-',dir=rt));logs=scope/'logs';logs.mkdir()
    receipts={};serial=0
    def run(label,cmd,cwd=ROOT,limit=120,env=None,expected=0):
        nonlocal serial
        serial+=1;need(time.monotonic()<deadline,'overall qualification wall limit')
        path=logs/f'{serial:02d}-{label}.log';proc=None
        with path.open('xb') as stream:
            try:
                proc=subprocess.Popen(list(map(str,cmd)),cwd=cwd,env=env,stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
                end=min(deadline,time.monotonic()+limit)
                while proc.poll() is None:
                    need(time.monotonic()<end,label+' wall limit')
                    need(path.stat().st_size<=8*MIB,label+' log limit')
                    time.sleep(.1)
                need(path.stat().st_size<=8*MIB and proc.returncode==expected,label+' unexpected exit/log limit')
            except BaseException:
                if proc is not None and proc.poll() is None:os.killpg(proc.pid,signal.SIGKILL);proc.wait(timeout=5)
                print(path.read_bytes()[-16384:].decode(errors='replace'),file=sys.stderr);raise
        result=path.read_text(errors='replace');receipts[label]={'exit':expected,'log_sha256':sha(path)}
        print(label+': PASS log_sha256='+receipts[label]['log_sha256'],flush=True)
        return result
    stock_entries=old.read_git_tree(C659);need(len(stock_entries)==1488 and old.tree_hash(stock_entries)==BASE_TREE,'exact ancestor tree')
    stock=scope/'stock';stock_manifest=old.extract(C659,stock,stock_entries)
    adaptive=scope/'adaptive';shutil.copytree(stock,adaptive)
    run('check-adaptive-patch',['git','apply','--check',PRIOR/'adaptive.patch'],adaptive,30)
    run('apply-adaptive-patch',['git','apply',PRIOR/'adaptive.patch'],adaptive,30)
    ae=old.leaves(adaptive);need(len(ae)==1488 and old.tree_hash(ae)==ADAPT_TREE,'exact adaptive source tree')
    candidate=scope/'candidate';shutil.copytree(adaptive,candidate)
    run('check-next-patch',['git','apply','--check',HERE/'product.patch'],candidate,30)
    run('apply-next-patch',['git','apply',HERE/'product.patch'],candidate,30)
    ce=old.leaves(candidate);need(len(ce)==leaf_count and old.tree_hash(ce)==product_tree,'exact next product tree')
    changed={k for k in set(ae)|set(ce) if ae.get(k)!=ce.get(k)}
    need(changed==set(pin['product_paths']),'exact narrow product delta')
    for n in changed:need((ROOT/n).read_bytes()==(candidate/n).read_bytes(),'checkout product mismatch '+n)
    # Independent source lexical default-OFF check. No compiler equivalence
    # is inferred from this; ordinary CI actually builds default macro OFF.
    def strip_private(text,macro):
        depth=0;result=[]
        for line in text.splitlines(keepends=True):
            st=line.lstrip()
            if depth:
                if st.startswith(('#if ', '#ifdef ', '#ifndef ')):depth+=1
                elif st.startswith('#endif'):depth-=1
            elif st.strip()=='#ifdef '+macro:depth=1
            else:result.append(line)
        need(depth==0,'balanced private source guard')
        return ''.join(result)
    if lane=='mitigation':
        code=strip_private((candidate/'src/query/execution.cpp').read_text(),SKIP)
        code=code.replace('const bool omit_plan =\n        runtime_only','const bool omit_plan = runtime_only')
        need(code==(adaptive/'src/query/execution.cpp').read_text(),'mitigation OFF source drift')
    else:
        for n in changed-{'src/common/adaptive_tail_trace.hpp'}:
            code=strip_private((candidate/n).read_text(),TRACE)
            if n.endswith('main.cpp'):
                code=code.replace("header[0] != 'Q' && header[0] != 'U'\n            ))","header[0] != 'Q' && header[0] != 'U'))")
                code=code.replace('"invalid memory-session request size"\n                                        );','"invalid memory-session request size");')
            need(code==(adaptive/n).read_text(),'trace OFF source drift '+n)
    print('PASS exact default-OFF lexical source equivalence',flush=True)
    # All source/diagnostic flags are exact per TU. Normalize only the one
    # explicitly toggled macro and two source/build path prefixes.
    markers=['-D'+fixed+'=1','-D'+toggle+'=1'];allmacros=(ADAPT,TRACE,SKIP)
    core=old.CORE;excluded=list(old.BENCH);fixture='tests-private/runtime_skip.cpp';target='adaptive_tail_fixture'
    def macro_tokens(tokens,on):
        hits=[t for t in tokens if any(m in t for m in allmacros)]
        expected=markers if on else markers[:1]
        need(hits==expected,'macro order/spelling/multiplicity')
        normalized=list(tokens)
        if on:normalized.remove(markers[1])
        return normalized
    def compile_db(src,build,on,san,compiler):
        names=set();normal={}
        built=set(core+['src/cli/main.cpp']+([fixture] if san else []))
        want=built|set(excluded)
        for e in json.loads((build/'compile_commands.json').read_text()):
            p=pathlib.Path(e['file']).resolve(strict=True).relative_to(src).as_posix()
            need(p not in names and pathlib.Path(e['directory']).resolve(strict=True).is_relative_to(build),'compile DB identity')
            names.add(p);tokens=e.get('arguments') or shlex.split(e['command'])
            need(tokens and tokens[0]==str(compiler) and not any(x.startswith('@') for x in tokens) and '-std=c++20' in tokens and '-c' in tokens and '-o' in tokens,'exact compiler/config compile invocation')
            tokens=[x.replace(str(src),'<source>').replace(str(build),'<build>') for x in tokens]
            normal[p]=macro_tokens(tokens,on)
        need(names==want and len(names)==27+int(san),'complete configured TU inventory')
        return normal
    def identity(src,build,on,san):
        allowed={f'CMakeFiles/triplebit_core.dir/{p}.o' for p in core}|{'CMakeFiles/triplebit.dir/src/cli/main.cpp.o'}
        if san:allowed.add(f'CMakeFiles/{target}.dir/{fixture}.o')
        actual={p.relative_to(build).as_posix() for p in build.rglob('*.o')}
        need(allowed<=actual and all(x.startswith('CMakeFiles/') and '/CompilerIdCXX/' in x for x in actual-allowed),'exact built object set')
        for p,t in old.BENCH.items():need(not (build/t).exists() and not (build/f'CMakeFiles/{t}.dir/{p}.o').exists(),'unexpected benchmark target')
        archive=build/'libtriplebit_core.a';members=checked(['ar','t',archive],build).decode().splitlines()
        need(members==[pathlib.Path(p).name+'.o' for p in core],'21 exact core archive objects')
        objs={}
        for p,m in zip(core,members):
            x=build/f'CMakeFiles/triplebit_core.dir/{p}.o';objs[p]=sha(x)
            need(hashlib.sha256(checked(['ar','p',archive,m],build)).hexdigest()==objs[p],'archive object mismatch')
        links={};raw={}
        for t in ['triplebit']+([target] if san else []):
            tokens=shlex.split((build/f'CMakeFiles/{t}.dir/link.txt').read_text())
            linked=f'CMakeFiles/{t}.dir/'+('src/cli/main.cpp.o' if t=='triplebit' else fixture+'.o')
            resolved=lambda x:(build/x).resolve()
            need(sum(resolved(x)==(build/linked).resolve() for x in tokens)==1 and sum(resolved(x)==archive.resolve() for x in tokens)==1 and tokens.count('-o')==1 and resolved(tokens[tokens.index('-o')+1])==(build/t).resolve(),'exact linked product/core object')
            need(not any(x.endswith('.o') and resolved(x)!=(build/linked).resolve() for x in tokens),'foreign linked object')
            raw[t]=[x.replace(str(src),'<source>').replace(str(build),'<build>') for x in tokens]
            links[t]=macro_tokens(raw[t],on)
        return {'core_size':archive.stat().st_size,'core_sha256':sha(archive),'core_members':members,'objects':objs,'link_tokens':raw,'normalized_links':links}
    gcc,gproof=old.cxx_driver('g++');clang,cproof=old.cxx_driver('clang++')
    def build(label,on,san,compiler):
        src=scope/(label+'-source');shutil.copytree(candidate,src)
        if san:
            (src/'tests-private').mkdir()
            shutil.copyfile(HERE/'runtime-skip-guarded.cpp',src/fixture)
            with (src/'CMakeLists.txt').open('ab') as f:
                f.write(b'\nadd_executable(adaptive_tail_fixture tests-private/runtime_skip.cpp)\ntarget_include_directories(adaptive_tail_fixture PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")\ntarget_link_libraries(adaptive_tail_fixture PRIVATE triplebit_core)\n')
        src_manifest=old.leaves(src)
        if not san:need(src_manifest==ce,'same product source')
        else:need({k for k in set(src_manifest)|set(ce) if src_manifest.get(k)!=ce.get(k)}=={'CMakeLists.txt',fixture},'only validation fixture overlay')
        bd=scope/(label+'-build');flags=' '.join(markers if on else markers[:1])
        linker=''
        if san:flags+=' -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer';linker='-fsanitize=address,undefined'
        run(label+'-configure',['cmake','-G','Unix Makefiles','-S',src,'-B',bd,'-DCMAKE_BUILD_TYPE='+('Debug' if san else 'Release'),
            '-DBUILD_TESTING=OFF','-DTRIPLEBIT_INSTALL_MEMORY_EXPLORER=OFF','-DCMAKE_EXPORT_COMPILE_COMMANDS=ON','-DCMAKE_CXX_COMPILER='+str(compiler),
            '-DCMAKE_CXX_FLAGS='+flags,'-DCMAKE_EXE_LINKER_FLAGS='+linker,'-DCMAKE_CXX_COMPILER_LAUNCHER='],limit=60)
        db=compile_db(src,bd,on,san,compiler);old.prove_cmake_driver(bd,compiler,['triplebit']+([target] if san else []))
        run(label+'-build',['cmake','--build',bd,'--parallel','2','--target','triplebit',*([target] if san else [])],limit=420)
        proof=identity(src,bd,on,san)
        need(old.leaves(src)==src_manifest,'source changed during build')
        proof['source_tree']=old.tree_hash(src_manifest)
        return bd,db,proof
    a,adb,ap=build('release-off',False,False,gcc)
    b,bdb,bp=build('release-on',True,False,gcc)
    need(adb==bdb and ap['normalized_links']==bp['normalized_links'] and ap['source_tree']==bp['source_tree']==product_tree,'exact same compiler/source/link release control')
    raw_results={}
    for label,bd in [('off',a),('on',b)]:
        elf=bd/'triplebit';scratch=scope/(label+'-functional');scratch.mkdir()
        env={**os.environ,'TMPDIR':str(scratch)}
        run(label+'-prior-protocol',[sys.executable,'-B',PRIOR/'protocol.py',elf],limit=180,env=env)
        run(label+'-prior-adaptive',[sys.executable,'-B',PRIOR/'adaptive_protocol.py',elf],limit=180,env=env)
        record=scope/(label+'-receipt.json')
        run(label+'-exact-next-functional',[sys.executable,'-B',HERE/'functional.py',elf,'--lane',lane,'--mode',label,'--output',record],limit=180,env=env)
        need(not list(scratch.iterdir()) and record.is_file() and record.stat().st_size<256*1024,'exact functional scratch/output')
        raw_results[label]=json.loads(record.read_text())
    need(raw_results['off']['normalized']==raw_results['on']['normalized'],'same exact normalized semantic work')
    run('two-way-prior-durable',[sys.executable,'-B',PRIOR/'adaptive_protocol.py',a/'triplebit',b/'triplebit'],limit=180,env={**os.environ,'TMPDIR':str(scope)})
    sa,sadb,sap=build('san-off',False,True,clang)
    sb,sbdb,sbp=build('san-on',True,True,clang)
    need(sadb==sbdb and sap['normalized_links']==sbp['normalized_links'] and sap['source_tree']==sbp['source_tree'],'exact sanitizer source/ABI/link controls')
    env={**os.environ,'ASAN_OPTIONS':'detect_leaks=1:halt_on_error=1:abort_on_error=1','UBSAN_OPTIONS':'halt_on_error=1:print_stacktrace=1','TMPDIR':str(scope)}
    for label,bd in [('off',sa),('on',sb)]:
        private=scope/(label+'-san-private');private.mkdir()
        report=run(label+'-strict-fixture',[sys.executable,'-B',PRIOR/'strict_friend_guard.py',bd/target,'structural',private],limit=125,env=env)
        need('READY adaptive-posting-test-v1\nPASS structural\n' in report and 'positively_bound_owner_reaped_tracer=1' in report and 'observer_authorized_exit=1' in report,'missing strict sanitizer receipts')
    need(old.leaves(stock)==stock_manifest and old.leaves(adaptive)==ae and old.leaves(candidate)==ce,'original source changed')
    need(not checked(['git','status','--porcelain','--untracked-files=no']) and time.monotonic()<deadline,'dirty source or total limit')
    output.mkdir(mode=0o700);files={}
    for label,bd in [('off',a),('on',b)]:
        exe=bd/'triplebit';data=exe.read_bytes()
        need(0<len(data)<=16*MIB and data[:6]==b'\x7fELF\x02\x01' and data[18:20]==b'>\0','bounded ELF64 x86-64')
        dest=output/('triplebit-'+name+'-'+label);dest.write_bytes(data);dest.chmod(0o700)
        files[dest.name]={'sha256':sha(dest),'size':dest.stat().st_size}
        rp=output/(label+'-functional-receipt.json');rp.write_text(json.dumps(raw_results[label],sort_keys=True,indent=2)+'\n')
        files[rp.name]={'sha256':sha(rp),'size':rp.stat().st_size}
    proof={'kind':name+'-v1','source':head,'tree':tree,'parent':FAILED_T0,'parent_tree':FAILED_T0_TREE,'validated_ancestor':PARENT,'validated_ancestor_tree':PARENT_TREE,'base_product_tree':ADAPT_TREE,'candidate_product_tree':product_tree,'inputs_sha256':args.input_sha,
           'fixed_macro':fixed+'=1','toggled_macro':toggle,'same_candidate_source':True,'exact_normalized_compile_and_link_pair':True,
           'configured_product_tus':27,'configured_fixture_tus':28,'built_core_tus':21,
           'compiler':gproof,'sanitizer_compiler':cproof,'release_off_core':ap,'release_on_core':bp,'san_off_core':sap,'san_on_core':sbp,
           'functional_checks':receipts,'strict_fixture_modes':2,'performance_benchmark_executed':False,'files':files}
    (output/'manifest.json').write_text(json.dumps(proof,sort_keys=True,indent=2)+'\n')
    (output/'SHA256SUMS').write_text(''.join(f'{sha(output/n)}  {n}\n' for n in [*files,'manifest.json']))
    print('PASS independent exact '+name+' functional and strict qualification; no performance benchmark',flush=True)
if __name__=='__main__':main()
