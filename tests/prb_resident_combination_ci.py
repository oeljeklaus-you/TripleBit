"""Actual focused PRB resident-combination correctness evidence; no benchmark."""
from pathlib import Path
import hashlib,json,re,shlex,subprocess,sys,os,xml.etree.ElementTree as ET
import prb_focused_verify as prior
import prb_matched_verify as matched
import prb_resident_combination_verify as resident
PARENT='3352e7bf6012806270663257350960eee95ae34d'
TREE='4c0dff96a01dae119c081b5b3344bb6d28794464'
TEST='prb_resident_combination_correctness'
TARGET='triplebit_prb_resident_combination_test'
MODES=matched.MODES
CHANGED={'.github/workflows/ci.yml','.github/workflows/prb-resident-combination-correctness.yml','CMakeLists.txt','include/triplebit.hpp','src/storage/graph.hpp','src/storage/storage.cpp','tests/prb_resident_combination.cpp','tests/prb_resident_combination_verify.py','tests/prb_resident_combination_ci.py'}
PINS={'src/query/execution.cpp':'68ef40b9c340bcc4347113195e9e69da7f1b13f7','src/storage/snapshot.cpp':'fc8329302a1c93db32e651ebcd4153dcadd6b75b','src/storage/scan.cpp':'57f1d8f80a81c98c6dbd8db47a265d57da942c16'}
REVIEWED={
 'include/triplebit.hpp':'25031a396061c15ad19b7f66ace0607dfe90cd3b',
 'src/storage/graph.hpp':'39da06bdff6c13ba880b81d18180640d67d9c736',
 'src/storage/storage.cpp':'6d414290cb474d84ce6c06ff569458dc419b3788',
 'tests/prb_resident_combination_verify.py':'ddef24d6e457b007c53f13903cbefc72aaf9a426',
 'tests/prb_resident_combination.cpp':'e885cfb50d5e27242162d4f7174c6e493811565c',
}
CMAKE=b'''    # Validation-only distinct resident PRB/analyzed-builder correctness.
    option(TRIPLEBIT_BUILD_PRB_RESIDENT_COMBINATION_TESTS "Build PRB resident combination correctness tests" OFF)
    if(TRIPLEBIT_BUILD_PRB_RESIDENT_COMBINATION_TESTS)
        add_executable(triplebit_prb_resident_combination_test tests/prb_resident_combination.cpp)
        target_include_directories(triplebit_prb_resident_combination_test PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
        target_link_libraries(triplebit_prb_resident_combination_test PRIVATE triplebit_core)
        add_test(NAME prb_resident_combination_correctness COMMAND triplebit_prb_resident_combination_test)
        set_tests_properties(prb_resident_combination_correctness PROPERTIES TIMEOUT 120)
    endif()
'''
def need(x,m):
    if not x:raise RuntimeError(m)
