# Scope-only evidence, no timing/performance claim.
import hashlib,json,re,shlex,sys,xml.etree.ElementTree as ET
from pathlib import Path
FEATURE='TRIPLEBIT_EXPERIMENTAL_ENDPOINT_INCIDENCE'
DIAG='TRIPLEBIT_ENDPOINT_INCIDENCE_TEST_HOOKS'
TARGETS=['triplebit_endpoint_incidence_test','triplebit_checked_cursor_interior_test','triplebit_exact_pair_replay_test','triplebit_eager_factorized_star_test','triplebit_overlay_estimates_test','triplebit_swar_decode_test','triplebit_swar_decode_scalar_test']
NAMES=['endpoint_incidence_exact','checked_cursor_interior','exact_pair_replay','eager_factorized_star','overlay_estimates','swar_decode_default','swar_decode_scalar']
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
  "CMakeFiles/triplebit_endpoint_incidence_test.dir/tests/endpoint_incidence.cpp.o",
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

def lasttest_section(raw):
    starts=list(re.finditer(r'(?m)^(\d+)/(\d+) Testing: ([\w-]+)$',raw))
    assert len(starts)==len(NAMES) and sorted(m.group(3) for m in starts)==sorted(NAMES)
    assert 'EEIE_' not in raw[:starts[0].start()]
    endpoint=None
    for i,m in enumerate(starts):
        name=m.group(3);sec=raw[m.end():starts[i+1].start() if i+1<len(starts) else len(raw)]
        assert re.search(r'(?m)^'+re.escape(m.group(1)+'/'+m.group(2)+' Test: '+name)+r'$',sec)
        assert sec.count('Test Passed.')==1 and '<end of output>' in sec
        assert re.search(r'(?m)^"'+re.escape(name)+r'" start time: .+$',sec) and re.search(r'(?m)^"'+re.escape(name)+r'" end time: .+$',sec) and re.search(r'(?m)^"'+re.escape(name)+r'" time elapsed: .+$',sec)
        b=sec.index('Output:\n');e=sec.index('<end of output>')
        assert 'EEIE_' not in sec[:b]+sec[e:] and 'EEIE exact resident/legacy/forced/nested/cancel correctness PASS' not in sec[:b]+sec[e:]
        if name=='endpoint_incidence_exact':endpoint=sec[b:e]
        else:assert 'EEIE_' not in sec and 'EEIE exact resident/legacy/forced/nested/cancel correctness PASS' not in sec
    assert endpoint is not None and endpoint.splitlines().count('EEIE exact resident/legacy/forced/nested/cancel correctness PASS')==1
    return endpoint

