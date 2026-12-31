"""Static-only compile pair proof. Does not execute the product or helper."""
import argparse,hashlib,json,re,shlex,subprocess,os
from pathlib import Path

CORE='src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp src/query/execution.cpp src/query/explore.cpp src/query/parallel/parallel_scan.cpp src/query/parallel/query_workers.cpp src/storage/storage.cpp src/storage/wal_changes.cpp src/storage/wal_dictionary.cpp src/storage/scan.cpp src/storage/snapshot.cpp src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp'.split()
T='-DTRIPLEBIT_EXPERIMENTAL_REDUCTION_COUNT_CARRY=1'
OBJECTS=['CMakeFiles/triplebit_core.dir/src/retrieval/hybrid.cpp.o', 'CMakeFiles/triplebit_core.dir/src/retrieval/text.cpp.o', 'CMakeFiles/triplebit_core.dir/src/retrieval/vector.cpp.o', 'CMakeFiles/triplebit_core.dir/src/rdf/regex.cpp.o', 'CMakeFiles/triplebit_core.dir/src/rdf/digest.cpp.o', 'CMakeFiles/triplebit_core.dir/src/rdf/rdf_value.cpp.o', 'CMakeFiles/triplebit_core.dir/src/rdf/shacl.cpp.o', 'CMakeFiles/triplebit_core.dir/src/sparql/syntax.cpp.o', 'CMakeFiles/triplebit_core.dir/src/sparql/sparql_update.cpp.o', 'CMakeFiles/triplebit_core.dir/src/query/algebra.cpp.o', 'CMakeFiles/triplebit_core.dir/src/query/execution.cpp.o', 'CMakeFiles/triplebit_core.dir/src/query/explore.cpp.o', 'CMakeFiles/triplebit_core.dir/src/query/parallel/parallel_scan.cpp.o', 'CMakeFiles/triplebit_core.dir/src/query/parallel/query_workers.cpp.o', 'CMakeFiles/triplebit_core.dir/src/storage/storage.cpp.o', 'CMakeFiles/triplebit_core.dir/src/storage/wal_changes.cpp.o', 'CMakeFiles/triplebit_core.dir/src/storage/wal_dictionary.cpp.o', 'CMakeFiles/triplebit_core.dir/src/storage/scan.cpp.o', 'CMakeFiles/triplebit_core.dir/src/storage/snapshot.cpp.o', 'CMakeFiles/triplebit_core.dir/src/storage/dataset_backup.cpp.o', 'CMakeFiles/triplebit_core.dir/src/storage/dataset_vacuum.cpp.o', 'CMakeFiles/triplebit.dir/src/cli/main.cpp.o', 'CMakeFiles/triplebit_bench.dir/tests/benchmark.cpp.o', 'CMakeFiles/triplebit_parallel_bench.dir/tests/parallel_matrix.cpp.o', 'CMakeFiles/triplebit_vector_bench.dir/tests/benchmark_vectors.cpp.o', 'CMakeFiles/triplebit_retrieval_bench.dir/tests/benchmark_retrieval.cpp.o', 'CMakeFiles/triplebit_eager_count_bench.dir/tests/benchmark_eager_metadata_counts.cpp.o']
BASE='0dc6c0e1ae2f73d00473eba3fd64861cf906ab6f'
TREE='f69f2865f27e37d377c2af216001d95db63d321b'
BRANCH='validation/rcc-operator-isolation-matched-compile-20261231'
DONOR="f8db4a8b5ca287b6b0b38ec31d90f88a123ff47e"
PINS={'src/query/execution.cpp': '379f15fd0798bf397d24d8a27e1c82fe8cffed54', 'src/query/reduction_count_carry_test.hpp': '0ee36e6970e531ade976503bccf8c9beebd21942', 'tests/reduction_count_carry.cpp': '3cea09889f01e7fb3f89d6e6aef57abc7369de31', 'tests/rcc_isolation_source_verify.py': 'f8d764137081e87b0102cc82e5bdfed76b81bfd7', 'CMakeLists.txt': 'f75e28e10326f3fb4bad5f72915c80defadedb1e', 'src/storage/scan.cpp': '57f1d8f80a81c98c6dbd8db47a265d57da942c16', 'include/triplebit.hpp': 'e4b41cc442c6c1fcf1a9fe2d36f087c22d4bf212', 'src/storage/graph.hpp': '39da06bdff6c13ba880b81d18180640d67d9c736', 'src/storage/storage.cpp': '6d414290cb474d84ce6c06ff569458dc419b3788', 'tests/upc_resident_timing.cpp': 'a6c86eed1833a4033ccfa09455ba777421008109', 'tests/upc_resident_plan.json': '69a9f43ac2793e22ddefb1ad1ff021c145c86f78', 'tests/upc_resident_receipts.py': '2812c57b41059beceb96fb0f07611381d28499bd', 'tests/rcc_isolation_legacy_classifier.py': '5f285c94f1a3644d733f646396480b5522a2f824'}
PATHS=['.github/workflows/rcc-operator-isolation-matched-compile.yml', 'include/triplebit.hpp', 'src/storage/graph.hpp', 'src/storage/storage.cpp', 'tests/rcc_isolation_compile_verify.py', 'tests/rcc_isolation_legacy_classifier.py', 'tests/upc_resident_plan.json', 'tests/upc_resident_receipts.py', 'tests/upc_resident_timing.cpp']
MAIN='c488ccf8c06819e51d739878225f368909c0ad56'
MAIN_TREE='109d22dd74be764bb604a05f738b98ec49ecacb1'
OLD_PINS={'src/query/execution.cpp':'d76b593df4deebecb5caa67c85e2342be7d588b1','CMakeLists.txt':'34ee19e6802b36a2e9751f0716960ce46bd51ab9'}
PLAN_SHA='8e2183df6aca0412b873dfd233814adea8065974375076db2acbdc9ac0495292'
HELPER_SHA='5cc7904578b01169aaebda9217584498545a379334dafa620c0924dcab9b03bb'
RECEIVER_SHA='8f5c6ca1436e19515ecafc0c2f24876cd60a26f22c57c049901ff96b16ddc713'
def blob(raw):return hashlib.sha1(('blob '+str(len(raw))+'\0').encode()+raw).hexdigest()
def git(*args):return subprocess.check_output(['git',*args])
def source(out):
    head=git('rev-parse','HEAD').decode().strip()
    assert head==os.environ['GITHUB_SHA'] and os.environ['GITHUB_RUN_ATTEMPT']=='1' and os.environ['GITHUB_REF']=='refs/heads/'+BRANCH and os.environ['GITHUB_JOB']=='compiler-only' and re.fullmatch(r'[1-9][0-9]*',os.environ['GITHUB_RUN_ID'])
    assert git('show','-s','--format=%P','HEAD').decode().strip()==BASE and git('rev-parse','HEAD^^{tree}').decode().strip()==TREE
    assert git('rev-parse','HEAD^^').decode().strip()=='6d50b95eb66f86421282102e3347d968f5e7e4d2' and git('rev-parse','HEAD^^^').decode().strip()==MAIN and git('rev-parse',MAIN+'^{tree}').decode().strip()==MAIN_TREE
    for path,pin in OLD_PINS.items():assert blob(git('show',MAIN+':'+path))==pin
    assert not git('status','--porcelain') and sorted(git('diff','--name-only','--no-renames','HEAD^','HEAD').decode().splitlines())==PATHS
    assert git('diff','--name-status','--no-renames','HEAD^','HEAD').decode().splitlines()==['A\t.github/workflows/rcc-operator-isolation-matched-compile.yml', 'M\tinclude/triplebit.hpp', 'M\tsrc/storage/graph.hpp', 'M\tsrc/storage/storage.cpp', 'A\ttests/rcc_isolation_compile_verify.py', 'A\ttests/rcc_isolation_legacy_classifier.py', 'A\ttests/upc_resident_plan.json', 'A\ttests/upc_resident_receipts.py', 'A\ttests/upc_resident_timing.cpp']
    subprocess.run(['git','diff','--check','HEAD^','HEAD'],check=True)
    for path,pin in {'include/triplebit.hpp': '9356be6b7a1e97e1f7d1a83572253cb3c1820241', 'src/storage/graph.hpp': '597cec6b4f2e830e7920150bee26806b444e2dd9', 'src/storage/storage.cpp': '53b7a5ec5a3d52245b5b4560a3bad394d9118c8d'}.items():assert blob(git('show','HEAD^:'+path))==pin
    for path,pin in PINS.items():assert blob(Path(path).read_bytes())==pin,path
    for path in ('CMakeLists.txt','src/storage/scan.cpp'):assert Path(path).read_bytes()==git('show','HEAD^:'+path)
    # Inherit every parent workflow byte-for-byte; do not modify release CI.
    workflows=git('ls-tree','-r','--name-only','HEAD^','.github/workflows').decode().splitlines()
    assert len(workflows)==8
    for path in workflows:
        assert Path(path).read_bytes()==git('show','HEAD^:'+path)
    assert blob(Path('.github/workflows/ci.yml').read_bytes())=='400d60f38585b653ba43669643e69bf5716bd361'
    for path in ('src/query/execution.cpp','src/query/reduction_count_carry_test.hpp','tests/reduction_count_carry.cpp','tests/rcc_isolation_source_verify.py'):
        assert Path(path).read_bytes()==git('show','HEAD^:'+path)
    core=Path('src/query/execution.cpp').read_bytes()
    assert b'TRIPLEBIT_EXPERIMENTAL_ENDPOINT_INCIDENCE' not in core and b'TRIPLEBIT_EXPERIMENTAL_NATURAL_MERGE_DEAD_PAIR' not in core
    helper=Path('tests/upc_resident_timing.cpp').read_bytes()
    gate=helper[helper.index(b'bool barrier() noexcept'):helper.index(b'std::string vertex(')]
    assert hashlib.sha256(gate).hexdigest()=='a92b4e70df790437edffa4e5c7296ddd6b711713916e3ac97a98a16a13872fd0'
    assert b'int main(int argc,char** argv){\n if(!barrier())return 125;' in helper and b'std::_Exit(0)' in helper
    for path,expected in (('tests/upc_resident_timing.cpp',HELPER_SHA),('tests/upc_resident_plan.json',PLAN_SHA),('tests/upc_resident_receipts.py',RECEIVER_SHA)):
        assert sha(Path(path))==expected
    import upc_resident_receipts as r
    assert json.loads(Path('tests/upc_resident_plan.json').read_text())==json.loads(json.dumps(r.model()))
    import rcc_isolation_legacy_classifier as legacy
    pure=legacy.selftest()
    assert pure['cases']==24 and pure['inline_gate']=='HOLD' and pure['native_execution'] is False
    evidence={'legacy_classifier_pure':pure,'legacy_classifier_sha256':sha(Path('tests/rcc_isolation_legacy_classifier.py')),'head':head,'ci':{'head_sha':head,'run_id':os.environ['GITHUB_RUN_ID'],'run_attempt':os.environ['GITHUB_RUN_ATTEMPT'],'job':os.environ['GITHUB_JOB']},'parent':BASE,'parent_tree':TREE,'tree':git('rev-parse','HEAD^{tree}').decode().strip(),'donor':DONOR,'exact_product_and_donor_pins':PINS,'changed_paths':{k:sha(Path(k)) for k in PATHS},'plan_sha256':PLAN_SHA,'runtime_executed':False,'eeie_product_present':False,'persisted_reload_timing':False,'current_main_nohook_off_source_inverse_author_checked':True,'old_baseline_source':MAIN,'old_baseline_tree':MAIN_TREE,'old_baseline_pins':OLD_PINS,'old_off_archive_identity_claim':False,'prior_upc_measured_hold':52902748870,'prior_rcc_measured_hold':52915383673,'prior_isolation_focused_run':52919437474,'prior_isolation_stock_run':52919437280,'compatibility_wire_label':'UPC unchanged helper; actual RCC product toggle only'}
    (out/'source.json').write_text(json.dumps(evidence,sort_keys=True,separators=(',',':'))+'\n')
