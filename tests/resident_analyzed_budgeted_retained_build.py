"""Exact source-pinned compile-only public API helper. Never launch any built executable."""
import hashlib,json,os,re,shlex,shutil,subprocess,tarfile
from pathlib import Path
BRANCH='validation/resident-analyzed-budgeted-retained-build-only-20261231'
BASE='e3746567dbf75f645d3adcc84350ae9a680279ac'
TREE='6a9bfe4b552370852c1594266dab9326b38742d3'
PREVIOUS_BRANCH='validation/resident-analyzed-build-full-linux-20261231, validation/resident-analyzed-budgeted-focused-20261231, validation/resident-analyzed-budgeted-full-linux-20261231'
HELPER='tests/resident_analyzed_budgeted_retained.cpp'
READER='tests/resident_analyzed_budgeted_retained_validate.py'
SCRIPT='tests/resident_analyzed_budgeted_retained_build.py'
WORKFLOW='.github/workflows/resident-analyzed-budgeted-retained-build-only.yml'
CMAKE_FRAGMENT='\n# Isolated compiler-only helper (temporary exported CMake only).\nadd_executable(triplebit_resident_analyzed_budgeted_retained tests/resident_analyzed_budgeted_retained.cpp)\ntarget_link_libraries(triplebit_resident_analyzed_budgeted_retained PRIVATE triplebit_core)\n'
PRODUCT_PINS={"CMakeLists.txt":"485822e89ccd443a643445cb1552fd931f0a4926","include/triplebit.hpp":"e4b41cc442c6c1fcf1a9fe2d36f087c22d4bf212","src/query/aggregate_producer_test.hpp":"c30acf33d95eaaf2ae54719081b4b8aeb1046c92","src/query/algebra.cpp":"ff211b2f0a289254dc98c41dee3e9cae16811607","src/query/basic_root_test.hpp":"e00a6feacf80ed23b3528b4e7068875f607cdd01","src/query/execution.cpp":"2e2961bc2cfc3ab51eebf3bec8c707eafbc2a6da","src/storage/graph.hpp":"39da06bdff6c13ba880b81d18180640d67d9c736","src/storage/ordered_probe_test.hpp":"78b0c38cf7880285c7399dedd9b90d36165b81de","src/storage/storage.cpp":"6d414290cb474d84ce6c06ff569458dc419b3788","tests/aggregate_producer.cpp":"f25bc08934772c092a45e71c36ecdc3e6e9be5b1","tests/physical_basic_root.cpp":"05f3275d8c5cede74c948507c263c93908d701c0","tests/physical_ordered_pair.cpp":"c69f6a2b5153e4612001d8d956d002c43a39390f","tests/physical_plan_combined_expected.json":"65ad8209449472ab0eda5f262ed84a6613c4cd83","tests/resident_analyzed_build.cpp":"443ce4f40d56ccfbc901ef98600d619715623e92"}
def git(*args):return subprocess.check_output(['git',*args])
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def info(p):
    b=p.read_bytes();return {'sha256':sha(b),'bytes':len(b)}
def run(cmd,**kw):
    print('+',shlex.join([str(x) for x in cmd]),flush=True)
    return subprocess.run(cmd,check=True,**kw)

# Direct references in the helper only; core/product internals are separately
# source pinned and are not claimed free of normal library or filesystem APIs.
C_RUNTIME={'_GLOBAL_OFFSET_TABLE_','_Unwind_Resume','__errno_location','__gxx_personality_v0',
           '__dso_handle','__cxa_atexit','__cxa_allocate_exception','__cxa_free_exception',
           '__cxa_throw','__cxa_begin_catch','__cxa_end_catch','__cxa_rethrow','__cxa_pure_virtual',
           '__cxa_guard_acquire','__cxa_guard_release','__cxa_guard_abort','__cxa_bad_cast','__stack_chk_fail',
           '__libc_single_threaded','memcmp','memcpy','memmove','memset','strlen','strcmp',
           'strncmp','memchr','read','write','_Exit'}
