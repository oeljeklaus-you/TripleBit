"""Compiler-only fixed public Store helper; never launch any generated executable."""
import hashlib,json,os,re,shlex,shutil,subprocess,tarfile
from pathlib import Path
import uniprot_static_section_witness as section
BRANCH='validation/uniprot-j2-pair-build-only-v2-20261231'
BASE='31f0396dec210999e364791f17ea14d15220bd72'
TREE='5c3357f51e8e04a24d7afc6478ea899c6f3d2315'
MAIN='c488ccf8c06819e51d739878225f368909c0ad56'
MAIN_TREE='109d22dd74be764bb604a05f738b98ec49ecacb1'
OLD_BRANCH='validation/resident-analyzed-build-full-linux-20261231'
HELPER='tests/uniprot_j2.cpp'
RECEIPT='tests/uniprot_j2_receipts.py'
ON_RECEIPT='tests/uniprot_fixed_db_receipts.py';OFF_RECEIPT='tests/uniprot_fixed_db_off_receipts.py';CAPTURE_MODEL='tests/uniprot_j2_capture_model.py'
MODEL='tests/uniprot_fixed_ref_model.py'
SECTION='tests/uniprot_static_section_witness.py'
GATE='tests/uniprot_j2_source.json'
SCRIPT='tests/uniprot_j2_build.py'
WORKFLOW='.github/workflows/uniprot-j2-pair-build-only.yml'
CORE='src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp src/query/execution.cpp src/query/explore.cpp src/query/parallel/parallel_scan.cpp src/query/parallel/query_workers.cpp src/storage/storage.cpp src/storage/wal_changes.cpp src/storage/wal_dictionary.cpp src/storage/scan.cpp src/storage/snapshot.cpp src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp'.split()
COMPILER='/usr/bin/x86_64-linux-gnu-g++-13'
AR='/usr/bin/x86_64-linux-gnu-ar';RANLIB='/usr/bin/x86_64-linux-gnu-ranlib'
TOOLS={COMPILER:'1353e9bdd29a7295c7226bf6c63abccce056d8cac31f112e5cdbecc3f28c2769',AR:'b915d4505160f07a77be56ae2a8d50b9df4a4a8b2875c81fc00ec79470054eac',RANLIB:'0593498945113466892cff38f6a2b5b63357579202cc1ddcc3d230f5872200a8','/usr/bin/x86_64-linux-gnu-nm':'2d9ac0fb1f41351fcb82b6b50ed16fd1ff96cc75fca505f89691eafec3548784','/usr/bin/x86_64-linux-gnu-readelf':'b48f244581a13e9dc20f2a4760a3e4236e9752e251553b6b33e566809fd469c9'}
NM='/usr/bin/x86_64-linux-gnu-nm';READELF='/usr/bin/x86_64-linux-gnu-readelf'
LIBS=['/usr/lib/x86_64-linux-gnu/libpcre2-8.so','/usr/lib/x86_64-linux-gnu/libcrypto.so']
NEEDED={'libpcre2-8.so.0','libcrypto.so.3','libstdc++.so.6','libm.so.6','libgcc_s.so.1','libc.so.6'}
MEMBER_CAP=16*1024*1024;TOTAL_CAP=32*1024*1024;TEXT_CAP=2_000_000
# Direct helper symbol allowlist is closed for C ABI and scoped public C++ methods.
# Unknown actual symbols fail; core may use additional ordinary APIs, only the
# fixed helper direct references are constrained here.
GATE_IO={'read','write','fcntl','fstat','lseek','close'}
C_RUNTIME={'_GLOBAL_OFFSET_TABLE_','_Unwind_Resume','__errno_location','__gxx_personality_v0','__dso_handle','__cxa_atexit','__cxa_allocate_exception','__cxa_free_exception','__cxa_throw','__cxa_begin_catch','__cxa_end_catch','__cxa_rethrow','__cxa_pure_virtual','__cxa_guard_acquire','__cxa_guard_release','__cxa_guard_abort','__cxa_bad_cast','__stack_chk_fail','__libc_single_threaded','memcmp','memcpy','__memcpy_chk','memmove','memset','strlen','strcmp','strncmp','memchr','abort'}
CXX_PREFIXES=('std::ios_base::','std::basic_ios<','std::basic_streambuf<','std::basic_istream<','std::istream::','std::basic_ostream<','std::ostream::','std::__cxx11::basic_string<','std::string::','std::basic_string_view<','std::allocator<','std::basic_string<','std::locale::','std::ctype<char>','std::ctype_base::','std::__throw_','std::runtime_error','std::logic_error','std::length_error','std::bad_cast','std::exception','std::bad_alloc','std::bad_array_new_length','std::bad_function_call','std::vector<','std::_Sp_counted_base<','std::terminate()','std::uncaught_exception()','std::uncaught_exceptions()','std::use_facet<std::ctype<char>','std::use_facet<std::num_put<','std::__cxx11::basic_istringstream<','std::__cxx11::basic_stringbuf<','std::basic_istringstream<','std::basic_stringbuf<')
DENIED=('filesystem','filebuf','ifstream','ofstream','fstream','thread','pthread','future','async','mutex','condition_variable','semaphore','socket','connect(','spawn','fork(','exec(','system(','popen','fopen','fclose','open(','close(','dup(','pipe(','fcntl','getenv','dlopen','dlsym','random_device','clock','chrono','exit(')
def need(x,why):
    if not x:raise ValueError(why)
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def file_info(p):
    need(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<=MEMBER_CAP,'bounded regular static product witness')
    b=p.read_bytes();return {'bytes':len(b),'sha256':sha(b)}
