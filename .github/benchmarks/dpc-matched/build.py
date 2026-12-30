"""Compiler-only source/paired artifact qualification. Does not execute a native workload."""
from pathlib import Path,PurePosixPath
import hashlib,json,os,re,shlex,subprocess,sys,shutil
ROOT=Path.cwd();PARENT='a25fe11db03064b19f5208afc703b2bcb9dc2a82';TREE='a5ef34574b1cebdae83ad951777dc2238aa02e29'
FIRST_FAILED='3a3c1d6ed629614362c5101749d017673d54a194';FIRST_FAILED_TREE='8ce334859fee5d8cd47539fd95f267abab4864cb'
QUALIFIED='693ee28fde0bc03e0759edac1dd728f849468ef9';QUALIFIED_TREE='6a8a6884e671bfc793f15c026135aba038b42621'
CORE='src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp src/query/execution.cpp src/query/explore.cpp src/query/parallel/parallel_scan.cpp src/query/parallel/query_workers.cpp src/storage/storage.cpp src/storage/wal_changes.cpp src/storage/wal_dictionary.cpp src/storage/scan.cpp src/storage/snapshot.cpp src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp'.split()
COMMON=['-DTRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY=1','-DTRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA=1','-DTRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION=1']
DPC='-DTRIPLEBIT_PRIVATE_MEMORY_DEFERRED_PREDICATE_CLONE=1'
HEL='tests/dpc_matched/bench.cpp';TARGET='triplebit_dpc_matched'
# source proof pins (fixed below), current full qualification same production.
PINS={'src/retrieval/hybrid.cpp': 'dc2591b0076dc4bfeb1ddf5f02c1bc7f91d6dcb4', 'src/retrieval/text.cpp': '34b268b06159d31f58dcb3ad2732987c8be308f0', 'src/retrieval/vector.cpp': '7e1bb8d662386fc3a3325d56e8d90b7164531a4d', 'src/rdf/regex.cpp': '4ed4de7173958134293a569368b454038c7373d7', 'src/rdf/digest.cpp': '2baf796aa3a7db5b5da1b935df3bd155fa638dca', 'src/rdf/rdf_value.cpp': 'ac1b433bdd6ad177218cdc162ea92965baf5cdf9', 'src/rdf/shacl.cpp': '8a4e84668c4252a1508812aefa4116c8b84c6048', 'src/sparql/syntax.cpp': '66fe7b41a5b37af5ab64cdf0400614d85b6a1ab5', 'src/sparql/sparql_update.cpp': '26be0f97d3bad3974512c2dc3974b8e4bed7036d', 'src/query/algebra.cpp': '75e0698d0219202fc8224f30b7c150a4bb46d258', 'src/query/execution.cpp': 'd76b593df4deebecb5caa67c85e2342be7d588b1', 'src/query/explore.cpp': 'f33df2d7a73ebff68b009743b1a6c6f2c27380dc', 'src/query/parallel/parallel_scan.cpp': '760a6070300fecbb898dbed52646c3cd70d29987', 'src/query/parallel/query_workers.cpp': '56d2369a9ce54e18ec62fec0bba78693480fa251', 'src/storage/storage.cpp': '0f526840a5da5ca4e931bb7628ab10de19625c6b', 'src/storage/wal_changes.cpp': '80deea400233c350f45c617a228412987761f365', 'src/storage/wal_dictionary.cpp': 'f7c748a1d48f65f6151f829c5ff9c3900c8b5894', 'src/storage/scan.cpp': '57f1d8f80a81c98c6dbd8db47a265d57da942c16', 'src/storage/snapshot.cpp': '8ba7b96fa71cf597f9a028ceb8da2896ce21d847', 'src/storage/dataset_backup.cpp': 'f739ebfaef98c33e249b85b6fc85f662cdcbafc9', 'src/storage/dataset_vacuum.cpp': 'b69c2cb964784e2c2e78f669857a75d1b35e31a6', 'src/storage/graph.hpp': '5424cdca79e88fd332d66b87e80202e928169f6a', 'src/storage/memory_session.hpp': '737b1a4e8b785c4593fdc9994386dd67ab719414', 'include/triplebit.hpp': '9356be6b7a1e97e1f7d1a83572253cb3c1820241', 'src/storage/dpc_test.hpp': '2442047cf266bdad66f37fa35e654cb828cd54d2', 'tests/deferred_predicate_clone.cpp': '297384e7e1fcd70e36a77576255e47dd671292ee', 'CMakeLists.txt': '93bef1f1151d6b2ed51b1ce0abd09bd204ef2ac3', 'tests/dpc_matched/bench.cpp': '05e59cadc9def69eb0484ab7a31afedcfebcdfdc', 'tests/dpc_matched/model.py': 'c48f3db9545c0807e6c1cf88989354384df1b33e'}
EXPECTED_CHANGES=['.github/benchmarks/dpc-matched/build.py','.github/workflows/ci.yml','.github/workflows/dpc-matched-compile.yml']
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(*args):return subprocess.check_output(['git',*args]).decode().strip()
def canonical(x):return (json.dumps(x,sort_keys=True,separators=(',',':'))+'\n').encode()
def src_proof(out):
 assert os.environ['GITHUB_REF']=='refs/heads/validation/dpc-deferred-predicate-clone-matched-aliasfix-20261231' and os.environ['GITHUB_RUN_ATTEMPT']=='1'
 head=git('rev-parse','HEAD');assert head==os.environ['GITHUB_SHA']
 assert git('show','-s','--format=%P','HEAD')==PARENT and git('rev-parse',PARENT+'^{tree}')==TREE
 assert git('show','-s','--format=%P',PARENT)==FIRST_FAILED and git('rev-parse',FIRST_FAILED+'^{tree}')==FIRST_FAILED_TREE
 assert git('show','-s','--format=%P',FIRST_FAILED)==QUALIFIED and git('rev-parse',QUALIFIED+'^{tree}')==QUALIFIED_TREE
 assert git('show','-s','--format=%P',QUALIFIED)=='2e412d17f80ed1fee37475978d4b50105700744c'
 assert git('rev-parse',QUALIFIED+'^^{tree}')=='b795a9f82fd37da2643208d956397a78063abe6b'
 assert not git('status','--porcelain');assert sorted(git('diff','--name-only','HEAD^','HEAD').splitlines())==EXPECTED_CHANGES
 subprocess.run(['git','diff','--check','HEAD^','HEAD'],check=True)
 for p,v in PINS.items():
  b=Path(p).read_bytes();assert hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()==v==git('rev-parse','HEAD:'+p)
 # CMake only appends validation target; complete preceding bytes exactly parent.
 old=subprocess.check_output(['git','show',QUALIFIED+':CMakeLists.txt']);assert Path('CMakeLists.txt').read_bytes().startswith(old)
 assert all(git('rev-parse',PARENT+':'+p)==git('rev-parse','HEAD:'+p) for p in ('CMakeLists.txt','tests/dpc_matched/bench.cpp','tests/dpc_matched/model.py'))
 assert Path('CMakeLists.txt').read_bytes().count(b'add_executable(triplebit_dpc_matched ')==1
 out.mkdir(exist_ok=False)
 (out/'source.json').write_bytes(canonical(dict(head=head,tree=git('rev-parse','HEAD^{tree}'),parent=PARENT,parent_tree=TREE,qualified=QUALIFIED,qualified_tree=QUALIFIED_TREE,first_failed_compile_run=52815106293,second_failed_compile_run=52816975716,first_failed=FIRST_FAILED,first_failed_tree=FIRST_FAILED_TREE,files=EXPECTED_CHANGES,pins=PINS)))
