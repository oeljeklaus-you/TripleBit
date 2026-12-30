"""Static compile-artifact provenance, never launch a candidate ELF."""
import os,sys,re,shlex,json,hashlib,subprocess,shutil
from pathlib import Path
import prb_focused_verify as prior
import prb_resident_receipts as receipts
BASE='ef88df8ab9876fd7d8aac3244ac80b8e6a149f17'
TREE='6ae8c762d3b111d3ab12c7495eb4331e1ef06504'
TARGET='triplebit_prb_resident_bench'
HELPER='tests/prb_resident_bench.cpp'
FEATURE='-DTRIPLEBIT_EXPERIMENTAL_PREPARED_RESIDENT_BGP=1'
PATHS={'.github/workflows/ci.yml','.github/workflows/prb-resident-matched-compile.yml','CMakeLists.txt',HELPER,'tests/prb_resident_build.py','tests/prb_resident_plan.json','tests/prb_resident_receipts.py'}
CMAKE=b'''    # Validation-only distinct resident timing helper; compile-only never runs it.
    option(TRIPLEBIT_BUILD_PRB_RESIDENT_BENCH "Build distinct resident PRB matched helper" OFF)
    if(TRIPLEBIT_BUILD_PRB_RESIDENT_BENCH)
        add_executable(triplebit_prb_resident_bench tests/prb_resident_bench.cpp)
        target_link_libraries(triplebit_prb_resident_bench PRIVATE triplebit_core)
    endif()
'''
PINS={'include/triplebit.hpp':'25031a396061c15ad19b7f66ace0607dfe90cd3b',
 'src/storage/graph.hpp':'39da06bdff6c13ba880b81d18180640d67d9c736',
 'src/storage/storage.cpp':'6d414290cb474d84ce6c06ff569458dc419b3788',
 'src/query/execution.cpp':'68ef40b9c340bcc4347113195e9e69da7f1b13f7',
 'src/storage/snapshot.cpp':'fc8329302a1c93db32e651ebcd4153dcadd6b75b',
 'src/storage/scan.cpp':'57f1d8f80a81c98c6dbd8db47a265d57da942c16',
 'tests/prb_resident_combination.cpp':'e885cfb50d5e27242162d4f7174c6e493811565c',
 'tests/prb_resident_combination_verify.py':'ddef24d6e457b007c53f13903cbefc72aaf9a426',
 'tests/prb_resident_combination_ci.py':'a017d1f72f3158b12f8857564a0a6e1c886ced36',
 'tests/prb_focused_verify.py':'0336d089174d7178f714e465f3ca2b01b17f87e9'}
