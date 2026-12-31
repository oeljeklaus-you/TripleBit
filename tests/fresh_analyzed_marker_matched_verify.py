# Fresh analyzed owner marker correctness-only. Original calibration baseline and closed compile grammar retained.
if not __debug__:
    raise RuntimeError('Matched compiler verifier requires enabled Python assertions')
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

def check_helper_identity(out,stage):
    # Exact two canonical SHA records; no duplicate, alternate name, binary marker,
    # extra path, malformed digest or trailing/missing newline.
    paths=['build/residual_overlap_calibration','build/libtriplebit_core.a']
    hashes=(out/'helper.sha256').read_bytes().decode('ascii')
    rows=hashes.splitlines()
    assert hashes==''.join(line+'\n' for line in rows) and len(rows)==2
    for line,path in zip(rows,paths):
        m=re.fullmatch(r'([0-9a-f]{64})  '+re.escape(path),line)
        assert m is not None
    assert len({line.split('  ',1)[1] for line in rows})==2
    checked=(out/('helper-build-sha-check.txt' if stage=='build' else 'helper-final-sha-check.txt')).read_bytes()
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
    root=Path(build).parent;stem=root/'build/residual_overlap_calibration'
    flags=(['-fsanitize=address,undefined','-fno-omit-frame-pointer','-g'] if is_san(mode) else ['-O3','-DNDEBUG'])+private_flags(mode)
    expected=[compiler]+flags+['-std=c++20','-I'+str(root/'include'),'-I'+str(root/'src'),str(root/'tests/residual_overlap_calibration.cpp'),str(root/'build/libtriplebit_core.a'),'/usr/lib/x86_64-linux-gnu/libpcre2-8.so','/usr/lib/x86_64-linux-gnu/libcrypto.so','-pthread','-o',str(stem)]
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

