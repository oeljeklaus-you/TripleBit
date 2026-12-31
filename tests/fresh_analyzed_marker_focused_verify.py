# Fresh analyzed owner marker correctness-only. Original calibration baseline and closed compile grammar retained.
import hashlib,json,os,re,shlex,sys,xml.etree.ElementTree as ET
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

def is_san(mode): return mode in ('san','combo_san')
def private_flags(mode):
    return ['-DTRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY=1','-DTRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA=1'] if mode.startswith('combo_') else []

def macro_check(a,obj,mode,link=False):
    san=is_san(mode)
    expected=private_flags(mode)+([] if san else ['-DNDEBUG'])
    if not link and obj.startswith('CMakeFiles/triplebit_swar_decode_scalar_test.dir/'):
        expected.append('-DTRIPLEBIT_FORCE_SCALAR_ID_DECODE=1')
    if not link and obj.startswith('CMakeFiles/triplebit_post_publish_fsync_fault.dir/'):
        expected.append('-Dtriplebit_post_publish_fsync_fault_EXPORTS')
    assert sorted(x for x in a if x.startswith(('-D','-U')))==sorted(expected), ('exact macro inventory',obj)
    assert ('-fsanitize=address,undefined' in a)==san
    assert all(x=='-fsanitize=address,undefined' for x in a if x.startswith('-fsanitize='))

INCLUDE_ONLY={'triplebit','triplebit_receipt_preflight_bench','triplebit_receipt_capacity_bench','triplebit_vacuum_prepare','triplebit_checked_cursor_interior_test','triplebit_exact_pair_replay_test','triplebit_eager_factorized_star_test','triplebit_embedded_admission','lubm_scale','triplebit_bench','triplebit_parallel_bench','triplebit_vector_bench','triplebit_retrieval_bench','triplebit_eager_count_bench'}
def configured(commands,mode,compiler):
    assert compiler==('/usr/bin/clang++' if is_san(mode) else '/usr/bin/x86_64-linux-gnu-g++-13')
    assert len(commands)==len(OBJECTS)==62
    dirs={x['directory'] for x in commands};assert len(dirs)==1
    build=Path(next(iter(dirs)));root=build.parent
    assert build.is_absolute() and build.name=='build'
    flags=[]
    if is_san(mode):flags+=['-fsanitize=address,undefined','-fno-omit-frame-pointer']
    flags+=private_flags(mode)
    result={}
    for x,obj in zip(commands,OBJECTS):
        assert set(x)=={'directory','file','output','command'} and x['output']==obj
        target,source=obj.removeprefix('CMakeFiles/').split('.dir/',1);source=source[:-2]
        assert x['file']==str(root/source)
        fault=target=='triplebit_post_publish_fsync_fault'
        macros=(['-DTRIPLEBIT_FORCE_SCALAR_ID_DECODE=1'] if target=='triplebit_swar_decode_scalar_test' else [])
        if fault:macros+=['-Dtriplebit_post_publish_fsync_fault_EXPORTS']
        includes=['include','src'] if target=='triplebit_core' else ['include'] if target in INCLUDE_ONLY else ['src'] if target=='triplebit_worker_deadline_test' else [] if fault else ['src','include']
        want=[compiler]+macros+['-I'+str(root/n) for n in includes]+flags+(['-g'] if is_san(mode) else ['-O3','-DNDEBUG'])+(['-fPIC'] if fault else ['-std=c++20'])+['-o',obj,'-c',str(root/source)]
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
    if is_san(mode):
        a+=['-fsanitize=address,undefined','-fno-omit-frame-pointer']+private_flags(mode)+['-g','-fsanitize=address,undefined','-Xlinker',dep]
    else:a+=private_flags(mode)+['-O3','-DNDEBUG','-Wl,'+dep]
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
    assert (ar[0],ran[0])==(('/usr/bin/ar','/usr/bin/ranlib') if is_san(mode) else ('/usr/bin/x86_64-linux-gnu-ar','/usr/bin/x86_64-linux-gnu-ranlib'))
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
    'include/triplebit.hpp':'152928e5464c2499a9990db07886691746b211c4',
    'src/storage/graph.hpp':'39da06bdff6c13ba880b81d18180640d67d9c736',
    'src/storage/storage.cpp':'04b30c144f15afa2ab7ccbd0bcd50bd1f1938d3f',
    'src/storage/fresh_analyzed_owner.hpp':'b1811b19dd6e52f88ad874eb79622bec1c69b883',
    'tests/residual_overlap_calibration.cpp':'043850ede46506ab7ac7d1df052cc257adf08a65',
    'tests/fresh_analyzed_marker_diagnostic.cpp':'8510a156324249946b254803797a8681345d217c',
}
NEW_WORKFLOW='.github/workflows/fresh-analyzed-marker-focused.yml'
NEW_RECEIVER='tests/fresh_analyzed_marker_focused_verify.py'
SOURCE_SCOPE='Unchanged c488 planner; genuine analyzed donor and unique complete fresh owner marker, test-only friend. 26 original baseline scenes, seven admission observations, 34 owner markers and exact cache controls. No planner integration, benchmark or timing claim.'
def exact_lines(out,name):
    raw=(out/name).read_bytes().decode('ascii')
    assert raw.endswith('\n') and '\r' not in raw and '\x00' not in raw
    lines=raw.split('\n')[:-1];assert all(lines)
    return lines
