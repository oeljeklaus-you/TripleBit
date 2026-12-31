"""Compiler-only fixed public Store helper; never launch any generated executable."""
import hashlib,json,os,re,shlex,shutil,subprocess,tarfile,stat
from pathlib import Path
if not __debug__: raise RuntimeError('optimized Python disables strict actual compiler grammar')
import uniprot_static_section_witness as section
BRANCH='validation/uniprot-initial-build-a-matched-compile-only-v2-20261231'
BASE='06c30343ebff27bcc0e8320adc81839478704846'
TREE='10622b588a1fcb21209e9ca5b48cb7c61f9d03a9'
ROOT='.github/benchmarks/uniprot-initial-build-a'
HELPER=ROOT+'/uniprot_version_read.cpp'
SECTION=ROOT+'/uniprot_static_section_witness.py'
GATE=ROOT+'/COMMON-SOURCE-MANIFEST.json'
SCRIPT=ROOT+'/compile_versions.py'
WORKFLOW='.github/workflows/uniprot-initial-build-a-compile-only.yml'
MACRO='TRIPLEBIT_PRIVATE_INITIAL_BUILD_GROUP_MEMO'
def role_flag(mode):
    if type(mode) is not int or mode not in (0,1):raise ValueError('exact role mode 0 or 1')
    return '-D'+MACRO+'='+str(mode)
