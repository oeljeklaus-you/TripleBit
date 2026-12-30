"""Source-only future compile-only builder. Deliberate HOLD until actual full proof is pinned."""
from pathlib import Path
import hashlib,json,os,re,shlex,subprocess,shutil,importlib.util
import spm_static_section_witness as section_witness
import spm_bounded_disasm as expanded_witness
ROOT=Path.cwd().resolve()
BASE='79fcdaf0d570196528aacc75b2ba0e2a6175104e'
TREE='5761591d2c32164bf6063d81ebb3f6ee61e06906'
FOCUSED='3c1c02652fe14f5c49665e30985d15d63897b876'
FOCUSED_TREE='59a754166248fea3f14e2fb14e8b3ec3a51344a8'
MAIN='c488ccf8c06819e51d739878225f368909c0ad56'
MAIN_TREE='109d22dd74be764bb604a05f738b98ec49ecacb1'
BRANCH='validation/spm-genuine-resident-select-section-witness-build-only-20261231'
FAILED='cdf9db3596e9f9dc917ac298816d8a9247d63cb4'
FAILED_TREE='324cebc17d31fa83adc0b6c2a0925087d289e2c3'
SECTION_SHA='68388ac228dc0bc1048d76b16449bced2b8f1c3ba46788e6269f6dbb3d2a69d7'
EXPANDED_SHA='95cd86d2007652419bcadb148a317fe20c5ba2a5b1285512d43519ec51e5fa65'
FAILED_PROOF_SHA='2efeb6e3768a09bf8f5f843d82758d6490a8bd7f1be35218778b174f35bdcb05'
HELPER='tests/spm_primary_select.cpp'
RECEIPT='tests/spm_primary_select_receipts.py'
GATE='tests/spm_primary_select_full_proof.json'
HELPER_SHA='85a7629096b33da066506ff1a7fa6afadf878b14c229d123c146743768036114'
RECEIPT_SHA='ae65100e0943b6c9dd2b652f1f1dc3b57b0202cf3849318d4f9e7374e9f8f154'
FULL_PROOF_SHA='e04608371ff522b85f044ec4951037e01d498a60cfd6b09bba4eadeae98e6ab7'
FULL_RAW_PROOF_SHA='1727bbaf3563958b6d2100847912daec920e420b72daa26c1c7c0064f1288db1'
FOCUSED_PROOF_SHA='e1aaa90d24a2ad118ba46548229df86f55507d8c4fa607e970597f42e6c78ac1'
OLDOFF_PROOF_SHA='1cf21d5e040fa1b0044ec1a04cd3e81d0c0c6146a8e2d82ce4eb35f79a7088ed'
ARCHIVE_SHA='3d9c3313a8f68b5e2602761044a7dddadf35a668fc0a0adcea1ab163340ce4b5'
COMPILER='/usr/bin/x86_64-linux-gnu-g++-13'
AR='/usr/bin/x86_64-linux-gnu-ar'
RANLIB='/usr/bin/x86_64-linux-gnu-ranlib'
PINS={COMPILER:'1353e9bdd29a7295c7226bf6c63abccce056d8cac31f112e5cdbecc3f28c2769',AR:'b915d4505160f07a77be56ae2a8d50b9df4a4a8b2875c81fc00ec79470054eac',RANLIB:'0593498945113466892cff38f6a2b5b63357579202cc1ddcc3d230f5872200a8'}
A='-DTRIPLEBIT_EXPERIMENTAL_PHYSICAL_ORDERED_PAIR=1'
B='-DTRIPLEBIT_EXPERIMENTAL_PHYSICAL_BASIC_ROOT=1'
C='-DTRIPLEBIT_EXPERIMENTAL_AGGREGATE_PRODUCER=1'
S='-DTRIPLEBIT_EXPERIMENTAL_SINGLE_PEAK_MERGE=1'
CORE='src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp src/query/execution.cpp src/query/explore.cpp src/query/parallel/parallel_scan.cpp src/query/parallel/query_workers.cpp src/storage/storage.cpp src/storage/wal_changes.cpp src/storage/wal_dictionary.cpp src/storage/scan.cpp src/storage/snapshot.cpp src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp'.split()
LIBS=['/usr/lib/x86_64-linux-gnu/libpcre2-8.so','/usr/lib/x86_64-linux-gnu/libcrypto.so']
def need(x,why):
    if not x:raise RuntimeError(why)
