"""Exact source, ABI and lexical receipt for scoped PRB correctness, no timing."""
from pathlib import Path
import hashlib,json,re,subprocess,shlex,sys,xml.etree.ElementTree as ET
import prb_focused_verify as prior
PARENT="fdefa6410e702723dd2981361973df0abb15e155"
TREE="5024a0e8c0bb653a9bc3e7b053eb06f6c8391e97"
PREVIOUS="c4393a85b43582dac71113ab41b06d9c020e6310"
PINS={'include/triplebit.hpp':'0f6aa65991766192635c8d8091bc13b9d5d554b2','src/query/execution.cpp':'68ef40b9c340bcc4347113195e9e69da7f1b13f7','tests/prepared_resident_bgp.cpp':'a270e288cb885365184600e7acf1e26d915e3057','tests/prb_focused_verify.py':'0336d089174d7178f714e465f3ca2b01b17f87e9','tests/prb_release_four_scope.py':'ed7dc5e48b4a3ac38a93c6353e8d1993c843f35b','.github/workflows/prb-release-four-read-only.yml':'9246076a670b235dcdd5e2ac617223064c2004ee'}
MODES={'off':set(),'on':prior.MODES['on'],'max-off':prior.STACK,'max-on':prior.MODES['max'],'san':prior.MODES['san']}
TEST='prb_matched_correctness'
PRIOR_HOLD={'prior_run':52821393967,'prior_actual_proof_sha256':'e63555693ca92e1a6573f703f4ccf3ab0c9115530c1de0a94d2de5620cf6fa84','old_failed':['engine','runtime_multibgp_reference'],'overall':'HOLD_PRIOR_RESOURCE_FAILURE','distinct_four_reader_run':52823435778,'four_reader_actual_proof_sha256':'acdb29df15047c3d475b53cb6b9d0a11244177ae1d9f0dc692321a09755ee377','four_reader_release_on_max':'actual pass under prior caps, scope only','no_old_tests_retry':True}
A=b'''    # Separate opt-in matched correctness; no production target or flags changed.
    option(TRIPLEBIT_BUILD_PRB_MATCHED_TESTS "Build PRB matched correctness tests" OFF)
    if(TRIPLEBIT_BUILD_PRB_MATCHED_TESTS)
        add_executable(triplebit_prb_matched_test tests/prb_matched.cpp)
        target_include_directories(triplebit_prb_matched_test PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
        target_link_libraries(triplebit_prb_matched_test PRIVATE triplebit_core)
        add_test(NAME prb_matched_correctness COMMAND triplebit_prb_matched_test)
        set_tests_properties(prb_matched_correctness PROPERTIES TIMEOUT 120)
    endif()
'''
def require(ok,msg):
    if not ok:raise RuntimeError(msg)
def g(*args):return subprocess.check_output(['git',*args])
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()
def source(out):
    require(g('show','-s','--format=%P','HEAD').decode().strip()==PARENT,'sole result parent')
    require(g('rev-parse','HEAD^^{tree}').decode().strip()==TREE,'exact base tree')
    require(g('show','-s','--format=%P','HEAD^').decode().strip()==PREVIOUS,'prior source ancestry')
    subprocess.run(['git','diff','--check','HEAD^','HEAD'],check=True)
    changed=set(g('diff','--name-only','--no-renames','HEAD^','HEAD').decode().splitlines())
    require(changed=={'CMakeLists.txt','.github/workflows/ci.yml','.github/workflows/prb-matched-correctness.yml','tests/prb_matched.cpp','tests/prb_matched_verify.py'},'exact five paths')
    for p,h in PINS.items():
        b=Path(p).read_bytes();require(blob(b)==h and b==g('show','HEAD^:'+p),'unchanged '+p)
    c=Path('CMakeLists.txt').read_bytes();require(c.count(A)==1 and c.replace(A,b'',1)==g('show','HEAD^:CMakeLists.txt'),'exact scoped CMake addition')
    old=b'branches-ignore: [validation/prb-prepared-resident-focused-20261231, validation/prb-release-four-read-only-20261231]'
    new=old[:-1]+b', validation/prb-matched-correctness-20261231]'
    base=g('show','HEAD^:.github/workflows/ci.yml')
    require(base.count(old)==1 and base.replace(old,new,1)==Path('.github/workflows/ci.yml').read_bytes(),'stock branch-ignore append')
    out.mkdir();(out/'prior-hold.json').write_text(json.dumps(PRIOR_HOLD,sort_keys=True)+'\n')
