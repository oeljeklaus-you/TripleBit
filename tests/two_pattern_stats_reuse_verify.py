"""Exact source, ABI and ordinary correctness receipt proof for resident analyzed build."""
import argparse, hashlib, json, os, re, shlex, subprocess
from pathlib import Path
import xml.etree.ElementTree as ET

EXPECTED=Path('tests/physical_plan_combined_expected.json')
A='TRIPLEBIT_EXPERIMENTAL_PHYSICAL_ORDERED_PAIR'
B='TRIPLEBIT_EXPERIMENTAL_PHYSICAL_BASIC_ROOT'
C='TRIPLEBIT_EXPERIMENTAL_AGGREGATE_PRODUCER'
HOOKS=('TRIPLEBIT_TEST_PHYSICAL_ORDERED_PAIR','TRIPLEBIT_TEST_PHYSICAL_BASIC_ROOT','TRIPLEBIT_AGGREGATE_PRODUCER_WORK_COUNTERS')
NAMES={'physical_ordered_pair_exact','physical_basic_root','aggregate_producer_exact','resident_analyzed_build','unmatched_modal_peak'}
SAN_NAMES=NAMES|{'engine','frozen_dictionary_generations','memory_session_generations','memory_generation_owner'}
BASE='e6dd886b514622bc14572b59fa913ec16c97f221'
TREE='1a1da711b91751a136e4c340c7ff85a99d034a51'
BRANCH='validation/two-pattern-stats-reuse-focused-20261231'
PARENT_PRODUCT={'src/query/execution.cpp': 'edc6396e51d03108b17a7ee2c79627803cf57f76', 'tests/unmatched_modal_peak.cpp': '80deec7c85dceb9a8ff3cbd5e1e9b81715257429'}
NEW_PRODUCT={'src/query/execution.cpp': 'fbf4e60e43f26542b43a9c5ca3b0c0edbf20a91d', 'src/query/two_pattern_stats_test.hpp': 'a4844328823a73c9a6f07c992bcc8aa32e4e8ca4', 'tests/unmatched_modal_peak.cpp': '988fe08cb381ed59fed179a2183be0caf4ce5104'}
PINS={'CMakeLists.txt':'485822e89ccd443a643445cb1552fd931f0a4926','include/triplebit.hpp':'e4b41cc442c6c1fcf1a9fe2d36f087c22d4bf212','src/query/algebra.cpp':'ff211b2f0a289254dc98c41dee3e9cae16811607','src/storage/graph.hpp':'39da06bdff6c13ba880b81d18180640d67d9c736','src/storage/storage.cpp':'6d414290cb474d84ce6c06ff569458dc419b3788','src/storage/scan.cpp':'57f1d8f80a81c98c6dbd8db47a265d57da942c16','src/storage/snapshot.cpp':'fc8329302a1c93db32e651ebcd4153dcadd6b75b','src/query/umpc_probe_bypass_test.hpp':'bf28c8bdbe7578aa13c0885d3038798904f812e7','tests/physical_plan_combined_expected.json':'65ad8209449472ab0eda5f262ed84a6613c4cd83','tests/resident_analyzed_build.cpp':'443ce4f40d56ccfbc901ef98600d619715623e92','tests/resident_analyzed_budgeted_verify.py':'76158c9ae07791d08fd18444a20ef0ac12c048b2'}
UMPC='TRIPLEBIT_EXPERIMENTAL_UNMATCHED_MODAL_PEAK'
BYPASS='TRIPLEBIT_EXPERIMENTAL_UMPC_PROBE_BYPASS'
TEST='TRIPLEBIT_TEST_UMPC_PROBE_BYPASS'
REUSE_FLAG='TRIPLEBIT_EXPERIMENTAL_TWO_PATTERN_STATS_REUSE'
REUSE_HOOK='TRIPLEBIT_TEST_TWO_PATTERN_STATS_REUSE'
REUSE=False
OBJECTS=['CMakeFiles/triplebit_core.dir/src/retrieval/hybrid.cpp.o', 'CMakeFiles/triplebit_core.dir/src/retrieval/text.cpp.o', 'CMakeFiles/triplebit_core.dir/src/retrieval/vector.cpp.o', 'CMakeFiles/triplebit_core.dir/src/rdf/regex.cpp.o', 'CMakeFiles/triplebit_core.dir/src/rdf/digest.cpp.o', 'CMakeFiles/triplebit_core.dir/src/rdf/rdf_value.cpp.o', 'CMakeFiles/triplebit_core.dir/src/rdf/shacl.cpp.o', 'CMakeFiles/triplebit_core.dir/src/sparql/syntax.cpp.o', 'CMakeFiles/triplebit_core.dir/src/sparql/sparql_update.cpp.o', 'CMakeFiles/triplebit_core.dir/src/query/algebra.cpp.o', 'CMakeFiles/triplebit_core.dir/src/query/execution.cpp.o', 'CMakeFiles/triplebit_core.dir/src/query/explore.cpp.o', 'CMakeFiles/triplebit_core.dir/src/query/parallel/parallel_scan.cpp.o', 'CMakeFiles/triplebit_core.dir/src/query/parallel/query_workers.cpp.o', 'CMakeFiles/triplebit_core.dir/src/storage/storage.cpp.o', 'CMakeFiles/triplebit_core.dir/src/storage/wal_changes.cpp.o', 'CMakeFiles/triplebit_core.dir/src/storage/wal_dictionary.cpp.o', 'CMakeFiles/triplebit_core.dir/src/storage/scan.cpp.o', 'CMakeFiles/triplebit_core.dir/src/storage/snapshot.cpp.o', 'CMakeFiles/triplebit_core.dir/src/storage/dataset_backup.cpp.o', 'CMakeFiles/triplebit_core.dir/src/storage/dataset_vacuum.cpp.o', 'CMakeFiles/triplebit.dir/src/cli/main.cpp.o', 'CMakeFiles/memory_worker.dir/experiments/memory/worker.cpp.o', 'CMakeFiles/memory_worker.dir/experiments/memory/memory_adjacency.cpp.o', 'CMakeFiles/triplebit_worker_deadline_test.dir/tests/worker_deadline.cpp.o', 'CMakeFiles/triplebit_memory_session_test.dir/tests/memory_session.cpp.o', 'CMakeFiles/triplebit_memory_generation_test.dir/tests/memory_generation.cpp.o', 'CMakeFiles/triplebit_resident_analyzed_build_test.dir/tests/resident_analyzed_build.cpp.o', 'CMakeFiles/triplebit_frozen_dictionary_test.dir/tests/frozen_dictionary.cpp.o', 'CMakeFiles/triplebit_receipt_policy_test.dir/tests/receipt_policy.cpp.o', 'CMakeFiles/triplebit_receipt_page_test.dir/tests/receipt_page.cpp.o', 'CMakeFiles/triplebit_receipt_archive_test.dir/tests/receipt_archive.cpp.o', 'CMakeFiles/triplebit_dataset_create_atomic_test.dir/tests/dataset_create_atomic.cpp.o', 'CMakeFiles/triplebit_receipt_rotation_test.dir/tests/receipt_rotation.cpp.o', 'CMakeFiles/triplebit_receipt_cold_vacuum_test.dir/tests/receipt_cold_vacuum.cpp.o', 'CMakeFiles/triplebit_receipt_preflight_bench.dir/tests/benchmark_receipt_preflight.cpp.o', 'CMakeFiles/triplebit_receipt_capacity_bench.dir/tests/benchmark_receipt_capacity.cpp.o', 'CMakeFiles/triplebit_cold_receipt_bench.dir/tests/benchmark_cold_receipts.cpp.o', 'CMakeFiles/triplebit_vacuum_prepare.dir/tests/vacuum_prepare.cpp.o', 'CMakeFiles/triplebit_overlay_estimates_test.dir/tests/overlay_estimates.cpp.o', 'CMakeFiles/triplebit_checked_cursor_interior_test.dir/tests/checked_cursor_interior.cpp.o', 'CMakeFiles/triplebit_physical_basic_root_test.dir/tests/physical_basic_root.cpp.o', 'CMakeFiles/triplebit_exact_pair_replay_test.dir/tests/exact_pair_replay.cpp.o', 'CMakeFiles/triplebit_aggregate_producer_test.dir/tests/aggregate_producer.cpp.o', 'CMakeFiles/triplebit_eager_factorized_star_test.dir/tests/eager_factorized_star.cpp.o', 'CMakeFiles/triplebit_swar_decode_test.dir/tests/swar_decode.cpp.o', 'CMakeFiles/triplebit_swar_decode_scalar_test.dir/tests/swar_decode.cpp.o', 'CMakeFiles/triplebit_swar_decode_scalar_test.dir/src/storage/storage.cpp.o', 'CMakeFiles/triplebit_physical_ordered_pair_test.dir/tests/physical_ordered_pair.cpp.o', 'CMakeFiles/triplebit_tests.dir/tests/engine.cpp.o', 'CMakeFiles/triplebit_recovery_rounds.dir/tests/managed_recovery_rounds.cpp.o', 'CMakeFiles/triplebit_managed_backup_soak.dir/tests/managed_backup_soak.cpp.o', 'CMakeFiles/triplebit_late_enospc.dir/tests/managed_wal_overlap_fault.cpp.o', 'CMakeFiles/triplebit_contention.dir/tests/p2_managed_contention.cpp.o', 'CMakeFiles/triplebit_recorded_write_phases.dir/tests/p2_recorded_write_phases.cpp.o', 'CMakeFiles/triplebit_personalized_rank_test.dir/tests/personalized_rank.cpp.o', 'CMakeFiles/triplebit_embedded_admission.dir/tests/embedded_graph_write_admission.cpp.o', 'CMakeFiles/lubm_scale.dir/tests/lubm_scale.cpp.o', 'CMakeFiles/triplebit_post_publish_fsync_fault.dir/tests/post_publish_fsync_fault.cpp.o', 'CMakeFiles/memory_probe.dir/experiments/memory/probe.cpp.o', 'CMakeFiles/memory_probe.dir/experiments/memory/memory_adjacency.cpp.o', 'CMakeFiles/triplebit_bench.dir/tests/benchmark.cpp.o', 'CMakeFiles/triplebit_parallel_bench.dir/tests/parallel_matrix.cpp.o', 'CMakeFiles/triplebit_vector_bench.dir/tests/benchmark_vectors.cpp.o', 'CMakeFiles/triplebit_retrieval_bench.dir/tests/benchmark_retrieval.cpp.o', 'CMakeFiles/triplebit_eager_count_bench.dir/tests/benchmark_eager_metadata_counts.cpp.o', 'CMakeFiles/triplebit_unmatched_modal_peak_test.dir/tests/unmatched_modal_peak.cpp.o']

