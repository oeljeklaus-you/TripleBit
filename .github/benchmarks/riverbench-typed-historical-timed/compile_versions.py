"""Compiler-only fixed public Store helper; never launch any generated executable."""
import hashlib,json,os,re,shlex,shutil,subprocess,tarfile,stat
from pathlib import Path
if not __debug__:raise SystemExit('optimized Python prohibited')
import uniprot_static_section_witness as section
import timing_receipt as timing_receipt
BRANCH='validation/riverbench-typed-historical-timed-matched-compile-only-20270101'
BASE='c488ccf8c06819e51d739878225f368909c0ad56'
TREE='109d22dd74be764bb604a05f738b98ec49ecacb1'
ROOT='.github/benchmarks/riverbench-typed-historical-timed'
HELPER=ROOT+'/typed_helper.cpp'
SECTION=ROOT+'/uniprot_static_section_witness.py'
GATE=ROOT+'/SOURCE-GATE.json'
SCRIPT=ROOT+'/compile_versions.py'
WORKFLOW='.github/workflows/riverbench-typed-historical-timed-compile-only.yml'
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
def regular_size(st,cap=MEMBER_CAP):
    need(stat.S_ISREG(st.st_mode) and 0<st.st_size<=cap,'bounded ordinary regular file before read')
    return st.st_size
def pre_read(p,cap=MEMBER_CAP):
    return regular_size(p.lstat(),cap)
def read_regular(p,cap=MEMBER_CAP):
    before=p.lstat()
    n=regular_size(before,cap)
    fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        opened=os.fstat(fd)
        need(regular_size(opened,cap)==n and (opened.st_dev,opened.st_ino)==(before.st_dev,before.st_ino),'same bounded regular inode at open')
        with os.fdopen(fd,'rb',closefd=False) as handle:
            data=handle.read(n+1)
        after=os.fstat(fd)
        need(len(data)==n and regular_size(after,cap)==n and after.st_mtime_ns==opened.st_mtime_ns,'exact bounded unchanged file read')
        return data
    finally:os.close(fd)
def file_info(p):
    b=read_regular(p);return {'bytes':len(b),'sha256':sha(b)}
def checked(args,cwd=None,timeout=120):return subprocess.check_output([str(x) for x in args],cwd=cwd,timeout=timeout)
def git(*args):return checked(['git',*args]).decode().strip()
def tool(path):
    q=Path(path).resolve(strict=True)
    return {'path':str(q),'sha256':sha(q.read_bytes()),'version':checked([q,'--version']).decode().splitlines()[0]}
def classify(raw,dem):
    if raw=='_ZNSt6chrono3_V212steady_clock3nowEv' and dem=='std::chrono::_V2::steady_clock::now()':return 'fixed-steady-clock'
    if raw in GATE_IO:return 'fixed-gate-io'
    if raw in C_RUNTIME:return 'cxx-runtime'
    need(not any(x in dem.lower() for x in DENIED),'forbidden direct helper symbol '+dem)
    if re.match(r'^triplebit::Store::(build|select|size)\(',dem):return 'public-store:'+dem.split('Store::',1)[1].split('(',1)[0]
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
def symbols(path):
    raw=checked([NM,'-u','--format=posix',path]);need(0<len(raw)<=65536,'bounded direct helper symbols')
    rows=[]
    for line in raw.decode('ascii').splitlines():
        m=re.fullmatch(r'(\S+) ([Uwv])\s*',line);need(m is not None,'exact raw undefined symbol grammar')
        n,t=m.groups();dem=checked(['/usr/bin/c++filt',n]).decode().strip()
        rows.append({'raw':n,'type':t,'demangled':dem,'category':classify(n,dem)})
    need(len({r['raw'] for r in rows})==len(rows) and GATE_IO<={r['raw'] for r in rows},'actual exact required gate IO and unique symbols')
    need([r['raw'] for r in rows if r['category']=='fixed-steady-clock']==['_ZNSt6chrono3_V212steady_clock3nowEv'],'exact single direct steady clock symbol, no other clocks')
    need({r['category'] for r in rows if r['category'].startswith('public-')}=={'public-store:build','public-store:select','public-store:size','public-parse-query'},'actual genuine public APIs only')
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
    need(__debug__,'Python optimization prohibited')
    assert classify('_ZNSt6chrono3_V212steady_clock3nowEv','std::chrono::_V2::steady_clock::now()')=='fixed-steady-clock'
    for x in GATE_IO:assert classify(x,x)=='fixed-gate-io'
    for x in ('open','openat','socket','syscall','fork','execve','dup','pread','clock_gettime','nanosleep','pthread_create','fopen','getenv','__strcpy_chk'):
        try:classify(x,x)
        except ValueError:pass
        else:raise AssertionError(x)
    assert classify('x','triplebit::Store::build()')=='public-store:build'
    for x in ('triplebit::Store::build_analyzed()','triplebit::Store::open()','std::filesystem::create_directory()','std::thread::thread()','std::chrono::_V2::system_clock::now()','std::chrono::_V2::steady_clock::now()','triplebit::Store::explain()'):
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
    print('pure 6 gate positive/20 prohibited,4 stack +6 configured +11 closed actual log negatives; no compiler')


def inventory(expected,dirs,observed,actual_dirs,meta):
    need(expected==observed and dirs==actual_dirs,'complete extracted source leaf and parent directory identity')
    data=b''.join((mode+' '+git_blob+'\t'+path+'\0').encode('ascii') for path,(mode,git_blob) in sorted(expected.items()))
    need(len(expected)==meta['leaves'] and len(dirs)==meta['dirs'] and sha(data)==meta['canonical_leaf_inventory_sha256'],'exact canonical extracted source inventory digest')
    need(all(expected[n]==('100644',h) for n,h in meta['pins'].items()),'all fixed source pins')
    return {'tree':meta['tree'],'leaves':len(expected),'dirs':len(dirs),'canonical_leaf_inventory_sha256':sha(data)}

