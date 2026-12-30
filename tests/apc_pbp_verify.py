"""Exact APC finite private raw payload pool primitive, no codec, Owner quota or timing."""
from pathlib import Path
import argparse,hashlib,json,re,shlex,subprocess,xml.etree.ElementTree as ET
TU_INVENTORY=[['src/retrieval/hybrid.cpp', 'CMakeFiles/triplebit_core.dir/src/retrieval/hybrid.cpp.o'], ['src/retrieval/text.cpp', 'CMakeFiles/triplebit_core.dir/src/retrieval/text.cpp.o'], ['src/retrieval/vector.cpp', 'CMakeFiles/triplebit_core.dir/src/retrieval/vector.cpp.o'], ['src/rdf/regex.cpp', 'CMakeFiles/triplebit_core.dir/src/rdf/regex.cpp.o'], ['src/rdf/digest.cpp', 'CMakeFiles/triplebit_core.dir/src/rdf/digest.cpp.o'], ['src/rdf/rdf_value.cpp', 'CMakeFiles/triplebit_core.dir/src/rdf/rdf_value.cpp.o'], ['src/rdf/shacl.cpp', 'CMakeFiles/triplebit_core.dir/src/rdf/shacl.cpp.o'], ['src/sparql/syntax.cpp', 'CMakeFiles/triplebit_core.dir/src/sparql/syntax.cpp.o'], ['src/sparql/sparql_update.cpp', 'CMakeFiles/triplebit_core.dir/src/sparql/sparql_update.cpp.o'], ['src/query/algebra.cpp', 'CMakeFiles/triplebit_core.dir/src/query/algebra.cpp.o'], ['src/query/execution.cpp', 'CMakeFiles/triplebit_core.dir/src/query/execution.cpp.o'], ['src/query/explore.cpp', 'CMakeFiles/triplebit_core.dir/src/query/explore.cpp.o'], ['src/query/parallel/parallel_scan.cpp', 'CMakeFiles/triplebit_core.dir/src/query/parallel/parallel_scan.cpp.o'], ['src/query/parallel/query_workers.cpp', 'CMakeFiles/triplebit_core.dir/src/query/parallel/query_workers.cpp.o'], ['src/storage/storage.cpp', 'CMakeFiles/triplebit_core.dir/src/storage/storage.cpp.o'], ['src/storage/wal_changes.cpp', 'CMakeFiles/triplebit_core.dir/src/storage/wal_changes.cpp.o'], ['src/storage/wal_dictionary.cpp', 'CMakeFiles/triplebit_core.dir/src/storage/wal_dictionary.cpp.o'], ['src/storage/scan.cpp', 'CMakeFiles/triplebit_core.dir/src/storage/scan.cpp.o'], ['src/storage/snapshot.cpp', 'CMakeFiles/triplebit_core.dir/src/storage/snapshot.cpp.o'], ['src/storage/dataset_backup.cpp', 'CMakeFiles/triplebit_core.dir/src/storage/dataset_backup.cpp.o'], ['src/storage/dataset_vacuum.cpp', 'CMakeFiles/triplebit_core.dir/src/storage/dataset_vacuum.cpp.o'], ['src/cli/main.cpp', 'CMakeFiles/triplebit.dir/src/cli/main.cpp.o'], ['experiments/memory/worker.cpp', 'CMakeFiles/memory_worker.dir/experiments/memory/worker.cpp.o'], ['experiments/memory/memory_adjacency.cpp', 'CMakeFiles/memory_worker.dir/experiments/memory/memory_adjacency.cpp.o'], ['tests/worker_deadline.cpp', 'CMakeFiles/triplebit_worker_deadline_test.dir/tests/worker_deadline.cpp.o'], ['tests/memory_session.cpp', 'CMakeFiles/triplebit_memory_session_test.dir/tests/memory_session.cpp.o'], ['tests/memory_generation.cpp', 'CMakeFiles/triplebit_memory_generation_test.dir/tests/memory_generation.cpp.o'], ['tests/tipf_reference.cpp', 'CMakeFiles/triplebit_tipf_reference_test.dir/tests/tipf_reference.cpp.o'], ['tests/frozen_dictionary.cpp', 'CMakeFiles/triplebit_frozen_dictionary_test.dir/tests/frozen_dictionary.cpp.o'], ['tests/receipt_policy.cpp', 'CMakeFiles/triplebit_receipt_policy_test.dir/tests/receipt_policy.cpp.o'], ['tests/receipt_page.cpp', 'CMakeFiles/triplebit_receipt_page_test.dir/tests/receipt_page.cpp.o'], ['tests/receipt_archive.cpp', 'CMakeFiles/triplebit_receipt_archive_test.dir/tests/receipt_archive.cpp.o'], ['tests/dataset_create_atomic.cpp', 'CMakeFiles/triplebit_dataset_create_atomic_test.dir/tests/dataset_create_atomic.cpp.o'], ['tests/receipt_rotation.cpp', 'CMakeFiles/triplebit_receipt_rotation_test.dir/tests/receipt_rotation.cpp.o'], ['tests/receipt_cold_vacuum.cpp', 'CMakeFiles/triplebit_receipt_cold_vacuum_test.dir/tests/receipt_cold_vacuum.cpp.o'], ['tests/benchmark_receipt_preflight.cpp', 'CMakeFiles/triplebit_receipt_preflight_bench.dir/tests/benchmark_receipt_preflight.cpp.o'], ['tests/benchmark_receipt_capacity.cpp', 'CMakeFiles/triplebit_receipt_capacity_bench.dir/tests/benchmark_receipt_capacity.cpp.o'], ['tests/benchmark_cold_receipts.cpp', 'CMakeFiles/triplebit_cold_receipt_bench.dir/tests/benchmark_cold_receipts.cpp.o'], ['tests/vacuum_prepare.cpp', 'CMakeFiles/triplebit_vacuum_prepare.dir/tests/vacuum_prepare.cpp.o'], ['tests/overlay_estimates.cpp', 'CMakeFiles/triplebit_overlay_estimates_test.dir/tests/overlay_estimates.cpp.o'], ['tests/checked_cursor_interior.cpp', 'CMakeFiles/triplebit_checked_cursor_interior_test.dir/tests/checked_cursor_interior.cpp.o'], ['tests/exact_pair_replay.cpp', 'CMakeFiles/triplebit_exact_pair_replay_test.dir/tests/exact_pair_replay.cpp.o'], ['tests/eager_factorized_star.cpp', 'CMakeFiles/triplebit_eager_factorized_star_test.dir/tests/eager_factorized_star.cpp.o'], ['tests/swar_decode.cpp', 'CMakeFiles/triplebit_swar_decode_test.dir/tests/swar_decode.cpp.o'], ['tests/swar_decode.cpp', 'CMakeFiles/triplebit_swar_decode_scalar_test.dir/tests/swar_decode.cpp.o'], ['src/storage/storage.cpp', 'CMakeFiles/triplebit_swar_decode_scalar_test.dir/src/storage/storage.cpp.o'], ['tests/engine.cpp', 'CMakeFiles/triplebit_tests.dir/tests/engine.cpp.o'], ['tests/managed_recovery_rounds.cpp', 'CMakeFiles/triplebit_recovery_rounds.dir/tests/managed_recovery_rounds.cpp.o'], ['tests/managed_backup_soak.cpp', 'CMakeFiles/triplebit_managed_backup_soak.dir/tests/managed_backup_soak.cpp.o'], ['tests/managed_wal_overlap_fault.cpp', 'CMakeFiles/triplebit_late_enospc.dir/tests/managed_wal_overlap_fault.cpp.o'], ['tests/p2_managed_contention.cpp', 'CMakeFiles/triplebit_contention.dir/tests/p2_managed_contention.cpp.o'], ['tests/p2_recorded_write_phases.cpp', 'CMakeFiles/triplebit_recorded_write_phases.dir/tests/p2_recorded_write_phases.cpp.o'], ['tests/personalized_rank.cpp', 'CMakeFiles/triplebit_personalized_rank_test.dir/tests/personalized_rank.cpp.o'], ['tests/embedded_graph_write_admission.cpp', 'CMakeFiles/triplebit_embedded_admission.dir/tests/embedded_graph_write_admission.cpp.o'], ['tests/lubm_scale.cpp', 'CMakeFiles/lubm_scale.dir/tests/lubm_scale.cpp.o'], ['tests/post_publish_fsync_fault.cpp', 'CMakeFiles/triplebit_post_publish_fsync_fault.dir/tests/post_publish_fsync_fault.cpp.o'], ['experiments/memory/probe.cpp', 'CMakeFiles/memory_probe.dir/experiments/memory/probe.cpp.o'], ['experiments/memory/memory_adjacency.cpp', 'CMakeFiles/memory_probe.dir/experiments/memory/memory_adjacency.cpp.o'], ['tests/benchmark.cpp', 'CMakeFiles/triplebit_bench.dir/tests/benchmark.cpp.o'], ['tests/parallel_matrix.cpp', 'CMakeFiles/triplebit_parallel_bench.dir/tests/parallel_matrix.cpp.o'], ['tests/benchmark_vectors.cpp', 'CMakeFiles/triplebit_vector_bench.dir/tests/benchmark_vectors.cpp.o'], ['tests/benchmark_retrieval.cpp', 'CMakeFiles/triplebit_retrieval_bench.dir/tests/benchmark_retrieval.cpp.o'], ['tests/benchmark_eager_metadata_counts.cpp', 'CMakeFiles/triplebit_eager_count_bench.dir/tests/benchmark_eager_metadata_counts.cpp.o']]
TEST_INVENTORY=['worker_deadline', 'memory_session_generations', 'memory_generation_owner', 'memory_session_protocol', 'tipf_reference_exact', 'frozen_dictionary_generations', 'receipt_policy', 'receipt_page', 'receipt_archive', 'dataset_create_atomic', 'receipt_rotation', 'receipt_cold_vacuum', 'managed_vacuum_prepare', 'overlay_estimates', 'checked_cursor_interior', 'exact_pair_replay', 'eager_factorized_star', 'swar_decode_default', 'swar_decode_scalar', 'engine', 'managed_recovery_rounds', 'managed_contention', 'managed_write_admission', 'recorded_write_phases', 'recorded_write_phases_paged', 'recorded_write_phases_collision', 'personalized_rank', 'embedded_graph_write_admission', 'lubm_scale_correctness', 'recorded_storage_reserve', 'receipt_identity_verify', 'catalog_identity_verify', 'blank_namespace_verify', 'static_verify', 'static_backup_verify', 'static_copy_verify', 'live_wal_verify', 'checkpoint_buffered_wal', 'checkpoint_spill_order', 'vacuum_verify', 'runtime_multibgp_reference', 'personalized_rank_cli', 'personalized_rank_http', 'sum_error_semantics', 'sum_error_http', 'avg_error_semantics', 'avg_error_http', 'iri_percent_lexical', 'sequence_zero_length_domain', 'audit_rollover', 'command_surface', 'post_publish_fsync', 'update_preview_limit', 'guarded_recorded_limit', 'guarded_write_process', 'recorded_append_http', 'recorded_append_sdk', 'explain_sdk', 'supply_chain_demo', 'supply_chain_query_only', 'disk_term_pages', 'partial_group_counts', 'managed_join_degree_cache', 'managed_wal_selectivity', 'local_recovery_report_json', 'managed_http_transport_accounting', 'managed_http_mixed_workload', 'managed_http_fixed_load', 'managed_http_maintenance_recovery', 'managed_http_wal_matched_load', 'memory_http_worker_test', 'memory_version_switch_test', 'memory_named_graph_test', 'memory_predicate_subset_test', 'memory_metrics_test']
BASE='33e8dc0711d917017956f60ee0ab10642c3a767d'
TREE='f2195645914da14f0ed2c1f27dcbcb284a0460f9'
CORE=[p for p,o in TU_INVENTORY if o.startswith('CMakeFiles/triplebit_core.dir/')]
assert len(TU_INVENTORY)==63 and len(CORE)==21 and len(TEST_INVENTORY)==75
TEST_TARGETS={'tipf_reference_exact':'triplebit_tipf_reference_test','frozen_dictionary_generations':'triplebit_frozen_dictionary_test','memory_session_generations':'triplebit_memory_session_test'}
STACK={'-DTRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY=1','-DTRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION=1','-DTRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA=1'}
TIPF={'-DTRIPLEBIT_PRIVATE_MEMORY_TIPF_PREPARED=1','-DTRIPLEBIT_PRIVATE_MEMORY_TIPF_REFERENCE=1'}
APC='-DTRIPLEBIT_PRIVATE_MEMORY_APC_REFERENCE=1'
OWNER='-DTRIPLEBIT_PRIVATE_MEMORY_APC_OWNER_REFERENCE=1'
READ='-DTRIPLEBIT_PRIVATE_MEMORY_APC_READ_REFERENCE=1'
Q3='-DTRIPLEBIT_PRIVATE_MEMORY_APC_CONCURRENT_READ_REFERENCE=1'
BV='-DTRIPLEBIT_PRIVATE_MEMORY_APC_VERSION_BRIDGE=1'
PBP='-DTRIPLEBIT_PRIVATE_MEMORY_APC_PAYLOAD_POOL_REFERENCE=1'
ALLOCATOR_KNOBS=('MALLOC_ARENA_MAX','MALLOC_ARENA_TEST','MALLOC_MMAP_THRESHOLD_','MALLOC_MMAP_MAX_','MALLOC_TRIM_THRESHOLD_','MALLOC_TOP_PAD_','MALLOC_PERTURB_','MALLOC_CHECK_','GLIBC_TUNABLES')
SCOPE='Stock memory_generation_owner: NOT_RETESTED; prior run 52814169675 remains HOLD. Prior APC BV1 scoped17 PASS; finite private raw slab primitive only, no Graph codec or actual Owner integration, production publication/timing/aggregate RSS or hard owner physical quota; fixed BV1 input refusal NOT_EXERCISED independently.'
PREPARED='TIPF_PREPARED exact identity, consumed request, post-parse cancellation/fault, serial payload; no owner'
REFERENCE='TIPF_REFERENCE exact two orders, encoded payload, old RDF, rejection/fault controls; serial reference only'
OTHER={'memory_session_generations':'PASS pinned immutable old/new/no-op/unsupported/cancelled generations and directional postings','frozen_dictionary_generations':'PASS frozen dictionary threshold, exact retained generations, novel fallback, blank, endpoint delta, block pair and durable roundtrip'}
SHA=lambda b:hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()
def need(ok,why):
 if not ok:raise RuntimeError('HOLD: '+why)
