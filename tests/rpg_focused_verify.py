# Scope-only evidence, no timing/performance claim.
import hashlib,json,re,shlex,sys,xml.etree.ElementTree as ET
from pathlib import Path
FEATURE='TRIPLEBIT_EXPERIMENTAL_RESIDENT_PROJECTION_GATHER'
DIAG='TRIPLEBIT_TEST_RESIDENT_PROJECTION_GATHER'
TARGETS=['triplebit_resident_projection_gather_test','triplebit_checked_cursor_interior_test','triplebit_exact_pair_replay_test','triplebit_eager_factorized_star_test','triplebit_overlay_estimates_test','triplebit_swar_decode_test','triplebit_swar_decode_scalar_test','triplebit_tests']
NAMES=['resident_projection_gather_exact','checked_cursor_interior','exact_pair_replay','eager_factorized_star','overlay_estimates','swar_decode_default','swar_decode_scalar','engine']
OBJECTS=[
  "CMakeFiles/triplebit_core.dir/src/retrieval/hybrid.cpp.o",
  "CMakeFiles/triplebit_core.dir/src/retrieval/text.cpp.o",
  "CMakeFiles/triplebit_core.dir/src/retrieval/vector.cpp.o",
  "CMakeFiles/triplebit_core.dir/src/rdf/regex.cpp.o",
  "CMakeFiles/triplebit_core.dir/src/rdf/digest.cpp.o",
  "CMakeFiles/triplebit_core.dir/src/rdf/rdf_value.cpp.o",
  "CMakeFiles/triplebit_core.dir/src/rdf/shacl.cpp.o",
  "CMakeFiles/triplebit_core.dir/src/sparql/syntax.cpp.o",
  "CMakeFiles/triplebit_core.dir/src/sparql/sparql_update.cpp.o",
  "CMakeFiles/triplebit_core.dir/src/query/algebra.cpp.o",
  "CMakeFiles/triplebit_core.dir/src/query/execution.cpp.o",
  "CMakeFiles/triplebit_core.dir/src/query/explore.cpp.o",
  "CMakeFiles/triplebit_core.dir/src/query/parallel/parallel_scan.cpp.o",
  "CMakeFiles/triplebit_core.dir/src/query/parallel/query_workers.cpp.o",
  "CMakeFiles/triplebit_core.dir/src/storage/storage.cpp.o",
  "CMakeFiles/triplebit_core.dir/src/storage/wal_changes.cpp.o",
  "CMakeFiles/triplebit_core.dir/src/storage/wal_dictionary.cpp.o",
  "CMakeFiles/triplebit_core.dir/src/storage/scan.cpp.o",
  "CMakeFiles/triplebit_core.dir/src/storage/snapshot.cpp.o",
  "CMakeFiles/triplebit_core.dir/src/storage/dataset_backup.cpp.o",
  "CMakeFiles/triplebit_core.dir/src/storage/dataset_vacuum.cpp.o",
  "CMakeFiles/triplebit.dir/src/cli/main.cpp.o",
  "CMakeFiles/memory_worker.dir/experiments/memory/worker.cpp.o",
  "CMakeFiles/memory_worker.dir/experiments/memory/memory_adjacency.cpp.o",
  "CMakeFiles/triplebit_worker_deadline_test.dir/tests/worker_deadline.cpp.o",
  "CMakeFiles/triplebit_memory_session_test.dir/tests/memory_session.cpp.o",
  "CMakeFiles/triplebit_memory_generation_test.dir/tests/memory_generation.cpp.o",
  "CMakeFiles/triplebit_frozen_dictionary_test.dir/tests/frozen_dictionary.cpp.o",
  "CMakeFiles/triplebit_receipt_policy_test.dir/tests/receipt_policy.cpp.o",
  "CMakeFiles/triplebit_receipt_page_test.dir/tests/receipt_page.cpp.o",
  "CMakeFiles/triplebit_receipt_archive_test.dir/tests/receipt_archive.cpp.o",
  "CMakeFiles/triplebit_dataset_create_atomic_test.dir/tests/dataset_create_atomic.cpp.o",
  "CMakeFiles/triplebit_receipt_rotation_test.dir/tests/receipt_rotation.cpp.o",
  "CMakeFiles/triplebit_receipt_cold_vacuum_test.dir/tests/receipt_cold_vacuum.cpp.o",
  "CMakeFiles/triplebit_receipt_preflight_bench.dir/tests/benchmark_receipt_preflight.cpp.o",
  "CMakeFiles/triplebit_receipt_capacity_bench.dir/tests/benchmark_receipt_capacity.cpp.o",
  "CMakeFiles/triplebit_cold_receipt_bench.dir/tests/benchmark_cold_receipts.cpp.o",
  "CMakeFiles/triplebit_vacuum_prepare.dir/tests/vacuum_prepare.cpp.o",
  "CMakeFiles/triplebit_resident_projection_gather_test.dir/tests/resident_projection_gather.cpp.o",
  "CMakeFiles/triplebit_overlay_estimates_test.dir/tests/overlay_estimates.cpp.o",
  "CMakeFiles/triplebit_checked_cursor_interior_test.dir/tests/checked_cursor_interior.cpp.o",
  "CMakeFiles/triplebit_exact_pair_replay_test.dir/tests/exact_pair_replay.cpp.o",
  "CMakeFiles/triplebit_eager_factorized_star_test.dir/tests/eager_factorized_star.cpp.o",
  "CMakeFiles/triplebit_swar_decode_test.dir/tests/swar_decode.cpp.o",
  "CMakeFiles/triplebit_swar_decode_scalar_test.dir/tests/swar_decode.cpp.o",
  "CMakeFiles/triplebit_swar_decode_scalar_test.dir/src/storage/storage.cpp.o",
  "CMakeFiles/triplebit_tests.dir/tests/engine.cpp.o",
  "CMakeFiles/triplebit_recovery_rounds.dir/tests/managed_recovery_rounds.cpp.o",
  "CMakeFiles/triplebit_managed_backup_soak.dir/tests/managed_backup_soak.cpp.o",
  "CMakeFiles/triplebit_late_enospc.dir/tests/managed_wal_overlap_fault.cpp.o",
  "CMakeFiles/triplebit_contention.dir/tests/p2_managed_contention.cpp.o",
  "CMakeFiles/triplebit_recorded_write_phases.dir/tests/p2_recorded_write_phases.cpp.o",
  "CMakeFiles/triplebit_personalized_rank_test.dir/tests/personalized_rank.cpp.o",
  "CMakeFiles/triplebit_embedded_admission.dir/tests/embedded_graph_write_admission.cpp.o",
  "CMakeFiles/lubm_scale.dir/tests/lubm_scale.cpp.o",
  "CMakeFiles/triplebit_post_publish_fsync_fault.dir/tests/post_publish_fsync_fault.cpp.o",
  "CMakeFiles/memory_probe.dir/experiments/memory/probe.cpp.o",
  "CMakeFiles/memory_probe.dir/experiments/memory/memory_adjacency.cpp.o",
  "CMakeFiles/triplebit_bench.dir/tests/benchmark.cpp.o",
  "CMakeFiles/triplebit_parallel_bench.dir/tests/parallel_matrix.cpp.o",
  "CMakeFiles/triplebit_vector_bench.dir/tests/benchmark_vectors.cpp.o",
  "CMakeFiles/triplebit_retrieval_bench.dir/tests/benchmark_retrieval.cpp.o",
  "CMakeFiles/triplebit_eager_count_bench.dir/tests/benchmark_eager_metadata_counts.cpp.o"
]
CORE=[x for x in OBJECTS if x.startswith('CMakeFiles/triplebit_core.dir/')]
SELECTED=CORE+[x for x in OBJECTS if any(x.startswith('CMakeFiles/'+t+'.dir/') for t in TARGETS)]
assert len(OBJECTS)==63 and len(set(OBJECTS))==63 and len(CORE)==21 and len(SELECTED)==30

