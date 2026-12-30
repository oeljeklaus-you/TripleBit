"""Build-only exact resident BC00 versus BC11 matched pair. Never runs native helpers."""
import os,json,hashlib,pathlib,shlex,shutil,subprocess
P=pathlib.Path
ROOT=P.cwd().resolve()
BASE='6fc5b69ce6390855fbf33a1c2956b88a14fb9f4a'
TREE='7f08e2bdca5cbf8e42587b7511fe4bfdda0de209'
OLD='c488ccf8c06819e51d739878225f368909c0ad56'
OLD_TREE='109d22dd74be764bb604a05f738b98ec49ecacb1'
PRODUCT={
 'CMakeLists.txt':'4ed103327a8d58b4f8acdda5a210b4a36ca25925',
 'src/query/aggregate_producer_test.hpp':'c30acf33d95eaaf2ae54719081b4b8aeb1046c92',
 'src/query/algebra.cpp':'ff211b2f0a289254dc98c41dee3e9cae16811607',
 'src/query/basic_root_test.hpp':'e00a6feacf80ed23b3528b4e7068875f607cdd01',
 'src/query/execution.cpp':'2e2961bc2cfc3ab51eebf3bec8c707eafbc2a6da',
 'src/storage/ordered_probe_test.hpp':'78b0c38cf7880285c7399dedd9b90d36165b81de',
 'tests/aggregate_producer.cpp':'f25bc08934772c092a45e71c36ecdc3e6e9be5b1',
 'tests/physical_basic_root.cpp':'05f3275d8c5cede74c948507c263c93908d701c0',
 'tests/physical_ordered_pair.cpp':'c69f6a2b5153e4612001d8d956d002c43a39390f','src/storage/storage.cpp':'53b7a5ec5a3d52245b5b4560a3bad394d9118c8d'}
OLD_PRODUCT={'src/query/algebra.cpp':'75e0698d0219202fc8224f30b7c150a4bb46d258','src/query/execution.cpp':'d76b593df4deebecb5caa67c85e2342be7d588b1','src/storage/ordered_probe_test.hpp':'a5bd8430759648aaf91877b4cd891e85a0e13dcf'}
HELPER='tests/physical_bc_resident_timing.cpp'
HELPER_SHA='617f4355f5451dd78e35683774bfcfcb6480ae33d9502c20eeff35f896e27060'
RECEIPT='tests/physical_bc_resident_timing_receipts.py'
RECEIPT_SHA='5f59739402f23f25964f26b6019bf8eb15d85be96ce6db5c7b06ad2f01af051b'
ACTUAL_DIAGNOSTIC_PROOF_SHA='9047309b3465e932646fae4d897800f1d2ead067d0a1decf1e4a329ac3cd7956'
ACTUAL_DIAGNOSTIC_CANONICAL_SHA='54b78104f4a5e868b325f0f39995604b6a6ddc2d3a5447e3a45c3114a389b968'
REFERENCE_OLD_CORE_SHA='e471fe44395349fea518189b4f204b9c8386295e5fca0fc45677b361ce53abde'
COMPILER='/usr/bin/x86_64-linux-gnu-g++-13'
COMPILER_SHA='1353e9bdd29a7295c7226bf6c63abccce056d8cac31f112e5cdbecc3f28c2769'
COMPILER_VERSION='x86_64-linux-gnu-g++-13 (Ubuntu 13.3.0-6ubuntu2~24.04.1) 13.3.0'
A='-DTRIPLEBIT_EXPERIMENTAL_PHYSICAL_ORDERED_PAIR=1'
B='-DTRIPLEBIT_EXPERIMENTAL_PHYSICAL_BASIC_ROOT=1'
C='-DTRIPLEBIT_EXPERIMENTAL_AGGREGATE_PRODUCER=1'
TARGETS=('triplebit_physical_bc_resident_timing',)
CORE=['src/retrieval/hybrid.cpp','src/retrieval/text.cpp','src/retrieval/vector.cpp','src/rdf/regex.cpp','src/rdf/digest.cpp','src/rdf/rdf_value.cpp','src/rdf/shacl.cpp','src/sparql/syntax.cpp','src/sparql/sparql_update.cpp','src/query/algebra.cpp','src/query/execution.cpp','src/query/explore.cpp','src/query/parallel/parallel_scan.cpp','src/query/parallel/query_workers.cpp','src/storage/storage.cpp','src/storage/wal_changes.cpp','src/storage/wal_dictionary.cpp','src/storage/scan.cpp','src/storage/snapshot.cpp','src/storage/dataset_backup.cpp','src/storage/dataset_vacuum.cpp']
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def checked(args,timeout=120,cwd=None):return subprocess.check_output([str(x) for x in args],cwd=cwd,timeout=timeout)
def git(*a):return checked(['git',*a]).decode().strip()
def tool(path):
    p=P(path).resolve(strict=True);return {'path':str(p),'sha256':sha(p),'version':checked([p,'--version']).decode().splitlines()[0]}
