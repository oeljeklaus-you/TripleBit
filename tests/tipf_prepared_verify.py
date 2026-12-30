"""Exact PREPARED-only focused evidence; stock owner failure deliberately NOT RETESTED, no timing."""
from pathlib import Path
import argparse, hashlib, json, shlex, subprocess, xml.etree.ElementTree as ET
BASE='e0d7de83da07f77442fe357f0cfed74c6d7d7c44'
TREE='a3f86dfd5caf15a86f10083ae93a42590f22eddd'
REFERENCE='884b6cc010249e6d67b4db581f20511d664e3978'
REFERENCE_TREE='ffc8ef0739587c8dff9ccf9fab5e10022314f98d'
CORE='src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp src/query/execution.cpp src/query/explore.cpp src/query/parallel/parallel_scan.cpp src/query/parallel/query_workers.cpp src/storage/storage.cpp src/storage/wal_changes.cpp src/storage/wal_dictionary.cpp src/storage/scan.cpp src/storage/snapshot.cpp src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp'.split()
BASE_TESTS=set('audit_rollover avg_error_http avg_error_semantics blank_namespace_verify catalog_identity_verify checked_cursor_interior checkpoint_buffered_wal checkpoint_spill_order command_surface dataset_create_atomic disk_term_pages eager_factorized_star embedded_graph_write_admission engine exact_pair_replay explain_sdk frozen_dictionary_generations guarded_recorded_limit guarded_write_process iri_percent_lexical live_wal_verify local_recovery_report_json lubm_scale_correctness managed_contention managed_http_fixed_load managed_http_maintenance_recovery managed_http_mixed_workload managed_http_transport_accounting managed_http_wal_matched_load managed_join_degree_cache managed_recovery_rounds managed_vacuum_prepare managed_wal_selectivity managed_write_admission memory_generation_owner memory_http_worker_test memory_metrics_test memory_named_graph_test memory_predicate_subset_test memory_session_generations memory_session_protocol memory_version_switch_test overlay_estimates partial_group_counts personalized_rank personalized_rank_cli personalized_rank_http post_publish_fsync receipt_archive receipt_cold_vacuum receipt_identity_verify receipt_page receipt_policy receipt_rotation recorded_append_http recorded_append_sdk recorded_storage_reserve recorded_write_phases recorded_write_phases_collision recorded_write_phases_paged runtime_multibgp_reference sequence_zero_length_domain static_backup_verify static_copy_verify static_verify sum_error_http sum_error_semantics supply_chain_demo supply_chain_query_only swar_decode_default swar_decode_scalar update_preview_limit vacuum_verify worker_deadline'.split())
TESTS={'tipf_reference_exact','memory_session_generations','frozen_dictionary_generations'}
SAN_TESTS={'tipf_reference_exact','frozen_dictionary_generations'}
FLAGS={'PREPARED':'-DTRIPLEBIT_PRIVATE_MEMORY_TIPF_PREPARED=1','TIPF':'-DTRIPLEBIT_PRIVATE_MEMORY_TIPF_REFERENCE=1','S2':'-DTRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY=1','B1':'-DTRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION=1','P1':'-DTRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA=1'}
MODES={'s2':{'PREPARED','TIPF','S2'},'b1':{'PREPARED','TIPF','S2','B1'},'max':{'PREPARED','TIPF','S2','B1','P1'},'san':{'PREPARED','TIPF','S2','B1','P1'}}
SHA=lambda b:hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()
def cmd(*a):return subprocess.check_output(a,text=True).strip()
def require(x,m):
 if not x:raise RuntimeError(m)