def git(*args):return subprocess.check_output(['git',*args])
def source(pins):
 need(git('show','-s','--format=%P','HEAD').decode().strip()==BASE,'exact sole parent')
 need(git('rev-parse','HEAD^^{tree}').decode().strip()==TREE,'exact parent tree')
 subprocess.run(['git','diff','--check','HEAD^','HEAD'],check=True)
 changed=set(git('diff','--name-only','--no-renames','HEAD^','HEAD').decode().splitlines())
 need(changed=={'tests/apc_payload_pool_reference.hpp','tests/apc_payload_pool_trial.hpp','tests/tipf_reference.cpp','.github/workflows/ci.yml','.github/workflows/apc-pbp-focused.yml','tests/apc_pbp_verify.py'},'exact six test and validation paths')
 for p,h in pins.items():need(blob(Path(p).read_bytes())==h,'exact source blob '+p)
 old=git('show','HEAD^:.github/workflows/ci.yml')
 marker=b'validation/apc-strict-version-bridge-focused-20261231]'
 need(old.count(marker)==1 and old.replace(marker,b'validation/apc-strict-version-bridge-focused-20261231, validation/apc-payload-pool-primitive-focused-20261231]',1)==Path('.github/workflows/ci.yml').read_bytes(),'exact stock CI exclusion only')
 name='tests/tipf_reference.cpp';original=git('show','HEAD^:'+name);new=Path(name).read_bytes()
 include=b'#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_PAYLOAD_POOL_REFERENCE\n#include "apc_payload_pool_trial.hpp"\n#endif\n'
 call=b'#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_PAYLOAD_POOL_REFERENCE\n    triplebit::experimental::apc_pool_reference::exact_pool_trial();\n#endif\n'
 need(new.count(include)==new.count(call)==1 and new.replace(include,b'',1).replace(call,b'',1)==original,'exact PBP OFF inverse and only test include/call')