def checkflags(a,on):
 assert all(a.count(f)==1 for f in COMMON)
 assert [x for x in a if x.startswith(('-DTRIPLEBIT_PRIVATE_MEMORY_','-UTRIPLEBIT_PRIVATE_MEMORY_'))]==[x for x in a if x in COMMON+([DPC] if on else [])]
 assert a.count(DPC)==int(on)
 assert not any('DPC_TEST' in x or x.startswith(('-fsanitize=','-fno-sanitize=')) for x in a)
# All direct undefined references must be justified by the helper source.
# No broad std::/filesystem/stdio/process/syscall or generic TripleBit API exemption.
REQUIRED_EXACT={
 'read','write','triplebit::parse_query(std::istream&)','triplebit::Store::build(std::istream&)',
 'triplebit::Store::size() const','std::chrono::_V2::steady_clock::now()',
 'triplebit::experimental::MemorySession::stage(triplebit::Store const&, std::istream&, std::stop_token)',
}
SELECT=r'triplebit::Store::select\(triplebit::Query const&, std::function<void \(std::vector<std::basic_string_view<char, std::char_traits<char> >, std::allocator<std::basic_string_view<char, std::char_traits<char> > > > const&\)> const&\) const'
# The helper performs only memory string/stream operations, explicit allocation,
# exception cleanup, clock, exact Stage/Build/Select/size, and G+EOF read/write.
EXACT_ALLOWED=REQUIRED_EXACT|set('''
_GLOBAL_OFFSET_TABLE_
_Unwind_Resume
__errno_location
__gxx_personality_v0
__libc_single_threaded
__stack_chk_fail
__cxa_allocate_exception
__cxa_begin_catch
__cxa_end_catch
__cxa_free_exception
__cxa_rethrow
__cxa_throw
__cxa_guard_acquire
__cxa_guard_release
__cxa_guard_abort
__cxa_pure_virtual
__cxa_atexit
__dso_handle
memcmp
memcpy
memmove
memset
strlen
'''.split())|{
 'std::cout','std::cerr','std::ostream::put(char)','std::ostream::flush()','std::ostream::write(char const*, long)',
 'std::locale::locale()','std::locale::~locale()','std::ios_base::ios_base()','std::ios_base::~ios_base()',
 'std::ios_base_library_init()','std::ios_base::Init::Init()','std::ios_base::Init::~Init()',
 'std::basic_streambuf<char, std::char_traits<char> >::basic_streambuf()','std::basic_streambuf<char, std::char_traits<char> >::~basic_streambuf()',
 'std::basic_ios<char, std::char_traits<char> >::~basic_ios()',
 'std::basic_ios<char, std::char_traits<char> >::init(std::basic_streambuf<char, std::char_traits<char> >*)',
 'std::__throw_bad_alloc()','std::__throw_bad_array_new_length()','std::__throw_logic_error(char const*)',
 'std::__throw_length_error(char const*)','std::__throw_out_of_range(char const*)','std::__throw_out_of_range_fmt(char const*, ...)',
 'std::__throw_invalid_argument(char const*)','std::__throw_bad_function_call()',
 'operator new(unsigned long)','operator new[](unsigned long)','operator delete(void*)','operator delete(void*, unsigned long)',
 'operator delete[](void*)','operator delete[](void*, unsigned long)',
}
STR=r'std::__cxx11::basic_string<char, std::char_traits<char>, std::allocator<char> >'
BUF=r'std::__cxx11::basic_stringbuf<char, std::char_traits<char>, std::allocator<char> >'
IS=r'std::__cxx11::basic_istringstream<char, std::char_traits<char>, std::allocator<char> >'
OS=r'std::__cxx11::basic_ostringstream<char, std::char_traits<char>, std::allocator<char> >'
STREAM=r'std::basic_(?:ios|istream|ostream|streambuf)<char, std::char_traits<char> >'
E=r'std::(?:runtime_error|logic_error|invalid_argument|bad_alloc|exception)'
ALLOW_PATTERNS=[
 SELECT,
 STR+r'::(?:_M_create|_M_mutate|_M_replace|_M_replace_cold|_M_append|_M_assign|_M_dispose|_M_construct|_M_compare|reserve|resize|append|assign|compare|insert|erase|push_back|~basic_string)\([^;]*\)(?: const)?',
 BUF+r'::(?:basic_stringbuf|_M_sync|_M_pbump|str|~basic_stringbuf)\([^;]*\)(?: const)?(?: &| &&)?',
 IS+r'::(?:basic_istringstream|~basic_istringstream)\([^;]*\)',
 OS+r'::(?:basic_ostringstream|~basic_ostringstream|str)\([^;]*\)(?: const)?(?: &| &&)?',
 r'std::ostream::(?:_M_insert<(?:unsigned long|unsigned long long|long|bool)>|operator<<)\((?:unsigned long|unsigned long long|long|unsigned int|int|bool)\)',
 r'std::ostream& std::ostream::_M_insert<(?:unsigned long|unsigned long long|long|bool)>\((?:unsigned long|unsigned long long|long|bool)\)',
 r'std::basic_ostream<char, std::char_traits<char> >& std::__ostream_insert<char, std::char_traits<char> >\(std::basic_ostream<char, std::char_traits<char> >&, char const\*, long\)',
 r'std::basic_ostream<char, std::char_traits<char> >& std::operator<< <std::char_traits<char> >\(std::basic_ostream<char, std::char_traits<char> >&, (?:char const\*|char)\)',
 E+r'::(?:runtime_error|logic_error|invalid_argument|bad_alloc|exception|~runtime_error|~logic_error|~invalid_argument|~bad_alloc|~exception)\((?:char const\*)?\)',
 r'(?:typeinfo|vtable|VTT|typeinfo name) for (?:'+E+'|'+STR+'|'+BUF+'|'+IS+'|'+OS+'|'+STREAM+r'|__cxxabiv1::__(?:class_type_info|si_class_type_info))',
]
# No direct filesystem routine (including path list metadata unless separately
# justified), process/socket, generic syscall, temp, durable, or file streams.
FORBIDDEN=re.compile(r'filesystem::|basic_(?:if|of|f)stream|basic_filebuf|__basic_file|(?:^|\s)(?:open(?:64|at|at64)?|__open\w*|fopen\w*|fclose|close|dup\w*|pipe\w*|socket\w*|connect|accept\w*|bind|listen|send\w*|recv\w*|fork|vfork|exec\w*|posix_spawn\w*|system|popen|pclose|syscall|mmap\w*|munmap|mprotect|mkstemp\w*|mkdtemp|tmpfile\w*|tmpnam\w*|mkdir\w*|rmdir|unlink\w*|opendir|fdopendir|readdir\w*|closedir|rename\w*|pread\w*|pwrite\w*|stat\w*|fstat\w*|lstat\w*|__xstat\w*|__fxstat\w*|__lxstat\w*|fsync|fdatasync|fcntl\w*|ioctl)(?:@|$|\()',re.I)
def undefined_table(raw):
 rows=[]
 for line in raw.splitlines():
  m=re.fullmatch(r'\s*([Uwv])\s+(.+?)\s*',line)
  assert m,('unknown nm undefined record',line)
  rows.append((m[1],m[2]))
 assert len(rows)==len(set(rows)) and rows
 return rows
