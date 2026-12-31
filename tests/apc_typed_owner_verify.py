"""Exact private APC standalone typed block traversal, no Store/Owner quota or timing."""
from pathlib import Path
import argparse,hashlib,json,re,shlex,subprocess,xml.etree.ElementTree as ET
TU_INVENTORY=[['src/retrieval/hybrid.cpp', 'CMakeFiles/triplebit_core.dir/src/retrieval/hybrid.cpp.o'], ['src/retrieval/text.cpp', 'CMakeFiles/triplebit_core.dir/src/retrieval/text.cpp.o'], ['src/retrieval/vector.cpp', 'CMakeFiles/triplebit_core.dir/src/retrieval/vector.cpp.o'], ['src/rdf/regex.cpp', 'CMakeFiles/triplebit_core.dir/src/rdf/regex.cpp.o'], ['src/rdf/digest.cpp', 'CMakeFiles/triplebit_core.dir/src/rdf/digest.cpp.o'], ['src/rdf/rdf_value.cpp', 'CMakeFiles/triplebit_core.dir/src/rdf/rdf_value.cpp.o'], ['src/rdf/shacl.cpp', 'CMakeFiles/triplebit_core.dir/src/rdf/shacl.cpp.o'], ['src/sparql/syntax.cpp', 'CMakeFiles/triplebit_core.dir/src/sparql/syntax.cpp.o'], ['src/sparql/sparql_update.cpp', 'CMakeFiles/triplebit_core.dir/src/sparql/sparql_update.cpp.o'], ['src/query/algebra.cpp', 'CMakeFiles/triplebit_core.dir/src/query/algebra.cpp.o'], ['src/query/execution.cpp', 'CMakeFiles/triplebit_core.dir/src/query/execution.cpp.o'], ['src/query/explore.cpp', 'CMakeFiles/triplebit_core.dir/src/query/explore.cpp.o'], ['src/query/parallel/parallel_scan.cpp', 'CMakeFiles/triplebit_core.dir/src/query/parallel/parallel_scan.cpp.o'], ['src/query/parallel/query_workers.cpp', 'CMakeFiles/triplebit_core.dir/src/query/parallel/query_workers.cpp.o'], ['src/storage/storage.cpp', 'CMakeFiles/triplebit_core.dir/src/storage/storage.cpp.o'], ['src/storage/wal_changes.cpp', 'CMakeFiles/triplebit_core.dir/src/storage/wal_changes.cpp.o'], ['src/storage/wal_dictionary.cpp', 'CMakeFiles/triplebit_core.dir/src/storage/wal_dictionary.cpp.o'], ['src/storage/scan.cpp', 'CMakeFiles/triplebit_core.dir/src/storage/scan.cpp.o'], ['src/storage/snapshot.cpp', 'CMakeFiles/triplebit_core.dir/src/storage/snapshot.cpp.o'], ['src/storage/dataset_backup.cpp', 'CMakeFiles/triplebit_core.dir/src/storage/dataset_backup.cpp.o'], ['src/storage/dataset_vacuum.cpp', 'CMakeFiles/triplebit_core.dir/src/storage/dataset_vacuum.cpp.o'], ['src/cli/main.cpp', 'CMakeFiles/triplebit.dir/src/cli/main.cpp.o'], ['experiments/memory/worker.cpp', 'CMakeFiles/memory_worker.dir/experiments/memory/worker.cpp.o'], ['experiments/memory/memory_adjacency.cpp', 'CMakeFiles/memory_worker.dir/experiments/memory/memory_adjacency.cpp.o'], ['tests/worker_deadline.cpp', 'CMakeFiles/triplebit_worker_deadline_test.dir/tests/worker_deadline.cpp.o'], ['tests/memory_session.cpp', 'CMakeFiles/triplebit_memory_session_test.dir/tests/memory_session.cpp.o'], ['tests/memory_generation.cpp', 'CMakeFiles/triplebit_memory_generation_test.dir/tests/memory_generation.cpp.o'], ['tests/tipf_reference.cpp', 'CMakeFiles/triplebit_tipf_reference_test.dir/tests/tipf_reference.cpp.o'], ['tests/frozen_dictionary.cpp', 'CMakeFiles/triplebit_frozen_dictionary_test.dir/tests/frozen_dictionary.cpp.o'], ['tests/receipt_policy.cpp', 'CMakeFiles/triplebit_receipt_policy_test.dir/tests/receipt_policy.cpp.o'], ['tests/receipt_page.cpp', 'CMakeFiles/triplebit_receipt_page_test.dir/tests/receipt_page.cpp.o'], ['tests/receipt_archive.cpp', 'CMakeFiles/triplebit_receipt_archive_test.dir/tests/receipt_archive.cpp.o'], ['tests/dataset_create_atomic.cpp', 'CMakeFiles/triplebit_dataset_create_atomic_test.dir/tests/dataset_create_atomic.cpp.o'], ['tests/receipt_rotation.cpp', 'CMakeFiles/triplebit_receipt_rotation_test.dir/tests/receipt_rotation.cpp.o'], ['tests/receipt_cold_vacuum.cpp', 'CMakeFiles/triplebit_receipt_cold_vacuum_test.dir/tests/receipt_cold_vacuum.cpp.o'], ['tests/benchmark_receipt_preflight.cpp', 'CMakeFiles/triplebit_receipt_preflight_bench.dir/tests/benchmark_receipt_preflight.cpp.o'], ['tests/benchmark_receipt_capacity.cpp', 'CMakeFiles/triplebit_receipt_capacity_bench.dir/tests/benchmark_receipt_capacity.cpp.o'], ['tests/benchmark_cold_receipts.cpp', 'CMakeFiles/triplebit_cold_receipt_bench.dir/tests/benchmark_cold_receipts.cpp.o'], ['tests/vacuum_prepare.cpp', 'CMakeFiles/triplebit_vacuum_prepare.dir/tests/vacuum_prepare.cpp.o'], ['tests/overlay_estimates.cpp', 'CMakeFiles/triplebit_overlay_estimates_test.dir/tests/overlay_estimates.cpp.o'], ['tests/checked_cursor_interior.cpp', 'CMakeFiles/triplebit_checked_cursor_interior_test.dir/tests/checked_cursor_interior.cpp.o'], ['tests/exact_pair_replay.cpp', 'CMakeFiles/triplebit_exact_pair_replay_test.dir/tests/exact_pair_replay.cpp.o'], ['tests/eager_factorized_star.cpp', 'CMakeFiles/triplebit_eager_factorized_star_test.dir/tests/eager_factorized_star.cpp.o'], ['tests/swar_decode.cpp', 'CMakeFiles/triplebit_swar_decode_test.dir/tests/swar_decode.cpp.o'], ['tests/swar_decode.cpp', 'CMakeFiles/triplebit_swar_decode_scalar_test.dir/tests/swar_decode.cpp.o'], ['src/storage/storage.cpp', 'CMakeFiles/triplebit_swar_decode_scalar_test.dir/src/storage/storage.cpp.o'], ['tests/engine.cpp', 'CMakeFiles/triplebit_tests.dir/tests/engine.cpp.o'], ['tests/managed_recovery_rounds.cpp', 'CMakeFiles/triplebit_recovery_rounds.dir/tests/managed_recovery_rounds.cpp.o'], ['tests/managed_backup_soak.cpp', 'CMakeFiles/triplebit_managed_backup_soak.dir/tests/managed_backup_soak.cpp.o'], ['tests/managed_wal_overlap_fault.cpp', 'CMakeFiles/triplebit_late_enospc.dir/tests/managed_wal_overlap_fault.cpp.o'], ['tests/p2_managed_contention.cpp', 'CMakeFiles/triplebit_contention.dir/tests/p2_managed_contention.cpp.o'], ['tests/p2_recorded_write_phases.cpp', 'CMakeFiles/triplebit_recorded_write_phases.dir/tests/p2_recorded_write_phases.cpp.o'], ['tests/personalized_rank.cpp', 'CMakeFiles/triplebit_personalized_rank_test.dir/tests/personalized_rank.cpp.o'], ['tests/embedded_graph_write_admission.cpp', 'CMakeFiles/triplebit_embedded_admission.dir/tests/embedded_graph_write_admission.cpp.o'], ['tests/lubm_scale.cpp', 'CMakeFiles/lubm_scale.dir/tests/lubm_scale.cpp.o'], ['tests/post_publish_fsync_fault.cpp', 'CMakeFiles/triplebit_post_publish_fsync_fault.dir/tests/post_publish_fsync_fault.cpp.o'], ['experiments/memory/probe.cpp', 'CMakeFiles/memory_probe.dir/experiments/memory/probe.cpp.o'], ['experiments/memory/memory_adjacency.cpp', 'CMakeFiles/memory_probe.dir/experiments/memory/memory_adjacency.cpp.o'], ['tests/benchmark.cpp', 'CMakeFiles/triplebit_bench.dir/tests/benchmark.cpp.o'], ['tests/parallel_matrix.cpp', 'CMakeFiles/triplebit_parallel_bench.dir/tests/parallel_matrix.cpp.o'], ['tests/benchmark_vectors.cpp', 'CMakeFiles/triplebit_vector_bench.dir/tests/benchmark_vectors.cpp.o'], ['tests/benchmark_retrieval.cpp', 'CMakeFiles/triplebit_retrieval_bench.dir/tests/benchmark_retrieval.cpp.o'], ['tests/benchmark_eager_metadata_counts.cpp', 'CMakeFiles/triplebit_eager_count_bench.dir/tests/benchmark_eager_metadata_counts.cpp.o']]
TEST_INVENTORY=['worker_deadline', 'memory_session_generations', 'memory_generation_owner', 'memory_session_protocol', 'tipf_reference_exact', 'frozen_dictionary_generations', 'receipt_policy', 'receipt_page', 'receipt_archive', 'dataset_create_atomic', 'receipt_rotation', 'receipt_cold_vacuum', 'managed_vacuum_prepare', 'overlay_estimates', 'checked_cursor_interior', 'exact_pair_replay', 'eager_factorized_star', 'swar_decode_default', 'swar_decode_scalar', 'engine', 'managed_recovery_rounds', 'managed_contention', 'managed_write_admission', 'recorded_write_phases', 'recorded_write_phases_paged', 'recorded_write_phases_collision', 'personalized_rank', 'embedded_graph_write_admission', 'lubm_scale_correctness', 'recorded_storage_reserve', 'receipt_identity_verify', 'catalog_identity_verify', 'blank_namespace_verify', 'static_verify', 'static_backup_verify', 'static_copy_verify', 'live_wal_verify', 'checkpoint_buffered_wal', 'checkpoint_spill_order', 'vacuum_verify', 'runtime_multibgp_reference', 'personalized_rank_cli', 'personalized_rank_http', 'sum_error_semantics', 'sum_error_http', 'avg_error_semantics', 'avg_error_http', 'iri_percent_lexical', 'sequence_zero_length_domain', 'audit_rollover', 'command_surface', 'post_publish_fsync', 'update_preview_limit', 'guarded_recorded_limit', 'guarded_write_process', 'recorded_append_http', 'recorded_append_sdk', 'explain_sdk', 'supply_chain_demo', 'supply_chain_query_only', 'disk_term_pages', 'partial_group_counts', 'managed_join_degree_cache', 'managed_wal_selectivity', 'local_recovery_report_json', 'managed_http_transport_accounting', 'managed_http_mixed_workload', 'managed_http_fixed_load', 'managed_http_maintenance_recovery', 'managed_http_wal_matched_load', 'memory_http_worker_test', 'memory_version_switch_test', 'memory_named_graph_test', 'memory_predicate_subset_test', 'memory_metrics_test']
BASE='35f8a2a2c8bf41b998d2e2ba388d20db09b773de'
TREE='2be37dc9c609a9e700b3e346d993672c1b1b1218'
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
CODEC='-DTRIPLEBIT_PRIVATE_MEMORY_APC_BLOCK_CODEC_REFERENCE=1'
VIEW='-DTRIPLEBIT_PRIVATE_MEMORY_APC_BLOCK_VIEW_REFERENCE=1'
RESIDENT='-DTRIPLEBIT_PRIVATE_MEMORY_APC_RESIDENT_BLOCK_VIEW_REFERENCE=1'
TYPED_OWNER='-DTRIPLEBIT_PRIVATE_MEMORY_APC_TYPED_OWNER_REFERENCE=1'
VIEW_MACRO=TYPED_OWNER[2:-2]
ALLOCATOR_KNOBS=('MALLOC_ARENA_MAX','MALLOC_ARENA_TEST','MALLOC_MMAP_THRESHOLD_','MALLOC_MMAP_MAX_','MALLOC_TRIM_THRESHOLD_','MALLOC_TOP_PAD_','MALLOC_PERTURB_','MALLOC_CHECK_','GLIBC_TUNABLES')
SCOPE="Stock memory_generation_owner: NOT_RETESTED; prior run 52814169675 remains HOLD. Prior APC BV1 scoped17, PBP primitive scoped20, phases2a/2b/2c scoped8 each actual PASS; private actual typed MemoryGenerationOwner finite two-patch same-graph burst only, no public Store/Owner/query route, sustained throughput, production publication/timing/aggregate RSS or hard owner physical quota; fixed BV1 input refusal NOT_EXERCISED independently. First typed Owner run 52872965776 OFF actual PASS, ON/SAN HOLD at inherited active-view alias fixture; new correction only those missing modes. Active-view correction run 52874418120 SAN actual private finite burst PASS, ON HOLD at masked peer barrier; Release-only first concrete cause diagnostic, not a performance or repeat qualification."
PREPARED='TIPF_PREPARED exact identity, consumed request, post-parse cancellation/fault, serial payload; no owner'
REFERENCE='TIPF_REFERENCE exact two orders, encoded payload, old RDF, rejection/fault controls; serial reference only'
OTHER={'memory_session_generations':'PASS pinned immutable old/new/no-op/unsupported/cancelled generations and directional postings','frozen_dictionary_generations':'PASS frozen dictionary threshold, exact retained generations, novel fallback, blank, endpoint delta, block pair and durable roundtrip'}
SHA=lambda b:hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()
def need(ok,why):
 if not ok:raise RuntimeError('HOLD: '+why)
