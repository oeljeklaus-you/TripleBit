"""Compile-only exact paired core + both unchanged synthetic helpers. Never launch binaries."""
import os, json, hashlib, pathlib, shlex, shutil, subprocess, re
P=pathlib.Path
BASE='95cf445c08372fdc112e3509e359bb1f613ec011'
TREE='bd1712144bf0121f7c9b29d1037a457aa04e27ed'
ROOT=P.cwd().resolve()
BRANCH='validation/domain-degree-chunk-combined-build-20261230'
DISABLE=('-DTRIPLEBIT_DISABLE_MEMORY_DOMAIN_DEGREE=1','-DTRIPLEBIT_DISABLE_MEMORY_DOMAIN_CHUNK=1')
DEGREE='-DTRIPLEBIT_EXPERIMENTAL_MEMORY_DOMAIN_DEGREE=1'
LABEL='-DTRIPLEBIT_EXPERIMENTAL_MEMORY_DOMAIN_CHUNK=1'
CORE=['src/retrieval/hybrid.cpp','src/retrieval/text.cpp','src/retrieval/vector.cpp','src/rdf/regex.cpp','src/rdf/digest.cpp','src/rdf/rdf_value.cpp','src/rdf/shacl.cpp','src/sparql/syntax.cpp','src/sparql/sparql_update.cpp','src/query/algebra.cpp','src/query/execution.cpp','src/query/explore.cpp','src/query/parallel/parallel_scan.cpp','src/query/parallel/query_workers.cpp','src/storage/storage.cpp','src/storage/wal_changes.cpp','src/storage/wal_dictionary.cpp','src/storage/scan.cpp','src/storage/snapshot.cpp','src/storage/dataset_backup.cpp','src/storage/dataset_vacuum.cpp']
HELPERS={'degree':('tests/domain_degree_timing.cpp','triplebit_domain_degree_timing','4835ca554aece41c95952973d3ca9cbf5a43332027b87f3b64ece124b7de5d3d'),
         'dcc':('tests/domain_chunk_timing.cpp','triplebit_domain_chunk_timing','7c93d16176c3a74fc1decbbf1284be0777fa70c8fb534193f18468c253a6c067')}
FILES={'.github/workflows/ci.yml','.github/workflows/domain-combined-timing-build.yml','CMakeLists.txt','tests/domain_combined_timing_build.py'}|{v[0] for v in HELPERS.values()}
PRODUCT={'src/query/execution.cpp':'46908b693da24cba2273ad7ac9c08d2c0703b61e',
'src/storage/graph.hpp':'cdcf3b8b80db32e01dc36de6e0d466af24fbfdc2','src/storage/scan.cpp':'a59a1fa558ba9f1201831fe0f76c5d7e62473eb9',
'src/storage/storage.cpp':'d75dccfc8572245970ea410c6ad29cf0017db185','tests/domain_degree.cpp':'7e472baea372cfa025bcc831a30f9865bcdc1079',
'tests/domain_chunk.cpp':'01199d98cc66d16034b081d9abcf92f10702f938'}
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
    need(set(git('diff-tree','--no-commit-id','--name-only','-r','HEAD').splitlines())==FILES and git('status','--porcelain')=='','exact six-path helper-only delta')
    for p,b in PRODUCT.items():need(git('rev-parse','HEAD:'+p)==b,'exact product and fixture '+p)
    for p,t,h in HELPERS.values():need(sha(ROOT/p)==h,'unchanged measured helper '+p)
    old=checked(['git','show','HEAD^:.github/workflows/ci.yml'])
    need((ROOT/'.github/workflows/ci.yml').read_bytes()==old.replace(b'  push:\n',('  push:\n    branches-ignore: ['+BRANCH+']\n').encode(),1),'stock CI branch-ignore only')
    old_cmake=checked(['git','show','HEAD^:CMakeLists.txt'])
    now=(ROOT/'CMakeLists.txt').read_bytes()
    need(now.startswith(old_cmake) and digest(now)=='fbf8256e767bc678dbd3c6e33895148a7165b5e8e3f46e2b3e5b944a8dfa5c6d','stock CMake unchanged prefix and exact appended helpers')
    helper=(ROOT/HELPERS['dcc'][0]).read_text()
    need(helper.count('TRIPLEBIT_EXPERIMENTAL_MEMORY_DOMAIN_CHUNK')==1 and len(re.findall(r'\benabled\b',helper))==3 and 'std::cout<<"MODE "<<(enabled?"ON":"OFF")<<" DCC\\n";' in helper,'historical DCC helper mode-label-only macro')
    return {'head':head,'tree':git('rev-parse','HEAD^{tree}'),'parent':BASE,'parent_tree':TREE,'files':{n:sha(ROOT/n) for n in sorted(FILES)}}