def selected(mode):return set(TEST_TARGETS)-({'memory_session_generations'} if mode=='san' else set())
def defs(mode,compile,scalar=False):
 v=set(STACK)
 if mode!='off':v.add(APC)
 if mode in ('owner','reader','q3','bridge','pool','san'):v.add(OWNER)
 if mode in ('reader','q3','bridge','pool','san'):v.add(READ)
 if mode in ('q3','bridge','pool','san'):v.add(Q3)
 if mode in ('bridge','pool','san'):v.add(BV)
 if mode in ('pool','san'):v.add(PBP)
 if compile:v|=TIPF
 if scalar:v.add('-DTRIPLEBIT_FORCE_SCALAR_ID_DECODE=1')
 return v
def flags(a,mode,compile,scalar=False):
 got=[x for x in a if x.startswith(('-DTRIPLEBIT_','-UTRIPLEBIT_'))]
 need(len(got)==len(set(got)) and set(got)==defs(mode,compile,scalar),'exact uniform macro stack')
 san=[x for x in a if x.startswith('-fsanitize=')]
 need(bool(san)==(mode=='san') and all(x=='-fsanitize=address,undefined' for x in san),'exact sanitizer scope')
 if mode=='san':need('-fno-omit-frame-pointer' in a,'sanitizer frame pointers')
 if mode!='san':need('-O3' in a and '-DNDEBUG' in a,'Release exact optimization policy')