# Actual Ubuntu binutils 2.42 observed six exact Itanium ABI mangled-name
# spelling differences, nm -C uses iostream typedef abbreviations while
# c++filt expands them. This is not a general textual normalization or
# symbol allowlist change; each exact mangled input, kind and pair of
# displays must match before replacing only the expected nm comparison name.
EXACT_DEMANGLER_ALIAS_PRESENTATION = {
 '_ZN9triplebit11parse_queryERSi': ('U', 'triplebit::parse_query(std::basic_istream<char, std::char_traits<char> >&)', 'triplebit::parse_query(std::istream&)'),
 '_ZN9triplebit12experimental13MemorySession5stageERKNS_5StoreERSiSt10stop_token': ('U', 'triplebit::experimental::MemorySession::stage(triplebit::Store const&, std::basic_istream<char, std::char_traits<char> >&, std::stop_token)', 'triplebit::experimental::MemorySession::stage(triplebit::Store const&, std::istream&, std::stop_token)'),
 '_ZN9triplebit5Store5buildERSi': ('U', 'triplebit::Store::build(std::basic_istream<char, std::char_traits<char> >&)', 'triplebit::Store::build(std::istream&)'),
 '_ZNSo3putEc': ('U', 'std::basic_ostream<char, std::char_traits<char> >::put(char)', 'std::ostream::put(char)'),
 '_ZNSo5flushEv': ('U', 'std::basic_ostream<char, std::char_traits<char> >::flush()', 'std::ostream::flush()'),
 '_ZNSo9_M_insertImEERSoT_': ('U', 'std::basic_ostream<char, std::char_traits<char> >& std::basic_ostream<char, std::char_traits<char> >::_M_insert<unsigned long>(unsigned long)', 'std::ostream& std::ostream::_M_insert<unsigned long>(unsigned long)'),
 }