def norm(args,b,mode,is_core=False,bundle=None):
    feature=[B,C] if mode=='ON' else []
    present=[x for x in args if x in (A,B,C)]
    need(len(present)==len(feature) and set(present)==set(feature),'exact physical macro operands')
    allowed=set(feature)
    ctrl=[x for x in args if x.startswith(('-DTRIPLEBIT_','-UTRIPLEBIT_','-DPHYS_ARCH','-UPHYS_ARCH'))]
    need(len(ctrl)==len(allowed) and set(ctrl)==allowed,'no other optional/hook macros')
    return [v.replace(str(b),'<build>') for v in args if v not in feature]
def resident_symbols(nm,helper):
    raw=checked([nm,'-u','-C',helper]).decode()
    need(raw.isascii() and 0<len(raw)<=65536,'bounded actual undefined helper symbols')
    import re
    lines=raw.splitlines()
    forbidden=re.compile(r'filesystem::(?:__cxx11::)?(?:temp_directory_path|create_director|remove|directory_iterator|recursive_directory_iterator|file_size|symlink_status|status\()|basic_(?:if|of|f)stream|basic_filebuf|__basic_file|EVP_|(?:^|\s)(?:open|open64|openat|openat64|__open_2|__open64_2|fopen|fopen64|fclose|close|mkdir|mkdirat|rmdir|unlink|unlinkat|opendir|fdopendir|readdir|closedir|rename|renameat|mkstemp|mkdtemp|pread|pwrite|stat|stat64|fstat|fstat64|lstat|lstat64|__xstat|__fxstat|__lxstat)(?:@|$|\()',re.I)
    hits=[line for line in lines if forbidden.search(line)]
    need(not hits,'resident helper object has forbidden direct filesystem/crypto/FD dependencies')
    return {'undefined_symbols_sha256':hashlib.sha256(raw.encode()).hexdigest(),'undefined_symbols':lines,'forbidden_fd_symbols':hits}
