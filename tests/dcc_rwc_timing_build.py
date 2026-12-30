"""Compile-only exact DCC baseline vs RWC no-hook pair; never launch binary."""
import os, json, hashlib, pathlib, shlex, shutil, subprocess, re
P=pathlib.Path
BASE='ee0786aada219ddec386cad622f2e52c4dc1357d'
TREE='bd0627e05a2794b517c91d5ce85ff1ebec70a603'
ROOT=P.cwd().resolve()
BRANCH='validation/dcc-rwc-long-timing-build-20261230'
RESIDUAL='-DTRIPLEBIT_EXPERIMENTAL_DCC_RESIDUAL_WITNESS=1'
CORE=['src/retrieval/hybrid.cpp','src/retrieval/text.cpp','src/retrieval/vector.cpp','src/rdf/regex.cpp','src/rdf/digest.cpp','src/rdf/rdf_value.cpp','src/rdf/shacl.cpp','src/sparql/syntax.cpp','src/sparql/sparql_update.cpp','src/query/algebra.cpp','src/query/execution.cpp','src/query/explore.cpp','src/query/parallel/parallel_scan.cpp','src/query/parallel/query_workers.cpp','src/storage/storage.cpp','src/storage/wal_changes.cpp','src/storage/wal_dictionary.cpp','src/storage/scan.cpp','src/storage/snapshot.cpp','src/storage/dataset_backup.cpp','src/storage/dataset_vacuum.cpp']
HELPERS={'rwc':('tests/dcc_rwc_timing.cpp','triplebit_dcc_rwc_timing','69770ea624d4a049cb356dfbd15baabb97bd2daae2aa9fcc22778cea26a5741a')}
FILES={'.github/workflows/ci.yml','.github/workflows/dcc-rwc-timing-build.yml','tests/dcc_rwc_timing_build.py'}|{v[0] for v in HELPERS.values()}
PRODUCT={'src/storage/domain_chunk_test.hpp':'58878d60abb5d6516a0726a16148f28ac42510d0','src/query/execution.cpp':'83b0de938e4079e6db76f74b28ffd8a11b8e84a2',
'src/storage/graph.hpp':'cdcf3b8b80db32e01dc36de6e0d466af24fbfdc2','src/storage/scan.cpp':'de159f1371ea213ee689efb41e6eedb267a4c473',
'src/storage/storage.cpp':'d75dccfc8572245970ea410c6ad29cf0017db185','tests/domain_chunk.cpp':'ffc752b67c499c37697d31b974d63b89bf092aa3','src/storage/snapshot.cpp':'fc8329302a1c93db32e651ebcd4153dcadd6b75b','tests/frozen_dictionary.cpp':'1f72e860398275eb287d5f201c4d1ca1fbd67fea'}
def need(ok,msg):
    if not ok: raise RuntimeError(msg)
def digest(b):return hashlib.sha256(b).hexdigest()
def sha(p):return digest(p.read_bytes())
def checked(args,timeout=120,cwd=None):return subprocess.check_output([str(x) for x in args],cwd=cwd,timeout=timeout)
def git(*a):return checked(['git',*a]).decode().strip()
def prove_source():
    head=git('rev-parse','HEAD')
    need(head==os.environ['GITHUB_SHA'] and git('rev-list','--parents','-n1','HEAD')==head+' '+BASE and git('rev-parse','HEAD^^{tree}')==TREE,'exact clean source parent/tree')
    need(os.environ['GITHUB_REF']=='refs/heads/'+BRANCH and os.environ['GITHUB_RUN_ATTEMPT']=='1','first exact branch attempt')
    need(set(git('diff-tree','--no-commit-id','--name-only','-r','HEAD').splitlines())==FILES and git('status','--porcelain')=='','exact four-path compact helper-only delta')
    for p,b in PRODUCT.items():need(git('rev-parse','HEAD:'+p)==b,'exact product and fixture '+p)
    for p,t,h in HELPERS.values():need(sha(ROOT/p)==h,'exact source-pinned class-buffered helper '+p)
    old=checked(['git','show','HEAD^:.github/workflows/ci.yml'])
    need((ROOT/'.github/workflows/ci.yml').read_bytes()==old.replace(b'branches-ignore: [validation/dcc-residual-witness-linux-first-20261230, validation/dcc-rwc-timing-build-20261230]',('branches-ignore: [validation/dcc-residual-witness-linux-first-20261230, validation/dcc-rwc-timing-build-20261230, '+BRANCH+']').encode(),1),'stock CI branch-ignore only')
    old_cmake=checked(['git','show','HEAD^:CMakeLists.txt'])
    now=(ROOT/'CMakeLists.txt').read_bytes()
    need(now==old_cmake and digest(now)=='e86429776375f189f4312f39d7745c71559e62fc2828c4774a1f6d06733ea8c3','exact unchanged prior compile CMake')
    helper=(ROOT/HELPERS['rwc'][0]).read_text()
    need(helper.count('TRIPLEBIT_EXPERIMENTAL_DCC_RESIDUAL_WITNESS')==1 and len(re.findall(r'\benabled\b',helper))==3 and 'std::cout<<"MODE "<<(enabled?"ON":"OFF")<<" DCC_RWC_LONG_V1\\n";' in helper,'RWC helper mode-label-only macro')
    fixture=(ROOT/'tests/domain_chunk.cpp').read_text(); construct=fixture[fixture.index('struct Fixture{'):fixture.index('void shape_check(')]
    need(construct==helper[helper.index('struct Fixture{'):helper.index('#include <chrono>')], 'exact focused fixture code')
    need('1024,64,32,33,1024,64,32,33,56,32,56,32' in helper and 'make_fixture(orient!=0,Shape::Sparse,true,false)' in helper and 'make_fixture(orient!=0,Shape::Boundary,false,true)' in helper,'exact missing and split absent classes')
    measured=helper.split('for(unsigned i=0;i<warmups+repeats;++i){',1)[1].split('const auto class_end=',1)[0]
    need('std::array<std::uint64_t,repeats> samples{};' in helper and 'samples[i-warmups]=static_cast<std::uint64_t>(ns);' in measured and 'std::cout' not in measured and 'flush' not in measured and 'DONE 12 ' in helper and helper.count('B1_WORKLOAD_READY_V1')==1 and 'repeats=3072, warmups=16' in helper and 'frame_bytes=21, header_bytes=23' in helper and 'sum<=static_cast<std::uint64_t>(wall)' in helper and 'std::cout.write' not in measured and 'std::array<unsigned char,repeats*frame_bytes> frames{};' in helper and 'const auto class_start=' in helper and 'const auto class_end=' in helper,'actual compact class-buffered samples, measured class wall, no per-query output, exact prework and twelve classes')
    return {'head':head,'tree':git('rev-parse','HEAD^{tree}'),'parent':BASE,'parent_tree':TREE,'files':{n:sha(ROOT/n) for n in sorted(FILES)}}
