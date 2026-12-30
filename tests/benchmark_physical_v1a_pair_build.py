"""Compile-only pair provenance. Does not launch either product binary."""
import argparse
import hashlib
import json
import pathlib
import shlex
import shutil
import subprocess
import re
import os

CORE = (
"src/retrieval/hybrid.cpp","src/retrieval/text.cpp","src/retrieval/vector.cpp",
"src/rdf/regex.cpp","src/rdf/digest.cpp","src/rdf/rdf_value.cpp","src/rdf/shacl.cpp",
"src/sparql/syntax.cpp","src/sparql/sparql_update.cpp","src/query/algebra.cpp",
"src/query/execution.cpp","src/query/explore.cpp","src/query/parallel/parallel_scan.cpp",
"src/query/parallel/query_workers.cpp","src/storage/storage.cpp","src/storage/wal_changes.cpp",
"src/storage/wal_dictionary.cpp","src/storage/scan.cpp","src/storage/snapshot.cpp",
"src/storage/dataset_backup.cpp","src/storage/dataset_vacuum.cpp")
HELPER="tests/benchmark_physical_v1a_pair.cpp"
TARGET="triplebit_physical_v1a_pair_bench"
FEATURE="-DTRIPLEBIT_EXPERIMENTAL_PHYSICAL_ORDERED_PAIR=1"
BASE="c5d2dde55bf5aab1e4d86d961af0bd498da719c9"
BASE_TREE="aca02e8d4024e24555f3c0c99313250845d5cd50"
FILES={".github/workflows/ci.yml",".github/workflows/physical-v1a-matched-compile.yml","CMakeLists.txt",HELPER,"tests/benchmark_physical_v1a_pair_build.py","tests/benchmark_physical_v1a_pair_receipts.py"}
PREVIOUS_OFF_OBJECTS={'src/query/algebra.cpp': '5dcf399969ab6c4d3285036e19c7cc1925c98af1f7efc5647ddebf8e987b9234', 'src/query/execution.cpp': '09e36373b94b9a6fbba486a722f58bc47d86f277135178c193f24274d94ab99b', 'src/query/explore.cpp': 'aa3556e680b70520ce09aa819582b2781f35e053409d0d4d1eed0f5cdad0517a', 'src/query/parallel/parallel_scan.cpp': 'e096f34e52761419e0c0c995aebc98a14cd0cf5f8f053a82bee461f571ab6411', 'src/query/parallel/query_workers.cpp': '0d7ac8fb0ebadb161843a7077fc1389232d035d07dcff38ea9c4b9b8e1911e24', 'src/rdf/digest.cpp': 'a253aea55b5836db2f1e146dcf4ce0d1d59e93e0c564e6d252934ec0ea77e8f5', 'src/rdf/rdf_value.cpp': '1727550e9bf124bc4b551d2bf11933320832a30b2c2983e087c2909756e53389', 'src/rdf/regex.cpp': '7832b9f151dee8adfc1b2cae6718a2650a458a4a9caa552fbfbc72a6dd892c49', 'src/rdf/shacl.cpp': 'd2e0a5bec68b3a016ce6ff9e3dbf6750046d6184e5de40c2950594f9f1de7340', 'src/retrieval/hybrid.cpp': 'eeaa0e76a76650eb007bfe6fa2e4553aea62c3981a4051e995a569323ea58f0f', 'src/retrieval/text.cpp': 'fd981534f4f03c24d7b5c43263b8d3d3c8ceb00ec215ecd68d3248f269ffae54', 'src/retrieval/vector.cpp': 'b0e4dfb21351dae67aa96053a9bf7cc449cedce42801eeb6bb32117297aa0b6b', 'src/sparql/sparql_update.cpp': '67e09d523da4d1bbd799281869b557e7b028a3b2757a82594a94899ee037e5f1', 'src/sparql/syntax.cpp': 'debe1698bc92bb60a787fdceff03bcdb2495146ca9a07124ffeda8efefc157ab', 'src/storage/dataset_backup.cpp': '883dac496e14dbaed68d0e34d46b21cc027cf0d96dc72929f29a5548786e3d19', 'src/storage/dataset_vacuum.cpp': '80be2f1332813edfd0dac5aef691ec2b73a47500919cb82a106b39ad8e4ebe61', 'src/storage/scan.cpp': 'b0ee4b6747b8292ddbba4793278d14c749334e54f36bdd47106d8d1da81420a6', 'src/storage/snapshot.cpp': '08e5c4d6f884f54bbdf944ae03fd7ee2a125cd0fa032cf51bb6926a4bf0d1c83', 'src/storage/storage.cpp': '025511d7a15f31b5f339b05766ee2fbb67f6a33b0ea783c75dadc9037ed1e2c3', 'src/storage/wal_changes.cpp': '947583b4fd14d6535a25ff22e071fd5b4a424d37de66a9960ad2d165efdf3878', 'src/storage/wal_dictionary.cpp': '33bebe475d84fcca6d8cb08e4d5d33a85bfd0bc700300b757555fba1432db15b'}
PREVIOUS_OFF_ARCHIVE='e471fe44395349fea518189b4f204b9c8386295e5fca0fc45677b361ce53abde'
PREVIOUS_TOOLS={'/usr/bin/x86_64-linux-gnu-g++-13': '1353e9bdd29a7295c7226bf6c63abccce056d8cac31f112e5cdbecc3f28c2769', '/usr/bin/x86_64-linux-gnu-ar': 'b915d4505160f07a77be56ae2a8d50b9df4a4a8b2875c81fc00ec79470054eac', '/usr/bin/x86_64-linux-gnu-ranlib': '0593498945113466892cff38f6a2b5b63357579202cc1ddcc3d230f5872200a8'}
def need(condition,message):
    if not condition: raise RuntimeError(message)
