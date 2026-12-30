"""Exact source, ABI and ordinary correctness receipt proof for resident analyzed build."""
import argparse, hashlib, json, os, re, shlex, subprocess
from pathlib import Path
import xml.etree.ElementTree as ET

EXPECTED=Path('tests/physical_plan_combined_expected.json')
A='TRIPLEBIT_EXPERIMENTAL_PHYSICAL_ORDERED_PAIR'
B='TRIPLEBIT_EXPERIMENTAL_PHYSICAL_BASIC_ROOT'
C='TRIPLEBIT_EXPERIMENTAL_AGGREGATE_PRODUCER'
HOOKS=('TRIPLEBIT_TEST_PHYSICAL_ORDERED_PAIR','TRIPLEBIT_TEST_PHYSICAL_BASIC_ROOT','TRIPLEBIT_AGGREGATE_PRODUCER_WORK_COUNTERS')
NAMES={'physical_ordered_pair_exact','physical_basic_root','aggregate_producer_exact','resident_analyzed_build'}
SAN_NAMES=NAMES|{'engine','frozen_dictionary_generations','memory_session_generations','memory_generation_owner'}
BASE='31f0396dec210999e364791f17ea14d15220bd72'
TREE='5c3357f51e8e04a24d7afc6478ea899c6f3d2315'
BRANCH='validation/resident-analyzed-budgeted-focused-20261231'
PARENT_PRODUCT={"include/triplebit.hpp":"d6925f7a933b59f1d1c151cc4be592230d3e2189","src/storage/graph.hpp":"6013f591ce38dcb05c125fa6dda8f1a7f2f9889e","src/storage/storage.cpp":"019a0633d603b86f5e585426315abc3849d6f017","tests/resident_analyzed_build.cpp":"b59a7a558281983bfb880117215ee7d6e97b1f92"}
NEW_PRODUCT={"include/triplebit.hpp":"e4b41cc442c6c1fcf1a9fe2d36f087c22d4bf212","src/storage/graph.hpp":"39da06bdff6c13ba880b81d18180640d67d9c736","src/storage/storage.cpp":"6d414290cb474d84ce6c06ff569458dc419b3788","tests/resident_analyzed_build.cpp":"443ce4f40d56ccfbc901ef98600d619715623e92"}

def git(*a):return subprocess.check_output(['git',*a])
def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def source(e):
 assert os.environ['GITHUB_REF']=='refs/heads/'+BRANCH and os.environ['GITHUB_RUN_ATTEMPT']=='1' and os.environ['RUNNER_OS']=='Linux' and os.environ['GITHUB_EVENT_NAME']=='push'
 assert git('rev-parse','HEAD').decode().strip()==os.environ['GITHUB_SHA']
 assert git('show','-s','--format=%P','HEAD').decode().strip()==BASE
 assert git('rev-parse','HEAD^^{tree}').decode().strip()==TREE
 assert not git('status','--porcelain')
 changed=set(git('diff','--name-only','-z','HEAD^','HEAD').decode().split('\0')[:-1])
 assert changed==set(NEW_PRODUCT)|{'.github/workflows/ci.yml','.github/workflows/resident-analyzed-budgeted-focused.yml','tests/resident_analyzed_budgeted_verify.py'}
 for n,h in NEW_PRODUCT.items():
  assert blob(Path(n).read_bytes())==h and git('rev-parse','HEAD:'+n).decode().strip()==h
  assert blob(git('show','HEAD^:'+n))==PARENT_PRODUCT[n]
 for n in ('src/query/algebra.cpp','src/query/execution.cpp','src/storage/snapshot.cpp','CMakeLists.txt',str(EXPECTED),'tests/resident_analyzed_build_verify.py'):
  assert blob(Path(n).read_bytes())==blob(git('show','HEAD^:'+n))
 original=git('show','HEAD^:.github/workflows/ci.yml')
 assert Path('.github/workflows/ci.yml').read_bytes()==original.replace(b'branches-ignore: [validation/resident-analyzed-build-full-linux-20261231]',('branches-ignore: [validation/resident-analyzed-build-full-linux-20261231, '+BRANCH+']').encode(),1)
 for n in ('include/triplebit.hpp','src/storage/graph.hpp','src/storage/storage.cpp'):
  assert inverse(n,Path(n).read_text()).encode()==git('show','HEAD^:'+n)
 print('RESIDENT_BUDGETED_SOURCE_PASS exact parent, ordinary/default inverse and shared collector inverse')