def configured(mode,compiler,out):
 rows=json.loads((out/'compile_commands.json').read_text());need(len(rows)==63,'actual configured TU count')
 root=Path.cwd().resolve(); recipes={};actual=[]
 for row in rows:
  a=shlex.split(row['command']);f=str(Path(row['file']).resolve().relative_to(root));o=row['output']
  need(a[0]==compiler and a.count('-c')==a.count('-o')==1 and a[a.index('-c')+1]==row['file'] and a[a.index('-o')+1]==o and o not in recipes,'exact configured compiler and recipe')
  scalar=o.startswith('CMakeFiles/triplebit_swar_decode_scalar_test.dir/')
  flags(a,mode,True,scalar)
  fault=o=='CMakeFiles/triplebit_post_publish_fsync_fault.dir/tests/post_publish_fsync_fault.cpp.o'
  need(('-fPIC' in a and not any(x.startswith('-std=') for x in a)) if fault else '-std=c++20' in a,'exact configured language mode')
  recipes[o]=a;actual.append([f,o])
 need(actual==TU_INVENTORY,'actual configured ordered source/output inventory')
 return recipes
def abi(mode,compiler,out):
 recipes=configured(mode,compiler,out)
 (out/'abi.json').write_text(json.dumps({'mode':mode,'tu_count':len(recipes),'core':CORE,'macros':sorted(defs(mode,True))},sort_keys=True)+'\n')
