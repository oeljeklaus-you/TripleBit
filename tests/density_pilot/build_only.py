"""Compile only: unchanged base core against exact isolated helper append.
No native helper, product executable, CTest, benchmark, or resource measurement.
"""
import hashlib,json,os,pathlib,re,shlex,shutil,subprocess
P=pathlib.Path
ROOT=P.cwd().resolve()
BASE='c488ccf8c06819e51d739878225f368909c0ad56'
TREE='109d22dd74be764bb604a05f738b98ec49ecacb1'
DIR='tests/density_pilot/'
HELPER=DIR+'density_correctness.cpp'
TARGET='triplebit_density_correctness'
BRANCH='validation/density-correctness-build-only-20261231'
WORKFLOW='.github/workflows/density-correctness-build-only.yml'
CI='.github/workflows/ci.yml'
PINS={
 DIR+'DENSITY-PILOT-MANIFEST.json':'c99f31b1d97413dfd1651c3b30d8d6b50352d295bd471eb0aa5a7788330b670b',
 HELPER:'98bd691618fb867ec8a5bdaac88f40be50e6e8fc0ba5106b1118052552836f9a',
 DIR+'density_manifest.py':'8eb190baee0a6ce438a528a3894b00b1aa1d2632d76e241709bf7d941dceff02',
 DIR+'verify_density.py':'facd128833b70d33044f0d845790e2f1950f9c6a99b1923600bcff61d2b4e146',
 DIR+'parser_test.py':'ea1445927c99be2b5cbddc379d1ba643836c7f5c101ce279b9973c7a1f58699b',
}
CORE=['src/retrieval/hybrid.cpp','src/retrieval/text.cpp','src/retrieval/vector.cpp','src/rdf/regex.cpp','src/rdf/digest.cpp','src/rdf/rdf_value.cpp','src/rdf/shacl.cpp','src/sparql/syntax.cpp','src/sparql/sparql_update.cpp','src/query/algebra.cpp','src/query/execution.cpp','src/query/explore.cpp','src/query/parallel/parallel_scan.cpp','src/query/parallel/query_workers.cpp','src/storage/storage.cpp','src/storage/wal_changes.cpp','src/storage/wal_dictionary.cpp','src/storage/scan.cpp','src/storage/snapshot.cpp','src/storage/dataset_backup.cpp','src/storage/dataset_vacuum.cpp']
COMPILER='/usr/bin/x86_64-linux-gnu-g++-13'
COMPILER_SHA='1353e9bdd29a7295c7226bf6c63abccce056d8cac31f112e5cdbecc3f28c2769'
COMPILER_VERSION='x86_64-linux-gnu-g++-13 (Ubuntu 13.3.0-6ubuntu2~24.04.1) 13.3.0'
REFERENCE_CORE='e471fe44395349fea518189b4f204b9c8386295e5fca0fc45677b361ce53abde'
APPEND='\n# Validation-only resident density correctness helper; never run by default.\nif(CMAKE_SYSTEM_NAME STREQUAL "Linux")\n    add_executable(triplebit_density_correctness EXCLUDE_FROM_ALL tests/density_pilot/density_correctness.cpp)\n    target_link_libraries(triplebit_density_correctness PRIVATE triplebit_core)\nendif()\n'
def need(x,why):
 if not x:raise RuntimeError(why)
def digest(b):return hashlib.sha256(b).hexdigest()
def sha(p):return digest(p.read_bytes())
def checked(args,timeout=120,cwd=None):return subprocess.check_output([str(x) for x in args],cwd=cwd,timeout=timeout)
def git(*a):return checked(['git',*a]).decode().strip()
def tool(path):
 p=P(path).resolve(strict=True);return {'path':str(p),'sha256':sha(p),'version':checked([p,'--version']).decode().splitlines()[0]}
def norm(argv,b):
 return [str(v).replace(str(b),'<build>') for v in argv]
def macros(a):
 need([x for x in a if x.startswith(('-D','-U'))]==['-DNDEBUG'],'exact default no hooks or feature macros')
