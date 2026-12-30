"""Independent exact focused-DPC receipt verifier; no native invocation."""
import json,sys,pathlib,re,shlex,xml.etree.ElementTree as ET
from collections import Counter
NAMES={'dpc_geometry','dpc_semantics','dpc_rollback','dpc_checkpoint','frozen_dictionary_generations','memory_session_generations','memory_generation_owner','memory_session_protocol','swar_decode_default','swar_decode_scalar','engine','exact_pair_replay','checked_cursor_interior'}
MACROS=('TRIPLEBIT_PRIVATE_MEMORY_DEFERRED_PREDICATE_CLONE','TRIPLEBIT_PRIVATE_MEMORY_DPC_TEST','TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY','TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA','TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION')
CORE=set('src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp src/query/execution.cpp src/query/explore.cpp src/query/parallel/parallel_scan.cpp src/query/parallel/query_workers.cpp src/storage/storage.cpp src/storage/wal_changes.cpp src/storage/wal_dictionary.cpp src/storage/scan.cpp src/storage/snapshot.cpp src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp'.split())
def expected_macros(mode,diag,max_):
    return dict(zip(MACROS,(mode=='on',diag,max_,max_,max_)))
TARGETS={
 'triplebit_dpc_test':{'tests/deferred_predicate_clone.cpp'},
 'triplebit_memory_session_test':{'tests/memory_session.cpp'},
 'triplebit_memory_generation_test':{'tests/memory_generation.cpp'},
 'triplebit_frozen_dictionary_test':{'tests/frozen_dictionary.cpp'},
 'triplebit_swar_decode_test':{'tests/swar_decode.cpp'},
 'triplebit_swar_decode_scalar_test':{'tests/swar_decode.cpp','src/storage/storage.cpp'},
 'triplebit_tests':{'tests/engine.cpp'},
 'triplebit_exact_pair_replay_test':{'tests/exact_pair_replay.cpp'},
 'triplebit_checked_cursor_interior_test':{'tests/checked_cursor_interior.cpp'},
 'triplebit':{'src/cli/main.cpp'},
}
ALL_CONFIG={'triplebit_core': ['src/query/algebra.cpp', 'src/query/execution.cpp', 'src/query/explore.cpp', 'src/query/parallel/parallel_scan.cpp', 'src/query/parallel/query_workers.cpp', 'src/rdf/digest.cpp', 'src/rdf/rdf_value.cpp', 'src/rdf/regex.cpp', 'src/rdf/shacl.cpp', 'src/retrieval/hybrid.cpp', 'src/retrieval/text.cpp', 'src/retrieval/vector.cpp', 'src/sparql/sparql_update.cpp', 'src/sparql/syntax.cpp', 'src/storage/dataset_backup.cpp', 'src/storage/dataset_vacuum.cpp', 'src/storage/scan.cpp', 'src/storage/snapshot.cpp', 'src/storage/storage.cpp', 'src/storage/wal_changes.cpp', 'src/storage/wal_dictionary.cpp'], 'triplebit': ['src/cli/main.cpp'], 'memory_worker': ['experiments/memory/memory_adjacency.cpp', 'experiments/memory/worker.cpp'], 'triplebit_worker_deadline_test': ['tests/worker_deadline.cpp'], 'triplebit_memory_session_test': ['tests/memory_session.cpp'], 'triplebit_memory_generation_test': ['tests/memory_generation.cpp'], 'triplebit_dpc_test': ['tests/deferred_predicate_clone.cpp'], 'triplebit_frozen_dictionary_test': ['tests/frozen_dictionary.cpp'], 'triplebit_receipt_policy_test': ['tests/receipt_policy.cpp'], 'triplebit_receipt_page_test': ['tests/receipt_page.cpp'], 'triplebit_receipt_archive_test': ['tests/receipt_archive.cpp'], 'triplebit_dataset_create_atomic_test': ['tests/dataset_create_atomic.cpp'], 'triplebit_receipt_rotation_test': ['tests/receipt_rotation.cpp'], 'triplebit_receipt_cold_vacuum_test': ['tests/receipt_cold_vacuum.cpp'], 'triplebit_receipt_preflight_bench': ['tests/benchmark_receipt_preflight.cpp'], 'triplebit_receipt_capacity_bench': ['tests/benchmark_receipt_capacity.cpp'], 'triplebit_cold_receipt_bench': ['tests/benchmark_cold_receipts.cpp'], 'triplebit_vacuum_prepare': ['tests/vacuum_prepare.cpp'], 'triplebit_overlay_estimates_test': ['tests/overlay_estimates.cpp'], 'triplebit_checked_cursor_interior_test': ['tests/checked_cursor_interior.cpp'], 'triplebit_exact_pair_replay_test': ['tests/exact_pair_replay.cpp'], 'triplebit_eager_factorized_star_test': ['tests/eager_factorized_star.cpp'], 'triplebit_swar_decode_test': ['tests/swar_decode.cpp'], 'triplebit_swar_decode_scalar_test': ['src/storage/storage.cpp', 'tests/swar_decode.cpp'], 'triplebit_tests': ['tests/engine.cpp'], 'triplebit_recovery_rounds': ['tests/managed_recovery_rounds.cpp'], 'triplebit_managed_backup_soak': ['tests/managed_backup_soak.cpp'], 'triplebit_late_enospc': ['tests/managed_wal_overlap_fault.cpp'], 'triplebit_contention': ['tests/p2_managed_contention.cpp'], 'triplebit_recorded_write_phases': ['tests/p2_recorded_write_phases.cpp'], 'triplebit_personalized_rank_test': ['tests/personalized_rank.cpp'], 'triplebit_embedded_admission': ['tests/embedded_graph_write_admission.cpp'], 'lubm_scale': ['tests/lubm_scale.cpp'], 'triplebit_post_publish_fsync_fault': ['tests/post_publish_fsync_fault.cpp'], 'memory_probe': ['experiments/memory/memory_adjacency.cpp', 'experiments/memory/probe.cpp'], 'triplebit_bench': ['tests/benchmark.cpp'], 'triplebit_parallel_bench': ['tests/parallel_matrix.cpp'], 'triplebit_vector_bench': ['tests/benchmark_vectors.cpp'], 'triplebit_retrieval_bench': ['tests/benchmark_retrieval.cpp'], 'triplebit_eager_count_bench': ['tests/benchmark_eager_metadata_counts.cpp']}
FULL_NAMES=['worker_deadline', 'memory_session_generations', 'memory_generation_owner', 'memory_session_protocol', 'dpc_geometry', 'dpc_semantics', 'dpc_rollback', 'dpc_checkpoint', 'frozen_dictionary_generations', 'receipt_policy', 'receipt_page', 'receipt_archive', 'dataset_create_atomic', 'receipt_rotation', 'receipt_cold_vacuum', 'managed_vacuum_prepare', 'overlay_estimates', 'checked_cursor_interior', 'exact_pair_replay', 'eager_factorized_star', 'swar_decode_default', 'swar_decode_scalar', 'engine', 'managed_recovery_rounds', 'managed_contention', 'managed_write_admission', 'recorded_write_phases', 'recorded_write_phases_paged', 'recorded_write_phases_collision', 'personalized_rank', 'embedded_graph_write_admission', 'lubm_scale_correctness', 'recorded_storage_reserve', 'receipt_identity_verify', 'catalog_identity_verify', 'blank_namespace_verify', 'static_verify', 'static_backup_verify', 'static_copy_verify', 'live_wal_verify', 'checkpoint_buffered_wal', 'checkpoint_spill_order', 'vacuum_verify', 'runtime_multibgp_reference', 'personalized_rank_cli', 'personalized_rank_http', 'sum_error_semantics', 'sum_error_http', 'avg_error_semantics', 'avg_error_http', 'iri_percent_lexical', 'sequence_zero_length_domain', 'audit_rollover', 'command_surface', 'post_publish_fsync', 'update_preview_limit', 'guarded_recorded_limit', 'guarded_write_process', 'recorded_append_http', 'recorded_append_sdk', 'explain_sdk', 'supply_chain_demo', 'supply_chain_query_only', 'disk_term_pages', 'partial_group_counts', 'managed_join_degree_cache', 'managed_wal_selectivity', 'local_recovery_report_json', 'managed_http_transport_accounting', 'managed_http_mixed_workload', 'managed_http_fixed_load', 'managed_http_maintenance_recovery', 'managed_http_wal_matched_load', 'memory_http_worker_test', 'memory_version_switch_test', 'memory_named_graph_test', 'memory_predicate_subset_test', 'memory_metrics_test']
FULL_TARGETS={'triplebit': ['src/cli/main.cpp'], 'memory_worker': ['experiments/memory/memory_adjacency.cpp', 'experiments/memory/worker.cpp'], 'triplebit_worker_deadline_test': ['tests/worker_deadline.cpp'], 'triplebit_memory_session_test': ['tests/memory_session.cpp'], 'triplebit_memory_generation_test': ['tests/memory_generation.cpp'], 'triplebit_dpc_test': ['tests/deferred_predicate_clone.cpp'], 'triplebit_frozen_dictionary_test': ['tests/frozen_dictionary.cpp'], 'triplebit_receipt_policy_test': ['tests/receipt_policy.cpp'], 'triplebit_receipt_page_test': ['tests/receipt_page.cpp'], 'triplebit_receipt_archive_test': ['tests/receipt_archive.cpp'], 'triplebit_dataset_create_atomic_test': ['tests/dataset_create_atomic.cpp'], 'triplebit_receipt_rotation_test': ['tests/receipt_rotation.cpp'], 'triplebit_receipt_cold_vacuum_test': ['tests/receipt_cold_vacuum.cpp'], 'triplebit_vacuum_prepare': ['tests/vacuum_prepare.cpp'], 'triplebit_overlay_estimates_test': ['tests/overlay_estimates.cpp'], 'triplebit_checked_cursor_interior_test': ['tests/checked_cursor_interior.cpp'], 'triplebit_exact_pair_replay_test': ['tests/exact_pair_replay.cpp'], 'triplebit_eager_factorized_star_test': ['tests/eager_factorized_star.cpp'], 'triplebit_swar_decode_test': ['tests/swar_decode.cpp'], 'triplebit_swar_decode_scalar_test': ['src/storage/storage.cpp', 'tests/swar_decode.cpp'], 'triplebit_tests': ['tests/engine.cpp'], 'triplebit_recovery_rounds': ['tests/managed_recovery_rounds.cpp'], 'triplebit_late_enospc': ['tests/managed_wal_overlap_fault.cpp'], 'triplebit_contention': ['tests/p2_managed_contention.cpp'], 'triplebit_recorded_write_phases': ['tests/p2_recorded_write_phases.cpp'], 'triplebit_personalized_rank_test': ['tests/personalized_rank.cpp'], 'triplebit_embedded_admission': ['tests/embedded_graph_write_admission.cpp'], 'lubm_scale': ['tests/lubm_scale.cpp'], 'triplebit_post_publish_fsync_fault': ['tests/post_publish_fsync_fault.cpp'], 'memory_probe': ['experiments/memory/memory_adjacency.cpp', 'experiments/memory/probe.cpp']}
def identity(out,san):
    driver,resolved=(out/'compiler.driver').read_text().splitlines()
    assert driver.startswith('/') and resolved.startswith('/') and driver==driver.strip() and resolved==resolved.strip()
    if san:
        assert pathlib.PurePosixPath(driver).name=='clang++'
    else:
        assert driver==resolved
    version=(out/'compiler.txt').read_text()
    assert version.strip() and '\0' not in version and len(version)<=16384
    if san:
        assert 'clang version' in version
    else:
        assert any(x in version.lower() for x in ('gcc','g++','free software foundation','clang version'))
    hashes=[]
    for name,path in (('compiler.sha256',driver),('compiler.resolved.sha256',resolved)):
        raw=(out/name).read_text()
        m=re.fullmatch(r'([0-9a-f]{64})  '+re.escape(path)+r'\n',raw)
        assert m,name
        hashes.append(m[1])
    assert hashes[0]==hashes[1]
    return dict(driver=driver,resolved=resolved,sha256=hashes[0],version=version)
