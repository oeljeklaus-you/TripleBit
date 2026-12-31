"""Static-only compile pair proof. Does not execute the product or helper."""
import argparse,hashlib,json,re,shlex,subprocess,os
from pathlib import Path

CORE='src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp src/query/execution.cpp src/query/explore.cpp src/query/parallel/parallel_scan.cpp src/query/parallel/query_workers.cpp src/storage/storage.cpp src/storage/wal_changes.cpp src/storage/wal_dictionary.cpp src/storage/scan.cpp src/storage/snapshot.cpp src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp'.split()
T='-DTRIPLEBIT_EXPERIMENTAL_BOUND_REPEAT_ESTIMATE=1'
OBJECTS=['CMakeFiles/triplebit_core.dir/src/retrieval/hybrid.cpp.o', 'CMakeFiles/triplebit_core.dir/src/retrieval/text.cpp.o', 'CMakeFiles/triplebit_core.dir/src/retrieval/vector.cpp.o', 'CMakeFiles/triplebit_core.dir/src/rdf/regex.cpp.o', 'CMakeFiles/triplebit_core.dir/src/rdf/digest.cpp.o', 'CMakeFiles/triplebit_core.dir/src/rdf/rdf_value.cpp.o', 'CMakeFiles/triplebit_core.dir/src/rdf/shacl.cpp.o', 'CMakeFiles/triplebit_core.dir/src/sparql/syntax.cpp.o', 'CMakeFiles/triplebit_core.dir/src/sparql/sparql_update.cpp.o', 'CMakeFiles/triplebit_core.dir/src/query/algebra.cpp.o', 'CMakeFiles/triplebit_core.dir/src/query/execution.cpp.o', 'CMakeFiles/triplebit_core.dir/src/query/explore.cpp.o', 'CMakeFiles/triplebit_core.dir/src/query/parallel/parallel_scan.cpp.o', 'CMakeFiles/triplebit_core.dir/src/query/parallel/query_workers.cpp.o', 'CMakeFiles/triplebit_core.dir/src/storage/storage.cpp.o', 'CMakeFiles/triplebit_core.dir/src/storage/wal_changes.cpp.o', 'CMakeFiles/triplebit_core.dir/src/storage/wal_dictionary.cpp.o', 'CMakeFiles/triplebit_core.dir/src/storage/scan.cpp.o', 'CMakeFiles/triplebit_core.dir/src/storage/snapshot.cpp.o', 'CMakeFiles/triplebit_core.dir/src/storage/dataset_backup.cpp.o', 'CMakeFiles/triplebit_core.dir/src/storage/dataset_vacuum.cpp.o', 'CMakeFiles/triplebit.dir/src/cli/main.cpp.o', 'CMakeFiles/triplebit_bench.dir/tests/benchmark.cpp.o', 'CMakeFiles/triplebit_parallel_bench.dir/tests/parallel_matrix.cpp.o', 'CMakeFiles/triplebit_vector_bench.dir/tests/benchmark_vectors.cpp.o', 'CMakeFiles/triplebit_retrieval_bench.dir/tests/benchmark_retrieval.cpp.o', 'CMakeFiles/triplebit_eager_count_bench.dir/tests/benchmark_eager_metadata_counts.cpp.o']
BASE="3c9eeea2bee78281d3c6889c9b72a94fcc88d07f"
TREE="3ef2a71c90d5e17ad71f2a68649811e153edbcdb"
BRANCH="validation/bre-matched-compile-20261231"
PINS={".github/workflows/bound-repeat-estimate-focused.yml":"30ee60c40bf04e22d465af0728b1bd9b4efbeb62","CMakeLists.txt":"307497763e3e214f3d5ce16a412b006e6a5ee375","src/query/bound_repeat_estimate_test.hpp":"588ffe4894a7b6355b14b84ebacf8ad0e682aa75","src/query/execution.cpp":"f420f28fad9763716f0478dcc520de34182dc87b","tests/bound_repeat_estimate.cpp":"41f4d87d6ce6b184d9f7862ec9320ca0c8ea9f41","tests/bre_focused_verify.py":"4a9d246a6062d1aa411ccc73d826b98b0f12f446"}
PATHS=[".github/workflows/bre-matched-compile.yml","tests/bre_legacy_classifier.py","tests/bre_matched_compile_verify.py"]
MAIN="c488ccf8c06819e51d739878225f368909c0ad56"
MAIN_TREE="109d22dd74be764bb604a05f738b98ec49ecacb1"
OLD_PINS={"src/query/execution.cpp":"d76b593df4deebecb5caa67c85e2342be7d588b1","CMakeLists.txt":"34ee19e6802b36a2e9751f0716960ce46bd51ab9"}
def blob(raw):return hashlib.sha1(('blob '+str(len(raw))+'\0').encode()+raw).hexdigest()
def git(*args):return subprocess.check_output(['git',*args])
def source(out):
    head=git('rev-parse','HEAD').decode().strip()
    assert head==os.environ['GITHUB_SHA'] and os.environ['GITHUB_RUN_ATTEMPT']=='1' and os.environ['GITHUB_REF']=='refs/heads/'+BRANCH and os.environ['GITHUB_JOB']=='compiler-only' and re.fullmatch(r'[1-9][0-9]*',os.environ['GITHUB_RUN_ID'])
    assert git('show','-s','--format=%P','HEAD').decode().strip()==BASE and git('rev-parse','HEAD^^{tree}').decode().strip()==TREE
    assert git('rev-parse','HEAD^^').decode().strip()==MAIN and git('rev-parse',MAIN+'^{tree}').decode().strip()==MAIN_TREE
    for path,pin in OLD_PINS.items():assert blob(git('show',MAIN+':'+path))==pin
    assert not git('status','--porcelain') and sorted(git('diff','--name-only','--no-renames','HEAD^','HEAD').decode().splitlines())==PATHS
    assert git('diff','--name-status','--no-renames','HEAD^','HEAD').decode().splitlines()==['A\t'+p for p in PATHS]
    subprocess.run(['git','diff','--check','HEAD^','HEAD'],check=True)
    for path,pin in PINS.items():assert blob(Path(path).read_bytes())==pin,path
    for path in PINS:
        if path not in PATHS:assert Path(path).read_bytes()==git('show','HEAD^:'+path)
    workflows=git('ls-tree','-r','--name-only','HEAD^','.github/workflows').decode().splitlines()
    assert len(workflows)==7
    for path in workflows:assert Path(path).read_bytes()==git('show','HEAD^:'+path)
    assert blob(Path('.github/workflows/ci.yml').read_bytes())=='400d60f38585b653ba43669643e69bf5716bd361'
    core=Path('src/query/execution.cpp').read_bytes()
    assert b'TRIPLEBIT_EXPERIMENTAL_BOUND_REPEAT_ESTIMATE' in core and b'TRIPLEBIT_TEST_BOUND_REPEAT_ESTIMATE' in core
    import bre_legacy_classifier as legacy
    pure=legacy.selftest()
    assert pure['cases']==24 and pure['inline_gate']=='HOLD' and pure['native_execution'] is False
    evidence={'head':head,'ci':{'head_sha':head,'run_id':os.environ['GITHUB_RUN_ID'],'run_attempt':os.environ['GITHUB_RUN_ATTEMPT'],'job':os.environ['GITHUB_JOB']},'parent':BASE,'parent_tree':TREE,'tree':git('rev-parse','HEAD^{tree}').decode().strip(),'old_baseline_source':MAIN,'old_baseline_tree':MAIN_TREE,'exact_pins':PINS,'old_baseline_pins':OLD_PINS,'changed_paths':{k:sha(Path(k)) for k in PATHS},'focused_run':52938930301,'prior_failed_focused_run':52937800012,'classifier_pure':pure,'runtime_executed':False,'performance_qualified':False}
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
    expected={str(Path('CMakeFiles/triplebit_core.dir')/(f+'.o')) for f in CORE}
    assert len(expected)==21
    paths=[x['path'] for x in records]
    assert len(paths)==len(set(paths))==len(expected) and set(paths)==expected,'exact full build core21 and no helper inventory'
    assert all(type(x) is dict and set(x)=={'path','regular','symlink'} and x['regular'] is True and x['symlink'] is False for x in records),'all exact objects are regular non-symlinks'

