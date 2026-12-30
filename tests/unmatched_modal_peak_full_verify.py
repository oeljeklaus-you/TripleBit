"""Exact source, ABI and ordinary correctness receipt proof for resident analyzed build."""
import argparse, hashlib, json, os, re, shlex, subprocess
from pathlib import Path
import xml.etree.ElementTree as ET

EXPECTED=Path('tests/physical_plan_combined_expected.json')
A='TRIPLEBIT_EXPERIMENTAL_PHYSICAL_ORDERED_PAIR'
B='TRIPLEBIT_EXPERIMENTAL_PHYSICAL_BASIC_ROOT'
C='TRIPLEBIT_EXPERIMENTAL_AGGREGATE_PRODUCER'
HOOKS=('TRIPLEBIT_TEST_PHYSICAL_ORDERED_PAIR','TRIPLEBIT_TEST_PHYSICAL_BASIC_ROOT','TRIPLEBIT_AGGREGATE_PRODUCER_WORK_COUNTERS')
NAMES={'physical_ordered_pair_exact','physical_basic_root','aggregate_producer_exact','resident_analyzed_build','unmatched_modal_peak'}
SAN_NAMES=NAMES|{'engine','checked_cursor_interior','exact_pair_replay','eager_factorized_star','frozen_dictionary_generations','memory_session_generations','memory_generation_owner','swar_decode_default','swar_decode_scalar'}
BASE='ee7ab5e49aec670a436dd8e7bd9ea1759958a3b3'
TREE='c042a350b1d4a8db63f5ad1d415d8251b16405a1'
BRANCH='validation/unmatched-modal-peak-full-linux-link-output-fix-20261231'
UMPC='TRIPLEBIT_EXPERIMENTAL_UNMATCHED_MODAL_PEAK'
PRODUCT={'src/query/execution.cpp':'ba2e278158cbe6d8c65b94b64ef28e0b1427ecc2','tests/unmatched_modal_peak.cpp':'9d66b3bff9bb55fe9ce3f865c89fad49375f6af4',"include/triplebit.hpp":"e4b41cc442c6c1fcf1a9fe2d36f087c22d4bf212","src/storage/graph.hpp":"39da06bdff6c13ba880b81d18180640d67d9c736","src/storage/storage.cpp":"6d414290cb474d84ce6c06ff569458dc419b3788","tests/resident_analyzed_build.cpp":"443ce4f40d56ccfbc901ef98600d619715623e92"}

def git(*a):return subprocess.check_output(['git',*a])
def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def source(e):
 assert os.environ['GITHUB_REF']=='refs/heads/'+BRANCH and os.environ['GITHUB_RUN_ATTEMPT']=='1' and os.environ['RUNNER_OS']=='Linux' and os.environ['GITHUB_EVENT_NAME']=='push'
 assert git('rev-parse','HEAD').decode().strip()==os.environ['GITHUB_SHA']
 assert git('show','-s','--format=%P','HEAD').decode().strip()==BASE
 assert git('rev-parse','HEAD^^{tree}').decode().strip()==TREE
 assert not git('status','--porcelain')
 changed=set(git('diff','--name-only','-z','HEAD^','HEAD').decode().split('\0')[:-1])
 assert changed=={'.github/workflows/ci.yml','.github/workflows/unmatched-modal-peak-full-linux.yml','tests/unmatched_modal_peak_full_verify.py'}
 for n,h in PRODUCT.items():
  assert blob(Path(n).read_bytes())==h and git('rev-parse','HEAD:'+n).decode().strip()==h
  assert blob(git('show','HEAD^:'+n))==h
 for n in ('CMakeLists.txt','src/query/execution.cpp','src/query/algebra.cpp','src/storage/snapshot.cpp',str(EXPECTED),'tests/resident_analyzed_budgeted_verify.py'):
  assert blob(Path(n).read_bytes())==blob(git('show','HEAD^:'+n))
 orig=git('show','HEAD^:.github/workflows/ci.yml')
 previous=b'branches-ignore: [validation/resident-analyzed-build-full-linux-20261231, validation/resident-analyzed-budgeted-focused-20261231, validation/resident-analyzed-budgeted-full-linux-20261231, validation/unmatched-modal-peak-focused-20261231, validation/unmatched-modal-peak-full-linux-20261231]'
 assert orig.count(previous)==1 and Path('.github/workflows/ci.yml').read_bytes()==orig.replace(previous,previous[:-1]+b', '+BRANCH.encode()+b']')
 assert blob(Path('tests/unmatched_modal_peak_verify.py').read_bytes())=='93635de76b3a11bbde766ad35936b34cf43a33f5'==blob(git('show','HEAD^:tests/unmatched_modal_peak_verify.py'))
 print('RESIDENT_BUDGETED_FULL_SOURCE_PASS exact focused parent; no product/test change')