def actual_kind(a,compiler):
    if not a:return None
    basename=Path(a[0]).name
    if a[0]==compiler or re.fullmatch(r'(?:[\w.-]+-)?(?:g\+\+|c\+\+|gcc|cc|clang\+\+|clang)(?:-\d+)?',basename):
        return 'driver'
    if re.fullmatch(r'(?:[\w.-]+-)?ar(?:-\d+)?',basename):return 'ar'
    if re.fullmatch(r'(?:[\w.-]+-)?ranlib(?:-\d+)?',basename):return 'ranlib'
    return None

def parse_build_log(log,compiler,build,src,targets,selected):
    # Closed grammar from the earlier actual Makefile logs. A line must be one
    # exact direct build recipe, an explicit orchestration production, or a
    # recognized progress/diagnostic production. No generic shell/wrapper or
    # "starts with comment" escape.
    assert Path(build).is_absolute() and Path(build).name=='build' and Path(src).is_absolute() and Path(src).name=='source' and Path(build).parent==Path(src).parent
    root=src
    cmake='/usr/local/bin/cmake'
    make='/usr/bin/gmake'
    allowed_targets=set(targets)|{'triplebit_core'}
    objects=set(selected)
    actual={'driver':[],'ar':[],'ranlib':[]}
    categories={}
    def marked(kind):
        categories[kind]=categories.get(kind,0)+1
    invocation=[cmake,'-E','env','VERBOSE=1',make,'-f','Makefile','-j2','triplebit_core']
    orchestration={tuple([make,'-f','CMakeFiles/Makefile2','all']),tuple([cmake,'-S'+root,'-B'+build,'--check-build-system','CMakeFiles/Makefile.cmake','0']),tuple([cmake,'-P','CMakeFiles/triplebit_core.dir/cmake_clean_target.cmake'])}
    for target in allowed_targets:
        stem='CMakeFiles/'+target+'.dir'
        orchestration.add(tuple([make,'-f','CMakeFiles/Makefile2',target]))
        orchestration.add(tuple([make,'-f','CMakeFiles/Makefile2',stem+'/all']))
        for suffix in ('depend','build'):
            orchestration.add(tuple([make,'-f',stem+'/build.make',stem+'/'+suffix]))
        orchestration.add(tuple(['cd',build,'&&',cmake,'-E','cmake_depends','Unix Makefiles',root,root,build,build,build+'/'+stem+'/DependInfo.cmake','--color=']))
        orchestration.add(tuple([cmake,'-E','cmake_link_script',stem+'/link.txt','--verbose=1']))
    warnings={
        'tests/post_publish_fsync_fault.cpp':('ignoring return value of ‘ssize_t write(int, const void*, size_t)’ declared with attribute ‘warn_unused_result’ [-Wunused-result]','(void)::write(STDERR_FILENO, diagnostic, sizeof(diagnostic) - 1);'),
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
        m=re.fullmatch(r"gmake\[[23]\]: Nothing to be done for 'CMakeFiles/([a-z0-9_]+)\.dir/build'\.",line)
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
        m=re.fullmatch(r'\[\s*(0|[1-9][0-9]{0,2})%\] (Building CXX object|Linking CXX static library|Linking CXX shared library|Linking CXX executable|Built target) (\S+)',line)
        if m:
            percent,kind,item=m.groups();assert int(percent)<=100
            if kind=='Building CXX object':assert item in objects
            elif kind=='Linking CXX static library':assert item=='libtriplebit_core.a'
            elif kind=='Linking CXX shared library':assert item=='libtriplebit_post_publish_fsync_fault.so'
            elif kind=='Linking CXX executable':assert item in targets
            else:assert item in allowed_targets
            marked('progress');continue
        m=re.fullmatch(r'(?:In file included from | +from )'+re.escape(root)+r'/([a-zA-Z0-9_./-]+):[1-9][0-9]*(?:[:,])',line)
        if m:
            assert m.group(1) in source_paths;marked('diagnostic-include');continue
        if line==root+'/tests/post_publish_fsync_fault.cpp: In function ‘int fsync(int)’:':
            assert 'tests/post_publish_fsync_fault.cpp' in source_paths;marked('diagnostic-function');continue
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
        if tokens==[cmake,'-E','cmake_progress_start',build+'/CMakeFiles',build+'//CMakeFiles/progress.marks']:
            marked('orchestration-progress');continue
        if len(tokens)==5 and tokens[:4]==[cmake,'-E','cmake_progress_start',build+'/CMakeFiles']:
            assert re.fullmatch(r'0|[1-9][0-9]{0,2}',tokens[4]) and int(tokens[4])<=100
            marked('orchestration-progress');continue
        kind=actual_kind(tokens,compiler)
        assert kind is not None and tokens[0].startswith('/'),('unrecognized build log line',line)
        actual[kind].append(tokens);marked(kind)
    assert pending is None and categories.get('directory')==categories.get('invocation')==1
    assert sum(categories.values())==len(log)
    return actual,categories




def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def call(*cmd):return subprocess.check_output(list(map(str,cmd)),text=True)
def verify_object_inventory(records):
    expected={str(Path('CMakeFiles/triplebit_core.dir')/(f+'.o')) for f in CORE}|{'upc_helper.o'}
    assert len(expected)==22
    paths=[x['path'] for x in records]
    assert len(paths)==len(set(paths))==len(expected) and set(paths)==expected,'exact full build core21 plus sole helper object inventory'
    assert all(type(x) is dict and set(x)=={'path','regular','symlink'} and x['regular'] is True and x['symlink'] is False for x in records),'all exact objects are regular non-symlinks'

def mode(a):
    src,build,out=a.src,a.build,a.out
    pins={**PINS,**OLD_PINS} if a.mode=='old' else PINS
    for path,pin in pins.items():assert blob((src/path).read_bytes())==pin,path
    source_evidence=json.loads((out.parent/'source.json').read_text())
    assert source_evidence['parent']==BASE and source_evidence['donor']==DONOR and source_evidence['eeie_product_present'] is False
    assert a.compiler=='/usr/bin/x86_64-linux-gnu-g++-13' and a.ar=='/usr/bin/x86_64-linux-gnu-ar' and a.ranlib=='/usr/bin/x86_64-linux-gnu-ranlib'
    assert (out/'build-pipestatus.txt').read_text()=='0\n0\n'
    cc=json.loads((out/'compile_commands.json').read_text());inv={}
    expected_flags=[T] if a.mode=='on' else []
    assert len(cc)==len(OBJECTS)==27
    for row,obj in zip(cc,OBJECTS):
        assert set(row)=={'directory','file','output','command'} and row['directory']==str(build) and row['output']==obj
        target,f=obj.removeprefix('CMakeFiles/').split('.dir/',1);f=f[:-2]
        assert row['file']==str(src/f)
        includes=[str(src/'include'),str(src/'src')] if target=='triplebit_core' else [str(src/'include')]
        want=[a.compiler]+['-I'+x for x in includes]+expected_flags+['-O3','-DNDEBUG','-std=c++20','-o',obj,'-c',str(src/f)]
        assert shlex.split(row['command'])==want,('exact configured',obj)
        if target=='triplebit_core':inv[f]=want
    assert list(inv)==CORE and len(inv)==21
    rawlog=(out/'build.log').read_text().splitlines()
    actual_log,grammar=parse_build_log(rawlog,a.compiler,str(build),str(src),[],{'CMakeFiles/triplebit_core.dir/'+f+'.o' for f in CORE})
    assert len(actual_log['driver'])==21 and len(actual_log['ar'])==len(actual_log['ranlib'])==1
    actual={}
    for x in actual_log['driver']:
        argv=x.copy();assert argv[0]==a.compiler and argv.count('-c')==argv.count('-o')==1
        f=str(Path(argv[argv.index('-c')+1]).relative_to(src))
        outname='CMakeFiles/triplebit_core.dir/'+f+'.o'
        assert f in inv and argv.count('-MD')==argv.count('-MT')==argv.count('-MF')==1
        k=argv.index('-MD')
        assert k+5==argv.index('-o') and argv[k:k+5]==['-MD','-MT',outname,'-MF',outname+'.d']
        argv=argv[:k]+argv[k+5:]
        assert f not in actual and argv==inv[f]
        actual[f]=argv
    assert actual==inv
    inventory=[{'path':q.relative_to(build).as_posix(),'regular':q.is_file(),'symlink':q.is_symlink()} for q in sorted(build.rglob('*.o'))]
    (out/'object-inventory.json').write_text(json.dumps(inventory,sort_keys=True)+'\n')
    verify_object_inventory(inventory)
    archive=build/'libtriplebit_core.a';members=call(a.ar,'t',archive).splitlines()
    assert members==[Path(f).name+'.o' for f in CORE] and len(set(members))==21
    objects={};core_dependencies={}
    (out/'deps').mkdir()
    for f,member in zip(CORE,members):
        path=build/'CMakeFiles/triplebit_core.dir'/(f+'.o');raw=path.read_bytes()
        assert raw==subprocess.check_output([a.ar,'p',str(archive),member])
        objects[f]={'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw),'member':member}
        dep=path.with_suffix(path.suffix+'.d');dep_bytes=dep.read_bytes()
        saved=out/'deps'/(f+'.o.d');saved.parent.mkdir(parents=True,exist_ok=True);saved.write_bytes(dep_bytes)
        flat=dep_bytes.decode('utf-8','strict').replace('\\\n',' ').splitlines()[0]
        target,inputs=flat.split(':',1)
        assert shlex.split(target)==['CMakeFiles/triplebit_core.dir/'+f+'.o']
        local=[]
        for x in shlex.split(inputs):
            q=Path(x)
            if q.is_relative_to(src):local.append(str(q.relative_to(src)))
        assert f in local and len(local)==len(set(local))
        core_dependencies[f]={'repo_inputs':sorted(local),'raw_sha256':hashlib.sha256(dep_bytes).hexdigest()}
    links=[shlex.split(line) for line in (out/'link.txt').read_text().splitlines()]
    assert len(links)==2 and Path(links[0][0]).resolve()==Path(a.ar).resolve() and Path(links[1][0]).resolve()==Path(a.ranlib).resolve()
    assert links[0][2]=='libtriplebit_core.a' and links[0][3:]==['CMakeFiles/triplebit_core.dir/'+f+'.o' for f in CORE]
    assert links[1][1:]==['libtriplebit_core.a']
    assert links==[[a.ar,'qc','libtriplebit_core.a']+['CMakeFiles/triplebit_core.dir/'+f+'.o' for f in CORE],[a.ranlib,'libtriplebit_core.a']]
    assert actual_log['ar']==[links[0]] and actual_log['ranlib']==[links[1]]
    helper=build/'upc_helper.o';binary=build/'upc_timing'
    helper_compile=json.loads((out/'helper-compile.json').read_text())
    helper_link=json.loads((out/'helper-link.json').read_text())
    assert (out/'helper-build-pipestatus.txt').read_text()=='0\n0\n'
    actual_helper=[shlex.split(line) for line in (out/'helper-build.log').read_text().splitlines()]
    assert actual_helper==[helper_compile,helper_link],'actual helper compile/link commands'
    common=[a.compiler,'-std=c++20','-O3','-DNDEBUG','-pthread','-I'+str(src/'include')]
    assert helper_compile==common+['-MMD','-MP','-MF',str(build/'upc_helper.d'),'-c',str(src/'tests/upc_resident_timing.cpp'),'-o',str(helper)]
    assert helper_link==[a.compiler,'-pthread',str(helper),str(archive),'-lcrypto','-lpcre2-8','-o',str(binary)]
    # -MMD -MP creates one primary dependency record, then phony targets.
    deps=(build/'upc_helper.d').read_text().replace('\\\n',' ').splitlines()[0]
    target,inputs=deps.split(':',1)
    assert shlex.split(target)==[str(helper)]
    assert set(shlex.split(inputs))=={str(src/'tests/upc_resident_timing.cpp'),str(src/'include/triplebit.hpp')}
    nm=call(a.nm,'-uC',helper);(out/'helper.nm.txt').write_text(nm)
    raw_nm=call(a.nm,'-u',helper);(out/'helper.nm.raw.txt').write_text(raw_nm)
    symbols=[line.split()[-1] for line in raw_nm.splitlines() if line.split()]
    direct={'read','write','_Exit'}
    assert direct<=set(symbols)
    allowed_direct={'_Exit','_GLOBAL_OFFSET_TABLE_','_Unwind_Resume','__cxa_allocate_exception','__cxa_begin_catch','__cxa_end_catch','__cxa_free_exception','__cxa_rethrow','__cxa_throw','__cxa_atexit','__errno_location','__gxx_personality_v0','__libc_single_threaded','__stack_chk_fail','memcmp','memcpy','memmove','memset','read','strlen','write','strcmp','abort'}
    assert {x for x in symbols if not x.startswith('_Z')}<=allowed_direct,symbols
    banned=re.compile(r'^(?:open(?:64|at|at64)?|creat(?:64)?|close|fopen(?:64)?|fdopen|freopen|fclose|dup(?:2|3)?|pipe(?:2)?|socket(?:pair)?|connect|accept(?:4)?|bind|listen|fork|vfork|exec\w*|spawn\w*|system|popen|mkstemp\w*|mkdtemp|tmpfile\w*|mkdir\w*|unlink\w*|rename\w*|stat\w*|lstat\w*|fstat\w*|readlink\w*|getpid|mmap\w*|munmap|dlopen|fcntl\w*|ioctl|opendir|closedir|chmod\w*|chown\w*|truncate\w*|ftruncate\w*|pread\w*|pwrite\w*|lseek\w*|fsync|fdatasync)(?:@.*)?$')
    assert not any(banned.fullmatch(x) for x in symbols),symbols
    assert not re.search(r'std::filesystem|std::thread|std::async|basic_(?:i|o)?fstream|triplebit::Store::(?:open|save|build_snapshot|edit_snapshot|update_snapshot|checkpoint|begin|backup|restore)',nm)
    for symbol in ('triplebit::Store::build(','triplebit::Store::build_analyzed(','triplebit::Store::select_parallel(','triplebit::Store::explain(','triplebit::Store::profile('):
        assert symbol in nm,symbol
    # Linked core includes disk-capable code; this is only a direct helper-object
    # symbol proof. Runtime still requires the independently enforced original guard.
    dyn=call(a.readelf,'-d',binary);header=call(a.readelf,'-h',binary);prog=call(a.readelf,'-lW',binary)
    (out/'elf-dynamic.txt').write_text(dyn);(out/'elf-header.txt').write_text(header);(out/'elf-program.txt').write_text(prog)
    needed=re.findall(r'\(NEEDED\).*?\[(.*?)\]',dyn)
    allowed_libs={'libcrypto.so.3','libpcre2-8.so.0','libstdc++.so.6','libgcc_s.so.1','libc.so.6','libm.so.6','libpthread.so.0'}
    assert {'libcrypto.so.3','libpcre2-8.so.0','libstdc++.so.6','libc.so.6'}<=set(needed)<=allowed_libs and len(set(needed))==len(needed)
    assert re.search(r'Class:\s+ELF64',header) and re.search(r'Data:\s+2\x27s complement, little endian',header) and re.search(r'Type:\s+DYN',header) and 'Advanced Micro Devices X86-64' in header and '/lib64/ld-linux-x86-64.so.2' in prog
    assert not re.search(r'\((?:RPATH|RUNPATH)\)',dyn)
    stack=[x.split() for x in prog.splitlines() if x.strip().startswith('GNU_STACK ')]
    assert len(stack)==1 and stack[0][-2]=='RW',stack
    proof=dict(source=source_evidence,configured_count=27,complete_core_log_categories=grammar,objects=objects,archive_sha256=sha(archive),members=members,core_invocations=inv,actual_core_invocations=actual,core_dependencies=core_dependencies,archive_links=links,
               helper_sha256=sha(helper),helper_bytes=helper.stat().st_size,helper_compile=helper_compile,helper_link=helper_link,
               helper_dependencies=sorted(shlex.split(inputs)),helper_undefined=symbols,helper_nm_sha256=sha(out/'helper.nm.txt'),
               binary_sha256=sha(binary),binary_bytes=binary.stat().st_size,needed=needed)
    (out/'proof.json').write_text(json.dumps(proof,sort_keys=True)+'\n')
    print('RCC_COMPILE_ONLY_STATIC_EXACT',a.mode,proof['archive_sha256'],proof['helper_sha256'],proof['binary_sha256'])

def compare(root):
    old,off,on=[json.loads((root/m/'proof.json').read_text()) for m in ('old','off','on')]
    assert old==off,'old/candidate OFF exact static proof identity'
    for name in ('libtriplebit_core.a','upc_helper.o','upc_timing'):
        assert (root/'old'/name).read_bytes()==(root/'off'/name).read_bytes(),name

    changed={f for f in CORE if off['objects'][f]!=on['objects'][f]}
    assert changed=={'src/query/execution.cpp'},changed
    for f in CORE:
        assert off['core_dependencies'][f]==on['core_dependencies'][f]
        for key in ('core_invocations','actual_core_invocations'):
            assert off[key][f]==[x for x in on[key][f] if x!=T]
    for key in ('source','members','archive_links','helper_sha256','helper_bytes','helper_compile','helper_link','helper_dependencies','helper_undefined','helper_nm_sha256','needed'):
        assert off[key]==on[key],key
    assert off['archive_sha256']!=on['archive_sha256'] and off['binary_sha256']!=on['binary_sha256']
    for label,proof in (('old',old),('off',off),('on',on)):
        d=root/label
        assert sha(d/'libtriplebit_core.a')==proof['archive_sha256'] and (d/'libtriplebit_core.a').stat().st_size<=8*1024**2
        assert sha(d/'upc_helper.o')==proof['helper_sha256'] and (d/'upc_helper.o').stat().st_size<=1024**2
        assert sha(d/'upc_timing')==proof['binary_sha256'] and (d/'upc_timing').stat().st_size<=4*1024**2
    assert sum(p.stat().st_size for p in root.rglob('*') if p.is_file())<=28*1024**2,'bounded compile artifact transport'
    (root/'pair-proof.json').write_text(json.dumps({'source':off['source'],'rcc_only_feature_delta':True,'eeie_product_present':False,'old_off_binary_equivalence_claim':True,'old_off_archive_and_helper_identity':True,'changed_core':sorted(changed),'identical_helper_object':True,'native_execution':False,'persisted_reload_timing':False},sort_keys=True)+'\n')
    print('RCC_COMPILE_TRIPLE_EXACT old and OFF byte identical; ON execution.cpp only; helper equal; no native')
def main():
    p=argparse.ArgumentParser();p.add_argument('phase',choices=['source','mode','compare'])
    p.add_argument('--src',type=Path);p.add_argument('--build',type=Path);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--mode',choices=['old','off','on'])
    for n in ('compiler','ar','ranlib','nm','readelf'):p.add_argument('--'+n)
    a=p.parse_args()
    if a.phase=='source':source(a.out)
    elif a.phase=='compare':compare(a.out)
    else:mode(a)
if __name__=='__main__':main()