CXX_PREFIXES=('std::ios_base::','std::basic_ios<','std::basic_streambuf<',
              'std::basic_istream<','std::istream::','std::basic_ostream<','std::ostream::',
              'std::__cxx11::basic_string<','std::string::','std::basic_string_view<',
              'std::allocator<','std::basic_string<','std::locale::','std::ctype<char>','std::ctype_base::','std::__throw_',
              'std::runtime_error','std::logic_error','std::length_error','std::bad_cast','std::exception','std::bad_alloc','std::bad_array_new_length',
              'std::bad_function_call','std::__ostream_insert','std::operator<<',
              'std::vector<','std::_Sp_counted_base<','std::terminate()','std::uncaught_exception()','std::uncaught_exceptions()',
              'std::use_facet<std::ctype<char>','std::use_facet<std::num_put<')
DENIED_CXX=('filesystem','filebuf','ifstream','ofstream','fstream','thread','pthread','future',
            'async','mutex','condition_variable','semaphore','socket','connect(','spawn','fork(',
            'exec(','system(','popen','fopen','fclose','open(','close(','dup(','pipe(','fcntl',
            'getenv','dlopen','dlsym','random_device','exit(')
REQUIRED_STORE={'build','build_analyzed','build_analyzed_budgeted','select','explain','size'}
NEEDED={'libpcre2-8.so.0','libcrypto.so.3','libstdc++.so.6','libm.so.6','libgcc_s.so.1','libc.so.6'}
def classify(raw,dem):
    # Raw libc/ABI names explicitly bounded. No direct arbitrary syscalls or
    # arbitrary demangled C++ methods. std stream and allocation ABI only.
    # Actual GNU13 iostream constructor initialization from the first compiled helper object.
    if raw=='_ZSt21ios_base_library_initv' or dem=='std::ios_base_library_init()':
        assert raw=='_ZSt21ios_base_library_initv' and dem=='std::ios_base_library_init()'
        return 'standard-stream-init'
    if raw in C_RUNTIME:return 'gate-io' if raw in {'read','write'} else ('isolated-exit' if raw=='_Exit' else 'cxx-runtime')
    if dem=='std::chrono::_V2::steady_clock::now()':return 'clock'
    if any(x in dem.lower() for x in DENIED_CXX):raise AssertionError('forbidden direct helper symbol '+dem)
    mm=re.match(r'^triplebit::Store::(build_analyzed_budgeted|build_analyzed|build|select|explain|size)\(',dem)
    if mm:return 'public-store:'+mm[1]
    if dem in ('std::cout','std::cerr'):return 'standard-stream'
    if dem.startswith(('operator new(','operator new[](','operator delete(','operator delete[](')):return 'cxx-allocation'
    for prefix in ('typeinfo for ','typeinfo name for ','vtable for ','VTT for ','construction vtable for '):
        if dem.startswith(prefix):
            dem=dem[len(prefix):]
            if dem in ('__cxxabiv1::__class_type_info','__cxxabiv1::__si_class_type_info','__cxxabiv1::__vmi_class_type_info'):return 'cxx-rtti'
            if any(dem.startswith(x) for x in CXX_PREFIXES):return 'cxx-rtti'
            raise AssertionError('unreviewed helper RTTI '+dem)
    if any(dem.startswith(x) for x in CXX_PREFIXES):return 'cxx-runtime'
    # libstdc++ stream insertion can carry a leading demangled return type.
    if re.match(r'^std::(?:basic_ostream<.*|ostream)& std::(?:__ostream_insert|operator<<|basic_ostream<|ostream::)',dem):return 'standard-stream'
    raise AssertionError('unreviewed direct helper symbol '+raw+' '+dem)
def classify_all(symbols):
    assert symbols and len({r['raw'] for r in symbols})==len(symbols)
    for row in symbols:
        assert row['type'] in ('U','w','v')
        row['category']=classify(row['raw'],row['demangled'])
    assert {'read','write','_Exit'}<={r['raw'] for r in symbols}
    assert sum(r['category']=='clock' for r in symbols)==1
    assert {r['category'].split(':',1)[1] for r in symbols if r['category'].startswith('public-store:')}==REQUIRED_STORE
    return symbols