def audit_symbols(nm,obj):
 s=checked([nm,'-u','-C',obj]).decode('ascii')
 need(0<len(s)<=65536,'bounded undefined symbol proof')
 deny=re.compile(r'filesystem::(?:__cxx11::)?(?:temp_directory_path|create_director|remove|directory_iterator|recursive_directory_iterator|file_size|symlink_status|status\()|basic_(?:if|of|f)stream|basic_filebuf|__basic_file|EVP_|(?:^|\s)(?:open|open64|openat|openat64|__open_2|__open64_2|fopen|fopen64|fclose|close|mkdir|mkdirat|rmdir|unlink|unlinkat|opendir|fdopendir|readdir|closedir|rename|renameat|mkstemp|mkdtemp|pread|pwrite|stat|stat64|fstat|fstat64|lstat|lstat64|__xstat|__fxstat|__lxstat|socket|socketpair|connect|accept|accept4|bind|listen|pipe|pipe2|dup|dup2|dup3|fcntl|ioctl|fork|vfork|execve|execv|posix_spawn|system|popen|fmemopen|fdopen|pthread_create|clock_gettime|gettimeofday|nanosleep|sleep)(?:@|$|\()',re.I)
 hits=[line for line in s.splitlines() if deny.search(line)]
 need(not hits,'helper object forbidden direct FD/file/network/process/thread/timing symbols')
 # Exact public stdio/read/write gate and Linux self HWM call visible,
 # not a claim about transitive core or dynamically linked runtime.
 syms={line.split()[-1] for line in s.splitlines() if line.split()}
 need({'read','write','getrusage'}<=syms,'exact required native gate/HWM references')
 return {'undefined_symbols_sha256':digest(s.encode()),'undefined_symbols':s.splitlines(),'forbidden_symbols':hits}
