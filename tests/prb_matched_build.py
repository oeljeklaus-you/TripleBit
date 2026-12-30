"""Static compile-artifact provenance, never launch a candidate ELF."""
import os,sys,re,shlex,json,hashlib,subprocess,shutil
from pathlib import Path
import prb_focused_verify as prior
import prb_matched_receipts as receipts
BASE='9fb1bb52f1bb4d018c03d60caadd1ae6ba093fcf'
TREE='a3ea6b28eaa5d8610912a54acec94c990770c0f4'
TARGET='triplebit_prb_bench'
HELPER='tests/prb_matched_bench.cpp'
FEATURE='-DTRIPLEBIT_EXPERIMENTAL_PREPARED_RESIDENT_BGP=1'
PATHS={'.github/workflows/ci.yml','.github/workflows/prb-matched-compile.yml','CMakeLists.txt',HELPER,'tests/prb_matched_build.py','tests/prb_matched_plan.json','tests/prb_matched_receipts.py'}
CMAKE=b'''    # Validation-only timing helper; compiler-only workflow never executes it.
    option(TRIPLEBIT_BUILD_PRB_BENCH "Build PRB protected matched benchmark" OFF)
    if(TRIPLEBIT_BUILD_PRB_BENCH)
        add_executable(triplebit_prb_bench tests/prb_matched_bench.cpp)
        target_include_directories(triplebit_prb_bench PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
        target_link_libraries(triplebit_prb_bench PRIVATE triplebit_core)
    endif()
'''
PINS={'include/triplebit.hpp':'0f6aa65991766192635c8d8091bc13b9d5d554b2','src/query/execution.cpp':'68ef40b9c340bcc4347113195e9e69da7f1b13f7','tests/prb_matched.cpp':'1b0341d9682dfe3b3c115db7f1ffe6e885bbc2d6','tests/prb_matched_verify.py':'91686eb8ae8128a47ef68f3800662f3026748ee2','tests/prb_focused_verify.py':'0336d089174d7178f714e465f3ca2b01b17f87e9'}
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
    ci=run('git','show','HEAD^:.github/workflows/ci.yml');old=b'validation/prb-matched-correctness-20261231]'
    need(ci.count(old)==1 and ci.replace(old,old[:-1]+b', validation/prb-matched-compile-20261231]',1)==Path('.github/workflows/ci.yml').read_bytes(),'sole branch-ignore append')
    p,b=receipts.load_plan();need(sha(b)=='758350c3e06bd7c551e3b9a954d87e40ace7e8c85bdb7b7db17c84448e53cd8a','fixed exact plan')
    return {'head':head,'parent':BASE,'parent_tree':TREE,'tree':git('rev-parse','HEAD^{tree}'),'changed_paths':{p:file_sha(p) for p in sorted(PATHS)},'prior_stage_a_actual_proof_sha256':p['prior_stage_a']['actual_proof_sha256'],'prior_hold':p['prior_hold'],'plan_sha256':sha(b)}
