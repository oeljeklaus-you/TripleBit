"""Exact source/ABI/semantic receipt proof for isolated physical plan composition."""
import argparse, hashlib, json, os, re, shlex, subprocess
from pathlib import Path
import xml.etree.ElementTree as ET

EXPECTED=Path('tests/physical_plan_combined_expected.json')
SPM_EXPECTED=Path('tests/spm_expected.json')
SPM='TRIPLEBIT_EXPERIMENTAL_SINGLE_PEAK_MERGE'
A='TRIPLEBIT_EXPERIMENTAL_PHYSICAL_ORDERED_PAIR'
B='TRIPLEBIT_EXPERIMENTAL_PHYSICAL_BASIC_ROOT'
C='TRIPLEBIT_EXPERIMENTAL_AGGREGATE_PRODUCER'
HOOKS=('TRIPLEBIT_TEST_PHYSICAL_ORDERED_PAIR','TRIPLEBIT_TEST_PHYSICAL_BASIC_ROOT','TRIPLEBIT_AGGREGATE_PRODUCER_WORK_COUNTERS')
NAMES={'physical_ordered_pair_exact','physical_basic_root','aggregate_producer_exact','engine','checked_cursor_interior','exact_pair_replay','eager_factorized_star','single_peak_merge'}
BASE='c488ccf8c06819e51d739878225f368909c0ad56'
TREE='109d22dd74be764bb604a05f738b98ec49ecacb1'
BRANCH='validation/physical-plan-spm-full-linux-20261231'
def git(*a):return subprocess.check_output(['git',*a])
def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def source(e,spm):
 assert os.environ['GITHUB_REF']=='refs/heads/'+BRANCH and os.environ['GITHUB_RUN_ATTEMPT']=='1' and os.environ['RUNNER_OS']=='Linux'
 assert git('rev-parse','HEAD').decode().strip()==os.environ['GITHUB_SHA']
 assert git('show','-s','--format=%P','HEAD').decode().strip()==BASE
 assert git('rev-parse','HEAD^^{tree}').decode().strip()==TREE
 assert not git('status','--porcelain')
 changed=set(git('diff','--name-only','-z','HEAD^','HEAD').decode().split('\0')[:-1])
 assert changed==set(spm['product_pins'])|{'.github/workflows/ci.yml','.github/workflows/physical-plan-spm-full-linux.yml','.github/workflows/physical-plan-spm-old-off-linux.yml',str(EXPECTED),str(SPM_EXPECTED),'tests/physical_plan_spm_verify.py'}
 for n,h in spm['product_pins'].items():
  assert re.fullmatch('[0-9a-f]{40}',h) and blob(Path(n).read_bytes())==h and git('rev-parse','HEAD:'+n).decode().strip()==h
 original=git('show','HEAD^:.github/workflows/ci.yml')
 assert Path('.github/workflows/ci.yml').read_bytes()==original.replace(b'  push:\n',('  push:\n    branches-ignore: ['+BRANCH+']\n').encode(),1)
 # A and B feature removal is independent; recover the exact baseline body.
 s=Path('src/query/execution.cpp').read_bytes()
 s,n=re.subn(rb'^#ifdef TRIPLEBIT_EXPERIMENTAL_SINGLE_PEAK_MERGE\n(.*?)^#else\n(.*?)^#endif\n',lambda m:m[2],s,flags=re.M|re.S)
 assert n==7 and blob(s)==spm['old_union_execution']==e['product_pins']['src/query/execution.cpp']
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
 s,n=re.subn(r'option\(TRIPLEBIT_EXPERIMENTAL_SINGLE_PEAK_MERGE[^\n]*\nif\(TRIPLEBIT_EXPERIMENTAL_SINGLE_PEAK_MERGE\)\n    target_compile_definitions[^\n]*\nendif\(\)\n','',s);assert n==1
 s,n=re.subn(r'    add_executable\(triplebit_single_peak_merge_test[^\n]*\n    target_link_libraries[^\n]*\n    if\(TRIPLEBIT_EXPERIMENTAL_SINGLE_PEAK_MERGE\)\n        target_compile_definitions[^\n]*\n    endif\(\)\n    add_test[^\n]*\n    set_tests_properties[^\n]*\n','',s)
 assert n==1 and blob(s.encode())==spm['old_union_cmake']==e['product_pins']['CMakeLists.txt']
 tc=r'    add_executable\(triplebit_(?:physical_ordered_pair|physical_basic_root|aggregate_producer)_test[^\n]*\n    target_include_directories[^\n]*\n    target_link_libraries[^\n]*\n    add_test[^\n]*\n    set_tests_properties[^\n]*\n(?:\n(?=    add_executable\(triplebit_eager_factorized_star_test))?'
 s,n=re.subn(tc,'',s);assert n==3
 s,n=re.subn(r'option\(TRIPLEBIT_EXPERIMENTAL_PHYSICAL_ORDERED_PAIR[^\n]*\nif\(TRIPLEBIT_EXPERIMENTAL_PHYSICAL_ORDERED_PAIR\)\n    target_compile_definitions[^\n]*\nendif\(\)\n','',s)
 assert n==1 and s.encode()==git('show','HEAD^:CMakeLists.txt')
 print('SPM_SOURCE_INVERSE_PASS exact seven OFF blocks, old CMake, three prior inverse proofs')