def git(*a):return subprocess.check_output(['git',*a])
def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def source(e):
 assert os.environ['GITHUB_REF']=='refs/heads/'+BRANCH and os.environ['GITHUB_RUN_ATTEMPT']=='1' and os.environ['RUNNER_OS']=='Linux' and os.environ['GITHUB_EVENT_NAME']=='push'
 assert git('rev-parse','HEAD').decode().strip()==os.environ['GITHUB_SHA']
 assert git('show','-s','--format=%P','HEAD').decode().strip()==BASE
 assert git('rev-parse','HEAD^^{tree}').decode().strip()==TREE
 assert not git('status','--porcelain')
 changed=set(git('diff','--name-only','-z','HEAD^','HEAD').decode().split('\0')[:-1])
 assert changed==set(NEW_PRODUCT)|{'.github/workflows/ci.yml','.github/workflows/two-pattern-stats-reuse-focused.yml','tests/two_pattern_stats_reuse_verify.py'}
 for n,h in NEW_PRODUCT.items():
  assert blob(Path(n).read_bytes())==h and git('rev-parse','HEAD:'+n).decode().strip()==h
  if n in PARENT_PRODUCT:assert blob(git('show','HEAD^:'+n))==PARENT_PRODUCT[n]
 for n,h in PINS.items():
  assert blob(Path(n).read_bytes())==h==blob(git('show','HEAD^:'+n))
 original=git('show','HEAD^:.github/workflows/ci.yml')
 previous=b'validation/umpc-probe-necessity-focused-20261231]'
 assert original.count(previous)==1
 assert Path('.github/workflows/ci.yml').read_bytes()==original.replace(previous,previous[:-1]+b', '+BRANCH.encode()+b']')
 def strip_off(raw):
  stack=[];out=[]
  def active():return all(q[1] for q in stack if q[0])
  def owned(line):return REUSE_FLAG in line or REUSE_HOOK in line
  for line in raw.splitlines(keepends=True):
   x=line.strip()
   if re.match(r'#\s*(if|ifdef|ifndef)\b',x):
    own=owned(x);stack.append([own,False if own else True])
    if not own and active():out.append(line)
   elif x.startswith('#elif'):
    if stack[-1][0]:assert owned(x);stack[-1][1]=False
    elif active():out.append(line)
   elif x=='#else':
    if stack[-1][0]:stack[-1][1]=not stack[-1][1]
    elif active():out.append(line)
   elif x=='#endif':
    own,_=stack.pop()
    if not own and active():out.append(line)
   elif active():out.append(line)
  assert not stack
  return ''.join(out).encode()
 for n in PARENT_PRODUCT:
  assert strip_off(Path(n).read_text())==git('show','HEAD^:'+n)
 print('TWO_PATTERN_STATS_SOURCE_PASS exact old UMPC bypass/nohook source inverse; no binary equivalence claim')