def dependency_inventory(text,source,build,helper_object):
    flat=text.replace('\\\n',' ')
    lhs,rhs=flat.split(':',1)
    assert len(shlex.split(lhs))==1
    assert (build/shlex.split(lhs)[0]).resolve()==helper_object.resolve()
    paths=[(build/p).resolve() for p in shlex.split(rhs)]
    assert paths and len(paths)==len(set(paths))
    repo=[p.relative_to(source).as_posix() for p in paths if p.is_relative_to(source)]
    assert set(repo)=={HELPER,'include/triplebit.hpp'} and len(repo)==2
    system=[str(p) for p in paths if not p.is_relative_to(source)]
    assert system and all(p.startswith(('/usr/include/','/usr/lib/gcc/','/usr/lib/')) for p in system)
    return {'repository':repo,'system_count':len(system),'system':system}
def check_archive_order(expected,actual):
    assert len(expected)==21 and len(set(expected))==21 and actual==expected
def dynamic_inventory(raw):
    assert not re.search(r'\((?:RPATH|RUNPATH)\)',raw)
    needed=re.findall(r'\(NEEDED\)\s+Shared library: \[([^\]]+)\]',raw)
    assert len(needed)==len(NEEDED) and set(needed)==NEEDED
    return needed
def selftest():
    # Synthetic classification controls. Real object symbols are independently
    # emitted and checked only after the authorized compiler-only build.
    sym=[{'raw':x,'type':'U','demangled':x} for x in ['read','write','_Exit','memcpy','__errno_location','__cxa_throw']]
    sym+=[{'raw':'clock_mangled','type':'U','demangled':'std::chrono::_V2::steady_clock::now()'}]
    sym+=[{'raw':'store_'+x,'type':'U','demangled':'triplebit::Store::'+x+'()'} for x in sorted(REQUIRED_STORE)]
    sym+=[{'raw':'stream','type':'U','demangled':'std::basic_ostream<char, std::char_traits<char> >::flush()'}]
    sym+=[{'raw':'derived_rtti','type':'U','demangled':'vtable for __cxxabiv1::__si_class_type_info'}]
    sym+=[{'raw':'_ZSt21ios_base_library_initv','type':'U','demangled':'std::ios_base_library_init()'}]
    assert len(classify_all([dict(x) for x in sym]))==16
    invalid=[('open','open'),('close','close'),('socket','socket'),('pthread_create','pthread_create'),
             ('fork','fork'),('execve','execve'),('dup2','dup2'),('syscall','syscall'),
             ('x','std::filesystem::create_directory()'),('x','std::basic_filebuf<char>::open()'),
             ('x','std::thread::thread()'),('x','triplebit::Store::open()'),
             ('x','std::chrono::_V2::system_clock::now()'),('getenv','getenv'),
             ('_ZSt21ios_base_library_initv','std::ios_base_library_init_bad()'),('different','std::ios_base_library_init()')]
    for raw,dem in invalid:
        try:classify(raw,dem)
        except AssertionError:pass
        else:raise AssertionError('unexpected symbol acceptance '+raw+' '+dem)
    source=Path('/proof/source');build=Path('/proof/build');helper_object=build/'helper.o'
    dep='helper.o: /proof/source/'+HELPER+' /proof/source/include/triplebit.hpp /usr/include/unistd.h\n'
    assert len(dependency_inventory(dep,source,build,helper_object)['repository'])==2
    for malformed in (dep.replace('include/triplebit.hpp','src/storage/graph.hpp'),dep.replace(' /usr/include/unistd.h',' /tmp/private.h'),dep.replace('helper.o:','other.o:')):
        try:dependency_inventory(malformed,source,build,helper_object)
        except AssertionError:pass
        else:raise AssertionError('invalid dependency inventory')
    good=['m'+str(i)+'.o' for i in range(21)]
    check_archive_order(good,good)
    for bad in (list(reversed(good)),good[:-1],good[:-1]+[good[0]]):
        try:check_archive_order(good,bad)
        except AssertionError:pass
        else:raise AssertionError('invalid archive order')
    dyn='\n'.join('  (NEEDED) Shared library: ['+x+']' for x in sorted(NEEDED))
    assert set(dynamic_inventory(dyn))==NEEDED
    for bad in (dyn+'\n (RUNPATH) Library runpath: [/tmp/x]',dyn+'\n (NEEDED) Shared library: [libother.so]',dyn.replace('libcrypto.so.3','libcrypto.so.4')):
        try:dynamic_inventory(bad)
        except AssertionError:pass
        else:raise AssertionError('invalid dynamic metadata')
    print('RABUDGET_STATIC_AUDIT_MODEL_EXACT 16 allowed symbols 16 negative, 3 dependency negatives, 3 archive-order negatives, 3 dynamic negatives')