def git(*args):return subprocess.check_output(['git',*args])
def off_inverse(raw):
 stack=[];out=[]
 for line in raw.splitlines(keepends=True):
  s=line.strip()
  if re.match(rb'#\s*(if|ifdef|ifndef)\b',s):
   own=s in (b'#ifdef '+VIEW_MACRO.encode(),b'#ifndef '+VIEW_MACRO.encode())
   stack.append([own,s.startswith(b'#ifndef') if own else True])
   if not own and all(active for own,active in stack if own):out.append(line)
  elif s==b'#else':
   need(bool(stack),'balanced OFF inverse else')
   if stack[-1][0]:stack[-1][1]=not stack[-1][1]
   elif all(active for own,active in stack if own):out.append(line)
  elif s==b'#endif':
   need(bool(stack),'balanced OFF inverse endif')
   own,active=stack.pop()
   if not own and all(a for q,a in stack if q):out.append(line)
  elif all(active for own,active in stack if own):out.append(line)
 need(not stack,'balanced OFF inverse')
 return b''.join(out)
def source(pins):
 need(git('show','-s','--format=%P','HEAD').decode().strip()==BASE,'exact sole parent')
 need(git('rev-parse','HEAD^^{tree}').decode().strip()==TREE,'exact parent tree')
 subprocess.run(['git','diff','--check','HEAD^','HEAD'],check=True)
 changed=set(git('diff','--name-only','--no-renames','HEAD^','HEAD').decode().splitlines())
 need(changed==set([".github/workflows/apc-pbp-typed-owner-first-error-diagnostic.yml",".github/workflows/ci.yml","tests/apc_resident_block_view_trial.hpp","tests/apc_typed_owner_verify.py"]),'exact first concrete diagnostic plus three validation paths')
 need(set(pins)==set([".github/workflows/ci.yml","CMakeLists.txt","include/triplebit.hpp","src/sparql/sparql_update.cpp","src/storage/apc_block_codec_reference.hpp","src/storage/apc_block_view_range.hpp","src/storage/apc_owner_reference.hpp","src/storage/graph.hpp","src/storage/memory_generation.hpp","src/storage/memory_session.hpp","src/storage/scan.cpp","src/storage/snapshot.cpp","src/storage/storage.cpp","tests/apc_block_codec_trial.hpp","tests/apc_block_view_trial.hpp","tests/apc_payload_pool_reference.hpp","tests/apc_payload_pool_trial.hpp","tests/apc_resident_block_view_trial.hpp","tests/tipf_reference.cpp"]) and all(re.fullmatch('[0-9a-f]{40}',h) for h in pins.values()),'exact complete source pin inventory')
 for p,h in pins.items():need(blob(Path(p).read_bytes())==h,'exact source blob '+p)
 old=git('show','HEAD^:.github/workflows/ci.yml')
 marker=b'validation/apc-pbp-typed-owner-active-view-fix-20261231]'
 need(old.count(marker)==1 and old.replace(marker,b'validation/apc-pbp-typed-owner-active-view-fix-20261231, validation/apc-pbp-typed-owner-first-error-diagnostic-20261231]',1)==Path('.github/workflows/ci.yml').read_bytes(),'exact stock CI exclusion only')
 name='tests/apc_resident_block_view_trial.hpp'
 prior=git('show','HEAD^:'+name)
 corrected=Path(name).read_bytes()
 for before,after in [["            std::array<std::exception_ptr,3> errors{};\n            const auto fail=[&](unsigned i){std::lock_guard lock(mu);errors[i]=std::current_exception();abort=true;cv.notify_all();};\n            const auto wait=[&](std::unique_lock<std::mutex>& lock,auto pred){\n                if(!cv.wait_for(lock,std::chrono::seconds(10),[&]{return abort||pred();})||abort)\n                    throw std::runtime_error(\"APC typed owner barrier aborted\");\n            };","            std::array<std::exception_ptr,3> errors{};\n            std::exception_ptr first_concrete;\n            unsigned first_actor=3;const char* first_stage=nullptr;\n            const auto fail=[&](unsigned i,const char* stage){\n                const auto error=std::current_exception();bool peer=false;\n                try{std::rethrow_exception(error);}catch(const std::runtime_error& e){\n                    peer=std::string_view(e.what())==\"APC typed owner peer aborted\";\n                }catch(...){}\n                std::lock_guard lock(mu);errors[i]=error;\n                if(!peer&&!first_concrete){first_concrete=error;first_actor=i;first_stage=stage;}\n                abort=true;cv.notify_all();\n            };\n            const auto wait=[&](std::unique_lock<std::mutex>& lock,auto pred){\n                if(!cv.wait_for(lock,std::chrono::seconds(10),[&]{return abort||pred();}))\n                    throw std::runtime_error(\"APC typed owner barrier timeout\");\n                if(abort)throw std::runtime_error(\"APC typed owner peer aborted\");\n            };"],["            std::jthread reader([&]{\n                try{","            std::jthread reader([&]{\n                const char* stage=\"reader-open\";\n                try{"],["                    {std::unique_lock lock(mu);held=true;cv.notify_all();wait(lock,[&]{return finish;});}\n                    while(cursor.next(row))","                    stage=\"reader-wait\";\n                    {std::unique_lock lock(mu);held=true;cv.notify_all();wait(lock,[&]{return finish;});}\n                    stage=\"reader-drain\";\n                    while(cursor.next(row))"],["                }catch(...){fail(2);}\n            });","                }catch(...){fail(2,stage);}\n            });"],["                    const auto worker=[&](unsigned i){\n                        try{","                    const auto worker=[&](unsigned i){\n                        const char* stage=\"writer-build\";\n                        try{"],["                            candidates[i]=owner_build(*owner,ticket,anchor,pool,{});\n                            {std::unique_lock lock(mu);ready[i]=true;cv.notify_all();wait(lock,[&]{return ready[0]&&ready[1]&&(i==winner||won);});}\n                            if(i==winner){","                            candidates[i]=owner_build(*owner,ticket,anchor,pool,{});\n                            stage=\"writer-wait\";\n                            {std::unique_lock lock(mu);ready[i]=true;cv.notify_all();wait(lock,[&]{return ready[0]&&ready[1]&&(i==winner||won);});}\n                            stage=\"writer-publish\";\n                            if(i==winner){"],["                                need(stale[i],\"APC typed stale before cancellation\");owner->bridge_retire(ticket);\n                            }\n                        }catch(...){fail(i);}","                                need(stale[i],\"APC typed stale before cancellation\");stage=\"writer-retire\";owner->bridge_retire(ticket);\n                            }\n                        }catch(...){fail(i,stage);}"],["                    for(unsigned i:{winner,loser})if(errors[i])std::rethrow_exception(errors[i]);","                    {std::exception_ptr error;{std::lock_guard lock(mu);error=first_concrete;}if(error)std::rethrow_exception(error);}\n                    for(unsigned i:{winner,loser})if(errors[i])std::rethrow_exception(errors[i]);"],["            }catch(...){\n                {std::lock_guard lock(mu);abort=true;cv.notify_all();}\n                if(reader.joinable())reader.join();throw;\n            }","            }catch(...){\n                const auto own=std::current_exception();\n                {std::lock_guard lock(mu);abort=true;cv.notify_all();}\n                if(reader.joinable())reader.join();\n                std::exception_ptr error;unsigned actor=3;const char* stage=nullptr;\n                {std::lock_guard lock(mu);error=first_concrete;actor=first_actor;stage=first_stage;}\n                if(error){\n                    std::cerr<<\"APC_TYPED_OWNER_FIRST_CONCRETE \"<<actor<<' '<<stage<<'\\n';\n                    std::rethrow_exception(error);\n                }\n                std::rethrow_exception(own);\n            }"]]:
  before=before.encode();after=after.encode()
  need(prior.count(before)==1,'exact diagnostic old source')
  prior=prior.replace(before,after,1)
 need(prior==corrected,'exact fixture first-concrete diagnostic only')
 need(off_inverse(corrected)==git('show','HEAD^^^:'+name),'exact original phase2c lexical OFF inverse')