def sha(b):return hashlib.sha256(b).hexdigest()
def git(*a):return subprocess.check_output(['git',*a])
def source(out):
    need(git('rev-parse','HEAD').decode().strip()==os.environ['GITHUB_SHA'],'exact workflow head')
    need(git('show','-s','--format=%P','HEAD').decode().strip()==PARENT and git('rev-parse','HEAD^^{tree}').decode().strip()==TREE,'sole parent and tree')
    need(not git('status','--porcelain'),'clean checkout')
    subprocess.run(['git','diff','--check','HEAD^','HEAD'],check=True)
    need(set(git('diff','--name-only','--no-renames','HEAD^','HEAD').decode().splitlines())==CHANGED,'exact nine paths')
    for p,h in PINS.items():
        b=Path(p).read_bytes();need(prior.blob(b)==h and b==git('show','HEAD^:'+p),'exact unchanged '+p)
    for p,h in REVIEWED.items():need(prior.blob(Path(p).read_bytes())==h,'exact reviewed '+p)
    plan=Path('tests/prb_matched_plan.json').read_bytes()
    need(sha(plan)=='758350c3e06bd7c551e3b9a954d87e40ace7e8c85bdb7b7db17c84448e53cd8a' and plan==git('show','HEAD^:tests/prb_matched_plan.json'),'old plan exact')
    c=Path('CMakeLists.txt').read_bytes();need(c.count(CMAKE)==1 and c.replace(CMAKE,b'',1)==git('show','HEAD^:CMakeLists.txt'),'sole scoped CMake addition')
    old=git('show','HEAD^:.github/workflows/ci.yml');k=b'validation/prb-matched-compile-20261231]'
    need(old.count(k)==1 and old.replace(k,k[:-1]+b', validation/prb-resident-combination-correctness-20261231]',1)==Path('.github/workflows/ci.yml').read_bytes(),'sole CI ignore addition')
    out.mkdir()
    (out/'source.json').write_text(json.dumps({'head':git('rev-parse','HEAD').decode().strip(),'parent':PARENT,'tree':git('rev-parse','HEAD^{tree}').decode().strip(),'base_tree':TREE,'paths':{p:sha(Path(p).read_bytes()) for p in sorted(CHANGED)},'prior_hold':matched.PRIOR_HOLD,'prior_artifact_correctness_sha256':'714b3494c495c7e4a46369820b50806c357f7df7df6bf4b4806dff67d065a15c','original_disk_performance_hold':True,'timing':False},sort_keys=True)+'\n')
def abi(mode,driver,out):
    rows=json.loads((out/'compile_commands.json').read_text());expected=MODES[mode];san=mode=='san'
    need(len(rows)==63,'exact 63 TU configured registry')
    found=set();core=set();scalar=set()
    for r in rows:
        argv=prior.args(r);name=str(Path(r['file']).relative_to(Path.cwd()))
        t=next((x for x in argv if 'CMakeFiles/' in x and x.endswith('.o')),None)
        need(t and (name,t) not in found,'unique configured TU');found.add((name,t))
        need(argv[0]==driver if san else Path(argv[0]).resolve()==Path(driver).resolve(),'actual compiler')
        defs=[x for x in argv if x.startswith(('-DTRIPLEBIT_','-UTRIPLEBIT_'))]
        alt='CMakeFiles/triplebit_swar_decode_scalar_test.dir/' in t
        allowed=expected|({'-DTRIPLEBIT_FORCE_SCALAR_ID_DECODE=1'} if alt else set())
        need(len(defs)==len(allowed) and set(defs)==allowed,'uniform macro '+name)
        std=[x for x in argv if x.startswith('-std=')]
        if name=='tests/post_publish_fsync_fault.cpp':
            need(t=='CMakeFiles/triplebit_post_publish_fsync_fault.dir/tests/post_publish_fsync_fault.cpp.o' and not std and argv.count('-fPIC')==1 and argv.count('-Dtriplebit_post_publish_fsync_fault_EXPORTS')==1,'exact standalone fault TU')
        else:need(std==['-std=c++20'],'exact standard '+name)
        need(('-fsanitize=address,undefined' in argv)==san,'exact sanitizer flags')
        need('-fno-omit-frame-pointer' in argv if san else '-O3' in argv and '-DNDEBUG' in argv,'actual build mode')
        if alt:scalar.add(name)
        if 'CMakeFiles/triplebit_core.dir/' in t:core.add(name)
    need(core==set(prior.CORE) and scalar=={'src/storage/storage.cpp','tests/swar_decode.cpp'},'core21 scalar2')
    need(sum(n=='tests/prb_resident_combination.cpp' for n,t in found)==1 and not any(n in {'tests/prb_matched.cpp','tests/prb_matched_bench.cpp','tests/prepared_resident_bgp.cpp'} for n,t in found),'only new scoped helper')
    (out/'abi.json').write_text(json.dumps({'mode':mode,'driver':driver,'tu_count':len(rows),'core':sorted(core),'scalar':sorted(scalar),'macros':sorted(expected)},sort_keys=True)+'\n')