def macro_check(a,obj,mode,link=False):
    feature=mode in ('on','ondiag','san')
    diag=mode in ('offdiag','ondiag')
    san=mode=='san'
    expected=(['-D'+FEATURE+'=1'] if feature else [])+(['-D'+DIAG+'=1'] if diag else [])+([] if san else ['-DNDEBUG'])
    if not link and obj.startswith('CMakeFiles/triplebit_swar_decode_scalar_test.dir/'):
        expected.append('-DTRIPLEBIT_FORCE_SCALAR_ID_DECODE=1')
    if not link and obj.startswith('CMakeFiles/triplebit_post_publish_fsync_fault.dir/'):
        expected.append('-Dtriplebit_post_publish_fsync_fault_EXPORTS')
    assert sorted(x for x in a if x.startswith(('-D','-U')))==sorted(expected), ('exact macro inventory',obj)
    assert ('-fsanitize=address,undefined' in a)==san
    assert all(x=='-fsanitize=address,undefined' for x in a if x.startswith('-fsanitize='))

INCLUDE_ONLY={'lubm_scale','triplebit','triplebit_bench','triplebit_checked_cursor_interior_test','triplebit_eager_count_bench','triplebit_eager_factorized_star_test','triplebit_embedded_admission','triplebit_exact_pair_replay_test','triplebit_parallel_bench','triplebit_receipt_capacity_bench','triplebit_receipt_preflight_bench','triplebit_retrieval_bench','triplebit_vacuum_prepare','triplebit_vector_bench'}
SOURCE_FIRST={'memory_probe','memory_worker','triplebit_cold_receipt_bench','triplebit_contention','triplebit_dataset_create_atomic_test','triplebit_frozen_dictionary_test','triplebit_late_enospc','triplebit_managed_backup_soak','triplebit_memory_generation_test','triplebit_memory_session_test','triplebit_resident_projection_gather_test','triplebit_overlay_estimates_test','triplebit_personalized_rank_test','triplebit_receipt_archive_test','triplebit_receipt_cold_vacuum_test','triplebit_receipt_page_test','triplebit_receipt_policy_test','triplebit_receipt_rotation_test','triplebit_recorded_write_phases','triplebit_recovery_rounds','triplebit_swar_decode_test','triplebit_tests'}
SPECIAL={'triplebit_core','triplebit_worker_deadline_test','triplebit_swar_decode_scalar_test','triplebit_post_publish_fsync_fault'}
assert not (INCLUDE_ONLY & SOURCE_FIRST or INCLUDE_ONLY & SPECIAL or SOURCE_FIRST & SPECIAL)
assert {x.split('/')[1].removesuffix('.dir') for x in OBJECTS}==INCLUDE_ONLY|SOURCE_FIRST|SPECIAL

