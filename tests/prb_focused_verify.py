"""Exact scoped PRB source, ABI, CTest receipt and old OFF identity. No timing."""
from pathlib import Path
import argparse, hashlib, json, re, shlex, subprocess, xml.etree.ElementTree as ET
BASE='c488ccf8c06819e51d739878225f368909c0ad56'
TREE='109d22dd74be764bb604a05f738b98ec49ecacb1'
BRANCH='validation/prb-prepared-resident-focused-20261231'
CORE='src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp src/query/execution.cpp src/query/explore.cpp src/query/parallel/parallel_scan.cpp src/query/parallel/query_workers.cpp src/storage/storage.cpp src/storage/wal_changes.cpp src/storage/wal_dictionary.cpp src/storage/scan.cpp src/storage/snapshot.cpp src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp'.split()
BASE_TESTS=set('audit_rollover avg_error_http avg_error_semantics blank_namespace_verify catalog_identity_verify checked_cursor_interior checkpoint_buffered_wal checkpoint_spill_order command_surface dataset_create_atomic disk_term_pages eager_factorized_star embedded_graph_write_admission engine exact_pair_replay explain_sdk frozen_dictionary_generations guarded_recorded_limit guarded_write_process iri_percent_lexical live_wal_verify local_recovery_report_json lubm_scale_correctness managed_contention managed_http_fixed_load managed_http_maintenance_recovery managed_http_mixed_workload managed_http_transport_accounting managed_http_wal_matched_load managed_join_degree_cache managed_recovery_rounds managed_vacuum_prepare managed_wal_selectivity managed_write_admission memory_generation_owner memory_http_worker_test memory_metrics_test memory_named_graph_test memory_predicate_subset_test memory_session_generations memory_session_protocol memory_version_switch_test overlay_estimates partial_group_counts personalized_rank personalized_rank_cli personalized_rank_http post_publish_fsync receipt_archive receipt_cold_vacuum receipt_identity_verify receipt_page receipt_policy receipt_rotation recorded_append_http recorded_append_sdk recorded_storage_reserve recorded_write_phases recorded_write_phases_collision recorded_write_phases_paged runtime_multibgp_reference sequence_zero_length_domain static_backup_verify static_copy_verify static_verify sum_error_http sum_error_semantics supply_chain_demo supply_chain_query_only swar_decode_default swar_decode_scalar update_preview_limit vacuum_verify worker_deadline'.split())
PINS={'include/triplebit.hpp': '0f6aa65991766192635c8d8091bc13b9d5d554b2', 'src/query/execution.cpp': '68ef40b9c340bcc4347113195e9e69da7f1b13f7', 'tests/prepared_resident_bgp.cpp': 'a270e288cb885365184600e7acf1e26d915e3057', 'CMakeLists.txt': 'a79f031e86d433916f1ef7f93be2054d64f4ff1d', '.github/workflows/ci.yml': '1186ca8c6ce05467284d1411f06df97db5db0568'}
CMAKE_ADDITION=b'    # Opt-in validation only. The public-header feature definition must be\n    # uniform through CMAKE_CXX_FLAGS, never target-local.\n    option(TRIPLEBIT_BUILD_PRB_TESTS "Build scoped prepared resident BGP tests" OFF)\n    if(TRIPLEBIT_BUILD_PRB_TESTS)\n        add_executable(triplebit_prb_test tests/prepared_resident_bgp.cpp)\n        target_include_directories(triplebit_prb_test PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")\n        target_link_libraries(triplebit_prb_test PRIVATE triplebit_core)\n        add_test(NAME prepared_resident_bgp_serial COMMAND triplebit_prb_test --serial)\n        add_test(NAME prepared_resident_bgp_four_read COMMAND triplebit_prb_test --four-read)\n        set_tests_properties(prepared_resident_bgp_serial prepared_resident_bgp_four_read PROPERTIES TIMEOUT 30)\n    endif()\n'
FEATURE='TRIPLEBIT_EXPERIMENTAL_PREPARED_RESIDENT_BGP'
STACK={'-DTRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY=1','-DTRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION=1','-DTRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA=1'}
MODES={'off':set(),'on':{'-D'+FEATURE+'=1'},'max':STACK|{'-D'+FEATURE+'=1'},'san':STACK|{'-D'+FEATURE+'=1'}}
OLD={'engine','runtime_multibgp_reference','checked_cursor_interior','eager_factorized_star','swar_decode_default','swar_decode_scalar','memory_session_generations','frozen_dictionary_generations'}
SAN_OLD={'runtime_multibgp_reference','checked_cursor_interior','eager_factorized_star','memory_session_generations','frozen_dictionary_generations'}
SERIAL='prepared_resident_bgp_serial'
FOUR='prepared_resident_bgp_four_read'
NEW={SERIAL,FOUR}
WITNESSES={SERIAL:'PRB SERIAL exact order and bag, owner/no-op/new owner, cancellation, capacity PASS',FOUR:'PRB FOUR_READ simultaneous_callbacks=4 exact_ordered_rows=3 each PASS'}
SHA=lambda b:hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()
def cmd(*a):return subprocess.check_output(a,text=True).strip()
def require(x,m):
 if not x:raise RuntimeError(m)