def correlate_demangled(r,d,demangled_by_raw):
 assert len(r)==len(d)==len(demangled_by_raw)
 pairs=[]; aliases_used=[]
 for (kind,raw),name in zip(r,demangled_by_raw):
  if raw in EXACT_DEMANGLER_ALIAS_PRESENTATION:
   expected_kind,expanded,abbreviated=EXACT_DEMANGLER_ALIAS_PRESENTATION[raw]
   assert kind==expected_kind and name==expanded,('exact alias presentation differs',raw,kind,name)
   pairs.append((kind,abbreviated));aliases_used.append(raw)
  else:pairs.append((kind,name))
 assert sorted(d)==sorted(pairs)
 return sorted(aliases_used)
def scope_symbols(raw,demangled,demangled_by_raw):
 # c++filt of each mangled name independently ties raw and -C records, rather
 # than relying on sort order. Never invoke a native helper to inspect it.
 r=undefined_table(raw);d=undefined_table(demangled)
 aliases_used=correlate_demangled(r,d,demangled_by_raw)
 names={n for _,n in d}
 assert REQUIRED_EXACT<=names and sum(bool(re.fullmatch(SELECT,n)) for n in names)==1,('missing direct scoped API',REQUIRED_EXACT-names)
 bad=[n for n in sorted(names) if FORBIDDEN.search(n) or not(n in EXACT_ALLOWED or any(re.fullmatch(p,n) for p in ALLOW_PATTERNS))]
 assert not bad,('unreviewed direct symbol(s)',bad)
 return {'raw_undefined':len(r),'demangled_undefined':len(d),'symbols':sorted(names),'required_exact':sorted(REQUIRED_EXACT),'forbidden':[],'exact_alias_presentations_used':aliases_used}