def expected_inventory(repo,meta):
    def rg(*args):return checked(['git','-C',repo,*args])
    need(rg('rev-parse',meta['commit']+'^{tree}').decode().strip()==meta['tree'],'exact role original tree')
    records=rg('ls-tree','-r','-z',meta['commit']).decode('ascii').split('\0')
    need(records[-1]=='','exact terminated Git inventory')
    expected={};dirs=set()
    for r in records[:-1]:
        m=re.fullmatch(r'(100644) blob ([0-9a-f]{40})\t([^\0\t\r\n]+)',r)
        need(m is not None,'only exact regular non-executable ASCII leaf')
        mode,h,path=m.groups();q=Path(path)
        need(q.as_posix()==path and not q.is_absolute() and '..' not in q.parts and path not in expected,'canonical unique relative leaf')
        expected[path]=(mode,h)
        dirs.update(p.as_posix() for p in q.parents if p!=Path('.'))
    inventory(expected,dirs,expected,dirs,meta)
    return expected,dirs

def stage_inventory(src,expected,dirs,meta):
    actual={};parents=set()
    for p in src.rglob('*'):
        n=p.relative_to(src).as_posix();mode=p.lstat().st_mode
        if stat.S_ISDIR(mode):parents.add(n)
        else:
            need(stat.S_ISREG(mode) and stat.S_IMODE(mode)==0o644 and not p.is_symlink(),'only exact regular non-executable source')
            actual[n]=('100644',blob(p.read_bytes()))
    return inventory(expected,dirs,actual,parents,meta)