def target_object(args):
    assert args.count('-o')==1
    obj=args[args.index('-o')+1]
    m=re.search(r'(?:^|/)CMakeFiles/([^/]+)\.dir/(.+\.o)$',obj)
    assert m,obj
    assert '..' not in pathlib.PurePosixPath(m[2]).parts
    return m[1],m[2]
def relative_source(source,allowed):
    hits=[s for s in allowed if source==s or source.endswith('/'+s)]
    assert len(hits)==1,(source,hits)
    return hits[0]
def flags(args,expected,san):
    for macro,wanted in expected.items():
        relevant=[x for x in args if x.startswith('-D'+macro) or x.startswith('-U'+macro)]
        assert relevant==(['-D'+macro+'=1'] if wanted else []),(macro,relevant)
    sf=[x for x in args if x.startswith('-fsanitize=') or x.startswith('-fno-sanitize=')]
    assert sf==(['-fsanitize=address,undefined'] if san else []),sf
def abi(out,mode,diag,max_,san):
    cc=identity(out,san);driver=cc['driver'];a=json.loads((out/'compile_commands.json').read_text())
    expected=expected_macros(mode,diag,max_);targets=TARGETS if san else {k:set(v) for k,v in FULL_TARGETS.items()}; selected={**targets,'triplebit_core':CORE};seen={k:set() for k in selected};target_counts=Counter();configured={k:set() for k in ALL_CONFIG}
    for e in a:
        args=e.get('arguments') or shlex.split(e['command']);src=e['file']
        assert args[0]==driver and args.count('-c')==1 and args[args.index('-c')+1]==src
        target,obj=target_object(args);target_counts[target]+=1
        flags(args,expected,san)
        rel=relative_source(src,ALL_CONFIG[target]);assert obj==rel+'.o' and rel not in configured[target];configured[target].add(rel)
        if target in selected:
            rel=relative_source(src,selected[target])
            assert obj==rel+'.o' and rel not in seen[target],(target,rel,obj)
            seen[target].add(rel)
    assert configured=={k:set(v) for k,v in ALL_CONFIG.items()}
    assert len(a)==63 and seen==selected,(seen,selected)
    links={}
    paths={p.name for p in (out/'links').iterdir()};assert paths=={t+'.txt' for t in targets}
    for target,sources in targets.items():
        raw=(out/'links'/f'{target}.txt').read_text()
        assert raw.count('\n')==1 and raw.endswith('\n')
        args=shlex.split(raw)
        assert args[0]==driver and args.count('-o')==1 and args[args.index('-o')+1]==('libtriplebit_post_publish_fsync_fault.so' if target=='triplebit_post_publish_fsync_fault' else target),(target,args)
        sf=[x for x in args if x.startswith('-fsanitize=') or x.startswith('-fno-sanitize=')]
        # CMake links with the same CXX flags and explicitly given linker flags;
        # two identical sanitizer flags are expected, no conflicting flags.
        assert (sf and all(x=='-fsanitize=address,undefined' for x in sf)) if san else not sf
        assert any(x=='-fsanitize=address,undefined' for x in args)==san
        actual_objects=[x for x in args if x.endswith('.o')]
        assert sorted(actual_objects)==sorted(f'CMakeFiles/{target}.dir/{src}.o' for src in sources)
        assert sum(pathlib.PurePosixPath(x).name=='libtriplebit_core.a' for x in args)==(0 if target in ('triplebit_worker_deadline_test','triplebit_post_publish_fsync_fault') else 1)
        links[target]=args
    return {'compile_entries':len(a),'core_exact':sorted(seen['triplebit_core']),'target_counts':dict(target_counts),'selected_compiles':{k:sorted(v) for k,v in seen.items()},'macros':expected,'sanitizer':san,'compiler':cc,'link_recipes':links}