NEEDED={'libcrypto.so.3','libpcre2-8.so.0','libstdc++.so.6','libm.so.6','libgcc_s.so.1','libc.so.6'}
INTERP='/lib64/ld-linux-x86-64.so.2'
def elf_scope(dynamic,program,header):
 needed=re.findall(r'\(NEEDED\)\s+Shared library: \[([^\]]+)\]',dynamic)
 assert len(needed)==len(set(needed)) and set(needed)==NEEDED,needed
 assert not re.search(r'\((?:RPATH|RUNPATH|AUDIT|DEPAUDIT|FILTER|AUXILIARY|TEXTREL)\)',dynamic)
 interp=re.findall(r'\[Requesting program interpreter: ([^\]]+)\]',program)
 assert interp==[INTERP],interp
 seg=[x for x in program.splitlines() if re.match(r'^\s*LOAD\s+0x',x)]
 assert len(seg)>=3 and all(not re.search(r'\bR\s*W\s*E\b',x) for x in seg)
 stack=[x for x in program.splitlines() if re.match(r'^\s*GNU_STACK\s+0x',x)]
 assert len(stack)==1 and not re.search(r'\bR\s*W\s*E\b',stack[0])
 assert re.search(r'^\s*Class:\s+ELF64\b',header,re.M) and re.search(r'^\s*Machine:\s+Advanced Micro Devices X86-64\b',header,re.M)
 return {'needed':needed,'interpreter':interp[0],'load_segments':len(seg),'nonexec_stack':True,'rpath_runpath':False}
def static_scope(obj,bin,d,nm,readelf,cxxfilt):
 # Object and executable must remain original absolute non-symlink build Paths.
 for path in (obj,bin):
  assert isinstance(path,Path) and path.is_absolute() and path.is_file() and not path.is_symlink() and path.resolve(strict=True)==path
 def capture(name,cmd):
  p=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=False)
  (d/name).write_bytes(p.stdout);(d/(name+'.stderr')).write_bytes(p.stderr)
  assert p.returncode==0 and not p.stderr
  return p.stdout.decode('utf-8')
 r=capture('nm-undefined.raw',[nm,'-u',str(obj)])
 e=capture('nm-undefined.demangled',[nm,'-u','-C',str(obj)])
 dyn=capture('readelf-dynamic.txt',[readelf,'-dW',str(bin)])
 prog=capture('readelf-program.txt',[readelf,'-lW',str(bin)])
 hdr=capture('readelf-header.txt',[readelf,'-hW',str(bin)])
 # Exact demangler input via stdin, not arguments containing arbitrary spaces.
 raw_names=''.join(n+'\n' for _,n in undefined_table(r))
 q=subprocess.run([cxxfilt],input=raw_names.encode(),stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=False)
 (d/'cxxfilt-input.txt').write_text(raw_names);(d/'cxxfilt-output.txt').write_bytes(q.stdout);(d/'cxxfilt.stderr').write_bytes(q.stderr)
 assert q.returncode==0 and not q.stderr
 return {'helper_object_scope':scope_symbols(r,e,q.stdout.decode('utf-8').splitlines()),'elf_scope':elf_scope(dyn,prog,hdr)}