def selected(mode):return set(TEST_TARGETS)-({'memory_session_generations'} if mode=='san' else set())
def defs(mode,compile,scalar=False):
 need(mode in ('off','on','san'),'exact codec mode')
 v=set(STACK)|{APC,OWNER,READ,Q3,BV,PBP,CODEC,VIEW,RESIDENT}
 if mode!='off':v.add(TYPED_OWNER)
 if compile:v|=TIPF
 if scalar:v.add('-DTRIPLEBIT_FORCE_SCALAR_ID_DECODE=1')
 return v
# Exact prior actual PBP flags, in the original CMake order. No loose
# macro prefix filter, arbitrary response file, linker flag or wrapper.
ORDERED_STACK=['-DTRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY=1','-DTRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION=1','-DTRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA=1',APC,OWNER,READ,Q3,BV,PBP]
INCLUDE_ONLY={'lubm_scale','triplebit','triplebit_bench','triplebit_checked_cursor_interior_test','triplebit_eager_count_bench','triplebit_eager_factorized_star_test','triplebit_embedded_admission','triplebit_exact_pair_replay_test','triplebit_parallel_bench','triplebit_receipt_capacity_bench','triplebit_receipt_preflight_bench','triplebit_retrieval_bench','triplebit_vacuum_prepare','triplebit_vector_bench'}
TARGET_ORDER=['triplebit_tipf_reference_test','triplebit_frozen_dictionary_test','triplebit_memory_session_test']
AR='/usr/bin/x86_64-linux-gnu-ar'
RANLIB='/usr/bin/x86_64-linux-gnu-ranlib'
LIBS=['/usr/lib/x86_64-linux-gnu/libpcre2-8.so','/usr/lib/x86_64-linux-gnu/libcrypto.so']
def feature_flags(mode):
 need(mode in ('off','on','san'),'exact mode')
 return ORDERED_STACK+[CODEC,VIEW,RESIDENT]+([TYPED_OWNER] if mode!='off' else [])
