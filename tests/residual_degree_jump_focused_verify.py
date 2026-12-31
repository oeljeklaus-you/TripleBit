# Degree-jump diagnostic correctness-only. Preserve qualified V3 baseline and closed compile grammar; no product planner change.
import hashlib,json,re,shlex,sys,xml.etree.ElementTree as ET
from pathlib import Path
TARGETS=['triplebit_checked_cursor_interior_test','triplebit_exact_pair_replay_test','triplebit_eager_factorized_star_test','triplebit_overlay_estimates_test','triplebit_swar_decode_test','triplebit_swar_decode_scalar_test']
NAMES=['checked_cursor_interior','exact_pair_replay','eager_factorized_star','overlay_estimates','swar_decode_default','swar_decode_scalar']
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
assert len(OBJECTS)==62 and len(set(OBJECTS))==62 and len(CORE)==21 and len(SELECTED)==28

def macro_check(a,obj,mode,link=False):
    san=mode=='san'
    expected=[] if san else ['-DNDEBUG']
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
    assert len(commands)==len(OBJECTS)==62
    dirs={x['directory'] for x in commands};assert len(dirs)==1
    build=Path(next(iter(dirs)));root=build.parent
    assert build.is_absolute() and build.name=='build'
    flags=[]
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
    assert len(actual['driver'])==34 and len(actual['ar'])==len(actual['ranlib'])==1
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
    assert len(used)==34 and sorted(used)==sorted(actual['driver'])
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
    return {'mode':mode,'configured':62,'core':21,'actual_compile':28,'links':6,'archive_members':21,'actual_driver_inventory':34,'actual_archive_commands':2,'complete_line_categories':grammar}

REGISTRY=["worker_deadline","memory_session_generations","memory_generation_owner","memory_session_protocol","frozen_dictionary_generations","receipt_policy","receipt_page","receipt_archive","dataset_create_atomic","receipt_rotation","receipt_cold_vacuum","managed_vacuum_prepare","overlay_estimates","checked_cursor_interior","exact_pair_replay","eager_factorized_star","swar_decode_default","swar_decode_scalar","engine","managed_recovery_rounds","managed_contention","managed_write_admission","recorded_write_phases","recorded_write_phases_paged","recorded_write_phases_collision","personalized_rank","embedded_graph_write_admission","lubm_scale_correctness","recorded_storage_reserve","receipt_identity_verify","catalog_identity_verify","blank_namespace_verify","static_verify","static_backup_verify","static_copy_verify","live_wal_verify","checkpoint_buffered_wal","checkpoint_spill_order","vacuum_verify","runtime_multibgp_reference","personalized_rank_cli","personalized_rank_http","sum_error_semantics","sum_error_http","avg_error_semantics","avg_error_http","iri_percent_lexical","sequence_zero_length_domain","audit_rollover","command_surface","post_publish_fsync","update_preview_limit","guarded_recorded_limit","guarded_write_process","recorded_append_http","recorded_append_sdk","explain_sdk","supply_chain_demo","supply_chain_query_only","disk_term_pages","partial_group_counts","managed_join_degree_cache","managed_wal_selectivity","local_recovery_report_json","managed_http_transport_accounting","managed_http_mixed_workload","managed_http_fixed_load","managed_http_maintenance_recovery","managed_http_wal_matched_load","memory_http_worker_test","memory_version_switch_test","memory_named_graph_test","memory_predicate_subset_test","memory_metrics_test"]

# Exact finite native receipt, independent fixture arithmetic and lexical digest.
def uint(s):
    assert s.isascii() and re.fullmatch(r'0|[1-9][0-9]{0,19}',s)
    n=int(s);assert n<2**64
    return n
def specs():
    for n in (0,1,32):
        for inv in (0,1):
            for three in (0,1):
                for sw in (0,1):
                    yield(n,inv,three,sw,1)
            if n==1 and inv==0:
                yield(n,inv,0,0,0)
                yield(n,inv,1,0,0)
