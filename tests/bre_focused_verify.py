# Scope-only evidence, no timing/performance claim.
import hashlib,json,re,shlex,sys,xml.etree.ElementTree as ET
from pathlib import Path
FEATURE='TRIPLEBIT_EXPERIMENTAL_BOUND_REPEAT_ESTIMATE'
DIAG='TRIPLEBIT_TEST_BOUND_REPEAT_ESTIMATE'
TARGETS=['triplebit_bound_repeat_estimate_test','triplebit_checked_cursor_interior_test','triplebit_exact_pair_replay_test','triplebit_eager_factorized_star_test','triplebit_overlay_estimates_test','triplebit_swar_decode_test','triplebit_swar_decode_scalar_test']
NAMES=['bound_repeat_estimate_exact','checked_cursor_interior','exact_pair_replay','eager_factorized_star','overlay_estimates','swar_decode_default','swar_decode_scalar']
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
  "CMakeFiles/triplebit_bound_repeat_estimate_test.dir/tests/bound_repeat_estimate.cpp.o",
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
assert len(OBJECTS)==63 and len(set(OBJECTS))==63 and len(CORE)==21 and len(SELECTED)==29

def macro_check(a,obj,mode,link=False):
    feature=mode!='off'
    diag=mode in ('ondiag','san','endpoint')
    san=mode=='san'
    expected=(['-D'+FEATURE+'=1'] if feature else [])+(['-D'+DIAG+'=1'] if diag else [])+(['-DTRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA=1'] if mode=='endpoint' else [])+([] if san else ['-DNDEBUG'])
    if not link and obj.startswith('CMakeFiles/triplebit_swar_decode_scalar_test.dir/'):
        expected.append('-DTRIPLEBIT_FORCE_SCALAR_ID_DECODE=1')
    if not link and obj.startswith('CMakeFiles/triplebit_post_publish_fsync_fault.dir/'):
        expected.append('-Dtriplebit_post_publish_fsync_fault_EXPORTS')
    assert sorted(x for x in a if x.startswith(('-D','-U')))==sorted(expected), ('exact macro inventory',obj)
    assert ('-fsanitize=address,undefined' in a)==san
    assert all(x=='-fsanitize=address,undefined' for x in a if x.startswith('-fsanitize='))

INCLUDE_ONLY={'triplebit','triplebit_receipt_preflight_bench','triplebit_receipt_capacity_bench','triplebit_vacuum_prepare','triplebit_checked_cursor_interior_test','triplebit_exact_pair_replay_test','triplebit_eager_factorized_star_test','triplebit_embedded_admission','lubm_scale','triplebit_bench','triplebit_parallel_bench','triplebit_vector_bench','triplebit_retrieval_bench','triplebit_eager_count_bench'}
def configured(commands,mode,compiler):
    assert compiler==('/usr/bin/clang++' if mode=='san' else '/usr/bin/x86_64-linux-gnu-g++-13')
    assert len(commands)==len(OBJECTS)==63
    dirs={x['directory'] for x in commands};assert len(dirs)==1
    build=Path(next(iter(dirs)));root=build.parent
    assert build.is_absolute() and build.name=='build'
    flags=(['-D'+FEATURE+'=1'] if mode!='off' else [])+(['-D'+DIAG+'=1'] if mode in ('ondiag','san','endpoint') else [])+(['-DTRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA=1'] if mode=='endpoint' else [])
    if mode=='san':flags+=['-fsanitize=address,undefined','-fno-omit-frame-pointer']
    result={}
    for x,obj in zip(commands,OBJECTS):
        assert set(x)=={'directory','file','output','command'} and x['output']==obj
        target,source=obj.removeprefix('CMakeFiles/').split('.dir/',1);source=source[:-2]
        assert x['file']==str(root/source)
        fault=target=='triplebit_post_publish_fsync_fault'
        macros=(['-DTRIPLEBIT_FORCE_SCALAR_ID_DECODE=1'] if target=='triplebit_swar_decode_scalar_test' else [])
        if fault:macros+=['-Dtriplebit_post_publish_fsync_fault_EXPORTS']
        includes=['include','src'] if target=='triplebit_core' else ['include'] if target in INCLUDE_ONLY else ['src'] if target=='triplebit_worker_deadline_test' else [] if fault else ['src','include']
        want=[compiler]+macros+['-I'+str(root/n) for n in includes]+flags+(['-g'] if mode=='san' else ['-O3','-DNDEBUG'])+(['-fPIC'] if fault else ['-std=c++20'])+['-o',obj,'-c',str(root/source)]
        assert shlex.split(x['command'])==want,('exact complete configured recipe',obj)
        macro_check(want,obj,mode);result[obj]=want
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
    if mode!='off':a.append('-D'+FEATURE+'=1')
    if mode in ('ondiag','san','endpoint'):a.append('-D'+DIAG+'=1')
    if mode=='endpoint':a.append('-DTRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA=1')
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
    assert len(actual['driver'])==36 and len(actual['ar'])==len(actual['ranlib'])==1
    used=[]
    for obj in SELECTED:
        a=recipe[obj]
        b=[b for b in actual['driver'] if b.count('-o')==1 and '-c' in b and b[b.index('-o')+1]==obj]
        assert len(b)==1
        b=b[0]
        assert b.count('-c')==1 and b.count('-MD')==b.count('-MT')==b.count('-MF')==1
        k=b.index('-MD')
        assert k+5==b.index('-o') and b[k:k+5]==['-MD','-MT',obj,'-MF',obj+'.d']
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
    assert len(used)==36 and sorted(used)==sorted(actual['driver'])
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
    return {'mode':mode,'configured':63,'core':21,'actual_compile':29,'links':7,'archive_members':21,'actual_driver_inventory':36,'actual_archive_commands':2,'complete_line_categories':grammar}