def expected_compile(obj,mode,compiler,build):
    assert obj in OBJECTS and mode in ('off','on','offdiag','ondiag','san')
    assert compiler==('/usr/bin/clang++' if mode=='san' else '/usr/bin/x86_64-linux-gnu-g++-13')
    build=Path(build)
    root=build.parent
    inc='-I'+str(root/'include');src='-I'+str(root/'src')
    target=obj.split('/')[1].removesuffix('.dir')
    prefix=[compiler]
    if target=='triplebit_core':prefix += [inc,src]
    elif target in INCLUDE_ONLY:prefix += [inc]
    elif target in SOURCE_FIRST:prefix += [src,inc]
    elif target=='triplebit_worker_deadline_test':prefix += [src]
    elif target=='triplebit_swar_decode_scalar_test':prefix += ['-DTRIPLEBIT_FORCE_SCALAR_ID_DECODE=1',src,inc]
    else:
        assert target=='triplebit_post_publish_fsync_fault'
        prefix += ['-Dtriplebit_post_publish_fsync_fault_EXPORTS']
    if mode in ('on','ondiag','san'):prefix.append('-D'+FEATURE+'=1')
    if mode in ('offdiag','ondiag'):prefix.append('-D'+DIAG+'=1')
    prefix += ['-fsanitize=address,undefined','-fno-omit-frame-pointer','-g'] if mode=='san' else ['-O3','-DNDEBUG']
    prefix.append('-fPIC' if target=='triplebit_post_publish_fsync_fault' else '-std=c++20')
    source=obj.split('.dir/',1)[1][:-2]
    return prefix+['-o',obj,'-c',str(root/source)]