# Exact stage: B source branch with three validation-only additions removed from
# the product tree. A is reconstructed by the exact reverse patch, not by a ref.
import subprocess,stat,struct
PARENT="c488ccf8c06819e51d739878225f368909c0ad56"
PARENT_TREE="109d22dd74be764bb604a05f738b98ec49ecacb1"
A_TREE="0ef6db4e2b8d0da049561bb155cd1105a1cf7183"
B_TREE="bf44feb88b7654db4c6cbe5a0dd7609d1d3131e2"
PATCH=[["#include \"disk.hpp\"","#include \"disk.hpp\"\n#include \"fresh_analyzed_owner.hpp\""],["namespace triplebit::detail {\n\nnamespace {","namespace triplebit::detail {\n\nvoid FreshAnalyzedDelete::operator()(const Graph* graph) const noexcept {\n    delete graph;\n}\n\nstd::shared_ptr<const Graph> make_complete_fresh_analyzed(\n    std::istream& triples, std::size_t max_predicates, std::stop_token stop) {\n    // The new-expression cleans its own storage if Graph construction throws.\n    // The shared_ptr constructor invokes this deleter if control allocation\n    // throws; no manual delete or second owner is constructed here.\n    const Graph* raw = new const Graph(Graph::build_analyzed(triples, max_predicates, stop));\n    return std::shared_ptr<const Graph>(raw, FreshAnalyzedDelete{raw});\n}\n\nbool is_complete_fresh_analyzed_owner(const std::shared_ptr<const Graph>& graph) noexcept {\n    if (!graph) return false;\n    const auto* mark = std::get_deleter<FreshAnalyzedDelete>(graph);\n    return mark && mark->owns(graph.get());\n}\n\nnamespace {"],["    auto graph = std::make_shared<detail::Graph>(detail::Graph::build_analyzed(triples, max_predicates, stop));","    auto graph = detail::make_complete_fresh_analyzed(triples, max_predicates, stop);"]]
A_STORAGE="6d414290cb474d84ce6c06ff569458dc419b3788"
B_STORAGE="04b30c144f15afa2ab7ccbd0bcd50bd1f1938d3f"
MARKER_HEADER="b1811b19dd6e52f88ad874eb79622bec1c69b883"
WF='.github/workflows/fresh-analyzed-marker-matched-compiler.yml'
VERIFIER='tests/fresh_analyzed_marker_matched_verify.py'
HELPER='tests/residual_overlap_calibration.cpp'
ADDITIONS={WF,VERIFIER,HELPER}
CHANGED={'include/triplebit.hpp','src/storage/graph.hpp','src/storage/storage.cpp','src/storage/fresh_analyzed_owner.hpp'}
REF='refs/heads/validation/fresh-analyzed-marker-matched-compiler-v2-20261231'
STORAGE='CMakeFiles/triplebit_core.dir/src/storage/storage.cpp.o'
SCALAR='CMakeFiles/triplebit_swar_decode_scalar_test.dir/src/storage/storage.cpp.o'
BINS=TARGETS+['residual_overlap_calibration','libtriplebit_core.a']
TOOLS=['/usr/bin/nm','/usr/bin/readelf','/usr/bin/objdump','/usr/bin/ar','/usr/bin/ranlib','/usr/bin/x86_64-linux-gnu-g++-13','/usr/bin/x86_64-linux-gnu-ar','/usr/bin/x86_64-linux-gnu-ranlib','/usr/bin/ld','/usr/local/bin/cmake','/usr/bin/gmake']
ARM_STATIC={'actual-build.json','build.txt','build-pipe-status.txt','compile_commands.json','helper.argv','helper-build.txt','helper-build-pipe-status.txt','helper.sha256','helper-build-sha-check.txt','helper-final-sha-check.txt','helper.elf','source-inventory.txt','targets.txt','archive-members.txt','binary.sha256','binary-sha-check.txt'}
ARM_FILES=ARM_STATIC|{'links/'+t+'.txt' for t in TARGETS+['triplebit_core']}|{'binary/'+p for p in SELECTED+BINS}|{p+'.'+kind for p in ('storage','scalar') for kind in ('nm','readelf','objdump')}
TOP={'provider.json','parent-inventory.txt','candidate-inventory.txt','source.txt','paths.txt','toolchain.json','receipt.json','closure-delta.json'}
def sha(b): return hashlib.sha256(b).hexdigest()
def blob(b): return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def raw(path): return path.read_bytes()
def run(argv,cwd):
    return subprocess.check_output(argv,cwd=cwd,stderr=subprocess.PIPE)
def inventory(data):
    result={}
    for row in data.splitlines():
        a,p=row.split(b'\t',1);mode,typ,oid=a.decode('ascii').split(' ')
        p=p.decode('utf8');assert p not in result and typ=='blob' and mode in ('100644','100755','120000') and re.fullmatch('[0-9a-f]{40}',oid)
        assert not p.startswith('/') and all(x not in ('','.','..') for x in p.split('/'))
        result[p]=(mode,oid)
    return result
def tree(entries):
    root={}
    for p,x in entries.items():
        d=root
        for xpart in p.split('/')[:-1]:d=d.setdefault(xpart,{})
        d[p.split('/')[-1]]=x
    def walk(d):
        rows=[]
        for name,v in sorted(d.items(),key=lambda kv: (kv[0]+('/' if isinstance(kv[1],dict) else '')).encode('utf8')):
            mode,oid=('40000',walk(v)) if isinstance(v,dict) else v
            rows.append(mode.encode()+b' '+name.encode()+b'\0'+bytes.fromhex(oid))
        b=b''.join(rows);return hashlib.sha1(b'tree '+str(len(b)).encode()+b'\0'+b).hexdigest()
    return walk(root)