def oracle(n,three):
    h=14695981039346656037
    mask=(1<<64)-1
    def term(k,i):return ('<urn:cal:'+k+':'+f'{i:04d}'+'>').encode('ascii')+b'\x00'
    for j in range(n):
        hub=term('h',2+2*j)
        for a in range(33+32*j,65+32*j):
            for b in range(33+32*j,65+32*j):
                for v in term('a',a)+hub+term('b',b)+(term('c',b) if three else b'')+b'\xff':
                    h=((h^v)*1099511628211)&mask
    return n*1024,h
def expected_wire(inv,three,sw,analyzed):
    route=5 if three else 6
    qi=0 if sw else 1
    first=str(qi if analyzed else 0) if three else '-'
    pair=f'{qi}:2:1057' if three else '0:1:32768'
    if not analyzed:pair='-'
    fields=[f'{route},1,{first},{pair}']
    for k in (('q','p') if sw else ('p','q'))+(('r',) if three else ()):
        # Each fixed predicate has exactly 1057 rows in two 1024-row blocks.
        hubobj=(k=='p' and not inv) or (k=='q' and inv)
        so,os=(0,2) if not three and hubobj else (2,0)
        if not analyzed:stats='-:-'
        elif k=='r':stats='1057:1:1057:1'
        elif hubobj:stats='1057:1:33:33'
        else:stats='33:33:1057:1'
        fields.append(f'1057:{so}:{os}:{stats}')
    return ';'.join(fields)
def verify_calibration_baseline(raw):
    assert raw.endswith('\n') and '\r' not in raw
    lines=raw.splitlines();scenes=list(specs())
    assert len(scenes)==26 and len(lines)==27 and lines[-1]=='CALIBRATION_END 26'
    result=[]
    for line,(n,inv,three,sw,analyzed) in zip(lines,scenes):
        v=line.split(' ');assert all(v) and len(v)==16+(3 if three else 2)
        assert v[0]=='CALIBRATION' and tuple(map(uint,v[1:6]))==(n,inv,three,sw,analyzed)
        rows,digest=oracle(n,three)
        assert tuple(map(uint,v[6:8]))==(rows,digest)
        assert v[8]==expected_wire(inv,three,sw,analyzed)
        route=5 if three else 6
        assert tuple(map(uint,v[9:15]))==(route,1,rows,rows,0,0)
        peak=uint(v[15]);assert peak<=66
        scans=[]
        for field in v[16:]:
            counters=list(map(uint,field.split(':')));assert len(counters)==6
            reduction_opens,reduction_rows,merge_opens,merge_rows,probe_opens,probe_rows=counters
            # Rows and opens are actual receipts. Only source-proven invariants,
            # not hypothetical dynamic seed/reduction work counts.
            if three:assert merge_opens==merge_rows==0
            else:assert reduction_opens==reduction_rows==0 and merge_opens>0
            if three and n==0:assert probe_opens==probe_rows==0
            scans.append(counters)
        if three:assert sum(a[0] for a in scans)>0
        result.append({'scene':[n,inv,three,sw,analyzed],'rows':rows,'digest':str(digest),'plan':v[8],'actual_strategy':route,'peak_merge_rows':peak,'scan_counters':scans})
    return {'native_exact':result,'scenes':26,'performance_claim':False}