def configured(commands,mode,compiler):
    assert len(commands)==63
    dirs={x['directory'] for x in commands}
    assert len(dirs)==1
    build=Path(next(iter(dirs)))
    assert build.is_absolute() and build.name=='build'
    result={}
    for x in commands:
        a=shlex.split(x['command'])
        assert a[0]==compiler and a.count('-o')==a.count('-c')==1
        obj=a[a.index('-o')+1]
        assert obj in OBJECTS and obj not in result
        source=obj.split('.dir/',1)[1][:-2]
        assert x['file']==a[a.index('-c')+1]==str(build.parent/source)
        assert x.get('output',obj)==obj
        assert '-std=c++20' in a or obj.startswith('CMakeFiles/triplebit_post_publish_fsync_fault.dir/')
        assert a==expected_compile(obj,mode,compiler,build), ('exact complete configured compiler argv',obj)
        macro_check(a,obj,mode)
        result[obj]=a
    assert set(result)==set(OBJECTS)
    return result

def actual_kind(a,compiler):
    if not a:return None
    basename=Path(a[0]).name
    if a[0]==compiler or re.fullmatch(r'(?:[\w.-]+-)?(?:g\+\+|c\+\+|gcc|cc|clang\+\+|clang)(?:-\d+)?',basename):
        return 'driver'
    if re.fullmatch(r'(?:[\w.-]+-)?ar(?:-\d+)?',basename):return 'ar'
    if re.fullmatch(r'(?:[\w.-]+-)?ranlib(?:-\d+)?',basename):return 'ranlib'
    return None

def expected_link(t,mode,compiler):
    owned=[x for x in OBJECTS if x.startswith('CMakeFiles/'+t+'.dir/')]
    a=[compiler]
    if mode in ('on','ondiag','san'):a.append('-D'+FEATURE+'=1')
    if mode in ('offdiag','ondiag'):a.append('-D'+DIAG+'=1')
    dep='--dependency-file=CMakeFiles/'+t+'.dir/link.d'
    if mode=='san':
        a+=['-fsanitize=address,undefined','-fno-omit-frame-pointer','-g','-fsanitize=address,undefined','-Xlinker',dep]
    else:a+=['-O3','-DNDEBUG','-Wl,'+dep]
    return a+owned+['-o',t,'libtriplebit_core.a','/usr/lib/x86_64-linux-gnu/libpcre2-8.so','/usr/lib/x86_64-linux-gnu/libcrypto.so']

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