def compile_options(mode):
 return ['-fsanitize=address,undefined','-fno-omit-frame-pointer','-g'] if mode=='san' else ['-O3','-DNDEBUG']
def expected_compile(source,obj,root,mode,compiler):
 target=obj.split('.dir/',1)[0].split('/')[-1]
 fault=target=='triplebit_post_publish_fsync_fault'
 scalar=target=='triplebit_swar_decode_scalar_test'
 includes=['include','src'] if target=='triplebit_core' else ['include'] if target in INCLUDE_ONLY else ['src'] if target=='triplebit_worker_deadline_test' else [] if fault else ['src','include']
 macros=(['-DTRIPLEBIT_FORCE_SCALAR_ID_DECODE=1'] if scalar else [])+['-DTRIPLEBIT_PRIVATE_MEMORY_TIPF_PREPARED=1','-DTRIPLEBIT_PRIVATE_MEMORY_TIPF_REFERENCE=1']+(['-Dtriplebit_post_publish_fsync_fault_EXPORTS'] if fault else [])
 return [compiler]+macros+['-I'+str(root/x) for x in includes]+feature_flags(mode)+compile_options(mode)+(['-fPIC'] if fault else ['-std=c++20'])+['-o',obj,'-c',str(root/source)]
def expected_link(t,mode,compiler):
 owned=[o for _,o in TU_INVENTORY if o.startswith('CMakeFiles/'+t+'.dir/')]
 need(len(owned)==1,'one exact target object')
 dep='--dependency-file=CMakeFiles/'+t+'.dir/link.d'
 opts=compile_options(mode)+(['-fsanitize=address,undefined','-Xlinker',dep] if mode=='san' else ['-Wl,'+dep])
 return [compiler]+feature_flags(mode)+opts+owned+['-o',t,'libtriplebit_core.a']+LIBS