def inverse(n,raw):
 q={'include/triplebit.hpp':('    // Explicit opt-in budgeted exact resident statistics','    static std::uint64_t build_snapshot'),'src/storage/graph.hpp':('    static Graph build_analyzed_budgeted(','    std::uint64_t size()'),'src/storage/storage.cpp':('Graph Graph::build_analyzed_budgeted(','Graph::TripleGroups Graph::read_triples')}[n]
 assert raw.count(q[0])==1
 a=raw.index(q[0]);z=raw.index(q[1],a);raw=raw[:a]+raw[z:]
 if n=='src/storage/graph.hpp':
  marker='    static EndpointStats summarize_statistics(const Direction& direction, std::stop_token stop);\n\n'
  assert raw.count(marker)==1;raw=raw.replace(marker,'')
 if n=='src/storage/storage.cpp':
  a=raw.index('Store Store::build_analyzed_budgeted(');z=raw.index('std::uint64_t Store::size()',a);raw=raw[:a]+raw[z:]
  a=raw.index('Graph::EndpointStats Graph::summarize_statistics(');z=raw.index('std::vector<Graph::PredicateStats> Graph::collect_statistics(',a)
  helper=raw[a:z];raw=raw[:a]+raw[z:]
  lines=helper.splitlines();assert lines[0]=='Graph::EndpointStats Graph::summarize_statistics(const Direction& direction, std::stop_token stop) {' and lines[-2]=='}'
  body=''.join('    '+line.replace('if (stop.stop_requested()) throw std::runtime_error("query cancelled");','check();')+'\n' for line in lines[1:-2])
  lam='    const auto summarize = [&](const Direction& direction) {\n'+body+'    };\n'
  a=raw.index('    std::vector<PredicateStats> result;',raw.index('std::vector<Graph::PredicateStats> Graph::collect_statistics('));raw=raw[:a]+lam+raw[a:]
  assert raw.count('summarize_statistics(bucket.so, stop), summarize_statistics(bucket.os, stop)')==1
  raw=raw.replace('summarize_statistics(bucket.so, stop), summarize_statistics(bucket.os, stop)','summarize(bucket.so), summarize(bucket.os)')
 return raw
def abi(bits,diag,san,compiler,out,max_stack=False):
 compiler_info=(out/'CMakeCXXCompiler.cmake').read_text()
 def property(key):
  values=re.findall(r'^set\('+key+r' "([^"]+)"\)$',compiler_info,re.M);assert len(values)==1
  return values[0]
 driver=property('CMAKE_CXX_COMPILER');identity=property('CMAKE_CXX_COMPILER_ID');version=property('CMAKE_CXX_COMPILER_VERSION')
 assert Path(driver).resolve()==Path(compiler).resolve() and version
 assert identity==('Clang' if san else 'GNU')
 if san:assert Path(compiler).name=='clang++' and driver==compiler
 print('RESIDENT_ANALYZED_COMPILER_EXACT',identity,version)
 rows=json.loads((out/'compile_commands.json').read_text());assert len(rows)==66
 outputs=set();source_targets={}
 core=0;scalar_storage=scalar_test=0;tests={}
 for row in rows:
  args=row.get('arguments') or shlex.split(row['command'])
  assert Path(args[0]).resolve()==Path(compiler).resolve()
  if san:assert args[0]==compiler
  assert args.count('-o')==args.count('-c')==1
  directory=Path(row['directory']).resolve(strict=True)
  source=(directory/Path(row['file'])).resolve(strict=True)
  assert (directory/Path(args[args.index('-c')+1])).resolve(strict=True)==source
  rel=source.relative_to(Path.cwd().resolve()).as_posix()
  output=(directory/Path(args[args.index('-o')+1])).resolve().relative_to(directory).as_posix()
  match=re.fullmatch(r'CMakeFiles/([^/]+)\.dir/'+re.escape(rel)+r'\.o',output);assert match
  assert output not in outputs;outputs.add(output)
  if row.get('output') is not None:assert (directory/Path(row['output'])).resolve()==directory/output
  source_targets.setdefault(rel,set()).add(match[1])
  is_core=output.startswith('CMakeFiles/triplebit_core.dir/');core+=is_core
  allowed=set()
  for name,active in ((A,bits[0]=='1' and is_core),(B,bits[1]=='1'),(C,bits[2]=='1')):
   if active:allowed.add('-D'+name+'=1')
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
  if name in ('physical_ordered_pair.cpp','physical_basic_root.cpp','aggregate_producer.cpp','resident_analyzed_build.cpp'):tests[name]=tests.get(name,0)+1
 assert core==21 and scalar_storage==scalar_test==1 and tests=={'physical_ordered_pair.cpp':1,'physical_basic_root.cpp':1,'aggregate_producer.cpp':1,'resident_analyzed_build.cpp':1}
 duplicates={p:t for p,t in source_targets.items() if len(t)>1}
 assert len(outputs)==66 and len(source_targets)==63 and duplicates=={
  'src/storage/storage.cpp':{'triplebit_core','triplebit_swar_decode_scalar_test'},
  'tests/swar_decode.cpp':{'triplebit_swar_decode_test','triplebit_swar_decode_scalar_test'},
  'experiments/memory/memory_adjacency.cpp':{'memory_worker','memory_probe'}}
 print('RESIDENT_ANALYZED_ABI_EXACT 66 unique objects 63 sources core21 scalar2 four focused TUs',bits,diag,san)