BASELINE_SHA='f7bb44bcce2deecb465a543a24eabfb176cd3317ad3c513bd73300ae27bac397'
PARENT='c488ccf8c06819e51d739878225f368909c0ad56'
PARENT_TREE='109d22dd74be764bb604a05f738b98ec49ecacb1'
KNOWN_SOURCE={
    'include/triplebit.hpp':'f6d438f798418ddb53645c56530a6e0026787872',
    'src/storage/graph.hpp':'2eb13e832e97637ba609c209642ede913aeb0521',
    'src/storage/storage.cpp':'6d414290cb474d84ce6c06ff569458dc419b3788',
    'tests/residual_overlap_calibration.cpp':'043850ede46506ab7ac7d1df052cc257adf08a65',
    'tests/residual_degree_jump_diagnostic.cpp':'4d652a43c86827de203e748747dd0920e4e90511',
}
NEW_WORKFLOW='.github/workflows/residual-degree-jump-focused.yml'
NEW_RECEIVER='tests/residual_degree_jump_focused_verify.py'
SOURCE_SCOPE='Unchanged c488 planner; pinned genuine analyzed donor with uniform diagnostic friends only. 26 original calibration scenes and 26 degree-jump records, four primitive controls. Same fresh owner, correctness only; no performance or execution plan change.'
def exact_lines(out,name):
    raw=(out/name).read_bytes().decode('ascii')
    assert raw.endswith('\n') and '\r' not in raw and '\x00' not in raw
    ls=raw.split('\n')[:-1]
    assert all(ls) and raw=='\n'.join(ls)+'\n'
    return ls
def check_source(out):
    source=exact_lines(out,'source.txt')
    assert len(source)==4 and all(re.fullmatch(r'[0-9a-f]{40}',x) for x in source)
    assert source[1]==PARENT and source[3]==PARENT_TREE and source[0]!=PARENT and source[2]!=PARENT_TREE
    expected=sorted(set(KNOWN_SOURCE)|{NEW_WORKFLOW,NEW_RECEIVER})
    paths=exact_lines(out,'paths.txt')
    assert paths==[('M' if p.startswith(('include/','src/')) else 'A')+'\t'+p for p in expected]
    leaves=exact_lines(out,'source-leaves.txt')
    assert len(leaves)==len(expected)==7
    actual={}
    for row in leaves:
        m=re.fullmatch(r'100644 blob ([0-9a-f]{40})\t([^\t]+)',row);assert m
        assert m[2] not in actual
        actual[m[2]]=m[1]
    assert sorted(actual)==expected
    for k,s in KNOWN_SOURCE.items():assert actual[k]==s
    assert exact_lines(out,'scope.txt')==[SOURCE_SCOPE]
    # The two self-referential workflow/receiver leaf IDs are independently pinned
    # by exact root tree/readback. Workflow itself verifies the receiver blob.
    return {'head':source[0],'parent':source[1],'tree':source[2],'parent_tree':source[3],'leaves':actual}

def counters(field):
    c=list(map(uint,field.split(':')));assert len(c)==10
    jumps,decode,headers,attempt,call,eq,advance,end,lt,peq=c
    assert jumps<=40 and decode<=320 and headers<=jumps
    assert attempt<=80 and call<=attempt
    assert eq<=640 and advance<=eq and end<=720 and lt<=320 and peq<=80
    return c

