"""Static compile DB guard. No native build or launch."""
import argparse,json,pathlib,shlex
p=argparse.ArgumentParser()
p.add_argument('source',type=pathlib.Path);p.add_argument('build',type=pathlib.Path)
p.add_argument('--mode',required=True,choices=('off','on'));p.add_argument('--friend',action='store_true')
a=p.parse_args();source=a.source.resolve(strict=True);build=a.build.resolve(strict=True)
macro='TRIPLEBIT_PRIVATE_MEMORY_POSTING_DEGREE_ONLY'
fixed='TRIPLEBIT_PRIVATE_MEMORY_POSTING_DELTA'
core="""src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp
src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp
src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp
src/query/execution.cpp src/query/explore.cpp src/query/parallel/parallel_scan.cpp
src/query/parallel/query_workers.cpp src/storage/storage.cpp src/storage/wal_changes.cpp
src/storage/wal_dictionary.cpp src/storage/scan.cpp src/storage/snapshot.cpp
src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp""".split()
excluded="""tests/benchmark.cpp tests/parallel_matrix.cpp tests/benchmark_vectors.cpp tests/benchmark_retrieval.cpp tests/benchmark_eager_metadata_counts.cpp""".split()
built=set(core+['src/cli/main.cpp']+(['tests-private/posting_delta.cpp','tests-private/posting_degree.cpp'] if a.friend else []))
want=built|set(excluded)
assert len(want)==(29 if a.friend else 27)
seen=set();compiler=set();invocations=set()
for e in json.loads((build/'compile_commands.json').read_text()):
    name=pathlib.Path(e['file']).resolve(strict=True).relative_to(source).as_posix()
    assert name not in seen,name;seen.add(name)
    assert pathlib.Path(e['directory']).resolve(strict=True).is_relative_to(build)
    args=e.get('arguments') or shlex.split(e['command']);assert args and not any(x.startswith('@') for x in args)
    invocation=pathlib.Path(args[0]);assert invocation.is_absolute()
    invocations.add(str(invocation));compiler.add(invocation.resolve(strict=True))
    defs=[];fixed_defs=[];i=1
    while i<len(args):
        x=args[i];i+=1
        if x in ('-D','-U'):
            assert i<len(args);x+=args[i];i+=1
        if x.startswith(('-D','-U')) and x[2:].split('=',1)[0]==macro:defs.append(x)
        if x.startswith(('-D','-U')) and x[2:].split('=',1)[0]==fixed:fixed_defs.append(x)
    expected=['-D'+macro+'=1'] if a.mode=='on' and name in ('src/storage/storage.cpp','tests-private/posting_degree.cpp') else []
    assert defs==expected,(name,defs,expected)
    fixed_expected=['-D'+fixed+'=1'] if name=='src/cli/main.cpp' else []
    assert fixed_defs==fixed_expected,(name,fixed_defs,fixed_expected)
    assert '-std=c++20' in args and '-c' in args and '-o' in args
    obj=(pathlib.Path(e['directory'])/args[args.index('-o')+1]).resolve()
    assert obj.is_relative_to(build),obj
assert seen==want,(sorted(want-seen),sorted(seen-want))
assert len(compiler)==len(invocations)==1,(compiler,invocations)
print(json.dumps({'mode':a.mode,'friend':a.friend,'configured_translation_units':len(seen),'compiler_resolved':str(next(iter(compiler))),'compiler_invocation':next(iter(invocations)),'actual_build_target_sources':sorted(built),'configured_excluded_sources':sorted(excluded),'files':sorted(seen)},sort_keys=True))