def abi(bits,diag,san,compiler,out,max_stack=False,umpc=False):
 compiler_info=(out/'CMakeCXXCompiler.cmake').read_text()
 def property(key):
  values=re.findall(r'^set\('+key+r' "([^"]+)"\)$',compiler_info,re.M);assert len(values)==1
  return values[0]
 driver=property('CMAKE_CXX_COMPILER');identity=property('CMAKE_CXX_COMPILER_ID');version=property('CMAKE_CXX_COMPILER_VERSION')
 assert Path(driver).resolve()==Path(compiler).resolve() and version
 assert identity==('Clang' if san else 'GNU')
 assert version==('18.1.3' if san else '13.3.0')
 if san:assert Path(compiler).name=='clang++' and driver==compiler
 print('RESIDENT_ANALYZED_COMPILER_EXACT',identity,version)
 rows=json.loads((out/'compile_commands.json').read_text());assert len(rows)==67
 outputs=set();source_targets={}
 core=0;scalar_storage=scalar_test=0;tests={};core_source={}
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
  if is_core:
   current=git('rev-parse','HEAD:'+rel).decode().strip();old=git('rev-parse','HEAD^:'+rel).decode().strip()
   assert blob(source.read_bytes())==current
   core_source[rel]={'old':old,'current':current,'source_identical':old==current}
  allowed=set()
  for name,active in ((A,bits[0]=='1' and is_core),(B,bits[1]=='1'),(C,bits[2]=='1')):
   if active:allowed.add('-D'+name+'=1')
  if umpc:allowed.add('-D'+UMPC+'=1')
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
  if name in ('physical_ordered_pair.cpp','physical_basic_root.cpp','aggregate_producer.cpp','resident_analyzed_build.cpp','unmatched_modal_peak.cpp'):tests[name]=tests.get(name,0)+1
 assert core==21 and scalar_storage==scalar_test==1 and tests=={'physical_ordered_pair.cpp':1,'physical_basic_root.cpp':1,'aggregate_producer.cpp':1,'resident_analyzed_build.cpp':1,'unmatched_modal_peak.cpp':1}
 duplicates={p:t for p,t in source_targets.items() if len(t)>1}
 assert len(outputs)==67 and len(source_targets)==64 and duplicates=={
  'src/storage/storage.cpp':{'triplebit_core','triplebit_swar_decode_scalar_test'},
  'tests/swar_decode.cpp':{'triplebit_swar_decode_test','triplebit_swar_decode_scalar_test'},
  'experiments/memory/memory_adjacency.cpp':{'memory_worker','memory_probe'}}
 assert len(core_source)==21 and all(v['source_identical'] for v in core_source.values())
 (out/'core-source-comparison.json').write_text(json.dumps(core_source,sort_keys=True)+'\n')
 print('RESIDENT_BUDGETED_CORE_SOURCE_EXACT 21 unchanged core TU source blobs versus exact focused parent; no archive identity claim')
 print('RESIDENT_ANALYZED_ABI_EXACT 67 unique objects 64 sources core21 scalar2 five focused TUs',bits,diag,san)