def verify_native(raw):
    assert raw.endswith('\n') and '\r' not in raw and '\x00' not in raw
    lines=raw.split('\n')[:-1]
    assert len(lines)==60 and all(lines)
    scene_specs=list(specs())
    base=[]
    degree=[]
    # Insertion order: anchor + vocab + 66 hubs + 3*1057 leaves = 3239 IDs,
    # then new predicates p,q,r are allocated at 3240,3241,3242.
    for i,scene in enumerate(scene_specs):
        n,inv,three,sw,analyzed=scene
        baseline,line=lines[2*i:2*i+2];base.append(baseline)
        v=line.split(' ');assert all(v) and len(v)==21
        assert v[0]=='DEGREE_JUMP' and tuple(map(uint,v[1:6]))==scene
        c=counters(v[20])
        if not analyzed or not three:
            why='NO_STATS' if not analyzed else 'TWO_PATTERN'
            assert v[6:11]==['UNKNOWN','BYPASS',why,'0','NO_COMPARISON']
            assert v[11:20]==['-']*9 and c==[0]*10
            degree.append({'scene':list(scene),'phase':'BYPASS','status':'UNKNOWN','reason':why,'native_attempts':0,'counters':c})
            continue
        assert v[6:11]==['EXACT','NATIVE','NONE','1','ROUNDED_EXPLAIN_HYPOTHETICAL']
        assert tuple(map(uint,v[11].split(':')))==(3240,3241,1-inv,inv)
        assert tuple(map(uint,v[12].split(':')))==(3241,3242,1-inv,0)
        exact=1024*n
        assert tuple(map(uint,v[13:20]))==(1057,1057,exact,1057,1057+exact,2114,int(n<32))
        # Exact ordinal and posting responsibilities. Hash equality visits are
        # actual observations only; the end/advance identity follows the loop.
        assert c[:5]==[33,64,1,66,66]
        assert c[5]-c[6]==(66 if inv else 33+n) and c[7]==c[6]+c[4]
        assert c[8:]==[66+n,33+n]
        degree.append({'scene':list(scene),'phase':'NATIVE','status':'EXACT','native_attempts':1,
            'challenger_ids_and_roles':v[11],'incumbent_ids_and_roles':v[12],
            'challenger_seed':1057,'incumbent_seed':1057,'exact_rows':exact,
            'incumbent_rounded_explain_rows':1057,'challenger_exact_cost':1057+exact,
            'incumbent_rounded_explain_cost':2114,'hypothetical_win':n<32,'counters':c})
    assert lines[52:55]==['CALIBRATION_END 26','DEGREE_JUMP_END 26','DEGREE_JUMP_PURE geometry posting arithmetic PASS']
    base.append(lines[52])
    baseline='\n'.join(base)+'\n'
    assert hashlib.sha256(baseline.encode('ascii')).hexdigest()==BASELINE_SHA
    result=verify_calibration_baseline(baseline)
    controls=[]
    expected=[
        ('boundary','EXACT','NATIVE','NONE',1032,1032,[2,0,2,4,4]),
        ('split','EXACT','NATIVE','NONE',1033,1033,[2,2,1,4,4]),
        ('sparse','UNKNOWN','NATIVE_REFUSAL','ADMISSION',2,0,[0,0,0,0,0]),
        ('wah','UNKNOWN','NATIVE_REFUSAL','POSTING',16,0,[1,0,1,1,1])]
    for line,w in zip(lines[55:59],expected):
        label,status,phase,reason,rows,exact,prefix=w
        v=line.split(' ');assert all(v) and len(v)==9
        assert v[:5]==['DEGREE_JUMP_PRIMITIVE',label,status,phase,reason]
        assert tuple(map(uint,v[5:8]))==(rows,exact,1)
        c=counters(v[8]);assert c[:5]==prefix
        if status=='EXACT':
            assert c[5]-c[6]==4 and c[7]==c[6]+4 and c[8:]==[8,4]
        elif label=='sparse':assert c==[0]*10
        else:assert c[5]-c[6]==1 and c[7]==c[6]+1 and c[8:]==[0,0]
        controls.append({'label':label,'status':status,'phase':phase,'reason':reason,
            'lexical_rows':rows,'reported_rows':exact,'native_attempts':1,'counters':c})
    assert lines[59]=='DEGREE_JUMP_PRIMITIVE_END 4'
    result.update({'baseline_sha256':BASELINE_SHA,'degree_jump_records':degree,'primitive_records':controls,
        'pure_geometry_posting_arithmetic':'PASS','performance_claim':False,
        'plan_or_execution_changed':False,'comparison_scope':'rounded EXPLAIN hypothetical only'})
    return result

