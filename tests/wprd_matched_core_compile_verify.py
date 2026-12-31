"""Static-only WPR matched core build evidence. No helper or native execution."""
import argparse,hashlib,json,re,shlex,subprocess,os
from pathlib import Path
CORE='src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp src/query/execution.cpp src/query/explore.cpp src/query/parallel/parallel_scan.cpp src/query/parallel/query_workers.cpp src/storage/storage.cpp src/storage/wal_changes.cpp src/storage/wal_dictionary.cpp src/storage/scan.cpp src/storage/snapshot.cpp src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp'.split()
OBJECTS=['CMakeFiles/triplebit_core.dir/src/retrieval/hybrid.cpp.o', 'CMakeFiles/triplebit_core.dir/src/retrieval/text.cpp.o', 'CMakeFiles/triplebit_core.dir/src/retrieval/vector.cpp.o', 'CMakeFiles/triplebit_core.dir/src/rdf/regex.cpp.o', 'CMakeFiles/triplebit_core.dir/src/rdf/digest.cpp.o', 'CMakeFiles/triplebit_core.dir/src/rdf/rdf_value.cpp.o', 'CMakeFiles/triplebit_core.dir/src/rdf/shacl.cpp.o', 'CMakeFiles/triplebit_core.dir/src/sparql/syntax.cpp.o', 'CMakeFiles/triplebit_core.dir/src/sparql/sparql_update.cpp.o', 'CMakeFiles/triplebit_core.dir/src/query/algebra.cpp.o', 'CMakeFiles/triplebit_core.dir/src/query/execution.cpp.o', 'CMakeFiles/triplebit_core.dir/src/query/explore.cpp.o', 'CMakeFiles/triplebit_core.dir/src/query/parallel/parallel_scan.cpp.o', 'CMakeFiles/triplebit_core.dir/src/query/parallel/query_workers.cpp.o', 'CMakeFiles/triplebit_core.dir/src/storage/storage.cpp.o', 'CMakeFiles/triplebit_core.dir/src/storage/wal_changes.cpp.o', 'CMakeFiles/triplebit_core.dir/src/storage/wal_dictionary.cpp.o', 'CMakeFiles/triplebit_core.dir/src/storage/scan.cpp.o', 'CMakeFiles/triplebit_core.dir/src/storage/snapshot.cpp.o', 'CMakeFiles/triplebit_core.dir/src/storage/dataset_backup.cpp.o', 'CMakeFiles/triplebit_core.dir/src/storage/dataset_vacuum.cpp.o', 'CMakeFiles/triplebit.dir/src/cli/main.cpp.o', 'CMakeFiles/triplebit_bench.dir/tests/benchmark.cpp.o', 'CMakeFiles/triplebit_parallel_bench.dir/tests/parallel_matrix.cpp.o', 'CMakeFiles/triplebit_vector_bench.dir/tests/benchmark_vectors.cpp.o', 'CMakeFiles/triplebit_retrieval_bench.dir/tests/benchmark_retrieval.cpp.o', 'CMakeFiles/triplebit_eager_count_bench.dir/tests/benchmark_eager_metadata_counts.cpp.o']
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