def source(pins):
 require(cmd('git','rev-parse','HEAD^')==BASE,'sole parent')
 require(cmd('git','show','-s','--format=%P','HEAD')==BASE,'exact sole parent')
 require(cmd('git','rev-parse','HEAD^^{tree}')==TREE,'base tree')
 require(cmd('git','show','-s','--format=%P','HEAD^')==REFERENCE,'exact reference grandparent')
 require(cmd('git','rev-parse','HEAD^^^{tree}')==REFERENCE_TREE,'reference tree')
 subprocess.run(['git','diff','--check','HEAD^','HEAD'],check=True)
 changed=set(cmd('git','diff','--name-only','--no-renames','HEAD^','HEAD').splitlines())
 require(changed=={'src/storage/snapshot.cpp','.github/workflows/ci.yml','.github/workflows/tipf-prepared-focused.yml','tests/tipf_prepared_verify.py'},'exact correction diff paths')
 for p,h in pins.items():require(blob(Path(p).read_bytes())==h,'product blob '+p)
 raw=subprocess.check_output(['git','show','HEAD^:.github/workflows/ci.yml']);old=b'branches-ignore: [validation/tipf-reference-focused-20261231, validation/tipf-prepared-focused-20261231]';new=b'branches-ignore: [validation/tipf-reference-focused-20261231, validation/tipf-prepared-focused-20261231, validation/tipf-prepared-workspace-fix-20261231]'
 require(raw.count(old)==1 and raw.replace(old,new,1)==Path('.github/workflows/ci.yml').read_bytes(),'stock branch exclusion only')
 # Correction is exactly one existing literal in the newly split lexical scope.
 old_snapshot=subprocess.check_output(['git','show','HEAD^:src/storage/snapshot.cpp'])
 before=b'    const auto& base = *current.graph_;\n    if (pair_scope) check();\n#endif\n#ifdef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA\n'
 after=before.replace(b'    if (pair_scope)',b'    constexpr std::size_t workspace = 4 * 1024 * 1024;\n    if (pair_scope)',1)
 require(old_snapshot.count(before)==1 and old_snapshot.replace(before,after,1)==Path('src/storage/snapshot.cpp').read_bytes(),'one-line workspace correction')
 # Independent exact PREPARED-OFF inverse against actual reference grandparent.
 def project(s):
  out=[];stack=[];active=True
  for ln in s.splitlines(keepends=True):
   t=ln.strip()
   if t.startswith(('#if ','#ifdef ','#ifndef ')):
    own=t=='#ifdef TRIPLEBIT_PRIVATE_MEMORY_TIPF_PREPARED';stack.append((active,own))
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
  require(not stack,'source projection stack');return ''.join(out).encode()
 for p in ('src/storage/snapshot.cpp','src/storage/memory_session.hpp','tests/tipf_reference.cpp'):
  require(project(Path(p).read_text())==subprocess.check_output(['git','show','HEAD^^:'+p]),'PREPARED OFF exact inverse '+p)
 addition=b'        option(TRIPLEBIT_BUILD_TIPF_PREPARED "Factor immutable parsed request before TIPF private stage" OFF)\n        if(TRIPLEBIT_BUILD_TIPF_PREPARED)\n            add_compile_definitions(TRIPLEBIT_PRIVATE_MEMORY_TIPF_PREPARED=1)\n        endif()\n'
 cmake=Path('CMakeLists.txt').read_bytes();require(cmake.count(addition)==1 and cmake.replace(addition,b'',1)==subprocess.check_output(['git','show','HEAD^^:CMakeLists.txt']),'CMake PREPARED OFF exact inverse')