def pair_mode(src,build,out,mode,compiler,ar,ranlib,nm,readelf,cxxfilt):
 on=(mode=='on');d=out/mode
 tools=json.loads((out/'tools.json').read_text());assert set(tools)=={compiler,ar,ranlib,nm,readelf,cxxfilt} and len(tools)==6
 for t,v in tools.items():assert sha(Path(t))==v['sha256'] and subprocess.check_output([t,'--version'],text=True)==v['version']
 assert d.is_dir() and sorted(x.name for x in d.iterdir())==sorted(['configure.log','configure.status','build.log','build.status','compile_commands.json','link.txt','core-link.txt','helper-deps.d'])
 assert (d/'configure.status').read_text()=='0 0\n' and (d/'build.status').read_text()=='0 0\n'
 for n,p in [('compile_commands.json',build/'compile_commands.json'),('link.txt',build/'CMakeFiles'/f'{TARGET}.dir/link.txt'),('core-link.txt',build/'CMakeFiles/triplebit_core.dir/link.txt')]:
  assert p.read_bytes()==(d/n).read_bytes(),n
 rows=json.loads((d/'compile_commands.json').read_text())
 assert len(rows)==28
 all_args={};actual_core={};helper=None
 for r in rows:
  a=r.get('arguments') or shlex.split(r['command'])
  assert a[0]==compiler and '-O3' in a and '-DNDEBUG' in a and a.count('-c')==1 and a.count('-o')==1
  checkflags(a,on)
  f=Path(r['file']).relative_to(src).as_posix();obj=a[a.index('-o')+1];assert r.get('output',obj)==obj and a[a.index('-c')+1]==r['file']
  assert obj not in all_args;all_args[obj]=[x for x in a if x!=DPC]
  if obj.startswith('CMakeFiles/triplebit_core.dir/'):
   assert f in CORE and f not in actual_core and obj=='CMakeFiles/triplebit_core.dir/'+f+'.o';actual_core[f]=a
  if obj.startswith(f'CMakeFiles/{TARGET}.dir/'):
   assert helper is None and f==HEL and obj==f'CMakeFiles/{TARGET}.dir/{HEL}.o';helper=a
 assert set(actual_core)==set(CORE) and helper is not None
 core_link=[shlex.split(l) for l in (d/'core-link.txt').read_text().splitlines()]
 assert core_link==[[ar,'qc','libtriplebit_core.a']+['CMakeFiles/triplebit_core.dir/'+f+'.o' for f in CORE],[ranlib,'libtriplebit_core.a']]
 hlink=shlex.split((d/'link.txt').read_text());assert hlink[0]==compiler;checkflags(hlink,False)  # CMake definitions are compile-only, common CXX flags link too
 assert hlink.count('-o')==1 and hlink[hlink.index('-o')+1]==TARGET
 assert [x for x in hlink if x.endswith('.o')]==[f'CMakeFiles/{TARGET}.dir/{HEL}.o']
 assert hlink.count('libtriplebit_core.a')==1
 archive=build/'libtriplebit_core.a';members=subprocess.check_output([ar,'t',str(archive)]).decode().splitlines()
 assert members==[Path(f).name+'.o' for f in CORE] and len(set(members))==21
 objects={}
 for f,n in zip(CORE,members):
  p=build/'CMakeFiles/triplebit_core.dir'/(f+'.o');assert p.read_bytes()==subprocess.check_output([ar,'p',str(archive),n])
  objects[f]={'bytes':p.stat().st_size,'sha256':sha(p),'member':n}
 helper_obj=build/f'CMakeFiles/{TARGET}.dir'/(HEL+'.o');deps=helper_obj.with_name(helper_obj.name+'.d');raw=deps.read_text()
 dep_tokens=shlex.split(raw.replace(chr(92)+chr(10),' ').split(':',1)[1])
 actual_deps=sorted({x[len(str(src))+1:] for x in dep_tokens if x.startswith(str(src)+'/')})
 assert actual_deps==sorted([HEL,'src/storage/memory_session.hpp','include/triplebit.hpp'])
 assert deps.read_bytes()==(d/'helper-deps.d').read_bytes()
 # Independently match actual verbose compiler and link invocations.
 commands=[*actual_core.values(),helper];seen=[];links=[]
 for line in (d/'build.log').read_text().splitlines():
  if '-o ' not in line:continue
  try:a=shlex.split(line.strip())
  except ValueError:continue
  if '&&' in a:a=a[len(a)-a[::-1].index('&&'):]
  if not a or '-o' not in a:continue
  if a[0]!=compiler:
   assert not re.fullmatch(r'(?:.*-)?(?:clang(?:\+\+)?|g\+\+|gcc|c\+\+|cc)(?:-\d+(?:\.\d+)*)?',PurePosixPath(a[0]).name)
   continue
  if '-c' in a:
   # CMake verbose actual calls include generated Make dependency flags omitted from compile_commands.json.
   compiled_obj=a[a.index('-o')+1];i=a.index('-MD');assert a[i:i+5]==['-MD','-MT',compiled_obj,'-MF',compiled_obj+'.d']
   assert a.count('-MD')==a.count('-MT')==a.count('-MF')==1
   seen.append(a[:i]+a[i+5:])
  else:links.append(a)
 assert sorted(seen)==sorted(commands) and links==[hlink],(len(seen),len(links))
 bin=build/TARGET;head=bin.read_bytes()[:20];assert head[:6]==b'\x7fELF\x02\x01' and int.from_bytes(head[18:20],'little')==62
 assert helper_obj==build/f'CMakeFiles/{TARGET}.dir'/(HEL+'.o')
 scope=static_scope(helper_obj,bin,d,nm,readelf,cxxfilt)
 dst=out/('dpc-'+mode);shutil.copy2(bin,dst);assert sha(dst)==sha(bin)
 record=dict(binary={'file':dst.name,'bytes':dst.stat().st_size,'sha256':sha(dst)},archive_sha256=sha(archive),core_objects=objects,archive_members=members,actual_core_compiles=actual_core,helper_compile=helper,helper_object_sha256=sha(helper_obj),helper_dependency_sha256=sha(deps),repo_dependencies=actual_deps,compile_commands=all_args,core_link=core_link,normalized_helper_link=[x for x in hlink if x!=DPC],actual_compiles=len(seen),actual_links=len(links),static_scope=scope)
 (d/'proof.json').write_bytes(canonical(record));return record