def check_source(out):
    s=exact_lines(out,'source.txt')
    assert len(s)==4 and all(re.fullmatch(r'[0-9a-f]{40}',x) for x in s)
    assert s[1]==PARENT and s[3]==PARENT_TREE and s[0]!=PARENT and s[2]!=PARENT_TREE
    expected=sorted(set(KNOWN_SOURCE)|{NEW_WORKFLOW,NEW_RECEIVER})
    paths=exact_lines(out,'paths.txt')
    modified={'include/triplebit.hpp','src/storage/graph.hpp','src/storage/storage.cpp'}
    assert paths==[('M' if p in modified else 'A')+'\t'+p for p in expected]
    leaves=exact_lines(out,'source-leaves.txt')
    assert len(leaves)==len(expected)==8
    actual={}
    for line in leaves:
        m=re.fullmatch(r'100644 blob ([0-9a-f]{40})\t([^\t]+)',line);assert m and m[2] not in actual
        actual[m[2]]=m[1]
    assert sorted(actual)==expected
    for p,h in KNOWN_SOURCE.items():assert actual[p]==h
    assert exact_lines(out,'scope.txt')==[SOURCE_SCOPE]
    return {'head':s[0],'parent':s[1],'tree':s[2],'parent_tree':s[3],'leaves':actual}