def source_evidence(out):
    p=inventory(raw(out/'parent-inventory.txt')); c=inventory(raw(out/'candidate-inventory.txt'))
    assert len(p)==1491 and tree(p)==PARENT_TREE and len(c)==1495
    assert set(c)-set(p)==ADDITIONS|{'src/storage/fresh_analyzed_owner.hpp'} and not set(p)-set(c)
    assert {k for k in set(c)&set(p) if c[k]!=p[k]}==CHANGED-{'src/storage/fresh_analyzed_owner.hpp'}
    assert c['include/triplebit.hpp']==('100644','e4b41cc442c6c1fcf1a9fe2d36f087c22d4bf212')
    assert c['src/storage/graph.hpp']==('100644','39da06bdff6c13ba880b81d18180640d67d9c736')
    assert c['src/storage/storage.cpp']==('100644',B_STORAGE) and c['src/storage/fresh_analyzed_owner.hpp']==('100644',MARKER_HEADER)
    assert c[HELPER]==('100644','043850ede46506ab7ac7d1df052cc257adf08a65')
    b={k:v for k,v in c.items() if k not in ADDITIONS};a=dict(b);del a['src/storage/fresh_analyzed_owner.hpp'];a['src/storage/storage.cpp']=('100644',A_STORAGE)
    assert tree(a)==A_TREE and tree(b)==B_TREE and len(a)==1491 and len(b)==1492
    lines=raw(out/'source.txt').decode('ascii').splitlines()
    assert len(lines)==4 and all(re.fullmatch('[0-9a-f]{40}',x) for x in lines)
    assert lines[1:]==[PARENT,tree(c),PARENT_TREE]
    paths=raw(out/'paths.txt').decode().splitlines()
    assert paths==[(('A' if k not in p else 'M')+'\t'+k) for k in sorted(ADDITIONS|CHANGED)]
    return lines[0],a,b
def verify_stage(stage,expected,validation):
    seen={}
    for p in stage.rglob('*'):
        rel=p.relative_to(stage).as_posix()
        if p.is_dir() and not p.is_symlink():continue
        mode='120000' if p.is_symlink() else '100755' if p.stat().st_mode&stat.S_IXUSR else '100644'
        assert p.is_symlink() or p.is_file()
        seen[rel]=(mode,blob(os.readlink(p).encode() if p.is_symlink() else raw(p)))
    assert seen=={**expected,**validation},('stage inventory',set(seen)^set(expected)^set(validation))
def reverse(stage):
    p=stage/'src/storage/storage.cpp';s=raw(p).decode('utf8')
    assert blob(s.encode())==B_STORAGE
    for before,after in reversed(PATCH):
        assert s.count(after)==1
        s=s.replace(after,before,1)
    assert blob(s.encode())==A_STORAGE
    p.write_bytes(s.encode());(stage/'src/storage/fresh_analyzed_owner.hpp').unlink()
def binary_type(data,typ):
    assert len(data)>=64 and data[:7]==b'\x7fELF\x02\x01\x01'
    assert struct.unpack_from('<HHI',data,16)==(typ,62,1)
def archive_members(data):
    # GNU ar format: raw object members only; index and long-name table are
    # parsed, but data is never executed. Require exact object payload identity.
    assert data.startswith(b'!<arch>\n')
    off=8;table=b'';members=[];idx=0
    while off<len(data):
        h=data[off:off+60];assert len(h)==60 and h[58:]==b'`\n'
        assert re.fullmatch(rb'[0-9]+ *',h[48:58])
        n=int(h[48:58]);name=h[:16].strip();start=off+60;end=start+n
        assert end<=len(data)
        content=data[start:end];off=end+(n%2)
        if n%2:assert data[end:end+1]==b'\n'
        if name in (b'/',b'/SYM64/'):
            idx+=1;assert idx==1 and not members;continue
        if name==b'//':assert not table and not members;table=content;continue
        if name.startswith(b'/'):
            pos=int(name[1:]);assert 0<=pos<len(table)
            endname=table.find(b'/\n',pos);assert endname>=pos
            name=table[pos:endname]
        else:assert name.endswith(b'/');name=name[:-1]
        members.append((name.decode('ascii'),content))
    assert off==len(data) and idx==1
    return members