def status(out,name):need((out/name).read_bytes()==b'0\n0\n','actual pipeline status '+name)
def recipe_evidence(mode,compiler,ar,ranlib,out):
 status(out,'build-pipe-status.txt');recipes=configured(mode,compiler,out)
 targets={TEST_TARGETS[n] for n in selected(mode)}
 expected={o for _,o in TU_INVENTORY if o.startswith('CMakeFiles/triplebit_core.dir/') or any(o.startswith('CMakeFiles/'+t+'.dir/') for t in targets)}
 need(len(expected)==21+len(targets),'exact selected actual TU inventory')
 lines=(out/'build.txt').read_text().splitlines();actual={};linked={}
 for line in lines:
  if not line.startswith(compiler+' '):continue
  a=shlex.split(line)
  if '-c' in a:
   o=a[a.index('-o')+1];need(o in expected and o not in actual,'exact actual TU')
   need(a.count('-MD')==a.count('-MT')==a.count('-MF')==1 and a[a.index('-MT')+1]==o and a[a.index('-MF')+1]==o+'.d','actual dependency recipe')
   a.remove('-MD')
   for d in ('-MT','-MF'):
    i=a.index(d);del a[i:i+2]
   need(a==recipes[o],'actual compile recipe equals configured')
   actual[o]=a
  else:
   need(a.count('-o')==1,'exact one actual link output')
   t=a[a.index('-o')+1];need(t in targets and t not in linked,'exact selected actual link output stem')
   own=[o for _,o in TU_INVENTORY if o.startswith('CMakeFiles/'+t+'.dir/')]
   need(len(own)==1 and own[0] in expected,'exact target-owned configured TU')
   pin=shlex.split((out/'links'/f'{t}.txt').read_text())
   need(a==pin and a[0]==compiler and a.count('libtriplebit_core.a')==1 and
        [x for x in a if x.endswith('.o')]==own and
        [x for x in a if x.endswith('.a')]==['libtriplebit_core.a'],'exact actual compiler full link recipe, own object and sole core archive')
   flags(a,mode,False)
   linked[t]=a
 need(set(actual)==expected and set(linked)==targets,'complete actual compile/link inventory')
 archive_links=[shlex.split(x) for x in (out/'links/triplebit_core.txt').read_text().splitlines()]
 want=[ar,'qc','libtriplebit_core.a']+['CMakeFiles/triplebit_core.dir/'+f+'.o' for f in CORE]
 need(archive_links==[want,[ranlib,'libtriplebit_core.a']],'exact static archive recipe')
 actual_archive=[shlex.split(x) for x in lines if x.startswith(ar+' ') or x.startswith(ranlib+' ')]
 need(actual_archive==archive_links,'exact complete actual archive invocation inventory and order')
 return actual,linked,archive_links