def configured(mode,compiler,out):
 need(compiler==('/usr/bin/clang++' if mode=='san' else '/usr/bin/x86_64-linux-gnu-g++-13'),'exact prior literal compiler driver')
 rows=json.loads((out/'compile_commands.json').read_text());need(len(rows)==63,'actual configured TU count')
 dirs={x['directory'] for x in rows}
 need(len(dirs)==1,'one configured build directory')
 build=Path(next(iter(dirs)));need(build.is_absolute() and build.name=='build','exact absolute build root')
 root=build.parent; recipes={};actual=[]
 for row in rows:
  need(set(row)=={'directory','command','file','output'},'exact configured receipt schema')
  a=shlex.split(row['command']);o=row['output'];need(o not in recipes and a.count('-c')==a.count('-o')==1,'exact configured output uniqueness')
  f=str(Path(row['file']).relative_to(root))
  need(a==expected_compile(f,o,root,mode,compiler),'exact full configured command and macro/include/language inventory '+o)
  recipes[o]=a;actual.append([f,o])
 need(actual==TU_INVENTORY,'actual configured ordered source/output inventory')
 return recipes
def abi(mode,compiler,out):
 recipes=configured(mode,compiler,out)
 need(Path(json.loads((out/'compile_commands.json').read_text())[0]['directory']).parent==Path.cwd().resolve(),'actual configured checkout root')
 (out/'abi.json').write_text(json.dumps({'mode':mode,'tu_count':len(recipes),'core':CORE,'macros':sorted(defs(mode,True))},sort_keys=True)+'\n')
def status(out,name):need((out/name).read_bytes()==b'0\n0\n','actual pipeline status '+name)
def actual_kind(a,compiler):
    if not a:return None
    basename=Path(a[0]).name
    if a[0]==compiler or re.fullmatch(r'(?:[\w.-]+-)?(?:g\+\+|c\+\+|gcc|cc|clang\+\+|clang)(?:-\d+)?',basename):
        return 'driver'
    if re.fullmatch(r'(?:[\w.-]+-)?ar(?:-\d+)?',basename):return 'ar'
    if re.fullmatch(r'(?:[\w.-]+-)?ranlib(?:-\d+)?',basename):return 'ranlib'
    return None

