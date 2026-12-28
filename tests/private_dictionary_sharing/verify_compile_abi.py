"""Build-only compile DB gate. Does not configure, build or execute native code."""
import argparse, json, pathlib, shlex
if not __debug__: raise RuntimeError("compile DB guard requires assertions enabled")
p=argparse.ArgumentParser()
p.add_argument("source",type=pathlib.Path)
p.add_argument("build",type=pathlib.Path)
p.add_argument("--mode",choices=("off","on"),required=True)
p.add_argument("--friend",action="store_true")
a=p.parse_args()
source=a.source.resolve(strict=True); build=a.build.resolve(strict=True)
macro="TRIPLEBIT_EXPERIMENTAL_M0_DICTIONARY_SHARING"
core="""src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp
src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp
src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp
src/query/execution.cpp src/query/explore.cpp src/query/parallel/parallel_scan.cpp
src/query/parallel/query_workers.cpp src/storage/storage.cpp src/storage/wal_changes.cpp
src/storage/wal_dictionary.cpp src/storage/scan.cpp src/storage/snapshot.cpp
src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp""".split()
configured_only={'tests/benchmark.cpp': 'triplebit_bench', 'tests/parallel_matrix.cpp': 'triplebit_parallel_bench', 'tests/benchmark_vectors.cpp': 'triplebit_vector_bench', 'tests/benchmark_retrieval.cpp': 'triplebit_retrieval_bench', 'tests/benchmark_eager_metadata_counts.cpp': 'triplebit_eager_count_bench'}
expected=set(core+["src/cli/main.cpp"]+(["tests-private/dictionary_sharing.cpp"] if a.friend else [])) | set(configured_only)
seen=set(); progs=set()
for e in json.loads((build/"compile_commands.json").read_text()):
    f=pathlib.Path(e["file"]).resolve(strict=True).relative_to(source).as_posix()
    assert f not in seen, f"duplicate TU: {f}"
    seen.add(f)
    assert pathlib.Path(e["directory"]).resolve(strict=True).is_relative_to(build)
    argv=e.get("arguments") or shlex.split(e["command"])
    assert argv and not any(x.startswith("@") for x in argv), "response file requires explicit expansion review"
    progs.add(pathlib.Path(argv[0]).resolve(strict=True))
    definitions=[]
    i=1
    while i<len(argv):
        x=argv[i]
        if x in ("-D","-U"):
            i+=1;assert i<len(argv)
            x+=argv[i]
        if x.startswith(("-D","-U")) and x[2:].split("=",1)[0]==macro:definitions.append(x)
        i+=1
    assert definitions==(["-D"+macro+"=1"] if a.mode=="on" else []),(f,definitions)
    assert any(x=="-std=c++20" for x in argv),f"nonmatching C++ standard: {f}"
    assert "-c" in argv and "-o" in argv
    obj=pathlib.Path(argv[argv.index("-o")+1]); obj=(pathlib.Path(e["directory"])/obj).resolve()
    assert obj.is_relative_to(build),f"object path outside build: {obj}"
    target=configured_only.get(f,"triplebit_core" if f in core else "triplebit" if f=="src/cli/main.cpp" else "s2_dictionary_fixture")
    assert obj==build/"CMakeFiles"/(target+".dir")/(f+".o"),(obj,target)
assert seen==expected,(sorted(expected-seen),sorted(seen-expected))
assert len(progs)==1,progs
print(json.dumps({"mode":a.mode,"friend":a.friend,"configured_translation_units":len(seen),"configured_only":sorted(configured_only),"compiler":str(next(iter(progs))),"files":sorted(seen)},sort_keys=True))