def projection(s):
 out=[];stack=[];active=True
 for ln in s.splitlines(keepends=True):
  t=ln.strip()
  if t.startswith(('#if ','#ifdef ','#ifndef ')):
   own=t=='#ifdef '+FEATURE;stack.append((active,own))
   if own:active=False
   elif active:out.append(ln)
  elif t=='#else':
   prev,own=stack[-1]
   if own:active=prev and not active
   elif active:out.append(ln)
  elif t=='#endif':
   prev,own=stack.pop()
   if not own and active:out.append(ln)
   active=prev
  elif active:out.append(ln)
 require(not stack,'projection stack');return ''.join(out).encode()
def source():
 require(cmd('git','show','-s','--format=%P','HEAD')==BASE,'exact sole parent')
 require(cmd('git','rev-parse','HEAD^^{tree}')==TREE,'exact parent tree')
 subprocess.run(['git','diff','--check','HEAD^','HEAD'],check=True)
 changed=set(cmd('git','diff','--name-only','--no-renames','HEAD^','HEAD').splitlines())
 require(changed==set(PINS)|{'.github/workflows/prb-prepared-focused.yml','tests/prb_focused_verify.py'},'exact seven source paths')
 for p,h in PINS.items():
  b=Path(p).read_bytes();require(blob(b)==h and b.decode('utf8').encode()==b and b'\0' not in b,'source pin '+p)
 for p in ('include/triplebit.hpp','src/query/execution.cpp'):
  require(projection(Path(p).read_text())==subprocess.check_output(['git','show','HEAD^:'+p]),'PRB OFF exact source inverse '+p)
 cmake=Path('CMakeLists.txt').read_bytes()
 require(cmake.count(CMAKE_ADDITION)==1 and cmake.replace(CMAKE_ADDITION,b'',1)==subprocess.check_output(['git','show','HEAD^:CMakeLists.txt']),'exact default OFF CMake addition')
 old=b'on:\n  push:\n  pull_request:\n';new=b'on:\n  push:\n    branches-ignore: ['+BRANCH.encode()+b']\n  pull_request:\n'
 raw=subprocess.check_output(['git','show','HEAD^:.github/workflows/ci.yml'])
 require(raw.count(old)==1 and raw.replace(old,new,1)==Path('.github/workflows/ci.yml').read_bytes(),'only stock branch exclusion')