def strip_role_flag(argv,mode):
    flag=role_flag(mode)
    if argv.count(flag)!=1 or sum(x.startswith('-D'+MACRO) for x in argv)!=1:raise ValueError('exact one fixed role flag')
    return [x for x in argv if x!=flag]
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
    if raw in GATE_IO:return 'fixed-gate-io'
    if raw in C_RUNTIME:return 'cxx-runtime'
    if dem=='std::chrono::_V2::steady_clock::now()':return 'fixed-steady-clock'
    need(not any(x in dem.lower() for x in DENIED),'forbidden direct helper symbol '+dem)
    if re.match(r'^triplebit::Store::(build|select|size|explain)\(',dem):return 'public-store:'+dem.split('Store::',1)[1].split('(',1)[0]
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
    need({r['category'] for r in rows if r['category'].startswith('public-')}=={'public-store:build','public-store:select','public-store:size','public-store:explain','public-parse-query'} and sum(r['category']=='fixed-steady-clock' for r in rows)==1,'actual genuine public APIs only')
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
def configured_inventory(rows,src,build,mode):
    need(type(rows) is list and len(rows)==len(OBJECTS)==27,'exact configured count')
    configured={};core={}
    for row,obj in zip(rows,OBJECTS):
        need(type(row) is dict and set(row)=={'directory','file','output','command'} and row['directory']==str(build) and row['output']==obj,'exact ordered configured target identity')
        target,f=obj.removeprefix('CMakeFiles/').split('.dir/',1);f=f[:-2]
        need(row['file']==str(src/f),'exact configured source ownership')
        includes=[str(src/'include'),str(src/'src')] if target=='triplebit_core' else [str(src/'include')]
        want=[COMPILER]+['-I'+x for x in includes]+[role_flag(mode),'-O3','-DNDEBUG','-std=c++20','-o',obj,'-c',str(src/f)]
        need(shlex.split(row['command'])==want,'exact one role macro configured argv '+obj)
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
    assert classify('x','std::chrono::_V2::steady_clock::now()')=='fixed-steady-clock'
    for x in ('triplebit::Store::build_analyzed()','triplebit::Store::open()','std::filesystem::create_directory()','std::thread::thread()','std::chrono::_V2::system_clock::now()'):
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
        args=[COMPILER]+['-I'+n for n in inc]+[role_flag(0),'-O3','-DNDEBUG','-std=c++20','-o',o,'-c',str(src/f)]
        rows.append({'directory':str(build),'file':str(src/f),'output':o,'command':shlex.join(args)})
    _,core=configured_inventory(rows,src,build,0)
    import copy
    for mode in range(6):
        bad=copy.deepcopy(rows)
        if mode==0:bad[-1]['output']='CMakeFiles/foreign.dir/foreign.cpp.o'
        elif mode==1:bad[-1]['command']+=' -std=c++23'
        elif mode==2:bad[0]['command']+=' -I/foreign'
        elif mode==3:bad[0]['command']+=' -DOTHER=1'
        elif mode==4:bad[-1]['file']='/foreign/extra.cpp'
        else:bad[-1],bad[-2]=bad[-2],bad[-1]
        try:configured_inventory(bad,src,build,0)
        except (ValueError,AssertionError):pass
        else:raise AssertionError('foreign or altered configured recipe accepted')
    # Every role must have exactly one uniform target macro. Test mode1 and
    # reject missing, duplicate, wrong-mode and foreign definitions.
    rows_on=copy.deepcopy(rows)
    for row in rows_on:row['command']=row['command'].replace(role_flag(0),role_flag(1))
    _,core_on=configured_inventory(rows_on,src,build,1)
    assert all(strip_role_flag(core[n],0)==strip_role_flag(core_on[n],1) for n in CORE)
    for mutant in ('missing','duplicate','wrong','foreign'):
        bad=copy.deepcopy(rows)
        text=bad[-1]['command']
        if mutant=='missing':text=text.replace(role_flag(0)+' ','',1)
        if mutant=='duplicate':text=text.replace(role_flag(0),role_flag(0)+' '+role_flag(0),1)
        if mutant=='wrong':text=text.replace(role_flag(0),role_flag(1),1)
        if mutant=='foreign':text+=' -DOTHER=1'
        bad[-1]['command']=text
        try:configured_inventory(bad,src,build,0)
        except (ValueError,AssertionError):pass
        else:raise AssertionError('invalid role macro accepted')
    for invalid in (None,False,True,-1,2,'0'):
        try:role_flag(invalid)
        except ValueError:pass
        else:raise AssertionError('invalid mode accepted')
    links=[[AR,'qc','libtriplebit_core.a']+['CMakeFiles/triplebit_core.dir/'+n+'.o' for n in CORE],[RANLIB,'libtriplebit_core.a']]
    cmds=[]
    for a in core.values():
        i=a.index('-o');o=a[i+1];cmds.append(a[:i]+['-MD','-MT',o,'-MF',o+'.d']+a[i:])
    raw=('Change Dir: '+repr(str(build))+'\nRun Build Command(s): /usr/local/bin/cmake -E env VERBOSE=1 /usr/bin/gmake -f Makefile -j2 triplebit_core\n'+'\n'.join(shlex.join(a) for a in cmds+links)+'\n').encode()
    assert len(core_log_inventory(raw,core,links,build,src)['actual_core_driver_rows'])==21
    duplicate=shlex.join(cmds[0]).encode()
    mutants=(raw.replace(role_flag(0).encode(),b'',1),raw.replace(role_flag(0).encode(),(role_flag(0)+' '+role_flag(0)).encode(),1),raw.replace(role_flag(0).encode(),role_flag(1).encode(),1),raw.replace(b'-O3',b'-O2',1),raw.replace(b'.o.d',b'.wrong.d',1),raw+duplicate+b'\n',raw.replace(AR.encode(),b'/foreign/ar',1),raw+b'env '+duplicate+b'\n',raw+b'cd /proof/work/build && /usr/bin/env '+duplicate+b'\n',raw+b'ar q extra.a extra.o\n',raw+b'/usr/bin/g++ -o extra.o -c extra.cpp\n',raw+b'# hidden command\n',raw+b'bash -c true\n',raw+b'cmake -E env anything\n')
    for bad in mutants:
        try:core_log_inventory(bad,core,links,build,src)
        except (ValueError,AssertionError):pass
        else:raise AssertionError('bad actual command accepted')
    print('pure 6 gate positive/18 prohibited,4 stack +10 configured +6 mode +14 closed actual log negatives; no compiler')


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