# Ordered labels, including explicit nonmarker boundary receipts.
MARKERS=[
('empty_pointer',0,0),('complete_empty',1,1),
('complete',1,1),('store_copy',1,1),('alias_same',1,1),('alias_null',1,0),
('other_complete',1,1),('alias_wrong_graph',1,0),('graph_copy',0,0),
('ordinary_rebuild',0,0),('budgeted_all',0,0),('budgeted_subset',0,0),
('budgeted_none',0,0),('generation_noop',1,1),('generation_changed',0,0),
('generation_old_pin',1,1),
('loaded_eager_before_analyze',0,0),('loaded_eager_sidecar',0,0),('loaded_disk_sidecar',0,0),
('transaction_view',0,0),('transaction_changed_view',0,0),('loaded_eager_wal',0,0),
('loaded_disk_wal',0,0),('loaded_old_marked_pin',1,1),
('disk_cache_cold',0,0),('disk_cache_extended',0,0),('disk_cache_new_pin',0,0),
('disk_cache_old_pin',0,0),('disk_cache_origin_still_marked',1,1),
('managed_cache_cold',0,0),('managed_cache_extended',0,0),('managed_cache_new_pin',0,0),
('managed_cache_old_pin',0,0),('managed_cache_origin_still_marked',1,1)]
ADMISSION=[
('zero_cap',0,0),('small_cap',1,0),('pre_cancel',0,0),('collect_cancel',1,1),
('malformed',None,0),('budget_zero_cap',0,0),('budget_zero_min',0,0)]
def verify_native(raw):
    assert raw.endswith('\n') and '\r' not in raw and '\x00' not in raw
    lines=raw.split('\n')[:-1];assert len(lines)==73 and all(lines)
    base='\n'.join(lines[:27])+'\n'
    assert hashlib.sha256(base.encode('ascii')).hexdigest()==BASELINE_SHA
    result=verify_calibration_baseline(base)
    v=lines[27].split(' ');assert len(v)==6 and all(v) and v[0]=='MARKER_LAYOUT'
    store,graph,pin,marker,pointer=map(uint,v[1:])
    assert store==pin and store>0 and graph>0 and marker==pointer==8
    admission=[]
    for line,(label,observed,calls) in zip(lines[28:35],ADMISSION):
        a=line.split(' ');assert len(a)==4 and all(a) and a[:2]==['ADMISSION',label]
        consumption,collect=map(uint,a[2:]);assert consumption in (0,1) and collect==calls
        if observed is not None:assert consumption==observed
        # The C++ test compares donor and marker exception type/message, and
        # this coarse peek/eof observation, not a byte count or post-allocation race.
        admission.append({'label':label,'peek_eof_changed_boolean':consumption,'collect_calls':collect})
    i=35;markers=[]
    for j,(label,typed,owner) in enumerate(MARKERS):
        assert lines[i]==f'MARKER {label} {typed} {owner}';i+=1
        markers.append({'label':label,'typed_deleter':bool(typed),'owner_proven':bool(owner)})
        if label=='generation_old_pin':
            assert lines[i]=='MARKER_LIFETIME expired_both 1';i+=1
        if label=='loaded_old_marked_pin':
            assert lines[i]=='MARKER_LOADED genuine_stats 1 rollback 1 old_pins 1';i+=1
    assert lines[i:]==['MARKER_CACHE actual_disk_suffix 1 actual_managed_suffix 1','MARKER_END 1']
    result.update({'baseline_sha256':BASELINE_SHA,'layout':{'Store':store,'Graph':graph,'shared_ptr':pin,'Marker':marker,'pointer':pointer},
        'admission_observations':admission,'markers':markers,'lifetime_expired_both':True,
        'genuine_loaded_stats':True,'rollback_exact':True,'old_pins_exact':True,
        'actual_disk_suffix':1,'actual_managed_suffix':1,'planner_changed':False,
        'performance_claim':False,'post_allocation_cancellation_race_tested':False,
        'input_bytes_consumed_measured':False})
    return result

def check_resources(limits,resource,mode):
    limits=limits.splitlines();resource=resource.splitlines()
    as_rows=[line.split() for line in limits if line.startswith('Max address space')]
    assert len(as_rows)==1 and as_rows[0][:3]==['Max','address','space']
    assert as_rows[0][3:]==(['unlimited','unlimited','bytes'] if is_san(mode) else ['268435456','1073741824','bytes'])
    exit_rows=[line.strip() for line in resource if line.strip().startswith('Exit status:')]
    rss_rows=[line.strip().removeprefix('Maximum resident set size (kbytes):').strip() for line in resource if line.strip().startswith('Maximum resident set size (kbytes):')]
    assert exit_rows==['Exit status: 0'] and len(rss_rows)==1 and 0<uint(rss_rows[0])<=1048576

# Closed exact target mapping from unchanged CMakeLists.txt and qualified V3
# actual CTest registry. No acceptable alternate executable for these names.
CTEST_TARGETS=[
    (13,'overlay_estimates','triplebit_overlay_estimates_test',25,142,None,
     'Overlay delta estimates: exact signed changes, cancellation, absent keys and permanent collision fallback passed'),
    (14,'checked_cursor_interior','triplebit_checked_cursor_interior_test',27,145,90,
     'Ordinary checked cursor: exact SO/OS, missing and boundary keys, repeated bag, CRC, cancellation, WAL and checkpoint passed'),
    (15,'exact_pair_replay','triplebit_exact_pair_replay_test',29,149,90,
     'Exact pair replay: counters, repeated probes, WAL, CRC, cancellation and checkpoint passed'),
    (16,'eager_factorized_star','triplebit_eager_factorized_star_test',31,153,90,
     'Eager factorized star COUNT regression passed'),
    (17,'swar_decode_default','triplebit_swar_decode_test',33,158,30,
     'PASS default-word cases=106368 accepted=45084 rejected=61284 SO=2051 OS=2051'),
    (18,'swar_decode_scalar','triplebit_swar_decode_scalar_test',35,170,30,
     'PASS forced-scalar cases=106368 accepted=45084 rejected=61284 SO=2051 OS=2051')]

