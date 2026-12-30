"""Build-only exact SPIP no-hook candidate pair; never launch helper."""
import os, json, hashlib, pathlib, shlex, shutil, subprocess
P=pathlib.Path
BASE='462ab9ff9cf87afeda3a8955e57f4d238b823c1a'
OLD='c488ccf8c06819e51d739878225f368909c0ad56'
OLD_TREE='109d22dd74be764bb604a05f738b98ec49ecacb1'
PRODUCT={'src/storage/graph.hpp': 'f102de33280e7cb7bd324a3722ef95f21e9bd3d8', 'src/storage/snapshot.cpp': 'c67c018d63b7fed412fa4bc02633a5dd2d33a865', 'src/storage/spip_test.hpp': '9422f9c4da5b3a3a26a4e84793bae40f3864156b', 'src/storage/storage.cpp': '6045987defdf6e85e6a9fc84347c1e36946ceec3'}
OLD_PRODUCT={'src/storage/graph.hpp': '597cec6b4f2e830e7920150bee26806b444e2dd9', 'src/storage/snapshot.cpp': 'fc8329302a1c93db32e651ebcd4153dcadd6b75b', 'src/storage/storage.cpp': '53b7a5ec5a3d52245b5b4560a3bad394d9118c8d'}
TREE='7eccbadafbd8d632392c8796454b9ee93534b8cb'
FEATURE='-DTRIPLEBIT_PRIVATE_MEMORY_SPIP=1'
COMMON=['-DTRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY=1','-DTRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA=1','-DTRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION=1']
HELPER='tests/spip_timing.cpp'
TARGET='triplebit_spip_timing'
HELPER_SHA='38621b1c63ec0db4f44dba14aebdbfe161217e6ff3d99e158f8e2d4f13ea1c9f'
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
    enabled=mode.endswith('-ON')
    common=COMMON if mode.startswith('MAX-') else []
    need([x for x in tokens if 'TRIPLEBIT_PRIVATE_MEMORY_SPIP' in x]==([FEATURE] if enabled else []),'exact feature operand')
    need([x for x in tokens if any(k.split('=')[0] in x for k in COMMON)]==common,'exact common stack operands')
    need(not any('WORK_COUNTERS' in x for x in tokens),'no diagnostics macro')
    return [v.replace(str(b),'<build>') for v in tokens if v!=FEATURE and v not in common]
def mode_build(mode,rt,compiler):
    b=rt/('spip-build-'+mode.lower())
    need(not b.exists(),'fresh build dir')
    flags=' '.join((COMMON if mode.startswith('MAX-') else [])+([FEATURE] if mode.endswith('-ON') else []))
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
    graph_deps=[]
    for n in CORE:
        dep=(elt/'triplebit_core.dir'/(n+'.o.d')).read_text().replace('\\\n',' ').split(':',1)[1]
        depset={P(x).resolve().as_posix() for x in shlex.split(dep)}
        if (ROOT/'src/storage/graph.hpp').as_posix() in depset:graph_deps.append(n)
    return binary,configured,link,{'binary_sha256':sha(binary),'binary_size':len(raw),'core_sha256':sha(core),'helper_object_sha256':sha(helper),'core_objects':{n:sha(elt/'triplebit_core.dir'/(n+'.o')) for n in CORE},'repo_dependencies':repo_deps,'graph_header_consumers':graph_deps,'dynamic_readelf':checked(['readelf','-d',binary]).decode()}