def build_role(role,repo,meta,work,out,helper,mode):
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
    conf=['cmake','-S',str(src),'-B',str(build),'-G','Unix Makefiles','-DBUILD_TESTING=OFF','-DBUILD_SHARED_LIBS=OFF','-DTRIPLEBIT_INSTALL_MEMORY_EXPLORER=OFF','-DCMAKE_BUILD_TYPE=Release','-DCMAKE_EXPORT_COMPILE_COMMANDS=ON',f'-DCMAKE_CXX_COMPILER={COMPILER}',f'-DCMAKE_AR={AR}',f'-DCMAKE_RANLIB={RANLIB}','-DCMAKE_CXX_COMPILER_LAUNCHER=','-DCMAKE_EXE_LINKER_FLAGS=','-DCMAKE_CXX_FLAGS='+role_flag(mode)]
    with (out/'configure.log').open('xb') as log:
        subprocess.run(conf,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=120)
    rows=json.loads(read_regular(build/'compile_commands.json'))
    configured,core=configured_inventory(rows,src,build,mode)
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
    obj=build/'common.o';dep=build/'common.d';exe=build/'uniprot-version-read'
    hcmd=[COMPILER,'-O3','-DNDEBUG','-std=c++20','-fPIE','-fstack-protector-strong','-D_FORTIFY_SOURCE=2',role_flag(mode),'-fstack-usage','-I'+str(src/'include'),'-MD','-MF',str(dep),'-c',str(helper),'-o',str(obj)]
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
    result={'role':role,'macro':MACRO,'macro_value':mode,'commit':meta['commit'],'pre':before,'post':after,'configure':conf,'configured_recipes':configured,'core_objects':objects,'archive_recipes':links,'actual_core_log':actual_log,'helper_compile':hcmd,'helper_link':recipe,'helper_symbols':sym,'helper_stack_frames':stack,'helper_section_sha256':sha((out/'section.json').read_bytes()),'dynamic_needed':dynamic,'binary':file_info(exe),'helper':file_info(obj),'helper_deps':hd,'archive':file_info(archive)}
    need(all(0<(out/n).stat().st_size<=TEXT_CAP for n in ('compiler.log','configure.log','helper-build.log')),'bounded complete logs')
    shutil.rmtree(build);shutil.rmtree(src)
    return result