def actual_recipes(out,san):
 driver=(out/'compiler.driver').read_text().strip()
 expected={}; rows=json.loads((out/'compile_commands.json').read_text())
 for row in rows:
  a=row.get('arguments') or shlex.split(row['command']);expected[a[a.index('-o')+1]]=a
 def norm(a):
  b=[];i=0
  while i<len(a):
   if a[i] in ('-MD','-MMD','-MP'):i+=1
   elif a[i] in ('-MT','-MF','-MQ'):i+=2
   else:b.append(a[i]);i+=1
  return b
 targets={'triplebit_physical_ordered_pair_test','triplebit_physical_basic_root_test','triplebit_aggregate_producer_test','triplebit_resident_analyzed_build_test','triplebit_unmatched_modal_peak_test','triplebit_tests','triplebit_checked_cursor_interior_test','triplebit_exact_pair_replay_test','triplebit_eager_factorized_star_test','triplebit_frozen_dictionary_test','triplebit_memory_session_test','triplebit_memory_generation_test','triplebit_swar_decode_test','triplebit_swar_decode_scalar_test'}
 excluded={'triplebit_bench','triplebit_cold_receipt_bench','triplebit_eager_count_bench','triplebit_managed_backup_soak','triplebit_parallel_bench','triplebit_receipt_capacity_bench','triplebit_receipt_preflight_bench','triplebit_retrieval_bench','triplebit_vector_bench'}
 expected_objects={o for o in expected if (o.split('/')[1].removesuffix('.dir') in targets|{'triplebit_core'} if san else o.split('/')[1].removesuffix('.dir') not in excluded)}
 actual={};log=(out/'build.log').read_text().splitlines()
 for line in log:
  if line.startswith(driver+' ') and ' -c ' in line:
   a=shlex.split(line);o=a[a.index('-o')+1]
   assert o in expected_objects and o not in actual and norm(a)==norm(expected[o]),o
   actual[o]=a
 assert set(actual)==expected_objects and len(actual)==(36 if san else 58)
 inventory=(out/'target-link-recipes.inventory').read_text().splitlines()
 all_targets={x.split()[0] for x in inventory};assert len(all_targets)==len(inventory) and all(x.endswith(' available') for x in inventory)
 expected_links={}
 for t in all_targets:
  a=shlex.split((out/'target-link-recipes'/(t+'.link.txt')).read_text())
  if a and a[0]==driver and '-o' in a and (t in targets if san else t not in excluded):
   # Check collected target output itself; a paired log+recipe mutation
   # must not bypass the one shared-library mapping via a bare target stem.
   assert a.count('-o')==1
   output=a[a.index('-o')+1]
   if t=='triplebit_post_publish_fsync_fault':
    assert not san and output=='libtriplebit_post_publish_fsync_fault.so'
    assert a.count('-shared')==1 and '-Wl,-soname,libtriplebit_post_publish_fsync_fault.so' in a
    assert [x for x in a if x.endswith('.o')]==['CMakeFiles/triplebit_post_publish_fsync_fault.dir/tests/post_publish_fsync_fault.cpp.o']
   else:assert output==t
   expected_links[t]=a
 observed={}
 for line in log:
  if line.startswith(driver+' ') and ' -o ' in line and ' -c ' not in line:
   a=shlex.split(line);t=a[a.index('-o')+1]
   assert t!='triplebit_post_publish_fsync_fault','bare shared target stem is not its actual output'
   if t=='libtriplebit_post_publish_fsync_fault.so':
    # CMake's target stem differs from its actual shared object output.
    assert not san and a.count('-shared')==1
    assert '-Wl,-soname,libtriplebit_post_publish_fsync_fault.so' in a
    assert [x for x in a if x.endswith('.o')]==['CMakeFiles/triplebit_post_publish_fsync_fault.dir/tests/post_publish_fsync_fault.cpp.o']
    t='triplebit_post_publish_fsync_fault'
   assert t in expected_links and t not in observed and a==expected_links[t]
   observed[t]=a
 assert set(observed)==set(expected_links) and len(observed)==(14 if san else 34)
 (out/'actual-recipes.json').write_text(json.dumps({'objects':sorted(actual),'links':sorted(observed),'driver':driver},sort_keys=True)+'\n')
 print('UMPC_FULL_ACTUAL_RECIPES_EXACT',len(actual),len(observed))