def main():
    head=git('rev-parse','HEAD');tree=git('rev-parse','HEAD^{tree}')
    need(head==os.environ['GITHUB_SHA'] and git('rev-list','--parents','-n1','HEAD')==head+' '+BASE and git('rev-parse','HEAD^^{tree}')==TREE,'exact source parent/tree')
    need(git('status','--porcelain')=='' and sha(ROOT/HELPER)==HELPER_SHA,'exact clean helper')
    need(git('rev-parse',BASE+'^')==OLD and git('rev-parse',OLD+'^{tree}')==OLD_TREE,'exact old product source')
    for path,pin in PRODUCT.items():need(git('rev-parse','HEAD:'+path)==pin,'exact new source '+path)
    for path,pin in OLD_PRODUCT.items():need(git('rev-parse',OLD+':'+path)==pin,'exact old source '+path)
    paths=sorted(git('diff-tree','--no-commit-id','--name-only','-r','HEAD').splitlines())
    need(paths==sorted(['.github/workflows/spip-timing-oracle-build.yml','CMakeLists.txt','.github/workflows/ci.yml',HELPER,'tests/spip_timing_build.py','tests/spip_timing_receipts.py']),'exact helper-only delta')
    compiler=shutil.which('g++')
    need(compiler is not None and sha(P(compiler).resolve())==COMPILER_SHA and checked([compiler,'--version']).decode().splitlines()[0]==COMPILER_VERSION,'exact reviewed compiler')
    rt=P(os.environ['RUNNER_TEMP']).resolve(strict=True);out=rt/'spip-build-only';need(not out.exists(),'fresh artifact')
    saved={p:(ROOT/p).read_bytes() for p in OLD_PRODUCT}
    baseline={}
    try:
        for path in OLD_PRODUCT:(ROOT/path).write_bytes(checked(['git','show',OLD+':'+path]))
        for stack in ('DEFAULT','MAX'):baseline[stack]=mode_build(stack+'-OLD',rt,compiler)
    finally:
        for path,data in saved.items():(ROOT/path).write_bytes(data)
    need(git('status','--porcelain')=='','exact restoration before new product build')
    modes={};equivalence={}
    for stack in ('DEFAULT','MAX'):
        oldbin,dbold,lold,pold=baseline[stack]
        a,db0,l0,p0=mode_build(stack+'-OFF',rt,compiler)
        b,db1,l1,p1=mode_build(stack+'-ON',rt,compiler)
        need(dbold==db0==db1 and lold==l0==l1,'macro-only exact compile/link pair and old recipe')
        need(pold['core_objects']==p0['core_objects'] and pold['helper_object_sha256']==p0['helper_object_sha256'] and pold['core_sha256']==p0['core_sha256'] and pold['binary_sha256']==p0['binary_sha256'],'SPIP OFF exact old object/archive/linked equivalence '+stack)
        need(p0['binary_sha256']!=p1['binary_sha256'],'distinct linked variants '+stack)
        need(p0['helper_object_sha256']==p1['helper_object_sha256'],'byte-identical no-mode helper object '+stack)
        need(set(p0['core_objects'])==set(p1['core_objects'])==set(CORE),'exact matched core inventory')
        changed={n for n in CORE if p0['core_objects'][n]!=p1['core_objects'][n]}
        need(pold['graph_header_consumers']==p0['graph_header_consumers']==p1['graph_header_consumers'],'exact graph header dependency set')
        need({'src/storage/snapshot.cpp','src/storage/storage.cpp'}<=changed<=set(p0['graph_header_consumers'])|{'src/storage/snapshot.cpp','src/storage/storage.cpp'},'only SPIP changed graph-dependent core objects')
        modes[stack+'-OFF']=(a,p0);modes[stack+'-ON']=(b,p1)
        equivalence[stack]={'old':pold,'compile_recipe':db0,'link_recipe':l0,'changed_core_objects':sorted(changed)}
    need(git('status','--porcelain')=='','source unchanged')
    out.mkdir(mode=0o700)
    for mode,(f,_) in modes.items():
        dst=out/('spip-'+mode.lower());shutil.copyfile(f,dst);dst.chmod(0o700)
    m={'kind':'spip-exact-oracle-dual-stack-pairs-build-only-v1','source_commit':head,'source_tree':tree,'parent':BASE,'parent_tree':TREE,'old_product_commit':OLD,'old_product_tree':OLD_TREE,'helper_sha256':HELPER_SHA,'compiler_sha256':COMPILER_SHA,'compiler_version':COMPILER_VERSION,'flags_one_delta':FEATURE,'flags_max_shared':COMMON,'native_workload_executed':False,'performance_benchmark_executed':False,'old_off_equivalence':equivalence,'modes':{k:v[1] for k,v in modes.items()}}
    (out/'manifest.json').write_text(json.dumps(m,sort_keys=True,indent=2)+'\n')
    (out/'SHA256SUMS').write_text(''.join(f'{sha(out/n)}  {n}\n' for n in sorted(['spip-'+k.lower() for k in modes]+['manifest.json'])))
    print('PASS exact SPIP old/OFF identity and two macro-only build pairs; no native workload execution')
if __name__=='__main__':main()