def main():
    assert os.environ['GITHUB_REF']=='refs/heads/'+BRANCH and os.environ['GITHUB_EVENT_NAME']=='push'
    assert os.environ['GITHUB_RUN_ATTEMPT']=='1' and os.environ['RUNNER_OS']=='Linux'
    root=Path.cwd().resolve()
    head=git('rev-parse','HEAD').decode().strip()
    assert head==os.environ['GITHUB_SHA']
    assert git('show','-s','--format=%P','HEAD').decode().strip()==BASE
    assert git('rev-parse','HEAD^^{tree}').decode().strip()==TREE
    assert not git('status','--porcelain')
    run(['git','diff','--check','HEAD^','HEAD'])
    changed=set(git('diff','--name-only','-z','HEAD^','HEAD').decode().split('\0')[:-1])
    assert changed=={'.github/workflows/ci.yml',HELPER,READER,SCRIPT,WORKFLOW}
    oldci=git('show','HEAD^:.github/workflows/ci.yml')
    oldline=('branches-ignore: ['+PREVIOUS_BRANCH+']').encode()
    assert oldci.count(oldline)==1
    assert Path('.github/workflows/ci.yml').read_bytes()==oldci.replace(oldline,('branches-ignore: ['+PREVIOUS_BRANCH+', '+BRANCH+']').encode())
    for name,h in PRODUCT_PINS.items():
        assert blob(Path(name).read_bytes())==h==git('rev-parse','HEAD:'+name).decode().strip()==git('rev-parse','HEAD^:'+name).decode().strip()
    work=Path(os.environ['RUNNER_TEMP'])/'resident-analyzed-budgeted-retained-compiler'
    out=Path(os.environ['RUNNER_TEMP'])/'resident-analyzed-budgeted-retained-build-only'
    assert not work.exists() and not out.exists()
    work.mkdir();out.mkdir()
    source=work/'source';source.mkdir()
    tar=work/'source.tar'
    with tar.open('wb') as f:run(['git','archive','--format=tar','HEAD'],stdout=f)
    with tarfile.open(tar) as f:
        members=f.getmembers()
        assert members and len({m.name for m in members})==len(members)
        for m in members:
            p=Path(m.name)
            assert not p.is_absolute() and '..' not in p.parts and (m.isfile() or m.isdir())
        f.extractall(source,filter='data')
    tar.unlink()
    for name,h in PRODUCT_PINS.items():assert blob((source/name).read_bytes())==h
    for name in (HELPER,READER,SCRIPT,WORKFLOW):assert (source/name).read_bytes()==(root/name).read_bytes()
    cmake=source/'CMakeLists.txt';original=cmake.read_bytes()
    assert blob(original)==PRODUCT_PINS['CMakeLists.txt']
    cmake.write_bytes(original+CMAKE_FRAGMENT.encode())
    for k in ('CXXFLAGS','CPPFLAGS','CFLAGS','LDFLAGS'):os.environ.pop(k,None)
    compiler=str(Path('/usr/bin/c++').resolve(strict=True))
    assert compiler=='/usr/bin/x86_64-linux-gnu-g++-13'
    version=subprocess.check_output([compiler,'--version']).decode()
    assert '13.3.0' in version
    compiler_info=info(Path(compiler))
    build=work/'build'
    configure=['cmake','-S',str(source),'-B',str(build),'-G','Unix Makefiles',
               '-DCMAKE_CXX_COMPILER='+compiler,'-DCMAKE_BUILD_TYPE=Release','-DBUILD_TESTING=ON',
               '-DBUILD_SHARED_LIBS=OFF','-DCMAKE_EXPORT_COMPILE_COMMANDS=ON',
               '-DTRIPLEBIT_EXPERIMENTAL_PHYSICAL_ORDERED_PAIR=OFF','-DCMAKE_CXX_FLAGS=','-DCMAKE_EXE_LINKER_FLAGS=']
    with (out/'compiler.log').open('wb') as log:
        run(configure,stdout=log,stderr=subprocess.STDOUT)
        rows=json.loads((build/'compile_commands.json').read_text());assert len(rows)==67
        compiler_cmake=list((build/'CMakeFiles').glob('*/CMakeCXXCompiler.cmake'))
        assert len(compiler_cmake)==1
        cfg=compiler_cmake[0].read_text()
        assert 'set(CMAKE_CXX_COMPILER_ID "GNU")' in cfg and 'set(CMAKE_CXX_COMPILER_VERSION "13.3.0")' in cfg
        # Actual configured commands, all default/nohook, exact target boundaries.
        bysrc={};outputs=set();core={};normalized=[];helper_count=0
        for q in rows:
            args=q.get('arguments') or shlex.split(q['command'])
            assert args[0]==compiler and args.count('-c')==args.count('-o')==1
            cwd=Path(q['directory']).resolve(strict=True);assert cwd==build.resolve(strict=True)
            src=Path(q['file']).resolve(strict=True).relative_to(source).as_posix()
            assert (cwd/args[args.index('-c')+1]).resolve(strict=True)==source/src
            obj=(cwd/args[args.index('-o')+1]).resolve().relative_to(cwd).as_posix()
            mm=re.fullmatch(r'CMakeFiles/([^/]+)\.dir/'+re.escape(src)+r'\.o',obj);assert mm
            target=mm[1];assert obj not in outputs;outputs.add(obj)
            if q.get('output') is not None:assert (cwd/q['output']).resolve()==cwd/obj
            bysrc.setdefault(src,set()).add(target)
            flags=[a for a in args if a.startswith(('-DTRIPLEBIT_','-UTRIPLEBIT_'))]
            scalar=(target=='triplebit_swar_decode_scalar_test')
            assert flags==(['-DTRIPLEBIT_FORCE_SCALAR_ID_DECODE=1'] if scalar else [])
            assert not any('sanitize' in a or a=='-fno-omit-frame-pointer' for a in args)
            if target=='triplebit_core':
                h=git('rev-parse','HEAD:'+src).decode().strip()
                assert h==git('rev-parse','HEAD^:'+src).decode().strip()==blob((source/src).read_bytes())
                core[obj]=dict(source=src,blob=h)
            if target=='triplebit_resident_analyzed_budgeted_retained':
                assert src==HELPER;helper_count+=1
            normalized.append({'source':src,'object':obj,'argv':[a.replace(str(source),'<SOURCE>').replace(str(build),'<BUILD>') for a in args]})
        assert len(outputs)==67 and len(bysrc)==64 and len(core)==21 and helper_count==1
        assert {k:v for k,v in bysrc.items() if len(v)>1}=={
            'src/storage/storage.cpp':{'triplebit_core','triplebit_swar_decode_scalar_test'},
            'tests/swar_decode.cpp':{'triplebit_swar_decode_test','triplebit_swar_decode_scalar_test'},
            'experiments/memory/memory_adjacency.cpp':{'memory_worker','memory_probe'}}
        assert bysrc[HELPER]=={'triplebit_resident_analyzed_budgeted_retained'}
        link=shlex.split((build/'CMakeFiles/triplebit_resident_analyzed_budgeted_retained.dir/link.txt').read_text())
        assert link[0]==compiler and link.count('-o')==1 and link[link.index('-o')+1]=='triplebit_resident_analyzed_budgeted_retained' and link.count('libtriplebit_core.a')==1
        assert not any(x.startswith(('-DTRIPLEBIT_','-UTRIPLEBIT_')) for x in link)
        assert [x for x in link if x.endswith('.o')]==['CMakeFiles/triplebit_resident_analyzed_budgeted_retained.dir/tests/resident_analyzed_budgeted_retained.cpp.o']
        # Compile and link only. No ctest, no executable launch, no ldd.
        run(['cmake','--build',str(build),'--parallel','2','--verbose','--target','triplebit_resident_analyzed_budgeted_retained'],stdout=log,stderr=subprocess.STDOUT)
    assert info(Path(compiler))==compiler_info
    helper_object=build/'CMakeFiles/triplebit_resident_analyzed_budgeted_retained.dir/tests/resident_analyzed_budgeted_retained.cpp.o'
    actual_objects={x.relative_to(build).as_posix() for x in (build/'CMakeFiles').rglob('*.o') if x.is_file()}
    assert actual_objects==set(core)|{helper_object.relative_to(build).as_posix()} and len(actual_objects)==22
    for obj,entry in core.items():entry.update(info(build/obj))
    assert helper_object.is_file() and not helper_object.is_symlink()
    shutil.copy2(helper_object,out/'helper.cpp.o')
    helper_identity=info(helper_object)
    assert info(out/'helper.cpp.o')==helper_identity
    dep=Path(str(helper_object)+'.d');assert dep.is_file() and not dep.is_symlink()
    dep_text=dep.read_text();dep_inventory=dependency_inventory(dep_text,source,build,helper_object)
    (out/'helper.cpp.o.d').write_bytes(dep.read_bytes())
    (out/'helper-dependencies.json').write_text(json.dumps(dep_inventory,sort_keys=True)+'\n')
    nm=subprocess.check_output(['nm','-u','--format=posix',str(helper_object)]).decode()
    symbols=[]
    for line in nm.splitlines():
        mm=re.fullmatch(r'(\S+) ([Uwv])\s*',line);assert mm,line
        raw,kind=mm.groups()
        dem=subprocess.check_output(['c++filt',raw]).decode().strip()
        symbols.append({'raw':raw,'type':kind,'demangled':dem})
    (out/'helper-undefined.nm.txt').write_text(nm)
    (out/'helper-undefined-raw.json').write_text(json.dumps(symbols,sort_keys=True)+'\n')
    direct_digest=sha(json.dumps(sorted(symbols,key=lambda r:r['raw']),sort_keys=True,separators=(',',':')).encode())
    # Prior actual 64-symbol inventory plus exactly the newly added public API.
    # This is a source-derived prediction, not an observed new-object inventory.
    added='_ZN9triplebit5Store23build_analyzed_budgetedERSimmSt10stop_token'
    old_symbols=[r for r in symbols if r['raw']!=added]
    assert len(symbols)==65 and direct_digest=='894296811d088a7168fdc40aeef42297e2beba8b53200ef704db41cbbed37104', 'predicted 65 direct helper symbols must match actual or stop'
    assert len(old_symbols)==64 and sha(json.dumps(sorted(old_symbols,key=lambda r:r['raw']),sort_keys=True,separators=(',',':')).encode())=='3476265a0fce1c4f826031583fa6d7598f9c935c215a5b78c9f094a01e09aa5c'
    assert [r for r in symbols if r['raw']==added]==[{'raw':added,'type':'U','demangled':'triplebit::Store::build_analyzed_budgeted(std::basic_istream<char, std::char_traits<char> >&, unsigned long, unsigned long, std::stop_token)'}]
    symbols=classify_all(symbols)
    (out/'helper-undefined-symbols.json').write_text(json.dumps(symbols,sort_keys=True)+'\n')
    print('RABUILD_HELPER_DIRECT_SYMBOLS_EXACT',len(symbols),'single public header and fixed gate/clock/exit')
    # Verify actual static archive member order, each member's raw bytes and
    # the exact source-derived archive recipes; no ELF execution.
    sources=re.search(rb'add_library\(triplebit_core\n(.*?)\n\)',original,re.S)[1].decode().split()
    expected_objects=['CMakeFiles/triplebit_core.dir/'+n+'.o' for n in sources]
    assert len(expected_objects)==21 and set(expected_objects)==set(core)
    recipes=[shlex.split(v) for v in (build/'CMakeFiles/triplebit_core.dir/link.txt').read_text().splitlines() if v.strip()]
    assert len(recipes)==2
    ar=Path(shutil.which('ar')).resolve(strict=True);ranlib=Path(shutil.which('ranlib')).resolve(strict=True)
    assert Path(recipes[0][0]).resolve()==ar and recipes[0][1:3]==['qc','libtriplebit_core.a'] and recipes[0][3:]==expected_objects
    assert Path(recipes[1][0]).resolve()==ranlib and recipes[1][1:]==['libtriplebit_core.a']
    archive_path=build/'libtriplebit_core.a'
    names=subprocess.check_output([str(ar),'t',str(archive_path)]).decode().splitlines()
    check_archive_order([Path(x).name for x in expected_objects],names)
    member_proof=[]
    for member,obj in zip(names,expected_objects):
        raw=subprocess.check_output([str(ar),'p',str(archive_path),member])
        assert raw==(build/obj).read_bytes()
        member_proof.append({'name':member,'object':obj,'sha256':sha(raw),'bytes':len(raw)})
    shutil.copy2(archive_path,out/'libtriplebit_core.a')
    assert info(out/'libtriplebit_core.a')==info(archive_path)
    (out/'core-archive-members.json').write_text(json.dumps(member_proof,sort_keys=True)+'\n')
    print('RABUILD_ARCHIVE_RAW_IDENTITY_EXACT ordered 21 raw member objects, only 22 objects built')
    binary=build/'triplebit_resident_analyzed_budgeted_retained'
    assert binary.is_file() and not binary.is_symlink() and 0<binary.stat().st_size<16*1024*1024
    headers=subprocess.check_output(['readelf','-h','-l',str(binary)]).decode()
    assert 'ELF64' in headers and 'Advanced Micro Devices X86-64' in headers and 'Requesting program interpreter' in headers
    (out/'elf-headers.txt').write_text(headers)
    dynamic=subprocess.check_output(['readelf','-d',str(binary)]).decode()
    needed=dynamic_inventory(dynamic)
    (out/'elf-dynamic.txt').write_text(dynamic)
    shutil.copy2(binary,out/binary.name)
    archive=info(build/'libtriplebit_core.a')
    manifest={'scope':'compile-only; no helper or product native execution','head':head,
              'tree':git('rev-parse','HEAD^{tree}').decode().strip(),'sole_parent':BASE,'parent_tree':TREE,
              'product_pins':PRODUCT_PINS,'helper_sha256':sha(Path(HELPER).read_bytes()),'reader_sha256':sha(Path(READER).read_bytes()),
              'compiler':compiler,'compiler_version':version,'compiler_record':compiler_info,
              'fixed_stack':'ABC000 nohook production default','compile_objects':67,'compile_sources':64,'core_objects':core,
               'archive':archive,'binary':info(out/binary.name),'helper_object':helper_identity,
              'actual_built_objects':sorted(actual_objects),'helper_dependency_sha256':sha(dep.read_bytes()),
              'helper_repository_dependencies':dep_inventory['repository'],'direct_symbols':symbols,'actual_direct_inventory_sha256':direct_digest,'prior_helper_direct_inventory_sha256':'3476265a0fce1c4f826031583fa6d7598f9c935c215a5b78c9f094a01e09aa5c','predicted_new_direct_inventory_sha256':'894296811d088a7168fdc40aeef42297e2beba8b53200ef704db41cbbed37104',
              'ordered_archive_members':member_proof,'archive_link_recipes':recipes,
              'ar_tool':{'path':str(ar),'record':info(ar)},'ranlib_tool':{'path':str(ranlib),'record':info(ranlib)},
              'dynamic_needed_ordered':needed,'rpath':[],'runpath':[],

              'temporary_cmake':{'original_sha256':sha(original),'fragment_sha256':sha(CMAKE_FRAGMENT.encode()),'complete_sha256':sha(cmake.read_bytes())},
              'normalized_link_recipe':[x.replace(str(source),'<SOURCE>').replace(str(build),'<BUILD>') for x in link]}
    (out/'compile-commands.normalized.json').write_text(json.dumps(normalized,sort_keys=True)+'\n')
    (out/'manifest.json').write_text(json.dumps(manifest,sort_keys=True)+'\n')
    paths=sorted(p for p in out.iterdir() if p.is_file())
    (out/'SHA256SUMS').write_text(''.join(sha(p.read_bytes())+'  '+p.name+'\n' for p in paths))
    print('RABUILD_COMPILE_ONLY_EXACT 67 objects 64 sources 21 core; no native execution')
if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--selftest']:selftest()
    else:
        assert len(sys.argv)==1;main()