def exact_files(out,expected):
    assert out.is_dir() and not out.is_symlink()
    fs=set()
    for p in out.rglob('*'):
        assert not p.is_symlink()
        if p.is_dir():continue
        assert p.is_file();rel=p.relative_to(out).as_posix();assert rel not in fs;fs.add(rel)
    assert fs==expected,('exact artifact inventory',fs^expected)
def verify_arm(out,mode,compiler,expected,validation):
    assert raw(out/'build-pipe-status.txt')==raw(out/'helper-build-pipe-status.txt')==b'0\n0\n'
    assert raw(out/'targets.txt')==(''.join(t+'\n' for t in TARGETS)).encode()
    commands=json.loads(raw(out/'compile_commands.json'));build=Path(commands[0]['directory'])
    result=check_build(commands,raw(out/'build.txt').decode().splitlines(),{p.stem:p.read_text() for p in (out/'links').glob('*.txt')},mode,compiler)
    check_helper_build(out,mode,compiler,str(build));check_helper_identity(out,'receipt')
    assert json.loads(raw(out/'actual-build.json'))==result
    assert inventory(raw(out/'source-inventory.txt'))=={**expected,**validation}
    paths=SELECTED+BINS
    bytes_by={p:raw(out/'binary'/p) for p in paths}
    assert all(0<len(x)<=268435456 for x in bytes_by.values())
    for p in SELECTED:binary_type(bytes_by[p],1)
    for p in BINS[:-1]:binary_type(bytes_by[p],3)
    members=archive_members(bytes_by['libtriplebit_core.a'])
    assert len(members)==21 and len(set(n for n,_ in members))==21
    assert members==[(Path(p).name,bytes_by[p]) for p in CORE]
    assert raw(out/'archive-members.txt')==(''.join(n+'\n' for n,_ in members)).encode()
    hashes=''.join(sha(bytes_by[p])+'  '+p+'\n' for p in paths)
    assert raw(out/'binary.sha256')==hashes.encode() and raw(out/'binary-sha-check.txt')==(''.join(p+': OK\n' for p in paths)).encode()
    hpaths=['residual_overlap_calibration','libtriplebit_core.a']
    assert raw(out/'helper.sha256')==(''.join(sha(bytes_by[p])+'  build/'+p+'\n' for p in hpaths)).encode()
    for base,obj in [('storage',STORAGE),('scalar',SCALAR)]:
        for kind in ('nm','readelf','objdump'):
            content=raw(out/(base+'.'+kind));assert 0<len(content)<=134217728
            assert b'\x00' not in content
    exact_files(out,ARM_FILES)
    return result,build,{k:sha(v) for k,v in bytes_by.items()}
def bind(out,head,mode):
    prov=json.loads(raw(out/'provider.json'))
    expected={'GITHUB_SHA':head,'GITHUB_RUN_ATTEMPT':'1','GITHUB_EVENT_NAME':'push','GITHUB_REF':REF,'GITHUB_REPOSITORY':'oeljeklaus-you/TripleBit','GITHUB_JOB':'matched','GITHUB_WORKFLOW_REF':'oeljeklaus-you/TripleBit/'+WF+'@'+REF,'GITHUB_WORKFLOW_SHA':head,'RUNNER_OS':'Linux','RUNNER_ARCH':'X64','MODE':mode}
    assert set(prov)==set(expected)|{'GITHUB_RUN_ID','GITHUB_RUN_NUMBER','GITHUB_WORKSPACE','RUNNER_TEMP'}
    assert all(prov[k]==v for k,v in expected.items())
    assert all(re.fullmatch('[1-9][0-9]{0,19}',prov[k]) for k in ('GITHUB_RUN_ID','GITHUB_RUN_NUMBER'))
    assert all(Path(prov[k]).is_absolute() for k in ('GITHUB_WORKSPACE','RUNNER_TEMP'))
    return prov
