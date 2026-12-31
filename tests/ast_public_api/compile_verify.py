"""Static-only AST public API build evidence. No helper execution."""
import argparse,hashlib,json,re,shlex,subprocess,os
from pathlib import Path
import extract,receipts
CORE='src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp src/query/execution.cpp src/query/explore.cpp src/query/parallel/parallel_scan.cpp src/query/parallel/query_workers.cpp src/storage/storage.cpp src/storage/wal_changes.cpp src/storage/wal_dictionary.cpp src/storage/scan.cpp src/storage/snapshot.cpp src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp'.split()
OBJECTS=['CMakeFiles/triplebit_core.dir/src/retrieval/hybrid.cpp.o', 'CMakeFiles/triplebit_core.dir/src/retrieval/text.cpp.o', 'CMakeFiles/triplebit_core.dir/src/retrieval/vector.cpp.o', 'CMakeFiles/triplebit_core.dir/src/rdf/regex.cpp.o', 'CMakeFiles/triplebit_core.dir/src/rdf/digest.cpp.o', 'CMakeFiles/triplebit_core.dir/src/rdf/rdf_value.cpp.o', 'CMakeFiles/triplebit_core.dir/src/rdf/shacl.cpp.o', 'CMakeFiles/triplebit_core.dir/src/sparql/syntax.cpp.o', 'CMakeFiles/triplebit_core.dir/src/sparql/sparql_update.cpp.o', 'CMakeFiles/triplebit_core.dir/src/query/algebra.cpp.o', 'CMakeFiles/triplebit_core.dir/src/query/execution.cpp.o', 'CMakeFiles/triplebit_core.dir/src/query/explore.cpp.o', 'CMakeFiles/triplebit_core.dir/src/query/parallel/parallel_scan.cpp.o', 'CMakeFiles/triplebit_core.dir/src/query/parallel/query_workers.cpp.o', 'CMakeFiles/triplebit_core.dir/src/storage/storage.cpp.o', 'CMakeFiles/triplebit_core.dir/src/storage/wal_changes.cpp.o', 'CMakeFiles/triplebit_core.dir/src/storage/wal_dictionary.cpp.o', 'CMakeFiles/triplebit_core.dir/src/storage/scan.cpp.o', 'CMakeFiles/triplebit_core.dir/src/storage/snapshot.cpp.o', 'CMakeFiles/triplebit_core.dir/src/storage/dataset_backup.cpp.o', 'CMakeFiles/triplebit_core.dir/src/storage/dataset_vacuum.cpp.o', 'CMakeFiles/triplebit.dir/src/cli/main.cpp.o', 'CMakeFiles/triplebit_bench.dir/tests/benchmark.cpp.o', 'CMakeFiles/triplebit_parallel_bench.dir/tests/parallel_matrix.cpp.o', 'CMakeFiles/triplebit_vector_bench.dir/tests/benchmark_vectors.cpp.o', 'CMakeFiles/triplebit_retrieval_bench.dir/tests/benchmark_retrieval.cpp.o', 'CMakeFiles/triplebit_eager_count_bench.dir/tests/benchmark_eager_metadata_counts.cpp.o']
def actual_kind(a,compiler):
    if not a:return None
    basename=Path(a[0]).name
    if a[0]==compiler or re.fullmatch(r'(?:[\w.-]+-)?(?:g\+\+|c\+\+|gcc|cc|clang\+\+|clang)(?:-\d+)?',basename):
        return 'driver'
    if re.fullmatch(r'(?:[\w.-]+-)?ar(?:-\d+)?',basename):return 'ar'
    if re.fullmatch(r'(?:[\w.-]+-)?ranlib(?:-\d+)?',basename):return 'ranlib'
    return None