BASE='9f99eba71c7a126edc08424e285728f8444505e2'
BASE_TREE='c30125de027a1eef83296a2e5f598dcb24718c78'
OLD='c488ccf8c06819e51d739878225f368909c0ad56'
OLD_TREE='109d22dd74be764bb604a05f738b98ec49ecacb1'
BRANCH='validation/wprd-matched-core-compile-only-20261231'
PATHS=['.github/workflows/wprd-matched-core-compile-only.yml','tests/wprd_matched_core_compile_verify.py']
PINS={'src/query/execution.cpp':'4cc7b0951a767fb2bfb609881b10d78685be8199','src/query/winning_pair_route_test.hpp':'c46b2b0ded8fb4b9ceaa59afc03b2f4cb48889a1','tests/winning_pair_route.cpp':'acbba9c30243f68742d28a5a223094950650c9d8','tests/winning_pair_route_focused_verify.py':'5cef19d8c1e8df78f0c3bd5feb410786ecaa70ec','CMakeLists.txt':'6994ae6b6874ed897c9e1e443f7333f4390aef85','.github/workflows/winning-pair-route-focused.yml':'8a067cfffdfb2de51b5597e5027fffd62569e41e','.github/workflows/ci.yml':'400d60f38585b653ba43669643e69bf5716bd361'}
COMPILER='/usr/bin/x86_64-linux-gnu-g++-13'
AR='/usr/bin/x86_64-linux-gnu-ar'
RANLIB='/usr/bin/x86_64-linux-gnu-ranlib'
FEATURE='-DTRIPLEBIT_EXPERIMENTAL_WINNING_PAIR_ROUTE=1'
MODES=('old','off','on')
TOOL_PINS=['1353e9bdd29a7295c7226bf6c63abccce056d8cac31f112e5cdbecc3f28c2769  '+COMPILER,'b915d4505160f07a77be56ae2a8d50b9df4a4a8b2875c81fc00ec79470054eac  '+AR,'0593498945113466892cff38f6a2b5b63357579202cc1ddcc3d230f5872200a8  '+RANLIB]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def blob(raw):return hashlib.sha1(('blob '+str(len(raw))+'\0').encode()+raw).hexdigest()
def git(*args):return subprocess.check_output(['git',*args])
def call(*args):return subprocess.check_output(list(map(str,args)),text=True)
def inverse(raw):
    stack=[];out=[]
    for l in raw.splitlines(keepends=True):
        s=l.strip()
        if s.startswith(b'#ifdef TRIPLEBIT_') and b'WINNING_PAIR_ROUTE' in s:
            assert s in (b'#ifdef TRIPLEBIT_TEST_WINNING_PAIR_ROUTE',b'#ifdef TRIPLEBIT_EXPERIMENTAL_WINNING_PAIR_ROUTE');stack.append(False);continue
        if stack and s==b'#else':stack[-1]=not stack[-1];continue
        if stack and s==b'#endif':stack.pop();continue
        if not stack or all(stack):out.append(l)
    assert not stack
    return b''.join(out)
def source(out):
    head=git('rev-parse','HEAD').decode().strip()
    assert head==os.environ['GITHUB_SHA'] and os.environ['GITHUB_RUN_ATTEMPT']=='1' and os.environ['GITHUB_REF']=='refs/heads/'+BRANCH and os.environ['GITHUB_JOB']=='compiler-only' and re.fullmatch(r'[1-9][0-9]*',os.environ['GITHUB_RUN_ID'])
    assert git('show','-s','--format=%P','HEAD').decode().strip()==BASE and git('rev-parse','HEAD^^{tree}').decode().strip()==BASE_TREE
    assert git('rev-parse',OLD+'^{tree}').decode().strip()==OLD_TREE and git('show','-s','--format=%P',BASE).decode().strip()==OLD
    assert not git('status','--porcelain') and sorted(git('diff','--name-only','--no-renames','HEAD^','HEAD').decode().splitlines())==PATHS
    subprocess.run(['git','diff','--check','HEAD^','HEAD'],check=True)
    inherited=git('ls-tree','-r','--name-only','HEAD^','.github/workflows').decode().splitlines()
    assert len(inherited)==7 and all(Path(p).read_bytes()==git('show','HEAD^:'+p) for p in inherited)
    assert all(blob(Path(p).read_bytes())==h and Path(p).read_bytes()==git('show','HEAD^:'+p) for p,h in PINS.items())
    assert git('diff','--name-only',OLD,BASE,'--','src','include').decode().splitlines()==['src/query/execution.cpp','src/query/winning_pair_route_test.hpp']
    prev=git('show',OLD+':src/query/execution.cpp');assert blob(prev)=='d76b593df4deebecb5caa67c85e2342be7d588b1'
    assert inverse(Path('src/query/execution.cpp').read_bytes())==prev
    assert all(Path(p).read_bytes()==git('show',OLD+':'+p) for p in CORE if p!='src/query/execution.cpp')
    proof={'kind':'wprd-static-core-source-v1','head':head,'parent':BASE,'parent_tree':BASE_TREE,'old':OLD,'old_tree':OLD_TREE,'tree':git('rev-parse','HEAD^{tree}').decode().strip(),'source_pins':PINS,'changed_paths':{p:sha(Path(p)) for p in PATHS},'off_inverse_exact':True,'inherited_workflows':len(inherited),'core_only':True,'native_executed':False,'no_timing':True}
    (out/'source.json').write_text(json.dumps(proof,sort_keys=True)+'\n')