def receipt(e,diag,out,full=False,san=False,umpc=False):
 actual_recipes(out,san)
 assert (out/'build.pipe-status').read_text().splitlines()==['0','0'] and (out/'ctest.pipe-status').read_text().splitlines()==['0','0']
 inventory=[t['name'] for t in json.loads((out/'ctest-inventory.json').read_text())['tests']]
 assert len(inventory)==len(set(inventory))==79 and set(inventory)==set(e['full_registry'])|{'resident_analyzed_build','unmatched_modal_peak'}
 cases=list(ET.parse(out/'ctest.junit.xml').getroot().iter('testcase'))
 assert full != san
 names=set(inventory) if full else SAN_NAMES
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
 if full or san:
  assert 'Ordered final disk pair preserves exact raw rows, bounds, CRC scope and WAL fallback' in found['engine']
  assert 'PASS frozen dictionary threshold, exact retained generations, novel fallback, blank, endpoint delta, block pair and durable roundtrip' in found['frozen_dictionary_generations']
  for name in ('swar_decode_default','swar_decode_scalar'):
   assert re.search(r'PASS (?:default-word|portable-scalar|forced-scalar) cases=106368 accepted=\d+ rejected=\d+ SO=2051 OS=2051',found[name])
 u=found['unmatched_modal_peak']
 final=re.findall(r'^UMPC_FOCUSED_EXACT (\d) (\d+) (\d+) (\d+) (\d+)$',u,re.M)
 assert final==[(str(int(umpc)),'288',str(48 if umpc else 0),'15','4')]
 scene={'both-unmatched':(777,3850,8724),'one-unmatched':(800,2401,5702),'no-output':(0,3102,7300)}
 seen={}
 for line in u.strip().splitlines():
  if not line.startswith('UMPC_WORK '):continue
  _,name,mode,orientation,reverse,enabled,output,po,pr,mo,mr,stream,buffer=line.split()
  mode,orientation,reverse,enabled,output,po,pr,mo,mr,stream,buffer=map(int,(mode,orientation,reverse,enabled,output,po,pr,mo,mr,stream,buffer))
  key=(name,mode,orientation,reverse)
  assert key not in seen and name in scene and mode in (1,2) and orientation in range(4) and reverse in (0,1)
  rows,seed,maximum=scene[name]
  assert enabled==int(umpc) and output==rows and po==1+rows and pr==seed+rows and mo==2 and 2*rows<=mr<=maximum and stream==0 and buffer==(2 if rows else 0)
  seen[key]=[output,po,pr,mo,mr,stream,buffer]
 assert len(seen)==48 and set(seen)=={(name,mode,o,r) for name in scene for mode in (1,2) for o in range(4) for r in (0,1)}
 assert len(u.strip().splitlines())==49
 result={'umpc':umpc,'umpc_work':{':'.join(map(str,k)):v for k,v in seen.items()},'mode':klass,'cap':cap,'names':sorted(names),'a':ar,'b':br,'c':cr,'no_timing':True}
 (out/'result.json').write_text(json.dumps(result,sort_keys=True)+'\n')
 print('RESIDENT_ANALYZED_FULL_EXACT',len(names),'names A22 B35 C13 independent canonical receipts, actual cap',cap)
def main():
 p=argparse.ArgumentParser();p.add_argument('phase',choices=['source','abi','receipt']);p.add_argument('--bits',default='000');p.add_argument('--diag',type=int,choices=[0,1],default=0);p.add_argument('--san',type=int,choices=[0,1],default=0);p.add_argument('--compiler');p.add_argument('--max-stack',action='store_true');p.add_argument('--full',action='store_true');p.add_argument('--out',type=Path,default=Path('evidence'));p.add_argument('--umpc',type=int,choices=[0,1],required=True);p.add_argument('--expected-sha256',required=True);a=p.parse_args()
 raw=EXPECTED.read_bytes();assert hashlib.sha256(raw).hexdigest()==a.expected_sha256
 assert re.fullmatch('[01]{3}',a.bits)
 assert not a.diag
 if a.san:assert a.bits=='111' and a.max_stack and not a.full
 e=json.loads(raw)
 if a.phase=='source':source(e)
 elif a.phase=='abi':abi(a.bits,bool(a.diag),bool(a.san),a.compiler,a.out,a.max_stack,bool(a.umpc))
 else:receipt(e,bool(a.diag),a.out,a.full,bool(a.san),bool(a.umpc))
if __name__=='__main__':main()