def parse_build_log(log,compiler,build,targets,selected):
    # Closed grammar from the earlier actual Makefile logs. A line must be one
    # exact direct build recipe, an explicit orchestration production, or a
    # recognized progress/diagnostic production. No generic shell/wrapper or
    # "starts with comment" escape.
    assert Path(build).is_absolute() and Path(build).name=='build'
    root=str(Path(build).parent)
    cmake='/usr/local/bin/cmake'
    make='/usr/bin/gmake'
    allowed_targets=set(targets)|{'triplebit_core'}
    objects=set(selected)
    actual={'driver':[],'ar':[],'ranlib':[]}
    categories={}
    def marked(kind):
        categories[kind]=categories.get(kind,0)+1
    invocation=[cmake,'-E','env','VERBOSE=1',make,'-f','Makefile','-j2']+list(targets)
    orchestration={tuple([cmake,'-S'+root,'-B'+build,'--check-build-system','CMakeFiles/Makefile.cmake','0']),tuple([cmake,'-P','CMakeFiles/triplebit_core.dir/cmake_clean_target.cmake'])}
    for target in allowed_targets:
        stem='CMakeFiles/'+target+'.dir'
        orchestration.add(tuple([make,'-f','CMakeFiles/Makefile2',target]))
        orchestration.add(tuple([make,'-f','CMakeFiles/Makefile2',stem+'/all']))
        for suffix in ('depend','build'):
            orchestration.add(tuple([make,'-f',stem+'/build.make',stem+'/'+suffix]))
        orchestration.add(tuple(['cd',build,'&&',cmake,'-E','cmake_depends','Unix Makefiles',root,root,build,build,build+'/'+stem+'/DependInfo.cmake','--color=']))
        orchestration.add(tuple([cmake,'-E','cmake_link_script',stem+'/link.txt','--verbose=1']))
    warnings={
        'src/sparql/sparql_update.cpp':('ignoring attributes on template argument ‘int (*)(FILE*)’ [-Wignored-attributes]','std::unique_ptr<std::FILE, decltype(&std::fclose)> file_;'),
        'src/common/external_sort.hpp':('ignoring attributes on template argument ‘int (*)(FILE*)’ [-Wignored-attributes]','using File = std::unique_ptr<std::FILE, decltype(&std::fclose)>;'),
        'src/storage/scratch_index_file.hpp':('ignoring attributes on template argument ‘int (*)(FILE*)’ [-Wignored-attributes]','std::unique_ptr<std::FILE, decltype(&std::fclose)> file_{std::tmpfile(), &std::fclose};'),
        'src/storage/snapshot.cpp':('ignoring attributes on template argument ‘int (*)(FILE*)’ [-Wignored-attributes]','using File = std::unique_ptr<std::FILE, decltype(&std::fclose)>;'),
        'src/cli/main.cpp':('ignoring return value of ‘ssize_t write(int, const void*, size_t)’ declared with attribute ‘warn_unused_result’ [-Wunused-result]','(void)::write(STDERR_FILENO, line.data(), line.size());')}
    source_paths={x.split('.dir/',1)[1][:-2] for x in objects}|set(warnings)|{'src/query/dataset_merge.hpp'}
    pending=None
    directory_line='Change Dir: '+repr(build)
    for line in log:
        text=line.strip()
        if pending is not None:
            if pending[0]=='source':
                m=re.fullmatch(r'\s*([1-9][0-9]*) \| (.*)',line)
                assert m and int(m.group(1))==pending[1] and m.group(2).strip()==pending[2],('exact warning source excerpt',line)
                pending=('caret',);marked('diagnostic-source');continue
            assert re.fullmatch(r'\s*\| [ ~]*\^[ ~]*',line),('exact diagnostic caret',line)
            pending=None;marked('diagnostic-caret');continue
        if not text:marked('blank');continue
        if line==directory_line:marked('directory');continue
        if line.startswith('Run Build Command(s): '):
            assert shlex.split(line[len('Run Build Command(s): '):])==invocation
            marked('invocation');continue
        m=re.fullmatch(r'gmake\[([123])\]: (Entering|Leaving) directory \'([^\']+)\'',line)
        if m:
            assert m.group(3)==build;marked('make-directory');continue
        m=re.fullmatch(r"gmake\[3\]: Nothing to be done for 'CMakeFiles/([a-z0-9_]+)\.dir/build'\.",line)
        if m:
            assert m.group(1) in allowed_targets;marked('make-no-work');continue
        m=re.fullmatch(r'Dependencies file "([^"]+)" is newer than depends file "([^"]+)"\.',line)
        if m:
            obj=m.group(1)
            assert obj.endswith('.d') and obj[:-2] in objects
            stem=obj.split('.dir/',1)[0]+'.dir'
            assert m.group(2)==build+'/'+stem+'/compiler_depend.internal'
            marked('dependency-refresh');continue
        m=re.fullmatch(r'Consolidate compiler generated dependencies of target ([a-z0-9_]+)',line)
        if m:
            assert m.group(1) in allowed_targets;marked('dependency-consolidate');continue
        m=re.fullmatch(r'\[\s*(0|[1-9][0-9]{0,2})%\] (Building CXX object|Linking CXX static library|Linking CXX executable|Built target) (\S+)',line)
        if m:
            percent,kind,item=m.groups();assert int(percent)<=100
            if kind=='Building CXX object':assert item in objects
            elif kind=='Linking CXX static library':assert item=='libtriplebit_core.a'
            elif kind=='Linking CXX executable':assert item in targets
            else:assert item in allowed_targets
            marked('progress');continue
        m=re.fullmatch(r'(?:In file included from | +from )'+re.escape(root)+r'/([a-zA-Z0-9_./-]+):[1-9][0-9]*(?:[:,])',line)
        if m:
            assert m.group(1) in source_paths;marked('diagnostic-include');continue
        if line==root+'/src/cli/main.cpp: In function ‘void {anonymous}::maintenance_progress_line(const std::string&)’:':
            assert 'src/cli/main.cpp' in source_paths;marked('diagnostic-function');continue
        m=re.fullmatch(re.escape(root)+r'/([a-zA-Z0-9_./-]+):([1-9][0-9]*):[1-9][0-9]*: warning: (.+)',line)
        if m:
            path,lineno,message=m.groups()
            assert path in warnings and path in source_paths and message==warnings[path][0],('unknown warning',line)
            pending=('source',int(lineno),warnings[path][1]);marked('diagnostic-warning');continue
        # Anything below is command argv, not a textual diagnostic. Only the
        # exact audited orchestration forms or direct absolute recipes match.
        tokens=shlex.split(line)
        if tuple(tokens) in orchestration:marked('orchestration');continue
        if len(tokens)==5 and tokens[:4]==[cmake,'-E','cmake_progress_start',build+'/CMakeFiles']:
            assert re.fullmatch(r'0|[1-9][0-9]{0,2}',tokens[4]) and int(tokens[4])<=100
            marked('orchestration-progress');continue
        kind=actual_kind(tokens,compiler)
        assert kind is not None and tokens[0].startswith('/'),('unrecognized build log line',line)
        actual[kind].append(tokens);marked(kind)
    assert pending is None and categories.get('directory')==categories.get('invocation')==1
    assert sum(categories.values())==len(log)
    return actual,categories