def mode_build(b,helper,ar,ranlib,nm):
 need(not b.exists(),'fresh build directory')
 subprocess.run(['cmake','-S',str(ROOT),'-B',str(b),'-G','Unix Makefiles','-DBUILD_TESTING=OFF','-DTRIPLEBIT_INSTALL_MEMORY_EXPLORER=OFF','-DCMAKE_BUILD_TYPE=Release','-DCMAKE_EXPORT_COMPILE_COMMANDS=ON',f'-DCMAKE_CXX_COMPILER={COMPILER}',f'-DCMAKE_AR={ar}',f'-DCMAKE_RANLIB={ranlib}','-DCMAKE_CXX_FLAGS=','-DCMAKE_CXX_COMPILER_LAUNCHER=','-DCMAKE_EXE_LINKER_FLAGS='],check=True,timeout=120)
 conf={};core=[];hs=[]
 for row in json.loads((b/'compile_commands.json').read_text()):
  n=P(row['file']).resolve().relative_to(ROOT).as_posix()
  a=row.get('arguments') or shlex.split(row['command']);o=a[a.index('-o')+1]
  need(o not in conf and P(row['directory']).resolve()==b and P(a[0]).resolve()==P(COMPILER).resolve(),'exact configured compiler/source/target')
  macros(a);need(all(x in a for x in ('-O3','-DNDEBUG','-std=c++20','-c','-o')),'exact release flags')
  if o.startswith('CMakeFiles/triplebit_core.dir/'):
   need(o=='CMakeFiles/triplebit_core.dir/'+n+'.o','core target path');core.append(n)
  if o.startswith('CMakeFiles/'+TARGET+'.dir/'):
   need(o=='CMakeFiles/'+TARGET+'.dir/'+HELPER+'.o' and n==HELPER,'exact isolated helper target');hs.append(n)
  conf[o]=norm(a,b)
 need(len(core)==21 and set(core)==set(CORE) and hs==([HELPER] if helper else []) and len(conf)==27+int(helper),'exact default configured inventory')
 subprocess.run(['cmake','--build',str(b),'--target',TARGET if helper else 'triplebit_core','--parallel','2'],check=True,timeout=900)
 elt=b/'CMakeFiles';arc=b/'libtriplebit_core.a'
 core_obj=[elt/'triplebit_core.dir'/(n+'.o') for n in CORE]
 hobj=elt/(TARGET+'.dir')/(HELPER+'.o')
 actual={x for x in b.rglob('*.o') if 'CompilerIdCXX' not in x.as_posix()}
 need(actual==set(core_obj)|({hobj} if helper else set()),'only exact core/helper built objects')
 names=checked([ar,'t',arc]).decode().splitlines()
 need(names==[P(n).name+'.o' for n in CORE],'exact ordered archive membership')
 objects={n:{'bytes':f.stat().st_size,'sha256':sha(f)} for n,f in zip(CORE,core_obj)}
 for n,f in zip(CORE,core_obj):
  data=checked([ar,'p',arc,P(n).name+'.o'])
  need(len(data)==objects[n]['bytes'] and digest(data)==objects[n]['sha256'],'archive member exact bytes')
 recipe=[shlex.split(x) for x in (elt/'triplebit_core.dir/link.txt').read_text().splitlines() if x.strip()]
 need(len(recipe)==2 and P(recipe[0][0]).resolve()==P(ar).resolve() and P(recipe[1][0]).resolve()==P(ranlib).resolve(),'exact archive tools')
 need(recipe[0][1]=='qc' and (b/recipe[0][2]).resolve()==arc and [(b/x).resolve() for x in recipe[0][3:]]==core_obj and len(recipe[1])==2 and (b/recipe[1][1]).resolve()==arc,'ordered exact archive input and ranlib')
 p={'compile_recipe':conf,'core_objects':objects,'core_archive_sha256':sha(arc),'core_archive_size':arc.stat().st_size,'archive_recipe':[norm(x,b) for x in recipe]}
 if helper:
  binary=b/TARGET;data=binary.read_bytes()
  need(0<len(data)<=8*1024*1024 and data[:6]==b'\x7fELF\x02\x01' and data[18:20]==b'>\0','bounded Linux x86-64 ELF64')
  link=shlex.split((elt/(TARGET+'.dir')/'link.txt').read_text())
  def resolve(x):return (b/x).resolve() if not x.startswith('-') else None
  macros(link);need(P(link[0]).resolve()==P(COMPILER).resolve() and link.count('-o')==1 and resolve(link[link.index('-o')+1])==binary and sum(resolve(x)==arc for x in link)==1 and sum(resolve(x)==hobj for x in link)==1,'exact link compiler/helper/archive')
  need([resolve(x) for x in link if x.endswith('.o')]==[hobj],'no extra link objects')
  deps=(elt/(TARGET+'.dir')/(HELPER+'.o.d')).read_text().replace('\\\n',' ').split(':',1)[1]
  rp=sorted({P(x).resolve().relative_to(ROOT).as_posix() for x in shlex.split(deps) if P(x).resolve().is_relative_to(ROOT)})
  need(rp==sorted([HELPER,'include/triplebit.hpp']),'only public header/helper repository dependencies')
  system=sorted({P(x).resolve().as_posix() for x in shlex.split(deps) if not P(x).resolve().is_relative_to(ROOT)})
  need(not any(x.endswith('/openssl/evp.h') for x in system),'no direct crypto dependency')
  p['helper']={'object_sha256':sha(hobj),'object_bytes':hobj.stat().st_size,'binary_sha256':sha(binary),'binary_bytes':len(data),'link_recipe':norm(link,b),'repo_dependencies':rp,'system_dependency_list_sha256':digest(('\n'.join(system)+'\n').encode()),'dynamic_readelf':checked(['readelf','-d',binary]).decode(),'symbol_proof':audit_symbols(nm,hobj)}
 return p