def abi(bits,diag,san,enabled,compiler,out,max_stack=False):
 rows=json.loads((out/'compile_commands.json').read_text());assert len(rows)==66
 core=0;scalar_storage=scalar_test=0;tests={}
 for row in rows:
  args=row.get('arguments') or shlex.split(row['command'])
  assert Path(args[0]).resolve()==Path(compiler).resolve()
  if san:assert compiler=="/usr/bin/clang++" and args[0]==compiler
  output=args[args.index('-o')+1]
  is_core=output.startswith('CMakeFiles/triplebit_core.dir/');core+=is_core
  allowed=set()
  for name,active in ((A,bits[0]=='1' and is_core),(B,bits[1]=='1'),(C,bits[2]=='1')):
   if active:allowed.add('-D'+name+'=1')
  if enabled and (is_core or output.startswith('CMakeFiles/triplebit_single_peak_merge_test.dir/')):allowed.add('-D'+SPM+'=1')
  if max_stack:allowed.update('-D'+h+'=1' for h in ('TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY','TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA','TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION'))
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
  if name in ('physical_ordered_pair.cpp','physical_basic_root.cpp','aggregate_producer.cpp','single_peak_merge.cpp'):tests[name]=tests.get(name,0)+1
 assert core==21 and scalar_storage==scalar_test==1 and tests=={'physical_ordered_pair.cpp':1,'physical_basic_root.cpp':1,'aggregate_producer.cpp':1,'single_peak_merge.cpp':1}
 print('SPM_ABI_EXACT all66 TUs core21 scalar2 four focused TUs',bits,enabled,diag,san)