REGISTRY=["worker_deadline","memory_session_generations","memory_generation_owner","memory_session_protocol","frozen_dictionary_generations","receipt_policy","receipt_page","receipt_archive","dataset_create_atomic","receipt_rotation","receipt_cold_vacuum","managed_vacuum_prepare","bound_repeat_estimate_exact","overlay_estimates","checked_cursor_interior","exact_pair_replay","eager_factorized_star","swar_decode_default","swar_decode_scalar","engine","managed_recovery_rounds","managed_contention","managed_write_admission","recorded_write_phases","recorded_write_phases_paged","recorded_write_phases_collision","personalized_rank","embedded_graph_write_admission","lubm_scale_correctness","recorded_storage_reserve","receipt_identity_verify","catalog_identity_verify","blank_namespace_verify","static_verify","static_backup_verify","static_copy_verify","live_wal_verify","checkpoint_buffered_wal","checkpoint_spill_order","vacuum_verify","runtime_multibgp_reference","personalized_rank_cli","personalized_rank_http","sum_error_semantics","sum_error_http","avg_error_semantics","avg_error_http","iri_percent_lexical","sequence_zero_length_domain","audit_rollover","command_surface","post_publish_fsync","update_preview_limit","guarded_recorded_limit","guarded_write_process","recorded_append_http","recorded_append_sdk","explain_sdk","supply_chain_demo","supply_chain_query_only","disk_term_pages","partial_group_counts","managed_join_degree_cache","managed_wal_selectivity","local_recovery_report_json","managed_http_transport_accounting","managed_http_mixed_workload","managed_http_fixed_load","managed_http_maintenance_recovery","managed_http_wal_matched_load","memory_http_worker_test","memory_version_switch_test","memory_named_graph_test","memory_predicate_subset_test","memory_metrics_test"]
U64=(1<<64)-1
FNV=14695981039346656037

def fnv_rows(rows):
    h=FNV
    for row in rows:
        for col in row:
            for b in col.encode()+b'\0':h=((h^b)*1099511628211)&U64
        h=((h^255)*1099511628211)&U64
    return h