def receipt(e,diag,out,full=False,san=False):
 inventory=[t['name'] for t in json.loads((out/'ctest-inventory.json').read_text())['tests']]
 assert len(inventory)==len(set(inventory))==78 and set(inventory)==set(e['full_registry'])|{'resident_analyzed_build'}
 cases=list(ET.parse(out/'ctest.junit.xml').getroot().iter('testcase'))
 assert not full
 names=SAN_NAMES if san else NAMES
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
 # Root/worker/aggregate semantics and old ordered route verified independently against
 # exact prior standalone receipts, not baselines derived after observing combination.
 assert found['resident_analyzed_build'].strip().splitlines()==[
  'RESIDENT_ANALYZED empty PASS',
  'RESIDENT_ANALYZED cross-block/cap/cancellation PASS',
  'RESIDENT_ANALYZED mode-tie/orientations/old-pin/update PASS',
  'RESIDENT_ANALYZED_BUDGETED PASS',
  'RESIDENT_ANALYZED_BUILD PASS']
 if san:
  assert 'Ordered final disk pair preserves exact raw rows, bounds, CRC scope and WAL fallback' in found['engine']
  assert 'PASS frozen dictionary threshold, exact retained generations, novel fallback, blank, endpoint delta, block pair and durable roundtrip' in found['frozen_dictionary_generations']
 result={'mode':klass,'cap':cap,'names':sorted(names),'a':ar,'b':br,'c':cr,'no_timing':True}
 (out/'result.json').write_text(json.dumps(result,sort_keys=True)+'\n')
 print('RESIDENT_ANALYZED_FOCUSED_EXACT',len(names),'names A22 B35 C13 independent canonical receipts, actual cap',cap)
def main():
 p=argparse.ArgumentParser();p.add_argument('phase',choices=['source','abi','receipt']);p.add_argument('--bits',default='000');p.add_argument('--diag',type=int,choices=[0,1],default=0);p.add_argument('--san',type=int,choices=[0,1],default=0);p.add_argument('--compiler');p.add_argument('--max-stack',action='store_true');p.add_argument('--full',action='store_true');p.add_argument('--out',type=Path,default=Path('evidence'));p.add_argument('--expected-sha256',required=True);a=p.parse_args()
 raw=EXPECTED.read_bytes();assert hashlib.sha256(raw).hexdigest()==a.expected_sha256
 assert re.fullmatch('[01]{3}',a.bits)
 assert not a.diag and not a.full
 if a.san:assert a.bits=='111' and a.max_stack and not a.full
 e=json.loads(raw)
 if a.phase=='source':source(e)
 elif a.phase=='abi':abi(a.bits,bool(a.diag),bool(a.san),a.compiler,a.out,a.max_stack)
 else:receipt(e,bool(a.diag),a.out,a.full,bool(a.san))
if __name__=='__main__':main()