def links(mode,compiler,ar,ranlib,out):
 status(out,'configure-pipe-status.txt')
 actual,linked,archive_links=recipe_evidence(mode,compiler,ar,ranlib,out)
 build=Path('build')
 archive=build/'libtriplebit_core.a';members=subprocess.check_output([ar,'t',str(archive)]).decode().splitlines()
 need(members==[Path(p).name+'.o' for p in CORE] and len(set(members))==21,'exact actual archive members')
 objects={}
 for f,m in zip(CORE,members):
  b=(build/'CMakeFiles/triplebit_core.dir'/(f+'.o')).read_bytes()
  need(b==subprocess.check_output([ar,'p',str(archive),m]),'exact archive/object bytes')
  objects[f]={'bytes':len(b),'sha256':SHA(b),'member':m}
 (out/'actual-build.json').write_text(json.dumps({'actual_recipes':actual,'actual_links':linked,'archive_recipe':archive_links,'objects':objects,'archive_sha256':SHA(archive.read_bytes())},sort_keys=True)+'\n')
def outputs(mode,out):
 status(out,'ctest-pipe-status.txt');names=[t['name'] for t in json.loads((out/'ctest-inventory.json').read_text())['tests']]
 need(names==TEST_INVENTORY,'exact ordered configured CTest names')
 expected=selected(mode)
 cases=ET.parse(out/'ctest.junit.xml').findall('.//testcase');need(len(cases)==len(expected) and {c.attrib['name'] for c in cases}==expected,'exact selected JUnit')
 for c in cases:need(c.attrib.get('status')=='run' and not any(c.find(k) is not None for k in ('failure','error','skipped')),'actual JUnit successful')
 log=(out/'last-test.log').read_text();header=re.compile(r'^(\d+)/(\d+) Testing: ([A-Za-z0-9_]+)\n\1/\2 Test: \3\n',re.M)
 headers=list(header.finditer(log));need(len(headers)==len(expected),'complete raw LastTest framing')
 observed={}
 for i,h in enumerate(headers):
  idx,total,name=h.groups()
  need(name in expected and name not in observed and int(total)==75 and int(idx)==names.index(name)+1 and (i==0 or int(idx)>int(headers[i-1][1])),'exact ordered LastTest registry index')
  section=log[h.end():headers[i+1].start() if i+1<len(headers) else len(log)]
  start='Output:\n'+'-'*58+'\n';need(section.count(start)==1,'LastTest output marker')
  body=section.split(start,1)[1]
  end=re.compile(r'^<end of output>\nTest time =\s+\d+(?:\.\d+)? sec\n'+'-'*58+r'\nTest Passed\.\n"'+re.escape(name)+r'" end time:',re.M)
  matches=list(end.finditer(body));need(len(matches)==1,'complete LastTest pass boundary')
  observed[name]=body[:matches[0].start()].splitlines()
 need(set(observed)==expected,'exact raw named cases')
 for name in expected-{'tipf_reference_exact'}:need(observed[name]==[OTHER[name]],'exact prior witness '+name)
 actual=observed['tipf_reference_exact'];measurements=[];owner_rows=[];read_rows=[];q3_rows=[];bv_rows=[];pbp_rows=[]
 if mode=='off':need(actual==[PREPARED,REFERENCE],'exact OFF no APC witness')
 else:
  if mode in ('pool','san'):
   need(len(actual)==16,'exact PBP plus all inherited markers')
   match=re.fullmatch(r'APC_PAYLOAD_POOL_REFERENCE ((?:[0-9]+ ){23}[0-9]+) private raw slab primitive only; no codec, owner quota or timing',actual[-2])
   need(match is not None,'exact PBP primitive witness syntax')
   vals=list(map(int,match[1].split()));page,slab,mapped=vals[:3]
   want=[5,7,6,1,1,2,1,1,1,1,1,4,9,1,1,1,1,1,1,1,1]
   need(page in (4096,8192,16384,32768,65536) and slab==(10*1024*1024+2*16*1024)//page*page and mapped==2*slab<=21037056 and vals[3:]==want,'exact actual page-floor, RO/RW/noexec, bounded primitive/epoch/quarantine/cleanup witnesses')
   pbp_rows.append(vals)
   actual=actual[:-2]+actual[-1:]
  if mode in ('bridge','pool','san'):
   need(len(actual)==15,'exact BV1 plus all inherited markers')
   expected_bv=[[0,0,1,2,3,3,9,12,2,3,1,10009,10009,10009,3,2,3,24,3,1,5,1,1],[1,1,1,2,3,3,9,12,2,3,1,10009,10009,10009,3,2,3,24,3,1,5,1,1]]
   for line,want in zip(actual[-3:-1],expected_bv):
    match=re.fullmatch(r'APC_VERSION_BRIDGE_REFERENCE ((?:[0-9]+ ){22}[0-9]+) private strict Version reference only; no production or timing',line)
    need(match is not None and list(map(int,match[1].split()))==want,'exact BV1 strict Version overlap/refusal/retirement/lease/credit/pin witness')
    bv_rows.append(want)
   actual=actual[:-3]+actual[-1:]
  if mode in ('q3','bridge','pool','san'):
   need(len(actual)==13,'exact Q3 plus all inherited marker rows')
   expected_q3=[[0,0,1,3,1,2,10009,10009,10009,3,12,3,2],[1,1,1,3,1,2,10009,10009,10009,3,12,3,2]]
   for line,want in zip(actual[-3:-1],expected_q3):
    match=re.fullmatch(r'APC_CONCURRENT_READ_REFERENCE ((?:[0-9]+ ){12}[0-9]+) private reader and two-caller reference only; no production or timing',line)
    need(match is not None and list(map(int,match[1].split()))==want,'exact private Q3 actual overlap/root custody/ASK/expiry/cancel witness')
    q3_rows.append(want)
   actual=actual[:-3]+actual[-1:]
  if mode in ('reader','q3','bridge','pool','san'):
   need(len(actual)==11,'exact reader plus inherited marker count')
   expected_read=[
    [0,0,0,5,480,767234,45358,767234,840,160,60,65,5,1,1],
    [1,0,0,5,480,767238,45354,767238,840,160,60,65,5,1,1],
    [0,1,1,5,480,767184,45350,767184,840,160,60,65,5,1,1]]
   for index,want in zip((1,3,5),expected_read):
    match=re.fullmatch(r'APC_READ_REFERENCE ((?:[0-9]+ ){14}[0-9]+) private serial read only; no concurrent reader or timing',actual[index])
    need(match is not None and list(map(int,match[1].split()))==want,'exact independent lexical fixture binding/batch/metadata/limit receipt')
    read_rows.append(want)
   actual=[line for index,line in enumerate(actual) if index not in (1,3,5)]
  need(len(actual)==8 and actual[0]==PREPARED and actual[-1]==REFERENCE and actual[4]=='APC_FRAME_BOUNDARY 256 773 257 4 10009 serial correctness only','exact original and boundary witnesses')
  for line,want in zip(actual[1:4],[(0,0,0,2,8192,5,46,49997,49995,1),(1,0,0,2,8192,5,46,49997,49995,3),(0,1,1,2,8192,5,46,49998,50000,1)]):
   match=re.fullmatch(r'APC_REFERENCE ((?:[0-9]+ ){13}[0-9]+) serial correctness only; no owner or physical memory measurement',line);need(match is not None,'exact APC receipt syntax')
   v=list(map(int,match[1].split()))
   need(tuple(v[:10])==want and all(0<x<=1024*1024 for x in v[10:12]) and all(32768<=x<=1024*1024 for x in v[12:]),'exact APC root/identity/tombstone/capacity receipts')
   measurements.append({'geometry':v[:10],'retained_payload_capacity_including_fixed_header':v[10:12],'row_scratch_capacity':v[12:]})
  if mode in ('owner','reader','q3','bridge','pool','san'):
   for line,want in zip(actual[5:7],[(0,0,1,2,0,3,249,21037056,12,12,2,3,5),(1,1,1,2,1,3,249,21037056,12,12,2,3,5)]):
    match=re.fullmatch(r'APC_OWNER_REFERENCE ((?:[0-9]+ ){12}[0-9]+) private two-caller reference only; no production or timing',line)
    need(match is not None and tuple(map(int,match[1].split()))==want,'exact actual private two-caller order/overlap/credits/refusals/reclamation')
    owner_rows.append(list(want))
 return measurements,owner_rows,read_rows,q3_rows,bv_rows,pbp_rows
def receipt(mode,out):
 need((out/'scope.txt').read_text()==SCOPE+'\n','actual scope and previous owner HOLD')
 samples,owner_rows,read_rows,q3_rows,bv_rows,pbp_rows=outputs(mode,out)
 resource=(out/'resource.txt').read_text();rss=re.findall(r'^\s*Maximum resident set size \(kbytes\): (\d+)\s*$',resource,re.M);status_=re.findall(r'^\s*Exit status: (\d+)\s*$',resource,re.M)
 need(len(rss)==1 and int(rss[0])>0 and status_==['0'],'actual individual process high-water witness')
 limits=(out/'actual-process-limits.txt').read_text()
 need(bool(re.search(r'^Max address space +268435456 +1073741824 +bytes',limits,re.M)) if mode!='san' else bool(re.search(r'^Max address space +unlimited +unlimited +bytes',limits,re.M)),'exact prior actual AS policy')
 need(re.search(r'^Max stack size +16777216 +unlimited +bytes',limits,re.M) is not None,'exact original process stack limit')
 allocator=(out/'allocator-policy.txt').read_text().splitlines()
 need(allocator[:-1]==[k+'=unset' for k in ALLOCATOR_KNOBS]+['stack_kib=16384'],'no allocator tuning and exact original stack admission')
 need(len(allocator)==len(ALLOCATOR_KNOBS)+2 and re.fullmatch(r'glibc=glibc [0-9]+\.[0-9]+',allocator[-1]) is not None,'actual allocator family/version witness')
 cmd=re.findall(r'^\s*Command being timed: "(.*)"$',resource,re.M)
 prefix='ctest --test-dir build ' if mode=='san' else 'prlimit --as=268435456:1073741824 -- ctest --test-dir build '
 pattern='^(tipf_reference_exact|frozen_dictionary_generations)$' if mode=='san' else '^(tipf_reference_exact|memory_session_generations|frozen_dictionary_generations)$'
 need(len(cmd)==1 and cmd[0].startswith(prefix) and cmd[0].endswith('--parallel 1 -R '+pattern),'actual native command resource and exact selection')
 (out/'receipt.json').write_text(json.dumps({'mode':mode,'exact_tests':sorted(selected(mode)),'inventory':75,'apc_serial_reference':samples,'private_owner_reference':owner_rows,'private_serial_read_reference':read_rows,'actual_private_thread_overlap':mode in ('owner','reader','q3','bridge','pool','san'),'private_q3_reference':q3_rows,'private_strict_version_bridge_reference':bv_rows,'private_raw_payload_pool_reference':pbp_rows,'pool_codec_integrated':False,'pool_actual_owner_integrated':False,'distinct_input_refusal':'NOT_EXERCISED_UNREACHABLE_FIXED_FIXTURE_BUDGET','hard_physical_quota':False,'actual_concurrent_reader':mode in ('q3','bridge','pool','san'),'production_concurrent_reader':False,'boundary_pass':mode!='off','last_test_sha256':SHA((out/'last-test.log').read_bytes()),'observed_max_single_process_rss_kib':int(rss[0]),'physical_memory_measurement':False,'aggregate_rss':None,'timing':False,'production_concurrency':False,'production_owner_publication':False,'all_or_none_pair_rollback_claim':False,'stock_memory_generation_owner':'NOT_RETESTED_HOLD_PRIOR_52814169675','prior_reference_overall':'HOLD','protected_runtime_qualified':False,'full_test_suite':False},sort_keys=True)+'\n')
if __name__=='__main__':
 p=argparse.ArgumentParser();sub=p.add_subparsers(dest='action',required=True)
 q=sub.add_parser('source');q.add_argument('--pins',required=True)
 for action in ('abi','links','receipt'):
  q=sub.add_parser(action);q.add_argument('mode',choices=('off','owner','reader','q3','bridge','pool','san'));q.add_argument('out',type=Path)
  if action!='receipt':q.add_argument('compiler')
  if action=='links':q.add_argument('ar');q.add_argument('ranlib')
 a=p.parse_args()
 if a.action=='source':source(json.loads(a.pins))
 elif a.action=='abi':abi(a.mode,a.compiler,a.out)
 elif a.action=='links':links(a.mode,a.compiler,a.ar,a.ranlib,a.out)
 else:receipt(a.mode,a.out)
