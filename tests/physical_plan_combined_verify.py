"""Exact source/ABI/semantic receipt proof for isolated physical plan composition."""
import argparse, hashlib, json, os, re, shlex, subprocess
from pathlib import Path
import xml.etree.ElementTree as ET

EXPECTED=Path('tests/physical_plan_combined_expected.json')
A='TRIPLEBIT_EXPERIMENTAL_PHYSICAL_ORDERED_PAIR'
B='TRIPLEBIT_EXPERIMENTAL_PHYSICAL_BASIC_ROOT'
C='TRIPLEBIT_EXPERIMENTAL_AGGREGATE_PRODUCER'
SEPE='TRIPLEBIT_EXPERIMENTAL_SEPE'
HOOKS=('TRIPLEBIT_TEST_SEPE','TRIPLEBIT_TEST_PHYSICAL_ORDERED_PAIR','TRIPLEBIT_TEST_PHYSICAL_BASIC_ROOT','TRIPLEBIT_AGGREGATE_PRODUCER_WORK_COUNTERS')
NAMES={'resident_analyzed_build','sepe_resident_exact','sepe_exact','physical_ordered_pair_exact','physical_basic_root','aggregate_producer_exact','engine','checked_cursor_interior','exact_pair_replay','eager_factorized_star'}
BASE='c488ccf8c06819e51d739878225f368909c0ad56'
TREE='109d22dd74be764bb604a05f738b98ec49ecacb1'
FOCUSED='07b06f2fbe04fdfd7df2a26c374b2cd1849ba990'
FOCUSED_TREE='5f74369c4fdc25555d1e97f463cf52fd5959bc3f'
BRANCH='validation/sepe-genuine-resident-full-linux-20261231'
def git(*a):return subprocess.check_output(['git',*a])
def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
PINNED_PRODUCT={'CMakeLists.txt': '14602d4ed29aafd3df0e6f27d4cfa7832b68316d', 'src/query/aggregate_producer_test.hpp': 'c30acf33d95eaaf2ae54719081b4b8aeb1046c92', 'src/query/algebra.cpp': 'ff211b2f0a289254dc98c41dee3e9cae16811607', 'src/query/basic_root_test.hpp': 'e00a6feacf80ed23b3528b4e7068875f607cdd01', 'src/query/execution.cpp': '1cdadee72d6e7eca4698b7b931f85d022ce51b9a', 'src/query/sepe_test.hpp': 'db505e794880925c1482b5dddfaaaab2eccaac03', 'src/storage/ordered_probe_test.hpp': '78b0c38cf7880285c7399dedd9b90d36165b81de', 'tests/aggregate_producer.cpp': 'f25bc08934772c092a45e71c36ecdc3e6e9be5b1', 'tests/physical_basic_root.cpp': '05f3275d8c5cede74c948507c263c93908d701c0', 'tests/physical_ordered_pair.cpp': 'c69f6a2b5153e4612001d8d956d002c43a39390f', 'tests/sepe.cpp': '01935441bdbd703a63b1348487fbab3f56fe1663', 'include/triplebit.hpp': 'd6925f7a933b59f1d1c151cc4be592230d3e2189', 'src/storage/graph.hpp': '6013f591ce38dcb05c125fa6dda8f1a7f2f9889e', 'src/storage/storage.cpp': '019a0633d603b86f5e585426315abc3849d6f017', 'tests/resident_analyzed_build.cpp': 'b59a7a558281983bfb880117215ee7d6e97b1f92', 'tests/sepe_resident.cpp': '2053b3e76c73b26d3483143058887ffc573db3c1', 'tests/sepe_resident_expected.json': 'f14c34d21910751b4d82a18d3279d5c9fc8818a5'}
def inverse_sepe(s):
 inc='''#include "sepe_test.hpp"

#ifdef TRIPLEBIT_TEST_SEPE
#define TB_SEPE_EVENT(...) detail::observe_sepe({__VA_ARGS__})
#else
#define TB_SEPE_EVENT(...) (void)0
#endif

'''
 assert s.count(inc)==1;s=s.replace(inc,'')
 # Strip only known dedicated outer blocks; all original unrelated preprocessor guards preserved.
 lines=s.splitlines(keepends=True);out=[];state=None
 for line in lines:
  if line in ('#ifdef TRIPLEBIT_TEST_SEPE\n','#ifdef TRIPLEBIT_EXPERIMENTAL_SEPE\n','#if defined(TRIPLEBIT_EXPERIMENTAL_SEPE) || defined(TRIPLEBIT_TEST_SEPE)\n'):
   assert state is None;state=False;continue
  if state is not None and line=='#else\n':state=not state;continue
  if state is not None and line=='#endif\n':state=None;continue
  if state is not False:out.append(line)
 assert state is None;s=''.join(out)
 s,n=re.subn(r'^ +TB_SEPE_EVENT\([^;]*\);\n','',s,flags=re.M);assert n==7,n
 for old,new in [
  ('''        if (graph.has_exact_degrees()) {
            return graph.estimate(object ? 0 : key, stats.predicate, object ? key : 0);
        }''','''        if (graph.has_exact_degrees())
            return graph.estimate(object ? 0 : key, stats.predicate, object ? key : 0);'''),
  ('''    if (!graph.has_statistics() || patterns.size() < 2 || patterns.size() > 32) {
        return {};
    }''','''    if (!graph.has_statistics() || patterns.size() < 2 || patterns.size() > 32) return {};'''),
  ('''            !graph.statistics(p[1].constant)) {
            return {};
        }''','''            !graph.statistics(p[1].constant)) return {};''')]:
  assert s.count(old)==1;s=s.replace(old,new)
 # Dedicated helper's closing guard adds one blank line; test seam adds one blank line.
 s=s.replace('}\n\n\nstd::optional<CostedPair> costed_pair','}\n\nstd::optional<CostedPair> costed_pair').replace('}  // namespace\n\n\nbool detail::execute_index_join','}  // namespace\n\nbool detail::execute_index_join')
 return s