def abi(bits,diag,san,compiler,out,max_stack=False,umpc=False,bypass=False,hook=False):
 configured(out,san,bits,max_stack,bypass,hook,compiler)
 compiler_info=(out/'CMakeCXXCompiler.cmake').read_text()
 def property(key):
  values=re.findall(r'^set\('+key+r' "([^"]+)"\)$',compiler_info,re.M);assert len(values)==1
  return values[0]
 driver=property('CMAKE_CXX_COMPILER');identity=property('CMAKE_CXX_COMPILER_ID');version=property('CMAKE_CXX_COMPILER_VERSION')
 assert Path(driver).resolve()==Path(compiler).resolve() and version
 assert identity==('Clang' if san else 'GNU') and version==('18.1.3' if san else '13.3.0')
 if san:assert Path(compiler).name=='clang++' and driver==compiler
 print('RESIDENT_ANALYZED_COMPILER_EXACT',identity,version)
 rows=json.loads((out/'compile_commands.json').read_text());assert len(rows)==67
 outputs=set();source_targets={}
 core=0;scalar_storage=scalar_test=0;tests={}
 for row in rows:
  args=row.get('arguments') or shlex.split(row['command'])
  assert Path(args[0]).resolve()==Path(compiler).resolve()
  if san:assert args[0]==compiler
  assert args.count('-o')==args.count('-c')==1
  directory=Path(row['directory']).resolve(strict=True)
  source=(directory/Path(row['file'])).resolve(strict=True)
  assert (directory/Path(args[args.index('-c')+1])).resolve(strict=True)==source
  rel=source.relative_to(Path.cwd().resolve()).as_posix()
  output=(directory/Path(args[args.index('-o')+1])).resolve().relative_to(directory).as_posix()
  match=re.fullmatch(r'CMakeFiles/([^/]+)\.dir/'+re.escape(rel)+r'\.o',output);assert match
  assert output not in outputs;outputs.add(output)
  if row.get('output') is not None:assert (directory/Path(row['output'])).resolve()==directory/output
  source_targets.setdefault(rel,set()).add(match[1])
  is_core=output.startswith('CMakeFiles/triplebit_core.dir/');core+=is_core
  allowed=set()
  for name,active in ((A,bits[0]=='1' and is_core),(B,bits[1]=='1'),(C,bits[2]=='1')):
   if active:allowed.add('-D'+name+'=1')
  if umpc:allowed.add('-D'+UMPC+'=1')
  if bypass:allowed.add('-D'+BYPASS+'=1')
  if hook:allowed.update(('-D'+TEST+'=1','-D'+REUSE_HOOK+'=1'))
  if REUSE:allowed.add('-D'+REUSE_FLAG+'=1')
  if max_stack:allowed.update('-D'+h+'=1' for h in ('TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY','TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA','TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION'))
  if diag:allowed.update('-D'+h+'=1' for h in HOOKS)
  if output.startswith('CMakeFiles/triplebit_swar_decode_scalar_test.dir/'):
   assert row['file'].endswith(('/src/storage/storage.cpp','/tests/swar_decode.cpp'))
   allowed.add('-DTRIPLEBIT_FORCE_SCALAR_ID_DECODE=1')
   scalar_storage+=row['file'].endswith('/src/storage/storage.cpp')
   scalar_test+=row['file'].endswith('/tests/swar_decode.cpp')
  actual=[x for x in args if x.startswith(('-DTRIPLEBIT_','-UTRIPLEBIT_'))]
  assert len(actual)==len(allowed) and set(actual)==allowed,(row['file'],actual,allowed)
  assert ('-fsanitize=address,undefined' in args)==san
  assert ('-fno-omit-frame-pointer' in args)==san
  name=Path(row['file']).name
  if name in ('physical_ordered_pair.cpp','physical_basic_root.cpp','aggregate_producer.cpp','resident_analyzed_build.cpp','unmatched_modal_peak.cpp'):tests[name]=tests.get(name,0)+1
 assert core==21 and scalar_storage==scalar_test==1 and tests=={'physical_ordered_pair.cpp':1,'physical_basic_root.cpp':1,'aggregate_producer.cpp':1,'resident_analyzed_build.cpp':1,'unmatched_modal_peak.cpp':1}
 duplicates={p:t for p,t in source_targets.items() if len(t)>1}
 assert outputs==set(OBJECTS) and len(source_targets)==64 and duplicates=={
  'src/storage/storage.cpp':{'triplebit_core','triplebit_swar_decode_scalar_test'},
  'tests/swar_decode.cpp':{'triplebit_swar_decode_test','triplebit_swar_decode_scalar_test'},
  'experiments/memory/memory_adjacency.cpp':{'memory_worker','memory_probe'}}
 print('RESIDENT_ANALYZED_ABI_EXACT 67 unique objects 64 sources core21 scalar2 five focused TUs',bits,diag,san)