def checked(args,cwd=None,timeout=120):return subprocess.check_output([str(x) for x in args],cwd=cwd,timeout=timeout)
def git(*args):return checked(['git',*args]).decode().strip()
def tool(path):
    q=Path(path).resolve(strict=True)
    return {'path':str(q),'sha256':sha(q.read_bytes()),'version':checked([q,'--version']).decode().splitlines()[0]}
def classify(raw,dem):
    if raw in GATE_IO:return 'fixed-gate-io'
    if raw in C_RUNTIME:return 'cxx-runtime'
    if dem=='std::chrono::_V2::steady_clock::now()':return 'fixed-steady-clock'
    need(not any(x in dem.lower() for x in DENIED),'forbidden direct helper symbol '+dem)
    if re.match(r'^triplebit::Store::(build_analyzed|build|select|size|explain)\(',dem):return 'public-store:'+dem.split('Store::',1)[1].split('(',1)[0]
    if dem.startswith('triplebit::parse_query('):return 'public-parse-query'
    if dem=='std::nothrow':return 'cxx-allocation'
    if dem.startswith(('operator new(','operator new[](','operator delete(','operator delete[](')):return 'cxx-allocation'
    for pre in ('typeinfo for ','typeinfo name for ','vtable for ','VTT for ','construction vtable for '):
        if dem.startswith(pre):
            d=dem[len(pre):]
            need(d in ('__cxxabiv1::__class_type_info','__cxxabiv1::__si_class_type_info','__cxxabiv1::__vmi_class_type_info') or d.startswith(CXX_PREFIXES),'unreviewed helper RTTI '+d)
            return 'cxx-rtti'
    if dem.startswith(CXX_PREFIXES):return 'cxx-runtime'
    raise ValueError('unreviewed direct helper symbol '+raw+' '+dem)
def symbols(path,mode):
    raw=checked([NM,'-u','--format=posix',path]);need(0<len(raw)<=65536,'bounded direct helper symbols')
    rows=[]
    for line in raw.decode('ascii').splitlines():
        m=re.fullmatch(r'(\S+) ([Uwv])\s*',line);need(m is not None,'exact raw undefined symbol grammar')
        n,t=m.groups();dem=checked(['/usr/bin/c++filt',n]).decode().strip()
        rows.append({'raw':n,'type':t,'demangled':dem,'category':classify(n,dem)})
    need(len({r['raw'] for r in rows})==len(rows) and GATE_IO<={r['raw'] for r in rows},'actual exact required gate IO and unique symbols')
    need({r['category'] for r in rows if r['category'].startswith('public-')}=={'public-store:'+('build_analyzed' if mode else 'build'),'public-store:select','public-store:size','public-store:explain','public-parse-query'} and sum(r['category']=='fixed-steady-clock' for r in rows)==1,'actual genuine public APIs only')
    return raw,rows