def normalize(tokens,b,mode,tu=None):
    need(not any('WORK_COUNTERS' in x or '-fsanitize=' in x or x.startswith('@') for x in tokens),'no diagnostic hook / response')
    hits=[x for x in tokens if 'TRIPLEBIT_EXPERIMENTAL_DCC_RESIDUAL_WITNESS' in x]
    need(hits==([RESIDUAL] if mode=='ON' else []),'uniform exact RWC toggle')
    need(not any('TRIPLEBIT_DISABLE_MEMORY_DOMAIN_CHUNK' in x or 'TRIPLEBIT_EXPERIMENTAL_MEMORY_DOMAIN_CHUNK' in x for x in tokens),'DCC enabled both, no historical label macro')
    return [x.replace(str(b),'<BUILD>').replace(str(ROOT),'<SOURCE>') for x in tokens if x!=RESIDUAL]
def mode_build(mode,rt,compiler):
    b=rt/('dcc-rwc-long-compile-'+mode.lower())
    need(not b.exists(),'fresh build dir')
    subprocess.run(['cmake','-S',str(ROOT),'-B',str(b),'-G','Unix Makefiles','-DBUILD_TESTING=OFF','-DTRIPLEBIT_INSTALL_MEMORY_EXPLORER=OFF','-DCMAKE_BUILD_TYPE=Release','-DCMAKE_EXPORT_COMPILE_COMMANDS=ON',f'-DCMAKE_CXX_COMPILER={compiler}',f'-DCMAKE_CXX_FLAGS={RESIDUAL if mode=="ON" else ""}','-DTRIPLEBIT_BUILD_DCC_RWC_TIMING=ON','-DCMAKE_CXX_COMPILER_LAUNCHER=','-DCMAKE_EXE_LINKER_FLAGS='],check=True,timeout=90)
    controls={}
    for e in json.loads((b/'compile_commands.json').read_text()):
        n=P(e['file']).resolve().relative_to(ROOT).as_posix();argv=e.get('arguments') or shlex.split(e['command'])
        need(n not in controls and P(e['directory']).resolve()==b and P(argv[0]).resolve()==P(compiler).resolve(),'exact compiler/TU')
        clean=normalize(argv,b,mode,n)
        need(all(x in clean for x in ('-O3','-DNDEBUG','-std=c++20','-c','-o')),'release compile flags')
        need(not any('TRIPLEBIT_EXPERIMENTAL_MEMORY_DOMAIN_DEGREE' in x or 'TRIPLEBIT_DISABLE_MEMORY_DOMAIN_DEGREE' in x or 'TRIPLEBIT_EXPERIMENTAL_DCC_INLINE_64' in x or 'TRIPLEBIT_PRIVATE_MEMORY_' in x or 'TRIPLEBIT_DOMAIN_DEGREE_WORK_COUNTERS' in x for x in clean),'no SP/OP degree shortcut or optional frozen/P1/B1 in default timing pair')
        controls[n]=clean
    need(set(CORE+[h[0] for h in HELPERS.values()]).issubset(controls),'all expected core/helper TUs')
    subprocess.run(['cmake','--build',str(b),'--target',*[h[1] for h in HELPERS.values()],'--parallel','2'],check=True,timeout=720)
    core=b/'libtriplebit_core.a';elt=b/'CMakeFiles'
    objects={n:elt/'triplebit_core.dir'/(n+'.o') for n in CORE}
    names=checked(['ar','t',core]).decode().splitlines()
    need(names==[p.name for p in objects.values()] and len(set(names))==len(names),'exact unique archive members')
    for n,p in objects.items():need(digest(checked(['ar','p',core,p.name]))==sha(p),'actual archive/object exact')
    helperobjects={k:elt/(t+'.dir')/(p+'.o') for k,(p,t,h) in HELPERS.items()}
    need({x for x in b.rglob('*.o') if 'CompilerIdCXX' not in x.as_posix()}==set(objects.values())|set(helperobjects.values()),'exact built object inventory')
    binaries={};links={}
    for k,(p,t,h) in HELPERS.items():
        f=b/t; obj=helperobjects[k];argv=shlex.split((elt/(t+'.dir')/'link.txt').read_text())
        def resolve(x):return (b/x).resolve() if not x.startswith('-') else None
        need(P(argv[0]).resolve()==P(compiler).resolve() and sum(resolve(x)==core for x in argv)==1 and sum(resolve(x)==obj for x in argv)==1 and argv.count('-o')==1 and resolve(argv[argv.index('-o')+1])==f,'exact helper/shared core link inputs')
        links[k]=normalize(argv,b,mode)
        raw=f.read_bytes();need(0<len(raw)<=16*1024*1024 and raw[:6]==b'\x7fELF\x02\x01' and raw[18:20]==b'>\0','bounded x86-64 ELF')
        repo_deps=sorted({P(x).resolve().relative_to(ROOT).as_posix() for x in shlex.split(P(str(obj)+'.d').read_text().replace('\\\n',' ').split(':',1)[1]) if P(x).resolve().is_relative_to(ROOT)})
        need(repo_deps==sorted([p,'include/triplebit.hpp']),'exact helper source dependencies')
        binaries[k]={'binary_sha256':sha(f),'binary_size':len(raw),'helper_object_sha256':sha(obj),'repo_dependencies':repo_deps,'dynamic_readelf':checked(['readelf','-d',f]).decode()}
    return b,controls,links,{'core_sha256':sha(core),'core_objects':{n:sha(p) for n,p in objects.items()},'binaries':binaries}