def parse_build_log(log,compiler,build,src,targets,selected):
    # Closed grammar from the earlier actual Makefile logs. A line must be one
    # exact direct build recipe, an explicit orchestration production, or a
    # recognized progress/diagnostic production. No generic shell/wrapper or
    # "starts with comment" escape.
    assert Path(build).is_absolute() and Path(build).name=='build' and Path(src).is_absolute() and Path(src).name=='source' and Path(build).parent==Path(src).parent
    root=src
    cmake='/usr/local/bin/cmake'
    make='/usr/bin/gmake'
    allowed_targets=set(targets)|{'triplebit_core'}
    objects=set(selected)
    actual={'driver':[],'ar':[],'ranlib':[]}
    categories={}
    def marked(kind):
        categories[kind]=categories.get(kind,0)+1
    invocation=[cmake,'-E','env','VERBOSE=1',make,'-f','Makefile','-j2','triplebit_core']
    orchestration={tuple([make,'-f','CMakeFiles/Makefile2','all']),tuple([cmake,'-S'+root,'-B'+build,'--check-build-system','CMakeFiles/Makefile.cmake','0']),tuple([cmake,'-P','CMakeFiles/triplebit_core.dir/cmake_clean_target.cmake'])}
    for target in allowed_targets:
        stem='CMakeFiles/'+target+'.dir'
        orchestration.add(tuple([make,'-f','CMakeFiles/Makefile2',target]))
        orchestration.add(tuple([make,'-f','CMakeFiles/Makefile2',stem+'/all']))
        for suffix in ('depend','build'):
            orchestration.add(tuple([make,'-f',stem+'/build.make',stem+'/'+suffix]))
        orchestration.add(tuple(['cd',build,'&&',cmake,'-E','cmake_depends','Unix Makefiles',root,root,build,build,build+'/'+stem+'/DependInfo.cmake','--color=']))
        orchestration.add(tuple([cmake,'-E','cmake_link_script',stem+'/link.txt','--verbose=1']))
    warnings={
        'tests/post_publish_fsync_fault.cpp':('ignoring return value of ‘ssize_t write(int, const void*, size_t)’ declared with attribute ‘warn_unused_result’ [-Wunused-result]','(void)::write(STDERR_FILENO, diagnostic, sizeof(diagnostic) - 1);'),
        'src/sparql/sparql_update.cpp':('ignoring attributes on template argument ‘int (*)(FILE*)’ [-Wignored-attributes]','std::unique_ptr<std::FILE, decltype(&std::fclose)> file_;'),
        'src/common/external_sort.hpp':('ignoring attributes on template argument ‘int (*)(FILE*)’ [-Wignored-attributes]','using File = std::unique_ptr<std::FILE, decltype(&std::fclose)>;'),
        'src/storage/scratch_index_file.hpp':('ignoring attributes on template argument ‘int (*)(FILE*)’ [-Wignored-attributes]','std::unique_ptr<std::FILE, decltype(&std::fclose)> file_{std::tmpfile(), &std::fclose};'),
        'src/storage/snapshot.cpp':('ignoring attributes on template argument ‘int (*)(FILE*)’ [-Wignored-attributes]','using File = std::unique_ptr<std::FILE, decltype(&std::fclose)>;'),
        'src/cli/main.cpp':('ignoring return value of ‘ssize_t write(int, const void*, size_t)’ declared with attribute ‘warn_unused_result’ [-Wunused-result]','(void)::write(STDERR_FILENO, line.data(), line.size());')}
    source_paths={x.split('.dir/',1)[1][:-2] for x in objects}|set(warnings)|{'src/query/dataset_merge.hpp'}
    pending=None
    directory_line='Change Dir: '+repr(build)
    for line in log:
        text=line.strip()
        if pending is not None:
            if pending[0]=='source':
                m=re.fullmatch(r'\s*([1-9][0-9]*) \| (.*)',line)
                assert m and int(m.group(1))==pending[1] and m.group(2).strip()==pending[2],('exact warning source excerpt',line)
                pending=('caret',);marked('diagnostic-source');continue
            assert re.fullmatch(r'\s*\| [ ~]*\^[ ~]*',line),('exact diagnostic caret',line)
            pending=None;marked('diagnostic-caret');continue
        if not text:marked('blank');continue
        if line==directory_line:marked('directory');continue
        if line.startswith('Run Build Command(s): '):
            assert shlex.split(line[len('Run Build Command(s): '):])==invocation
            marked('invocation');continue
        m=re.fullmatch(r'gmake\[([123])\]: (Entering|Leaving) directory \'([^\']+)\'',line)
        if m:
            assert m.group(3)==build;marked('make-directory');continue
        m=re.fullmatch(r"gmake\[[23]\]: Nothing to be done for 'CMakeFiles/([a-z0-9_]+)\.dir/build'\.",line)
        if m:
            assert m.group(1) in allowed_targets;marked('make-no-work');continue
        m=re.fullmatch(r'Dependencies file "([^"]+)" is newer than depends file "([^"]+)"\.',line)
        if m:
            obj=m.group(1)
            assert obj.endswith('.d') and obj[:-2] in objects
            stem=obj.split('.dir/',1)[0]+'.dir'
            assert m.group(2)==build+'/'+stem+'/compiler_depend.internal'
            marked('dependency-refresh');continue
        m=re.fullmatch(r'Consolidate compiler generated dependencies of target ([a-z0-9_]+)',line)
        if m:
            assert m.group(1) in allowed_targets;marked('dependency-consolidate');continue
        m=re.fullmatch(r'\[\s*(0|[1-9][0-9]{0,2})%\] (Building CXX object|Linking CXX static library|Linking CXX shared library|Linking CXX executable|Built target) (\S+)',line)
        if m:
            percent,kind,item=m.groups();assert int(percent)<=100
            if kind=='Building CXX object':assert item in objects
            elif kind=='Linking CXX static library':assert item=='libtriplebit_core.a'
            elif kind=='Linking CXX shared library':assert item=='libtriplebit_post_publish_fsync_fault.so'
            elif kind=='Linking CXX executable':assert item in targets
            else:assert item in allowed_targets
            marked('progress');continue
        m=re.fullmatch(r'(?:In file included from | +from )'+re.escape(root)+r'/([a-zA-Z0-9_./-]+):[1-9][0-9]*(?:[:,])',line)
        if m:
            assert m.group(1) in source_paths;marked('diagnostic-include');continue
        if line==root+'/tests/post_publish_fsync_fault.cpp: In function ‘int fsync(int)’:':
            assert 'tests/post_publish_fsync_fault.cpp' in source_paths;marked('diagnostic-function');continue
        if line==root+'/src/cli/main.cpp: In function ‘void {anonymous}::maintenance_progress_line(const std::string&)’:':
            assert 'src/cli/main.cpp' in source_paths;marked('diagnostic-function');continue
        m=re.fullmatch(re.escape(root)+r'/([a-zA-Z0-9_./-]+):([1-9][0-9]*):[1-9][0-9]*: warning: (.+)',line)
        if m:
            path,lineno,message=m.groups()
            assert path in warnings and path in source_paths and message==warnings[path][0],('unknown warning',line)
            pending=('source',int(lineno),warnings[path][1]);marked('diagnostic-warning');continue
        # Anything below is command argv, not a textual diagnostic. Only the
        # exact audited orchestration forms or direct absolute recipes match.
        tokens=shlex.split(line)
        if tuple(tokens) in orchestration:marked('orchestration');continue
        if tokens==[cmake,'-E','cmake_progress_start',build+'/CMakeFiles',build+'//CMakeFiles/progress.marks']:
            marked('orchestration-progress');continue
        if len(tokens)==5 and tokens[:4]==[cmake,'-E','cmake_progress_start',build+'/CMakeFiles']:
            assert re.fullmatch(r'0|[1-9][0-9]{0,2}',tokens[4]) and int(tokens[4])<=100
            marked('orchestration-progress');continue
        kind=actual_kind(tokens,compiler)
        assert kind is not None and tokens[0].startswith('/'),('unrecognized build log line',line)
        actual[kind].append(tokens);marked(kind)
    assert pending is None and categories.get('directory')==categories.get('invocation')==1
    assert sum(categories.values())==len(log)
    return actual,categories