def link(mode,driver,out):
    a=shlex.split((out/'links'/f'{TARGET}.txt').read_text())
    need(a[0]==driver and 'libtriplebit_core.a' in a and any(x=='CMakeFiles/'+TARGET+'.dir/tests/prb_resident_combination.cpp.o' for x in a),'exact helper linker and object')
    defs=[x for x in a if x.startswith(('-DTRIPLEBIT_','-UTRIPLEBIT_'))]
    need(len(defs)==len(MODES[mode]) and set(defs)==MODES[mode] and ('-fsanitize=address,undefined' in a)==(mode=='san'),'link macro/sanitizer')
    (out/'driver-link.json').write_text(json.dumps(a)+'\n')
def receipt(mode,out):
    need((out/'ctest-pipe-status.txt').read_bytes()==b'0\n0\n','actual native/tee exit')
    inv=json.loads((out/'ctest-inventory.json').read_text())['tests'];names=[t['name'] for t in inv]
    need(len(names)==75 and set(names)==prior.BASE_TESTS|{TEST},'exact 75-name registry')
    suite=ET.parse(out/'ctest.junit.xml').getroot();cases=suite.findall('.//testcase')
    need(suite.tag=='testsuite' and suite.attrib.get('tests')=='1' and suite.attrib.get('failures')=='0' and suite.attrib.get('skipped')=='0','exact JUnit aggregate')
    need(len(cases)==1 and cases[0].attrib['name']==TEST and cases[0].attrib['status']=='run' and not any(cases[0].find(x) is not None for x in ('failure','error','skipped')),'actual one named pass')
    log=(out/'last-test.log').read_text();prefix=f'{names.index(TEST)+1}/75 Testing: {TEST}\n{names.index(TEST)+1}/75 Test: {TEST}\n'
    need(log.count(prefix)==1 and len(re.findall(r'^\d+/\d+ Testing:',log,re.M))==1,'exact LastTest name')
    marker='Output:\n'+'-'*58+'\n';need(log.count(marker)==1,'native output marker')
    sec=log.split(marker,1)[1];end=re.compile(r'^<end of output>\nTest time =\s+\d+(?:\.\d+)? sec\n'+'-'*58+r'\nTest Passed\.\n"'+re.escape(TEST)+r'" end time:',re.M)
    hits=list(end.finditer(sec));need(len(hits)==1 and sec.count('Test Passed.\n')==1,'complete LastTest pass')
    proof=resident.frames(sec[:hits[0].start()],mode)
    lim=(out/'actual-process-limits.txt').read_text()
    need(bool(re.search(r'^Max address space +unlimited +unlimited +bytes',lim,re.M)) if mode=='san' else bool(re.search(r'^Max address space +268435456 +1073741824 +bytes',lim,re.M)),'actual AS cap')
    r=(out/'resource.txt').read_text();rss=re.findall(r'^\s*Maximum resident set size \(kbytes\): (\d+)\s*$',r,re.M)
    need(len(rss)==1 and int(rss[0])>0 and re.findall(r'^\s*Exit status: (\d+)\s*$',r,re.M)==['0'],'actual resource exit')
    proof.update({'last_test_sha256':sha((out/'last-test.log').read_bytes()),'junit_sha256':sha((out/'ctest.junit.xml').read_bytes()),'max_single_process_rss_kib':int(rss[0]),'aggregate_rss':None,'original_disk_performance_hold':True,'full_old_suite':False})
    (out/'receipt.json').write_text(json.dumps(proof,sort_keys=True)+'\n')
if __name__=='__main__':
    cmd=sys.argv[1]
    if cmd=='source':source(Path(sys.argv[2]))
    elif cmd=='abi':abi(sys.argv[2],sys.argv[3],Path(sys.argv[4]))
    elif cmd=='link':link(sys.argv[2],sys.argv[3],Path(sys.argv[4]))
    elif cmd=='receipt':receipt(sys.argv[2],Path(sys.argv[3]))
    else:raise RuntimeError('command')