def run(*args,cwd=None):
    return subprocess.check_output(args,cwd=cwd)
def sha(data): return hashlib.sha256(data).hexdigest()
def filehash(p): return sha(p.read_bytes())
def canonical(x): return json.dumps(x,sort_keys=True,separators=(",",":"))
def git(src,*args): return run("git",*args,cwd=src).decode().strip()

def prove_source(src):
    head=git(src,"rev-parse","HEAD")
    need(head==os.environ["GITHUB_SHA"],"workflow head")
    need(git(src,"rev-list","--parents","-n1","HEAD")==head+" "+BASE,"exact sole parent")
    need(git(src,"rev-parse","HEAD^^{tree}")==BASE_TREE,"exact parent tree")
    need(set(git(src,"diff-tree","--no-commit-id","--name-only","-r","HEAD").splitlines())==FILES,"exact delta paths")
    need(not git(src,"status","--porcelain"),"clean checkout")
    for path,blob in {"src/query/execution.cpp":"f7adbc4f63e84302a6b9baa4720a72251ce1bf91",
                      "src/storage/ordered_probe_test.hpp":"78b0c38cf7880285c7399dedd9b90d36165b81de",
                      "tests/physical_ordered_pair.cpp":"c69f6a2b5153e4612001d8d956d002c43a39390f",
                      "include/triplebit.hpp":"9356be6b7a1e97e1f7d1a83572253cb3c1820241"}.items():
        need(git(src,"rev-parse","HEAD:"+path)==blob and git(src,"rev-parse","HEAD^:"+path)==blob,"exact qualified product/fixture path")
    old=run("git","show","HEAD^:CMakeLists.txt",cwd=src)
    suffix=b'\n# Validation-only paired nohook helper; not installed or built by default.\nadd_executable(triplebit_physical_v1a_pair_bench EXCLUDE_FROM_ALL tests/benchmark_physical_v1a_pair.cpp)\ntarget_include_directories(triplebit_physical_v1a_pair_bench PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")\ntarget_link_libraries(triplebit_physical_v1a_pair_bench PRIVATE triplebit_core)\n'
    need((src/"CMakeLists.txt").read_bytes()==old+suffix,"exact target append only")
    ci=run("git","show","HEAD^:.github/workflows/ci.yml",cwd=src)
    line=b"validation/physical-plan-ordered-pair-v1a-linux-logfix-20261230]"
    need(ci.count(line)==1 and (src/".github/workflows/ci.yml").read_bytes()==ci.replace(line,b"validation/physical-plan-ordered-pair-v1a-linux-logfix-20261230, validation/physical-v1a-matched-compile-20261230]"),"only exact branch ignore")
    return {"head":head,"parent":BASE,"parent_tree":BASE_TREE,"tree":git(src,"rev-parse","HEAD^{tree}"),
            "changed_files":{n:filehash(src/n) for n in sorted(FILES)}}

