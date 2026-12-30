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
NAMES={'sepe_exact','physical_ordered_pair_exact','physical_basic_root','aggregate_producer_exact','engine','checked_cursor_interior','exact_pair_replay','eager_factorized_star'}
BASE='c488ccf8c06819e51d739878225f368909c0ad56'
TREE='109d22dd74be764bb604a05f738b98ec49ecacb1'
BRANCH='validation/sepe-physical-plan-full-linux-20261230'
def git(*a):return subprocess.check_output(['git',*a])
def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
PINNED_PRODUCT={'CMakeLists.txt': 'c49b5151e5b1b9007a2a65d6b8065d2178db40b8', 'src/query/aggregate_producer_test.hpp': 'c30acf33d95eaaf2ae54719081b4b8aeb1046c92', 'src/query/algebra.cpp': 'ff211b2f0a289254dc98c41dee3e9cae16811607', 'src/query/basic_root_test.hpp': 'e00a6feacf80ed23b3528b4e7068875f607cdd01', 'src/query/execution.cpp': '1cdadee72d6e7eca4698b7b931f85d022ce51b9a', 'src/query/sepe_test.hpp': 'db505e794880925c1482b5dddfaaaab2eccaac03', 'src/storage/ordered_probe_test.hpp': '78b0c38cf7880285c7399dedd9b90d36165b81de', 'tests/aggregate_producer.cpp': 'f25bc08934772c092a45e71c36ecdc3e6e9be5b1', 'tests/physical_basic_root.cpp': '05f3275d8c5cede74c948507c263c93908d701c0', 'tests/physical_ordered_pair.cpp': 'c69f6a2b5153e4612001d8d956d002c43a39390f', 'tests/sepe.cpp': '01935441bdbd703a63b1348487fbab3f56fe1663'}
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
 assert os.environ['GITHUB_REF']=='refs/heads/'+BRANCH and os.environ['GITHUB_RUN_ATTEMPT']=='1' and os.environ['RUNNER_OS']=='Linux'
 assert git('rev-parse','HEAD').decode().strip()==os.environ['GITHUB_SHA']
 assert git('show','-s','--format=%P','HEAD').decode().strip()==BASE
 assert git('rev-parse','HEAD^^{tree}').decode().strip()==TREE
 assert not git('status','--porcelain')
 changed=set(git('diff','--name-only','-z','HEAD^','HEAD').decode().split('\0')[:-1])
 assert changed==set(PINNED_PRODUCT)|{'.github/workflows/ci.yml','.github/workflows/sepe-physical-plan-full-linux.yml','.github/workflows/sepe-physical-plan-old-off-linux.yml','tests/sepe_expected.json',str(EXPECTED),'tests/physical_plan_combined_verify.py'}
 for n,h in PINNED_PRODUCT.items():
  assert re.fullmatch('[0-9a-f]{40}',h) and blob(Path(n).read_bytes())==h and git('rev-parse','HEAD:'+n).decode().strip()==h
 original=git('show','HEAD^:.github/workflows/ci.yml')
 assert Path('.github/workflows/ci.yml').read_bytes()==original.replace(b'  push:\n',('  push:\n    branches-ignore: ['+BRANCH+']\n').encode(),1)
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
 assert mode is None and ''.join(out).encode()==git('show','HEAD^:src/query/execution.cpp')
 s=Path('src/query/algebra.cpp').read_text()
 for old,new in reversed(e['aggregate_inverse']):
  assert s.count(new)==1;s=s.replace(new,old)
 assert s.encode()==git('show','HEAD^:src/query/algebra.cpp')
 s=Path('CMakeLists.txt').read_text()
 s,n=re.subn(r'^    add_executable\(triplebit_sepe_test[^\n]*\n    target_include_directories[^\n]*\n    target_link_libraries[^\n]*\n    add_test[^\n]*\n    set_tests_properties[^\n]*\n','',s,flags=re.M)
 assert n==1 and blob(s.encode())==e['product_pins']['CMakeLists.txt']
 tc=r'    add_executable\(triplebit_(?:physical_ordered_pair|physical_basic_root|aggregate_producer)_test[^\n]*\n    target_include_directories[^\n]*\n    target_link_libraries[^\n]*\n    add_test[^\n]*\n    set_tests_properties[^\n]*\n(?:\n(?=    add_executable\(triplebit_eager_factorized_star_test))?'
 s,n=re.subn(tc,'',s);assert n==3
 s,n=re.subn(r'option\(TRIPLEBIT_EXPERIMENTAL_PHYSICAL_ORDERED_PAIR[^\n]*\nif\(TRIPLEBIT_EXPERIMENTAL_PHYSICAL_ORDERED_PAIR\)\n    target_compile_definitions[^\n]*\nendif\(\)\n','',s)
 assert n==1 and s.encode()==git('show','HEAD^:CMakeLists.txt')
 print('SEPE_SOURCE_INVERSE_PASS exact reviewed union and c488 inverse')
def abi(bits,diag,san,compiler,out,sepe,max_stack=False):
 rows=json.loads((out/'compile_commands.json').read_text());assert len(rows)==66
 core=0;scalar_storage=scalar_test=0;tests={}
 for row in rows:
  args=row.get('arguments') or shlex.split(row['command'])
  assert Path(args[0]).resolve()==Path(compiler).resolve()
  if san:assert args[0]==compiler and Path(compiler).name=='clang++'
  output=args[args.index('-o')+1]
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
  if name in ('physical_ordered_pair.cpp','physical_basic_root.cpp','aggregate_producer.cpp','sepe.cpp'):tests[name]=tests.get(name,0)+1
 assert core==21 and scalar_storage==scalar_test==1 and tests=={'physical_ordered_pair.cpp':1,'physical_basic_root.cpp':1,'aggregate_producer.cpp':1,'sepe.cpp':1}
 print('SEPE_ABI_EXACT all66 TUs core21 scalar2 four focused TUs',bits,diag,san,sepe)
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
 assert len(inventory)==len(set(inventory))==78 and set(inventory)==set(e['full_registry'])|{'sepe_exact'}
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
 raw=Path('tests/sepe_expected.json').read_bytes()
 assert hashlib.sha256(raw).hexdigest()=='441177484ee3e705a0fe8c513387bd5a3e9f79e9f9591678c26ee858a5e125b1'
 expected_sepe=json.loads(raw)
 assert {'sepe_cases':observed,'sepe_plans':plans,'sepe_invalid':invalid}==expected_sepe
 result={'mode':klass,'cap':cap,'names':sorted(names),'a':ar,'b':br,'c':cr,'sepe_cases':observed,'sepe_plans':plans,'sepe_invalid':invalid,'sepe_work':work,'no_timing':True}
 (out/'result.json').write_text(json.dumps(result,sort_keys=True)+'\n')
 print('SEPE_FULL_EXACT',len(names),'names A22 B35 C13 and exact prior SEPE natural receipts, actual cap',cap)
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