def normalize(tokens,b,mode,tu=None):
    need(not any('WORK_COUNTERS' in x or x.startswith('@') for x in tokens),'no diagnostic hook / response')
    for f in DISABLE:need(tokens.count(f)==int(mode=='OFF'),'uniform disable flags')
    label_expected=int(mode=='ON' and tu==HELPERS['dcc'][0])
    need(tokens.count(LABEL)==label_expected,'DCC helper-only receipt label')
    need(not any('TRIPLEBIT_DISABLE_MEMORY_DOMAIN_' in x and x not in DISABLE for x in tokens),'no other disable spelling')
    return [x.replace(str(b),'<BUILD>').replace(str(ROOT),'<SOURCE>') for x in tokens if x not in DISABLE and x!=LABEL]
def mode_build(mode,rt,compiler):
    b=rt/('combined-compile-'+mode.lower())
    need(not b.exists(),'fresh build dir')
    subprocess.run(['cmake','-S',str(ROOT),'-B',str(b),'-G','Unix Makefiles','-DBUILD_TESTING=OFF','-DTRIPLEBIT_INSTALL_MEMORY_EXPLORER=OFF','-DCMAKE_BUILD_TYPE=Release','-DCMAKE_EXPORT_COMPILE_COMMANDS=ON',f'-DCMAKE_CXX_COMPILER={compiler}',f'-DCMAKE_CXX_FLAGS={" ".join(DISABLE) if mode=="OFF" else ""}','-DTRIPLEBIT_BUILD_COMBINED_DOMAIN_TIMING=ON','-DTRIPLEBIT_COMBINED_DOMAIN_TIMING_OFF='+('ON' if mode=='OFF' else 'OFF'),'-DCMAKE_CXX_COMPILER_LAUNCHER=','-DCMAKE_EXE_LINKER_FLAGS='],check=True,timeout=90)
    controls={}
    for e in json.loads((b/'compile_commands.json').read_text()):
        n=P(e['file']).resolve().relative_to(ROOT).as_posix();argv=e.get('arguments') or shlex.split(e['command'])
        need(n not in controls and P(e['directory']).resolve()==b and P(argv[0]).resolve()==P(compiler).resolve(),'exact compiler/TU')
        clean=normalize(argv,b,mode,n)
        need(all(x in clean for x in ('-O3','-DNDEBUG','-std=c++20','-c','-o')),'release compile flags')
        need(n not in CORE+[h[0] for h in HELPERS.values()] or clean.count(DEGREE)==1,'uniform core/helper default degree macro')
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
    rt=P(os.environ['RUNNER_TEMP']).resolve(strict=True);out=rt/'domain-combined-pair';need(not out.exists(),'fresh output')
    a,db0,l0,p0=mode_build('OFF',rt,compiler)
    b,db1,l1,p1=mode_build('ON',rt,compiler)
    need(db0==db1 and l0==l1,'exact normalized matched compile/link recipe')
    changes=[n for n in CORE if p0['core_objects'][n]!=p1['core_objects'][n]]
    need(set(changes)=={'src/query/execution.cpp','src/storage/scan.cpp'},'exact only expected product object changes')
    for k in HELPERS:need(p0['binaries'][k]['binary_sha256']!=p1['binaries'][k]['binary_sha256'],'distinct linked pair')
    need(p0['binaries']['degree']['helper_object_sha256']==p1['binaries']['degree']['helper_object_sha256'],'identical degree helper object')
    need(p0['binaries']['dcc']['helper_object_sha256']!=p1['binaries']['dcc']['helper_object_sha256'],'DCC receipt label only expected helper object difference')
    need(prove_source()==source,'unchanged checkout')
    out.mkdir(mode=0o700)
    names=[]
    for mode,src in [('off',a),('on',b)]:
        for k,(p,t,h) in HELPERS.items():
            n=k+'-'+mode;dst=out/n;shutil.copyfile(src/t,dst);dst.chmod(0o700);names.append(n)
    m={'kind':'domain-combined-build-only-pair-v1','source':source,'compiler_sha256':sha(compiler),'compiler_version':version,'disable_flags':DISABLE,'dcc_helper_receipt_label_only':LABEL,'compile_recipe':db0,'link_recipe':l0,'core_object_delta':changes,'modes':{'OFF':p0,'ON':p1},'native_workload_executed':False,'performance_benchmark_executed':False}
    (out/'manifest.json').write_text(json.dumps(m,sort_keys=True,indent=2)+'\n')
    (out/'SHA256SUMS').write_text(''.join(f'{sha(out/n)}  {n}\n' for n in sorted(names+['manifest.json'])))
    print('PASS shared core per mode and both exact helper pairs; no benchmark executed')
if __name__=='__main__':main()