BASE='a93144129917738d0dcc8ea0f38da1d1418734ae'
BASE_TREE='4dc5187f2115a488dff1c29fda617644b01738fe'
OLD='d9f07e96d0e9422614f5dd3d222c769992e588a3'
OLD_TREE='cf91c3465da44430695f34b25f969b3b57da78fe'
BRANCH='validation/ast-direct-emplace-matched-compile-only-20261231'
ROOT='tests/ast_public_api/'
PATHS=sorted(['.github/workflows/ast-direct-emplace-matched-compile-only.yml']+[ROOT+x for x in ('compile_verify.py','extract.py','helper.cpp','receipts.py','plan.json')])
COMPILER='/usr/bin/x86_64-linux-gnu-g++-13'
AR='/usr/bin/x86_64-linux-gnu-ar'
RANLIB='/usr/bin/x86_64-linux-gnu-ranlib'
NM='/usr/bin/x86_64-linux-gnu-nm'
READELF='/usr/bin/x86_64-linux-gnu-readelf'
FEATURE='-DTRIPLEBIT_EXPERIMENTAL_VOLATILE_QUERY_AST=1'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def blob(raw):return hashlib.sha1(('blob '+str(len(raw))+'\0').encode()+raw).hexdigest()
def git(*args):return subprocess.check_output(['git',*args])
def call(*cmd):return subprocess.check_output(list(map(str,cmd)),text=True)
def source(out):
    head=git('rev-parse','HEAD').decode().strip()
    assert head==os.environ['GITHUB_SHA'] and os.environ['GITHUB_RUN_ATTEMPT']=='1' and os.environ['GITHUB_REF']=='refs/heads/'+BRANCH and os.environ['GITHUB_JOB']=='compiler-only' and re.fullmatch(r'[1-9][0-9]*',os.environ['GITHUB_RUN_ID'])
    assert git('show','-s','--format=%P','HEAD').decode().strip()==BASE and git('rev-parse','HEAD^^{tree}').decode().strip()==BASE_TREE
    assert git('rev-parse',OLD+'^{tree}').decode().strip()==OLD_TREE and git('show','-s','--format=%P',BASE).decode().strip()==OLD
    assert not git('status','--porcelain') and sorted(git('diff','--name-only','--no-renames','HEAD^','HEAD').decode().splitlines())==PATHS
    subprocess.run(['git','diff','--check','HEAD^','HEAD'],check=True)
    assert all(Path(p).read_bytes()==git('show','HEAD^:'+p) for p in git('ls-tree','-r','--name-only','HEAD^','.github/workflows').decode().splitlines())
    assert len(git('ls-tree','-r','--name-only','HEAD^','.github/workflows').decode().splitlines())==8
    assert blob(Path('.github/workflows/ci.yml').read_bytes())=='400d60f38585b653ba43669643e69bf5716bd361'
    product=['src/cli/main.cpp','src/cli/volatile_query_ast.hpp','CMakeLists.txt']
    assert all(Path(p).read_bytes()==git('show','HEAD^:'+p) for p in product)
    assert blob(Path(product[0]).read_bytes())=='4caf0cad280f574b399c41a4a1ecca391f3f6f86'
    assert blob(Path(product[1]).read_bytes())=='dc1ce7c7f5bef0f46226ae4d9b81f68902d539e9'
    assert blob(Path(product[2]).read_bytes())=='5cb61d6c0305eb4c026b583d424b30ba3b8aa9c5'
    assert git('diff','--name-only',OLD,BASE,'--','src','include').decode().splitlines()==product[:2]
    for f in CORE:assert Path(f).read_bytes()==git('show',OLD+':'+f)
    # Use the original actual nohook CLI extraction in both static helper roles.
    # New focused diagnostic-only seams are not compiled or a CLI claim.
    old_main=git('show',OLD+':'+product[0]);old_header=git('show',OLD+':'+product[1])
    assert blob(old_main)=='109b7c7016c735a1196eb979e6797a8e26915733'
    assert blob(old_header)=='325c3261d3d80034328e2907fe59c87c8cf707b9'
    assert blob(git('show',OLD+':CMakeLists.txt'))=='7241d68bf9ddc8620cb90291fd88065bd555d3ed'
    assert Path(product[1]).read_bytes().replace(b'        ast_.emplace();\n        ast_->patterns = std::move(parsed.patterns);\n        ast_->projection = std::move(parsed.projection);',b'        Query flat;\n        flat.patterns = std::move(parsed.patterns);\n        flat.projection = std::move(parsed.projection);\n        ast_.emplace(std::move(flat));')==old_header
    slices=extract.extract(old_main,old_header,'old')
    assert slices==extract.extract(old_main,Path(product[1]).read_bytes(),'candidate')
    plan=json.loads(Path(ROOT+'plan.json').read_bytes())
    result=receipts.selftest(plan)
    assert result['synthetic_only'] is True and result['native'] is False
    (out/'pure-receiver.json').write_text(json.dumps(result,sort_keys=True)+'\n')
    proof={'kind':'ast-public-api-compile-source-v1','head':head,'parent':BASE,'parent_tree':BASE_TREE,'old':OLD,'old_tree':OLD_TREE,'tree':git('rev-parse','HEAD^{tree}').decode().strip(),'scope':'private memo with same public parse+SELECT; no CLI lifecycle or transport','source':{p:sha(Path(p)) for p in product},'changed_paths':{p:sha(Path(p)) for p in PATHS},'extraction':{k:{'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest()} for k,b in sorted(slices.items())},'native_executed':False}
    (out/'source.json').write_text(json.dumps(proof,sort_keys=True)+'\n')
def core(a):
    src,build,out=a.src,a.build,a.out
    assert a.mode in ('old','candidate') and (out/'build-pipestatus.txt').read_text()=='0\n0\n'
    cc=json.loads((out/'compile_commands.json').read_text());inv={}
    assert len(cc)==len(OBJECTS)==27
    for row,obj in zip(cc,OBJECTS):
        assert set(row)=={'directory','file','output','command'} and row['directory']==str(build) and row['output']==obj
        target,f=obj.removeprefix('CMakeFiles/').split('.dir/',1);f=f[:-2]
        assert row['file']==str(src/f)
        inc=[str(src/'include'),str(src/'src')] if target=='triplebit_core' else [str(src/'include')]
        want=[COMPILER]+['-I'+x for x in inc]+['-O3','-DNDEBUG','-std=c++20','-o',obj,'-c',str(src/f)]
        assert shlex.split(row['command'])==want,('exact nohook configured',obj)
        if target=='triplebit_core':inv[f]=want
    assert list(inv)==CORE and len(inv)==21
    actual_log,grammar=parse_build_log((out/'build.log').read_text().splitlines(),COMPILER,str(build),str(src),[],{'CMakeFiles/triplebit_core.dir/'+f+'.o' for f in CORE})
    assert len(actual_log['driver'])==21 and len(actual_log['ar'])==len(actual_log['ranlib'])==1
    actual={}
    for x in actual_log['driver']:
        argv=x.copy();assert argv[0]==COMPILER and argv.count('-c')==argv.count('-o')==1
        f=str(Path(argv[argv.index('-c')+1]).relative_to(src));outname='CMakeFiles/triplebit_core.dir/'+f+'.o'
        assert f in inv and argv.count('-MD')==argv.count('-MT')==argv.count('-MF')==1
        k=argv.index('-MD');assert k+5==argv.index('-o') and argv[k:k+5]==['-MD','-MT',outname,'-MF',outname+'.d'];argv=argv[:k]+argv[k+5:]
        assert f not in actual and argv==inv[f];actual[f]=argv
    assert actual==inv
    objects=[q for q in build.rglob('*.o')]
    assert {q.relative_to(build).as_posix() for q in objects}=={'CMakeFiles/triplebit_core.dir/'+f+'.o' for f in CORE} and len(objects)==21 and all(q.is_file() and not q.is_symlink() for q in objects)
    archive=build/'libtriplebit_core.a';members=call(AR,'t',archive).splitlines()
    assert members==[Path(f).name+'.o' for f in CORE] and len(set(members))==21 and archive.stat().st_size<=8*1024**2
    refs={};deps={};(out/'deps').mkdir()
    for f,member in zip(CORE,members):
        path=build/'CMakeFiles/triplebit_core.dir'/(f+'.o');raw=path.read_bytes()
        assert raw==subprocess.check_output([AR,'p',str(archive),member])
        refs[f]={'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw),'member':member}
        dp=path.with_suffix(path.suffix+'.d').read_bytes();saved=out/'deps'/(f+'.o.d');saved.parent.mkdir(parents=True,exist_ok=True);saved.write_bytes(dp)
        flat=dp.decode('utf8').replace('\\\n',' ').splitlines()[0];t,i=flat.split(':',1)
        assert shlex.split(t)==['CMakeFiles/triplebit_core.dir/'+f+'.o']
        locals_=[Path(x).relative_to(src) for x in shlex.split(i) if Path(x).is_relative_to(src)]
        assert Path(f) in locals_ and len(locals_)==len(set(locals_))
        deps[f]={'raw_sha256':hashlib.sha256(dp).hexdigest(),'repo_inputs':{str(x):sha(src/x) for x in sorted(locals_)}}
    links=[shlex.split(x) for x in (out/'link.txt').read_text().splitlines()]
    assert links==[[AR,'qc','libtriplebit_core.a']+['CMakeFiles/triplebit_core.dir/'+f+'.o' for f in CORE],[RANLIB,'libtriplebit_core.a']]
    assert actual_log['ar']==[links[0]] and actual_log['ranlib']==[links[1]]
    proof={'configured_count':27,'objects':refs,'members':members,'archive_sha256':sha(archive),'core_dependencies':deps,'core_invocations':inv,'actual_core_invocations':actual,'links':links,'complete_log_categories':grammar,'native':False}
    (out/'proof.json').write_text(json.dumps(proof,sort_keys=True)+'\n')
def helper(a):
    src,build,out=a.src,a.build,a.out
    archive=build/'libtriplebit_core.a';obj=build/'ast_helper.o';binary=build/'ast_api_timing';generated=build/'ast_extracted'
    raw=extract.extract((src/'src/cli/main.cpp').read_bytes(),(src/'src/cli/volatile_query_ast.hpp').read_bytes(),a.mode)
    assert {p.name for p in generated.iterdir()}==set(raw) and all((generated/k).read_bytes()==b for k,b in raw.items())
    compile_cmd=[COMPILER,'-std=c++20','-O3','-DNDEBUG','-pthread','-I'+str(src/'include'),'-I'+str(src/'src'),'-I'+str(generated),FEATURE,'-MMD','-MP','-MF',str(build/'ast_helper.d'),'-c',str(src/ROOT/'helper.cpp'),'-o',str(obj)]
    link_cmd=[COMPILER,'-pthread',str(obj),str(archive),'-lcrypto','-lpcre2-8','-o',str(binary)]
    assert json.loads((out/'helper-compile.json').read_text())==compile_cmd and json.loads((out/'helper-link.json').read_text())==link_cmd
    assert (out/'helper-build-pipestatus.txt').read_text()=='0\n0\n' and [shlex.split(x) for x in (out/'helper-build.log').read_text().splitlines()]==[compile_cmd,link_cmd]
    t,i=(build/'ast_helper.d').read_text().replace('\\\n',' ').splitlines()[0].split(':',1)
    assert shlex.split(t)==[str(obj)]
    assert set(shlex.split(i))=={str(src/ROOT/'helper.cpp'),str(src/'include/triplebit.hpp'),str(src/'src/cli/volatile_query_ast.hpp'),str(src/'src/storage/memory_session.hpp')}|{str(generated/k) for k in raw}
    assert len(shlex.split(i))==len(set(shlex.split(i)))
    expected={'CMakeFiles/triplebit_core.dir/'+f+'.o' for f in CORE}|{'ast_helper.o'}
    inventory=[q.relative_to(build).as_posix() for q in build.rglob('*.o')]
    assert len(inventory)==len(set(inventory))==len(expected) and set(inventory)==expected
    nm=call(NM,'-uC',obj);raw_nm=call(NM,'-u',obj)
    (out/'helper.nm.txt').write_text(nm);(out/'helper.nm.raw.txt').write_text(raw_nm)
    symbols=[line.split()[-1] for line in raw_nm.splitlines() if line.split()]
    assert {'read','write'}<=set(symbols)
    allowed_direct={'_Exit','_GLOBAL_OFFSET_TABLE_','_Unwind_Resume','__cxa_allocate_exception','__cxa_begin_catch','__cxa_end_catch','__cxa_free_exception','__cxa_rethrow','__cxa_throw','__cxa_atexit','__errno_location','__gxx_personality_v0','__libc_single_threaded','__stack_chk_fail','memcmp','memcpy','memmove','memset','read','strlen','write','strcmp','abort'}
    assert {x for x in symbols if not x.startswith('_Z')}<=allowed_direct,symbols
    assert not re.search(r'std::filesystem|std::thread|std::async|std::random_device|basic_(?:i|o)?fstream|triplebit::Store::(?:open|save|build_snapshot|edit_snapshot|update_snapshot|checkpoint|begin|backup|restore)',nm)
    for s in ('triplebit::Store::build(','triplebit::Store::select(','triplebit::Store::explain(','triplebit::parse_query(','triplebit::experimental::MemorySession::stage('):assert s in nm,s
    dyn=call(READELF,'-d',binary);header=call(READELF,'-h',binary);prog=call(READELF,'-lW',binary)
    (out/'elf-dynamic.txt').write_text(dyn);(out/'elf-header.txt').write_text(header);(out/'elf-program.txt').write_text(prog)
    needed=re.findall(r'\(NEEDED\).*?\[(.*?)\]',dyn)
    assert {'libcrypto.so.3','libpcre2-8.so.0','libstdc++.so.6','libc.so.6'}<=set(needed)<={'libcrypto.so.3','libpcre2-8.so.0','libstdc++.so.6','libgcc_s.so.1','libc.so.6','libm.so.6','libpthread.so.0'} and len(needed)==len(set(needed))
    assert re.search(r'Type:\s+DYN \(Position-Independent Executable file\)',header) and 'ELF64' in header and 'Advanced Micro Devices X86-64' in header and '/lib64/ld-linux-x86-64.so.2' in prog and not re.search(r'\((?:RPATH|RUNPATH)\)',dyn)
    stack=[line.split() for line in prog.splitlines() if line.strip().startswith('GNU_STACK')];assert len(stack)==1 and stack[0][-2]=='RW'
    assert obj.stat().st_size<=1024**2 and binary.stat().st_size<=4*1024**2
    dis=call('/usr/bin/x86_64-linux-gnu-objdump','-drC',obj);assert len(dis.encode())<=4*1024**2 and 'Disassembly of section' in dis
    (out/'helper.disassembly.txt').write_text(dis)
    proof={'disassembly_sha256':sha(out/'helper.disassembly.txt'),'helper_object_sha256':sha(obj),'helper_object_size':obj.stat().st_size,'binary_sha256':sha(binary),'binary_size':binary.stat().st_size,'core_archive_sha256':sha(archive),'compile':compile_cmd,'link':link_cmd,'helper_dependencies':sorted(shlex.split(i)),'direct_symbols':symbols,'needed':needed,'same_binary_runtime_modes':['OFF','ON'],'native_executed':False}
    (out/'helper-proof.json').write_text(json.dumps(proof,sort_keys=True)+'\n')
def compare(out):
    old,candidate=[json.loads((out/x/'proof.json').read_text()) for x in ('old','candidate')]
    assert set(old)==set(candidate) and all(old[k]==candidate[k] for k in old if k!='complete_log_categories'),'exact nohook 21 core objects, dependencies, archive, recipes and links'
    assert old['archive_sha256']==candidate['archive_sha256']=='e471fe44395349fea518189b4f204b9c8386295e5fca0fc45677b361ce53abde' # exact prior actual archive
    # Both raw logs were independently validated; progress/orchestration line counts
    # are recorded but not a binary identity condition.
    assert (out/'old/libtriplebit_core.a').read_bytes()==(out/'candidate/libtriplebit_core.a').read_bytes()
    hp={m:json.loads((out/m/'helper-proof.json').read_text()) for m in ('old','candidate')}
    for m,h in hp.items():
        assert h['native_executed'] is False and h['core_archive_sha256']==candidate['archive_sha256']
        assert sha(out/m/'ast_api_timing')==h['binary_sha256'] and sha(out/m/'ast_helper.o')==h['helper_object_sha256']
        assert sha(out/m/'helper.disassembly.txt')==h['disassembly_sha256']
    for k in ('compile','link','helper_dependencies','needed','core_archive_sha256'):
        assert hp['old'][k]==hp['candidate'][k],k
    # Helper symbols may differ due to direct construction; each independently closed.
    identical=(out/'old/ast_helper.o').read_bytes()==(out/'candidate/ast_helper.o').read_bytes()
    disassembly_identical=(out/'old/helper.disassembly.txt').read_bytes()==(out/'candidate/helper.disassembly.txt').read_bytes()
    binary_identical=(out/'old/ast_api_timing').read_bytes()==(out/'candidate/ast_api_timing').read_bytes()
    assert sum(p.stat().st_size for p in out.rglob('*') if p.is_file())<=28*1024**2
    (out/'pair-proof.json').write_text(json.dumps({'kind':'ast-direct-emplacement-exact-helper-static-comparison-v1','old_core_archive_identical':True,'core_objects_identical':21,'each_helper_has_runtime_modes':['OFF','ON'],'native_executed':False,'cli_transport_claim':False,'same_path_helpers':True,'old_and_candidate_on_feature_equal':True,'object_identical':identical,'disassembly_identical':disassembly_identical,'binary_identical':binary_identical,'binary_sha256':{m:h['binary_sha256'] for m,h in hp.items()},'performance_claim':False},sort_keys=True)+'\n')
def main():
    p=argparse.ArgumentParser();p.add_argument('phase',choices=['source','core','helper','compare']);p.add_argument('--src',type=Path);p.add_argument('--build',type=Path);p.add_argument('--out',type=Path,required=True);p.add_argument('--mode',choices=['old','candidate']);a=p.parse_args()
    if a.phase=='source':source(a.out)
    elif a.phase=='core':core(a)
    elif a.phase=='helper':helper(a)
    else:compare(a.out)
if __name__=='__main__':main()
