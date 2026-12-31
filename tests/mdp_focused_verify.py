# Scope-only evidence, no timing/performance claim.
import hashlib,json,re,shlex,sys,xml.etree.ElementTree as ET
from pathlib import Path
FEATURE='TRIPLEBIT_EXPERIMENTAL_NATURAL_MERGE_DEAD_PAIR'
DIAG='TRIPLEBIT_TEST_NATURAL_MERGE_DEAD_PAIR'
TARGETS=['triplebit_natural_merge_dead_pair_test','triplebit_checked_cursor_interior_test','triplebit_exact_pair_replay_test','triplebit_eager_factorized_star_test','triplebit_overlay_estimates_test','triplebit_swar_decode_test','triplebit_swar_decode_scalar_test']
NAMES=['natural_merge_dead_pair_exact','checked_cursor_interior','exact_pair_replay','eager_factorized_star','overlay_estimates','swar_decode_default','swar_decode_scalar']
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
  "CMakeFiles/triplebit_natural_merge_dead_pair_test.dir/tests/natural_merge_dead_pair.cpp.o",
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
    assert len(actual['driver'])==36 and len(actual['ar'])==len(actual['ranlib'])==1
    used=[]
    for obj in SELECTED:
        a=recipe[obj]
        b=[b for b in actual['driver'] if b.count('-o')==1 and '-c' in b and b[b.index('-o')+1]==obj]
        assert len(b)==1
        b=b[0]
        assert b.count('-c')==1 and b.count('-MD')==b.count('-MT')==b.count('-MF')==1
        k=b.index('-MD')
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

