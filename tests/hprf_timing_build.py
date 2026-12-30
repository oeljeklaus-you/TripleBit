"""Build-only exact HPRF no-hook candidate pair; never launch helper."""
import os, json, hashlib, pathlib, shlex, shutil, subprocess
P=pathlib.Path
BASE='8b68b7d2ed2d60ffcfdd55f9efa223a707e935eb'
TREE='6d51970711943d1142070368c8bf355238e10523'
FEATURE='-DTRIPLEBIT_PRIVATE_MEMORY_HPRF=1'
COMMON=''
HELPER='tests/hprf_timing.cpp'
TARGET='triplebit_hprf_timing'
HELPER_SHA='ba1e6b7e263a4f18a8c77af5209a67bcce70b86a56dc5bd2e9603d88e5bb2d6e'
COMPILER_SHA='fd8730a05275b1f8a149b7df3e38ef67cf7a21ec817a706206955cd2929b900b'
COMPILER_VERSION='g++ (Ubuntu 15.2.0-16ubuntu1) 15.2.0'
ROOT=P.cwd().resolve()
CORE=['src/retrieval/hybrid.cpp','src/retrieval/text.cpp','src/retrieval/vector.cpp','src/rdf/regex.cpp','src/rdf/digest.cpp','src/rdf/rdf_value.cpp','src/rdf/shacl.cpp','src/sparql/syntax.cpp','src/sparql/sparql_update.cpp','src/query/algebra.cpp','src/query/execution.cpp','src/query/explore.cpp','src/query/parallel/parallel_scan.cpp','src/query/parallel/query_workers.cpp','src/storage/storage.cpp','src/storage/wal_changes.cpp','src/storage/wal_dictionary.cpp','src/storage/scan.cpp','src/storage/snapshot.cpp','src/storage/dataset_backup.cpp','src/storage/dataset_vacuum.cpp']
def need(ok,msg):
    if not ok: raise RuntimeError(msg)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def checked(args,timeout=120,cwd=None):
    return subprocess.check_output([str(x) for x in args],cwd=cwd,timeout=timeout)
def git(*a):return checked(['git',*a]).decode().strip()
def norm(tokens,b,mode):
    need([x for x in tokens if 'TRIPLEBIT_PRIVATE_MEMORY_HPRF' in x]==([FEATURE] if mode=='ON' else []),'exact feature operand')
    need(not any(any(k in x for k in ('TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY','TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA','TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION')) for x in tokens),'all other write feature flags absent')
    need(not any('WORK_COUNTERS' in x for x in tokens),'no diagnostics macro')
    return [v.replace(str(b),'<build>') for v in tokens if v!=FEATURE]
def mode_build(mode,rt,compiler):
    b=rt/('hprf-build-'+mode.lower())
    need(not b.exists(),'fresh build dir')
    flags=FEATURE if mode=='ON' else ''
    subprocess.run(['cmake','-S',str(ROOT),'-B',str(b),'-G','Unix Makefiles','-DBUILD_TESTING=OFF','-DTRIPLEBIT_INSTALL_MEMORY_EXPLORER=OFF','-DCMAKE_BUILD_TYPE=Release','-DCMAKE_EXPORT_COMPILE_COMMANDS=ON',f'-DCMAKE_CXX_COMPILER={compiler}',f'-DCMAKE_CXX_FLAGS={flags}','-DCMAKE_CXX_COMPILER_LAUNCHER=','-DCMAKE_EXE_LINKER_FLAGS='],check=True,timeout=90)
    configured={}
    for entry in json.loads((b/'compile_commands.json').read_text()):
        n=P(entry['file']).resolve().relative_to(ROOT).as_posix()
        argv=entry.get('arguments') or shlex.split(entry['command'])
        need(n not in configured and P(entry['directory']).resolve()==b and P(argv[0]).resolve()==P(compiler).resolve(),'exact compiler/TU')
        adjusted=norm(argv,b,mode)
        need(all(t in adjusted for t in ('-O3','-DNDEBUG','-std=c++20','-c','-o')) and [x for x in adjusted if x.startswith(('-D','-U'))]==['-DNDEBUG'],'exact release flags')
        configured[n]=adjusted
    # CMake may configure other stock targets but only 21 core + timing helper
    # may build. Assert exact normalized compile database equality across pair.
    need(set(CORE+[HELPER]).issubset(configured),'core/helper compile coverage')
    subprocess.run(['cmake','--build',str(b),'--target',TARGET,'--parallel','2'],check=True,timeout=720)
    core=b/'libtriplebit_core.a';elt=b/'CMakeFiles';helper=elt/(TARGET+'.dir')/(HELPER+'.o')
    expected={elt/'triplebit_core.dir'/(n+'.o') for n in CORE}|{helper}
    objects={x for x in b.rglob('*.o') if 'CompilerIdCXX' not in x.as_posix()}
    need(objects==expected,'exact built object inventory')
    names=checked(['ar','t',core]).decode().splitlines()
    need(names==[P(x).name+'.o' for x in CORE],'exact archive members')
    for n in CORE:
        raw=checked(['ar','p',core,P(n).name+'.o'])
        need(hashlib.sha256(raw).hexdigest()==sha(elt/'triplebit_core.dir'/(n+'.o')),'archive member matches actual object')
    link=shlex.split((elt/(TARGET+'.dir')/'link.txt').read_text())
    binary=b/TARGET
    def resolve(x):return (b/x).resolve() if not x.startswith('-') else None
    need(sum(resolve(x)==core for x in link)==1 and sum(resolve(x)==helper for x in link)==1 and link.count('-o')==1 and resolve(link[link.index('-o')+1])==binary,'exact link inputs')
    link=norm(link,b,mode)
    raw=binary.read_bytes()
    need(0<len(raw)<=16*1024*1024 and raw[:6]==b'\x7fELF\x02\x01' and raw[18:20]==b'>\0','bounded x86-64 ELF')
    deps=(elt/(TARGET+'.dir')/(HELPER+'.o.d')).read_text().replace('\\\n',' ').split(':',1)[1]
    repo_deps=sorted({P(x).resolve().relative_to(ROOT).as_posix() for x in shlex.split(deps) if P(x).resolve().is_relative_to(ROOT)})
    need(repo_deps==sorted([HELPER,'include/triplebit.hpp','src/storage/memory_session.hpp']),'exact source dependencies')
    return binary,configured,link,{'binary_sha256':sha(binary),'binary_size':len(raw),'core_sha256':sha(core),'helper_object_sha256':sha(helper),'core_objects':{n:sha(elt/'triplebit_core.dir'/(n+'.o')) for n in CORE},'repo_dependencies':repo_deps,'dynamic_readelf':checked(['readelf','-d',binary]).decode()}