def bounded_read_model():
    from types import SimpleNamespace
    from unittest.mock import Mock,patch
    import io
    def st(mode,n,ino=1,mtime=1):
        return SimpleNamespace(st_mode=mode,st_size=n,st_dev=1,st_ino=ino,st_mtime_ns=mtime)
    regular=stat.S_IFREG|0o644
    p=Mock();p.lstat.return_value=st(regular,3)
    with patch.object(os,'open',return_value=91) as opened,patch.object(os,'fstat',side_effect=[st(regular,3),st(regular,3)]),patch.object(os,'fdopen',return_value=io.BytesIO(b'abc')),patch.object(os,'close') as close:
        assert read_regular(p,3)==b'abc'
        opened.assert_called_once_with(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        close.assert_called_once_with(91)
    for bad in (st(stat.S_IFLNK,3),st(stat.S_IFIFO,3),st(stat.S_IFDIR,3),st(regular,0),st(regular,4)):
        p.lstat.return_value=bad
        with patch.object(os,'open') as opened:
            try:read_regular(p,3)
            except ValueError:pass
            else:raise AssertionError('invalid pre-read accepted')
            opened.assert_not_called()
    p.lstat.return_value=st(regular,3)
    for states,content in (([st(stat.S_IFIFO,3)],b'abc'),([st(regular,3,ino=2)],b'abc'),([st(regular,3),st(regular,3,mtime=2)],b'abc'),([st(regular,3),st(regular,3)],b'abcd'),([st(regular,3),st(regular,3)],b'ab')):
        with patch.object(os,'open',return_value=91),patch.object(os,'fstat',side_effect=states),patch.object(os,'fdopen',return_value=io.BytesIO(content)),patch.object(os,'close') as close:
            try:read_regular(p,3)
            except ValueError:pass
            else:raise AssertionError('invalid read race or byte count accepted')
            close.assert_called_once_with(91)

def inventory_model():
    exp={'a/b':('100644','1'*40),'z':('100644','2'*40)}
    dirs={'a'};raw=b'100644 '+b'1'*40+b'\ta/b\0'+b'100644 '+b'2'*40+b'\tz\0'
    meta={'tree':'0'*40,'leaves':2,'dirs':1,'canonical_leaf_inventory_sha256':sha(raw),'pins':{'z':'2'*40}}
    assert inventory(exp,dirs,exp,dirs,meta)['leaves']==2
    for bad,bd in (({'z':exp['z']},dirs),({**exp,'extra':exp['z']},dirs),({**exp,'z':('100755','2'*40)},dirs),({**exp,'z':('100644','3'*40)},dirs),(exp,set()),(exp,dirs|{'extra'})):
        try:inventory(exp,dirs,bad,bd,meta)
        except ValueError:pass
        else:raise AssertionError('altered source inventory accepted')

def dependencies(dep,obj,build,src,helper=None,role=None):
    depraw=read_regular(dep)
    flat=depraw.decode('utf-8').replace('\\\n',' ');lhs,rhs=flat.split(':',1)
    need((build/shlex.split(lhs)[0]).resolve()==obj,'exact dependency target')
    paths=[(build/v).resolve() for v in shlex.split(rhs)]
    need(len(paths)==len(set(paths)),'unique dependency paths')
    external=[v for v in paths if not v.is_relative_to(src) and v!=helper]
    need(all(str(v).startswith(('/usr/include/','/usr/lib/','/usr/lib/gcc/')) for v in external),'exact permitted system dependency roots')
    repo={str(v.relative_to(src)):blob(read_regular(v)) for v in paths if v.is_relative_to(src)}
    system={str(v):sha(read_regular(v)) for v in external}
    if helper is not None:
        need(helper in paths and set(repo)=={'include/triplebit.hpp'},'exact external common helper and public header dependency')
    else:need(role in repo,'core source-bearing dependency')
    return {'paths':[str(x) for x in paths],'repository':repo,'system':system,'dependency_sha256':sha(depraw)}

def build_role(role,repo,meta,work,out,helper):
    src=work/'source';build=work/'build'
    need(not src.exists() and not build.exists(),'fresh same-path role staging')
    src.mkdir();out.mkdir()
    expected,dirs=expected_inventory(repo,meta)
    tar=work/'source.tar'
    tar.write_bytes(checked(['git','-C',repo,'archive','--format=tar',meta['commit']],timeout=120))
    with tarfile.open(tar) as f:
        members=f.getmembers();need(len({m.name for m in members})==len(members),'unique exact source archive')
        for m in members:
            q=Path(m.name);need(not q.is_absolute() and '..' not in q.parts and (m.isfile() or m.isdir()),'safe regular source archive')
        f.extractall(src,filter='data')
    tar.unlink()
    before=stage_inventory(src,expected,dirs,meta)
    conf=['cmake','-S',str(src),'-B',str(build),'-G','Unix Makefiles','-DBUILD_TESTING=OFF','-DBUILD_SHARED_LIBS=OFF','-DTRIPLEBIT_INSTALL_MEMORY_EXPLORER=OFF','-DCMAKE_BUILD_TYPE=Release','-DCMAKE_EXPORT_COMPILE_COMMANDS=ON',f'-DCMAKE_CXX_COMPILER={COMPILER}',f'-DCMAKE_AR={AR}',f'-DCMAKE_RANLIB={RANLIB}','-DCMAKE_CXX_COMPILER_LAUNCHER=','-DCMAKE_EXE_LINKER_FLAGS=','-DCMAKE_CXX_FLAGS=']
    with (out/'configure.log').open('xb') as log:
        subprocess.run(conf,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=120)
    rows=json.loads(read_regular(build/'compile_commands.json'))
    configured,core=configured_inventory(rows,src,build)
    with (out/'compiler.log').open('xb') as log:
        subprocess.run(['cmake','--build',str(build),'--parallel','2','--target','triplebit_core','--verbose'],stdout=log,stderr=subprocess.STDOUT,check=True,timeout=900)
    actual_objects=set()
    cmakefiles=build/'CMakeFiles'
    need(stat.S_ISDIR(cmakefiles.lstat().st_mode),'actual CMakeFiles directory, not symlink')
    def walk_error(error):raise error
    for directory,subdirs,files in os.walk(cmakefiles,followlinks=False,onerror=walk_error):
        for name in subdirs:
            q=Path(directory)/name
            need(stat.S_ISDIR(q.lstat().st_mode) and q.suffix!='.o','actual non-symlink ordinary object-tree directory')
        for name in files:
            q=Path(directory)/name
            need(stat.S_ISREG(q.lstat().st_mode),'actual regular object-tree file, not symlink or special')
            if q.suffix=='.o':actual_objects.add(q.relative_to(build).as_posix())
    need(actual_objects=={'CMakeFiles/triplebit_core.dir/'+n+'.o' for n in CORE},'only 21 actual core objects')
    archive=build/'libtriplebit_core.a'
    pre_read(archive)
    for n in CORE:
        q=build/'CMakeFiles/triplebit_core.dir'/(n+'.o')
        pre_read(q);pre_read(Path(str(q)+'.d'))
    names=checked([AR,'t',archive]).decode().splitlines()
    need(names==[Path(n).name+'.o' for n in CORE],'exact ordered archive')
    objects={}
    for n,m in zip(CORE,names):
        q=build/'CMakeFiles/triplebit_core.dir'/(n+'.o');data=read_regular(q)
        need(data==checked([AR,'p',archive,m]),'actual archive member bytes')
        d=Path(str(q)+'.d');deps=dependencies(d,q,build,src,role=n)
        need(all(expected[k]==('100644',h) for k,h in deps['repository'].items()),'exact original role dependency blobs')
        (out/('dep-'+m+'.d')).write_bytes(read_regular(d))
        objects[n]={'member':m,'bytes':len(data),'sha256':sha(data),'deps':deps}
    links=[shlex.split(x) for x in read_regular(build/'CMakeFiles/triplebit_core.dir/link.txt').decode('utf-8').splitlines()]
    need(links==[[AR,'qc','libtriplebit_core.a']+['CMakeFiles/triplebit_core.dir/'+n+'.o' for n in CORE],[RANLIB,'libtriplebit_core.a']],'exact ordered archive recipe')
    actual_log=core_log_inventory(read_regular(out/'compiler.log',TEXT_CAP),core,links,build,src)
    obj=build/'common.o';dep=build/'common.d';exe=build/'riverbench-typed-timed-read'
    hcmd=[COMPILER,'-O3','-DNDEBUG','-std=c++20','-fPIE','-fstack-protector-strong','-D_FORTIFY_SOURCE=2','-fstack-usage','-I'+str(src/'include'),'-MD','-MF',str(dep),'-c',str(helper),'-o',str(obj)]
    recipe=[COMPILER,'-O3','-DNDEBUG','-pie','-Wl,-z,noexecstack',str(obj),'-o',str(exe),str(archive),*LIBS]
    with (out/'helper-build.log').open('xb') as log:
        for cmd in (hcmd,recipe):
            log.write((shlex.join(cmd)+'\n').encode());log.flush()
            subprocess.run(cmd,cwd=build,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=120)
    su=build/'common.su'
    for q in (obj,dep,su,exe):pre_read(q)
    need([shlex.split(x) for x in read_regular(out/'helper-build.log',TEXT_CAP).decode('utf-8').splitlines()]==[hcmd,recipe],'exact common helper recipes and no extra diagnostic')
    hd=dependencies(dep,obj,build,src,helper=helper)
    need(hd['repository']=={'include/triplebit.hpp':meta['pins']['include/triplebit.hpp']},'exact role public header dependency')
    nm,sym=symbols(obj);sec=section.verify(read_regular(obj))
    need(sec['exec_sections'] and sec['relocations'],'actual full object section and relocation proof')
    stack=stack_inventory(read_regular(su))
    hdr=checked([READELF,'-h','-W','-l',exe]).decode();dyn=checked([READELF,'-d',exe]).decode()
    need('ELF64' in hdr and 'Advanced Micro Devices X86-64' in hdr and re.search(r'Type:\s+DYN \(Position-Independent Executable file\)',hdr) and '[Requesting program interpreter: /lib64/ld-linux-x86-64.so.2]' in hdr,'exact ELF64 x86-64 PIE loader')
    stacklines=[r for r in hdr.splitlines() if r.strip().startswith('GNU_STACK')]
    need(len(stacklines)==1 and re.search(r'\sRW\s+0x[0-9a-f]+\s*$',stacklines[0]),'non-executable stack')
    dynamic=dynamic_inventory(dyn)
    for q in (archive,exe,obj,dep,su,build/'compile_commands.json',build/'CMakeFiles/triplebit_core.dir/link.txt'):
        data=read_regular(q);(out/q.name).write_bytes(data);need(read_regular(out/q.name)==data,'exact raw static evidence')
    (out/'helper-nm.txt').write_bytes(nm);(out/'elf-headers.txt').write_text(hdr);(out/'elf-dynamic.txt').write_text(dyn)
    (out/'section.json').write_text(json.dumps(sec,sort_keys=True,separators=(',',':'))+'\n')
    after=stage_inventory(src,expected,dirs,meta)
    need(before==after,'full original tree pre/post')
    result={'role':role,'commit':meta['commit'],'pre':before,'post':after,'configure':conf,'configured_recipes':configured,'core_objects':objects,'archive_recipes':links,'actual_core_log':actual_log,'helper_compile':hcmd,'helper_link':recipe,'helper_symbols':sym,'helper_stack_frames':stack,'helper_section_sha256':sha((out/'section.json').read_bytes()),'dynamic_needed':dynamic,'binary':file_info(exe),'helper':file_info(obj),'helper_deps':hd,'archive':file_info(archive)}
    need(all(0<(out/n).stat().st_size<=TEXT_CAP for n in ('compiler.log','configure.log','helper-build.log')),'bounded complete logs')
    shutil.rmtree(build);shutil.rmtree(src)
    return result


REFERENCE=ROOT+'/typed_reference.py'
TRANSPORT=ROOT+'/fixed_transport.py'
TIMING_RECEIPT=ROOT+'/timing_receipt.py'
PRIOR=ROOT+'/PRIOR-STATIC-PROOF.json'
TYPED_R=ROOT+'/RIVER-CURRENT-RCC-RAW-PROOF.json'
TYPED_O=ROOT+'/RIVER-CURRENT-ORDINARY-RAW-PROOF.json'

def exact_created_push(event,head):
    need(isinstance(event,dict) and event.get('created') is True and event.get('deleted') is False and event.get('forced') is False and event.get('before')=='0'*40 and event.get('ref')=='refs/heads/'+BRANCH and type(head) is str and re.fullmatch(r'[0-9a-f]{40}',head) is not None and event.get('after')==head and head!='0'*40,'exact first-created push coordinate')
def unique_event_keys(pairs):
    result={}
    for k,v in pairs:
        need(k not in result,'unique GitHub event JSON keys')
        result[k]=v
    return result
def checked_created_push(head):
    event=read_regular(Path(os.environ['GITHUB_EVENT_PATH']),TEXT_CAP)
    exact_created_push(json.loads(event,object_pairs_hook=unique_event_keys),head)
def exact_stock_gate(gate):
    stock=gate['v3_full_stock_proof'];current=gate['typed_current_correctness']
    need(gate['status']=='SOURCE_ONLY_TIMED_MATCHED_COMPILER_FIRST_CREATED_REF_EXTERNAL_REVIEW_REQUIRED' and gate['root_authorization'] is None,'source only; no authorization inferred from gate')
    authority=gate['root_first_ref_external_review']
    need(authority['external_review_required_before_ref_creation'] is True and authority['branch']==BRANCH and authority['event']=='push' and authority['attempt']==1 and authority['created'] is True and authority['deleted'] is False and authority['forced'] is False and authority['before']=='0'*40 and authority['ref']=='refs/heads/'+BRANCH and authority['after']=='exact checked-out GITHUB_SHA','exact root first-created push scope')
    need(stock['combined_status']=='PASS_COMBINED_ACTUAL_INHERITED_STOCK_ONLY' and stock['run']==53000979212 and stock['head']==current['head']=='4b4623b7c3f3a5335c88f83bcd053171b0e6fc85' and stock['tree']==current['tree']=='06b9d3cf97b4df1ced67fde7292b9721f89c561f' and stock['parent']=='f3c2013534443b2e687f06d8e19e3155566ba3cc' and stock['inherited_workflows_equal'] is True,'exact completed stock for prior typed correctness source')
    need(stock['raw_proof_sha256']=='759b3a5289b6e4e4a1f60c5cb52e572fe742856ea6560b9bfa1ab41dcc47d3e7' and stock['original_attempt1']['partial_proof_sha256']=='36b1e10b26d4ab1c181aa56b397c9a69437eafa3038b196ec5e2ec731531cf93','exact original independent stock proof pins')
    need(stock['original_attempt1']['mac_cancelled_job']==164106807332 and stock['original_attempt1']['mac_steps']==0 and stock['original_attempt1']['mac_conclusion']=='cancelled' and stock['original_attempt1']['linux_tests']==74 and stock['original_attempt1']['sanitizer_invocations']==15 and stock['original_attempt1']['sanitizer_named']==11 and stock['original_attempt1']['container_named']==10,'exact original partial witness; cancellation retained')
    need(stock['actual_attempt2']['mac_job']==164135626106 and stock['actual_attempt2']['mac_tests']==64 and stock['actual_attempt2']['run_attempt']==2 and stock['actual_attempt2']['conclusion']=='success' and stock['actual_attempt2']['other_completed_jobs_are_original_attempt1_metadata'] is True and stock['release_skipped'] is True and stock['artifacts']==0,'exact completed missing Mac compensation, no repeat other jobs or releases')
    need(current['run']==53000979384 and current['job']==164106807629 and current['artifact']==18343689098 and current['zip_sha256']=='4df8455ad934ad03d8397c41a5bdecdb845db49b895deb3e0bde79dfe81d737f' and current['independent_raw1_sha256']=='f899658d29617ff5ed01aaf4d33eef31df03eef701af6fccbc11154932cb1972' and current['second_independent_raw_sha256']=='25b243294cd8c964288b7583269f2adfae7b58ba34844cd2e62f04d04560f775','exact dual independent CURRENT typed raw correctness proof identity')
    need(current['typed_reference_sha256']=='6c84fa640f4ff9ac0ab524717f09b3a5896b0231e2d5079985d546980814fc0e' and current['graph_sha256']=='b118486b0e7ead0132b70a2359787c435af6f51b8d80b9ab47dcf2845a8ad177' and current['class_row_counts']==[82424,9993,9993,9,2880,2722] and current['ordinal_total']==108021 and current['scalar_count']==82424 and current['native_exact_current_only'] is True and current['performance_claim'] is False and current['old_typed_correctness'] is None,'exact positive CURRENT correctness only; OLD runtime unqualified')
def exact_timed_gate(gate,compile_only=False):
    matched=gate['matched_typed_compiler'];old=gate['typed_old_correctness'];scope=gate['timing_helper_scope']
    need(gate['kind']=='riverbench-typed-historical-timed-matched-compiler-only-final-source' and gate['root_authorization'] is None and gate['status']=='SOURCE_ONLY_TIMED_MATCHED_COMPILER_FIRST_CREATED_REF_EXTERNAL_REVIEW_REQUIRED','exact source-only compiler scope, no native authority')
    need(matched['run']==53013891675 and matched['job']==164150160635 and matched['artifact']==18350311246 and matched['head']=='bdf403b590d47764883734807821f94635e1b77a' and matched['tree']=='19390ac5876090e15766b649c0071e8ead2038b1' and matched['zip_sha256']=='01ac4d95a1de6b8f8c7c2b9d355a7129721e7cf02015bfdb6bca0d40da88efa9' and matched['raw_members']==72 and matched['raw_total']==20236195,'exact matched actual typed compiler evidence identity')
    need(matched['proof_sha256']==['9dc6944f1377a75a0c28ea87a893d9caec1eaf0cce0d8f14895f0efa981eaf43','752e5c856720d75f34041dd43490d2359205e5c71102e0ce42c75f82e4afa0a3'] and matched['stock']=={'run':53013891314,'proof_sha256':'6789178cbc362e705f5ba48840aa257d31b51a8bc3c9c300e5e78caab6e7d5f8','all_four_actual_success':True,'release_skipped':True,'artifact_count':0},'exact dual matched compiler proof and completed stock hash projection')
    for role in ('old','current'):
        m=matched['roles'][role]
        need(m['archive']==gate['prior_same_source_raw_archive_by_role'][role] and len(m['members'])==21 and set(m['members'])=={Path(n).name+'.o' for n in CORE},'exact per-role prior archive and member maps')
    need(matched['roles']['old']['helper']==matched['roles']['current']['helper']==gate['typed_current_prior']['helper'] and matched['roles']['current']['binary']==gate['typed_current_prior']['binary'] and matched['roles']['old']['binary']=={'bytes':2762872,'sha256':'c6e03a4d5b5eb12a4107d1a3b250dae4650e3bb7c0f887b053aeed903c5ddfd8'},'exact prior correctness helper and both old/current correctness ELFs, not timed admission')
    need(old['run']==53019645366 and old['job']==164169390684 and old['artifact']==18352771854 and old['head']=='819c77fa3094b2f69e70d172a73c1705d0f04db6' and old['tree']=='b8ba791794f49a7fc3637c6c3da9a5de7b91fb9b' and old['zip_sha256']=='7bb82e095ed431fba9e8a0eb1167204a4395d09e1151c7668ff70c1e83952b43' and old['proof_sha256']==['69209497afe60277529cd6e7c628f215055e05c24fea5821b57afa98346a43bf','710a2e646c8d72dd521849022dafea31b90d561d6a4617897915d28e7712f9b9'],'exact prior OLD actual dual correctness evidence')
    need(old['old_current_byte_identical'] is True and old['native_stdout_bytes']==432526 and old['native_stdout_sha256']==gate['typed_current_correctness']['stdout_sha256']=='2981f7fdcea41f62b13eb88436d999ad876ea51c532c758751062aeff09077ba' and old['class_counts']==list(timing_receipt.ROWS) and old['bag_digests']==list(timing_receipt.BAGS) and old['ordinal_total']==108021 and old['scalar_count']==82424 and old['physical_guard_pass'] is True and old['performance_claim'] is False,'prior exact paired semantic evidence only')
    need(old['graph_sha256']==gate['typed_current_correctness']['graph_sha256'] and old['reference_sha256']==gate['typed_current_correctness']['typed_reference_sha256'],'exact shared corpus reference')
    need(scope['rows']==list(timing_receipt.ROWS) and scope['warmups']==list(timing_receipt.WARM) and scope['timed']==list(timing_receipt.TIMED) and scope['warmup_calls']==324 and scope['timed_calls']==33168 and scope['warmup_rows']==741408 and scope['timed_rows']==3609856 and scope['total_stdout_bytes']==timing_receipt.OUT_BYTES and scope['minimum_api_and_wall_ns']==timing_receipt.MIN_NS and scope['shared_transport_exact_https_requests_total']==2 and scope['capture_lexical_cap']==32*1024*1024 and scope['no_role_specific_capture_allocation'] is True and scope['no_native_authority'] is True and scope['performance_claim'] is False and scope['no_retime'] is True,'exact frozen six-class capture/clock/read-only scope')
    stock=gate['old_correctness_stock']
    exact_old_stock=json.loads("{\"status\":\"PASS_STOCK_ACTUAL_ALL4_FIRST_ATTEMPT\",\"run\":53019645320,\"head\":\"819c77fa3094b2f69e70d172a73c1705d0f04db6\",\"tree\":\"b8ba791794f49a7fc3637c6c3da9a5de7b91fb9b\",\"parent\":\"4b4623b7c3f3a5335c88f83bcd053171b0e6fc85\",\"parent_tree\":\"06b9d3cf97b4df1ced67fde7292b9721f89c561f\",\"attempt\":1,\"all_four_actual_success\":true,\"linux_job\":164169390735,\"linux_named\":74,\"mac_job\":164169390605,\"mac_named\":64,\"sanitizer_job\":164169390689,\"sanitizer_invocations\":15,\"sanitizer_witnesses\":11,\"container_job\":164169390272,\"container_witnesses\":10,\"release_skipped_jobs\":[164169392766,164179641426],\"release_zero_steps\":true,\"artifacts\":0,\"inherited_workflows_equal\":true,\"proof_bytes\":45490,\"proof_sha256\":\"9b33d940dd59be829f38363518a2c69d9b27c1989f491929271c1292f7ad8e1b\",\"source_manifest_sha256\":\"f4be97aaa77b0e50b7d9beed7f773356191164c7a71d761557444b52a340f592\"}")
    need(json.dumps(stock,sort_keys=True,separators=(',',':'))==json.dumps(exact_old_stock,sort_keys=True,separators=(',',':')),'exact completed first-attempt OLD inherited stock, hash-only private proof projection')
    need(gate['prior_nonlaunchable_draft_manifest_sha256']=='a0f27a19c408e1e07c6b72008947efb8565b9805faaa42ac9f316940d399cdc6' and gate['hard_draft_source_review_sha256']==['9dbe1e09a324d6398550194de4db0472b1427c98dcbd1e7b06a714afcb2b3ede','1ee5431ee00bc195130de54a90693fd255573ec7b479cc3c259dc433ecb3d2a5'],'exact preserved hard draft and dual source reviews')
    need(gate['compiler_first_ref_gate_ready'] is True and gate['launch_enabled'] is False and gate['root_authorization'] is None and type(compile_only) is bool,'compiler-only first-ref ready; external root review required, no native authority')
    return True

def main():
    root=Path.cwd().resolve()
    need(os.environ['GITHUB_REF']=='refs/heads/'+BRANCH and os.environ['GITHUB_RUN_ATTEMPT']=='1' and os.environ['GITHUB_EVENT_NAME']=='push' and os.environ['RUNNER_OS']=='Linux' and os.environ.get('LC_ALL')=='C.UTF-8','exact first compile-only branch')
    need(os.environ.get('TRIPLEBIT_CREATED')=='true' and os.environ.get('TRIPLEBIT_BEFORE')=='0'*40,'created branch first push only')
    head=git('rev-parse','HEAD')
    checked_created_push(head)
    need(head==os.environ['GITHUB_SHA'] and git('show','-s','--format=%P','HEAD')==BASE and git('rev-parse',BASE+'^{tree}')==TREE,'exact one validation child of current source')
    entries=git('diff','--name-status','HEAD^','HEAD').splitlines()
    need(not git('status','--porcelain') and set(entries)=={'A\t'+p for p in (WORKFLOW,HELPER,SECTION,GATE,SCRIPT,REFERENCE,TRANSPORT,PRIOR,TYPED_R,TYPED_O,TIMING_RECEIPT)},'exact validation-only additions, inherited workflows unchanged')
    checked(['git','diff','--check','HEAD^','HEAD'])
    rawgate=read_regular(root/GATE)
    need(sha(rawgate)=='5b55b15022e40ba74a64d5f9e3d1646d70258afc2d1e51fad3dc65be0822876a','exact reviewed source gate')
    gate=json.loads(rawgate)
    need(gate['current']['commit']==BASE and gate['current']['tree']==TREE and not any(gate[k] for k in ('native','remote_mutation','benchmark','real_data')) and gate['prior_same_source_raw_archive_identity']=={'bytes':5379290,'sha256':'e471fe44395349fea518189b4f204b9c8386295e5fca0fc45677b361ce53abde'},'exact ordinary source-only gate and historical raw pin')
    exact_stock_gate(gate)
    exact_timed_gate(gate,compile_only=True)
    need(gate['stable']['commit']=='4b7f88dbe75af122e3491b1eb15a2daa6ca31e60' and gate['stable']['tree']=='69bcd04f145dcfdce314ad38c4e72d7542dc3647','exact historical stable source gate')
    prior_raw=read_regular(root/PRIOR);prior=gate['prior_compiler_actual_proof']
    need(sha(prior_raw)==prior['sha256']=='f8b856aa917ebdcff11b61c56f6809093a0dc0eb9693361afea2c3606452108f' and blob(prior_raw)==prior['blob']=='3c438452355c347dedf15a9fdc82d64824232a0b','exact prior independent raw review bytes')
    historic=json.loads(prior_raw);old_current=historic['old_current']['current']
    need(historic['status']=='PASS_COMPILE_ONLY' and historic['run_id']==prior['run']==52949462140 and historic['job_id']==prior['job']==163935192786 and historic['head']=='ee7b747a9b0c4475da9958efbc09d398f33475d9' and historic['tree']=='6f6f8f5063fa509316e21c94703f5c4870eff41b' and historic['artifact']['id']==prior['artifact']==18323158663 and historic['artifact']['digest']==prior['artifact_sha256']=='sha256:c8561564d519f1fd73bfc042dfd454b6ce2307537c052ac04c58122ac26007ea' and historic['provider']['conclusion']=='success' and historic['crc_clean'] is True and historic['unique_members']==72,'exact prior provider artifact and raw receipt')
    need(old_current['source']==prior['source'] and old_current['source']['tree']==TREE and old_current['configured']==27 and old_current['core_objects']==21 and old_current['archive']==gate['prior_same_source_raw_archive_identity'],'exact prior current complete source/core/archive receipt')
    old_prior=historic['old_current']['old']
    need(old_prior['source']=={'canonical_leaf_inventory_sha256':gate['stable']['canonical_leaf_inventory_sha256'],'dirs':gate['stable']['dirs'],'leaves':gate['stable']['leaves'],'tree':gate['stable']['tree']} and old_prior['configured']==27 and old_prior['core_objects']==21 and old_prior['archive']==gate['prior_same_source_raw_archive_by_role']['old'] and old_current['archive']==gate['prior_same_source_raw_archive_by_role']['current'],'exact frozen old/current whole archive and source identities from prior independent historical proof')
    # These are exact already-public source proof bytes, not fetched artifacts.
    tr=gate['typed_current_prior']
    tr_r=read_regular(root/TYPED_R);tr_o=read_regular(root/TYPED_O)
    for label,raw in (('RCC',tr_r),('ORDINARY',tr_o)):
        need(sha(raw)==tr['proofs'][label]['sha256'] and blob(raw)==tr['proofs'][label]['blob'],'exact prior independent typed raw source proof')
    rr=json.loads(tr_r);oo=json.loads(tr_o)
    need(rr['run']==oo['run']['id']==tr['run']==52992609036 and rr['head']==oo['source']['head']==tr['head']=='f3c2013534443b2e687f06d8e19e3155566ba3cc' and rr['tree']==oo['source']['tree']==tr['tree']=='2b736caba3d927d84ab0779c311ae495a9bc04b6' and rr['parent']==oo['source']['parent']==BASE and oo['artifact']['id']==tr['artifact']==18340669762 and oo['run']['conclusion']=='success' and oo['status']=='PASS_STATIC_ONLY' and not any(oo[k] for k in ('native','data','performance')) and rr['actual']['native'] is False,'exact earlier typed compiler receipt identity')
    need(oo['zip']==tr['zip'] and rr['actual']['artifact']=={k:tr['zip'][k] for k in ('bytes','sha256')} and oo['artifact']['size_in_bytes']==tr['zip']['bytes'] and oo['artifact']['digest']=='sha256:'+tr['zip']['sha256'] and rr['actual']['configured']==27 and oo['raw']['configured']==27 and oo['raw']['core_objects']==21,'exact prior typed current artifact SHA/CRC/closed inventory and core recipes')
    need(rr['actual']['archive']==gate['prior_same_source_raw_archive_by_role']['current'] and {k:oo['archive'][k] for k in ('bytes','sha256')}==rr['actual']['archive'] and rr['actual']['source']==oo['raw']['source']==old_current['source'] and rr['actual']['helper']==oo['raw']['helper']==tr['helper'] and rr['actual']['binary']==oo['raw']['binary']==tr['binary'],'exact earlier typed current binary/helper/archive pins and source')
    need(set(rr['actual']['core_objects'])==set(CORE),'exact prior typed current individual object map')
    stable=root.parent/'stable-source'
    need(checked(['git','-C',stable,'rev-parse','HEAD']).decode().strip()==gate['stable']['commit'] and checked(['git','-C',stable,'status','--porcelain'])==b'','exact clean stable detached checkout')
    for path,key in ((REFERENCE,'typed_reference'),(TRANSPORT,'fixed_transport'),(SECTION,'section_verifier'),(TIMING_RECEIPT,'timing_receipt')):
        need(sha(read_regular(root/path))==gate['source_dependencies'][key],'fixed reviewed typed dependency (never executed)')
    for k in ('CXXFLAGS','CPPFLAGS','CFLAGS','LDFLAGS'):os.environ.pop(k,None)
    tools={n:tool(n) for n in TOOLS}
    need(all(tools[n]['path']==n and tools[n]['sha256']==v for n,v in TOOLS.items()),'exact original reviewed compiler/binutils bytes')
    cxxfilt=tool('/usr/bin/c++filt')
    libraries={n:file_info(Path(n).resolve(strict=True)) for n in LIBS}
    need(tools==historic['tools'] and cxxfilt==historic['cxxfilt'] and libraries==historic['libraries'],'exact prior actual compiler/static tool/library identities')
    # Same historical absolute work suffix used for source/core recipe identity.
    work=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)/'uniprot-version-compiler'
    out=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)/'riverbench-typed-historical-timed-compile-only'
    need(not work.exists() and not out.exists(),'fresh compile-only scopes');work.mkdir();out.mkdir()
    hdir=work/'helper';hdir.mkdir();helper=hdir/'typed_helper.cpp'
    data=read_regular(root/HELPER);need(sha(data)==gate['helper']['sha256'] and len(data)==gate['helper']['size'] and blob(data)==gate['helper']['git_blob'],'exact reviewed typed helper')
    helper.write_bytes(data)
    old=build_role('old',stable,gate['stable'],work,out/'old',helper)
    cur=build_role('current',root,gate['current'],work,out/'current',helper)
    for role,result,previous in (('old',old,old_prior),('current',cur,old_current)):
        need(result['archive']==gate['prior_same_source_raw_archive_by_role'][role]==previous['archive'] and len(result['core_objects'])==21,'exact per-role previous raw archive equality, with reconstructed ordered members')
        need(result['pre']==result['post']==previous['source'],'exact per-role source inventory same as previous')
    need(cur['helper']==old['helper'] and cur['helper']!=tr['helper'] and all(z['binary']!=gate['matched_typed_compiler']['roles'][r]['binary'] for r,z in (('old',old),('current',cur))) and all(z['binary']!=v['binary'] for z in (old,cur) for v in gate['matched_typed_compiler']['roles'].values()),'new byte-identical common timed helper; both new role ELFs differ from previous correctness ELFs')
    need(old['binary']!=cur['binary'],'historical typed binaries must remain distinct')
    need(read_regular(out/'old/common.o')==read_regular(out/'current/common.o') and old['helper_compile']==cur['helper_compile'] and old['helper_link']==cur['helper_link'],'same raw typed helper object and exact compiler/link recipes')
    need(old['helper_deps']['paths']==cur['helper_deps']['paths'] and old['helper_deps']['system']==cur['helper_deps']['system'] and old['dynamic_needed']==cur['dynamic_needed'],'matched raw helper external paths/system bytes and dynamic libraries')
    for n in CORE:
        a=old['core_objects'][n]['deps']['system'];b=cur['core_objects'][n]['deps']['system']
        need(all(a[k]==b[k] for k in a.keys()&b.keys()),'unchanged shared external dependency bytes')
        need({k:cur['core_objects'][n][k] for k in ('bytes','sha256')}==rr['actual']['core_objects'][n],'exact prior typed CURRENT individual core raw member hash')
        for role,r in (('old',old),('current',cur)):
            need({k:r['core_objects'][n][k] for k in ('bytes','sha256')}==gate['matched_typed_compiler']['roles'][role]['members'][Path(n).name+'.o'],'exact previously observed per-role individual raw member bytes')
    need(all(tool(n)==x for n,x in tools.items()) and tool('/usr/bin/c++filt')==cxxfilt and libraries=={n:file_info(Path(n).resolve(strict=True)) for n in LIBS},'unchanged compiler/static tools and link libraries')
    need(sha(read_regular(helper))==gate['helper']['sha256'],'unchanged typed helper source')
    result={'kind':'riverbench-typed-historical-timed-matched-compile-only','head':head,'tree':git('rev-parse','HEAD^{tree}'),'source_gate_sha256':sha(rawgate),'tools':tools,'cxxfilt':cxxfilt,'libraries':libraries,'old':old,'current':cur,'changed_archive_members':[n for n in CORE if old['core_objects'][n]['sha256']!=cur['core_objects'][n]['sha256']],'prior_same_source_raw_archive_equality_by_role':True,'current_individual_prior_members_exact':True,'both_role_individual_prior_members_exact':True,'new_timed_helper_distinct':True,'new_timed_elfs_not_prior_correctness':True,'old_typed_correctness_prior_pass':True,'new_timed_runtime_qualified':False,'timed_executed':False,'prior_old_correctness_proof_sha256':gate['typed_old_correctness']['proof_sha256'],'prior_old_correctness_stock_sha256':gate['old_correctness_stock']['proof_sha256'],'hard_draft_manifest_sha256':gate['prior_nonlaunchable_draft_manifest_sha256'],'hard_draft_review_sha256':gate['hard_draft_source_review_sha256'],'prior_static_proof_sha256':sha(prior_raw),'prior_typed_proof_sha256':[sha(tr_r),sha(tr_o)],'native_executed':False,'real_data_used':False,'performance_claim':False}
    (out/'manifest.json').write_text(json.dumps(result,sort_keys=True,indent=2)+'\n')
    paths=sorted(p for p in out.rglob('*') if p.is_file())
    rolefiles={'configure.log','compiler.log','helper-build.log','libtriplebit_core.a','riverbench-typed-timed-read','common.o','common.d','common.su','compile_commands.json','link.txt','helper-nm.txt','elf-headers.txt','elf-dynamic.txt','section.json'}|{'dep-'+Path(n).name+'.o.d' for n in CORE}
    need({p.relative_to(out).as_posix() for p in paths}=={'manifest.json'}|{role+'/'+n for role in ('old','current') for n in rolefiles},'closed 71 evidence leaves before checksum')
    need(all(not p.is_symlink() and 0<p.stat().st_size<=MEMBER_CAP for p in paths),'bounded raw artifact members')
    checksum=''.join(sha(read_regular(p))+'  '+p.relative_to(out).as_posix()+'\n' for p in paths)
    need(sum(p.stat().st_size for p in paths)+len(checksum)<=TOTAL_CAP,'original total static artifact cap')
    (out/'SHA256SUMS').write_text(checksum)
    print('RIVERBENCH_TYPED_HISTORICAL_TIMED_MATCHED_COMPILE_ONLY 2x21/27; no native, data, timing; exact both prior archives and 42 member pins; new helper and ELF')