def dynamic_inventory(raw):
    need(not re.search(r'\((?:RPATH|RUNPATH)\)',raw),'no RPATH/RUNPATH')
    n=re.findall(r'\(NEEDED\)\s+Shared library: \[([^\]]+)\]',raw)
    need(len(n)==len(NEEDED) and set(n)==NEEDED,'exact expected product dependency inventory');return n
def stack_inventory(raw):
    entries=[]
    for row in raw.decode('utf-8').splitlines():
        parts=row.rsplit('\t',2);need(len(parts)==3 and parts[1].isdigit() and parts[2] in ('static','dynamic,bounded'),'bounded actual helper frame class')
        n=int(parts[1]);need(0<n<=32*1024,'bounded per-frame helper stack')
        entries.append({'function':parts[0],'bytes':n,'kind':parts[2]})
    need(entries and sum(r['bytes'] for r in entries)<=128*1024,'bounded helper frame inventory (not entire product stack)')
    return entries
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
def configured_inventory(rows,src,build):
    need(type(rows) is list and len(rows)==len(OBJECTS)==27,'exact configured count')
    configured={};core={}
    for row,obj in zip(rows,OBJECTS):
        need(type(row) is dict and set(row)=={'directory','file','output','command'} and row['directory']==str(build) and row['output']==obj,'exact ordered configured target identity')
        target,f=obj.removeprefix('CMakeFiles/').split('.dir/',1);f=f[:-2]
        need(row['file']==str(src/f),'exact configured source ownership')
        includes=[str(src/'include'),str(src/'src')] if target=='triplebit_core' else [str(src/'include')]
        want=[COMPILER]+['-I'+x for x in includes]+['-O3','-DNDEBUG','-std=c++20','-o',obj,'-c',str(src/f)]
        need(shlex.split(row['command'])==want,'exact no-macro configured argv '+obj)
        configured[obj]=want
        if target=='triplebit_core':core[f]=want
    need(list(core)==CORE and len(configured)==27,'exact configured ordered core21')
    return configured,core
def core_log_inventory(raw,core,links,build,src):
    need(type(raw) is bytes and 0<len(raw)<=TEXT_CAP,'bounded complete actual verbose compiler log')
    log=raw.decode('utf-8','strict').splitlines()
    actual,grammar=parse_build_log(log,COMPILER,str(build),str(src),[],{'CMakeFiles/triplebit_core.dir/'+n+'.o' for n in CORE})
    need(len(actual['driver'])==21 and len(actual['ar'])==len(actual['ranlib'])==1,'exact actual driver/archive command counts')
    normalized={}
    for argv in actual['driver']:
        need(argv[0]==COMPILER and argv.count('-c')==argv.count('-o')==1,'exact actual compiler/target')
        f=Path(argv[argv.index('-c')+1]).relative_to(src).as_posix();outname='CMakeFiles/triplebit_core.dir/'+f+'.o'
        need(f in core and f not in normalized and all(argv.count(a)==1 for a in ('-MD','-MT','-MF')),'exact unique actual dependency flags')
        i=argv.index('-MD')
        need(argv[i:i+5]==['-MD','-MT',outname,'-MF',outname+'.d'],'exact actual dependency recipe')
        recipe=argv[:i]+argv[i+5:]
        need(recipe==core[f],'exact configured vs actual compiler argv');normalized[f]=recipe
    need(normalized==core and actual['ar']==[links[0]] and actual['ranlib']==[links[1]],'exact actual core21 and ordered archive recipes')
    return {'actual_core_driver_rows':actual['driver'],'actual_archive_rows':[actual['ar'][0],actual['ranlib'][0]],'closed_grammar_counts':grammar}