def args(row):return row.get('arguments') or shlex.split(row['command'])
def abi(mode,compiler,out):
 rows=json.loads((out/'compile_commands.json').read_text()); require(len(rows)==63,'configured TU inventory')
 expected={FLAGS[k] for k in MODES[mode]}; found=set();scalar=set();core=set();san=mode=='san'
 for r in rows:
  a=args(r); f=Path(r['file']).relative_to(Path.cwd());target=next((x for x in a if 'CMakeFiles/' in x and x.endswith('.o')),None)
  if target is None:raise RuntimeError('missing target')
  key=(str(f),target);require(key not in found,'duplicate TU');found.add(key)
  require((a[0]==compiler if san else Path(a[0]).resolve()==Path(compiler).resolve()),'compiler driver')
  defs=[x for x in a if x.startswith(('-DTRIPLEBIT_','-UTRIPLEBIT_'))]
  alternate='CMakeFiles/triplebit_swar_decode_scalar_test.dir/' in target
  allowed=expected|({'-DTRIPLEBIT_FORCE_SCALAR_ID_DECODE=1'} if alternate else set())
  require(len(defs)==len(allowed) and set(defs)==allowed,'exact macros '+str(key))
  if alternate:scalar.add(str(f))
  if 'CMakeFiles/triplebit_core.dir/' in target:core.add(str(f))
  require(('-fsanitize=address,undefined' in a)==san,'sanitizer flags')
  if san:require('-fno-omit-frame-pointer' in a,'sanitizer frame pointer')
 require(core==set(CORE),'core21');require(scalar=={'src/storage/storage.cpp','tests/swar_decode.cpp'},'actual scalar alternate only')
 require(sum(f=='tests/tipf_reference.cpp' for f,t in found)==1,'reference target exactly once')
 (out/'abi.json').write_text(json.dumps({'mode':mode,'tu_count':len(rows),'core':sorted(core),'scalar':sorted(scalar),'macros':sorted(expected)},sort_keys=True)+'\n')
def receipt(mode,out):
 expected=SAN_TESTS if mode=='san' else TESTS
 require((out/'scope.txt').read_text()=='Stock memory_generation_owner: NOT_RETESTED; prior run 52814169675 remains HOLD (Resource temporarily unavailable under imposed AS). Scoped PREPARED reference only.\n','exact scope/previous owner HOLD')
 for name in ('build-pipe-status.txt','ctest-pipe-status.txt'):
  require((out/name).read_bytes()==b'0\n0\n','exact pipeline statuses '+name)
 for name in ('build.txt','ctest.txt'):
  require((out/name).stat().st_size>0,'combined logs '+name)
 inv=json.loads((out/'ctest-inventory.json').read_text())['tests']; names=[t['name'] for t in inv]
 require(len(BASE_TESTS)==74 and len(names)==75 and set(names)==BASE_TESTS|{'tipf_reference_exact'},'exact full configured inventory')
 tree=ET.parse(out/'ctest.junit.xml'); cases=tree.findall('.//testcase');require(len(cases)==len(expected) and {c.attrib['name'] for c in cases}==expected,'selected JUnit names')
 for c in cases:require(not any(c.find(x) is not None for x in ('failure','error','skipped')) and c.attrib.get('status')=='run','JUnit exact pass')
 # Complete native LastTest blocks, not truncated JUnit system-out.
 import re
 log=(out/'last-test.log').read_text(); header=re.compile(r'^(\d+)/(\d+) Testing: ([A-Za-z0-9_]+)\n\1/\2 Test: \3\n',re.M)
 headers=list(header.finditer(log));require(len(headers)==len(expected),'LastTest framing');actual={}
 for i,h in enumerate(headers):
  idx,total,name=h.groups();require(name in expected and name not in actual,'LastTest exact selection')
  require(int(total)==len(names) and int(idx)==names.index(name)+1 and (i==0 or int(idx)>int(headers[i-1][1])),'LastTest registry index')
  section=log[h.end():headers[i+1].start() if i+1<len(headers) else len(log)]
  start='Output:\n'+'-'*58+'\n';require(section.count(start)==1,'LastTest output marker')
  body=section.split(start,1)[1]
  end=re.compile(r'^<end of output>\nTest time =\s+\d+(?:\.\d+)? sec\n'+'-'*58+r'\nTest Passed\.\n"'+re.escape(name)+r'" end time:',re.M)
  matches=list(end.finditer(body));require(len(matches)==1,'LastTest complete pass boundary')
  actual[name]=body[:matches[0].start()]
 require(set(actual)==expected,'actual LastTest names')
 witness='TIPF_REFERENCE exact two orders, encoded payload, old RDF, rejection/fault controls; serial reference only'
 require(actual['tipf_reference_exact'].count(witness)==1,'actual reference proof')
 prepared='TIPF_PREPARED exact identity, consumed request, post-parse cancellation/fault, serial payload; no owner'
 require(actual['tipf_reference_exact'].count(prepared)==1,'actual PREPARED witness')
 resource=(out/'resource.txt').read_text(); rss=re.findall(r'^\s*Maximum resident set size \(kbytes\): (\d+)\s*$',resource,re.M); status=re.findall(r'^\s*Exit status: (\d+)\s*$',resource,re.M)
 require(len(rss)==1 and int(rss[0])>0 and status==['0'],'actual resource observation')
 limits=(out/'actual-process-limits.txt').read_text(); require(bool(re.search(r'^Max address space +268435456 +1073741824 +bytes',limits,re.M)) if mode!='san' else bool(re.search(r'^Max address space +unlimited +unlimited +bytes',limits,re.M)),'actual AS limit policy')
 (out/'receipt.json').write_text(json.dumps({'mode':mode,'exact_tests':sorted(expected),'inventory':len(names),'serial_reference_only':True,'timing':False,'last_test_sha256':SHA((out/'last-test.log').read_bytes()),'observed_max_single_process_rss_kib':int(rss[0]),'aggregate_rss':None,'protected_runtime_qualified':False,'stock_memory_generation_owner':'NOT_RETESTED_HOLD_PRIOR_52814169675','prior_reference_overall':'HOLD','full_test_suite':False},sort_keys=True)+'\n')