def raw_text(out,name):
    raw=(out/name).read_bytes().decode('ascii')
    assert raw.endswith('\n') and '\r' not in raw and '\x00' not in raw
    return raw

def check_ctest(out,mode,build):
    assert (out/'ctest-pipe-status.txt').read_bytes()==b'0\n0\n'
    build=Path(build)
    assert build.is_absolute() and build.name=='build'
    root=build.parent
    resource=raw_text(out,'ctest-resource.txt')
    check_resources((out/'actual-process-limits.txt').read_text(),resource,mode)
    regex='^(checked_cursor_interior|exact_pair_replay|eager_factorized_star|overlay_estimates|swar_decode_default|swar_decode_scalar)$'
    command=([] if is_san(mode) else ['prlimit','--as=268435456:1073741824','--'])+[
        'ctest','--test-dir','build','--no-tests=error','--output-on-failure','--output-junit',
        str(root/'evidence/ctest.junit.xml'),'--parallel','1','-R',regex]
    assert resource.splitlines()[0]=='\tCommand being timed: "'+' '.join(command)+'"'
    inv=json.loads((out/'ctest-inventory.json').read_bytes())
    assert set(inv)=={'backtraceGraph','kind','tests','version'}
    assert inv['kind']=='ctestInfo' and inv['version']=={'major':1,'minor':0}
    tests=inv['tests'];assert [t['name'] for t in tests]==REGISTRY and len(tests)==74
    bt=inv['backtraceGraph']
    assert bt['files']==[str(root/'CMakeLists.txt')] and len(bt['nodes'])==148
    assert bt['commands'][0]=='add_test'
    names=[t[1] for t in CTEST_TARGETS]
    assert names==REGISTRY[12:18] and set(names)==set(NAMES) and set(t[2] for t in CTEST_TARGETS)==set(TARGETS)
    for index,name,target,backtrace,line,timeout,output in CTEST_TARGETS:
        entry=tests[index-1]
        props=([{'name':'TIMEOUT','value':float(timeout)}] if timeout is not None else [])+[
            {'name':'WORKING_DIRECTORY','value':str(build)}]
        assert entry=={'backtrace':backtrace,'command':[str(build/target)],'name':name,'properties':props}
        assert bt['nodes'][backtrace]=={'command':0,'file':0,'line':line,'parent':backtrace-1}
        assert bt['nodes'][backtrace-1]=={'file':0}
    junit=ET.parse(out/'ctest.junit.xml').getroot()
    assert junit.tag=='testsuite'
    assert all(int(junit.attrib.get(k,'0'))==0 for k in ('failures','errors','skipped','disabled'))
    assert junit.attrib['tests']=='6'
    cases=junit.findall('.//testcase')
    assert [c.attrib['name'] for c in cases]==names
    for case,t in zip(cases,CTEST_TARGETS):
        name=t[1]; output=t[6]
        assert case.attrib.get('classname')==name and case.attrib.get('status')=='run'
        assert re.fullmatch(r'[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?',case.attrib['time'])
        assert not list(case.findall('failure')+case.findall('error')+case.findall('skipped'))
        assert [x.text for x in case.findall('system-out')]==[output+'\n']
    std=raw_text(out,'ctest.txt').split('\n')[:-1]
    assert len(std)==18 and std[:2]==[
        'Internal ctest changing into directory: '+str(build),'Test project '+str(build)]
    times=[]
    for j,(index,name,target,backtrace,line,timeout,output) in enumerate(CTEST_TARGETS):
        assert std[2+2*j]==f'    Start {index}: {name}'
        m=re.fullmatch(rf'{j+1}/6 Test #{index}: '+re.escape(name)+r' +\.+ +Passed +([0-9]+\.[0-9]{2}) sec',std[3+2*j])
        assert m is not None;times.append(m[1])
    assert std[14:17]==['','100% tests passed, 0 tests failed out of 6','']
    assert re.fullmatch(r'Total Test time \(real\) = +[0-9]+\.[0-9]{2} sec',std[17])
    log=raw_text(out,'last-test.log').split('\n')[:-1]
    separator='----------------------------------------------------------'
    stamp=r'(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) +[0-9]{1,2} [0-9]{2}:[0-9]{2} UTC'
    assert log and re.fullmatch('Start testing: '+stamp,log[0]) and log[1]==separator
    at=2
    for j,(index,name,target,backtrace,line,timeout,output) in enumerate(CTEST_TARGETS):
        assert log[at:at+4]==[
            f'{index}/74 Testing: {name}',f'{index}/74 Test: {name}',
            'Command: "'+str(build/target)+'"','Directory: '+str(build)]
        assert re.fullmatch(re.escape('"'+name+'" start time: ')+stamp,log[at+4])
        assert log[at+5:at+9]==['Output:',separator,output,'<end of output>']
        assert re.fullmatch(r'Test time = +'+re.escape(times[j])+r' sec',log[at+9])
        assert log[at+10:at+12]==[separator,'Test Passed.']
        assert re.fullmatch(re.escape('"'+name+'" end time: ')+stamp,log[at+12])
        assert re.fullmatch(re.escape('"'+name+'" time elapsed: ')+r'[0-9]{2}:[0-9]{2}:[0-9]{2}',log[at+13])
        assert log[at+14:at+16]==[separator,'']
        at+=16
    assert len(log)==at+1 and re.fullmatch('End testing: '+stamp,log[at])
    return [{'registry_index':t[0],'name':t[1],'target':t[2],'command':[str(build/t[2])],
             'working_directory':str(build),'status':'passed'} for t in CTEST_TARGETS]

