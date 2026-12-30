"""Compile-only exact standalone degree pairs in independent default/max stacks."""
import os,json,hashlib,pathlib,shlex,shutil,subprocess
P=pathlib.Path
ROOT=P.cwd().resolve()
BASE='ee2700f250891a7801bc9cf6fc8d3579d6addf28'
TREE='dc4e0a7f8a6fa5cd263039bcefa57f91eeaa1c07'
BRANCH='validation/domain-degree-b1-min8-buffered-build-20261230'
HELPER='tests/domain_degree_timing.cpp'
TARGET='triplebit_domain_degree_timing'
FEATURE='-DTRIPLEBIT_EXPERIMENTAL_MEMORY_DOMAIN_DEGREE=1'
OPTIONAL=['-DTRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY=1','-DTRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA=1','-DTRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION=1']
FILES={'.github/workflows/ci.yml','.github/workflows/domain-degree-b1-build.yml','CMakeLists.txt',HELPER,'tests/domain_degree_b1_timing_build.py'}
CORE=['src/retrieval/hybrid.cpp','src/retrieval/text.cpp','src/retrieval/vector.cpp','src/rdf/regex.cpp','src/rdf/digest.cpp','src/rdf/rdf_value.cpp','src/rdf/shacl.cpp','src/sparql/syntax.cpp','src/sparql/sparql_update.cpp','src/query/algebra.cpp','src/query/execution.cpp','src/query/explore.cpp','src/query/parallel/parallel_scan.cpp','src/query/parallel/query_workers.cpp','src/storage/storage.cpp','src/storage/wal_changes.cpp','src/storage/wal_dictionary.cpp','src/storage/scan.cpp','src/storage/snapshot.cpp','src/storage/dataset_backup.cpp','src/storage/dataset_vacuum.cpp']
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def digest(b):return hashlib.sha256(b).hexdigest()
def sha(p):return digest(p.read_bytes())
def checked(args,timeout=120):return subprocess.check_output([str(x) for x in args],timeout=timeout)
def git(*a):return checked(['git',*a]).decode().strip()
def prove_source():
    head=git('rev-parse','HEAD')
    need(head==os.environ['GITHUB_SHA'] and os.environ['GITHUB_REF']=='refs/heads/'+BRANCH and os.environ['GITHUB_RUN_ATTEMPT']=='1' and git('rev-list','--parents','-n1','HEAD')==head+' '+BASE and git('rev-parse','HEAD^^{tree}')==TREE,'exact source branch/parent/tree')
    need(set(git('diff-tree','--no-commit-id','--name-only','-r','HEAD').splitlines())==FILES and git('status','--porcelain')=='','exact helper-only delta')
    for p,b in {'src/query/execution.cpp':'06963bcf1fa465ce9b81013701eff180e22a3746','src/storage/snapshot.cpp':'fc8329302a1c93db32e651ebcd4153dcadd6b75b','src/storage/storage.cpp':'53b7a5ec5a3d52245b5b4560a3bad394d9118c8d'}.items():
        need(git('rev-parse','HEAD:'+p)==b,'exact product '+p)
    need(sha(ROOT/HELPER)=='f6f00e45c405663571f42e003c26ffaefcc38b3aeff768990524ff77ad1c614e','exact buffered long helper')
    need(sha(ROOT/'CMakeLists.txt')=='03ae71fe89ea2273f1f9796355b5a6abac84ca30f41a2ae00fb46eb4e8ae64d0','exact validation-only CMake OFF control/ON default')
    old=checked(['git','show','HEAD^:.github/workflows/ci.yml'])
    need((ROOT/'.github/workflows/ci.yml').read_bytes()==old.replace(b'branches-ignore: [validation/domain-degree-b1-min8-focused-fixturefix-20261230]',('branches-ignore: [validation/domain-degree-b1-min8-focused-fixturefix-20261230, '+BRANCH+']').encode(),1),'stock CI branch-ignore append only')
    return {'head':head,'tree':git('rev-parse','HEAD^{tree}'),'parent':BASE,'parent_tree':TREE,'files':{n:sha(ROOT/n) for n in sorted(FILES)}}
def normalize(tokens,b,stack,mode,tu=None):
    need(not any('WORK_COUNTERS' in x or 'DOMAIN_CHUNK' in x or x.startswith('@') for x in tokens),'no diagnostic or DCC')
    for f in OPTIONAL:need(tokens.count(f)==int(stack=='max'),'exact uniform optional stack')
    if tu is not None:need(tokens.count(FEATURE)==int(mode=='ON'),'exact uniform feature policy')
    else:need(FEATURE not in tokens,'no feature flag at link')
    return [x.replace(str(b),'<BUILD>').replace(str(ROOT),'<SOURCE>') for x in tokens if x!=FEATURE]