def objects(src,build,out,compiler,ar,ranlib):
 rows=json.loads((build/'compile_commands.json').read_text()); recipes={}
 for r in rows:
  a=args(r)
  if not any('CMakeFiles/triplebit_core.dir/' in x for x in a):continue
  f=str(Path(r['file']).relative_to(src));require(f in CORE and f not in recipes,'core TU duplicate')
  require(Path(a[0]).resolve()==Path(compiler).resolve() and '-O3' in a and '-DNDEBUG' in a,'core recipe')
  defs=[x for x in a if x.startswith(('-DTRIPLEBIT_','-UTRIPLEBIT_'))];expected={FLAGS[k] for k in ('TIPF','S2','B1','P1')};require(len(defs)==4 and set(defs)==expected and not any(x.startswith('-fsanitize=') for x in a),'PREPARED OFF exact reference max features')
  recipes[f]=a
 require(set(recipes)==set(CORE),'core21 recipes')
 archive=build/'libtriplebit_core.a';members=cmd(ar,'t',str(archive)).splitlines();require(members==[Path(f).name+'.o' for f in CORE],'core21 archive order')
 digests={}
 for f,m in zip(CORE,members):
  b=(build/'CMakeFiles/triplebit_core.dir'/(f+'.o')).read_bytes();require(b==subprocess.check_output([ar,'p',str(archive),m]),'archive member exact');digests[f]=SHA(b)
 proof={'objects':digests,'recipes':recipes,'archive_sha256':SHA(archive.read_bytes()),'links':(build/'CMakeFiles/triplebit_core.dir/link.txt').read_text(),'tools':{x:SHA(Path(x).read_bytes()) for x in (compiler,ar,ranlib)}}
 out.write_text(json.dumps(proof,sort_keys=True)+'\n')
if __name__=='__main__':
 a=argparse.ArgumentParser();sub=a.add_subparsers(dest='action',required=True);s=sub.add_parser('source');s.add_argument('--pins',required=True);s=sub.add_parser('abi');s.add_argument('mode',choices=MODES);s.add_argument('compiler');s.add_argument('out',type=Path);s=sub.add_parser('receipt');s.add_argument('mode',choices=MODES);s.add_argument('out',type=Path);s=sub.add_parser('objects');s.add_argument('src',type=Path);s.add_argument('build',type=Path);s.add_argument('out',type=Path);s.add_argument('compiler');s.add_argument('ar');s.add_argument('ranlib');a=a.parse_args()
 if a.action=='source':source(json.loads(a.pins))
 elif a.action=='abi':abi(a.mode,a.compiler,a.out)
 elif a.action=='receipt':receipt(a.mode,a.out)
 else:objects(a.src,a.build,a.out,a.compiler,a.ar,a.ranlib)