def check_build(commands,log,links,mode,compiler):
    recipe=configured(commands,mode,compiler)
    actual,grammar=parse_build_log(log,compiler,commands[0]['directory'],TARGETS,SELECTED)
    assert len(actual['driver'])==38 and len(actual['ar'])==len(actual['ranlib'])==1
    used=[]
    for obj in SELECTED:
        a=recipe[obj]
        b=[b for b in actual['driver'] if b.count('-o')==1 and '-c' in b and b[b.index('-o')+1]==obj]
        assert len(b)==1
        b=b[0]
        assert b.count('-c')==1 and b.count('-MD')==b.count('-MT')==b.count('-MF')==1
        k=b.index('-MD')
        assert k+5==b.index('-o'), ('exact dependency argv position',obj)
        assert b[k:k+5]==['-MD','-MT',obj,'-MF',obj+'.d']
        assert b[:k]+b[k+5:]==a
        used.append(b)
    assert set(links)==set(TARGETS)|{'triplebit_core'}
    for t in TARGETS:
        lines=links[t].splitlines()
        assert len(lines)==1
        a=shlex.split(lines[0])
        assert a==expected_link(t,mode,compiler),('exact whole linker recipe',t)
        assert a[0]==compiler and a.count('-o')==1 and a[a.index('-o')+1]==t and '-c' not in a
        macro_check(a,t,mode,True)
        owned=[x for x in OBJECTS if x.startswith('CMakeFiles/'+t+'.dir/')]
        assert [x for x in a if x.endswith('.o')]==owned
        assert [x for x in a if x.endswith('.a')]==['libtriplebit_core.a']
        assert [x for x in a if x.endswith('.so')]==['/usr/lib/x86_64-linux-gnu/libpcre2-8.so','/usr/lib/x86_64-linux-gnu/libcrypto.so']
        assert actual['driver'].count(a)==1
        used.append(a)
    assert len(used)==38 and sorted(used)==sorted(actual['driver'])
    lines=links['triplebit_core'].splitlines()
    assert len(lines)==2
    ar,ran=(shlex.split(x) for x in lines)
    assert actual_kind(ar,compiler)=='ar' and actual_kind(ran,compiler)=='ranlib'
    assert Path(ar[0]).parent==Path(ran[0]).parent==Path('/usr/bin')
    # Ubuntu Makefiles CMake recipes are a matched binutils pair.
    assert (ar[0],ran[0])==(('/usr/bin/ar','/usr/bin/ranlib') if mode=='san' else ('/usr/bin/x86_64-linux-gnu-ar','/usr/bin/x86_64-linux-gnu-ranlib'))
    assert ar[1:]==['qc','libtriplebit_core.a']+CORE
    assert ran[1:]==['libtriplebit_core.a']
    assert actual['ar']==[ar] and actual['ranlib']==[ran]
    return {'mode':mode,'configured':63,'core':21,'actual_compile':30,'links':8,'archive_members':21,'actual_driver_inventory':38,'actual_archive_commands':2,'complete_line_categories':grammar}

# Exact named raw correctness receipt. No timing or inferred runtime performance.
REGISTRY=["worker_deadline","memory_session_generations","memory_generation_owner","memory_session_protocol","frozen_dictionary_generations","receipt_policy","receipt_page","receipt_archive","dataset_create_atomic","receipt_rotation","receipt_cold_vacuum","managed_vacuum_prepare","resident_projection_gather_exact","overlay_estimates","checked_cursor_interior","exact_pair_replay","eager_factorized_star","swar_decode_default","swar_decode_scalar","engine","managed_recovery_rounds","managed_contention","managed_write_admission","recorded_write_phases","recorded_write_phases_paged","recorded_write_phases_collision","personalized_rank","embedded_graph_write_admission","lubm_scale_correctness","recorded_storage_reserve","receipt_identity_verify","catalog_identity_verify","blank_namespace_verify","static_verify","static_backup_verify","static_copy_verify","live_wal_verify","checkpoint_buffered_wal","checkpoint_spill_order","vacuum_verify","runtime_multibgp_reference","personalized_rank_cli","personalized_rank_http","sum_error_semantics","sum_error_http","avg_error_semantics","avg_error_http","iri_percent_lexical","sequence_zero_length_domain","audit_rollover","command_surface","post_publish_fsync","update_preview_limit","guarded_recorded_limit","guarded_write_process","recorded_append_http","recorded_append_sdk","explain_sdk","supply_chain_demo","supply_chain_query_only","disk_term_pages","partial_group_counts","managed_join_degree_cache","managed_wal_selectivity","local_recovery_report_json","managed_http_transport_accounting","managed_http_mixed_workload","managed_http_fixed_load","managed_http_maintenance_recovery","managed_http_wal_matched_load","memory_http_worker_test","memory_version_switch_test","memory_named_graph_test","memory_predicate_subset_test","memory_metrics_test"]
UINT=r'(?:0|[1-9][0-9]*)'
def uint(s):
    assert re.fullmatch(UINT,s) and int(s)<2**64
    return int(s)