def configured(cc,mode,src,build):
    assert len(cc)==len(OBJECTS)==27 and mode in MODES
    flags=[FEATURE] if mode=='on' else []
    inv={}
    for row,obj in zip(cc,OBJECTS):
        assert set(row)=={'directory','file','output','command'} and row['directory']==str(build) and row['output']==obj
        target,f=obj.removeprefix('CMakeFiles/').split('.dir/',1);f=f[:-2]
        assert row['file']==str(src/f)
        inc=[str(src/'include'),str(src/'src')] if target=='triplebit_core' else [str(src/'include')]
        want=[COMPILER]+['-I'+x for x in inc]+flags+['-O3','-DNDEBUG','-std=c++20','-o',obj,'-c',str(src/f)]
        assert shlex.split(row['command'])==want,('exact complete configured argv',obj)
        if target=='triplebit_core':inv[f]=want
    assert list(inv)==CORE and len(inv)==21
    return inv
def actual_recipes(inv,log,src,build):
    a,cats=parse_build_log(log,COMPILER,str(build),str(src),[],{'CMakeFiles/triplebit_core.dir/'+f+'.o' for f in CORE})
    assert len(a['driver'])==21 and len(a['ar'])==len(a['ranlib'])==1
    actual={}
    for b in a['driver']:
        assert b[0]==COMPILER and b.count('-c')==b.count('-o')==1
        f=str(Path(b[b.index('-c')+1]).relative_to(src));obj='CMakeFiles/triplebit_core.dir/'+f+'.o'
        assert f in inv and b.count('-MD')==b.count('-MT')==b.count('-MF')==1
        k=b.index('-MD');assert k+5==b.index('-o') and b[k:k+5]==['-MD','-MT',obj,'-MF',obj+'.d']
        assert f not in actual and b[:k]+b[k+5:]==inv[f];actual[f]=inv[f]
    assert actual==inv
    return a,cats