def reduce_pair(out,off,on,tools):
 assert off['compile_commands']==on['compile_commands'] and off['core_link']==on['core_link'] and off['normalized_helper_link']==on['normalized_helper_link']
 assert off['helper_object_sha256']==on['helper_object_sha256'] and off['repo_dependencies']==on['repo_dependencies'] and off['static_scope']==on['static_scope']
 diff=sorted(k for k in CORE if off['core_objects'][k]!=on['core_objects'][k])
 assert diff==['src/storage/snapshot.cpp','src/storage/storage.cpp'],diff
 assert off['archive_sha256']!=on['archive_sha256'] and off['binary']['sha256']!=on['binary']['sha256']
 result=dict(kind='dpc-matched-compile-only-v1',source=json.loads((out/'source.json').read_text()),run_id=os.environ['GITHUB_RUN_ID'],run_attempt=os.environ['GITHUB_RUN_ATTEMPT'],job=os.environ['GITHUB_JOB'],common_flags=COMMON,toggle=DPC,tools=tools,different_core_objects=diff,pair={k:v['binary'] for k,v in [('off',off),('on',on)]},helper_object_equal=True,normalized_commands_equal=True,static_scope=off['static_scope'],primary_shapes=['dominant-cold','cold-target','many-small','duplicate-noop','missing-noop'],model_sha256=sha(out/'model.json'),prework={'marker':'SG_WORKLOAD_READY_V1','grant':'G','eof':True},native_executions=0)
 (out/'manifest.json').write_bytes(canonical(result))
 print('DPC_COMPILE_ONLY_PAIR_EXACT',len(CORE),','.join(diff))
if __name__=='__main__':
 phase=sys.argv[1];out=Path(sys.argv[2])
 if phase=='source':src_proof(out)
 elif phase=='mode':
  src,build,mode,compiler,ar,ranlib,nm,readelf,cxxfilt=sys.argv[3:]
  pair_mode(Path(src),Path(build),out,mode,compiler,ar,ranlib,nm,readelf,cxxfilt)
 elif phase=='pair':
  tools=json.loads((out/'tools.json').read_text())
  for p,r in tools.items():assert sha(Path(p))==r['sha256'] and subprocess.check_output([p,'--version'],text=True)==r['version']
  reduce_pair(out,*[json.loads((out/m/'proof.json').read_text()) for m in ('off','on')],tools)
 else:raise ValueError(phase)