def verify_native(raw,mode):
    want_feature=mode in ('on','ondiag','san')
    want_diag=mode in ('offdiag','ondiag')
    term=lambda v:f'<urn:eeie:v:{v}>'
    def fnv(rows):
        h=14695981039346656037
        for row in rows:
            for c in row:
                for b in c.encode()+b'\0':h=(h^b)*1099511628211&((1<<64)-1)
            h=(h^255)*1099511628211&((1<<64)-1)
        return h
    expected={}
    def add(label,route,last,first=0):expected[label]=(route,[[term(last),term(first),term(first)]])
    for n in [2,8,15,16,17,31,32]:add('chain'+str(n),6 if n==2 else 5,n)
    add('cycle32',5,0)
    add('disjoint32',5,63)
    add('disjoint33-old-cutoff',5,65)
    add('star16',6,16)
    add('star32',6,32)
    add('two-hubs32',5,33)
    add('identical-reversed32',6,0)
    add('dense-repeated-opposite',6,2)
    add('skew-chain16',5,16)
    add('forced-index',4,16)
    add('forced-candidate',5,16)
    add('disk',4,16)
    add('no-stats',5,16)
    expected['missing']=(0,[])
    add('known-bound-endpoint',5,16,1)
    add('variable-predicate',5,16)
    expected['same-endpoint']=(5,[])
    add('repeated-predicate',6,0)
    add('forced-merge',6,16)
    expected['nested-optional']=(8,[['<urn:eeie:outerv>',term(16)]])
    # Every fixture's estimate is fixed by the exact old costed_pair and
    # route contract (ordered execution seed, NOT ascending enumeration).
    estimates=dict.fromkeys(expected,'-')
    for label in ('chain2','chain8','chain15','chain16','chain17','chain31','chain32','cycle32','star16','star32','dense-repeated-opposite','forced-index','forced-candidate','forced-merge','disk'):estimates[label]='0:1:1'
    estimates['two-hubs32']='0:2:1'
    estimates['skew-chain16']='1:0:1'
    cardinality={label:int(label[5:]) for label in estimates if re.fullmatch(r'chain[0-9]+',label)}
    cardinality.update({'cycle32':32,'star16':16,'star32':32,'dense-repeated-opposite':16,'forced-index':16,'forced-candidate':16,'forced-merge':16,'disk':16,'two-hubs32':32,'skew-chain16':16})
    pass_line='EEIE exact resident/legacy/forced/nested/cancel correctness PASS'
    assert raw.splitlines().count(pass_line)==1
    assert all(line==line.lstrip() for line in raw.splitlines() if 'EEIE' in line)
    records={}
    uint=r'(?:0|[1-9][0-9]*)'
    for m in re.finditer(r'(?m)^EEIE_RESULT ([a-z0-9-]+) ('+uint+r') ([-0-9:]+) ('+uint+r') ('+uint+r') ('+uint+r')$',raw):
        label,route,est,n,ordered,bag=m.groups()
        assert label not in records and label in expected
        assert re.fullmatch(r'-|'+uint+':'+uint+':'+uint,est),(label,est)
        if est!='-':
            i,j,nrows=map(int,est.split(':'))
            assert label in cardinality and 0<=i<cardinality[label] and 0<=j<cardinality[label] and i!=j and 0<=nrows<=18446744073709551615
        assert est==estimates[label],(label,est,estimates[label])
        er,rows=expected[label]
        assert (int(route),int(n),int(ordered),int(bag))==(er,len(rows),fnv(rows),fnv(sorted(rows))),label
        records[label]=m.groups()[1:]
    assert set(records)==set(expected)
    assert sum(line.startswith('EEIE_RESULT ') for line in raw.splitlines())==len(records)
    counts=re.findall(r'(?m)^EEIE_COUNT ([a-z0-9-]+)((?: '+uint+r'){9})$',raw)
    rejects=re.findall(r'(?m)^EEIE_REJECT ([a-z0-9-]+) ('+uint+r') ('+uint+r')$',raw)
    nested=re.findall(r'(?m)^EEIE_NESTED ('+uint+r') ('+uint+r') ('+uint+r')$',raw)
    assert sum(line.startswith('EEIE_COUNT ') for line in raw.splitlines())==len(counts)
    assert sum(line.startswith('EEIE_REJECT ') for line in raw.splitlines())==len(rejects)
    assert sum(line.startswith('EEIE_NESTED ') for line in raw.splitlines())==len(nested)
    shape_line='EEIE_SHAPE exact slot63/64, bit31, small/wide, dense and reversed controls PASS'
    shape=sum(line==shape_line for line in raw.splitlines())
    assert sum(line.startswith('EEIE_SHAPE') for line in raw.splitlines())==shape
    assert all(line.startswith(('EEIE_RESULT ','EEIE_COUNT ','EEIE_REJECT ','EEIE_NESTED ')) or line in (shape_line,pass_line) for line in raw.splitlines() if 'EEIE' in line)

    if want_diag:
        assert len(counts)==16 and len({x[0] for x in counts})==16
        chain=lambda n:[(i,i+1) for i in range(n)]
        star=lambda n:[(0,i+1) for i in range(n)]
        edgecases={f'chain{n}':(chain(n),0 if n<16 else 4) for n in [2,8,15,16,17,31,32]}
        edgecases.update({'cycle32':(chain(32)[:-1]+[(31,0)],4),'disjoint32':([(2*i,2*i+1) for i in range(32)],4),'star16':(star(16),2),'star32':(star(32),2),'two-hubs32':([(i%2,i+2) for i in range(32)],4),'identical-reversed32':([(i%2,1-i%2) for i in range(32)],3),'dense-repeated-opposite':(star(16)[:-1]+[(0,2)],4),'skew-chain16':(chain(16),4),'disk':(chain(16),0)})
        assert {x[0] for x in counts}==set(edgecases)
        for label,values in counts:
            edges,route=edgecases[label]
            eligible=sum((a in (c,d))!=(b in (c,d)) for i,(a,b) in enumerate(edges) for c,d in edges[i+1:])
            old=len(edges)*(len(edges)-1)//2
            use=want_feature and route in (3,4)
            assert list(map(int,values.split()))==[1,0,int(not use),int(want_feature and route==2),0,int(want_feature and route==4),int(want_feature and route==3),eligible if use else old,eligible],label
        assert len(rejects)==6 and len({x[0] for x in rejects})==6
        assert dict((x,(int(y),int(z))) for x,y,z in rejects)=={'disjoint33-old-cutoff':(1,1),'no-stats':(1,1),'missing':(0,0),'known-bound-endpoint':(1,1),'variable-predicate':(1,1),'same-endpoint':(1,1)}
        assert len(nested)==shape==1
        calls,xor,legacy=map(int,nested[0]);assert all(0<=x<=18446744073709551615 for x in (calls,xor,legacy)) and calls>=1 and xor+legacy<=calls
        assert (xor>=1 if want_feature else xor==0 and legacy>=1)
    else:
        assert not counts and not rejects and not nested and not shape
    return {'mode':mode,'results':records,'counts':counts,'rejects':rejects,'nested':nested,'shape':shape}

def cross_mode(receipts):
    assert set(receipts)=={'off','on','offdiag','ondiag','san'}
    initial=receipts['off']['results']
    assert all(r['mode']==mode and r['results']==initial for mode,r in receipts.items())
    return True

def main():
    mode,compiler,out,stage=sys.argv[1:]
    out=Path(out)
    assert mode in ('off','on','offdiag','ondiag','san')
    if mode=='san':assert compiler=='/usr/bin/clang++'
    commands=json.loads((out/'compile_commands.json').read_text())
    configured(commands,mode,compiler)
    if stage=='build':
        assert (out/'build-pipe-status.txt').read_text().split()==['0','0']
        links={p.stem:p.read_text() for p in (out/'links').glob('*.txt')}
        result=check_build(commands,(out/'build.txt').read_text().splitlines(),links,mode,compiler)
        (out/'actual-build.json').write_text(json.dumps(result,sort_keys=True)+'\n')
        return
    assert stage=='receipt'
    assert (out/'ctest-pipe-status.txt').read_text().split()==['0','0']
    inventory=json.loads((out/'ctest-inventory.json').read_text())['tests']
    assert sorted(t['name'] for t in inventory if t['name'] in NAMES)==sorted(NAMES)
    cases=ET.parse(out/'ctest.junit.xml').getroot().findall('.//testcase')
    assert sorted(c.attrib['name'] for c in cases)==sorted(NAMES)
    assert all(not list(c.findall('failure')+c.findall('error')+c.findall('skipped')) and c.attrib.get('status','run')=='run' for c in cases)
    result=verify_native(lasttest_section((out/'last-test.log').read_text()),mode)
    (out/'receipt.json').write_text(json.dumps(result,sort_keys=True)+'\n')

if __name__=='__main__':main()