def final_gate_model():
    import copy
    head='1'*40
    event={'created':True,'deleted':False,'forced':False,'before':'0'*40,'ref':'refs/heads/'+BRANCH,'after':head}
    exact_created_push(event,head)
    for key,wrong in [('created',False),('created',1),('deleted',True),('forced',True),('before','2'*40),('ref','refs/heads/main'),('after','3'*40),('after','0'*40)]:
        try:exact_created_push({**event,key:wrong},head)
        except ValueError:pass
        else:raise AssertionError('mutated first-created event admitted')
    for key in event:
        try:exact_created_push({k:v for k,v in event.items() if k!=key},head)
        except ValueError:pass
        else:raise AssertionError('missing first-created event coordinate admitted')
    gate=json.loads(read_regular(Path(__file__).parent/'SOURCE-GATE.json'))
    exact_stock_gate(gate)
    exact_timed_gate(gate)
    need(exact_timed_gate(gate,compile_only=True),'pure final compiler source gate; no compiler/native or root authorization')
    for section,key,wrong in [('old_correctness_stock','proof_sha256','0'*64),('old_correctness_stock','mac_named',0),('old_correctness_stock','attempt',2),('old_correctness_stock','all_four_actual_success',False),('typed_old_correctness','old_current_byte_identical',False),('timing_helper_scope','no_role_specific_capture_allocation',False)]:
        bad=copy.deepcopy(gate);bad[section][key]=wrong
        try:exact_timed_gate(bad,compile_only=True)
        except ValueError:pass
        else:raise AssertionError('mutated matched timing or OLD stock receipt admitted')
    for key,wrong in [('old_correctness_stock',None),('compiler_first_ref_gate_ready',False),('launch_enabled',True),('root_authorization',True),('hard_draft_source_review_sha256',[]),('prior_nonlaunchable_draft_manifest_sha256','0'*64)]:
        bad=copy.deepcopy(gate);bad[key]=wrong
        try:exact_timed_gate(bad,compile_only=True)
        except ValueError:pass
        else:raise AssertionError('mutated final source/compiler scope admitted')
    timing_receipt.selftest()
    for section,key,wrong in [('v3_full_stock_proof','combined_status','PARTIAL'),('v3_full_stock_proof','raw_proof_sha256','0'*64),('typed_current_correctness','second_independent_raw_sha256','0'*64),('typed_current_correctness','old_typed_correctness',True),('typed_current_correctness','scalar_count',0)]:
        bad=copy.deepcopy(gate);bad[section][key]=wrong
        try:exact_stock_gate(bad)
        except ValueError:pass
        else:raise AssertionError('mutated stock or typed receipt admitted')
    print('pure exact first-created event and stock/typed receipt models; no authority or native')
if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--selftest']:models();inventory_model();bounded_read_model();final_gate_model()
    else:
        need(len(sys.argv)==1,'no arbitrary arguments');main()