TARGETS=['triplebit_physical_ordered_pair_test','triplebit_physical_basic_root_test','triplebit_aggregate_producer_test','triplebit_resident_analyzed_build_test','triplebit_unmatched_modal_peak_test']
SAN_TARGETS=['triplebit_tests','triplebit_frozen_dictionary_test','triplebit_memory_session_test','triplebit_memory_generation_test']
INCLUDE_ONLY={'lubm_scale','triplebit','triplebit_bench','triplebit_checked_cursor_interior_test','triplebit_eager_count_bench','triplebit_eager_factorized_star_test','triplebit_embedded_admission','triplebit_exact_pair_replay_test','triplebit_parallel_bench','triplebit_receipt_capacity_bench','triplebit_receipt_preflight_bench','triplebit_retrieval_bench','triplebit_vacuum_prepare','triplebit_vector_bench'}
def feature_flags(san,bits,max_stack,bypass,hook):
 assert bypass and (bits,max_stack,hook,REUSE) in (('000',False,False,False),('000',False,False,True),('000',False,True,False),('000',False,True,True),('111',True,False,True))
 assert san==(bits=='111')
 flags=[]
 if bits=='111':flags+=['-D'+B+'=1','-D'+C+'=1']
 if max_stack:flags+=['-D'+h+'=1' for h in ('TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY','TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA','TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION')]
 flags+=['-D'+UMPC+'=1']
 if bypass:flags+=['-D'+BYPASS+'=1']
 if hook:flags+=['-D'+TEST+'=1']
 if REUSE:flags+=['-D'+REUSE_FLAG+'=1']
 if hook:flags+=['-D'+REUSE_HOOK+'=1']
 if san:flags+=['-O1','-g','-fsanitize=address,undefined','-fno-omit-frame-pointer']
 return flags