TOOL_HASHES={'/usr/bin/x86_64-linux-gnu-ar':'b915d4505160f07a77be56ae2a8d50b9df4a4a8b2875c81fc00ec79470054eac','/usr/bin/x86_64-linux-gnu-g++-13':'1353e9bdd29a7295c7226bf6c63abccce056d8cac31f112e5cdbecc3f28c2769','/usr/bin/x86_64-linux-gnu-ranlib':'0593498945113466892cff38f6a2b5b63357579202cc1ddcc3d230f5872200a8'}
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def run(*args,cwd=None):return subprocess.check_output(args,cwd=cwd)
def sha(b):return hashlib.sha256(b).hexdigest()
def dump(x):return json.dumps(x,sort_keys=True,separators=(',',':'))
def file_sha(x):return sha(Path(x).read_bytes())
def git(*args):return run('git',*args).decode().strip()
def source():
    head=git('rev-parse','HEAD');need(head==os.environ['GITHUB_SHA'],'exact workflow head')
    need(git('show','-s','--format=%P','HEAD')==BASE and git('rev-parse','HEAD^^{tree}')==TREE,'sole qualified parent')
    need(not git('status','--porcelain'),'clean exact source')
    subprocess.run(['git','diff','--check','HEAD^','HEAD'],check=True)
    need(set(git('diff','--name-only','--no-renames','HEAD^','HEAD').splitlines())==PATHS,'exact validation-only paths')
    for name,pin in PINS.items():
        raw=Path(name).read_bytes();need(prior.blob(raw)==pin and raw==run('git','show','HEAD^:'+name),'unchanged qualified product/fixture '+name)
    helper=Path(HELPER).read_bytes();gate=helper[helper.index(b'bool prework_barrier() noexcept'):helper.index(b'void require(')]
    need(sha(gate)=='2c3a90877697936e3a2b8c3fb31a25b61c3a8982d578b8e89dbf7b33d86b1bd2' and b'int main(int argc,char** argv){\n    if(!prework_barrier())return 125;' in helper,'exact first-main G+EOF barrier')
    c=Path('CMakeLists.txt').read_bytes();need(c.count(CMAKE)==1 and c.replace(CMAKE,b'',1)==run('git','show','HEAD^:CMakeLists.txt'),'sole scoped CMake addition')
    ci=run('git','show','HEAD^:.github/workflows/ci.yml');old=b'validation/prb-resident-combination-correctness-20261231]'
    need(ci.count(old)==1 and ci.replace(old,old[:-1]+b', validation/prb-resident-matched-compile-20261231]',1)==Path('.github/workflows/ci.yml').read_bytes(),'sole branch-ignore append')
    p,b=receipts.load_plan();need(sha(b)=='fb93f32537cbc5fa51fa4213d4a6e0088b591058b2711748b2f96f58d7706531','fixed exact plan')
    return {'head':head,'parent':BASE,'parent_tree':TREE,'tree':git('rev-parse','HEAD^{tree}'),'changed_paths':{p:file_sha(p) for p in sorted(PATHS)},'prior_resident_actual_proof_sha256':'a89aab52cccf11b83fcc021509aa869eb8b67bd3ba8793071c52b7014d291189','prior_resident_scene_digest':'521dfee753eab7359f34d6e46703af7597ec97e0cccd433772fd8a60bceab410','original_disk_and_40_performance_hold':True,'prior_hold':p['prior_hold'],'plan_sha256':sha(b)}