def expected_cases():
    from itertools import product
    V=lambda i,j=0:f'<urn:bre:v:{i}:{j}>'
    P=lambda i:f'<urn:bre:p:{i}>'
    aligned=lambda slots,n=1,zero=999:[[V(i,0 if i>=zero else j) for i in range(slots)] for j in range(n)]
    dense=lambda slots:[[V(i,j) for i,j in enumerate(vals)] for vals in product(range(2),repeat=slots)]
    base=aligned(5);one=[[V(4)]]
    out={}
    for k in (4,6,8):
        out[f'tree{k}']=dense(k+1);out[f'chain{k}']=dense(k+1)
    rows=dense(5)
    out['duplicate-projection']=[[a[4],a[0],a[0]] for a in rows]
    out['empty-projection']=[[] for _ in rows]
    out['reverse-role-order']=rows
    edges=[(0,1),(0,2),(0,3),(2,4)];preds=[0,0,2,3];relations={}
    for (a,b),p in zip(edges,preds):
        relations.setdefault(p,set()).update(((V(a,i),V(b,j)) for i,j in product(range(2),repeat=2)))
    repeated=[]
    def go(i,bindings):
        if i==4:repeated.append([bindings[j] for j in range(5)]);return
        a,b=edges[i]
        for x,y in relations[preds[i]]:
            if (a not in bindings or bindings[a]==x) and (b not in bindings or bindings[b]==y):
                go(i+1,{**bindings,a:x,b:y})
    go(0,{});assert len(repeated)==64
    out['repeated-predicate']=repeated
    out['cycle-no-solution']=[];out['cycle-mixed']=aligned(4)
    for k in (3,4,32,33):out[f'singleton{k}']=aligned(k+1)
    out['exact-budget-end']=aligned(6,2048)
    out['scan-only-partial']=base
    out['probe-only-partial']=aligned(7,3000,5)
    out['both-partial']=aligned(6,4096)
    for x in ('known-zero','missing','domain-empty','empty-after-probe'):out[x]=[]
    for x in ('worker2','distinct','limit1'):out[x]=base
    for x in ('limit0','offset1'):out[x]=[]
    out['ask']=[['true']];out['explain']=[]
    out['forced-profile']=base;out['operator-detail']=base
    for x in ('order','filter','nested','optional'):out[x]=one
    out['union']=one+one
    out['group']=[['"1"^^<http://www.w3.org/2001/XMLSchema#integer>']]
    out['repeat-endpoint']=[]
    out['merge-star']=base;out['indexed-star']=base
    out['parallel-worker2']=aligned(5,4096)
    out['single-scan']=aligned(2)
    out['construct']=[[V(0),P(0),V(1)]]
    out['describe']=[[V(0),P(i),V(i+1)] for i in range(3)]
    out['analyzed']=base;out['disk']=base
    out['old-pin']=base;out['new-pin']=aligned(5,2);out['disk-wal']=aligned(5,2)
    out['dataset-default']=base;out['dataset-default-named-unused']=base
    out['dataset-from']=one;out['dataset-graph']=one
    out['lifecycle-baseline']=rows;out['pre-cancel']=[]
    out['callback-cancel']=None;out['callback-throw']=None;out['callback-recovery']=rows
    # Slot-specific vertices, root lane i, gA lane0 and k lane0.
    out['full-bound-warm-hit']=[[V(0,i),V(1,0),V(2,0),V(3,j)] for i in range(2) for j in range(32)]
    out['full-bound-warm-miss']=out['full-bound-warm-hit']
    return out

def parse_rows(raw):
    assert 8<=len(raw)<=16*1024*1024 and raw.startswith(b'BRE1')
    off=4
    def uint():
        nonlocal off
        assert off+4<=len(raw)
        v=int.from_bytes(raw[off:off+4],'little');off+=4;return v
    def string(n):
        nonlocal off
        assert 0<=n<=256 and off+n<=len(raw)
        v=raw[off:off+n].decode('utf-8','strict');off+=n;return v
    out={}
    while True:
        n=uint()
        if n==0:break
        label=string(n);assert re.fullmatch(r'[a-z0-9-]+',label) and label not in out
        n=uint();assert n<=8192
        rows=[]
        for _ in range(n):
            c=uint();assert c<=64
            rows.append([string(uint()) for _ in range(c)])
        out[label]=rows
    assert off==len(raw)
    return out