def sha(b):return hashlib.sha256(b).hexdigest()
def file_sha(p):return sha(Path(p).read_bytes())
def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def checked(a,cwd=None,timeout=120):return subprocess.check_output([str(v) for v in a],cwd=cwd,timeout=timeout)
def git(*a):return checked(['git',*a],cwd=ROOT).decode().strip()
def tool(path):
    p=Path(path).resolve(strict=True);return {'path':str(p),'sha256':file_sha(p),'version':checked([p,'--version']).decode().splitlines()[0]}
def verify_source():
    need(FULL_PROOF_SHA is not None and re.fullmatch('[a-f0-9]{64}',FULL_PROOF_SHA),'HOLD until full actual raw proof sealed')
    need(git('rev-parse','HEAD')==os.environ['GITHUB_SHA'] and os.environ['GITHUB_REF']=='refs/heads/'+BRANCH and os.environ['GITHUB_RUN_ATTEMPT']=='1' and os.environ['GITHUB_EVENT_NAME']=='push','exact designated first build-only source')
    need(git('rev-parse','HEAD^')==FAILED and git('rev-parse',FAILED+'^{tree}')==FAILED_TREE and git('rev-parse',FAILED+'^')==BASE and git('rev-parse',BASE+'^{tree}')==TREE and git('rev-parse',BASE+'^')==FOCUSED and git('rev-parse',FOCUSED+'^{tree}')==FOCUSED_TREE and git('rev-parse',FOCUSED+'^')==MAIN and git('rev-parse',MAIN+'^{tree}')==MAIN_TREE,'exact reviewed actual lineage')
    need(git('status','--porcelain')=='' and file_sha(ROOT/HELPER)==HELPER_SHA and file_sha(ROOT/RECEIPT)==RECEIPT_SHA,'exact clean helper/oracle')
    delta=set(git('diff','--name-only','HEAD^','HEAD').splitlines())
    need(delta=={'.github/workflows/ci.yml','.github/workflows/spm-primary-select-section-witness-build-only.yml','tests/spm_static_section_witness.py','tests/spm_bounded_disasm.py','tests/spm_primary_failed_text_witness.json','tests/spm_primary_select_build.py'},'exact six evidence-only paths')
    need((ROOT/'CMakeLists.txt').read_bytes()==checked(['git','show',BASE+':CMakeLists.txt']),'product CMake exact; no added test target')
    for path in ('src/query/execution.cpp','src/query/algebra.cpp','src/storage/storage.cpp','src/storage/graph.hpp','include/triplebit.hpp','tests/spm_resident.cpp','tests/spm_genuine_expected.json'):
        need(git('rev-parse','HEAD:'+path)==git('rev-parse',BASE+':'+path),'exact unchanged reviewed product')
    need(file_sha(ROOT/'tests/spm_static_section_witness.py')==SECTION_SHA and file_sha(ROOT/'tests/spm_bounded_disasm.py')==EXPANDED_SHA and file_sha(ROOT/'tests/spm_primary_failed_text_witness.json')==FAILED_PROOF_SHA,'exact reviewed evidence-only source pins')
    need(git('rev-parse','HEAD:'+HELPER)==git('rev-parse',FAILED+':'+HELPER) and git('rev-parse','HEAD:'+RECEIPT)==git('rev-parse',FAILED+':'+RECEIPT),'exact prior failed helper and receipt bytes')
    failed=json.loads((ROOT/'tests/spm_primary_failed_text_witness.json').read_bytes())
    need(failed['run']==52819004614 and failed['job']==163499649707 and failed['head']==FAILED and failed['tree']==FAILED_TREE and failed['conclusion']=='failure' and failed['original_complete_output_bytes'] is None and failed['raw_artifact_count']==0 and failed['no_retry'] is True,'prior exact HOLD retained')
    # Compact source gate must be constructed only after actual full raw observation.
    raw=(ROOT/GATE).read_bytes();g=json.loads(raw)
    need(sha(raw)==FULL_PROOF_SHA and g['actual_full_complete'] is True and g['full_run']==52814005320 and g['oldoff_run']==52814005168 and g['head']==BASE and g['tree']==TREE and g['full_raw_proof_sha256']==FULL_RAW_PROOF_SHA,'actual exact full independent gate')
    need(g['release_named']==320 and g['scoped_sanitizer_named']==15 and g['stock_named']==15 and g['stock_commands']==36 and g['oldoff_archive_sha256']==ARCHIVE_SHA and g['focused_proof_sha256']==FOCUSED_PROOF_SHA and g['oldoff_proof_sha256']==OLDOFF_PROOF_SHA,'required actual prior source and old-OFF witness')
    return g