def main():
    head=git('rev-parse','HEAD');tree=git('rev-parse','HEAD^{tree}')
    need(head==os.environ['GITHUB_SHA'] and git('rev-list','--parents','-n1','HEAD')==head+' '+BASE and git('rev-parse','HEAD^^{tree}')==TREE,'exact source parent/tree')
    need(git('status','--porcelain')=='' and sha(ROOT/HELPER)==HELPER_SHA and git('rev-parse','HEAD:src/storage/snapshot.cpp')=='960aa6aa1a56c3d8e44ad3c451016b5c996a899b' and git('rev-parse','HEAD:src/storage/storage.cpp')=='862fb438f072c254956512b503a8c62c72bc8ca8' and git('rev-parse','HEAD:src/storage/graph.hpp')=='533afa55e5b85d2310eafb2d7401c2a45400a1a1','exact clean helper and three HPRF product blobs')
    paths=sorted(git('diff-tree','--no-commit-id','--name-only','-r','HEAD').splitlines())
    need(paths==sorted(['.github/workflows/hprf-timing-oracle-build.yml','CMakeLists.txt','.github/workflows/ci.yml',HELPER,'tests/hprf_timing_build.py','tests/hprf_timing_receipts.py']),'exact helper-only delta')
    compiler=shutil.which('g++')
    need(compiler is not None and sha(P(compiler).resolve())==COMPILER_SHA and checked([compiler,'--version']).decode().splitlines()[0]==COMPILER_VERSION,'exact reviewed compiler')
    rt=P(os.environ['RUNNER_TEMP']).resolve(strict=True);out=rt/'hprf-build-only';need(not out.exists(),'fresh artifact')
    a,db0,l0,p0=mode_build('OFF',rt,compiler)
    b,db1,l1,p1=mode_build('ON',rt,compiler)
    need(db0==db1 and l0==l1,'macro-only exact compile/link pair')
    need(p0['binary_sha256']!=p1['binary_sha256'],'distinct linked variants')
    need(p0['helper_object_sha256']==p1['helper_object_sha256'],'byte-identical no-mode helper object')
    need(set(p0['core_objects'])==set(p1['core_objects'])==set(CORE) and
         {n for n in CORE if p0['core_objects'][n]!=p1['core_objects'][n]}=={'src/storage/snapshot.cpp','src/storage/storage.cpp'},'only HPRF two storage core objects differ')
    need(git('status','--porcelain')=='','source unchanged')
    out.mkdir(mode=0o700)
    for mode,f in [('off',a),('on',b)]:
        dst=out/('hprf-'+mode);shutil.copyfile(f,dst);dst.chmod(0o700)
    m={'kind':'hprf-exact-oracle-pair-build-only-v2','source_commit':head,'source_tree':tree,'parent':BASE,'parent_tree':TREE,'helper_sha256':HELPER_SHA,'compiler_sha256':COMPILER_SHA,'compiler_version':COMPILER_VERSION,'flags_one_delta':FEATURE,'flags_shared':COMMON,'native_workload_executed':False,'performance_benchmark_executed':False,'compile_recipe':db0,'link_recipe':l0,'modes':{'OFF':p0,'ON':p1}}
    (out/'manifest.json').write_text(json.dumps(m,sort_keys=True,indent=2)+'\n')
    (out/'SHA256SUMS').write_text(''.join(f'{sha(out/n)}  {n}\n' for n in ['hprf-off','hprf-on','manifest.json']))
    print('PASS exact HPRF macro-only build pair; no native workload execution')
if __name__=='__main__':main()