def receipt(e,spm,diag,enabled,out,full=False,san=False):
 inventory=[t['name'] for t in json.loads((out/'ctest-inventory.json').read_text())['tests']]
 assert len(inventory)==len(set(inventory))==78 and set(inventory)==set(e['full_registry'])|{'single_peak_merge'}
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
 d=found['single_peak_merge']
 assert d.count('SPM_NATIVE_CORRECTNESS_ONLY PASS feature='+str(int(enabled)))==1
 assert d.count('SPM_SCOPE window distinct ask order nested absent predicate worker callback cancel PASS')==1
 order=re.findall(r'^SPM_ORDER rows=(\d+) bag_hash=(\d+) sequence_hash=(\d+)$',d,re.M)
 assert len(order)==1
 ordered=dict(zip(('rows','bag_hash','sequence_hash'),map(int,order[0])))
 assert ordered==spm['order_control']

 sr={}
 for label,plan,actual,n,h,oracle,on,oh,analyzed,groups,streamed,peak in re.findall(r'^SPM_CASE (\S+) plan=(\d+) actual=(\d+) rows=(\d+) hash=(\d+) oracle=(\d+) oracle_rows=(\d+) oracle_hash=(\d+) analyzed=(\d+) streamed_groups=(\d+) streamed_rows=(\d+) peak_buffer=(\d+)$',d,re.M):
  assert label not in sr and label in spm['cases']
  v=spm['cases'][label];route=v['on' if enabled else 'off']
  assert int(plan)==int(actual)==route and int(n)==int(on)==v['rows'] and int(h)==int(oh)==v['hash'] and int(oracle)==4
  assert int(analyzed)==v['analyzed'] and 0<=int(peak)<=4096
  overflow=route==6 and (label.startswith(('orient','reverse')) or label in {'old-pin','stale','no-stats'})
  assert int(groups)==int(overflow) and int(streamed)==(2049 if overflow else 0)
  sr[label]={'plan':int(plan),'actual':int(actual),'rows':int(n),'hash':int(h),'oracle':int(oracle),'oracle_rows':int(on),'oracle_hash':int(oh),'analyzed':int(analyzed),'groups':int(groups),'streamed':int(streamed),'peak':int(peak)}
 assert set(sr)==set(spm['cases']) and len(sr)==19
 # Root/worker/aggregate semantics and old ordered route verified independently against
 # exact prior standalone receipts, not baselines derived after observing combination.
 assert 'Ordered final disk pair preserves exact raw rows, bounds, CRC scope and WAL fallback' in found['engine']
 if full or san:
  assert 'PASS frozen dictionary threshold, exact retained generations, novel fallback, blank, endpoint delta, block pair and durable roundtrip' in found['frozen_dictionary_generations']
  for name in ('swar_decode_default','swar_decode_scalar'):
   assert re.search(r'PASS (?:default-word|portable-scalar|forced-scalar) cases=106368 accepted=\d+ rejected=\d+ SO=2051 OS=2051',found[name])
 result={'mode':klass,'cap':cap,'names':sorted(names),'a':ar,'b':br,'c':cr,'spm_enabled':enabled,'spm':sr,'ordered':ordered,'no_timing':True}
 (out/'result.json').write_text(json.dumps(result,sort_keys=True)+'\n')
 print('SPM_FULL_EXACT',len(names),'names A22 B35 C13 independent canonical receipts + SPM19 exact receipts, actual cap',cap)
def main():
 p=argparse.ArgumentParser();p.add_argument('phase',choices=['source','abi','receipt']);p.add_argument('--bits',default='000');p.add_argument('--diag',type=int,choices=[0,1],default=0);p.add_argument('--san',type=int,choices=[0,1],default=0);p.add_argument('--spm',type=int,choices=[0,1],required=True);p.add_argument('--spm-expected-sha256',required=True);p.add_argument('--compiler');p.add_argument('--max-stack',action='store_true');p.add_argument('--full',action='store_true');p.add_argument('--out',type=Path,default=Path('evidence'));p.add_argument('--expected-sha256',required=True);a=p.parse_args()
 raw=EXPECTED.read_bytes();assert hashlib.sha256(raw).hexdigest()==a.expected_sha256
 assert re.fullmatch('[01]{3}',a.bits)
 assert a.bits=='111' and not a.diag
 if a.san:assert a.spm and a.max_stack and not a.full
 e=json.loads(raw)
 sraw=SPM_EXPECTED.read_bytes();assert hashlib.sha256(sraw).hexdigest()==a.spm_expected_sha256;spm=json.loads(sraw)
 if a.phase=='source':source(e,spm)
 elif a.phase=='abi':abi(a.bits,bool(a.diag),bool(a.san),bool(a.spm),a.compiler,a.out,a.max_stack)
 else:receipt(e,spm,bool(a.diag),bool(a.spm),a.out,a.full,bool(a.san))
if __name__=='__main__':main()