def capture(build,out,stack,mode):
    s=source();src=Path.cwd();compiler=Path('/usr/bin/c++').resolve(strict=True);ar=Path('/usr/bin/ar').resolve(strict=True);ranlib=Path('/usr/bin/ranlib').resolve(strict=True)
    tools={str(x):file_sha(x) for x in (compiler,ar,ranlib)};need(tools==TOOL_HASHES,'exact qualified GCC13/ar/ranlib identity')
    rows=json.loads((build/'compile_commands.json').read_text());expected=(prior.STACK if stack=='max' else set())|({FEATURE} if mode=='on' else set())
    found=set();core=set();scalar=set();commands={}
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
        commands[name+'@'+target]=[x.replace(str(src),'<SRC>').replace(str(build),'<BUILD>') for x in a if x!=FEATURE]
    need(len(rows)==63 and core==set(prior.CORE) and scalar=={'src/storage/storage.cpp','tests/swar_decode.cpp'},'exact 63 configured TU core21/scalar2')
    need(sum(n==HELPER for n,t in found)==1 and not any(n in ('tests/prb_matched.cpp','tests/prepared_resident_bgp.cpp') for n,t in found),'benchmark helper alone')
    archive=build/'libtriplebit_core.a';obj={n:build/'CMakeFiles/triplebit_core.dir'/(n+'.o') for n in prior.CORE}
    members=run(str(ar),'t',str(archive)).decode().splitlines();need(members==[Path(n).name for n in obj.values()] and len(members)==len(set(members)),'exact archive members')
    hashes={}
    for n,p in obj.items():
        b=p.read_bytes();need(run(str(ar),'p',str(archive),p.name)==b,'archive exact actual object '+n);hashes[n]=sha(b)
    helper=build/'CMakeFiles'/(TARGET+'.dir')/(HELPER+'.o')
    actual={p for p in build.rglob('*.o') if 'CompilerIdCXX' not in p.as_posix()};need(actual==set(obj.values())|{helper},'only actual core21+helper built')
    archive_sha=file_sha(archive)
    if stack=='default' and mode=='off':
        need(archive_sha=='e471fe44395349fea518189b4f204b9c8386295e5fca0fc45677b361ce53abde' and sha(dump(hashes).encode())=='96a93176a7a6cda94f95154c2eb673744df2a322656ec13b7fb361ebf8153ff1','old OFF exact core proof')
    binary=build/TARGET
    link=shlex.split((build/'CMakeFiles'/(TARGET+'.dir')/'link.txt').read_text())
    need(Path(link[0]).resolve(strict=True)==compiler and link.count('libtriplebit_core.a')==1 and link.count('CMakeFiles/'+TARGET+'.dir/'+HELPER+'.o')==1,'exact helper/core link')
    defs=[x for x in link if x.startswith(('-DTRIPLEBIT_','-UTRIPLEBIT_'))];need(len(defs)==len(expected) and set(defs)==expected,'uniform link definition')
    need(not any(x.startswith(('-fsanitize=','@')) or 'WORK_COUNTERS' in x for x in link),'link no instrumentation')
    header=run('readelf','-h',str(binary)).decode();static={k.strip():v.strip() for k,v in re.findall(r'^ +([^:\n]+):\s+([^\n]+)$',header,re.M) if k.strip() in ('Class','Data','Type','Machine')}
    need(len(static)==4 and static['Class']=='ELF64','static ELF header')
    libs=re.findall(r'Shared library: \[([^\]]+)\]',run('readelf','-d',str(binary)).decode());need(all(re.fullmatch(r'[A-Za-z0-9_.+-]+',x) for x in libs),'static ELF dependency names')
    proof={'source':s,'stack':stack,'mode':mode,'compiler_tools_sha256':tools,'compiler_version':run(str(compiler),'--version').decode().splitlines()[0],'configured_tus':len(rows),'core_objects':hashes,'archive_sha256':archive_sha,'helper_object_sha256':file_sha(helper),'binary_sha256':file_sha(binary),'binary_bytes':binary.stat().st_size,'compiler_controls':commands,'link_controls':[x.replace(str(src),'<SRC>').replace(str(build),'<BUILD>') for x in link if x!=FEATURE],'static_elf':static,'needed_libraries':libs,'runtime_executed':False}
    dest=out/mode;dest.mkdir(parents=True,exist_ok=False)
    shutil.copyfile(binary,dest/TARGET);os.chmod(dest/TARGET,0o755)
    (dest/'manifest.json').write_text(dump(proof)+'\n')
    (dest/'SHA256SUMS').write_text(''.join(file_sha(dest/n)+'  '+n+'\n' for n in ('manifest.json',TARGET)))
    if mode=='on':
        off=json.loads((out/'off/manifest.json').read_text())
        for k in ('source','stack','compiler_tools_sha256','compiler_version','configured_tus','compiler_controls','link_controls','static_elf','needed_libraries'):need(off[k]==proof[k],'exact paired '+k)
        changed={k for k in hashes if hashes[k]!=off['core_objects'][k]};need(changed=={'src/query/execution.cpp'},'expected only execution core object difference; HOLD on others')
        need(off['helper_object_sha256']!=proof['helper_object_sha256'] and off['binary_sha256']!=proof['binary_sha256'],'explicit feature helper and ELF differ')
        (out/'pair.json').write_text(dump({'source':s,'stack':stack,'off_manifest_sha256':file_sha(out/'off/manifest.json'),'on_manifest_sha256':file_sha(dest/'manifest.json'),'changed_core_objects':sorted(changed),'same_on_binary_for_direct_and_prepared':True,'runtime_executed':False})+'\n')
if __name__=='__main__':
    stack,mode=sys.argv[1:3];need(stack in ('default','max') and mode in ('off','on'),'scope')
    capture(Path(sys.argv[3]).resolve(strict=True),Path(sys.argv[4]).resolve(),stack,mode)