def fnv(rows):
    h=14695981039346656037
    for row in rows:
        for c in row:
            for b in c.encode()+b'\0':h=(h^b)*1099511628211&((1<<64)-1)
        h=(h^255)*1099511628211&((1<<64)-1)
    return h
def lasttest_section(raw):
    starts=list(re.finditer(r'(?m)^(\d+)/(\d+) Testing: ([\w-]+)$',raw))
    assert len(starts)==len(NAMES) and sorted(m.group(3) for m in starts)==sorted(NAMES)
    assert 'RPG' not in raw[:starts[0].start()]
    endpoint=None
    for i,m in enumerate(starts):
        name=m.group(3);sec=raw[m.end():starts[i+1].start() if i+1<len(starts) else len(raw)]
        assert int(m.group(2))==75 and int(m.group(1))==REGISTRY.index(name)+1
        assert re.search(r'(?m)^'+re.escape(m.group(1)+'/'+m.group(2)+' Test: '+name)+r'$',sec)
        assert sec.count('Test Passed.')==1 and '<end of output>' in sec
        assert re.search(r'(?m)^"'+re.escape(name)+r'" start time: .+$',sec) and re.search(r'(?m)^"'+re.escape(name)+r'" end time: .+$',sec) and re.search(r'(?m)^"'+re.escape(name)+r'" time elapsed: .+$',sec)
        b=sec.index('Output:\n');e=sec.index('<end of output>')
        assert 'RPG' not in sec[:b]+sec[e:]
        if name=='resident_projection_gather_exact':endpoint=sec[b:e]
        else:
            assert 'RPG' not in sec
            if name=='engine':assert sec[b:e].splitlines().count('TripleBit engine tests passed')==1
    assert endpoint is not None and endpoint.splitlines().count(PASS)==1
    return endpoint
PASS='RPG_EXACT_PASS private diagnostics no timing'
def iri(kind,i):return '<urn:rpg:'+kind+':'+str(i).zfill(5)+'>'
def expected_scenes():
    result={}
    def add(n,rows,route,direct,skipped=0):
        result[n]={'rows':rows,'route':route,'direct':direct,'skipped':skipped,
                   'ordered':fnv(rows),'bag':fnv(sorted(rows))}
    def scan(n):return [[iri('o',i),iri('s',i),iri('s',i)] for i in range(n)]
    def merge(n):return [[iri('leaf1',i),iri('h',i),iri('h',i)] for i in range(n)]
    dense=scan(256)
    add('sparse1',scan(1),2,True)
    add('dense-scan256',dense,2,True)
    add('scan-window',dense[65:194],2,True,65)
    add('zero-limit',[],0,False)
    add('projection0',[[] for _ in range(256)],2,False)
    add('missing',[],0,False)
    a,b=iri('e',0),iri('e',1)
    add('repeated-column-filter',[[a,a],[b,b]],2,True)
    add('same-projection-bag',[[a,a] for _ in range(130)],2,True)
    add('distinct-fallback',[[a,a]],2,False)
    add('identity',[[]],1,False)
    d=merge(256)
    add('dense-merge256',d,6,True)
    add('join-window',d[5:15],6,True,5)
    add('skew-indexed512',merge(512),4,True)
    add('wide16',[[iri('leaf'+str(j),i) for j in range(16)] for i in range(32)],6,True)
    add('semijoin-chain',[[iri('c3',i),iri('c0',i),iri('c0',i)] for i in range(16)],5,True)
    add('noop-generation',scan(2),2,True)
    add('disk-fallback',scan(16),2,False)
    assert len(result)==17
    return result
