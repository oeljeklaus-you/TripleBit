"""Compile-only exact no-hook monotone merge skip pair, default stack."""
import os,json,hashlib,pathlib,shlex,shutil,subprocess
P=pathlib.Path
ROOT=P.cwd().resolve()
BASE='6d6639b60ac0a7a8d0825f6d1622fa172e96ac1d'
TREE='9666ad972ef3363c3baddf6f3d818dec92438f0a'
BRANCH='validation/mjs-timing-build-buffered-20261230'
HELPER='tests/mjs_timing.cpp'
TARGET='triplebit_mjs_timing'
FEATURE='-DTRIPLEBIT_EXPERIMENTAL_MEMORY_MERGE_SKIP=1'
OPTIONAL=['-DTRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY=1','-DTRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA=1','-DTRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION=1']
FILES={'.github/workflows/ci.yml','.github/workflows/mjs-timing-build.yml','CMakeLists.txt',HELPER,'tests/mjs_timing_build.py'}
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
    for p,b in {'src/query/execution.cpp':'7f96bb364ac6fbf7be2cae470cc7510354b694fe','src/storage/graph.hpp':'3a1192b6a652226ce158251fe025882d418b7d5f','src/storage/scan.cpp':'fe6cf96156703383ad0fc4edcf1743b5ce997dfb','src/storage/snapshot.cpp':'fc8329302a1c93db32e651ebcd4153dcadd6b75b','src/storage/storage.cpp':'53b7a5ec5a3d52245b5b4560a3bad394d9118c8d'}.items():
        need(git('rev-parse','HEAD:'+p)==b,'exact product '+p)
    need(sha(ROOT/HELPER)=='28d385208ab0aea96417338958b725b00fd6f57c0e3fdfb79d02a06de2dc28a0','exact approved MJS helper')
    text=(ROOT/HELPER).read_text()
    start=text.index('std::array<std::uint64_t,4096> timings{};')
    finish=text.index('for(unsigned base=0;base<sample_counts.at(cls);base+=per_block)',start)
    measured=text[start:finish]
    need('for(unsigned i=0;i<sample_counts.at(cls);++i)' in measured and 'timings[i]=static_cast<std::uint64_t>(ns);' in measured and 'store.select(q,emit)' in measured,'complete chronological class buffer')
    need(not any(token in measured for token in ('std::cout','std::cerr','printf','fflush','flush(','std::endl','::write(','std::sort')),'no timed-loop output or receipt emission')
    need('timings[base+i]' in text[finish:],'unchanged chronological block receipt after complete class')
    need(sha(ROOT/'CMakeLists.txt')=='d969fe9a1457e487aba11157f8956f1598365309c65c1bb3ef36f5370f415cb5','exact validation-only CMake OFF control/ON default')
    old=checked(['git','show','HEAD^:.github/workflows/ci.yml'])
    need((ROOT/'.github/workflows/ci.yml').read_bytes()==old.replace(b'branches-ignore: [validation/mjs-nohook-full-20261230]',('branches-ignore: [validation/mjs-nohook-full-20261230, '+BRANCH+']').encode(),1),'stock CI branch-ignore only')
    return {'head':head,'tree':git('rev-parse','HEAD^{tree}'),'parent':BASE,'parent_tree':TREE,'files':{n:sha(ROOT/n) for n in sorted(FILES)}}
def normalize(tokens,b,stack,mode,tu=None):
    need(not any(any(t in x for t in ('WORK_COUNTERS','DOMAIN_DEGREE','DOMAIN_CHUNK','MEMORY_HPRF','MEMORY_C1_BLOCK','MEMORY_SHARED_BUCKETS')) or x.startswith('@') for x in tokens),'no diagnostic or DCC')
    for f in OPTIONAL+[FEATURE]:
        name=f[2:].split('=')[0]
        variants=[a for a in tokens if a=='-D'+name or a.startswith('-D'+name+'=') or a=='-U'+name or a=='-U'+name+'=1']
        need(variants==([f] if f==FEATURE and mode=='ON' else []),'exact uniform feature/optional policy')
    need(stack=='default','exact default stack')
    return [x.replace(str(b),'<BUILD>').replace(str(ROOT),'<SOURCE>') for x in tokens if x!=FEATURE]
def mode_build(stack,mode,rt,compiler):
    b=rt/('mjs-build-'+mode.lower())
    need(not b.exists(),'fresh build dir')
    flags=FEATURE if mode=='ON' else ''
    subprocess.run(['cmake','-S',str(ROOT),'-B',str(b),'-G','Unix Makefiles','-DBUILD_TESTING=OFF','-DTRIPLEBIT_INSTALL_MEMORY_EXPLORER=OFF','-DCMAKE_BUILD_TYPE=Release','-DCMAKE_EXPORT_COMPILE_COMMANDS=ON',f'-DCMAKE_CXX_COMPILER={compiler}',f'-DCMAKE_CXX_FLAGS={flags}','-DCMAKE_CXX_COMPILER_LAUNCHER=','-DCMAKE_EXE_LINKER_FLAGS='],check=True,timeout=120)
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
    stack=os.environ['STACK'];need(stack=='default','exact default stack')
    source=prove_source()
    compiler=P('/usr/bin/c++').resolve(strict=True)
    version=checked([compiler,'--version']).decode().splitlines()[0]
    need(sha(compiler)=='fd8730a05275b1f8a149b7df3e38ef67cf7a21ec817a706206955cd2929b900b' and version=='x86_64-linux-gnu-g++-15 (Ubuntu 15.2.0-16ubuntu1) 15.2.0','exact prior compiler')
    rt=P(os.environ['RUNNER_TEMP']).resolve(strict=True);out=rt/'mjs-pair';need(not out.exists(),'fresh output')
    a,db0,l0,p0=mode_build(stack,'OFF',rt,compiler);b,db1,l1,p1=mode_build(stack,'ON',rt,compiler)
    need(db0==db1 and l0==l1,'exact normalized compile/link pair')
    need({n for n in CORE if p0['core_objects'][n]!=p1['core_objects'][n]}=={'src/query/execution.cpp','src/storage/scan.cpp'},'exact MJS core object deltas')
    need(p0['helper_object_sha256']==p1['helper_object_sha256'],'identical no-hook MJS helper')
    need(p0['binary_sha256']!=p1['binary_sha256'] and prove_source()==source,'distinct pair and unchanged checkout')
    out.mkdir(mode=0o700)
    for mode,f in [('off',a),('on',b)]:
        dst=out/('mjs-'+mode);shutil.copyfile(f,dst);dst.chmod(0o700)
    m={'kind':'mjs-default-pair-build-only-v1','stack':stack,'source':source,'compiler_sha256':sha(compiler),'compiler_version':version,'optional_flags':OPTIONAL if stack=='max' else [],'feature_delta':FEATURE,'compile_recipe':db0,'link_recipe':l0,'modes':{'OFF':p0,'ON':p1},'native_workload_executed':False,'performance_benchmark_executed':False}
    (out/'manifest.json').write_text(json.dumps(m,sort_keys=True,indent=2)+'\n')
    (out/'SHA256SUMS').write_text(''.join(f'{sha(out/n)}  {n}\n' for n in ['mjs-off','mjs-on','manifest.json']))
    print('PASS exact MJS pair; no benchmark executed')
if __name__=='__main__':main()