def abi(mode,driver,out):
    rows=json.loads((out/'compile_commands.json').read_text());expected=MODES[mode];san=mode=='san'
    require(len(rows)==63,'exact configured TU registry')
    found=set();core=set();scalar=set()
    for r in rows:
        argv=prior.args(r);file=str(Path(r['file']).relative_to(Path.cwd()))
        target=next((x for x in argv if 'CMakeFiles/' in x and x.endswith('.o')),None)
        require(target is not None and (file,target) not in found,'actual unique TU');found.add((file,target))
        require(argv[0]==driver if san else Path(argv[0]).resolve()==Path(driver).resolve(),'compiler')
        defs=[x for x in argv if x.startswith(('-DTRIPLEBIT_','-UTRIPLEBIT_'))]
        alt='CMakeFiles/triplebit_swar_decode_scalar_test.dir/' in target
        allowed=expected|({'-DTRIPLEBIT_FORCE_SCALAR_ID_DECODE=1'} if alt else set())
        require(len(defs)==len(allowed) and set(defs)==allowed,'uniform mode '+file)
        require(('-fsanitize=address,undefined' in argv)==san,'sanitizer flag')
        require('-fno-omit-frame-pointer' in argv if san else '-O3' in argv and '-DNDEBUG' in argv,'actual build mode')
        if alt:scalar.add(file)
        if 'CMakeFiles/triplebit_core.dir/' in target:core.add(file)
    require(core==set(prior.CORE) and scalar=={'src/storage/storage.cpp','tests/swar_decode.cpp'},'core21 and scalar2')
    require(sum(p=='tests/prb_matched.cpp' for p,t in found)==1 and not any(p=='tests/prepared_resident_bgp.cpp' for p,t in found),'one new helper only')
    (out/'abi.json').write_text(json.dumps({'mode':mode,'tu_count':len(rows),'core':sorted(core),'scalar':sorted(scalar),'macros':sorted(expected),'driver':driver},sort_keys=True)+'\n')
def term(x):return '<urn:'+x+'>'
def row(*values):return [term(v) for v in values]
def oracle():
    """Separate declarative expected rows, no execution/planner/fixture parsing."""
    o={}
    for n in (2,4,8,16,32):
        o[f'star{n}']=[row('s')]
        o[f'projection{n}']=[row(*(['s']*(96 if n==32 else n)))]
        o[f'missing{n}']=[];o[f'disjoint{n}']=[]
    o['star_select_all']=[row('s','o0','o1')]
    for n in (2,8,16):o[f'chain{n}']=[row('node0',f'node{n}')]
    o['balanced_duplicate']=[row('s0'),row('s0'),row('s1')]
    o['balanced_terms']=[row('s0','a','c'),row('s0','b','c'),row('s1','b','d')]
    o['skew_duplicate']=[row('s')]*32
    o['skew_terms']=[row('s',f'o{i}','only') for i in range(32)]
    for k in ('single','ordered','optional','unanalyzed','disk'):o[k]=[row('s0'),row('s0'),row('s1')]
    o['distinct']=[row('s0'),row('s1')];o['window']=[row('s1')]
    o['variable_predicate']=[row('s0')]*3+[row('s1')]*2
    o['repeated_predicate']=[row('s0')]*4+[row('s1')]
    o['constant_endpoint']=[row('s0')];o['same_endpoint']=[];o['ask']=[['true']]
    return o
CONTROLS=set('single distinct ordered window optional variable_predicate repeated_predicate constant_endpoint same_endpoint ask unanalyzed disk'.split())
def decode(raw):
    if raw=='-':return []
    return [[] if r=='~' else [bytes.fromhex(x).decode('utf8') for x in r.split(',')] for r in raw.split(';')]
def frames(raw,mode):
    expected=oracle();cases={};lines=raw.splitlines()
    require(lines.count('PRB_MATCHED_CORRECTNESS PASS')==1,'terminal native marker')
    enabled=mode in ('on','max-on','san')
    witness='PRB_OWNER exact reprepare/move/stale/noop/cancel/callback/cap/64 handles PASS' if enabled else 'PRB_OWNER FEATURE_OFF unavailable'
    require(lines.count(witness)==1,'owner/cap marker')
    for line in lines:
        if not line.startswith('PRB_MATCH '):continue
        parts=line.split(' ');require(len(parts)==6,'exact row frame')
        _,name,route,count,encoded,pre=parts
        require(name in expected and name not in cases,'exact unique scene')
        rows=decode(encoded);require(len(rows)==int(count) and sorted(rows)==sorted(expected[name]),'independent lexical oracle '+name)
        if name in ('ordered','window'):require(rows==expected[name],'ordered control')
        if name in CONTROLS:require(route=='-1' and pre=='UNSUPPORTED','unsupported control')
        else:
            require(route in {'0','4','5','6'},'natural resident route')
            require(decode(pre)==rows if enabled else pre=='OFF','native exact prepared order')
        cases[name]={'route':int(route),'rows':len(rows),'ordered_sha256':sha(json.dumps(rows,ensure_ascii=False,separators=(',',':')).encode()),'bag_sha256':sha(json.dumps(sorted(rows),ensure_ascii=False,separators=(',',':')).encode())}
    require(set(cases)==set(expected),'all exact scenes')
    return {'mode':mode,'scenes':cases,'owner_witness':witness,'prior_hold':PRIOR_HOLD,'timing':False,'full_suite':False}