def args(row):return row.get('arguments') or shlex.split(row['command'])
def abi(mode,compiler,out):
 rows=json.loads((out/'compile_commands.json').read_text()); require(len(rows)==(62 if mode=='off' else 63),'configured TU inventory')
 expected=MODES[mode];found=set();scalar=set();core=set();san=mode=='san'
 for r in rows:
  a=args(r); f=str(Path(r['file']).relative_to(Path.cwd()));target=next((x for x in a if 'CMakeFiles/' in x and x.endswith('.o')),None)
  require(target is not None,'missing target'); key=(f,target);require(key not in found,'duplicate actual TU');found.add(key)
  require(a[0]==compiler if san else Path(a[0]).resolve()==Path(compiler).resolve(),'literal/resolved compiler')
  defs=[x for x in a if x.startswith(('-DTRIPLEBIT_','-UTRIPLEBIT_'))]
  alternate='CMakeFiles/triplebit_swar_decode_scalar_test.dir/' in target
  allowed=expected|({'-DTRIPLEBIT_FORCE_SCALAR_ID_DECODE=1'} if alternate else set())
  require(len(defs)==len(allowed) and set(defs)==allowed,'uniform exact macros '+str(key))
  if alternate:scalar.add(f)
  if 'CMakeFiles/triplebit_core.dir/' in target:core.add(f)
  require(('-fsanitize=address,undefined' in a)==san,'sanitizer flags')
  if san:require('-fno-omit-frame-pointer' in a,'sanitizer frame pointer')
 require(core==set(CORE) and scalar=={'src/storage/storage.cpp','tests/swar_decode.cpp'},'exact core21 and scalar2')
 require(sum(f=='tests/prepared_resident_bgp.cpp' for f,t in found)==(0 if mode=='off' else 1),'PRB test TU exact')
 (out/'abi.json').write_text(json.dumps({'mode':mode,'tu_count':len(rows),'core':sorted(core),'scalar':sorted(scalar),'macros':sorted(expected)},sort_keys=True)+'\n')
def receipt(mode,scope,out):
 require(scope=='serial' or (scope=='four' and mode!='off'),'scope')
 expected={FOUR} if scope=='four' else ((SAN_OLD if mode=='san' else OLD)|({SERIAL} if mode!='off' else set()))
 require((out/'ctest-pipe-status.txt').read_bytes()==b'0\n0\n','native and tee status')
 require((out/'ctest.txt').stat().st_size>0,'actual ctest log')
 inv=json.loads((out/'ctest-inventory.json').read_text())['tests'];names=[t['name'] for t in inv]
 require(len(BASE_TESTS)==74 and len(names)==(74 if mode=='off' else 76) and set(names)==BASE_TESTS|(NEW if mode!='off' else set()),'exact registry')
 cases=ET.parse(out/'ctest.junit.xml').findall('.//testcase')
 require(len(cases)==len(expected) and {c.attrib['name'] for c in cases}==expected,'exact JUnit tests')
 for c in cases:require(not any(c.find(x) is not None for x in ('failure','error','skipped')) and c.attrib.get('status')=='run','JUnit success')
 log=(out/'last-test.log').read_text();header=re.compile(r'^(\d+)/(\d+) Testing: ([A-Za-z0-9_]+)\n\1/\2 Test: \3\n',re.M)
 headers=list(header.finditer(log));require(len(headers)==len(expected),'exact LastTest frames');actual={}
 for i,h in enumerate(headers):
  idx,total,name=h.groups();require(name in expected and name not in actual,'LastTest unique selected name')
  require(int(total)==len(names) and int(idx)==names.index(name)+1 and (i==0 or int(idx)>int(headers[i-1][1])),'LastTest registry index')
  section=log[h.end():headers[i+1].start() if i+1<len(headers) else len(log)]
  start='Output:\n'+'-'*58+'\n';require(section.count(start)==1,'LastTest output marker')
  body=section.split(start,1)[1]
  end=re.compile(r'^<end of output>\nTest time =\s+\d+(?:\.\d+)? sec\n'+'-'*58+r'\nTest Passed\.\n"'+re.escape(name)+r'" end time:',re.M)
  matches=list(end.finditer(body));require(len(matches)==1,'LastTest actual pass boundary');actual[name]=body[:matches[0].start()]
 require(set(actual)==expected,'exact actual LastTest selection')
 for name in expected&NEW:require(actual[name].count(WITNESSES[name])==1,'exact PRB witness '+name)
 limits=(out/'actual-process-limits.txt').read_text();require(bool(re.search(r'^Max address space +268435456 +1073741824 +bytes',limits,re.M)) if mode!='san' else bool(re.search(r'^Max address space +unlimited +unlimited +bytes',limits,re.M)),'AS policy witness')
 resource=(out/'resource.txt').read_text()
 rss=re.findall(r'^\s*Maximum resident set size \(kbytes\): (\d+)\s*$',resource,re.M); status=re.findall(r'^\s*Exit status: (\d+)\s*$',resource,re.M)
 require(len(rss)==1 and int(rss[0])>0 and status==['0'],'resource success witness')
 (out/'receipt.json').write_text(json.dumps({'mode':mode,'scope':scope,'tests':sorted(expected),'inventory':len(names),'last_test_sha256':SHA((out/'last-test.log').read_bytes()),'actual_four_overlap':4 if scope=='four' else None,'max_single_process_rss_kib':int(rss[0]),'aggregate_rss':None,'timing':False,'full_suite':False},sort_keys=True)+'\n')
