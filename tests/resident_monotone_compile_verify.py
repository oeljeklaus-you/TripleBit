"""Static-only compile pair proof. Does not execute the product or helper."""
import argparse,hashlib,json,re,shlex,subprocess
from pathlib import Path

CORE='src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp src/query/execution.cpp src/query/explore.cpp src/query/parallel/parallel_scan.cpp src/query/parallel/query_workers.cpp src/storage/storage.cpp src/storage/wal_changes.cpp src/storage/wal_dictionary.cpp src/storage/scan.cpp src/storage/snapshot.cpp src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp'.split()
T='-DTRIPLEBIT_EXPERIMENTAL_RESIDENT_MONOTONE_RANGE=1'
A='-DTRIPLEBIT_EXPERIMENTAL_RESIDENT_MONOTONE_ADAPTIVE=1'
FLAGS={'off':[],'range':[T],'adaptive':[T,A]}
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




def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def call(*cmd):return subprocess.check_output(list(map(str,cmd)),text=True)
def verify_object_inventory(records):
    expected={str(Path('CMakeFiles/triplebit_core.dir')/(f+'.o')) for f in CORE}|{'mono_helper.o'}
    assert len(expected)==22
    paths=[x['path'] for x in records]
    assert len(paths)==len(set(paths))==len(expected) and set(paths)==expected,'exact full build core21 plus sole helper object inventory'
    assert all(type(x) is dict and set(x)=={'path','regular','symlink'} and x['regular'] is True and x['symlink'] is False for x in records),'all exact objects are regular non-symlinks'