def old_projection(src):
    execution=src/'src/query/execution.cpp';b,n=re.subn(rb'^#ifdef TRIPLEBIT_EXPERIMENTAL_SINGLE_PEAK_MERGE\n(.*?)^#else\n(.*?)^#endif\n',lambda m:m[2],execution.read_bytes(),flags=re.M|re.S)
    need(n==7,'exact SPM inverse branches');execution.write_bytes(b)
    cmake=src/'CMakeLists.txt';x=cmake.read_text()
    x,n=re.subn(r'option\(TRIPLEBIT_EXPERIMENTAL_SINGLE_PEAK_MERGE[^\n]*\nif\(TRIPLEBIT_EXPERIMENTAL_SINGLE_PEAK_MERGE\)\n    target_compile_definitions[^\n]*\nendif\(\)\n','',x);need(n==1,'exact SPM CMake option inverse')
    x,n=re.subn(r'    add_executable\(triplebit_single_peak_merge_test[^\n]*\n    target_link_libraries[^\n]*\n    if\(TRIPLEBIT_EXPERIMENTAL_SINGLE_PEAK_MERGE\)\n        target_compile_definitions[^\n]*\n    endif\(\)\n    add_test[^\n]*\n    set_tests_properties[^\n]*\n','',x);need(n==1,'exact SPM CMake test inverse')
    a=x.index('    add_executable(triplebit_spm_resident_test ');b=x.index('    add_executable(triplebit_physical_basic_root_test ',a);cmake.write_text(x[:a]+x[b:])
    for path in ('tests/single_peak_merge.cpp','tests/spm_resident.cpp','tests/spm_expected.json','tests/spm_genuine_expected.json'):(src/path).unlink()
    pins=json.loads((ROOT/'tests/physical_plan_combined_expected.json').read_bytes())['product_pins']
    pins['CMakeLists.txt']='485822e89ccd443a643445cb1552fd931f0a4926'
    pins.update({'include/triplebit.hpp':'d6925f7a933b59f1d1c151cc4be592230d3e2189','src/storage/graph.hpp':'6013f591ce38dcb05c125fa6dda8f1a7f2f9889e','src/storage/storage.cpp':'019a0633d603b86f5e585426315abc3849d6f017','tests/resident_analyzed_build.cpp':'b59a7a558281983bfb880117215ee7d6e97b1f92'})
    need(len(pins)==13 and all(blob((src/p).read_bytes())==h for p,h in pins.items()),'exact previously actual old analyzed ABC source projection')
def symbols(helper):
    raw=checked(['/usr/bin/nm','-u','-C',helper]).decode();need(raw.isascii() and 0<len(raw)<=65536,'bounded actual helper symbol inventory')
    forbidden=re.compile(r'filesystem::(?:__cxx11::)?(?:temp_directory_path|create_director|remove|directory_iterator|recursive_directory_iterator|file_size|symlink_status|status\()|basic_(?:if|of|f)stream|basic_filebuf|__basic_file|EVP_|(?:^|\s)(?:open|open64|openat|openat64|__open_2|__open64_2|fopen|fopen64|fclose|close|mkdir|mkdirat|rmdir|unlink|unlinkat|opendir|fdopendir|readdir|closedir|rename|renameat|mkstemp|mkdtemp|pread|pwrite|stat|stat64|fstat|fstat64|lstat|lstat64|__xstat|__fxstat|__lxstat)(?:@|$|\()',re.I)
    hits=[x for x in raw.splitlines() if forbidden.search(x)];need(not hits,'no direct helper filesystem/FD/crypto path')
    # Existing G+EOF read/write are expected, only source gate uses them.
    need(any(re.search(r'\bU read(?:@|$)',x) for x in raw.splitlines()) and any(re.search(r'\bU write(?:@|$)',x) for x in raw.splitlines()),'actual fixed handshake dependencies')
    return {'sha256':sha(raw.encode()),'lines':raw.splitlines(),'forbidden':hits}