def mode_build(mode,rt,ar,ranlib,nm):
    b=rt/('physical-bc-resident-'+mode.lower());need(not b.exists(),'fresh build dir')
    flags=' '.join((B,C) if mode=='ON' else ())
    subprocess.run(['cmake','-S',str(ROOT),'-B',str(b),'-G','Unix Makefiles','-DBUILD_TESTING=OFF','-DTRIPLEBIT_INSTALL_MEMORY_EXPLORER=OFF','-DCMAKE_BUILD_TYPE=Release','-DCMAKE_EXPORT_COMPILE_COMMANDS=ON',f'-DCMAKE_CXX_COMPILER={COMPILER}',f'-DCMAKE_AR={ar}',f'-DCMAKE_RANLIB={ranlib}',f'-DCMAKE_CXX_FLAGS={flags}','-DTRIPLEBIT_EXPERIMENTAL_PHYSICAL_ORDERED_PAIR=OFF','-DCMAKE_CXX_COMPILER_LAUNCHER=','-DCMAKE_EXE_LINKER_FLAGS='],check=True,timeout=120)
    configured={};core_sources=[];helpers=[]
    for row in json.loads((b/'compile_commands.json').read_text()):
        n=P(row['file']).resolve().relative_to(ROOT).as_posix();argv=row.get('arguments') or shlex.split(row['command']);out=argv[argv.index('-o')+1]
        need(out not in configured and P(row['directory']).resolve()==b and P(argv[0]).resolve()==P(COMPILER).resolve(),'exact configured compiler/target')
        is_core=out.startswith('CMakeFiles/triplebit_core.dir/')
        which=[i for i,t in enumerate(TARGETS) if out.startswith('CMakeFiles/'+t+'.dir/')]
        need(len(which)<=1,'exact one helper bundle');bundle=which[0] if which else None
        if is_core:core_sources.append(n)
        if bundle is not None:need(n==HELPER,'fixed helper source');helpers.append(bundle)
        adjusted=norm(argv,b,mode,is_core,bundle)
        need(all(t in adjusted for t in ('-O3','-DNDEBUG','-std=c++20','-c','-o')),'exact release compile flags')
        need([x for x in adjusted if x.startswith(('-D','-U'))]==['-DNDEBUG'],'exact nonfeature macro operands')
        configured[out]=adjusted
    need(len(core_sources)==len(CORE)==21 and set(core_sources)==set(CORE) and sorted(helpers)==[0] and len(configured)==28,'exact 28 configured TUs, 21 core and one resident helper')
    subprocess.run(['cmake','--build',str(b),'--target',*TARGETS,'--parallel','2'],check=True,timeout=900)
    core=b/'libtriplebit_core.a';elt=b/'CMakeFiles'
    hpaths={i:elt/(t+'.dir')/(HELPER+'.o') for i,t in enumerate(TARGETS)}
    expected={elt/'triplebit_core.dir'/(n+'.o') for n in CORE}|set(hpaths.values())
    objects={x for x in b.rglob('*.o') if 'CompilerIdCXX' not in x.as_posix()}
    need(objects==expected,'exact 22 built objects, no other target')
    names=checked([ar,'t',core]).decode().splitlines()
    need(names==[P(x).name+'.o' for x in CORE],'exact archive members')
    for n in CORE:need(hashlib.sha256(checked([ar,'p',core,P(n).name+'.o'])).hexdigest()==sha(elt/'triplebit_core.dir'/(n+'.o')),'exact archived object')
    # Exact actual ar and ranlib recipes, no extra object sources.
    arc=[shlex.split(line) for line in (elt/'triplebit_core.dir/link.txt').read_text().splitlines() if line.strip()]
    need(len(arc)==2 and P(arc[0][0]).resolve()==P(ar).resolve() and P(arc[1][0]).resolve()==P(ranlib).resolve(),'exact archive build tools')
    need(arc[0][1]=='qc' and (b/arc[0][2]).resolve()==core and [(b/v).resolve() for v in arc[0][3:]]==[elt/'triplebit_core.dir'/(n+'.o') for n in CORE],'exact ar argv and ordered core inputs')
    need(len(arc[1])==2 and (b/arc[1][1]).resolve()==core,'exact ranlib argv')
    arc=[[v.replace(str(b),'<build>') for v in line] for line in arc]
    binaries={};proof={};links={}
    for i,t in enumerate(TARGETS):
        helper=hpaths[i];binary=b/t
        link=shlex.split((elt/(t+'.dir')/'link.txt').read_text())
        def resolve(x):return (b/x).resolve() if not x.startswith('-') else None
        need(sum(resolve(x)==core for x in link)==1 and sum(resolve(x)==helper for x in link)==1 and link.count('-o')==1 and resolve(link[link.index('-o')+1])==binary,'exact helper/archive link inputs')
        # Link flags have uniform B/C from CXX_FLAGS, no bundle or A core-only flag.
        links[str(i)]=norm(link,b,mode)
        raw=binary.read_bytes()
        need(0<len(raw)<=8*1024*1024 and raw[:6]==b'\x7fELF\x02\x01' and raw[18:20]==b'>\0','bounded x86-64 ELF64')
        deps=(elt/(t+'.dir')/(HELPER+'.o.d')).read_text().replace('\\\n',' ').split(':',1)[1]
        repo_deps=sorted({P(x).resolve().relative_to(ROOT).as_posix() for x in shlex.split(deps) if P(x).resolve().is_relative_to(ROOT)})
        need(repo_deps==sorted([HELPER,'include/triplebit.hpp']),'exact helper repo dependencies, no product internals')
        system_deps=sorted({P(x).resolve().as_posix() for x in shlex.split(deps) if not P(x).resolve().is_relative_to(ROOT)})
        need(not any(path.endswith('/openssl/evp.h') for path in system_deps),'resident helper has no direct EVP header dependency')
        proof[str(i)]={'binary_sha256':sha(binary),'binary_size':len(raw),'helper_object_sha256':sha(helper),'repo_dependencies':repo_deps,'system_dependency_list_sha256':hashlib.sha256(('\n'.join(system_deps)+'\n').encode()).hexdigest(),'dynamic_readelf':checked(['readelf','-d',binary]).decode(),'resident_symbol_proof':resident_symbols(nm,helper)}
        binaries[str(i)]=binary
    return binaries,configured,links,{'core_sha256':sha(core),'core_objects':{n:sha(elt/'triplebit_core.dir'/(n+'.o')) for n in CORE},'archive_recipe':arc,'bundles':proof}