def main():
 head=git('rev-parse','HEAD');tree=git('rev-parse','HEAD^{tree}')
 need(head==os.environ['GITHUB_SHA'] and git('rev-list','--parents','-n1','HEAD')==head+' '+BASE and git('rev-parse',BASE+'^{tree}')==TREE,'source lineage')
 paths=sorted(git('diff-tree','--no-commit-id','--name-only','-r','HEAD').splitlines())
 need(paths==sorted([*PINS,DIR+'build_only.py',WORKFLOW,CI,'CMakeLists.txt']),'exact nine benchmark-only paths')
 need(git('status','--porcelain')=='' and git('rev-parse','HEAD:include/triplebit.hpp')=='9356be6b7a1e97e1f7d1a83572253cb3c1820241','public API/no source changes')
 for name,h in PINS.items():need(sha(ROOT/name)==h,'exact reviewed source/oracle')
 old=checked(['git','show',BASE+':CMakeLists.txt']);cm=(ROOT/'CMakeLists.txt').read_bytes();need(cm==old+APPEND.encode(),'exact isolated CMake append')
 ci=checked(['git','show',BASE+':'+CI]);need((ROOT/CI).read_bytes()==ci.replace(b'\n  push:\n',f'\n  push:\n    branches-ignore: [{BRANCH}]\n'.encode(),1),'exact branch-only generic CI exclusion')
 compiler=tool(COMPILER);need(compiler['sha256']==COMPILER_SHA and compiler['version']==COMPILER_VERSION,'exact prior qualified compiler')
 ar=tool('/usr/bin/ar');ranlib=tool('/usr/bin/ranlib');nm=tool('/usr/bin/nm')
 rt=P(os.environ['RUNNER_TEMP']).resolve(strict=True);out=rt/'density-correctness-build-only';need(not out.exists(),'fresh isolated artifact')
 parser=checked(['python3','-B',DIR+'parser_test.py']);parser_opt=checked(['python3','-B','-O',DIR+'parser_test.py'])
 need(parser==parser_opt and digest(parser)=='69e2c18f2fdab98c9dd25156e1e6068314130630b5222740af09820417f90961','normal/optimized exact prior parser proof bytes');po=json.loads(parser)
 need(po['valid_receipts']==8 and po['exact_bags']==56 and po['mutation_rejects']==128 and po['max_synthetic_bytes']==477937,'exact prior parser proof counts')
 try:
  (ROOT/'CMakeLists.txt').write_bytes(old)
  a=mode_build(rt/'density-base',False,ar['path'],ranlib['path'],nm['path'])
 finally:(ROOT/'CMakeLists.txt').write_bytes(cm)
 need(git('status','--porcelain')=='','exact CMake restored')
 b=mode_build(rt/'density-helper',True,ar['path'],ranlib['path'],nm['path'])
 bconf=dict(b['compile_recipe']);need(bconf.pop('CMakeFiles/'+TARGET+'.dir/'+HELPER+'.o',None) is not None,'one extra isolated helper compile recipe')
 need(bconf==a['compile_recipe'] and all(a[k]==b[k] for k in ('core_objects','core_archive_sha256','core_archive_size','archive_recipe')),'unchanged actual 21 core objects/archive bytes and recipes')
 need(a['core_archive_sha256']==REFERENCE_CORE,'exact previous qualified c488 archive')
 need(tool(COMPILER)==compiler and tool(ar['path'])==ar and tool(ranlib['path'])==ranlib and tool(nm['path'])==nm and git('status','--porcelain')=='','unchanged compiler/tools/source')
 out.mkdir(mode=0o700);dest=out/'density-correctness';shutil.copyfile(rt/'density-helper'/TARGET,dest);dest.chmod(0o700)
 m={'kind':'density-unchanged-c488-compile-only-v1','head':head,'tree':tree,'parent':BASE,'parent_tree':TREE,'pins':PINS,'compiler':compiler,'ar':ar,'ranlib':ranlib,'nm':nm,'base':a,'with_helper':b,'actual_core_byte_identity':True,'native_product_or_helper_executed':False,'performance_or_resource_measured':False,'parser_proof_sha256':digest(parser)}
 (out/'manifest.json').write_text(json.dumps(m,sort_keys=True,indent=2)+'\n');(out/'parser-proof.json').write_bytes(parser)
 (out/'SHA256SUMS').write_text(''.join(f'{sha(f)}  {f.name}\n' for f in sorted(out.iterdir())))
 need(len(list(out.iterdir()))==4 and sum(f.stat().st_size for f in out.iterdir())<=12*1024*1024,'bounded exact artifact')
 print('PASS compile only, unchanged 21 core objects/archive and public helper ELF; no native helper execution')
if __name__=='__main__':main()