def check_resources(limits,resource,mode):
    limits=limits.splitlines();resource=resource.splitlines()
    as_rows=[line.split() for line in limits if line.startswith('Max address space')]
    assert len(as_rows)==1 and as_rows[0][:3]==['Max','address','space']
    assert as_rows[0][3:]==(['unlimited','unlimited','bytes'] if mode=='san' else ['268435456','1073741824','bytes'])
    exit_rows=[line.strip() for line in resource if line.strip().startswith('Exit status:')]
    rss_rows=[line.strip().removeprefix('Maximum resident set size (kbytes):').strip() for line in resource if line.strip().startswith('Maximum resident set size (kbytes):')]
    assert exit_rows==['Exit status: 0'] and len(rss_rows)==1 and 0<uint(rss_rows[0])<=1048576
def check_ctest(out,mode):
    assert (out/'ctest-pipe-status.txt').read_text().split()==['0','0']
    check_resources((out/'actual-process-limits.txt').read_text(),(out/'ctest-resource.txt').read_text(),mode)
    inv=json.loads((out/'ctest-inventory.json').read_text())['tests'];assert [t['name'] for t in inv]==REGISTRY and len(REGISTRY)==74
    root=ET.parse(out/'ctest.junit.xml').getroot()
    assert all(int(root.attrib.get(k,'0'))==0 for k in ('failures','errors','skipped','disabled'))
    assert int(root.attrib['tests'])==len(NAMES)==6
    cases=root.findall('.//testcase')
    assert sorted(c.attrib['name'] for c in cases)==sorted(NAMES)
    assert all(c.attrib.get('status')=='run' and not list(c.findall('failure')+c.findall('error')+c.findall('skipped')) for c in cases)
    raw=(out/'last-test.log').read_text()
    starts=list(re.finditer(r'(?m)^(\d+)/(\d+) Testing: ([\w-]+)$',raw))
    assert len(starts)==6 and sorted(m[3] for m in starts)==sorted(NAMES)
    for i,m in enumerate(starts):
        sec=raw[m.end():starts[i+1].start() if i+1<len(starts) else len(raw)]
        assert int(m[2])==74 and int(m[1])==REGISTRY.index(m[3])+1
        assert sec.count('Output:\n')==sec.count('<end of output>')==sec.count('Test Passed.')==1
        assert 'Test Failed.' not in sec and 'CALIBRATION' not in sec
def check_helper_identity(out,stage):
    # Exact two canonical SHA records; no duplicate, alternate name, binary marker,
    # extra path, malformed digest or trailing/missing newline.
    paths=['build/residual_degree_jump_diagnostic','build/libtriplebit_core.a']
    hashes=(out/'helper.sha256').read_bytes().decode('ascii')
    rows=hashes.splitlines()
    assert hashes==''.join(line+'\n' for line in rows) and len(rows)==2
    for line,path in zip(rows,paths):
        m=re.fullmatch(r'([0-9a-f]{64})  '+re.escape(path),line)
        assert m is not None
    assert len({line.split('  ',1)[1] for line in rows})==2
    checked=(out/('helper-build-sha-check.txt' if stage=='build' else 'helper-run-sha-check.txt')).read_bytes()
    assert checked==''.join(p+': OK\n' for p in paths).encode('ascii')
    elf=(out/'helper.elf').read_text()
    assert elf.startswith('ELF Header:\n') and '\r' not in elf
    def header(key,value):
        assert re.findall(r'(?m)^\s*'+re.escape(key)+r':\s*(.+?)\s*$',elf)==[value]
    header('Class','ELF64')
    header('Data',"2's complement, little endian")
    header('Type','DYN (Position-Independent Executable file)')
    header('Machine','Advanced Micro Devices X86-64')
    assert elf.count('Program Headers:')==1 and elf.count('Section to Segment mapping:')==1
    program=elf.split('Program Headers:',1)[1].split('Section to Segment mapping:',1)[0]
    loads=[];stacks=[]
    for line in program.splitlines():
        a=line.split()
        if not a or a[0] not in ('LOAD','GNU_STACK'):continue
        assert len(a)>=8 and all(re.fullmatch(r'0x[0-9a-fA-F]+',v) for v in a[1:6]+a[-1:])
        flags=''.join(a[6:-1])
        assert flags in ('R','RW','RE')
        (loads if a[0]=='LOAD' else stacks).append(flags)
    assert 2<=len(loads)<=8 and 'RE' in loads and 'RW' in loads and stacks==['RW']
    assert elf.count('Requesting program interpreter: /lib64/ld-linux-x86-64.so.2')==1
    assert not re.search(r'\((?:RPATH|RUNPATH)\)',elf)
    pie=re.findall(r'(?m)^\s*0x[0-9a-fA-F]+\s+\(FLAGS_1\)\s+Flags:\s+(.+)\s*$',elf)
    assert len(pie)==1 and pie[0].split().count('PIE')==1