def source(e):
 assert os.environ['GITHUB_EVENT_NAME']=='push'
 assert os.environ['GITHUB_REF']=='refs/heads/'+BRANCH and os.environ['GITHUB_RUN_ATTEMPT']=='1' and os.environ['RUNNER_OS']=='Linux'
 assert git('rev-parse','HEAD').decode().strip()==os.environ['GITHUB_SHA']
 assert git('show','-s','--format=%P','HEAD').decode().strip()==FOCUSED
 assert git('rev-parse','HEAD^^{tree}').decode().strip()==FOCUSED_TREE
 assert git('rev-parse','HEAD^^').decode().strip()==BASE
 assert git('rev-parse','HEAD^^^{tree}').decode().strip()==TREE
 assert not git('status','--porcelain')
 assert git('show','HEAD^:tests/physical_plan_combined_expected.json')==Path(EXPECTED).read_bytes()
 assert git('show','HEAD^:tests/sepe_resident_expected.json')==Path('tests/sepe_resident_expected.json').read_bytes()
 changed=set(git('diff','--name-only','-z','HEAD^','HEAD').decode().split('\0')[:-1])
 assert changed=={'.github/workflows/ci.yml','.github/workflows/sepe-genuine-resident-full-linux.yml','.github/workflows/sepe-genuine-resident-old-off.yml','tests/sepe_genuine_expected.json','tests/physical_plan_combined_verify.py'}
 for n,h in PINNED_PRODUCT.items():
  assert re.fullmatch('[0-9a-f]{40}',h) and blob(Path(n).read_bytes())==h and git('rev-parse','HEAD:'+n).decode().strip()==h
 original=git('show','HEAD^^:.github/workflows/ci.yml')
 assert Path('.github/workflows/ci.yml').read_bytes()==original.replace(b'  push:\n',('  push:\n    branches-ignore: ['+BRANCH+']\n').encode(),1)
 # Remove only new additive API declarations/definitions; stock build and collector must be byte-identical.
 for path,begin,end in (
     ('include/triplebit.hpp','    // Opt-in eager build with exact planner statistics','    static std::uint64_t build_snapshot'),
     ('src/storage/graph.hpp','    static Graph build_analyzed(','    std::uint64_t size()'),
     ('src/storage/storage.cpp','Graph Graph::build_analyzed(','Graph::TripleGroups Graph::read_triples')):
  raw=Path(path).read_text();assert raw.count(begin)==1
  a=raw.index(begin);z=raw.index(end,a);raw=raw[:a]+raw[z:]
  if path=='src/storage/storage.cpp':
   a=raw.index('Store Store::build_analyzed(');z=raw.index('std::uint64_t Store::size()',a);raw=raw[:a]+raw[z:]
  assert raw.encode()==git('show','HEAD^^:'+path)
 # A and B feature removal is independent; recover the exact baseline body.
 s=inverse_sepe(Path('src/query/execution.cpp').read_text()).encode()
 assert blob(s)==e['product_pins']['src/query/execution.cpp']
 pat=re.compile(rb'^#ifdef TRIPLEBIT_(?:EXPERIMENTAL_PHYSICAL_ORDERED_PAIR|TEST_PHYSICAL_ORDERED_PAIR)\n(.*?)(?:^#else\n(.*?))?^#endif\n',re.S|re.M)
 s=pat.sub(lambda m:m[2] or b'',s).decode()
 assert blob(s.encode())=='018d9d4e715043842805cbcfb352595edfa0b583'
 inc='''#include "basic_root_test.hpp"

#ifdef TRIPLEBIT_TEST_PHYSICAL_BASIC_ROOT
#define TB_BASIC_ROOT_EVENT(...) detail::observe_basic_root({__VA_ARGS__})
#else
#define TB_BASIC_ROOT_EVENT(...) (void)0
#endif
'''
 assert s.count(inc)==1;s=s.replace(inc,'')
 for pattern,original in [
  (r'\(TB_BASIC_ROOT_EVENT\(detail::BasicRootStage::CostedPair\), costed_pair\(storage, patterns\)\)','costed_pair(storage, patterns)'),
  (r'\(TB_BASIC_ROOT_EVENT\(detail::BasicRootStage::MergeKey\), merge_key\(patterns\)\)','merge_key(patterns)'),
  (r'\(TB_BASIC_ROOT_EVENT\(detail::BasicRootStage::ParallelSeedEstimate\), estimate\(storage, seed.values\)\)','estimate(storage, seed.values)')]:
  s,n=re.subn(pattern,original,s);assert n in (1,2)
 s,n=re.subn(r'^ +TB_BASIC_ROOT_EVENT\([^;]+\);\n','',s,flags=re.M);assert n==9
 lines=s.splitlines(keepends=True);out=[];mode=None
 for line in lines:
  if line=='#ifdef '+B+'\n':assert mode is None;mode=False;continue
  if mode is not None and line=='#else\n':mode=not mode;continue
  if mode is not None and line=='#endif\n':mode=None;continue
  if mode is not False:out.append(line)
 assert mode is None and ''.join(out).encode()==git('show','HEAD^^:src/query/execution.cpp')
 s=Path('src/query/algebra.cpp').read_text()
 for old,new in reversed(e['aggregate_inverse']):
  assert s.count(new)==1;s=s.replace(new,old)
 assert s.encode()==git('show','HEAD^^:src/query/algebra.cpp')
 s=Path('CMakeLists.txt').read_text()
 a=s.index('    add_executable(triplebit_resident_analyzed_build_test ');z=s.index('    add_executable(triplebit_frozen_dictionary_test ',a);s=s[:a]+s[z:]
 a=s.index('    add_executable(triplebit_sepe_resident_test ');z=s.index('    add_executable(triplebit_physical_basic_root_test ',a);s=s[:a]+s[z:]
 s,n=re.subn(r'^    add_executable\(triplebit_sepe_test[^\n]*\n    target_include_directories[^\n]*\n    target_link_libraries[^\n]*\n    add_test[^\n]*\n    set_tests_properties[^\n]*\n','',s,flags=re.M)
 assert n==1 and blob(s.encode())==e['product_pins']['CMakeLists.txt']
 tc=r'    add_executable\(triplebit_(?:physical_ordered_pair|physical_basic_root|aggregate_producer)_test[^\n]*\n    target_include_directories[^\n]*\n    target_link_libraries[^\n]*\n    add_test[^\n]*\n    set_tests_properties[^\n]*\n(?:\n(?=    add_executable\(triplebit_eager_factorized_star_test))?'
 s,n=re.subn(tc,'',s);assert n==3
 s,n=re.subn(r'option\(TRIPLEBIT_EXPERIMENTAL_PHYSICAL_ORDERED_PAIR[^\n]*\nif\(TRIPLEBIT_EXPERIMENTAL_PHYSICAL_ORDERED_PAIR\)\n    target_compile_definitions[^\n]*\nendif\(\)\n','',s)
 assert n==1 and s.encode()==git('show','HEAD^^:CMakeLists.txt')
 print('SEPE_SOURCE_INVERSE_PASS exact reviewed union and c488 inverse')