def mode(a):
    src,build,out=a.src,a.build,a.out
    pins=OLD_PINS if a.mode=='old' else PINS
    for path,pin in pins.items():assert blob((src/path).read_bytes())==pin,path
    source_evidence=json.loads((out.parent/'source.json').read_text())
    assert source_evidence['parent']==BASE and source_evidence['runtime_executed'] is False and source_evidence['performance_qualified'] is False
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
    proof=dict(source=source_evidence,configured_count=27,complete_core_log_categories=grammar,objects=objects,archive_sha256=sha(archive),members=members,core_invocations=inv,actual_core_invocations=actual,core_dependencies=core_dependencies,archive_links=links)
    (out/'proof.json').write_text(json.dumps(proof,sort_keys=True)+'\n')
    print('BRE_COMPILE_ONLY_STATIC_EXACT',a.mode,proof['archive_sha256'])

def compare(root):
    import bre_legacy_classifier as legacy
    old,off,on=[json.loads((root/m/'proof.json').read_text()) for m in ('old','off','on')]
    assert old==off,'old/candidate OFF exact static proof identity'
    names=('old','off','on')
    raw=[(root/m/'libtriplebit_core.a').read_bytes() for m in names]
    assert raw[0]==raw[1]
    changed={f for f in CORE if off['objects'][f]!=on['objects'][f]}
    assert changed=={'src/query/execution.cpp'},changed
    for f in CORE:
        assert off['core_dependencies'][f]==on['core_dependencies'][f]
        for key in ('core_invocations','actual_core_invocations'):
            assert off[key][f]==[x for x in on[key][f] if x!=T]
    for key in ('source','members','archive_links'):
        assert off[key]==on[key],key
    assert off['archive_sha256']!=on['archive_sha256']
    for label,proof,b in zip(names,(old,off,on),raw):
        assert hashlib.sha256(b).hexdigest()==proof['archive_sha256'] and len(b)<=8*1024**2
    classification=legacy.actual(*raw)
    assert classification['overall']=='HOLD_LEGACY_INLINE_CLOSURE' and classification['native_execution'] is False and classification['performance_qualified'] is False
    data=(legacy.compact(classification)+'\n').encode()
    assert len(data)<=2*1024**2
    (root/'legacy-codegen-classification.json').write_bytes(data)
    (root/'pair-proof.json').write_text(json.dumps({'source':off['source'],'bre_only_feature_delta':True,'old_off_archive_identity':True,'changed_core':sorted(changed),'legacy_inline_closure':'HOLD','native_execution':False,'performance_qualified':False},sort_keys=True)+'\n')
    assert sum(p.stat().st_size for p in root.rglob('*') if p.is_file())<=28*1024**2
    print('BRE_STATIC_RAW_COMPLETE_OLD_OFF_IDENTITY_ON_EXECUTION_ONLY_LEGACY_INLINE_HOLD',classification['name_counts'])
def main():
    p=argparse.ArgumentParser();p.add_argument('phase',choices=['source','mode','compare'])
    p.add_argument('--src',type=Path);p.add_argument('--build',type=Path);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--mode',choices=['old','off','on'])
    for n in ('compiler','ar','ranlib'):p.add_argument('--'+n)
    a=p.parse_args()
    if a.phase=='source':source(a.out)
    elif a.phase=='compare':compare(a.out)
    else:mode(a)
if __name__=='__main__':main()