# Exact named raw correctness receipt. No timing or inferred runtime performance.
REGISTRY=["worker_deadline","memory_session_generations","memory_generation_owner","memory_session_protocol","frozen_dictionary_generations","receipt_policy","receipt_page","receipt_archive","dataset_create_atomic","receipt_rotation","receipt_cold_vacuum","managed_vacuum_prepare","natural_merge_dead_pair_exact","overlay_estimates","checked_cursor_interior","exact_pair_replay","eager_factorized_star","swar_decode_default","swar_decode_scalar","engine","managed_recovery_rounds","managed_contention","managed_write_admission","recorded_write_phases","recorded_write_phases_paged","recorded_write_phases_collision","personalized_rank","embedded_graph_write_admission","lubm_scale_correctness","recorded_storage_reserve","receipt_identity_verify","catalog_identity_verify","blank_namespace_verify","static_verify","static_backup_verify","static_copy_verify","live_wal_verify","checkpoint_buffered_wal","checkpoint_spill_order","vacuum_verify","runtime_multibgp_reference","personalized_rank_cli","personalized_rank_http","sum_error_semantics","sum_error_http","avg_error_semantics","avg_error_http","iri_percent_lexical","sequence_zero_length_domain","audit_rollover","command_surface","post_publish_fsync","update_preview_limit","guarded_recorded_limit","guarded_write_process","recorded_append_http","recorded_append_sdk","explain_sdk","supply_chain_demo","supply_chain_query_only","disk_term_pages","partial_group_counts","managed_join_degree_cache","managed_wal_selectivity","local_recovery_report_json","managed_http_transport_accounting","managed_http_mixed_workload","managed_http_fixed_load","managed_http_maintenance_recovery","managed_http_wal_matched_load","memory_http_worker_test","memory_version_switch_test","memory_named_graph_test","memory_predicate_subset_test","memory_metrics_test"]
UINT=r'(?:0|[1-9][0-9]*)'
PASS='MDP_EXACT_PASS private diagnostics no timing'
CONTROLS='MDP_CONTROLS exact nested ordered forced ask cancel callback old-generation disk'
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
def expected_scenes():
    term=lambda kind,i:f'<urn:mdp:{kind}:{i}>'
    row=lambda last,first=0:[[term('v',last),term('v',first),term('v',first)]]
    chain=lambda n:[(i,i+1) for i in range(n)]
    star=lambda n:[(0,i+1) for i in range(n)]
    rev=lambda n:[(i%2,1-i%2) for i in range(n)]
    disjoint=lambda n:[(2*i,2*i+1) for i in range(n)]
    out={}
    def add(label,route,edges,rows,est='0:1:1',first=None,admitted=True,omit=False,skipped=False,operators=()):
        n=len(edges);visits=n*(n-1)//2 if admitted else 0
        eligible=sum((a in (c,d))!=(b in (c,d)) for i,(a,b) in enumerate(edges) for c,d in edges[i+1:]) if admitted else 0
        if first is None:first='-' if route in (0,6) else est.split(':')[0] if est!='-' else '0'
        out[label]={'route':route,'workers':0 if route==0 else 1,'first':first,'estimate':est,'n':n,'rows':rows,'ordered':fnv(rows),'bag':fnv(sorted(rows)),'profile':[0 if skipped else 1,int(admitted),0,visits,eligible],'omit':omit,'operators':list(operators)}
    for n in (2,8,15,16,17,31,32):add('chain'+str(n),6 if n==2 else 5,chain(n),row(n))
    add('cycle32',5,chain(32)[:-1]+[(31,0)],row(0))
    add('disjoint32',5,disjoint(32),row(63),est='-')
    add('disjoint33',5,disjoint(33),row(65),est='-',admitted=False)
    for n in (15,16,32,33):add('star'+str(n),6,star(n),row(n),est='-' if n==33 else '0:1:1',admitted=n!=33,omit=n in (16,32))
    add('star-15-ratio',6,star(16),row(16),est='1:0:1',omit=True)
    add('star-16-ratio',4,star(16),row(16),est='1:0:1')
    add('two-hubs32',5,[(i%2,i+2) for i in range(32)],row(33),est='0:2:1')
    add('identical-reversed32',6,rev(32),row(0),est='-')
    add('dense-repeated-opposite',6,star(16)[:-1]+[(0,2)],row(2))
    add('skew-chain16',5,chain(16),row(16),est='1:0:1')
    add('repeated-predicate',6,rev(32),row(0),est='-')
    add('same-predicate-independent-leaf',6,star(16),row(1),omit=True)
    add('reordered-independent-leaf',6,list(reversed(star(16))),row(16),omit=True)
    mixed=[(b,a) if i%2 and i+1<16 else (a,b) for i,(a,b) in enumerate(star(16))]
    add('mixed-direction-independent-leaf',6,mixed,row(16),omit=True)
    interior=chain(16)[:1]+chain(16)[2:]+chain(16)[1:2]
    add('global-hub-interior-reject',5,interior,row(2),est='0:15:1')
    double=chain(16);double[-1]=(0,1);double[7]=(7,17)
    add('two-endpoint-witness-legacy',5,double,row(1))
    add('disjoint-endpoint-witness',5,chain(16),row(16))
    add('no-stats',6,star(16),row(16),est='-',admitted=False)
    add('known-bound-hub',6,star(16),row(16),est='-',admitted=False)
    add('variable-predicate-hub',5,star(16),row(16)*16,est='-',first='1',admitted=False)
    add('same-endpoint',6,star(16),[],est='-',admitted=False)
    add('missing',0,star(16),[],est='-',admitted=False,skipped=True)
    add('distinct',6,star(16),row(16))
    add('limit',6,star(16),row(16))
    add('offset',6,star(16),[],operators=('offset',))
    add('zero-limit',0,star(16),[],est='-',admitted=False,skipped=True)
    add('requested2',6,star(16),row(16))
    add('known-bound-endpoint',5,chain(16),row(16,1),est='-',admitted=False)
    add('variable-predicate',5,chain(16),row(16),est='-',first='1',admitted=False)
    add('same-endpoint-chain',5,chain(16),[],est='-',admitted=False)
    add('chain-no-stats',5,chain(16),row(16),est='-',admitted=False)
    multi=row(16)+[[term('leaf',15),term('hub',1),term('hub',1)]]
    add('two-key-bag',6,star(16),multi,est='0:1:2',omit=True)
    add('changed-no-stats',6,star(16),row(16)+multi,est='-',admitted=False)
    add('retained-old',6,star(16),multi,est='0:1:2',omit=True)
    add('disk',4,star(16),row(16))
    assert len(out)==45
    # Exact public natural-root witness path, independently derived from actual query slots
    # and first/last endpoint support. Every unlisted scene retains no witness.
    witness={label:[1,0,out[label]['n']-2] for label in out if out[label]['omit']}
    witness['star-16-ratio']=[1,0,14]
    for label in ('chain16','chain17','chain31','chain32','skew-chain16',
                  'same-endpoint-chain','disjoint-endpoint-witness'):
        witness[label]=[1,1,0]
    witness['global-hub-interior-reject']=[1,1,1]
    witness['two-endpoint-witness-legacy']=[1,0,0]
    for label,e in out.items():e['witness']=witness.get(label,[0,0,0])
    return out