EXPECTED_MEMBERS={
    'actual-build.json','actual-process-limits.txt','build-pipe-status.txt','build.txt',
    'compile_commands.json','compiler.driver','compiler.sha256','compiler.version',
    'ctest-inventory.json','ctest-pipe-status.txt','ctest-resource.txt','ctest.junit.xml',
    'ctest.txt','helper-build-pipe-status.txt','helper-build-sha-check.txt','helper-build.txt',
    'helper-exit-status.txt','helper-resource.txt','helper-run-sha-check.txt','helper-run.argv',
    'helper-scratch-status.txt','helper.argv','helper.elf','helper.stderr','helper.sha256',
    'helper.stdout','last-test.log','observed-cgroup.txt','paths.txt','scope.txt',
    'source-leaves.txt','receipt.json','source.txt','targets.txt',
    *('links/'+t+'.txt' for t in TARGETS+['triplebit_core'])}
assert len(EXPECTED_MEMBERS)==41
def check_inventory(out,complete):
    assert out.is_dir() and not out.is_symlink()
    files=[];dirs=[]
    for p in out.rglob('*'):
        assert not p.is_symlink()
        rel=p.relative_to(out).as_posix()
        if p.is_dir():dirs.append(rel)
        else:
            assert p.is_file()
            files.append(rel)
    assert dirs==['links']
    expected=EXPECTED_MEMBERS if complete else EXPECTED_MEMBERS-{'receipt.json'}
    assert len(files)==len(set(files))==len(expected) and set(files)==expected
    return sorted(files)

def provider_binding(source,mode,build,env):
    ref='refs/heads/validation/fresh-analyzed-marker-focused-20261231'
    repo='oeljeklaus-you/TripleBit'
    expected={'GITHUB_SHA':source['head'],'GITHUB_RUN_ATTEMPT':'1','GITHUB_EVENT_NAME':'push',
              'GITHUB_REF':ref,'GITHUB_REPOSITORY':repo,'GITHUB_JOB':'focused',
              'GITHUB_WORKFLOW_REF':repo+'/'+NEW_WORKFLOW+'@'+ref,'GITHUB_WORKFLOW_SHA':source['head'],
              'GITHUB_WORKSPACE':str(Path(build).parent),'RUNNER_OS':'Linux','RUNNER_ARCH':'X64','MODE':mode}
    for k,v in expected.items():assert env.get(k)==v,('provider context',k)
    run=env.get('GITHUB_RUN_ID','');number=env.get('GITHUB_RUN_NUMBER','')
    assert re.fullmatch(r'[1-9][0-9]{0,19}',run) and re.fullmatch(r'[1-9][0-9]{0,19}',number)
    # Numeric provider job ID and artifact identity/hash require independent
    # connector verification after upload; not invented from environment.
    return {**expected,'GITHUB_RUN_ID':run,'GITHUB_RUN_NUMBER':number}