def verify_native(raw,mode):
    want_feature=mode in ('on','ondiag','san')
    want_diag=mode in ('offdiag','ondiag')
    expected=expected_scenes();records={};counts={};passed=0
    for line in raw.splitlines():
        if 'RPG' not in line:continue
        assert line==line.lstrip()
        if line==PASS:passed+=1;continue
        x=line.split(' ')
        if x[0]=='RPG_SCENE':
            assert len(x)==6 and x[1] in expected and x[1] not in records
            label=x[1];e=expected[label]
            assert list(map(uint,x[2:]))==[len(e['rows']),e['ordered'],e['bag'],e['route']],label
            records[label]=x[2:]
        elif x[0]=='RPG_COUNTS':
            assert len(x)==6 and x[1] in expected and x[1] not in counts
            label=x[1];e=expected[label];actual=list(map(uint,x[2:]))
            want=[1,len(e['rows'])+e['skipped'],len(e['rows']),e['skipped']] if want_feature and e['direct'] else [0,0,0,0]
            assert actual==want,label
            counts[label]=actual
        else:raise AssertionError(('unrecognized RPG marker',line))
    assert list(records)==list(expected) and passed==1
    assert list(counts)==(list(expected) if want_diag else [])
    return {'mode':mode,'results':records,'counts':counts,'native_correctness_only':True,'engine_p0_named_pass':True}
def cross_mode(receipts):
    assert set(receipts)=={'off','on','offdiag','ondiag','san'}
    first=receipts['off']
    assert all(r['mode']==mode and r['results']==first['results'] and r['engine_p0_named_pass'] is True for mode,r in receipts.items())
    return True
def main():
    mode,compiler,out,stage=sys.argv[1:];out=Path(out)
    assert mode in ('off','on','offdiag','ondiag','san')
    assert compiler==('/usr/bin/clang++' if mode=='san' else '/usr/bin/x86_64-linux-gnu-g++-13')
    assert (out/'compiler.driver').read_text().splitlines()[0]==compiler
    commands=json.loads((out/'compile_commands.json').read_text());configured(commands,mode,compiler)
    if stage=='build':
        assert (out/'build-pipe-status.txt').read_text().split()==['0','0']
        links={p.stem:p.read_text() for p in (out/'links').glob('*.txt')}
        result=check_build(commands,(out/'build.txt').read_text().splitlines(),links,mode,compiler)
        (out/'actual-build.json').write_text(json.dumps(result,sort_keys=True)+'\n')
        return
    assert stage=='receipt'
    assert (out/'ctest-pipe-status.txt').read_text().split()==['0','0']
    inventory=json.loads((out/'ctest-inventory.json').read_text())['tests']
    assert [t['name'] for t in inventory]==REGISTRY
    suite=ET.parse(out/'ctest.junit.xml').getroot();cases=suite.findall('.//testcase')
    assert sorted(c.attrib['name'] for c in cases)==sorted(NAMES)
    assert suite.attrib['tests']==str(len(NAMES)) and suite.attrib['failures']==suite.attrib['skipped']=='0'
    assert all(not list(c.findall('failure')+c.findall('error')+c.findall('skipped')) and c.attrib.get('status')=='run' for c in cases)
    limits=(out/'actual-process-limits.txt').read_text()
    assert re.search(r'^Max address space +unlimited +unlimited +bytes',limits,re.M) if mode=='san' else re.search(r'^Max address space +268435456 +1073741824 +bytes',limits,re.M)
    resource=(out/'resource.txt').read_text()
    assert re.findall(r'^\s*Exit status: (\d+)\s*$',resource,re.M)==['0']
    result=verify_native(lasttest_section((out/'last-test.log').read_text()),mode)
    (out/'receipt.json').write_text(json.dumps(result,sort_keys=True)+'\n')
if __name__=='__main__':main()