def main():
    root=Path.cwd().resolve()
    need(os.environ['GITHUB_REF']=='refs/heads/'+BRANCH and os.environ['GITHUB_RUN_ATTEMPT']=='1' and os.environ['GITHUB_EVENT_NAME']=='push' and os.environ['RUNNER_OS']=='Linux' and os.environ.get('LC_ALL')=='C.UTF-8','exact first compile-only branch')
    head=git('rev-parse','HEAD')
    need(head==os.environ['GITHUB_SHA'] and git('show','-s','--format=%P','HEAD')==BASE and git('rev-parse',BASE+'^{tree}')==TREE,'exact one validation child of A V4 source')
    entries=git('diff','--name-status','HEAD^','HEAD').splitlines()
    need(not git('status','--porcelain') and len(entries)==5 and set(entries)=={'A\t'+p for p in (WORKFLOW,HELPER,SECTION,GATE,SCRIPT)},'exact five validation-only additions, inherited workflows unchanged')
    inherited=checked(['git','ls-tree','-r','HEAD^','.github/workflows'])
    child=checked(['git','ls-tree','-r','HEAD','.github/workflows'])
    need(inherited==b''.join(row+b'\n' for row in child.splitlines() if not row.endswith(b'\t'+WORKFLOW.encode())),'exact unchanged inherited workflows')
    checked(['git','diff','--check','HEAD^','HEAD'])
    gate=json.loads(read_regular(root/GATE,TEXT_CAP))
    need(gate['source']['commit']==BASE and gate['source']['tree']==TREE and gate['source']['leaves']==1497 and gate['source']['dirs']==54 and gate['source']['canonical_leaf_inventory_sha256']=='e10a41748183f39fa7c6f04f54bd92e448bbc78ea8af92db1674ff241ecf8702','exact same A V4 source inventory')
    need(gate['macro']==MACRO and gate['roles']=={'control':0,'candidate':1} and gate['role_order']==['control','candidate','candidate','control'] and gate['helper']['wire_mode_each_role']==0 and gate['helper']['argv']==[] and not any(gate[k] for k in ('native','remote_mutation','benchmark')),'exact A matched source role gate')
    need(gate['candidate_focused']['head']==BASE and gate['candidate_focused']['tree']==TREE and gate['candidate_focused']['sha256']=='0d011c1e402bee7cf4c6004dc4427cb3a4a80e46540a04d1cd3afdc850ed5dcc' and gate['candidate_focused']['run']==52967073298 and gate['candidate_focused']['job']==163993684104 and gate['candidate_focused']['artifact']==18330583792,'exact independent A focused authority')
    need(gate['candidate_stock']['head']==BASE and gate['candidate_stock']['tree']==TREE and gate['candidate_stock']['artifact_count']==0 and gate['candidate_stock']['run']==52967073232 and gate['candidate_stock']['sha256']=='2122213d5e2c4a13ec64d7cc79e2291c356a9456920b8a272d1c469fd6c2b40a' and gate['candidate_stock']['success_jobs']==[163993681990,163993682309,163993682323,163993682517] and gate['candidate_stock']['skipped_release_jobs']==[163993684937,164005891570],'exact independent A stock authority (external exact proof review required)')
    need(gate['prior_static']['run']==52959689295 and gate['prior_static']['sha256']=='7c9f6fb5acfcdbd617f20d3aa5ce0070bc4ca594a7ceac5573803ca4009f6538' and gate['prior_static']['focused_artifact']==18327536939,'exact prior mode raw authority')
    need(set(gate['role_raw_pins'])=={'control','candidate'} and all(set(v['core_objects'])==set(CORE) for v in gate['role_raw_pins'].values()),'exact prior A mode-specific raw pins')
    for k in ('CXXFLAGS','CPPFLAGS','CFLAGS','LDFLAGS'):os.environ.pop(k,None)
    tools={n:tool(n) for n in TOOLS}
    need(all(tools[n]['path']==n and tools[n]['sha256']==v for n,v in TOOLS.items()),'exact original reviewed compiler/binutils bytes')
    cxxfilt=tool('/usr/bin/c++filt')
    libraries={n:file_info(Path(n).resolve(strict=True)) for n in LIBS}
    need(cxxfilt==gate['historical_cxxfilt'] and libraries==gate['historical_libraries'],'exact historical actual link/static tool bytes')
    work=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)/'uniprot-version-compiler'
    out=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)/'uniprot-version-compile-only'
    need(not work.exists() and not out.exists(),'fresh compile-only scopes');work.mkdir();out.mkdir()
    hdir=work/'helper';hdir.mkdir();helper=hdir/'uniprot_version_read.cpp'
    helper.write_bytes(read_regular(root/HELPER))
    need(blob(read_regular(helper))==gate['helper']['git_blob'] and sha(read_regular(helper))==gate['helper']['sha256'] and helper.stat().st_size==gate['helper']['size'],'exact reviewed invariant common helper')
    control=build_role('control',root,gate['source'],work,out/'control',helper,0)
    candidate=build_role('candidate',root,gate['source'],work,out/'candidate',helper,1)
    need(control['commit']==candidate['commit']==BASE and control['pre']==control['post']==candidate['pre']==candidate['post'],'exact same role source pre/post')
    need(control['macro_value']==0 and candidate['macro_value']==1 and control['macro']==candidate['macro']==MACRO,'exact control/candidate macro metadata')
    need(control['configure'][:-1]==candidate['configure'][:-1] and control['configure'][-1]=='-DCMAKE_CXX_FLAGS='+role_flag(0) and candidate['configure'][-1]=='-DCMAKE_CXX_FLAGS='+role_flag(1),'exact configured macro-only difference')
    need(set(control['configured_recipes'])==set(candidate['configured_recipes'])==set(OBJECTS),'exact both 27 configured targets')
    for k in OBJECTS:
        need(strip_role_flag(control['configured_recipes'][k],0)==strip_role_flag(candidate['configured_recipes'][k],1),'exact same normalized 27 configured recipes')
    def actual_by_source(record,mode):
        out={}
        for argv in record['actual_core_log']['actual_core_driver_rows']:
            source=argv[argv.index('-c')+1]
            need(source not in out,'unique actual source row')
            out[source]=strip_role_flag(argv,mode)
        return out
    need(len(actual_by_source(control,0))==21 and actual_by_source(control,0)==actual_by_source(candidate,1),'exact same normalized 21 actual driver recipes')
    need(control['archive_recipes']==candidate['archive_recipes'] and control['actual_core_log']['actual_archive_rows']==candidate['actual_core_log']['actual_archive_rows'],'exact same archive recipes')
    need(read_regular(out/'control/common.o')==read_regular(out/'candidate/common.o') and control['helper']==candidate['helper']==gate['historical_helper_raw'] and strip_role_flag(control['helper_compile'],0)==strip_role_flag(candidate['helper_compile'],1) and control['helper_link']==candidate['helper_link'],'identical raw common helper and exact matched build recipes')
    need(control['helper_deps']==candidate['helper_deps'] and control['dynamic_needed']==candidate['dynamic_needed'] and control['helper_symbols']==candidate['helper_symbols'] and control['helper_stack_frames']==candidate['helper_stack_frames'] and control['helper_section_sha256']==candidate['helper_section_sha256'],'matched raw helper dependencies, symbols, stack sections and dynamic libraries')
    need(control['helper_deps']['repository']=={'include/triplebit.hpp':'9356be6b7a1e97e1f7d1a83572253cb3c1820241'},'exact invariant public helper header')
    changed=[]
    for name,result in (('control',control),('candidate',candidate)):
        expected=gate['role_raw_pins'][name]
        need(result['archive']==expected['archive'],'exact prior A role archive, no approximate gate')
        need({n:{'bytes':v['bytes'],'sha256':v['sha256']} for n,v in result['core_objects'].items()}==expected['core_objects'],'exact prior A role core object identities')
    for n in CORE:
        a=control['core_objects'][n];b=candidate['core_objects'][n]
        need(a['deps']==b['deps'],'exact same raw role dependency closure and system bytes')
        need(a['member']==b['member'],'exact matched archive member name')
        left=checked([AR,'p',out/'control/libtriplebit_core.a',a['member']]);right=checked([AR,'p',out/'candidate/libtriplebit_core.a',b['member']])
        need({'bytes':len(left),'sha256':sha(left)}=={'bytes':a['bytes'],'sha256':a['sha256']} and {'bytes':len(right),'sha256':sha(right)}=={'bytes':b['bytes'],'sha256':b['sha256']},'exact raw two role member identity')
        if left!=right:changed.append(n)
    need(changed==['src/storage/storage.cpp'] and control['archive']!=candidate['archive'] and control['binary']!=candidate['binary'],'exact 20 raw equal; storage-only delta and distinct role ELF/archive')
    need(all(tool(n)==x for n,x in tools.items()) and tool('/usr/bin/c++filt')==cxxfilt and libraries=={n:file_info(Path(n).resolve(strict=True)) for n in LIBS},'unchanged compiler/static tools and link libraries')
    need(sha(read_regular(helper))==gate['helper']['sha256'],'unchanged common helper source')
    result={'kind':'uniprot-initial-build-a-matched-compile-only','head':head,'tree':git('rev-parse','HEAD^{tree}'),'source_gate_sha256':sha(read_regular(root/GATE,TEXT_CAP)),'tools':tools,'cxxfilt':cxxfilt,'libraries':libraries,'control':control,'candidate':candidate,'changed_archive_members':changed,'native_executed':False,'real_data_used':False,'performance_claim':False}
    (out/'manifest.json').write_text(json.dumps(result,sort_keys=True,indent=2)+'\n')
    paths=sorted(p for p in out.rglob('*') if p.is_file())
    need(all(not p.is_symlink() and 0<p.stat().st_size<=MEMBER_CAP for p in paths),'bounded raw artifact members')
    checksum=''.join(sha(read_regular(p))+'  '+p.relative_to(out).as_posix()+'\n' for p in paths)
    need(sum(p.stat().st_size for p in paths)+len(checksum)<=TOTAL_CAP,'original total static artifact cap')
    (out/'SHA256SUMS').write_text(checksum)
    print('UNIPROT_INITIAL_BUILD_A_MATCHED_COMPILE_ONLY 2x21/27; no native, data, timing')

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--selftest']:models();inventory_model();bounded_read_model()
    else:
        need(len(sys.argv)==1,'no arbitrary arguments');main()