def recipe_evidence(mode,compiler,ar,ranlib,out):
 need(__debug__,'closed grammar assertions enabled')
 status(out,'build-pipe-status.txt');recipes=configured(mode,compiler,out)
 need(ar==AR and ranlib==RANLIB,'exact actual resolved archive tool identities')
 targets=TARGET_ORDER if mode!='san' else TARGET_ORDER[:2]
 need(set(targets)=={TEST_TARGETS[n] for n in selected(mode)},'exact native target order and scope')
 expected={o for _,o in TU_INVENTORY if o.startswith('CMakeFiles/triplebit_core.dir/') or any(o.startswith('CMakeFiles/'+t+'.dir/') for t in targets)}
 need(len(expected)==21+len(targets),'exact selected actual TU inventory')
 lines=(out/'build.txt').read_text().splitlines()
 build=json.loads((out/'compile_commands.json').read_text())[0]['directory']
 parsed,grammar=parse_build_log(lines,compiler,build,targets,expected)
 need(len(parsed['driver'])==len(expected)+len(targets) and len(parsed['ar'])==len(parsed['ranlib'])==1,'complete classified actual driver/archive counts')
 actual={};linked={};used=[]
 for o in expected:
  matches=[a for a in parsed['driver'] if a.count('-o')==1 and '-c' in a and a[a.index('-o')+1]==o]
  need(len(matches)==1,'exact actual selected TU recipe '+o)
  a=matches[0]
  need(a.count('-c')==a.count('-MD')==a.count('-MT')==a.count('-MF')==1,'exact dependency flag count')
  k=a.index('-MD')
  need(a[k:k+5]==['-MD','-MT',o,'-MF',o+'.d'] and a[:k]+a[k+5:]==recipes[o],'exact actual full compile recipe')
  actual[o]=recipes[o];used.append(a)
 need({p.name for p in (out/'links').iterdir()}=={t+'.txt' for t in targets}|{'triplebit_core.txt'},'exact link receipt inventory')
 for t in targets:
  pin=(out/'links'/f'{t}.txt').read_text().splitlines()
  need(len(pin)==1,'exact one link receipt line')
  a=shlex.split(pin[0]);need(a==expected_link(t,mode,compiler),'exact full linker flags, own object and exact two system libs')
  need(parsed['driver'].count(a)==1,'exact actual linker witness once')
  linked[t]=a;used.append(a)
 need(len(used)==len(parsed['driver']) and sorted(used)==sorted(parsed['driver']),'no extra or unclassified driver')
 archive_links=[shlex.split(x) for x in (out/'links/triplebit_core.txt').read_text().splitlines()]
 want=[ar,'qc','libtriplebit_core.a']+['CMakeFiles/triplebit_core.dir/'+f+'.o' for f in CORE]
 need(archive_links==[want,[ranlib,'libtriplebit_core.a']],'exact static archive recipe')
 need(parsed['ar']==[want] and parsed['ranlib']==[[ranlib,'libtriplebit_core.a']],'exact complete actual archive invocations')
 # Preserve the prior relative order of archive and ranlib as well as counts.
 need(lines.index(' '.join(want))<lines.index(' '.join([ranlib,'libtriplebit_core.a'])),'exact archive then ranlib log order')
 return actual,linked,archive_links