def actual_build(out,q):
    assert (out/'build.status').read_text()=='0 0\n'
    driver=q['compiler']['driver'];expected=q['macros'];san=q['sanitizer']
    selected={k:set(v) for k,v in q['selected_compiles'].items()};seen=Counter();links=Counter()
    for raw in (out/'build.log').read_text().splitlines():
        # Unix Makefiles verbose compiler/link calls can have a cd prefix.
        # Only compiler-like executable commands with output objects are
        # relevant; reject unreviewed alternate C driver even if all exact
        # selected commands are also present.
        if '-o ' not in raw:continue
        try:args=shlex.split(raw.strip())
        except ValueError:continue
        if '&&' in args:
            args=args[len(args)-args[::-1].index('&&'):]
        if not args or '-o' not in args:continue
        executable=pathlib.PurePosixPath(args[0]).name
        if args[0]!=driver:
            compiler_like=re.fullmatch(r'(?:.*-)?(?:clang(?:\+\+)?|g\+\+|gcc|c\+\+|cc)(?:-\d+(?:\.\d+)*)?',executable)
            assert not compiler_like,('unexpected compiler driver',args[0])
            continue
        if '-c' in args:
            target,obj=target_object(args);assert target in selected and args.count('-c')==1
            src=relative_source(args[args.index('-c')+1],selected[target])
            assert obj==src+'.o'
            flags(args,expected,san)
            seen[(target,src)]+=1
        elif '-o' in args:
            assert args.count('-o')==1;target=args[args.index('-o')+1]
            if target=='libtriplebit_post_publish_fsync_fault.so':target='triplebit_post_publish_fsync_fault'
            assert target in q['link_recipes'] and args==q['link_recipes'][target],(target,args)
            links[target]+=1
    assert seen==Counter({(t,s):1 for t,ss in selected.items() for s in ss}),(seen,selected)
    assert links==Counter({t:1 for t in q['link_recipes']}),(links,TARGETS)
    return {'actual_selected_compile_count':sum(seen.values()),'actual_executable_link_count':sum(links.values()),'actual_compiles':{t:sorted(ss) for t,ss in selected.items()},'actual_links':sorted(links)}