def check_helper_build(out,mode,compiler,build):
    root=Path(build).parent;stem=root/'build/residual_degree_jump_diagnostic'
    flags=['-fsanitize=address,undefined','-fno-omit-frame-pointer','-g'] if mode=='san' else ['-O3','-DNDEBUG']
    expected=[compiler]+flags+['-std=c++20','-I'+str(root/'include'),'-I'+str(root/'src'),str(root/'tests/residual_degree_jump_diagnostic.cpp'),str(root/'build/libtriplebit_core.a'),'/usr/lib/x86_64-linux-gnu/libpcre2-8.so','/usr/lib/x86_64-linux-gnu/libcrypto.so','-pthread','-o',str(stem)]
    data=(out/'helper.argv').read_bytes();assert data.endswith(b'\x00')
    assert [x.decode('utf-8') for x in data[:-1].split(b'\x00')]==expected
    raw=(out/'helper-build.txt').read_text()
    log=raw.splitlines()
    # The fixed helper is warning-free under these direct driver flags; reject
    # even extra blank lines, diagnostics, shell commands, or wrapper output.
    assert raw.endswith('\n') and '\r' not in raw and len(log)==1
    assert log[0].startswith('+ ') and shlex.split(log[0][2:])==expected
    assert (out/'helper-build-pipe-status.txt').read_text().split()==['0','0']
    check_helper_identity(out,'build')
def main():
    mode,compiler,out,stage=sys.argv[1:];out=Path(out)
    assert mode in ('off','san')
    source=check_source(out)
    commands=json.loads((out/'compile_commands.json').read_text())
    configured(commands,mode,compiler)
    if stage=='build':
        assert (out/'build-pipe-status.txt').read_text().split()==['0','0']
        links={p.stem:p.read_text() for p in (out/'links').glob('*.txt')}
        result=check_build(commands,(out/'build.txt').read_text().splitlines(),links,mode,compiler)
        check_helper_build(out,mode,compiler,commands[0]['directory'])
        result['source']=source
        (out/'actual-build.json').write_text(json.dumps(result,sort_keys=True)+'\n')
    else:
        assert stage=='receipt';check_ctest(out,mode);check_helper_identity(out,'receipt')
        previous=json.loads((out/'actual-build.json').read_bytes())
        assert previous['source']==source and previous['mode']==mode
        assert tuple(previous[k] for k in ('configured','core','actual_compile','links','archive_members','actual_driver_inventory','actual_archive_commands'))==(62,21,28,6,21,34,2)
        assert (out/'helper-exit-status.txt').read_text().split()==['0']
        assert (out/'helper.stderr').read_bytes()==b''
        check_resources((out/'actual-process-limits.txt').read_text(),(out/'helper-resource.txt').read_text(),mode)
        result=verify_native((out/'helper.stdout').read_bytes().decode('ascii'))
        result['mode']=mode;result['named_tests']=sorted(NAMES);result['source']=source
        (out/'receipt.json').write_text(json.dumps(result,sort_keys=True)+'\n')
if __name__=='__main__':main()