def receipt(mode,out):
    require((out/'ctest-pipe-status.txt').read_bytes()==b'0\n0\n','actual native/tee exit')
    inv=json.loads((out/'ctest-inventory.json').read_text())['tests'];names=[t['name'] for t in inv]
    require(len(names)==75 and set(names)==prior.BASE_TESTS|{TEST},'exact 75-name registry')
    suite=ET.parse(out/'ctest.junit.xml').getroot();cases=suite.findall('.//testcase')
    require(suite.tag=='testsuite' and suite.attrib.get('tests')=='1' and suite.attrib.get('failures')=='0' and suite.attrib.get('skipped')=='0','exact JUnit aggregate success')
    require(len(cases)==1 and cases[0].attrib['name']==TEST and cases[0].attrib['status']=='run' and not any(cases[0].find(x) is not None for x in ('failure','error','skipped')),'only new native named test')
    # CTest can truncate JUnit system-out to its configured output size.
    # LastTest.log is the complete native receipt; JUnit independently proves
    # the exact test name/status and successful aggregate.
    log=(out/'last-test.log').read_text();prefix=f'{names.index(TEST)+1}/75 Testing: {TEST}\n{names.index(TEST)+1}/75 Test: {TEST}\n'
    require(log.count(prefix)==1 and len(re.findall(r'^\d+/\d+ Testing:',log,re.M))==1,'exact LastTest name')
    marker='Output:\n'+'-'*58+'\n';require(log.count(marker)==1,'LastTest native marker')
    section=log.split(marker,1)[1]
    end=re.compile(r'^<end of output>\nTest time =\s+\d+(?:\.\d+)? sec\n'+'-'*58+r'\nTest Passed\.\n"'+re.escape(TEST)+r'" end time:',re.M)
    boundaries=list(end.finditer(section))
    require(len(boundaries)==1 and section.count('Test Passed.\n')==1,'complete exact LastTest named pass frame')
    native=section[:boundaries[0].start()]
    limits=(out/'actual-process-limits.txt').read_text()
    require(bool(re.search(r'^Max address space +unlimited +unlimited +bytes',limits,re.M)) if mode=='san' else bool(re.search(r'^Max address space +268435456 +1073741824 +bytes',limits,re.M)),'AS policy')
    res=(out/'resource.txt').read_text();rss=re.findall(r'^\s*Maximum resident set size \(kbytes\): (\d+)\s*$',res,re.M)
    require(len(rss)==1 and int(rss[0])>0 and re.findall(r'^\s*Exit status: (\d+)\s*$',res,re.M)==['0'],'resource witness')
    proof=frames(native,mode);proof.update({'last_test_sha256':sha((out/'last-test.log').read_bytes()),'native_junit_sha256':sha((out/'ctest.junit.xml').read_bytes()),'max_single_process_rss_kib':int(rss[0]),'aggregate_rss':None})
    (out/'receipt.json').write_text(json.dumps(proof,sort_keys=True)+'\n')
def cross(root):
    p={m:json.loads((root/m/'receipt.json').read_text()) for m in MODES}
    for m,q in p.items():
        require(q['mode']==m and q['prior_hold']==PRIOR_HOLD and not q['timing'] and not q['full_suite'],'scope')
        require(q['scenes']==p['off']['scenes'],'cross-mode exact natural route, ordered and bag digests')
    print('five actual scoped receipts exact cross-mode natural route and output; overall prior HOLD')
if __name__=='__main__':
    if sys.argv[1]=='source':source(Path(sys.argv[2]))
    elif sys.argv[1]=='abi':abi(sys.argv[2],sys.argv[3],Path(sys.argv[4]))
    elif sys.argv[1]=='receipt':receipt(sys.argv[2],Path(sys.argv[3]))
    elif sys.argv[1]=='cross':cross(Path(sys.argv[2]))