def native(rawlog,rowsraw,mode):
    rows=parse_rows(rowsraw);expected=expected_cases()
    assert list(rows)==list(expected),'fixed raw receipt inventory/order'
    for label,want in expected.items():
        have=rows[label]
        if want is None:assert have==rows['lifecycle-baseline'][:1],('callback prefix',label)
        else:assert sorted(have)==sorted(want),('exact independent full lexical bag',label)
    assert rows['callback-recovery']==rows['lifecycle-baseline']
    keylines=[x for x in rawlog.splitlines() if x.startswith('BRE_KEY ')]
    assert keylines==['BRE_KEY full-bound-warm-hit 1 2 3 1 3 5 1 3 5 2 2 64','BRE_KEY full-bound-warm-miss 1 2 3 0 3 5 1 3 5 2 2 64']
    assert rows['full-bound-warm-hit']==expected['full-bound-warm-hit'] and rows['full-bound-warm-miss']==expected['full-bound-warm-miss']
    lines=[x for x in rawlog.splitlines() if (x.startswith('BRE ') or x.startswith('BRE_')) and not x.startswith('BRE_KEY ')]
    assert lines[-1]==f'BRE_END {len(rows)} {len(rowsraw)}'
    assert len(lines)==len(rows)+1
    diag=mode in ('ondiag','san','endpoint')
    selected=set(['tree4','tree6','tree8','duplicate-projection','empty-projection','reverse-role-order','repeated-predicate','cycle-no-solution','cycle-mixed','singleton4','singleton32','exact-budget-end','old-pin','new-pin','dataset-default','dataset-default-named-unused','lifecycle-baseline','callback-cancel','callback-throw','callback-recovery','full-bound-warm-hit','full-bound-warm-miss'])
    nonbranch={'chain4','chain6','chain8'}
    scan={'scan-only-partial','both-partial'}
    probe={'probe-only-partial','both-partial','empty-after-probe'}
    empty={'known-zero','domain-empty','empty-after-probe'}
    primary={'tree4','tree6','tree8','duplicate-projection','empty-projection','lifecycle-baseline','callback-recovery'}
    out={}
    for (label,bag),line in zip(rows.items(),lines[:-1]):
        x=line.split(' ');assert len(x)==(20 if diag else 5) and x[:2]==['BRE',label]
        assert all(re.fullmatch(r'0|[1-9][0-9]{0,19}',y) and int(y)<=U64 for y in x[2:])
        n,order,bhash=map(int,x[2:5]);assert (n,order,bhash)==(len(bag),fnv_rows(bag),fnv_rows(sorted(bag)))
        vals=list(map(int,x[5:]))
        if diag:
            red,emp,sel,fb,part,non,sc,pr,legacy,cand,unbound,hit,miss,zh,oracle=vals
            admitted=label in selected|nonbranch|scan|probe|empty
            if mode=='endpoint':
                assert vals[:8]==[0]*8 and vals[9:]==[0]*6
                if admitted:assert legacy==1
            else:
                partial=(label in scan|probe) and label not in empty
                assert (red,emp,sel,fb,part,non,sc,pr)==(int(admitted),int(label in empty),int(label in selected),int(partial or label in nonbranch),int(partial),int(label in nonbranch),int(label in scan),int(label in probe)),('exact route receipts',label,vals)
                if admitted:assert legacy==0
                if label in selected:
                    assert cand==unbound+hit+miss and cand>0 and oracle>0 and zh<=hit
                    if label in primary:assert hit>0 and miss>0 and unbound>0
                    if label.startswith('full-bound-warm-'):assert (cand,unbound,miss,hit,oracle,zh)==(25,4,13,8,11,0)
                else:assert vals[9:]==[0]*6
        out[label]={'rows':n,'order_hash':order,'bag_hash':bhash,'counters':vals}
    return {'mode':mode,'cases':len(rows),'raw_bytes':len(rowsraw),'raw_sha256':hashlib.sha256(rowsraw).hexdigest(),'native_exact_rows_and_counts':out,'full_bound_native_receipts':keylines,'performance_claim':False}