def mode_build(mode,work):
    src=work/'source';build=work/'build';need(not src.exists() and not build.exists(),'same fresh absolute source/build paths')
    src.mkdir()
    # Copy source bytes only through git archive; no native helper execution.
    tar=work/'archive.tar';tar.write_bytes(checked(['git','archive',os.environ['GITHUB_SHA']],cwd=ROOT,timeout=120))
    checked(['tar','-xf',tar,'-C',src]);tar.unlink()
    if mode=='OLD':old_projection(src)
    need(file_sha(src/HELPER)==HELPER_SHA,'same exact public helper source')
    flags=[B,C]+([S] if mode=='ON' else [])
    subprocess.run(['cmake','-S',str(src),'-B',str(build),'-G','Unix Makefiles','-DBUILD_TESTING=OFF','-DBUILD_SHARED_LIBS=OFF','-DTRIPLEBIT_INSTALL_MEMORY_EXPLORER=OFF','-DCMAKE_BUILD_TYPE=Release','-DCMAKE_EXPORT_COMPILE_COMMANDS=ON',f'-DCMAKE_CXX_COMPILER={COMPILER}',f'-DCMAKE_AR={AR}',f'-DCMAKE_RANLIB={RANLIB}','-DCMAKE_CXX_COMPILER_LAUNCHER=','-DCMAKE_EXE_LINKER_FLAGS=','-DTRIPLEBIT_EXPERIMENTAL_PHYSICAL_ORDERED_PAIR=ON','-DCMAKE_CXX_FLAGS='+' '.join(flags)],check=True,timeout=120)
    rows=json.loads((build/'compile_commands.json').read_bytes());core={};configured={}
    for row in rows:
        args=shlex.split(row['command']);o=args[args.index('-o')+1]
        n=Path(row['file']).relative_to(src).as_posix()
        need(o not in configured and args[0]==COMPILER and Path(row['directory']).resolve()==build,'exact full configured recipe identity')
        is_core=o.startswith('CMakeFiles/triplebit_core.dir/')
        macros=[x for x in args if x.startswith(('-DTRIPLEBIT_','-UTRIPLEBIT_'))]
        want=([A] if is_core else [])+flags
        need(set(macros)==set(want) and len(macros)==len(want) and '-O3' in args and '-DNDEBUG' in args,'only exact fixed configured feature flags')
        configured[o]=[x for x in args if x!=S]
        if not is_core:continue
        need(n in CORE and n not in core and args[0]==COMPILER and o=='CMakeFiles/triplebit_core.dir/'+n+'.o' and args[args.index('-c')+1]==row['file'],'exact source output/compiler')
        macros=[x for x in args if x.startswith(('-DTRIPLEBIT_','-UTRIPLEBIT_'))]
        need(set(macros)==set([A]+flags) and len(macros)==len([A]+flags) and '-O3' in args and '-DNDEBUG' in args,'ABC111 fixed and only SPM differs')
        core[n]=[x for x in args if x!=S]
    need(set(core)==set(CORE) and len(configured)==27,'exact 27 configured recipes including 21 core')
    subprocess.run(['cmake','--build',str(build),'--parallel','2','--target','triplebit_core'],check=True,timeout=900)
    archive=build/'libtriplebit_core.a';members=checked([AR,'t',archive]).decode().splitlines();need(members==[Path(n).name+'.o' for n in CORE],'exact ordered archive member inventory')
    objs={}
    for n,m in zip(CORE,members):
        data=(build/'CMakeFiles/triplebit_core.dir'/(n+'.o')).read_bytes();need(data==checked([AR,'p',archive,m]),'actual archived object equals raw built member')
        objs[n]={'sha256':sha(data),'bytes':len(data),'member':m}
    links=[shlex.split(x) for x in (build/'CMakeFiles/triplebit_core.dir/link.txt').read_text().splitlines()]
    need(len(links)==2 and Path(links[0][0]).resolve()==Path(AR) and Path(links[1][0]).resolve()==Path(RANLIB) and links[0][2]=='libtriplebit_core.a' and links[1][1:]==['libtriplebit_core.a'] and links[0][3:]==['CMakeFiles/triplebit_core.dir/'+n+'.o' for n in CORE] and links[1][1:]==['libtriplebit_core.a'],'exact ar/ranlib recipes')
    # Same public helper manual compiler invocation, entirely macro-free apart from NDEBUG.
    obj=build/'helper.o';dep=build/'helper.d';exe=build/'spm-primary-select'
    hcmd=[COMPILER,'-O3','-DNDEBUG','-std=c++20','-I'+str(src/'include'),'-MD','-MF',str(dep),'-c',str(src/HELPER),'-o',str(obj)]
    subprocess.run(hcmd,cwd=build,check=True,timeout=120)
    recipe=[COMPILER,'-O3','-DNDEBUG',str(obj),'-o',str(exe),str(archive),*LIBS]
    subprocess.run(recipe,cwd=build,check=True,timeout=120)
    d=dep.read_text().replace('\\\n',' ').split(':',1)[1];paths={Path(n).resolve() for n in shlex.split(d)}
    repo=sorted(str(n.relative_to(src)) for n in paths if n.is_relative_to(src))
    need(repo==sorted([HELPER,'include/triplebit.hpp']),'exact public-only repo dependency list')
    system=sorted(str(n) for n in paths if not n.is_relative_to(src))
    need(not any(n.endswith('/openssl/evp.h') for n in system),'no direct EVP dependency')
    raw=exe.read_bytes();need(0<len(raw)<=8*1024*1024 and raw[:6]==b'\x7fELF\x02\x01' and raw[18:20]==b'>\0','exact bounded x86-64 ELF64')
    dynamic=checked(['readelf','-d',exe]).decode();needed=re.findall(r'Shared library: \[([^\]]+)\]',dynamic)
    need(not any(x in dynamic for x in ('RPATH','RUNPATH')) and set(needed)=={'libcrypto.so.3','libpcre2-8.so.0','libstdc++.so.6','libm.so.6','libgcc_s.so.1','libc.so.6'},'exact dynamic library inventory without RPATH')
    section=section_witness.verify(obj.read_bytes())
    need(section['object_sha256']==file_sha(obj) and section['object_bytes']==obj.stat().st_size and section['exec_sections'] and section['relocations'],'exact full static machine-code witness')
    text_witness=expanded_witness.witness(obj)
    # Persist immutable separate diagnostic evidence immediately, including overflow/failure.
    evidence=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)/'spm-primary-static-text-evidence'
    with (evidence/(mode.lower()+'.json')).open('x') as f:json.dump({'mode':mode,'object_sha256':section['object_sha256'],'section_witness_sha256':sha(json.dumps(section,sort_keys=True,separators=(',',':')).encode()),'original_expanded_text_witness':text_witness},f,sort_keys=True);f.write('\n')
    need(text_witness['status'] in ('COMPLETE','UNAVAILABLE_CAP_CROSSED'),'exact static tool result; only reviewed explicit expansion overflow separately recorded')
    helper={'section_witness':section,'sha256':file_sha(obj),'bytes':obj.stat().st_size,'repo_dependencies':repo,'system_dependencies_sha256':sha(('\n'.join(system)+'\n').encode()),'symbols':symbols(obj),'compiler_recipe':hcmd,'link_recipe':recipe}
    record={'compiler_recipes':core,'configured_recipes':configured,'archive_recipes':links,'core_objects':objs,'archive_sha256':file_sha(archive),'helper':helper,'binary_sha256':sha(raw),'binary_bytes':len(raw),'dynamic_needed':needed}
    # Store raw object, dependency list, symbol proof and actual compiler/archiver evidence; do not run binary.
    saved=work/(mode.lower()+'-build');build.rename(saved);src.rename(work/(mode.lower()+'-source'))
    return record,saved/'spm-primary-select',text_witness