def core(a):
    src,build,out=a.src,a.build,a.out
    assert (out/'build-pipestatus.txt').read_text()=='0\n0\n'
    inv=configured(json.loads((out/'compile_commands.json').read_text()),a.mode,src,build)
    actual_log,grammar=actual_recipes(inv,(out/'build.log').read_text().splitlines(),src,build)
    objects=[q for q in build.rglob('*.o')]
    assert {q.relative_to(build).as_posix() for q in objects}=={'CMakeFiles/triplebit_core.dir/'+f+'.o' for f in CORE} and len(objects)==21 and all(q.is_file() and not q.is_symlink() for q in objects)
    archive=build/'libtriplebit_core.a';members=call(AR,'t',archive).splitlines()
    assert members==[Path(f).name+'.o' for f in CORE] and len(set(members))==21 and archive.stat().st_size<=8*1024**2
    refs={};deps={};(out/'deps').mkdir()
    for f,member in zip(CORE,members):
        path=build/'CMakeFiles/triplebit_core.dir'/(f+'.o');raw=path.read_bytes()
        assert raw==subprocess.check_output([AR,'p',str(archive),member])
        refs[f]={'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw),'member':member}
        dp=path.with_suffix(path.suffix+'.d').read_bytes();saved=out/'deps'/(f+'.o.d');saved.parent.mkdir(parents=True,exist_ok=True);saved.write_bytes(dp)
        flat=dp.decode('utf8').replace('\\\n',' ').splitlines()[0];t,i=flat.split(':',1)
        assert shlex.split(t)==['CMakeFiles/triplebit_core.dir/'+f+'.o']
        locals_=[Path(x).relative_to(src) for x in shlex.split(i) if Path(x).is_relative_to(src)]
        assert Path(f) in locals_ and len(locals_)==len(set(locals_))
        deps[f]={'raw_sha256':hashlib.sha256(dp).hexdigest(),'repo_inputs':{str(x):sha(src/x) for x in sorted(locals_)}}
    links=[shlex.split(x) for x in (out/'link.txt').read_text().splitlines()]
    assert links==[[AR,'qc','libtriplebit_core.a']+['CMakeFiles/triplebit_core.dir/'+f+'.o' for f in CORE],[RANLIB,'libtriplebit_core.a']]
    assert actual_log['ar']==[links[0]] and actual_log['ranlib']==[links[1]]
    proof={'mode':a.mode,'configured_count':27,'objects':refs,'members':members,'archive_sha256':sha(archive),'core_dependencies':deps,'core_invocations':inv,'links':links,'complete_log_categories':grammar,'native':False}
    (out/'proof.json').write_text(json.dumps(proof,sort_keys=True)+'\n')
def compare_records(records):
    old,off,on=records
    assert [x['mode'] for x in records]==list(MODES)
    assert all(x['configured_count']==27 and x['native'] is False and len(x['objects'])==len(x['members'])==len(x['core_dependencies'])==len(x['core_invocations'])==21 for x in records)
    assert old['objects']==off['objects'] and old['archive_sha256']==off['archive_sha256']
    assert {p for p in CORE if off['objects'][p]!=on['objects'][p]}=={'src/query/execution.cpp'} and off['archive_sha256']!=on['archive_sha256']
    assert old['members']==off['members']==on['members'] and old['links']==off['links']==on['links']
    assert old['core_invocations']==off['core_invocations']
    assert all([v for v in on['core_invocations'][f] if v!=FEATURE]==off['core_invocations'][f] and on['core_invocations'][f].count(FEATURE)==1 for f in CORE)
    assert old['core_dependencies'].keys()==off['core_dependencies'].keys()==on['core_dependencies'].keys()
    for f in CORE:
        a,b,c1=[x['core_dependencies'][f] for x in records]
        assert b==c1 # No diagnostic macro/header included in ON; identical repository dependencies.
        assert a['raw_sha256']==b['raw_sha256']
        assert a['repo_inputs'].keys()==b['repo_inputs'].keys()
        expected={'src/query/execution.cpp'} if f=='src/query/execution.cpp' else set()
        assert {p for p in a['repo_inputs'] if a['repo_inputs'][p]!=b['repo_inputs'][p]}==expected
    return {'kind':'wprd-exact-core-pair-static-v1','core_only':True,'old_off_archive_identical':True,'old_off_objects_identical':21,'off_on_changed_objects':['src/query/execution.cpp'],'off_on_identical_objects':20,'native_executed':False,'no_timing':True}
def compare(out):
    assert (out/'tools.sha256').read_text().splitlines()==TOOL_PINS
    records=[json.loads((out/x/'proof.json').read_text()) for x in MODES]
    proof=compare_records(records)
    archives=[out/x/'libtriplebit_core.a' for x in MODES]
    assert all(sha(a)==r['archive_sha256'] for a,r in zip(archives,records)) and archives[0].read_bytes()==archives[1].read_bytes()!=archives[2].read_bytes()
    assert sum(p.stat().st_size for p in out.rglob('*') if p.is_file())<=28*1024**2-65536
    proof['archives']={x:{'sha256':r['archive_sha256'],'bytes':a.stat().st_size} for x,r,a in zip(MODES,records,archives)}
    (out/'pair-proof.json').write_text(json.dumps(proof,sort_keys=True)+'\n')
def main():
    p=argparse.ArgumentParser();p.add_argument('phase',choices=['source','core','compare']);p.add_argument('--src',type=Path);p.add_argument('--build',type=Path);p.add_argument('--out',type=Path,required=True);p.add_argument('--mode',choices=MODES);a=p.parse_args()
    if a.phase=='source':source(a.out)
    elif a.phase=='core':core(a)
    else:compare(a.out)
if __name__=='__main__':main()