def objects(src,build,out,compiler,ar,ranlib):
 rows=json.loads((build/'compile_commands.json').read_text());recipes={}
 for r in rows:
  a=args(r)
  if not any('CMakeFiles/triplebit_core.dir/' in x for x in a):continue
  f=str(Path(r['file']).relative_to(src));require(f in CORE and f not in recipes,'core21 duplicate')
  require(Path(a[0]).resolve()==Path(compiler).resolve() and '-O3' in a and '-DNDEBUG' in a,'core recipe')
  require(not any(x.startswith(('-DTRIPLEBIT_','-UTRIPLEBIT_','-fsanitize=')) for x in a),'old OFF default exact features')
  recipes[f]=a
 require(set(recipes)==set(CORE),'core21 recipes')
 archive=build/'libtriplebit_core.a';members=cmd(ar,'t',str(archive)).splitlines();require(members==[Path(f).name+'.o' for f in CORE],'core21 archive order')
 digests={}
 for f,m in zip(CORE,members):
  b=(build/'CMakeFiles/triplebit_core.dir'/(f+'.o')).read_bytes();require(b==subprocess.check_output([ar,'p',str(archive),m]),'archive member exact');digests[f]=SHA(b)
 proof={'objects':digests,'recipes':recipes,'archive_sha256':SHA(archive.read_bytes()),'links':(build/'CMakeFiles/triplebit_core.dir/link.txt').read_text(),'tools':{x:SHA(Path(x).read_bytes()) for x in (compiler,ar,ranlib)}}
 out.write_text(json.dumps(proof,sort_keys=True)+'\n')
if __name__=='__main__':
 a=argparse.ArgumentParser();sub=a.add_subparsers(dest='action',required=True);sub.add_parser('source');s=sub.add_parser('abi');s.add_argument('mode',choices=MODES);s.add_argument('compiler');s.add_argument('out',type=Path)
 s=sub.add_parser('receipt');s.add_argument('mode',choices=MODES);s.add_argument('scope',choices=('serial','four'));s.add_argument('out',type=Path)
 s=sub.add_parser('objects');s.add_argument('src',type=Path);s.add_argument('build',type=Path);s.add_argument('out',type=Path);s.add_argument('compiler');s.add_argument('ar');s.add_argument('ranlib');a=a.parse_args()
 if a.action=='source':source()
 elif a.action=='abi':abi(a.mode,a.compiler,a.out)
 elif a.action=='receipt':receipt(a.mode,a.scope,a.out)
 else:objects(a.src,a.build,a.out,a.compiler,a.ar,a.ranlib)