def main2():
    action,mode,out_s,*rest=sys.argv[1:];out=Path(out_s)
    assert mode in ('off','combo_off')
    head,a,b=source_evidence(out)
    provider=bind(out,head,mode)
    c=inventory(raw(out/'candidate-inventory.txt'));v={p:c[p] for p in ADDITIONS}
    stage=Path(provider['RUNNER_TEMP'])/'triplebit-marker-canonical'
    compiler='/usr/bin/x86_64-linux-gnu-g++-13'
    if action=='prepare':
        assert rest==['A'] or rest==['B']
        verify_stage(stage,b,v)
        if rest==['A']:reverse(stage)
        expect=a if rest==['A'] else b
        verify_stage(stage,expect,v)
        rows=''.join(mode+' blob '+oid+'\t'+p+'\n' for p,(mode,oid) in sorted({**expect,**v}.items()))
        (out/rest[0]/'source-inventory.txt').write_text(rows)
    elif action=='build':
        arm,=rest;assert arm in ('A','B');d=out/arm
        commands=json.loads(raw(d/'compile_commands.json'))
        assert Path(commands[0]['directory'])==stage/'build'
        result=check_build(commands,raw(d/'build.txt').decode().splitlines(),{p.stem:p.read_text() for p in (d/'links').glob('*.txt')},mode,compiler)
        check_helper_build(d,mode,compiler,str(stage/'build'))
        (d/'actual-build.json').write_text(json.dumps(result,sort_keys=True)+'\n')
    elif action=='receipt':
        assert not rest
        tools=json.loads(raw(out/'toolchain.json'))
        assert set(tools)==set(TOOLS)
        for k,row in tools.items():
            assert set(row)=={'resolved','sha256','version'} and Path(row['resolved']).is_absolute() and re.fullmatch('[0-9a-f]{64}',row['sha256']) and row['version']
        ra,ba,ha=verify_arm(out/'A',mode,compiler,a,v);rb,bb,hb=verify_arm(out/'B',mode,compiler,b,v)
        assert ba==bb==stage/'build'
        changed=sorted(k for k in SELECTED if ha[k]!=hb[k])
        assert changed==sorted([STORAGE,SCALAR]),('unrelated object spill or absent marker change',changed)
        # Archive and linked ELF differences are permitted only as derived
        # artifacts. No automatic blanket symbol approval: independent raw
        # exact storage relocation/function closure review remains required.
        assert ha['libtriplebit_core.a']!=hb['libtriplebit_core.a']
        delta={'changed_objects':changed,'changed_linked_artifacts':sorted(k for k in BINS if ha[k]!=hb[k]),
               'status':'HOLD_PENDING_INDEPENDENT_EXACT_SYMBOL_RELOCATION_AND_LEGACY_BODY_REVIEW',
               'named_source_targets':['triplebit::detail::FreshAnalyzedDelete::operator()','triplebit::detail::make_complete_fresh_analyzed','triplebit::detail::is_complete_fresh_analyzed_owner','triplebit::Store::build_analyzed'],
               'required':'Exact named std shared-control-block specialization, deleter RTTI/vtable and allocation/destruction closure only; no substring whitelist. Independent raw storage object audit, all unrelated function bytes/relocations identical or HOLD.'}
        (out/'closure-delta.json').write_text(json.dumps(delta,sort_keys=True)+'\n')
        result={'mode':mode,'provider':provider,'product_trees':[A_TREE,B_TREE],'A':ra,'B':rb,'A_hashes':ha,'B_hashes':hb,'closure':delta,'native_runs':0,'timing':False}
        (out/'receipt.json').write_text(json.dumps(result,sort_keys=True)+'\n')
        exact_files(out,TOP|{'A/'+p for p in ARM_FILES}|{'B/'+p for p in ARM_FILES})
    else:assert False
if __name__=='__main__':main2()