def models():
    for x in GATE_IO:assert classify(x,x)=='fixed-gate-io'
    for x in ('open','openat','socket','syscall','fork','execve','dup','pread','clock_gettime','nanosleep','pthread_create','fopen','getenv','__strcpy_chk'):
        try:classify(x,x)
        except ValueError:pass
        else:raise AssertionError(x)
    assert classify('x','triplebit::Store::build()')=='public-store:build'
    assert classify('x','triplebit::Store::build_analyzed()')=='public-store:build_analyzed'
    assert classify('x','std::chrono::_V2::steady_clock::now()')=='fixed-steady-clock'
    for x in ('triplebit::Store::open()','std::filesystem::create_directory()','std::thread::thread()','std::chrono::_V2::system_clock::now()'):
        try:classify('x',x)
        except ValueError:pass
        else:raise AssertionError(x)
    assert stack_inventory(b'f\t128\tstatic\n')
    for x in (b'f\t1\tdynamic\n',b'f\t32769\tstatic\n',b'f\t128\tunknown\n',b'f\t32768\tstatic\n'*5):
        try:stack_inventory(x)
        except ValueError:pass
        else:raise AssertionError(x)
    src=Path('/proof/work/source');build=src.parent/'build'
    rows=[]
    for o in OBJECTS:
        target,f=o.removeprefix('CMakeFiles/').split('.dir/',1);f=f[:-2]
        inc=[str(src/'include'),str(src/'src')] if target=='triplebit_core' else [str(src/'include')]
        args=[COMPILER]+['-I'+n for n in inc]+['-O3','-DNDEBUG','-std=c++20','-o',o,'-c',str(src/f)]
        rows.append({'directory':str(build),'file':str(src/f),'output':o,'command':shlex.join(args)})
    _,core=configured_inventory(rows,src,build)
    import copy
    for mode in range(6):
        bad=copy.deepcopy(rows)
        if mode==0:bad[-1]['output']='CMakeFiles/foreign.dir/foreign.cpp.o'
        elif mode==1:bad[-1]['command']+=' -std=c++23'
        elif mode==2:bad[0]['command']+=' -I/foreign'
        elif mode==3:bad[0]['command']+=' -DOTHER=1'
        elif mode==4:bad[-1]['file']='/foreign/extra.cpp'
        else:bad[-1],bad[-2]=bad[-2],bad[-1]
        try:configured_inventory(bad,src,build)
        except (ValueError,AssertionError):pass
        else:raise AssertionError('foreign or altered configured recipe accepted')
    links=[[AR,'qc','libtriplebit_core.a']+['CMakeFiles/triplebit_core.dir/'+n+'.o' for n in CORE],[RANLIB,'libtriplebit_core.a']]
    cmds=[]
    for a in core.values():
        i=a.index('-o');o=a[i+1];cmds.append(a[:i]+['-MD','-MT',o,'-MF',o+'.d']+a[i:])
    raw=('Change Dir: '+repr(str(build))+'\nRun Build Command(s): /usr/local/bin/cmake -E env VERBOSE=1 /usr/bin/gmake -f Makefile -j2 triplebit_core\n'+'\n'.join(shlex.join(a) for a in cmds+links)+'\n').encode()
    assert len(core_log_inventory(raw,core,links,build,src)['actual_core_driver_rows'])==21
    duplicate=shlex.join(cmds[0]).encode()
    mutants=(raw.replace(b'-O3',b'-O2',1),raw.replace(b'.o.d',b'.wrong.d',1),raw+duplicate+b'\n',raw.replace(AR.encode(),b'/foreign/ar',1),raw+b'env '+duplicate+b'\n',raw+b'cd /proof/work/build && /usr/bin/env '+duplicate+b'\n',raw+b'ar q extra.a extra.o\n',raw+b'/usr/bin/g++ -o extra.o -c extra.cpp\n',raw+b'# hidden command\n',raw+b'bash -c true\n',raw+b'cmake -E env anything\n')
    for bad in mutants:
        try:core_log_inventory(bad,core,links,build,src)
        except (ValueError,AssertionError):pass
        else:raise AssertionError('bad actual command accepted')
    print('pure 6 gate positive/18 prohibited,4 stack +6 configured +11 closed actual log negatives; no compiler')