def main():
    head=git('rev-parse','HEAD');tree=git('rev-parse','HEAD^{tree}')
    need(head==os.environ['GITHUB_SHA'] and git('rev-list','--parents','-n1','HEAD')==head+' '+BASE and git('rev-parse','HEAD^^{tree}')==TREE,'exact focused source parent/tree')
    need(git('rev-parse',BASE+'^')==OLD and git('rev-parse',OLD+'^{tree}')==OLD_TREE,'exact old c488 source')
    need(git('status','--porcelain')=='' and sha(ROOT/HELPER)==HELPER_SHA and sha(ROOT/RECEIPT)==RECEIPT_SHA,'exact source helper and independent oracle')
    for path,pin in PRODUCT.items():need(git('rev-parse',BASE+':'+path)==pin and (path=='CMakeLists.txt' or git('rev-parse','HEAD:'+path)==pin),'exact nine clean source/test pins')
    for path,pin in OLD_PRODUCT.items():need(git('rev-parse',OLD+':'+path)==pin,'exact old product pin')
    cmake=checked(['git','show',BASE+':CMakeLists.txt']);new=(ROOT/'CMakeLists.txt').read_bytes();need(new.startswith(cmake) and new[len(cmake):]==CMAKE_APPEND.encode(),'exact helper-only CMake append')
    paths=sorted(git('diff-tree','--no-commit-id','--name-only','-r','HEAD').splitlines())
    need(paths==sorted(['.github/workflows/physical-bc-resident-abba-build-only.yml','.github/workflows/ci.yml','CMakeLists.txt',HELPER,RECEIPT,'tests/physical_bc_resident_timing_build.py']),'exact six validation-only paths')
    compiler=tool(COMPILER);need(compiler['sha256']==COMPILER_SHA and compiler['version']==COMPILER_VERSION,'exact prior actual compiler')
    ar=tool('/usr/bin/ar');ranlib=tool('/usr/bin/ranlib');nm=tool('/usr/bin/nm')
    rt=P(os.environ['RUNNER_TEMP']).resolve(strict=True);out=rt/'physical-bc-resident-abba-build-only';need(not out.exists(),'fresh artifact directory')
    saved={path:(ROOT/path).read_bytes() for path in OLD_PRODUCT}
    try:
        for path in OLD_PRODUCT:(ROOT/path).write_bytes(checked(['git','show',OLD+':'+path]))
        old,dbold,lold,pold=mode_build('OLD',rt,ar['path'],ranlib['path'],nm['path'])
    finally:
        for path,raw in saved.items():(ROOT/path).write_bytes(raw)
    need(git('status','--porcelain')=='','all old source restored before OFF/ON')
    a,db0,l0,p0=mode_build('OFF',rt,ar['path'],ranlib['path'],nm['path'])
    b,db1,l1,p1=mode_build('ON',rt,ar['path'],ranlib['path'],nm['path'])
    need(dbold==db0==db1 and lold==l0==l1 and pold['archive_recipe']==p0['archive_recipe']==p1['archive_recipe'],'actual normalized compile/link/ar/ranlib commands across old/OFF/ON')
    need(pold==p0 and pold['core_sha256']==REFERENCE_OLD_CORE_SHA,'old c488 vs BC00 byte-identical all21 core objects/archive and one helper/ELF/dependency record; same actual prior OFF archive')
    need(set(p0['core_objects'])==set(p1['core_objects'])==set(CORE),'exact core set')
    changed={n for n in CORE if p0['core_objects'][n]!=p1['core_objects'][n]}
    need(changed=={'src/query/execution.cpp','src/query/algebra.cpp'},'exact expected query core delta only')
    for i in ('0',):
        x=p0['bundles'][i];y=p1['bundles'][i]
        need(x['binary_sha256']!=y['binary_sha256'] and x['helper_object_sha256']==y['helper_object_sha256'] and x['repo_dependencies']==y['repo_dependencies'] and x['system_dependency_list_sha256']==y['system_dependency_list_sha256'] and x['resident_symbol_proof']==y['resident_symbol_proof'],'same actual helper object/dependency, distinct linked variant')
    need(tool(COMPILER)==compiler and tool(ar['path'])==ar and tool(ranlib['path'])==ranlib and tool(nm['path'])==nm and git('status','--porcelain')=='','same actual compiler/archive tools and restored sources')
    out.mkdir(mode=0o700)
    for mode,files in [('off',a),('on',b)]:
        for i,f in files.items():
            dest=out/f'physical-bc-resident-{mode}';shutil.copyfile(f,dest);dest.chmod(0o700)
    m={'kind':'physical-bc-resident-abba-pair-build-only-v1','source_commit':head,'source_tree':tree,'parent':BASE,'parent_tree':TREE,'old_product_commit':OLD,'old_product_tree':OLD_TREE,'helper_sha256':HELPER_SHA,'receipt_sha256':RECEIPT_SHA,'compiler':compiler,'ar':ar,'ranlib':ranlib,'nm':nm,'resident_only':True,'features':[B,C],'a_enabled':False,'actual_diagnostic_run':52792906487,'actual_diagnostic_proof_sha256':ACTUAL_DIAGNOSTIC_PROOF_SHA,'actual_diagnostic_canonical_sha256':ACTUAL_DIAGNOSTIC_CANONICAL_SHA,'native_workload_executed':False,'performance_benchmark_executed':False,'compile_recipe':db0,'link_recipes':l0,'old_off_equivalence':pold,'changed_core_objects':sorted(changed),'modes':{'OFF':p0,'ON':p1}}
    (out/'manifest.json').write_text(json.dumps(m,sort_keys=True,indent=2)+'\n')
    names=sorted(f.name for f in out.iterdir());(out/'SHA256SUMS').write_text(''.join(f'{sha(out/n)}  {n}\n' for n in names))
    need(len(list(out.iterdir()))==4 and sum(f.stat().st_size for f in out.iterdir())<=12*1024*1024,'exact bounded artifact raw volume, ZIP provider cap16MiB')
    print('PASS exact old/OFF identity, 21 core and one resident nohook helper per mode, actual ar/ranlib/link; no native workload execution')
CMAKE_APPEND='\n# Validation-only resident BC matched helper; not built or run by default.\nif(CMAKE_SYSTEM_NAME STREQUAL "Linux")\n    add_executable(triplebit_physical_bc_resident_timing EXCLUDE_FROM_ALL tests/physical_bc_resident_timing.cpp)\n    target_include_directories(triplebit_physical_bc_resident_timing PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")\n    target_link_libraries(triplebit_physical_bc_resident_timing PRIVATE triplebit_core)\nendif()\n'
if __name__=='__main__':main()