def abi(bits,diag,san,compiler,out,sepe,max_stack=False):
 rows=json.loads((out/'compile_commands.json').read_text());assert len(rows)==68
 core=0;scalar_storage=scalar_test=0;tests={};objects=set();source_targets={}
 for row in rows:
  args=row.get('arguments') or shlex.split(row['command'])
  assert Path(args[0]).resolve()==Path(compiler).resolve()
  if san:assert args[0]==compiler and Path(compiler).name=='clang++'
  output=args[args.index('-o')+1]
  assert output not in objects;objects.add(output)
  target=output.split('/')[1].removesuffix('.dir');source=row['file'];source_targets.setdefault(source,set()).add(target)
  is_core=output.startswith('CMakeFiles/triplebit_core.dir/');core+=is_core
  allowed=set()
  for name,active in ((A,bits[0]=='1' and is_core),(B,bits[1]=='1'),(C,bits[2]=='1')):
   if active:allowed.add('-D'+name+'=1')
  if max_stack:allowed.update('-D'+h+'=1' for h in ('TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY','TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA','TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION'))
  if sepe:allowed.add('-D'+SEPE+'=1')
  if diag:allowed.update('-D'+h+'=1' for h in HOOKS)
  if output.startswith('CMakeFiles/triplebit_swar_decode_scalar_test.dir/'):
   assert row['file'].endswith(('/src/storage/storage.cpp','/tests/swar_decode.cpp'))
   allowed.add('-DTRIPLEBIT_FORCE_SCALAR_ID_DECODE=1')
   scalar_storage+=row['file'].endswith('/src/storage/storage.cpp')
   scalar_test+=row['file'].endswith('/tests/swar_decode.cpp')
  actual=[x for x in args if x.startswith(('-DTRIPLEBIT_','-UTRIPLEBIT_'))]
  assert len(actual)==len(allowed) and set(actual)==allowed,(row['file'],actual,allowed)
  assert ('-fsanitize=address,undefined' in args)==san
  assert ('-fno-omit-frame-pointer' in args)==san
  name=Path(row['file']).name
  if name in ('physical_ordered_pair.cpp','physical_basic_root.cpp','aggregate_producer.cpp','sepe.cpp','sepe_resident.cpp','resident_analyzed_build.cpp'):tests[name]=tests.get(name,0)+1
 assert core==21 and scalar_storage==scalar_test==1 and tests=={'physical_ordered_pair.cpp':1,'physical_basic_root.cpp':1,'aggregate_producer.cpp':1,'sepe.cpp':1,'sepe_resident.cpp':1,'resident_analyzed_build.cpp':1}
 assert len(objects)==68 and len(source_targets)==65 and sorted(len(x) for x in source_targets.values()).count(2)==3 and all(1<=len(x)<=2 for x in source_targets.values())
 print('SEPE_ABI_EXACT all68 TUs core21 scalar2 six focused TUs',bits,diag,san,sepe)