def main():
    source=prove_source()
    compiler=P('/usr/bin/c++').resolve(strict=True)
    version=checked([compiler,'--version']).decode().splitlines()[0]
    need(sha(compiler)=='fd8730a05275b1f8a149b7df3e38ef67cf7a21ec817a706206955cd2929b900b' and version=='x86_64-linux-gnu-g++-15 (Ubuntu 15.2.0-16ubuntu1) 15.2.0','exact actual prior compiler')
    rt=P(os.environ['RUNNER_TEMP']).resolve(strict=True);out=rt/'dcc-rwc-long-buffered-pair';need(not out.exists(),'fresh output')
    a,db0,l0,p0=mode_build('OFF',rt,compiler)
    b,db1,l1,p1=mode_build('ON',rt,compiler)
    need(db0==db1 and l0==l1,'exact normalized matched compile/link recipe')
    changes=[n for n in CORE if p0['core_objects'][n]!=p1['core_objects'][n]]
    need(set(changes)=={'src/storage/scan.cpp'},'exact only expected product object changes')
    for k in HELPERS:need(p0['binaries'][k]['binary_sha256']!=p1['binaries'][k]['binary_sha256'],'distinct linked pair')
    need(p0['binaries']['rwc']['helper_object_sha256']!=p1['binaries']['rwc']['helper_object_sha256'],'RWC receipt label only expected helper object difference')
    need(prove_source()==source,'unchanged checkout')
    out.mkdir(mode=0o700)
    names=[]
    for mode,src in [('off',a),('on',b)]:
        for k,(p,t,h) in HELPERS.items():
            n=k+'-'+mode;dst=out/n;shutil.copyfile(src/t,dst);dst.chmod(0o700);names.append(n)
    m={'kind':'dcc-rwc-long-build-only-pair-v1','source':source,'compiler_sha256':sha(compiler),'compiler_version':version,'dcc_enabled_both':True,'residual_toggle':RESIDUAL,'compile_recipe':db0,'link_recipe':l0,'core_object_delta':changes,'modes':{'OFF':p0,'ON':p1},'native_workload_executed':False,'performance_benchmark_executed':False}
    (out/'manifest.json').write_text(json.dumps(m,sort_keys=True,indent=2)+'\n')
    (out/'SHA256SUMS').write_text(''.join(f'{sha(out/n)}  {n}\n' for n in sorted(names+['manifest.json'])))
    print('PASS exact DCC baseline vs RWC core pair and buffered helper; no benchmark executed')
if __name__=='__main__':main()