def links(mode,compiler,ar,ranlib,out):
 status(out,'configure-pipe-status.txt')
 actual,linked,archive_links=recipe_evidence(mode,compiler,ar,ranlib,out)
 need(Path(json.loads((out/'compile_commands.json').read_text())[0]['directory']).parent==Path.cwd().resolve(),'actual configured checkout root')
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
 suite=ET.parse(out/'ctest.junit.xml').getroot()
 need(suite.tag=='testsuite' and suite.attrib.get('tests')==str(len(expected)) and all(suite.attrib.get(k)=='0' for k in ('failures','disabled','skipped')) and suite.attrib.get('errors','0')=='0','exact JUnit aggregate')
 cases=suite.findall('testcase');need(len(cases)==len(expected) and {c.attrib['name'] for c in cases}==expected,'exact selected JUnit')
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
 for case in cases:
  name=case.attrib['name'];body=case.findtext('system-out')
  need(type(body) is str,'actual JUnit output')
  if name!='tipf_reference_exact':need(body.splitlines()==observed[name],'exact prior JUnit and LastTest output')
  else:need(body.startswith(PREPARED+'\n') and '[This part of the test output was removed since it exceeds the threshold of 1024 bytes.]' in body,'known CTest JUnit truncation, full LastTest separately required')
 actual=observed['tipf_reference_exact'];measurements=[];owner_rows=[];read_rows=[];q3_rows=[];bv_rows=[];pbp_rows=[];codec_rows=[];view_rows=[]
 resident_rows=[]
 typed_owner_rows=[]
 if mode!='off':
  need(len(actual)==20,'exact typed owner plus all inherited witnesses')
  match=re.fullmatch(r'APC_TYPED_OWNER_REFERENCE ((?:[0-9]+ ){10}[0-9]+) private finite same-graph burst only; no public query or timing',actual[-2])
  need(match is not None,'exact private typed owner receipt syntax')
  vals=list(map(int,match[1].split()))
  need(vals==[2,2,4,4,2,14,40,8,10,34,10],'exact finite bursts/overlap/ACK/stale/retry/read/fixed/certificate/custody/refusal/cleanup')
  typed_owner_rows.append(vals);actual=actual[:-2]+actual[-1:]
 else:need(len(actual)==19 and not any(s.startswith('APC_TYPED_OWNER_REFERENCE') for s in actual),'exact typed owner OFF with prior resident view retained')
 need(len(actual)==19,'exact inherited resident view witness count')
 match=re.fullmatch(r'APC_RESIDENT_BLOCK_VIEW_REFERENCE ((?:[0-9]+ ){8}[0-9]+) private actual Graph consumers only; no Store owner or timing',actual[-2])
 need(match is not None,'exact inherited resident view receipt syntax')
 vals=list(map(int,match[1].split()))
 need(vals==[124,496,124,1200,6,5,6,4,28],'exact inherited cursor/batch/describe/mask/append/held/rvalue/refusal/metadata')
 resident_rows.append(vals);actual=actual[:-2]+actual[-1:]
 need(len(actual)==18,'exact inherited typed view witness count')
 match=re.fullmatch(r'APC_BLOCK_VIEW_REFERENCE ((?:[0-9]+ ){6}[0-9]+) private fixed predicate traversal only; no Store owner or timing',actual[-2])
 need(match is not None,'exact inherited typed view receipt syntax')
 vals=list(map(int,match[1].split()))
 need(vals==[2,1029,1029,35,13,25,12],'exact inherited typed block/rows/read/override/fallback/refusals')
 view_rows.append(vals);actual=actual[:-2]+actual[-1:]
 need(len(actual)==17,'exact inherited block codec witness count')
 match=re.fullmatch(r'APC_BLOCK_CODEC_REFERENCE ([0-9]+) ([0-9]+) ([0-9]+) ([0-9]+) ([0-9]+) private block codec only; no owner publication or timing',actual[-2])
 need(match is not None,'exact inherited codec receipt syntax')
 vals=list(map(int,match.groups()))
 need(vals==[12,4144,26,10536,8],'exact actual inherited codec block/row/negative/layout receipt, x86_64 fixed ABI')
 codec_rows.append(vals);actual=actual[:-2]+actual[-1:]
 mode='san' if mode=='san' else 'pool'
 if mode in ('pool','san'):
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
 return measurements,owner_rows,read_rows,q3_rows,bv_rows,pbp_rows,codec_rows,view_rows,resident_rows,typed_owner_rows
def receipt(mode,out):
 need((out/'scope.txt').read_text()==SCOPE+'\n','actual scope and previous owner HOLD')
 samples,owner_rows,read_rows,q3_rows,bv_rows,pbp_rows,codec_rows,view_rows,resident_rows,typed_owner_rows=outputs(mode,out)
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
 (out/'receipt.json').write_text(json.dumps({'mode':mode,'exact_tests':sorted(selected(mode)),'inventory':75,'apc_serial_reference':samples,'private_owner_reference':owner_rows,'private_serial_read_reference':read_rows,'actual_private_thread_overlap':True,'private_q3_reference':q3_rows,'private_strict_version_bridge_reference':bv_rows,'private_raw_payload_pool_reference':pbp_rows,'private_block_view_reference':view_rows,'private_resident_block_view_reference':resident_rows,'private_typed_owner_reference':typed_owner_rows,'private_finite_same_graph_burst':bool(typed_owner_rows),'sustained_same_graph_throughput':False,'private_actual_graph_consumers':bool(resident_rows),'public_parallel_query':False,'private_block_codec_reference':codec_rows,'pool_codec_integrated':bool(codec_rows),'private_standalone_block_view':bool(view_rows),'public_store_view':False,'pool_actual_owner_integrated':bool(typed_owner_rows),'pool_actual_owner_production_integrated':False,'distinct_input_refusal':'NOT_EXERCISED_UNREACHABLE_FIXED_FIXTURE_BUDGET','hard_physical_quota':False,'actual_concurrent_reader':True,'production_concurrent_reader':False,'boundary_pass':True,'last_test_sha256':SHA((out/'last-test.log').read_bytes()),'observed_max_single_process_rss_kib':int(rss[0]),'physical_memory_measurement':False,'aggregate_rss':None,'timing':False,'production_concurrency':False,'production_owner_publication':False,'all_or_none_pair_rollback_claim':False,'stock_memory_generation_owner':'NOT_RETESTED_HOLD_PRIOR_52814169675','prior_reference_overall':'HOLD','protected_runtime_qualified':False,'full_test_suite':False},sort_keys=True)+'\n')
if __name__=='__main__':
 p=argparse.ArgumentParser();sub=p.add_subparsers(dest='action',required=True)
 q=sub.add_parser('source');q.add_argument('--pins',required=True)
 for action in ('abi','links','receipt'):
  q=sub.add_parser(action);q.add_argument('mode',choices=('off','on','san'));q.add_argument('out',type=Path)
  if action!='receipt':q.add_argument('compiler')
  if action=='links':q.add_argument('ar');q.add_argument('ranlib')
 a=p.parse_args()
 if a.action=='source':source(json.loads(a.pins))
 elif a.action=='abi':abi(a.mode,a.compiler,a.out)
 elif a.action=='links':links(a.mode,a.compiler,a.ar,a.ranlib,a.out)
 else:receipt(a.mode,a.out)