def capture(build,out,stack,mode,verbose_log):
    s=source();src=Path.cwd();compiler=Path('/usr/bin/c++').resolve(strict=True);ar=Path('/usr/bin/ar').resolve(strict=True);ranlib=Path('/usr/bin/ranlib').resolve(strict=True)
    tools={str(x):file_sha(x) for x in (compiler,ar,ranlib)};need(tools==TOOL_HASHES,'exact qualified GCC13/ar/ranlib identity')
    rows=json.loads((build/'compile_commands.json').read_text());expected=(prior.STACK if stack=='max' else set())|({FEATURE} if mode=='on' else set())
    found=set();core=set();scalar=set();commands={};exact_built_recipes={}
    for r in rows:
        a=prior.args(r);name=str(Path(r['file']).relative_to(src));target=next((x for x in a if 'CMakeFiles/' in x and x.endswith('.o')),None)
        need(target is not None and (name,target) not in found,'unique configured TU');found.add((name,target))
        need(Path(a[0]).resolve(strict=True)==compiler and Path(r['directory']).resolve(strict=True)==build,'same literal resolved compiler/build path')
        alt='CMakeFiles/triplebit_swar_decode_scalar_test.dir/' in target
        allowed=expected|({'-DTRIPLEBIT_FORCE_SCALAR_ID_DECODE=1'} if alt else set());defs=[x for x in a if x.startswith(('-DTRIPLEBIT_','-UTRIPLEBIT_'))]
        need(len(defs)==len(allowed) and set(defs)==allowed,'uniform flags '+name)
        # Exact configured standalone fault DLL recipe in actual Stage A:
        # not a built target in this compiler-only job; no transitive C++20.
        # Only this source+object path is exempt from the C++20 argument.
        language=[x for x in a if x.startswith('-std=')]
        if name=='tests/post_publish_fsync_fault.cpp':
            need(target=='CMakeFiles/triplebit_post_publish_fsync_fault.dir/tests/post_publish_fsync_fault.cpp.o' and language==[] and a.count('-fPIC')==1 and a.count('-Dtriplebit_post_publish_fsync_fault_EXPORTS')==1,'exact standalone fault DLL configured recipe')
        else:need(language==['-std=c++20'],'exact C++20 all remaining configured TUs')
        need('-O3' in a and '-DNDEBUG' in a and not any(x.startswith(('-fsanitize=','@')) or 'WORK_COUNTERS' in x for x in a),'Release no diagnostic')
        if alt:scalar.add(name)
        if 'CMakeFiles/triplebit_core.dir/' in target:core.add(name)
        if 'CMakeFiles/triplebit_core.dir/' in target or 'CMakeFiles/'+TARGET+'.dir/' in target:exact_built_recipes[target]=a
        commands[name+'@'+target]=[x.replace(str(src),'<SRC>').replace(str(build),'<BUILD>') for x in a if x!=FEATURE]
    need(len(rows)==63 and core==set(prior.CORE) and scalar=={'src/storage/storage.cpp','tests/swar_decode.cpp'},'exact 63 configured TU core21/scalar2')
    need(sum(n==HELPER for n,t in found)==1 and not any(n in ('tests/prb_matched.cpp','tests/prepared_resident_bgp.cpp','tests/prb_resident_combination.cpp','tests/prb_matched_bench.cpp') for n,t in found),'benchmark helper alone')
    archive=build/'libtriplebit_core.a';obj={n:build/'CMakeFiles/triplebit_core.dir'/(n+'.o') for n in prior.CORE}
    members=run(str(ar),'t',str(archive)).decode().splitlines();need(members==[Path(n).name for n in obj.values()] and len(members)==len(set(members)),'exact archive members')
    hashes={}
    for n,p in obj.items():
        b=p.read_bytes();need(run(str(ar),'p',str(archive),p.name)==b,'archive exact actual object '+n);hashes[n]=sha(b)
    helper=build/'CMakeFiles'/(TARGET+'.dir')/(HELPER+'.o')
    actual={p for p in build.rglob('*.o') if 'CompilerIdCXX' not in p.as_posix()};need(actual==set(obj.values())|{helper},'only actual core21+helper built')
    archive_sha=file_sha(archive)
    binary=build/TARGET
    link=shlex.split((build/'CMakeFiles'/(TARGET+'.dir')/'link.txt').read_text())
    need(Path(link[0]).resolve(strict=True)==compiler and link.count('libtriplebit_core.a')==1 and link.count('CMakeFiles/'+TARGET+'.dir/'+HELPER+'.o')==1,'exact helper/core link')
    defs=[x for x in link if x.startswith(('-DTRIPLEBIT_','-UTRIPLEBIT_'))];need(len(defs)==len(expected) and set(defs)==expected,'uniform link definition')
    need(not any(x.startswith(('-fsanitize=','@')) or 'WORK_COUNTERS' in x for x in link),'link no instrumentation')
    # Compare actual verbose native compiler/linker *invocations* (never run these as commands here).
    core_links=(build/'CMakeFiles/triplebit_core.dir/link.txt').read_text().splitlines()
    ar_args,ran_args=map(shlex.split,core_links)
    need(ar_args[:3]==[str(ar),'qc','libtriplebit_core.a'] and len(ar_args)==24 and
         set(ar_args[3:])=={'CMakeFiles/triplebit_core.dir/'+n+'.o' for n in prior.CORE},'exact actual core object archive recipe')
    need(ran_args==[str(ranlib),'libtriplebit_core.a'],'exact ranlib recipe')
    need(verbose_log.is_file() and verbose_log.stat().st_size<=524288,'bounded verbose log')
    log=[]
    for line in verbose_log.read_text().splitlines():
        prefix='cd '+str(build)+' && '
        log.append(line[len(prefix):] if line.startswith(prefix) else line)
    compile_lines=[shlex.split(x) for x in log if x.startswith(str(compiler)+' ') and ' -c ' in x]
    need(len(compile_lines)==len(exact_built_recipes)==22,'exact actual 22 compile invocations')
    actual_recipes={}
    for a in compile_lines:
        t=a[a.index('-o')+1];need(t in exact_built_recipes and t not in actual_recipes,'exact actual compiled target')
        need(a.count('-MD')==a.count('-MT')==a.count('-MF')==1,'dependency argv only')
        at=a.index('-MD');need(a[at:at+5]==['-MD','-MT',t,'-MF',t+'.d'] and a[:at]+a[at+5:]==exact_built_recipes[t],'exact actual compile equals configured recipe')
        actual_recipes[t]=a
    for args in (ar_args,ran_args):
        need([shlex.split(x) for x in log if x.startswith(args[0]+' ') and 'libtriplebit_core.a' in x]==[args],'exact actual archive invocation')
    need([shlex.split(x) for x in log if x.startswith(str(compiler)+' ') and (' -o '+TARGET+' ') in x]==[link],'actual exact linker invocation')
    header=run('readelf','-h',str(binary)).decode();static={k.strip():v.strip() for k,v in re.findall(r'^ +([^:\n]+):\s+([^\n]+)$',header,re.M) if k.strip() in ('Class','Data','Type','Machine')}
    need(len(static)==4 and static['Class']=='ELF64','static ELF header')
    libs=re.findall(r'Shared library: \[([^\]]+)\]',run('readelf','-d',str(binary)).decode());need(all(re.fullmatch(r'[A-Za-z0-9_.+-]+',x) for x in libs),'static ELF dependency names')
    proof={'source':s,'stack':stack,'mode':mode,'compiler_tools_sha256':tools,'compiler_version':run(str(compiler),'--version').decode().splitlines()[0],'configured_tus':len(rows),'core_objects':hashes,'archive_sha256':archive_sha,'archive_bytes':archive.stat().st_size,'helper_object_sha256':file_sha(helper),'helper_object_bytes':helper.stat().st_size,'actual_compile_count':22,'actual_compile_commands_sha256':sha(dump(actual_recipes).encode()),'actual_ar':ar_args,'actual_ranlib':ran_args,'binary_sha256':file_sha(binary),'binary_bytes':binary.stat().st_size,'compiler_controls':commands,'link_controls':[x.replace(str(src),'<SRC>').replace(str(build),'<BUILD>') for x in link if x!=FEATURE],'static_elf':static,'needed_libraries':libs,'runtime_executed':False}
    dest=out/mode;dest.mkdir(parents=True,exist_ok=False)
    # Carry actual core archive, helper object and ELF bytes for independent static verification.
    need(0<archive.stat().st_size<=12*1024**2 and 0<binary.stat().st_size<=4*1024**2 and
         0<helper.stat().st_size<=2*1024**2,'predeclared per-mode artifact file bounds')
    shutil.copyfile(binary,dest/TARGET);os.chmod(dest/TARGET,0o755)
    shutil.copyfile(archive,dest/'libtriplebit_core.a')
    shutil.copyfile(helper,dest/'helper.o')
    shutil.copyfile(build/'compile_commands.json',dest/'compile_commands.json')
    shutil.copyfile(build/'CMakeFiles/triplebit_core.dir/link.txt',dest/'core-link.txt')
    shutil.copyfile(build/'CMakeFiles'/(TARGET+'.dir')/'link.txt',dest/'helper-link.txt')
    shutil.copyfile(verbose_log,dest/'build.txt')
    (dest/'manifest.json').write_text(dump(proof)+'\n')
    (dest/'SHA256SUMS').write_text(''.join(file_sha(p)+'  '+p.name+'\n' for p in sorted(dest.iterdir()) if p.is_file()))
    if mode=='on':
        off=json.loads((out/'off/manifest.json').read_text())
        for k in ('source','stack','compiler_tools_sha256','compiler_version','configured_tus','compiler_controls','link_controls','static_elf','needed_libraries'):need(off[k]==proof[k],'exact paired '+k)
        changed={k for k in hashes if hashes[k]!=off['core_objects'][k]};need(changed=={'src/query/execution.cpp'},'expected only execution core object difference; HOLD on others')
        need(off['helper_object_sha256']!=proof['helper_object_sha256'] and off['binary_sha256']!=proof['binary_sha256'],'explicit feature helper and ELF differ')
        (out/'pair.json').write_text(dump({'source':s,'stack':stack,'off_manifest_sha256':file_sha(out/'off/manifest.json'),'on_manifest_sha256':file_sha(dest/'manifest.json'),'changed_core_objects':sorted(changed),'same_on_binary_for_direct_and_prepared':True,'runtime_executed':False,'prior_disk_hold':True,'old_off_archive_identity_claim':False})+'\n')
        need(sum(p.stat().st_size for p in out.rglob('*') if p.is_file())<=28*1024**2,'bounded actual pair transport bytes')
if __name__=='__main__':
    stack,mode=sys.argv[1:3];need(stack in ('default','max') and mode in ('off','on'),'scope')
    capture(Path(sys.argv[3]).resolve(strict=True),Path(sys.argv[4]).resolve(),stack,mode,Path(sys.argv[5]).resolve(strict=True))