def configured(out,san,bits,max_stack,bypass,hook,driver):
 assert driver==('/usr/bin/clang++' if san else '/usr/bin/x86_64-linux-gnu-g++-13')
 rows=json.loads((out/'compile_commands.json').read_text());assert len(rows)==len(OBJECTS)==67
 directories={r['directory'] for r in rows};assert len(directories)==1
 build=Path(next(iter(directories)));assert build.is_absolute() and build.name=='build'
 root=build.parent;recipes={};flags=feature_flags(san,bits,max_stack,bypass,hook)
 for row,obj in zip(rows,OBJECTS):
  assert set(row)=={'directory','file','output','command'} and row['output']==obj
  target,src=obj.removeprefix('CMakeFiles/').split('.dir/',1);src=src[:-2]
  assert row['file']==str(root/src)
  fault=target=='triplebit_post_publish_fsync_fault'
  macros=(['-DTRIPLEBIT_FORCE_SCALAR_ID_DECODE=1'] if target=='triplebit_swar_decode_scalar_test' else [])
  if target=='triplebit_core' and bits=='111':macros+=['-D'+A+'=1']
  if fault:macros+=['-Dtriplebit_post_publish_fsync_fault_EXPORTS']
  includes=['include','src'] if target=='triplebit_core' else ['include'] if target in INCLUDE_ONLY else ['src'] if target=='triplebit_worker_deadline_test' else [] if fault else ['src','include']
  want=[driver]+macros+['-I'+str(root/x) for x in includes]+flags+(['-g'] if san else ['-O3','-DNDEBUG'])+(['-fPIC'] if fault else ['-std=c++20'])+['-o',obj,'-c',str(root/src)]
  assert shlex.split(row['command'])==want,('exact configured command',obj)
  recipes[obj]=want
 return recipes,str(build)
def expected_link(t,san,bits,max_stack,bypass,hook,driver):
 owned=[x for x in OBJECTS if x.startswith('CMakeFiles/'+t+'.dir/')]
 assert len(owned)==1
 dep='--dependency-file=CMakeFiles/'+t+'.dir/link.d'
 flags=feature_flags(san,bits,max_stack,bypass,hook)
 opts=['-g','-fsanitize=address,undefined','-Xlinker',dep] if san else ['-O3','-DNDEBUG','-Wl,'+dep]
 return [driver]+flags+opts+owned+['-o',t,'libtriplebit_core.a','/usr/lib/x86_64-linux-gnu/libpcre2-8.so','/usr/lib/x86_64-linux-gnu/libcrypto.so']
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

def actual_recipes(out,san,bits,max_stack,bypass,hook):
 assert __debug__
 driver=(out/'compiler.driver').read_text().strip()
 expected,build=configured(out,san,bits,max_stack,bypass,hook,driver)
 targets=TARGETS+(SAN_TARGETS if san else [])
 selected={x for x in expected if x.startswith('CMakeFiles/triplebit_core.dir/') or x.split('.dir/',1)[0].removeprefix('CMakeFiles/') in targets}
 assert len(selected)==(30 if san else 26)
 actual,grammar=parse_build_log((out/'build.log').read_text().splitlines(),driver,build,targets,selected)
 assert len(actual['driver'])==len(selected)+len(targets) and len(actual['ar'])==len(actual['ranlib'])==1
 used=[]
 for obj in selected:
  a=expected[obj];bs=[x for x in actual['driver'] if x.count('-o')==1 and '-c' in x and x[x.index('-o')+1]==obj];assert len(bs)==1
  b=bs[0];assert b.count('-c')==1 and b.count('-MD')==b.count('-MT')==b.count('-MF')==1
  k=b.index('-MD');assert b[k:k+5]==['-MD','-MT',obj,'-MF',obj+'.d'] and b[:k]+b[k+5:]==a
  used.append(b)
 assert {x.name for x in (out/'target-link-recipes').iterdir()}=={t+'.link.txt' for t in set(targets)|{'triplebit_core'}}
 defs={'-D'+UMPC+'=1'}
 if bypass:defs.add('-D'+BYPASS+'=1')
 if hook:defs.update(('-D'+TEST+'=1','-D'+REUSE_HOOK+'=1'))
 if REUSE:defs.add('-D'+REUSE_FLAG+'=1')
 if bits=='111':defs.update(('-D'+B+'=1','-D'+C+'=1'))
 if max_stack:defs.update('-D'+x+'=1' for x in ('TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY','TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA','TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION'))
 for t in targets:
  ls=(out/'target-link-recipes'/(t+'.link.txt')).read_text().splitlines();assert len(ls)==1
  a=shlex.split(ls[0]);assert a==expected_link(t,san,bits,max_stack,bypass,hook,driver);assert a[0]==driver and a.count('-o')==1 and a[a.index('-o')+1]==t and '-c' not in a
  owned=[x for x in expected if x.startswith('CMakeFiles/'+t+'.dir/')];assert len(owned)==1 and [x for x in a if x.endswith('.o')]==owned
  assert [x for x in a if x.endswith('.a')]==['libtriplebit_core.a']
  assert [x for x in a if x.endswith('.so')]==['/usr/lib/x86_64-linux-gnu/libpcre2-8.so','/usr/lib/x86_64-linux-gnu/libcrypto.so']
  actual_defs=[x for x in a if x.startswith(('-D','-U'))];want=defs|({'-DNDEBUG'} if not san else set())
  assert len(actual_defs)==len(want) and set(actual_defs)==want
  assert ('-fsanitize=address,undefined' in a)==san and all(x=='-fsanitize=address,undefined' for x in a if x.startswith('-fsanitize='))
  assert actual['driver'].count(a)==1;used.append(a)
 assert sorted(used)==sorted(actual['driver'])
 ar,ran=[shlex.split(x) for x in (out/'target-link-recipes/triplebit_core.link.txt').read_text().splitlines()]
 core=[x for x in OBJECTS if x.startswith('CMakeFiles/triplebit_core.dir/')];assert len(core)==21
 assert (ar[0],ran[0])==(('/usr/bin/ar','/usr/bin/ranlib') if san else ('/usr/bin/x86_64-linux-gnu-ar','/usr/bin/x86_64-linux-gnu-ranlib'))
 assert ar[1:]==['qc','libtriplebit_core.a']+core and ran[1:]==['libtriplebit_core.a'] and actual['ar']==[ar] and actual['ranlib']==[ran]
 print('UMPC_PROBE_ACTUAL_RECIPES_EXACT',len(selected),len(targets),21)