def target_hashes(build):
    result={}
    build=Path(build)
    for t in TARGETS:
        p=build/t;assert p.is_file() and not p.is_symlink() and p.stat().st_size>0
        with p.open('rb') as f: h=hashlib.file_digest(f,'sha256').hexdigest()
        result[t]={'bytes':p.stat().st_size,'sha256':h}
    return result
def check_helper_identity(out,stage):
    # Exact two canonical SHA records; no duplicate, alternate name, binary marker,
    # extra path, malformed digest or trailing/missing newline.
    paths=['build/fresh_analyzed_marker_diagnostic','build/libtriplebit_core.a']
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
    root=Path(build).parent;stem=root/'build/fresh_analyzed_marker_diagnostic'
    flags=(['-fsanitize=address,undefined','-fno-omit-frame-pointer','-g'] if is_san(mode) else ['-O3','-DNDEBUG'])+private_flags(mode)
    expected=[compiler]+flags+['-std=c++20','-I'+str(root/'include'),'-I'+str(root/'src'),str(root/'tests/fresh_analyzed_marker_diagnostic.cpp'),str(root/'build/libtriplebit_core.a'),'/usr/lib/x86_64-linux-gnu/libpcre2-8.so','/usr/lib/x86_64-linux-gnu/libcrypto.so','-pthread','-o',str(stem)]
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
    assert mode in ('off','san','combo_off','combo_san')
    source=check_source(out)
    commands=json.loads((out/'compile_commands.json').read_text())
    configured(commands,mode,compiler)
    build=commands[0]['directory']
    provider=provider_binding(source,mode,build,os.environ)
    if stage=='build':
        assert (out/'build-pipe-status.txt').read_text().split()==['0','0']
        links={p.stem:p.read_text() for p in (out/'links').glob('*.txt')}
        result=check_build(commands,(out/'build.txt').read_text().splitlines(),links,mode,compiler)
        check_helper_build(out,mode,compiler,commands[0]['directory'])
        result['source']=source;result['provider']=provider;result['target_hashes']=target_hashes(build)
        (out/'actual-build.json').write_text(json.dumps(result,sort_keys=True)+'\n')
    else:
        assert stage=='receipt';check_inventory(out,False);ctest=check_ctest(out,mode,build);check_helper_identity(out,'receipt')
        previous=json.loads((out/'actual-build.json').read_bytes())
        assert previous['source']==source and previous['mode']==mode and previous['provider']==provider
        assert previous['target_hashes']==target_hashes(build)
        assert tuple(previous[k] for k in ('configured','core','actual_compile','links','archive_members','actual_driver_inventory','actual_archive_commands'))==(62,21,28,6,21,34,2)
        root=Path(commands[0]['directory']).parent
        run=(out/'helper-run.argv').read_bytes()
        assert run==('\0'.join([str(root/'build/fresh_analyzed_marker_diagnostic'),str(root/'evidence/marker-scratch')])+'\0').encode('utf-8')
        assert (out/'helper-scratch-status.txt').read_bytes()==b'ABSENT\n'
        assert (out/'helper-exit-status.txt').read_text().split()==['0']
        assert (out/'helper.stderr').read_bytes()==b''
        helper_resource=raw_text(out,'helper-resource.txt')
        check_resources((out/'actual-process-limits.txt').read_text(),helper_resource,mode)
        helper_command=([] if is_san(mode) else ['prlimit','--as=268435456:1073741824','--'])+[str(root/'build/fresh_analyzed_marker_diagnostic'),str(root/'evidence/marker-scratch')]
        assert helper_resource.splitlines()[0]=='\tCommand being timed: "'+' '.join(helper_command)+'"'
        result=verify_native((out/'helper.stdout').read_bytes().decode('ascii'))
        result['mode']=mode;result['named_tests']=sorted(NAMES);result['source']=source
        result['provider']=provider;result['ctest_receipts']=ctest;result['target_hashes']=previous['target_hashes'];result['expected_artifact_members']=sorted(EXPECTED_MEMBERS)
        (out/'receipt.json').write_text(json.dumps(result,sort_keys=True)+'\n')
        check_inventory(out,True)
if __name__=='__main__':main()