def expected_sepe_pairs(name):
 n=16 if name in ('nested16','mixed-degrees16') else 32 if name=='ring32' else int(name.rsplit('-',1)[1])
 if name.startswith('dense-'):slots=[(0,i+1) for i in range(n)]
 elif name.startswith('disjoint-'):slots=[(2*i,2*i+1) for i in range(n)]
 elif name.startswith('reversed-'):slots=[(i%2,1-i%2) for i in range(n)]
 else:
  slots=[(i,i+1) for i in range(n)]
  if name=='ring32':slots[-1]=(31,0)
 dense={}
 slots=[tuple(dense.setdefault(x,len(dense)) for x in p) for p in slots]
 events=[]
 for i,(a,b) in enumerate(slots):
  for j in range(i+1,n):
   x,y=slots[j];ao=b in (x,y);so=a in (x,y)
   if ao==so:continue
   slot=b if ao else a
   events.append(','.join(map(str,(i,j,slot,int(ao),int(y==slot)))))
 return n,events
def receipt(e,diag,out,sepe,full=False,san=False):
 inventory=[t['name'] for t in json.loads((out/'ctest-inventory.json').read_text())['tests']]
 assert len(inventory)==len(set(inventory))==80 and set(inventory)==set(e['full_registry'])|{'sepe_exact','resident_analyzed_build','sepe_resident_exact'}
 cases=list(ET.parse(out/'ctest.junit.xml').getroot().iter('testcase'))
 names=set(inventory) if full else NAMES|({'frozen_dictionary_generations','memory_session_generations','memory_generation_owner','swar_decode_default','swar_decode_scalar'} if san else set())
 assert len(cases)==len(names) and {c.attrib['name'] for c in cases}==names
 assert all(c.attrib.get('status')=='run' and not list(c.iter('failure')) and not list(c.iter('error')) and not list(c.iter('skipped')) for c in cases)
 log=(out/'last-test.log').read_text()
 header=re.compile(r'^(\d+)/(\d+) Testing: ([A-Za-z0-9_]+)\n\1/\2 Test: \3\n',re.M)
 headers=list(header.finditer(log));assert len(headers)==len(names)
 found={}
 for i,h in enumerate(headers):
  index,total,name=h.groups()
  assert name in names and name not in found and int(index)==inventory.index(name)+1 and int(total)==len(inventory) and int(index)>0 and (i==0 or int(index)>int(headers[i-1][1]))
  section=log[h.end():headers[i+1].start() if i+1<len(headers) else len(log)]
  start='Output:\n'+'-'*58+'\n';assert section.count(start)==1
  body=section.split(start,1)[1]
  end=re.compile(r'^<end of output>\nTest time =\s+\d+(?:\.\d+)? sec\n'+'-'*58+r'\nTest Passed\.\n"'+re.escape(name)+r'" end time:',re.M)
  matches=list(end.finditer(body));assert len(matches)==1
  found[name]=body[:matches[0].start()]
 assert set(found)==names
 klass='diag' if diag else 'nohook'
 a=found['physical_ordered_pair_exact']
 assert a.count('PHYS_PAIR_EXACT_DONE 22')==1
 ar={}
 for name,n,h,s,p0,p1 in re.findall(r"PHYS_PAIR (\S+) rows (\d+) hash (\d+)((?: \d+){9}) probe((?: \d+){6}) probe((?: \d+){6})",a):
  assert name not in ar;ar[name]={'rows':int(n),'hash':int(h),'stages':list(map(int,s.split())),'probe':[list(map(int,p0.split())),list(map(int,p1.split()))]}
 assert ar==e['a_'+klass] and len(ar)==22 and sum(x['rows'] for x in ar.values())==38914
 b=found['physical_basic_root']
 assert b.count('V1B_NATIVE_CORRECTNESS_ONLY PASS')==1 and re.findall(r'V1B_ASK ([01])',b)==['1','0']
 caps=re.findall(r'V1B_CAPACITY cap=(\d+)',b);assert len(caps)==1
 cap=int(caps[0]);assert 4<=cap<=64,'HOLD: genuine full+partial contention unavailable'
 br={}
 for name,r in re.findall(r'V1B_CASE (\S+) ([^\n\r]+)',b):
  assert name not in br;br[name]=r
 assert br==e['b_'+klass] and len(br)==35 and sum(int(re.search(r'rows=(\d+)',v)[1]) for v in br.values())==31764
 c=found['aggregate_producer_exact']
 assert c.count('aggregate producer exact qualification passed (no latency assertion)')==1
 cr=re.findall(r'producer (\d+ intended [^\n\r]+)',c)
 assert cr==e['c_'+klass] and len(cr)==13
 se=found['sepe_exact']
 assert se.count('SEPE_EXACT_PASS')==1 and se.count('SEPE_MASK_BOUNDARIES_PASS')==int(diag)
 labels={f'chain-{n}' for n in (15,16,17,24,31,32,33)}|{f'{p}-{n}' for p in ('dense','disjoint','reversed') for n in (16,32)}|{'ring32','nested16','mixed-degrees16'}
 observed={};work={}
 for name,record in re.findall(r'^SEPE_CASE (\S+) ([^\n\r]+)',se,re.M):
  assert name in labels and name not in observed and re.match(r'rows=1 actual=\d+ workers=1(?: |$)',record)
  semantic,_,trace=record.partition(' inspect=')
  assert bool(trace)==(diag and name!='chain-33')
  assert re.fullmatch(r'rows=1 actual=\d+ workers=1',semantic)
  if trace:
   counts=re.match(r'(\d+) accept=(\d+) degree=(\d+) admission=([01])',trace)
   assert counts
   inspected,accepted,degrees,admitted=map(int,counts.groups())
   mask=re.findall(r' mask\[([0-9,]+)\]',trace)
   degree_events=re.findall(r' degree\[([0-9,]+)\]',trace)
   best=re.findall(r' best\[([0-9,]+)\]',trace)
   assert len(degree_events)==degrees and len(best)==1
   # plain event tokens are precisely the accepted pair records (exclude labeled mask/degree/best)
   pair_events=re.findall(r' \[([0-9,]+)\]',trace)
   assert len(pair_events)==accepted and all(len(x.split(','))==5 for x in pair_events)
   n,expected_pairs=expected_sepe_pairs(name)
   assert pair_events==expected_pairs
   assert degrees>=2 if name=='mixed-degrees16' else degrees==0
   if name!='mixed-degrees16':
    if expected_pairs:
     i,j,slot,*_=map(int,expected_pairs[0].split(','));assert best==[f'1,{i},{j},{slot}']
    else:assert best==['0,0,0,0']
   assert re.fullmatch(r'\d+ accept=\d+ degree=\d+ admission=[01](?: mask\[[0-9,]+\])?(?: \[[0-9,]+\])*(?: degree\[[0-9,]+\])*(?: best\[[0-9,]+\])',trace)
   all_pairs=n*(n-1)//2
   expected_admit=int(sepe and n>=16 and accepted<=all_pairs//4)
   assert admitted==expected_admit and inspected==(accepted if admitted else all_pairs)
   assert len(mask)==int(sepe and n>=16)
   if mask:
    mn,mask_rows,threshold,partial,writes=map(int,mask[0].split(','))
    assert mn==n and threshold==all_pairs//4 and writes==2*n and 1<=mask_rows<n
    if admitted:assert mask_rows==n-1 and partial==accepted
    else:assert partial>threshold
   semantic += ' accepted='+str(accepted)+' degree='+str(degrees)+' pair_events='+repr(pair_events)+' degree_events='+repr(degree_events)+' best='+repr(best)
   work[name]={'inspected':inspected,'accepted':accepted,'degrees':degrees,'admitted':admitted,'mask':mask}
  observed[name]=semantic
 assert set(observed)==labels
 plans={}
 for name,record in re.findall(r'^SEPE_PLAN (\S+) ([^\n\r]+)',se,re.M):
  assert name in labels and name not in plans and re.fullmatch(r'strategy=\d+ workers=\d+ first=(?:-|\d+) pair=(?:-|\d+,\d+,[0-9eE+.-]+)',record)
  plans[name]=record
 assert set(plans)==labels-{'nested16'}
 invalid={}
 for name,record in re.findall(r'^SEPE_INVALID (\S+) ([^\n\r]+)',se,re.M):
  assert name not in invalid and re.fullmatch(r'rows=1 actual=\d+',record)
  invalid[name]=record
 assert set(invalid)=={f'invalid-{i}' for i in range(4)}
 # Root/worker/aggregate semantics and old ordered route verified independently against
 # exact prior standalone receipts, not baselines derived after observing combination.
 assert 'Ordered final disk pair preserves exact raw rows, bounds, CRC scope and WAL fallback' in found['engine']
 if full or san:
  assert 'PASS frozen dictionary threshold, exact retained generations, novel fallback, blank, endpoint delta, block pair and durable roundtrip' in found['frozen_dictionary_generations']
  for name in ('swar_decode_default','swar_decode_scalar'):
   assert re.search(r'PASS (?:default-word|portable-scalar|forced-scalar) cases=106368 accepted=\d+ rejected=\d+ SO=2051 OS=2051',found[name])
 raw=Path('tests/sepe_genuine_expected.json').read_bytes()
 assert hashlib.sha256(raw).hexdigest()=='a28e155e1306abfa405b9e7892a649a1456d59b02845f59bfaa361412dbe9cc9'
 expected_sepe=json.loads(raw)['prior']
 assert {'sepe_cases':observed,'sepe_plans':plans,'sepe_invalid':invalid}==expected_sepe
 assert found['resident_analyzed_build'].strip().splitlines()==[
  'RESIDENT_ANALYZED empty PASS','RESIDENT_ANALYZED cross-block/cap/cancellation PASS','RESIDENT_ANALYZED mode-tie/orientations/old-pin/update PASS','RESIDENT_ANALYZED_BUILD PASS']
 resident=check_resident(found['sepe_resident_exact'],diag,sepe)
 assert not diag and resident==json.loads(raw)['resident']
 result={'mode':klass,'cap':cap,'names':sorted(names),'a':ar,'b':br,'c':cr,'sepe_cases':observed,'sepe_plans':plans,'sepe_invalid':invalid,'sepe_work':work,'resident':resident,'no_timing':True}
 (out/'result.json').write_text(json.dumps(result,sort_keys=True)+'\n')
 print('SEPE_FULL_EXACT',len(names),'names A22 B35 C13 and exact prior SEPE natural receipts, actual cap',cap)
def check_resident(raw,diag,sepe):
 want=json.loads(Path('tests/sepe_resident_expected.json').read_text())
 assert len(want)==13 and raw.count('SEPE_RESIDENT_NATIVE_CORRECTNESS_ONLY PASS 13')==1
 cases={};bags={};traces={}
 for n,triples,rows,width,analyzed,actual,plan in re.findall(r'^SEPE_RESIDENT_CASE (\S+) triples=(\d+) rows=(\d+) width=(\d+) analyzed=([01]) actual=(\d+) plan=([^\n\r]+)$',raw,re.M):
  assert n in want and n not in cases
  w=want[n];assert [int(triples),int(rows),int(width),int(analyzed)]==[w['triples'],w['rows'],w['projection_width'],int(w['analyzed'])]
  fields=plan.split('|')[0].split(';');assert len(fields)==1+w['n']
  head=fields[0].split(',');assert len(head)==4 and head[0]==actual and head[1]=='1' and re.fullmatch(r'-|\d+',head[2])
  assert (head[3]!='-')==bool(w['pairs'])
  if w['pairs'] and w['shape'] not in ('negative','skew'):
   a,b,*_=w['pairs'][0];assert head[3]==f'{a}:{b}:1'
  for x,stats in zip(fields[1:],w['stats']):
   q=x.split(',');assert len(q)==5 and q[0]==str(stats[0]) and q[1].isdigit() and q[2].isdigit()
   assert q[3:]==([f'{stats[1]}:{stats[2]}',f'{stats[3]}:{stats[4]}'] if w['analyzed'] else ['-','-'])
  cases[n]={'plan':plan,'actual':int(actual)}
 for n,body in re.findall(r'^SEPE_RESIDENT_BAG (\S+)([^\n\r]*)$',raw,re.M):
  assert n in want and n not in bags
  expected=''.join(' ROW '+' '.join(r) for r in want[n]['expected_rows']);assert body==expected
  bags[n]=body
 for n,ins,acc,degree,sparse,body in re.findall(r'^SEPE_RESIDENT_TRACE (\S+) (\d+),(\d+),(\d+),([01])([^\n\r]*)$',raw,re.M):
  assert diag and n in want and n not in traces
  w=want[n];admit=bool(sepe and w['admitted'])
  assert int(sparse)==admit and int(ins)==(w['on_candidate_checks'] if sepe else w['full_pair_checks']) and int(acc)==len(w['pairs'])
  events=re.findall(r' A([0-9,]+)',body);assert events==[','.join(map(str,p)) for p in w['pairs']]
  degrees=re.findall(r' D([0-9,]+)',body);best=re.findall(r' B([0-9,]+)',body)
  assert len(degrees)==int(degree) and all(len(x.split(','))==3 for x in degrees)
  assert (len(degrees)>=2) if w['shape'] in ('skew','negative') else not degrees
  valid=w['analyzed'] and w['n']<=32
  assert len(best)==int(valid) and all(len(x.split(','))==4 for x in best)
  assert re.fullmatch(r'(?: [ADB][0-9,]+)*',body)
  traces[n]={'inspect':int(ins),'accepted':events,'degrees':degrees,'best':best,'admission':admit}
 assert set(cases)==set(bags)==set(want) and set(traces)==(set(want) if diag else set())
 return {'cases':cases,'bags':bags,'trace':traces}
def main():
 p=argparse.ArgumentParser();p.add_argument('phase',choices=['source','abi','receipt']);p.add_argument('--bits',default='000');p.add_argument('--diag',type=int,choices=[0,1],default=0);p.add_argument('--san',type=int,choices=[0,1],default=0);p.add_argument('--compiler');p.add_argument('--max-stack',action='store_true');p.add_argument('--full',action='store_true');p.add_argument('--sepe',type=int,choices=[0,1],required=True);p.add_argument('--out',type=Path,default=Path('evidence'));p.add_argument('--expected-sha256',required=True);a=p.parse_args()
 raw=EXPECTED.read_bytes();assert hashlib.sha256(raw).hexdigest()==a.expected_sha256
 assert re.fullmatch('[01]{3}',a.bits)
 assert a.bits=='111' and not a.diag
 if a.san:assert a.sepe and a.max_stack and not a.full
 e=json.loads(raw)
 if a.phase=='source':source(e)
 elif a.phase=='abi':abi(a.bits,bool(a.diag),bool(a.san),a.compiler,a.out,bool(a.sepe),a.max_stack)
 else:receipt(e,bool(a.diag),a.out,bool(a.sepe),a.full,bool(a.san))
if __name__=='__main__':main()