def plan_wire(w,e):
    parts=w.split(';');h=parts[0].split(',');assert len(h)==6
    route,workers,first,est,n,op=h
    assert (uint(route),uint(workers),first,est,uint(n),uint(op))==(e['route'],e['workers'],e['first'],e['estimate'],e['n'],len(e['operators']))
    assert len(parts)==1+e['n']+len(e['operators']) and parts[1+e['n']:]==e['operators']
    if est!='-':
        i,j,r=map(uint,est.split(':'));assert i<e['n'] and j<e['n'] and i!=j and r>0
    for p in parts[1:1+e['n']]:
        a=p.split(',');assert len(a)==5
        for v in a[:3]:uint(v)
        for ep in a[3:]:
            if ep!='-':
                v=ep.split(':');assert len(v)==2 and all(uint(x)>0 for x in v)
    return w
def lasttest_section(raw):
    starts=list(re.finditer(r'(?m)^(\d+)/(\d+) Testing: ([\w-]+)$',raw))
    assert len(starts)==len(NAMES) and sorted(m.group(3) for m in starts)==sorted(NAMES)
    assert 'MDP_' not in raw[:starts[0].start()]
    endpoint=None
    for i,m in enumerate(starts):
        name=m.group(3);sec=raw[m.end():starts[i+1].start() if i+1<len(starts) else len(raw)]
        assert int(m.group(2))==75 and int(m.group(1))==REGISTRY.index(name)+1
        assert re.search(r'(?m)^'+re.escape(m.group(1)+'/'+m.group(2)+' Test: '+name)+r'$',sec)
        assert sec.count('Test Passed.')==1 and '<end of output>' in sec
        assert re.search(r'(?m)^"'+re.escape(name)+r'" start time: .+$',sec) and re.search(r'(?m)^"'+re.escape(name)+r'" end time: .+$',sec) and re.search(r'(?m)^"'+re.escape(name)+r'" time elapsed: .+$',sec)
        b=sec.index('Output:\n');e=sec.index('<end of output>')
        assert 'MDP_' not in sec[:b]+sec[e:]
        if name=='natural_merge_dead_pair_exact':endpoint=sec[b:e]
        else:assert 'MDP_' not in sec
    assert endpoint is not None and endpoint.splitlines().count(PASS)==1
    return endpoint
def verify_native(raw,mode):
    want_feature=mode in ('on','ondiag','san')
    want_diag=mode in ('offdiag','ondiag')
    expected=expected_scenes();records={};counts={};witness={};forced=[];controls=passed=0
    for line in raw.splitlines():
        if 'MDP' not in line:continue
        assert line==line.lstrip()
        if line==PASS:passed+=1;continue
        if line==CONTROLS:controls+=1;continue
        x=line.split(' ')
        if x[0]=='MDP_SCENE':
            assert len(x)==6 and x[1] in expected and x[1] not in records
            label=x[1];e=expected[label]
            assert list(map(uint,x[2:5]))==[len(e['rows']),e['ordered'],e['bag']]
            assert x[5]==plan_wire(x[5],e)
            records[label]=x[2:]
        elif x[0]=='MDP_COUNTS':
            assert len(x)==12 and x[1] in expected and x[1] not in counts
            label=x[1];e=expected[label];actual=list(map(uint,x[2:]))
            assert actual[:5]==e['profile']
            target=[0,0,1,0,0] if want_feature and e['omit'] else e['profile']
            assert actual[5:]==target,label
            counts[label]=actual
        elif x[0]=='MDP_WITNESS':
            assert len(x)==5 and x[1] in expected and x[1] not in witness
            label=x[1];actual=list(map(uint,x[2:]))
            assert actual==(expected[label]['witness'] if want_feature else [0,0,0]),label
            witness[label]=actual
        elif x[0]=='MDP_FORCED':
            assert len(x)==4 and len(forced)<2
            e=dict(expected['star16']);route=(6,4)[len(forced)];e['route']=route;e['first']='-' if route==6 else '0'
            assert uint(x[1])==route and uint(x[2])==e['bag'] and x[3]==plan_wire(x[3],e)
            forced.append(x[1:])
        else:raise AssertionError(('unrecognized MDP marker',line))
    assert list(records)==list(expected) and passed==controls==1 and len(forced)==2
    assert list(counts)==list(witness)==(list(expected) if want_diag else [])
    return {'mode':mode,'results':records,'counts':counts,'witness':witness,'forced':forced,'controls':controls,'native_correctness_only':True}
def cross_mode(receipts):
    assert set(receipts)=={'off','on','offdiag','ondiag','san'}
    first=receipts['off']
    assert all(r['mode']==mode and (r['results'],r['forced'])==(first['results'],first['forced']) for mode,r in receipts.items())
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