def mode(a):
    src,build,out=a.src,a.build,a.out
    assert a.compiler=='/usr/bin/x86_64-linux-gnu-g++-13' and a.ar=='/usr/bin/x86_64-linux-gnu-ar' and a.ranlib=='/usr/bin/x86_64-linux-gnu-ranlib'
    assert (out/'build-pipestatus.txt').read_text()=='0\n0\n'
    cc=json.loads((out/'compile_commands.json').read_text());inv={}
    expected_flags=FLAGS[a.mode]
    assert len(cc)==len(OBJECTS)==27
    for row,obj in zip(cc,OBJECTS):
        assert set(row)=={'directory','file','output','command'} and row['directory']==str(build) and row['output']==obj
        target,f=obj.removeprefix('CMakeFiles/').split('.dir/',1);f=f[:-2]
        assert row['file']==str(src/f)
        includes=[str(src/'include'),str(src/'src')] if target=='triplebit_core' else [str(src/'include')]
        want=[a.compiler]+['-I'+x for x in includes]+expected_flags+['-O3','-DNDEBUG','-std=c++20','-o',obj,'-c',str(src/f)]
        assert shlex.split(row['command'])==want,('exact configured',obj)
        if target=='triplebit_core':inv[f]=want
    assert list(inv)==CORE and len(inv)==21
    rawlog=(out/'build.log').read_text().splitlines()
    actual_log,grammar=parse_build_log(rawlog,a.compiler,str(build),str(src),[],{'CMakeFiles/triplebit_core.dir/'+f+'.o' for f in CORE})
    assert len(actual_log['driver'])==21 and len(actual_log['ar'])==len(actual_log['ranlib'])==1
    actual={}
    for x in actual_log['driver']:
        argv=x.copy();assert argv[0]==a.compiler and argv.count('-c')==argv.count('-o')==1
        f=str(Path(argv[argv.index('-c')+1]).relative_to(src))
        outname='CMakeFiles/triplebit_core.dir/'+f+'.o'
        assert f in inv and argv.count('-MD')==argv.count('-MT')==argv.count('-MF')==1
        k=argv.index('-MD')
        assert argv[k:k+5]==['-MD','-MT',outname,'-MF',outname+'.d'] and k+5==argv.index('-o')
        argv=argv[:k]+argv[k+5:]
        assert f not in actual and argv==inv[f]
        actual[f]=argv
    assert actual==inv
    inventory=[{'path':q.relative_to(build).as_posix(),'regular':q.is_file(),'symlink':q.is_symlink()} for q in sorted(build.rglob('*.o'))]
    (out/'object-inventory.json').write_text(json.dumps(inventory,sort_keys=True)+'\n')
    verify_object_inventory(inventory)
    archive=build/'libtriplebit_core.a';members=call(a.ar,'t',archive).splitlines()
    assert members==[Path(f).name+'.o' for f in CORE] and len(set(members))==21
    objects={};core_dependencies={}
    (out/'deps').mkdir()
    for f,member in zip(CORE,members):
        path=build/'CMakeFiles/triplebit_core.dir'/(f+'.o');raw=path.read_bytes()
        assert raw==subprocess.check_output([a.ar,'p',str(archive),member])
        objects[f]={'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw),'member':member}
        dep=path.with_suffix(path.suffix+'.d');dep_bytes=dep.read_bytes()
        saved=out/'deps'/(f+'.o.d');saved.parent.mkdir(parents=True,exist_ok=True);saved.write_bytes(dep_bytes)
        flat=dep_bytes.decode('utf-8','strict').replace('\\\n',' ').splitlines()[0]
        target,inputs=flat.split(':',1)
        assert shlex.split(target)==['CMakeFiles/triplebit_core.dir/'+f+'.o']
        local=[]
        for x in shlex.split(inputs):
            q=Path(x)
            if q.is_relative_to(src):local.append(str(q.relative_to(src)))
        assert f in local and len(local)==len(set(local))
        core_dependencies[f]={'repo_inputs':sorted(local),'raw_sha256':hashlib.sha256(dep_bytes).hexdigest()}
    links=[shlex.split(line) for line in (out/'link.txt').read_text().splitlines()]
    assert len(links)==2 and Path(links[0][0]).resolve()==Path(a.ar).resolve() and Path(links[1][0]).resolve()==Path(a.ranlib).resolve()
    assert links[0][2]=='libtriplebit_core.a' and links[0][3:]==['CMakeFiles/triplebit_core.dir/'+f+'.o' for f in CORE]
    assert links[1][1:]==['libtriplebit_core.a']
    assert links==[[a.ar,'qc','libtriplebit_core.a']+['CMakeFiles/triplebit_core.dir/'+f+'.o' for f in CORE],[a.ranlib,'libtriplebit_core.a']]
    assert actual_log['ar']==[links[0]] and actual_log['ranlib']==[links[1]]
    helper=build/'mono_helper.o';binary=build/'mono_timing'
    helper_compile=json.loads((out/'helper-compile.json').read_text())
    helper_link=json.loads((out/'helper-link.json').read_text())
    assert (out/'helper-build-pipestatus.txt').read_text()=='0\n0\n'
    actual_helper=[shlex.split(line) for line in (out/'helper-build.log').read_text().splitlines()]
    assert actual_helper==[helper_compile,helper_link],'actual helper compile/link commands'
    common=[a.compiler,'-std=c++20','-O3','-DNDEBUG','-pthread','-I'+str(src/'include')]
    assert helper_compile==common+['-MMD','-MP','-MF',str(build/'mono_helper.d'),'-c',str(src/'tests/resident_monotone_timing.cpp'),'-o',str(helper)]
    assert helper_link==[a.compiler,'-pthread',str(helper),str(archive),'-lcrypto','-lpcre2-8','-o',str(binary)]
    # -MMD -MP creates one primary dependency record, then phony targets.
    deps=(build/'mono_helper.d').read_text().replace('\\\n',' ').splitlines()[0]
    target,inputs=deps.split(':',1)
    assert shlex.split(target)==[str(helper)]
    assert set(shlex.split(inputs))=={str(src/'tests/resident_monotone_timing.cpp'),str(src/'include/triplebit.hpp')}
    nm=call(a.nm,'-uC',helper);(out/'helper.nm.txt').write_text(nm)
    raw_nm=call(a.nm,'-u',helper);(out/'helper.nm.raw.txt').write_text(raw_nm)
    symbols=[line.split()[-1] for line in raw_nm.splitlines() if line.split()]
    direct={'read','write','_Exit'}
    assert direct<=set(symbols)
    allowed_direct={'_Exit','_GLOBAL_OFFSET_TABLE_','_Unwind_Resume','__cxa_allocate_exception','__cxa_begin_catch','__cxa_end_catch','__cxa_free_exception','__cxa_rethrow','__cxa_throw','__cxa_atexit','__errno_location','__gxx_personality_v0','__libc_single_threaded','__stack_chk_fail','memcmp','memcpy','memmove','memset','read','strlen','write','strcmp','abort'}
    assert {x for x in symbols if not x.startswith('_Z')}<=allowed_direct,symbols
    banned=re.compile(r'^(?:open(?:64|at|at64)?|creat(?:64)?|close|fopen(?:64)?|fdopen|freopen|fclose|dup(?:2|3)?|pipe(?:2)?|socket(?:pair)?|connect|accept(?:4)?|bind|listen|fork|vfork|exec\w*|spawn\w*|system|popen|mkstemp\w*|mkdtemp|tmpfile\w*|mkdir\w*|unlink\w*|rename\w*|stat\w*|lstat\w*|fstat\w*|readlink\w*|getpid|mmap\w*|munmap|dlopen|fcntl\w*|ioctl|opendir|closedir|chmod\w*|chown\w*|truncate\w*|ftruncate\w*|pread\w*|pwrite\w*|lseek\w*|fsync|fdatasync)(?:@.*)?$')
    assert not any(banned.fullmatch(x) for x in symbols),symbols
    assert not re.search(r'std::filesystem|std::thread|std::async|basic_(?:i|o)?fstream|triplebit::Store::(?:open|save|build_snapshot|edit_snapshot|update_snapshot|checkpoint|begin|backup|restore)',nm)
    for symbol in ('triplebit::Store::build(','triplebit::Store::select(','triplebit::Store::explain(','triplebit::Store::profile(','triplebit::parse_query('):
        assert symbol in nm,symbol
    # Linked core includes disk-capable code; this is only a direct helper-object
    # symbol proof. Runtime still requires the independently enforced original guard.
    dyn=call(a.readelf,'-d',binary);header=call(a.readelf,'-h',binary);prog=call(a.readelf,'-l',binary)
    (out/'elf-dynamic.txt').write_text(dyn);(out/'elf-header.txt').write_text(header);(out/'elf-program.txt').write_text(prog)
    needed=re.findall(r'\(NEEDED\).*?\[(.*?)\]',dyn)
    allowed_libs={'libcrypto.so.3','libpcre2-8.so.0','libstdc++.so.6','libgcc_s.so.1','libc.so.6','libm.so.6','libpthread.so.0'}
    assert {'libcrypto.so.3','libpcre2-8.so.0','libstdc++.so.6','libc.so.6'}<=set(needed)<=allowed_libs and len(set(needed))==len(needed)
    assert 'ELF64' in header and 'Advanced Micro Devices X86-64' in header and '/lib64/ld-linux-x86-64.so.2' in prog
    assert not re.search(r'\((?:RPATH|RUNPATH)\)',dyn)
    assert re.search(r'Type:\s+DYN \(Position-Independent Executable file\)',header)
    wide=call(a.readelf,'-lW',binary);(out/'elf-program-wide.txt').write_text(wide)
    stack=[line.split() for line in wide.splitlines() if line.strip().startswith('GNU_STACK')]
    assert len(stack)==1 and stack[0][-2]=='RW',stack
    proof=dict(configured_count=27,complete_core_log_categories=grammar,objects=objects,archive_sha256=sha(archive),members=members,core_invocations=inv,actual_core_invocations=actual,core_dependencies=core_dependencies,archive_links=links,
               helper_sha256=sha(helper),helper_bytes=helper.stat().st_size,helper_compile=helper_compile,helper_link=helper_link,
               helper_dependencies=sorted(shlex.split(inputs)),helper_undefined=symbols,helper_nm_sha256=sha(out/'helper.nm.txt'),
               binary_sha256=sha(binary),binary_bytes=binary.stat().st_size,needed=needed)
    (out/'proof.json').write_text(json.dumps(proof,sort_keys=True)+'\n')
    print('MONO_COMPILE_ONLY_STATIC_EXACT',a.mode,proof['archive_sha256'],proof['helper_sha256'],proof['binary_sha256'])

def compare(root):
    proofs={m:json.loads((root/m/'proof.json').read_text()) for m in FLAGS}
    expected={('off','range'):{'src/query/execution.cpp','src/storage/scan.cpp'},
              ('range','adaptive'):{'src/query/execution.cpp'},
              ('off','adaptive'):{'src/query/execution.cpp','src/storage/scan.cpp'}}
    deltas={}
    for (l,r),want in expected.items():
        left,right=proofs[l],proofs[r]
        changed={f for f in CORE if left['objects'][f]!=right['objects'][f]}
        assert changed==want,(l,r,changed)
        for f in CORE:
            assert left['core_dependencies'][f]==right['core_dependencies'][f]
            for key in ('core_invocations','actual_core_invocations'):
                assert [x for x in left[key][f] if x not in (T,A)]==[x for x in right[key][f] if x not in (T,A)]
                assert [x for x in left[key][f] if x in (T,A)]==FLAGS[l]
                assert [x for x in right[key][f] if x in (T,A)]==FLAGS[r]
        for key in ('members','archive_links','helper_sha256','helper_bytes','helper_compile','helper_link','helper_dependencies','helper_undefined','helper_nm_sha256','needed'):
            assert left[key]==right[key],(l,r,key)
        assert left['archive_sha256']!=right['archive_sha256'] and left['binary_sha256']!=right['binary_sha256']
        deltas[l+'__'+r]=sorted(changed)
    for label,proof in proofs.items():
        d=root/label
        assert sha(d/'libtriplebit_core.a')==proof['archive_sha256'] and (d/'libtriplebit_core.a').stat().st_size<=8*1024**2
        assert sha(d/'mono_helper.o')==proof['helper_sha256'] and (d/'mono_helper.o').stat().st_size<=1024**2
        assert sha(d/'mono_timing')==proof['binary_sha256'] and (d/'mono_timing').stat().st_size<=4*1024**2
    packet={'resident_monotone_exact_mode_delta':True,'modes':FLAGS,'nohook':True,'helper_identical':True,'old_off_binary_equivalence_claim':False,'changed_core_by_comparison':deltas,'native_execution':False}
    (root/'triplet-proof.json').write_text(json.dumps(packet,sort_keys=True)+'\n')
    assert sum(p.stat().st_size for p in root.rglob('*') if p.is_file())<=28*1024**2,'unchanged bounded compile artifact transport'
    print('MONO_COMPILE_TRIPLET_EXACT OFF RANGE ADAPTIVE; helper equal; exact deltas; no native')
def main():
    p=argparse.ArgumentParser();p.add_argument('phase',choices=['mode','compare'])
    p.add_argument('--src',type=Path);p.add_argument('--build',type=Path);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--mode',choices=list(FLAGS))
    for n in ('compiler','ar','ranlib','nm','readelf'):p.add_argument('--'+n)
    a=p.parse_args()
    if a.phase=='compare':compare(a.out)
    else:mode(a)
if __name__=='__main__':main()