def capture(src,build,out,mode):
    source=prove_source(src)
    raw=json.loads((build/"compile_commands.json").read_text())
    compiler=pathlib.Path("/usr/bin/c++").resolve(strict=True)
    archiver=pathlib.Path("/usr/bin/ar").resolve(strict=True)
    ranlib=pathlib.Path("/usr/bin/ranlib").resolve(strict=True)
    need({str(p):filehash(p) for p in (compiler,archiver,ranlib)}==PREVIOUS_TOOLS,"exact previous actual toolchain")
    controls={}; feature_seen=[]
    for e in raw:
        name=pathlib.Path(e["file"]).resolve(strict=True).relative_to(src).as_posix()
        need(name not in controls,"duplicate compile entry")
        args=e.get("arguments") or shlex.split(e["command"])
        need(pathlib.Path(args[0]).resolve(strict=True)==compiler,"same compiler")
        need(pathlib.Path(e["directory"]).resolve(strict=True)==build,"same build directory")
        need(not any("WORK_COUNTERS" in x or "TRIPLEBIT_TEST_PHYSICAL_ORDERED_PAIR" in x or x.startswith("@") or x.startswith("-DTRIPLEBIT_PRIVATE_") or (x.startswith("-DTRIPLEBIT_EXPERIMENTAL_") and x!=FEATURE) or x.startswith("-fsanitize=") for x in args),"no unrelated macros/hooks or response files")
        expected=(mode=="on" and name in CORE)
        need(args.count(FEATURE)==int(expected),"exact feature-only core flag")
        if expected: feature_seen.append(name)
        clean=[x.replace(str(src),"<SOURCE>").replace(str(build),"<BUILD>") for x in args if x!=FEATURE]
        need(all(flag in clean for flag in ("-O3","-DNDEBUG","-std=c++20","-c","-o")),"exact Release compiler flags")
        controls[name]=clean
    need(set(controls)==set(CORE)|{HELPER,"src/cli/main.cpp","tests/benchmark.cpp","tests/parallel_matrix.cpp","tests/benchmark_vectors.cpp","tests/benchmark_retrieval.cpp","tests/benchmark_eager_metadata_counts.cpp"},"exact compile database TUs")
    need(len(feature_seen)==(len(CORE) if mode=="on" else 0),"exact macro occurrence")
    core=build/"libtriplebit_core.a"
    helper_obj=build/"CMakeFiles"/(TARGET+".dir")/(HELPER+".o")
    objects={name:build/"CMakeFiles/triplebit_core.dir"/(name+".o") for name in CORE}
    members=run(str(archiver),"t",str(core)).decode().splitlines()
    need(members==[p.name for p in objects.values()],"exact archive order and membership")
    need(len(set(members))==len(members),"unique archive member names")
    object_hashes={}
    for n,p in objects.items():
        q=filehash(p);need(sha(run(str(archiver),"p",str(core),p.name))==q,"archive member exact")
        object_hashes[n]=q
    all_objects={p for p in build.rglob("*.o") if "CompilerIdCXX" not in p.as_posix()}
    need(all_objects==set(objects.values())|{helper_obj},"exact actual built object inventory")
    core_links=[shlex.split(line) for line in (build/"CMakeFiles/triplebit_core.dir/link.txt").read_text().splitlines()]
    need(len(core_links)==2 and pathlib.Path(core_links[0][0]).resolve()==archiver and pathlib.Path(core_links[1][0]).resolve()==ranlib,"exact archive tools")
    need(core_links[0][2]=="libtriplebit_core.a" and core_links[0][3:]==["CMakeFiles/triplebit_core.dir/"+f+".o" for f in CORE] and core_links[1][1:]==["libtriplebit_core.a"],"exact archive links")
    dependency=pathlib.Path(str(helper_obj)+".d").read_text().replace(chr(92)+chr(10)," ")
    repo_deps={str(pathlib.Path(x).relative_to(src)) for x in dependency.split() if x.startswith(str(src)+"/")}
    need(repo_deps=={HELPER,"include/triplebit.hpp","src/storage/ordered_probe_test.hpp"},"exact helper repository dependencies")
    binary=build/TARGET
    link=shlex.split((build/"CMakeFiles"/(TARGET+".dir")/"link.txt").read_text())
    need(pathlib.Path(link[0]).resolve(strict=True)==compiler,"exact link compiler")
    need(not any("WORK_COUNTERS" in x or FEATURE in x or x.startswith("@") for x in link),"no timing macro/link hook")
    need(link.count("libtriplebit_core.a")==1,"exact archive link")
    need(link.count("CMakeFiles/"+TARGET+".dir/"+HELPER+".o")==1,"exact helper link")
    need(link.count("-o")==1 and link[link.index("-o")+1]==TARGET and [x for x in link[1:] if x.endswith(".o")]==["CMakeFiles/"+TARGET+".dir/"+HELPER+".o"] and [x for x in link[1:] if x.endswith(".a")]==["libtriplebit_core.a"],"exact binary link")
    elf=run("readelf","-h",str(binary)).decode()
    header={k:v.strip() for k,v in re.findall(r"^ +([^:\n]+):\s+([^\n]+)$",elf,re.M) if k.strip() in ("Class","Data","Type","Machine")}
    need(len(header)==4,"exact ELF static metadata")
    needed=re.findall(r"Shared library: \[([^\]]+)\]",run("readelf","-d",str(binary)).decode())
    need(all(re.fullmatch(r"[A-Za-z0-9_.+-]+",x) for x in needed),"bounded dynamic dependency names")
    execution_obj=objects["src/query/execution.cpp"]
    symbols=run("nm","-C","--defined-only",str(execution_obj)).decode()
    machine=run("objdump","-d","-C",str(execution_obj)).decode()
    # Preserve exact actual code and symbol evidence; normalized source path
    # header is identical in the sequential same-path builds.
    tape={name:sha(content.encode()) for name,content in (("symbols",symbols),("machine",machine))}
    proof={"kind":"physical-v1a-exact-pair-build-only-v1","mode":mode,"source":source,
        "compiler_version":run(str(compiler),"--version").decode().splitlines()[0],"compiler_sha256":filehash(compiler),
        "compile_controls":controls,"link_controls":[x.replace(str(src),"<SOURCE>").replace(str(build),"<BUILD>") for x in link],
        "core_object_sha256":object_hashes,"core_archive_links":core_links,"archiver_sha256":filehash(archiver),"ranlib_sha256":filehash(ranlib),"helper_repo_dependencies":sorted(repo_deps),"helper_object_sha256":filehash(helper_obj),"execution_object_static":tape,
        "archive_sha256":filehash(core),"binary_sha256":filehash(binary),"binary_bytes":binary.stat().st_size,
        "needed_libraries":needed,"elf_header":header,"feature_sources":feature_seen,
        "runtime_executed":False}
    if mode=="off":
        need(object_hashes==PREVIOUS_OFF_OBJECTS and proof["archive_sha256"]==PREVIOUS_OFF_ARCHIVE,"previous OFF actual exact core; unexpected cross-run drift HOLD")
    proof["previous_off_core_exact"]=True
    dest=out/mode;dest.mkdir(parents=True,exist_ok=False)
    shutil.copyfile(binary,dest/TARGET)
    os.chmod(dest/TARGET,0o755)
    (dest/"execution-symbols.txt").write_text(symbols)
    (dest/"execution-machine.txt").write_text(machine)
    (dest/"manifest.json").write_text(canonical(proof)+"\n")
    checksum="".join(filehash(dest/name)+"  "+name+"\n" for name in ("manifest.json",TARGET,"execution-symbols.txt","execution-machine.txt"))
    (dest/"SHA256SUMS").write_text(checksum)
    if mode=="on":
        off=json.loads((out/"off/manifest.json").read_text())
        for key in ("source","compiler_version","compiler_sha256","archiver_sha256","ranlib_sha256","core_archive_links","helper_repo_dependencies","compile_controls","link_controls","helper_object_sha256","needed_libraries","elf_header"):
            need(proof[key]==off[key],"pair equality "+key)
        need(set(proof["core_object_sha256"])==set(off["core_object_sha256"])==set(CORE),"core object set")
        differing=sorted(k for k in CORE if proof["core_object_sha256"][k]!=off["core_object_sha256"][k])
        need(set(differing)<={"src/query/execution.cpp"},"only execution object may differ")
        need(bool(differing)==(proof["binary_sha256"]!=off["binary_sha256"]),"binary and object distinction")
        (out/"pair.json").write_text(canonical({"kind":"physical-v1a-exact-pair-build-only-v1",
         "source":source,"off_manifest_sha256":filehash(out/"off/manifest.json"),
         "on_manifest_sha256":filehash(out/"on/manifest.json"),"differing_core_objects":differing,
         "previous_off_core_exact":True,"runtime_executed":False})+"\n")

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("src",type=pathlib.Path);p.add_argument("build",type=pathlib.Path)
    p.add_argument("out",type=pathlib.Path);p.add_argument("mode",choices=("off","on"))
    a=p.parse_args();capture(a.src.resolve(strict=True),a.build.resolve(strict=True),a.out.resolve(),a.mode)