def lasttest_section(raw):
    starts=list(re.finditer(r'(?m)^(\d+)/(\d+) Testing: ([\w-]+)$',raw))
    assert len(starts)==len(NAMES) and sorted(m[3] for m in starts)==sorted(NAMES)
    assert not re.search(r'(?m)^BRE[ _]',raw[:starts[0].start()])
    hit=None
    for i,m in enumerate(starts):
        name=m[3];sec=raw[m.end():starts[i+1].start() if i+1<len(starts) else len(raw)]
        assert int(m[2])==len(REGISTRY)==75 and int(m[1])==REGISTRY.index(name)+1
        assert len(re.findall(r'(?m)^'+re.escape(m[1]+'/'+m[2]+' Test: '+name)+r'$',sec))==1
        assert sec.count('Output:\n')==sec.count('<end of output>')==sec.count('Test Passed.')==1
        b=sec.index('Output:\n');e=sec.index('<end of output>')
        assert b<e<sec.index('Test Passed.') and 'Test Failed.' not in sec
        assert not re.search(r'(?m)^BRE[ _]',sec[:b]+sec[e:])
        assert re.search(r'(?m)^"'+re.escape(name)+r'" start time: .+$',sec[:b])
        for label in ('end time','time elapsed'):
            assert re.search(r'(?m)^"'+re.escape(name)+r'" '+label+r': .+$',sec[e:])
        if name==NAMES[0]:hit=sec[b:e]
        else:assert not re.search(r'(?m)^BRE[ _]',sec)
    assert hit is not None
    return hit
def check_resources(limits,resource,mode):
    limits=limits.splitlines();resource=resource.splitlines()
    as_rows=[line.split() for line in limits if line.startswith('Max address space')]
    assert len(as_rows)==1 and as_rows[0][:3]==['Max','address','space']
    assert as_rows[0][3:]==(['unlimited','unlimited','bytes'] if mode=='san' else ['268435456','1073741824','bytes'])
    exit_rows=[line.strip() for line in resource if line.strip().startswith('Exit status:')]
    rss_rows=[line.strip().removeprefix('Maximum resident set size (kbytes):').strip() for line in resource if line.strip().startswith('Maximum resident set size (kbytes):')]
    assert exit_rows==['Exit status: 0'] and len(rss_rows)==1 and re.fullmatch(r'[1-9][0-9]*',rss_rows[0]) and int(rss_rows[0])<=U64

def check_ctest(out,mode):
    check_resources((out/'actual-process-limits.txt').read_text(),(out/'resource.txt').read_text(),mode)
    assert (out/'ctest-pipe-status.txt').read_text().split()==['0','0']
    inv=json.loads((out/'ctest-inventory.json').read_text())['tests'];assert [t['name'] for t in inv]==REGISTRY
    root=ET.parse(out/'ctest.junit.xml').getroot()
    assert all(int(root.attrib.get(k,'0'))==0 for k in ('failures','errors','skipped','disabled'))
    assert int(root.attrib['tests'])==len(NAMES)
    cases=root.findall('.//testcase')
    assert sorted(c.attrib['name'] for c in cases)==sorted(NAMES)
    assert all(c.attrib.get('status')=='run' and not list(c.findall('failure')+c.findall('error')+c.findall('skipped')) for c in cases)
    result=native(lasttest_section((out/'last-test.log').read_text()),(out/'rows.bre').read_bytes(),mode)
    result['named_tests']=sorted(NAMES)
    (out/'receipt.json').write_text(json.dumps(result,sort_keys=True)+'\n')
def main():
    mode,compiler,out,stage=sys.argv[1:];out=Path(out)
    assert mode in ('off','on','ondiag','san','endpoint')
    commands=json.loads((out/'compile_commands.json').read_text())
    configured(commands,mode,compiler)
    if stage=='build':
        assert (out/'build-pipe-status.txt').read_text().split()==['0','0']
        links={p.stem:p.read_text() for p in (out/'links').glob('*.txt')}
        result=check_build(commands,(out/'build.txt').read_text().splitlines(),links,mode,compiler)
        (out/'actual-build.json').write_text(json.dumps(result,sort_keys=True)+'\n')
    else:
        assert stage=='receipt';check_ctest(out,mode)
if __name__=='__main__':main()