def mode_build(stack,mode,rt,compiler):
    b=rt/('degree-b1-build-'+mode.lower())
    need(not b.exists(),'fresh build dir')
    flags=' '.join(OPTIONAL) if stack=='max' else ''
    subprocess.run(['cmake','-S',str(ROOT),'-B',str(b),'-G','Unix Makefiles','-DBUILD_TESTING=OFF','-DTRIPLEBIT_INSTALL_MEMORY_EXPLORER=OFF','-DCMAKE_BUILD_TYPE=Release','-DCMAKE_EXPORT_COMPILE_COMMANDS=ON',f'-DCMAKE_CXX_COMPILER={compiler}',f'-DCMAKE_CXX_FLAGS={flags}','-DTRIPLEBIT_BUILD_DEGREE_B1_TIMING=ON','-DTRIPLEBIT_DEGREE_VALIDATION_OFF='+('ON' if mode=='OFF' else 'OFF'),'-DCMAKE_CXX_COMPILER_LAUNCHER=','-DCMAKE_EXE_LINKER_FLAGS='],check=True,timeout=120)
    controls={}
    for e in json.loads((b/'compile_commands.json').read_text()):
        n=P(e['file']).resolve().relative_to(ROOT).as_posix();argv=e.get('arguments') or shlex.split(e['command'])
        need(n not in controls and P(e['directory']).resolve()==b and P(argv[0]).resolve()==P(compiler).resolve(),'exact compiler/TU')
        clean=normalize(argv,b,stack,mode,n)
        need(all(t in clean for t in ('-O3','-DNDEBUG','-std=c++20','-c','-o')),'exact release flags')
        controls[n]=clean
    need(set(CORE+[HELPER]).issubset(controls),'all core/helper compile coverage')
    subprocess.run(['cmake','--build',str(b),'--target',TARGET,'--parallel','2'],check=True,timeout=900)
    core=b/'libtriplebit_core.a';elt=b/'CMakeFiles';helper=elt/(TARGET+'.dir')/(HELPER+'.o')
    objects={n:elt/'triplebit_core.dir'/(n+'.o') for n in CORE}
    need({x for x in b.rglob('*.o') if 'CompilerIdCXX' not in x.as_posix()}==set(objects.values())|{helper},'exact built objects')
    names=checked(['ar','t',core]).decode().splitlines()
    need(names==[p.name for p in objects.values()] and len(set(names))==len(names),'exact archive inventory')
    for n,p in objects.items():need(digest(checked(['ar','p',core,p.name]))==sha(p),'actual archive member equals object')
    binary=b/TARGET;link=shlex.split((elt/(TARGET+'.dir')/'link.txt').read_text())
    def resolve(x):return (b/x).resolve() if not x.startswith('-') else None
    need(P(link[0]).resolve()==P(compiler).resolve() and sum(resolve(x)==core for x in link)==1 and sum(resolve(x)==helper for x in link)==1 and link.count('-o')==1 and resolve(link[link.index('-o')+1])==binary,'exact archive/helper link')
    link=normalize(link,b,stack,mode)
    raw=binary.read_bytes();need(0<len(raw)<=16*1024*1024 and raw[:6]==b'\x7fELF\x02\x01' and raw[18:20]==b'>\0','bounded x86-64 ELF')
    deps=P(str(helper)+'.d').read_text().replace('\\\n',' ').split(':',1)[1]
    repo_deps=sorted({P(x).resolve().relative_to(ROOT).as_posix() for x in shlex.split(deps) if P(x).resolve().is_relative_to(ROOT)})
    need(repo_deps==sorted([HELPER,'include/triplebit.hpp']),'exact helper dependencies')
    return binary,controls,link,{'binary_sha256':sha(binary),'binary_size':len(raw),'core_sha256':sha(core),'helper_object_sha256':sha(helper),'core_objects':{n:sha(p) for n,p in objects.items()},'repo_dependencies':repo_deps,'dynamic_readelf':checked(['readelf','-d',binary]).decode()}
def main():
    stack=os.environ['STACK'];need(stack in ('default','max'),'exact two independent stacks')
    source=prove_source()
    compiler=P('/usr/bin/c++').resolve(strict=True)
    version=checked([compiler,'--version']).decode().splitlines()[0]
    need(sha(compiler)=='fd8730a05275b1f8a149b7df3e38ef67cf7a21ec817a706206955cd2929b900b' and version=='x86_64-linux-gnu-g++-15 (Ubuntu 15.2.0-16ubuntu1) 15.2.0','exact prior compiler')
    rt=P(os.environ['RUNNER_TEMP']).resolve(strict=True);out=rt/'degree-b1-pair';need(not out.exists(),'fresh output')
    a,db0,l0,p0=mode_build(stack,'OFF',rt,compiler);b,db1,l1,p1=mode_build(stack,'ON',rt,compiler)
    need(db0==db1 and l0==l1,'exact normalized compile/link pair')
    need({n for n in CORE if p0['core_objects'][n]!=p1['core_objects'][n]}=={'src/query/execution.cpp'},'sole degree core object delta')
    need(p0['helper_object_sha256']==p1['helper_object_sha256']=='50bec0764e9a6f0310be62a8dbdc14f92ac90778a8ae5240088338b372689e68','identical exact prior fully buffered helper')
    need(p0['binary_sha256']!=p1['binary_sha256'] and prove_source()==source,'distinct pair and unchanged checkout')
    out.mkdir(mode=0o700)
    for mode,f in [('off',a),('on',b)]:
        dst=out/('degree-'+mode);shutil.copyfile(f,dst);dst.chmod(0o700)
    m={'kind':'standalone-degree-b1-pair-build-only-v1','stack':stack,'source':source,'compiler_sha256':sha(compiler),'compiler_version':version,'optional_flags':OPTIONAL if stack=='max' else [],'feature_delta':FEATURE,'compile_recipe':db0,'link_recipe':l0,'modes':{'OFF':p0,'ON':p1},'native_workload_executed':False,'performance_benchmark_executed':False}
    (out/'manifest.json').write_text(json.dumps(m,sort_keys=True,indent=2)+'\n')
    (out/'SHA256SUMS').write_text(''.join(f'{sha(out/n)}  {n}\n' for n in ['degree-off','degree-on','manifest.json']))
    print('PASS exact standalone degree pair; no benchmark executed')
if __name__=='__main__':main()