def main():
    gate=verify_source();tools={n:tool(n) for n in PINS}
    need(all(tools[n]['path']==n and tools[n]['sha256']==h for n,h in PINS.items()),'same actual prior compiler/ar/ranlib exact bytes')
    toolmore={n:tool(n) for n in ('/usr/bin/nm','/usr/bin/readelf','/usr/bin/objdump')}
    work=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)/'spm-primary-select-compile-only'
    need(not work.exists(),'fresh scoped build-only root');work.mkdir()
    evidence=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)/'spm-primary-static-text-evidence';need(not evidence.exists(),'fresh immutable text evidence root');evidence.mkdir()
    old,oldexe,ot=mode_build('OLD',work);off,offexe,ft=mode_build('OFF',work);on,onexe,nt=mode_build('ON',work)
    need(ot['status']==ft['status']==nt['status'],'identical helper text witness class across modes')
    if ot['status']=='COMPLETE':need(ot==ft==nt,'complete expanded text witness exactly identical')
    else:need(all(x['status']=='UNAVAILABLE_CAP_CROSSED' and x['observed_prefix_bytes']==2000001 and x['complete_stdout_bytes'] is None and x['complete_stdout_sha256'] is None and x['cleanup_reaped'] is True for x in (ot,ft,nt)),'explicit original text witness unavailable across all modes; not a full text success')
    need(old==off and off['archive_sha256']==ARCHIVE_SHA,'actual OLD and OFF object/archive/ELF/helper/recipes exactly same and independent prior archive pin')
    need(off['compiler_recipes']==on['compiler_recipes'] and off['configured_recipes']==on['configured_recipes'] and off['archive_recipes']==on['archive_recipes'] and off['helper']==on['helper'] and off['dynamic_needed']==on['dynamic_needed'],'exact normalized matched core and identical macro-free helper')
    changed=[n for n in CORE if off['core_objects'][n]!=on['core_objects'][n]]
    need(changed==['src/query/execution.cpp'] and off['binary_sha256']!=on['binary_sha256'],'only expected execution translation unit differs')
    need(all(tool(n)==v for n,v in {**tools,**toolmore}.items()),'same actual tools after builds')
    out=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)/'spm-primary-select-artifact'
    need(not out.exists(),'fresh exact artifact');out.mkdir()
    for name,path in [('spm-primary-select-off',offexe),('spm-primary-select-on',onexe)]:
        shutil.copyfile(path,out/name);(out/name).chmod(0o700)
    shutil.copyfile(offexe.parent/'helper.o',out/'helper.o')
    shutil.copyfile(offexe.parent/'helper.d',out/'helper.d')
    (out/'helper-nm.txt').write_bytes(checked(['/usr/bin/nm','-u','-C',out/'helper.o']))
    need(file_sha(out/'helper.o')==off['helper']['sha256'] and file_sha(out/'helper-nm.txt')==off['helper']['symbols']['sha256'],'exact raw public helper witness')
    result={'kind':'spm-primary-select-static-section-matched-compile-only-v2','prior_failed_head':FAILED,'prior_failed_tree':FAILED_TREE,'prior_failed_proof_sha256':FAILED_PROOF_SHA,'static_section_witness_sha256':SECTION_SHA,'bounded_expanded_witness_sha256':EXPANDED_SHA,'expanded_text_witnesses':{'old':ot,'off':ft,'on':nt},'expanded_text_witness_complete':ot['status']=='COMPLETE','source':git('rev-parse','HEAD'),'tree':git('rev-parse','HEAD^{tree}'),'parent':FAILED,'parent_tree':FAILED_TREE,'full_source_parent':BASE,'full_source_tree':TREE,'full_gate':gate,'helper_sha256':HELPER_SHA,'receipt_sha256':RECEIPT_SHA,'actual_tools':{**tools,**toolmore},'native_workload_executed':False,'performance_benchmark_executed':False,'old_off_equivalent':True,'changed_core_objects':changed,'old':old,'off':off,'on':on}
    (out/'manifest.json').write_text(json.dumps(result,sort_keys=True,indent=2)+'\n')
    names=sorted(x.name for x in out.iterdir());(out/'SHA256SUMS').write_text(''.join(f'{file_sha(out/n)}  {n}\n' for n in names))
    need(len(list(out.iterdir()))==7 and sum(x.stat().st_size for x in out.iterdir())<=12*1024*1024,'bounded exact compile-only artifact')
    print('PASS old/OFF exactly identical, core21 only execution.cpp changes, identical public helper; no native workload')
if __name__=='__main__':main()