def main():
    root=Path.cwd().resolve()
    need(os.environ['GITHUB_REF']=='refs/heads/'+BRANCH and os.environ['GITHUB_RUN_ATTEMPT']=='1' and os.environ['GITHUB_EVENT_NAME']=='push' and os.environ['RUNNER_OS']=='Linux' and os.environ.get('LC_ALL')=='C.UTF-8','exact first compile-only branch')
    head=git('rev-parse','HEAD');need(head==os.environ['GITHUB_SHA'] and git('show','-s','--format=%P','HEAD')==BASE and git('rev-parse',BASE+'^{tree}')==TREE and git('rev-parse',BASE+'^')==MAIN and git('rev-parse',MAIN+'^{tree}')==MAIN_TREE,'exact qualified analyzed lineage')
    need(not git('status','--porcelain') and set(git('diff','--name-only','HEAD^','HEAD').splitlines())=={'.github/workflows/ci.yml',WORKFLOW,HELPER,RECEIPT,ON_RECEIPT,OFF_RECEIPT,CAPTURE_MODEL,MODEL,SECTION,GATE,SCRIPT},'exact eleven validation-only paths')
    checked(['git','diff','--check','HEAD^','HEAD'])
    old=checked(['git','show',BASE+':.github/workflows/ci.yml']);line=('branches-ignore: ['+OLD_BRANCH+']').encode()
    need(old.count(line)==1 and (root/'.github/workflows/ci.yml').read_bytes()==old.replace(line,('branches-ignore: ['+OLD_BRANCH+', '+BRANCH+']').encode()),'only exact branch exclusion')
    gate=json.loads((root/GATE).read_bytes());need(gate['analyzed_source']['head']==BASE and gate['analyzed_source']['tree']==TREE and gate['analyzed_source']['run']==52798135819 and gate['analyzed_source']['provider_all_success'] is True and gate['prior_real_dc_actual']['proof_sha256']=='6adb9526cefc78e53ca31339b25c417d99932d30e183855862915564d803139e' and not any(gate[k] for k in ('native_executed','real_data_used','performance_claim')),'exact previous independent byte witness and source qualification')
    need(gate['kind']=='fixed-uniprot-j2-matched-compiler-only-v1' and gate['build_mode']=='matched-ordinary-analyzed-helper-only' and gate['prior_ordinary_actual']['proof_sha256']=='06bd6747437f12d921c160eccb078a4196c41793e279698b7a4d7dd26645c8db' and gate['prior_ordinary_static']['proof_sha256']=='2d9ec40b450f74e8fb5cbdeb2207a33466877092729d1f90a7b633d0204d2d3e' and gate['prior_analyzed_actual']['proof_sha256']=='d07cf9a7f10fe231085cedba8da6de7a32a0ed911b5fdd9d735ca3202972bc0d' and gate['prior_analyzed_static']['proof_sha256']=='ea4a27fdd7fd5af8f531dbaca4b4d862fd2a5a512d0012a50a954631d86f0286','exact separate prior ordinary and analyzed actual correctness and static evidence')
    meta=gate['reference']['fixed_query_meta'];rawmeta=(json.dumps(meta,sort_keys=True,indent=2)+'\n').encode()
    need(sha(rawmeta)==gate['reference']['query_meta_sha256']=='d8b332588ab6744165ac5871beb525b8764f84d90bafb2c86acce9e52ef94b7c' and [q['exact_count'] for q in meta]==[91174,6990,8,6841,6990,23811,8569,592,11922,0],'exact prior independent source metadata')
    helper_text=(root/HELPER).read_text()
    need(all(json.dumps(q['query'],ensure_ascii=True) in helper_text and q['sorted_bag_sha256_length_prefix'] in helper_text for q in meta),'exact original fixed query shapes and prior reference digests')
    need(helper_text.count('Store::build(input)')==1 and helper_text.count('Store::build_analyzed(input,8)')==1 and 'TB_DB_OFF_CORRECTNESS_PASS_V1 count=91174' in helper_text and 'TB_DB_J2_TIMING_COMPLETE_V1' in helper_text,'exact public ordinary API and distinct OFF marker')
    for k in ('CXXFLAGS','CPPFLAGS','CFLAGS','LDFLAGS'):os.environ.pop(k,None)
    tools={n:tool(n) for n in TOOLS};need(all(tools[n]['path']==n and tools[n]['sha256']==v for n,v in TOOLS.items()),'exact previously reviewed compiler/binutils bytes')
    cxxfilt=tool('/usr/bin/c++filt')
    work=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)/'uniprot-j2-compiler';out=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)/'uniprot-j2-pair-build-only'
    need(not work.exists() and not out.exists(),'fresh static scopes');work.mkdir();out.mkdir()
    src=work/'source';src.mkdir();tar=work/'source.tar';tar.write_bytes(checked(['git','archive','--format=tar','HEAD'],timeout=120))
    with tarfile.open(tar) as f:
        members=f.getmembers();need(len({m.name for m in members})==len(members),'unique source archive')
        for m in members:
            p=Path(m.name);need(not p.is_absolute() and '..' not in p.parts and (m.isfile() or m.isdir()),'safe exact source archive')
        f.extractall(src,filter='data')
    tar.unlink()
    pins={}
    for n in [*CORE,'include/triplebit.hpp','src/storage/graph.hpp','CMakeLists.txt']:
        h=git('rev-parse',BASE+':'+n);need(blob((src/n).read_bytes())==h==git('rev-parse','HEAD:'+n),'exact source unchanged');pins[n]=h
    for n in (HELPER,RECEIPT,ON_RECEIPT,OFF_RECEIPT,CAPTURE_MODEL,MODEL,SECTION,GATE,SCRIPT,WORKFLOW):need((src/n).read_bytes()==(root/n).read_bytes(),'exact reviewed helper bytes')
    build=work/'build'
    conf=['cmake','-S',str(src),'-B',str(build),'-G','Unix Makefiles','-DBUILD_TESTING=OFF','-DBUILD_SHARED_LIBS=OFF','-DTRIPLEBIT_INSTALL_MEMORY_EXPLORER=OFF','-DCMAKE_BUILD_TYPE=Release','-DCMAKE_EXPORT_COMPILE_COMMANDS=ON',f'-DCMAKE_CXX_COMPILER={COMPILER}',f'-DCMAKE_AR={AR}',f'-DCMAKE_RANLIB={RANLIB}','-DCMAKE_CXX_COMPILER_LAUNCHER=','-DCMAKE_EXE_LINKER_FLAGS=','-DTRIPLEBIT_EXPERIMENTAL_PHYSICAL_ORDERED_PAIR=OFF','-DCMAKE_CXX_FLAGS=']
    with (out/'compiler.log').open('wb') as log:
        with (out/'configure.log').open('wb') as configlog:
            subprocess.run(conf,stdout=configlog,stderr=subprocess.STDOUT,check=True,timeout=120)
        rows=json.loads((build/'compile_commands.json').read_bytes())
        configured,core=configured_inventory(rows,src,build)
        subprocess.run(['cmake','--build',str(build),'--parallel','2','--target','triplebit_core','--verbose'],stdout=log,stderr=subprocess.STDOUT,check=True,timeout=900)
        archive=build/'libtriplebit_core.a'
        objs={};names=checked([AR,'t',archive]).decode().splitlines();need(names==[Path(n).name+'.o' for n in CORE],'exact archive ordering')
        for n,m in zip(CORE,names):
            q=build/'CMakeFiles/triplebit_core.dir'/(n+'.o');data=q.read_bytes()
            need(data==checked([AR,'p',archive,m]),'actual raw archive member identity')
            deps=Path(str(q)+'.d');need(deps.is_file() and not deps.is_symlink(),'actual core dependency file')
            deptext=deps.read_text().replace('\\\n',' ');lhs,rhs=deptext.split(':',1);need((build/shlex.split(lhs)[0]).resolve()==q,'exact core dependency target')
            paths=[(build/v).resolve() for v in shlex.split(rhs)];need(src/n in paths and len(set(paths))==len(paths),'exact source-bearing dependencies')
            repo={str(v.relative_to(src)):blob(v.read_bytes()) for v in paths if v.is_relative_to(src)}
            need(all(git('rev-parse',BASE+':'+k)==h for k,h in repo.items()),'exact unchanged core repo dependencies')
            need(all(v.is_relative_to(src) or str(v).startswith(('/usr/include/','/usr/lib/','/usr/lib/gcc/')) for v in paths),'bounded core dependency scope')
            objs[n]={'member':m,'bytes':len(data),'sha256':sha(data),'dependency_sha256':sha(deps.read_bytes()),'repo_dependencies':repo}
        need({k:{n:v[n] for n in ('bytes','sha256','member','repo_dependencies')} for k,v in objs.items()}==gate['prior_analyzed_static']['core_objects'] and file_info(archive)==gate['prior_analyzed_static']['archive'],'exact old analyzed actual core21 objects and archive byte identity')
        actual_objects={x.relative_to(build).as_posix() for x in (build/'CMakeFiles').rglob('*.o') if x.is_file()}
        need(actual_objects=={'CMakeFiles/triplebit_core.dir/'+n+'.o' for n in CORE},'only21 actual core objects')
        links=[shlex.split(x) for x in (build/'CMakeFiles/triplebit_core.dir/link.txt').read_text().splitlines()]
        need(links==[[AR,'qc','libtriplebit_core.a']+['CMakeFiles/triplebit_core.dir/'+n+'.o' for n in CORE],[RANLIB,'libtriplebit_core.a']],'exact ar/ranlib ordered recipe')
        log.flush();actual_log=core_log_inventory((out/'compiler.log').read_bytes(),core,links,build,src)
        # Build exactly two helper-only modes against one byte-identical product archive; never execute either.
        pair={}
        for mode in (0,1):
            name='off' if mode==0 else 'on';obj=build/(name+'.o');dep=build/(name+'.d');exe=build/('uniprot-j2-'+name)
            hcmd=[COMPILER,'-O3','-DNDEBUG','-std=c++20','-fPIE','-fstack-protector-strong','-D_FORTIFY_SOURCE=2','-fstack-usage','-DTB_FIXED_DB_TIMING_ANALYZED='+str(mode),'-I'+str(src/'include'),'-MD','-MF',str(dep),'-c',str(src/HELPER),'-o',str(obj)]
            recipe=[COMPILER,'-O3','-DNDEBUG','-pie','-Wl,-z,noexecstack',str(obj),'-o',str(exe),str(archive),*LIBS]
            with (out/(name+'-helper-build.log')).open('xb') as hlog:
                for command in (hcmd,recipe):
                    hlog.write((shlex.join(command)+'\n').encode());hlog.flush()
                    subprocess.run(command,cwd=build,stdout=hlog,stderr=subprocess.STDOUT,check=True,timeout=120)
            need([shlex.split(x) for x in (out/(name+'-helper-build.log')).read_text().splitlines()]==[hcmd,recipe],'exact helper compiler/link rows and no extra diagnostics')
            flat=dep.read_text().replace('\\\n',' ');lhs,rhs=flat.split(':',1)
            need((build/shlex.split(lhs)[0]).resolve()==obj,'exact helper dependency target')
            paths=[(build/v).resolve() for v in shlex.split(rhs)]
            need(len(paths)==len(set(paths)) and {str(v.relative_to(src)) for v in paths if v.is_relative_to(src)}=={HELPER,'include/triplebit.hpp'} and all(v.is_relative_to(src) or str(v).startswith(('/usr/include/','/usr/lib/','/usr/lib/gcc/')) for v in paths),'exact public helper repo deps')
            nm,sym=symbols(obj,mode)
            sec=section.verify(obj.read_bytes());need(sec['exec_sections'] and sec['relocations'],'actual full object section and relocation proof')
            su=build/(name+'.su');stack=stack_inventory(su.read_bytes())
            hdr=checked([READELF,'-h','-W','-l',exe]).decode();dyn=checked([READELF,'-d',exe]).decode()
            need('ELF64' in hdr and 'Advanced Micro Devices X86-64' in hdr and re.search(r'Type:\s+DYN \(Position-Independent Executable file\)',hdr) and '[Requesting program interpreter: /lib64/ld-linux-x86-64.so.2]' in hdr,'exact ELF64 x86-64 PIE loader')
            stacklines=[r for r in hdr.splitlines() if r.strip().startswith('GNU_STACK')];need(len(stacklines)==1 and re.search(r'\sRW\s+0x[0-9a-f]+\s*$',stacklines[0]),'non-executable stack')
            dynamic=dynamic_inventory(dyn)
            for q in (exe,obj,dep,su):
                file_info(q);shutil.copyfile(q,out/q.name);need(file_info(out/q.name)==file_info(q),'exact copied static proof')
            (out/(name+'-helper-nm.txt')).write_bytes(nm);(out/(name+'-elf-headers.txt')).write_text(hdr);(out/(name+'-elf-dynamic.txt')).write_text(dyn)
            (out/(name+'-section.json')).write_text(json.dumps(sec,sort_keys=True,separators=(',',':'))+'\n')
            pair[name]={'mode':mode,'helper_compile':hcmd,'helper_link':recipe,'helper_symbols':sym,'helper_stack_frames':stack,'helper_section_sha256':sha((out/(name+'-section.json')).read_bytes()),'dynamic_needed':dynamic,'binary':file_info(exe),'helper':file_info(obj),'normalized_dependency_paths':[str(x) for x in paths]}
        need(pair['off']['normalized_dependency_paths']==pair['on']['normalized_dependency_paths'] and pair['off']['dynamic_needed']==pair['on']['dynamic_needed'],'exact matched dependencies and libraries')
        a,b=pair['off'],pair['on']
        need([x.replace('-DTB_FIXED_DB_TIMING_ANALYZED=0','-DTB_FIXED_DB_TIMING_ANALYZED=1').replace(str(build/'off.d'),str(build/'on.d')).replace(str(build/'off.o'),str(build/'on.o')) for x in a['helper_compile']]==b['helper_compile'] and [x.replace(str(build/'off.o'),str(build/'on.o')).replace(str(build/'uniprot-j2-off'),str(build/'uniprot-j2-on')) for x in a['helper_link']]==b['helper_link'],'only exact helper mode and output differences')
        need(a['binary']!=b['binary'] and a['helper']!=b['helper'],'distinct mode ELF/object')
        need(file_info(archive)==gate['prior_analyzed_static']['archive']==gate['prior_ordinary_static']['archive'],'exact actual unchanged matched core archive')
        shutil.copyfile(archive,out/archive.name);need(file_info(out/archive.name)==file_info(archive),'exact archive')
    need(all(0<(out/n).stat().st_size<=TEXT_CAP for n in ('compiler.log','configure.log','off-helper-build.log','on-helper-build.log')),'bounded complete logs')
    need(all(tool(n)==x for n,x in tools.items()) and tool('/usr/bin/c++filt')==cxxfilt,'unchanged compiler/static tool bytes')
    result={'kind':'fixed-uniprot-j2-pair-compile-only-v1','head':head,'tree':git('rev-parse','HEAD^{tree}'),'parent':BASE,'parent_tree':TREE,'source_pins':pins,'source_gate':gate,'source_sha256':{n:sha((src/n).read_bytes()) for n in (HELPER,RECEIPT,ON_RECEIPT,OFF_RECEIPT,CAPTURE_MODEL,MODEL,SECTION,GATE,SCRIPT)},'tools':tools,'cxxfilt':cxxfilt,'configure':conf,'configured_recipes':configured,'core_objects':objs,'archive_recipes':links,'actual_core_log':actual_log,'pair':pair,'archive':file_info(archive),'native_executed':False,'real_data_used':False,'performance_claim':False}
    (out/'manifest.json').write_text(json.dumps(result,sort_keys=True,indent=2)+'\n')
    paths=sorted(out.iterdir());need(all(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<=MEMBER_CAP for p in paths),'exact bounded static artifact members')
    checksum=''.join(sha(p.read_bytes())+'  '+p.name+'\n' for p in paths)
    need(sum(p.stat().st_size for p in paths)+len(checksum)<=TOTAL_CAP,'existing product archive bounded')
    (out/'SHA256SUMS').write_text(checksum)
    print('FIXED_UNIPROT_J2_PAIR_COMPILE_ONLY',len(core),len(configured),'no native, data, or timing')
if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--selftest']:models()
    else:
        need(len(sys.argv)==1,'no arbitrary compile arguments');main()