def receipt(e,diag,out,full=False,san=False,umpc=False,bypass=False,hook=False,bits="000",max_stack=False):
 actual_recipes(out,san,bits,max_stack,bypass,hook)
 assert (out/'build.pipe-status').read_text().splitlines()==['0','0'] and (out/'ctest.pipe-status').read_text().splitlines()==['0','0']
 limits=(out/'correctness-limits.txt').read_text().splitlines()
 assert limits==(['SANITIZER_SCOPED_NO_AS_LIMIT','deadline_seconds=175','cleanup_seconds=5'] if san else ['as_soft_kib=262144','as_hard_kib=1048576','deadline_seconds=175','cleanup_seconds=5'])
 inventory=[t['name'] for t in json.loads((out/'ctest-inventory.json').read_text())['tests']]
 assert len(inventory)==len(set(inventory))==79 and set(inventory)==set(e['full_registry'])|{'resident_analyzed_build','unmatched_modal_peak'}
 cases=list(ET.parse(out/'ctest.junit.xml').getroot().iter('testcase'))
 assert not full
 names=SAN_NAMES if san else NAMES
 assert len(cases)==len(names) and {c.attrib['name'] for c in cases}==names
 assert all(c.attrib.get('status')=='run' and not list(c.iter('failure')) and not list(c.iter('error')) and not list(c.iter('skipped')) for c in cases)
 log=(out/'last-test.log').read_text()
 header=re.compile(r'^(\d+)/(\d+) Testing: ([A-Za-z0-9_]+)\n\1/\2 Test: \3\n',re.M)
 headers=list(header.finditer(log));assert len(headers)==len(names)
 found={}
 for i,h in enumerate(headers):
  index,total,name=h.groups()
  assert name in names and name not in found and int(index)==inventory.index(name)+1 and int(total)==len(inventory) and int(index)>0 and (i==0 or int(index)>int(headers[i-1][1]))
  section=log[h.end():headers[i+1].start() if i+1<len(headers) else len(log)]
  start='Output:\n'+'-'*58+'\n';assert section.count(start)==1
  body=section.split(start,1)[1]
  end=re.compile(r'^<end of output>\nTest time =\s+\d+(?:\.\d+)? sec\n'+'-'*58+r'\nTest Passed\.\n"'+re.escape(name)+r'" end time:',re.M)
  matches=list(end.finditer(body));assert len(matches)==1
  found[name]=body[:matches[0].start()]
 assert set(found)==names
 klass='diag' if diag else 'nohook'
 a=found['physical_ordered_pair_exact']
 assert a.count('PHYS_PAIR_EXACT_DONE 22')==1
 ar={}
 for name,n,h,s,p0,p1 in re.findall(r"PHYS_PAIR (\S+) rows (\d+) hash (\d+)((?: \d+){9}) probe((?: \d+){6}) probe((?: \d+){6})",a):
  assert name not in ar;ar[name]={'rows':int(n),'hash':int(h),'stages':list(map(int,s.split())),'probe':[list(map(int,p0.split())),list(map(int,p1.split()))]}
 assert ar==e['a_'+klass] and len(ar)==22 and sum(x['rows'] for x in ar.values())==38914
 b=found['physical_basic_root']
 assert b.count('V1B_NATIVE_CORRECTNESS_ONLY PASS')==1 and re.findall(r'V1B_ASK ([01])',b)==['1','0']
 caps=re.findall(r'V1B_CAPACITY cap=(\d+)',b);assert len(caps)==1
 cap=int(caps[0]);assert 4<=cap<=64,'HOLD: genuine full+partial contention unavailable'
 br={}
 for name,r in re.findall(r'V1B_CASE (\S+) ([^\n\r]+)',b):
  assert name not in br;br[name]=r
 assert br==e['b_'+klass] and len(br)==35 and sum(int(re.search(r'rows=(\d+)',v)[1]) for v in br.values())==31764
 c=found['aggregate_producer_exact']
 assert c.count('aggregate producer exact qualification passed (no latency assertion)')==1
 cr=re.findall(r'producer (\d+ intended [^\n\r]+)',c)
 assert cr==e['c_'+klass] and len(cr)==13
 # Root/worker/aggregate semantics and old ordered route verified independently against
 # exact prior standalone receipts, not baselines derived after observing combination.
 assert found['resident_analyzed_build'].strip().splitlines()==[
  'RESIDENT_ANALYZED empty PASS',
  'RESIDENT_ANALYZED cross-block/cap/cancellation PASS',
  'RESIDENT_ANALYZED mode-tie/orientations/old-pin/update PASS',
  'RESIDENT_ANALYZED_BUDGETED PASS',
  'RESIDENT_ANALYZED_BUILD PASS']
 if san:
  assert 'Ordered final disk pair preserves exact raw rows, bounds, CRC scope and WAL fallback' in found['engine']
  assert 'PASS frozen dictionary threshold, exact retained generations, novel fallback, blank, endpoint delta, block pair and durable roundtrip' in found['frozen_dictionary_generations']
 u=found['unmatched_modal_peak']
 final=re.findall(r'^UMPC_FOCUSED_EXACT (\d) (\d+) (\d+) (\d+) (\d+)$',u,re.M)
 assert final==[(str(int(umpc)),'288',str(48 if umpc else 0),'15','4')]
 scene={'both-unmatched':(777,3850,8724),'one-unmatched':(800,2401,5702),'no-output':(0,3102,7300)}
 seen={}
 for line in u.strip().splitlines():
  if not line.startswith('UMPC_WORK '):continue
  _,name,mode,orientation,reverse,enabled,output,po,pr,mo,mr,stream,buffer=line.split()
  mode,orientation,reverse,enabled,output,po,pr,mo,mr,stream,buffer=map(int,(mode,orientation,reverse,enabled,output,po,pr,mo,mr,stream,buffer))
  key=(name,mode,orientation,reverse)
  assert key not in seen and name in scene and mode in (1,2) and orientation in range(4) and reverse in (0,1)
  rows,seed,maximum=scene[name]
  assert enabled==int(umpc) and output==rows and po==1+rows and pr==seed+rows and mo==2 and 2*rows<=mr<=maximum and stream==0 and buffer==(2 if rows else 0)
  seen[key]=[output,po,pr,mo,mr,stream,buffer]
 assert len(seen)==48 and set(seen)=={(name,mode,o,r) for name in scene for mode in (1,2) for o in range(4) for r in (0,1)}
 counters={}
 for line in u.strip().splitlines():
  if not line.startswith('UMPC_CERTIFICATE '):continue
  _,name,mode,orientation,reverse,enabled,active,count=line.split()
  mode,orientation,reverse,enabled,active,count=map(int,(mode,orientation,reverse,enabled,active,count))
  key=(name,mode,orientation,reverse)
  assert key not in counters and name in {'both-unmatched','one-unmatched','same-mode','residual-uncertified','opposite-present-one','cheap-selective','dense','no-output','tied-peak'} and mode in range(4) and orientation in range(4) and reverse in (0,1)
  assert enabled==1 and active==int(bypass)
  expect=mode in (1,2) and name not in ('same-mode','dense') and not (bypass and name=='cheap-selective')
  assert count==int(expect);counters[key]=count
 assert len(counters)==(288 if hook else 0) and sum(counters.values())==((96 if bypass else 112) if hook else 0)
 assert sum(v for k,v in counters.items() if k[0]=='cheap-selective')==((0 if bypass else 16) if hook else 0)
 # Exact new diagnostic receipt, not total planner lookup counts.
 scene_names={'both-unmatched','one-unmatched','same-mode','residual-uncertified','opposite-present-one','cheap-selective','dense','no-output','tied-peak'}
 observed={};controls={};reloads=[]
 controls_expected={'two-shared-one-key':(2 if REUSE else 4,0,0),'zero-shared':(2,0,0),'two-shared-endpoints':(2,0,0),'same-predicate':(2 if REUSE else 4,0,0),'three-patterns':(7,0,0),'known-bound':(0,0,0),'variable-predicate':(0,0,0),'same-slot':(0,0,0),'missing-predicate':(0,0,0)}
 for line in u.strip().splitlines():
  if not line.startswith('TWO_PATTERN_STATS'):continue
  fields=line.split(' ')
  if fields[0]=='TWO_PATTERN_STATS':
   assert len(fields)==9
   _,name,mode,orientation,reverse,active,lookups,opposite,cert=fields
   assert name in scene_names and all(re.fullmatch(r'0|[1-9][0-9]*',x) for x in fields[2:])
   mode,orientation,reverse,active,lookups,opposite,cert=map(int,fields[2:])
   key=(name,mode,orientation,reverse)
   assert key not in observed and mode in range(4) and orientation in range(4) and reverse in (0,1) and active==int(REUSE)
   analyzed=mode in (1,2);different=name not in ('same-mode','dense')
   lookup_expect=(2 if REUSE else 4) if analyzed else 0 if mode==0 else (2 if reverse==int(name=='cheap-selective') else 1)
   assert (lookups,opposite,cert)==(lookup_expect,2 if analyzed and different else 0,int(analyzed and different and name!='cheap-selective'))
   observed[key]=(lookups,opposite,cert)
  elif fields[0]=='TWO_PATTERN_STATS_CONTROL':
   assert len(fields)==6 and fields[1] in controls_expected and fields[1] not in controls
   assert all(re.fullmatch(r'0|[1-9][0-9]*',x) for x in fields[2:])
   _,name,active,*nums=fields;assert int(active)==int(REUSE) and tuple(map(int,nums))==controls_expected[name]
   controls[name]=tuple(map(int,nums))
  elif fields[0]=='TWO_PATTERN_STATS_RELOAD':
   k=2 if REUSE else 4
   assert fields==['TWO_PATTERN_STATS_RELOAD',str(int(REUSE)),str(k),'4','0',str(k),str(k)]
   reloads.append(fields)
  else:raise AssertionError(('unknown new marker',line))
 if hook:
  assert set(observed)=={(n,m,o,r) for n in scene_names for m in range(4) for o in range(4) for r in (0,1)} and controls==controls_expected and len(reloads)==1
  assert sum(v[0] for k,v in observed.items() if k[1] in (1,2))==(288 if REUSE else 576)
  assert sum(v[0] for v in observed.values())==(396 if REUSE else 684) and sum(v[1] for v in observed.values())==224 and sum(v[2] for v in observed.values())==96
 else:assert not observed and not controls and not reloads
 assert len(u.strip().splitlines())==49+len(counters)+len(observed)+len(controls)+len(reloads)
 result={'umpc':umpc,'umpc_work':{':'.join(map(str,k)):v for k,v in seen.items()},'mode':klass,'cap':cap,'names':sorted(names),'a':ar,'b':br,'c':cr,'no_timing':True,'bypass':bypass,'hook':hook,'certificate_bodies':sum(counters.values()),'tiny_certificate_bodies':sum(v for k,v in counters.items() if k[0]=='cheap-selective'),'reuse_stats':REUSE,'costed_pair_lookups_full_budget':sum(v[0] for k,v in observed.items() if k[1] in (1,2)),'costed_pair_lookups_all':sum(v[0] for v in observed.values()),'costed_pair_opposite_degrees':sum(v[1] for v in observed.values()),'costed_pair_certificates':sum(v[2] for v in observed.values()),'two_pattern_stats_cases':{':'.join(map(str,k)):v for k,v in observed.items()},'two_pattern_stats_controls':controls,'two_pattern_stats_reload':reloads}
 (out/'result.json').write_text(json.dumps(result,sort_keys=True)+'\n')
 print('RESIDENT_ANALYZED_FOCUSED_EXACT',len(names),'names A22 B35 C13 independent canonical receipts, actual cap',cap)