def payload(sizes,hub=False,omit=None):
    # Independent first-appearance ID model matching generated canonical fixture order.
    ids={};groups={}
    def id(t):
        if t not in ids:ids[t]=len(ids)+1
        return ids[t]
    for p,n in enumerate(sizes):
        for j in range(n):
            s=id(('s',p,0 if hub else j));id(('p',p));o=id(('o',p,j));groups.setdefault(p,[]).append((s,o))
    stream=restart=blocks=slots=0
    def width(v):return max(1,(v.bit_length()+6)//7)
    def zz(d):return 2*d if d>=0 else -2*d-1
    for p,pairs in groups.items():
        if p==omit:continue
        slots+=1;blocks+=2*((len(pairs)+1023)//1024);restart+=4*((len(pairs)+7)//8)
        for s,o in pairs:stream+=width(s)+width(o)+width(zz(o-s))+width(zz(s-o))
    return slots,stream,restart,blocks
def cases():
    geo=[];sem=[]
    def add(list_,name,sizes,p,delete,insert,defer,borrow,empty=False,hub=False,callbacks=1):
        list_.append((name,sizes,p,delete,insert,defer,borrow,empty,hub,callbacks))
    for n in (4095,4096,4097):add(geo,f'threshold-{n}',[n],0,1,0,n>=4096,n>=4096)
    for t in range(3):
        sizes=[2048]*3;sizes[t]=4096
        add(geo,f'half-{t}',sizes,t,1,0,True,True)
        add(geo,f'erase-{t}',sizes,t,4096,0,True,True)
    add(geo,'less-half',[4096,4097],0,1,0,True,False)
    add(geo,'hot',[8192,128,128,128],0,1,0,True,True)
    add(geo,'cold',[8192,128,128,128],1,1,0,True,False)
    add(geo,'sparse',[128]*64,5,1,0,True,False)
    add(geo,'hub',[8192,128],0,1,0,True,True,hub=True)
    for name,d,i,borrow,empty,defer,callbacks in (('duplicate',0,0,True,False,True,1),('absent-known',0,0,True,False,True,1),('absent-unknown',0,0,False,True,True,1),('existing-insert',0,1,True,False,True,1),('novel-object',0,1,True,False,True,1),('novel-subject',0,1,True,False,True,1),('novel-literal',0,1,True,False,True,1),('novel-predicate',0,1,False,False,True,1),('multiple-predicate',2,0,False,False,True,1),('two-ops',1,1,False,False,False,2)):
        add(sem,name,[8192,128],0,d,i,defer,borrow,empty,callbacks=callbacks)
    return {'dpc_geometry':geo,'dpc_semantics':sem}
def erase_request_bytes(target,n):
    request='DELETE DATA { '+''.join(f'<urn:dpc:s{target}:{j}> <urn:dpc:p{target}> <urn:dpc:o{target}:{j}> . ' for j in range(n))+'}'
    return len(request.encode('ascii'))
def expected(case,mode,diag,step=None):
    name,sizes,target,delete,insert,defer,borrow,empty,hub,callbacks=case
    if name.startswith('erase-'):
        assert type(step) is int and step>=256 and delete==4096
        assert 4*step*delete+64*erase_request_bytes(target,delete)>4*1024**2
        return f'DPC ERASE_REJECT {name} {delete} {step} {erase_request_bytes(target,delete)} 0 PASS'
    changed=bool(delete or insert)
    if not diag:return f'DPC NOHOOK {name} {delete} {insert}'
    if mode=='off':defer=borrow=empty=False
    if defer and (empty or (borrow and not changed)):slots,stream,restart,blocks=0,0,0,0
    else:slots,stream,restart,blocks=payload(sizes,hub,target if defer and borrow and changed else None)
    full=0 if defer and (borrow or empty) else slots
    cold=slots if defer and borrow and changed else 0
    values=(int(defer),int(borrow),int(defer and not borrow and not empty),int(empty),callbacks,full,cold,stream,restart,blocks,sizes[target] if borrow else 0,int(changed))
    return 'DPC '+name+' '+' '.join(map(str,values))
def read_results(out,mode,diag,max_,san):
    q=abi(out,mode,diag,max_,san);build=actual_build(out,q)
    assert (out/'ctest.status').read_text()=='0 0\n' and (out/'ctest.log').read_text().strip()
    inventory=[t['name'] for t in json.loads((out/'inventory.json').read_text())['tests']]
    assert inventory==FULL_NAMES
    required=NAMES-{'memory_session_protocol'} if san else set(FULL_NAMES)
    san_note='memory_session_protocol NOT_RUN_ASAN_VIRTUAL_ADDRESS_LIMIT; original 52802895019 unexpected EOF; 64-bit ASan maps 16+ TB, unchanged 256MiB CLI RLIMIT_AS; stock Release all modes required; exact original stderr unavailable.\n'
    if san:assert (out/'san-protocol.NOT-RUN').read_text()==san_note
    else:assert not (out/'san-protocol.NOT-RUN').exists()
    result=list(ET.parse(out/'junit.xml').getroot().iter('testcase'))
    assert len(result)==len(required) and {x.attrib['name'] for x in result}==required
    assert all(x.attrib.get('status')=='run' and not list(x.iter('failure')) and not list(x.iter('error')) and not list(x.iter('skipped')) for x in result)
    log=(out/'last-test.log').read_text()
    header=re.compile(r'^(\d+)/(\d+) Testing: ([A-Za-z0-9_]+)\n\1/\2 Test: \3\n',re.M)
    matches=list(header.finditer(log));assert len(matches)==len(required);found={}
    for i,h in enumerate(matches):
        index,total,name=h.groups()
        assert name in required and name not in found and int(index)==inventory.index(name)+1 and int(total)==len(inventory) and (i==0 or int(index)>int(matches[i-1][1]))
        section=log[h.end():matches[i+1].start() if i+1<len(matches) else len(log)]
        start='Output:\n'+'-'*58+'\n';assert section.count(start)==1
        body=section.split(start,1)[1]
        end=re.compile(r'^<end of output>\nTest time =\s+\d+(?:\.\d+)? sec\n'+'-'*58+r'\nTest Passed\.\n"'+re.escape(name)+r'" end time:',re.M)
        m=list(end.finditer(body));assert len(m)==1
        found[name]=body[:m[0].start()].splitlines()
    assert set(found)==required
    assert 'PASS frozen dictionary threshold, exact retained generations, novel fallback, blank, endpoint delta, block pair and durable roundtrip' in found['frozen_dictionary_generations']
    for name in ('swar_decode_default','swar_decode_scalar'):
        assert sum(bool(re.fullmatch(r'PASS (?:default-word|portable-scalar|forced-scalar) cases=106368 accepted=\d+ rejected=\d+ SO=2051 OS=2051',x)) for x in found[name])==1
    # Native ABI size establishes the parser Step charge bound. Three
    # rejection witnesses, not accepted whole-bucket erases.
    erased=[re.fullmatch(r'DPC ERASE_REJECT erase-([0-2]) 4096 (\d+) (\d+) 0 PASS',line) for line in found['dpc_geometry'] if line.startswith('DPC ERASE_REJECT ')]
    assert len(erased)==3 and all(erased) and [int(x[1]) for x in erased]==[0,1,2]
    sizes={int(x[2]) for x in erased};assert len(sizes)==1
    step=sizes.pop();assert step>=256 and 4096*4*step>=4*1024**2
    assert all(int(x[3])==erase_request_bytes(int(x[1]),4096) for x in erased)
    witnesses=[]
    for test,cs in cases().items():
        want=[expected(c,mode,diag,step) for c in cs]
        if test=='dpc_semantics':want+=['DPC BLANK FRESH PASS','DPC PIN PASS']
        want+=['PASS DPC '+test.removeprefix('dpc_')]
        got=[x for x in found[test] if x.startswith(('DPC ','PASS DPC '))]
        assert got==want,(test,got,want)
        witnesses+=got
    hooks=diag and mode=='on'
    rollback=['DPC FAULT 6 PASS' if hooks else 'DPC NOHOOK-OR-OFF FAULT SKIP']
    rollback+=[f'DPC OWNER_ERASE_REJECT 8192 {step} {erase_request_bytes(0,8192)} 0 PASS']
    if hooks:rollback+=['DPC OWNERFAULT 2 PASS']
    rollback+=['DPC OWNER PASS','DPC ROLLBACK PASS','PASS DPC rollback']
    assert [v for v in found['dpc_rollback'] if v.startswith(('DPC ','PASS DPC '))]==rollback
    assert [v for v in found['dpc_checkpoint'] if v.startswith(('DPC ','PASS DPC '))]==['DPC CHECKPOINT 8319 PASS','PASS DPC checkpoint']
    return {'mode':mode,'diagnostic':diag,'max':max_,'sanitizer':san,'exact_named':sorted(required),'not_run':sorted(set(FULL_NAMES)-required),'native_step_size':step,'whole_bucket_erase_reachable':False,'parser_rejection_witnesses':3,'owner_parser_rejection':True,'source_counter_witnesses':witnesses,'rollback':rollback,'checkpoint_rows':8319,'abi':q,'actual_build':build,'performance_measured':False}
if __name__=='__main__':
    out=pathlib.Path(sys.argv[1]);mode=sys.argv[2];diag=sys.argv[3]=='1';max_=sys.argv[4]=='1';san=sys.argv[5]=='1'
    assert not diag and (not san or (max_ and mode=='on'))
    phase=sys.argv[6] if len(sys.argv)==7 else 'receipt'
    if phase in ('prebuild','build'):
        q=abi(out,mode,diag,max_,san)
        result=q if phase=='prebuild' else {'abi':q,'actual_build':actual_build(out,q)}
        (out/(phase+'-verification.json')).write_text(json.dumps(result,sort_keys=True,indent=2)+'\n')
        print('PASS exact driver and compile/link evidence',phase)
    else:
        assert phase=='receipt'
        r=read_results(out,mode,diag,max_,san)
        (out/'verification.json').write_text(json.dumps(r,sort_keys=True,indent=2)+'\n')
        print('PASS exact independent named and DPC logical receipt inventory',len(r['exact_named']))