def main():
 global REUSE
 p=argparse.ArgumentParser();p.add_argument('phase',choices=['source','abi','receipt']);p.add_argument('--bits',default='000');p.add_argument('--diag',type=int,choices=[0,1],default=0);p.add_argument('--san',type=int,choices=[0,1],default=0);p.add_argument('--compiler');p.add_argument('--max-stack',action='store_true');p.add_argument('--full',action='store_true');p.add_argument('--out',type=Path,default=Path('evidence'));p.add_argument('--umpc',type=int,choices=[0,1],required=True);p.add_argument('--bypass',type=int,choices=[0,1],required=True);p.add_argument('--hook',type=int,choices=[0,1],required=True);p.add_argument('--reuse',type=int,choices=[0,1],required=True);p.add_argument('--expected-sha256',required=True);a=p.parse_args()
 raw=EXPECTED.read_bytes();assert hashlib.sha256(raw).hexdigest()==a.expected_sha256
 assert re.fullmatch('[01]{3}',a.bits)
 REUSE=bool(a.reuse)
 assert not a.diag and not a.full and a.umpc==1 and a.bypass==1 and (not a.san or (a.reuse and not a.hook))
 if a.san:assert a.bits=='111' and a.max_stack and not a.full
 e=json.loads(raw)
 if a.phase=='source':source(e)
 elif a.phase=='abi':abi(a.bits,bool(a.diag),bool(a.san),a.compiler,a.out,a.max_stack,bool(a.umpc),bool(a.bypass),bool(a.hook))
 else:receipt(e,bool(a.diag),a.out,a.full,bool(a.san),bool(a.umpc),bool(a.bypass),bool(a.hook),a.bits,a.max_stack)
if __name__=='__main__':main()
