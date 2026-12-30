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
HELPER="tests/benchmark_sprc_read.cpp"
TARGET="triplebit_sprc_read_bench"
FEATURE="-DTRIPLEBIT_EXPERIMENTAL_POSTING_RANK_CHECKPOINTS=1"
BASE="7e0596478b731fe6bca8bfba6a6e3291a1bbec54"
BASE_TREE="e1d4e744de1c00c0ed15d5def0ef04c3a97a7920"
FILES={".github/workflows/ci.yml","tests/benchmark_sprc_read.cpp",
       "tests/benchmark_sprc_read_build.py",
       "tests/benchmark_sprc_read_receipts.py",
       ".github/workflows/sprc-long-read-pair-compile.yml"}

PREVIOUS={'off': {'core_map_sha256': '96a93176a7a6cda94f95154c2eb673744df2a322656ec13b7fb361ebf8153ff1', 'archive_sha256': 'e471fe44395349fea518189b4f204b9c8386295e5fca0fc45677b361ce53abde', 'compiler_sha256': '1353e9bdd29a7295c7226bf6c63abccce056d8cac31f112e5cdbecc3f28c2769'}, 'on': {'core_map_sha256': '411d38db4de519aa27fb1aabe27e91a0c8e40423d4dfa72cd52e0c0342dd28ba', 'archive_sha256': '239e585684c126fd82c7d0fbf6018a8e30ed33e85e8579e664ff512bf646153f', 'compiler_sha256': '1353e9bdd29a7295c7226bf6c63abccce056d8cac31f112e5cdbecc3f28c2769'}}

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
    for path,blob in {"src/storage/graph.hpp":"8dac124dac57c45a59c200b57d5482fb2cda014f",
                      "src/storage/scan.cpp":"57f1d8f80a81c98c6dbd8db47a265d57da942c16",
                      "src/storage/storage.cpp":"21ff5e75571acf87b1c8b6b411926c5e8caeca74",
                      "tests/posting_rank.cpp":"2bc6015fd00527e1420b36242d719c3ca33f7d82"}.items():
        need(git(src,"rev-parse","HEAD:"+path)==blob,"exact qualified product/fixture path")
    old=run("git","show","HEAD^:CMakeLists.txt",cwd=src)
    need((src/"CMakeLists.txt").read_bytes()==old,"identical qualified CMake")
    return {"head":head,"parent":BASE,"parent_tree":BASE_TREE,"tree":git(src,"rev-parse","HEAD^{tree}"),
            "changed_files":{n:filehash(src/n) for n in sorted(FILES)}}

def capture(src,build,out,mode):
    source=prove_source(src)
    raw=json.loads((build/"compile_commands.json").read_text())
    compiler=pathlib.Path("/usr/bin/c++").resolve(strict=True)
    controls={}; feature_seen=[]
    for e in raw:
        name=pathlib.Path(e["file"]).resolve(strict=True).relative_to(src).as_posix()
        need(name not in controls,"duplicate compile entry")
        args=e.get("arguments") or shlex.split(e["command"])
        need(pathlib.Path(args[0]).resolve(strict=True)==compiler,"same compiler")
        need(pathlib.Path(e["directory"]).resolve(strict=True)==build,"same build directory")
        need(not any("WORK_COUNTERS" in x or x.startswith("@") for x in args),"no diagnostic hooks or response files")
        expected=(mode=="on")
        need(args.count(FEATURE)==int(expected),"exact uniform ABI feature flag")
        if expected: feature_seen.append(name)
        clean=[x.replace(str(src),"<SOURCE>").replace(str(build),"<BUILD>") for x in args if x!=FEATURE]
        need(all(flag in clean for flag in ("-O3","-DNDEBUG","-std=c++20","-c","-o")),"exact Release compiler flags")
        controls[name]=clean
    need(set(controls)==set(CORE)|{HELPER,"src/cli/main.cpp","tests/benchmark.cpp","tests/parallel_matrix.cpp","tests/benchmark_vectors.cpp","tests/benchmark_retrieval.cpp","tests/benchmark_eager_metadata_counts.cpp"},"exact compile database TUs")
    need(len(feature_seen)==(len(controls) if mode=="on" else 0),"exact macro occurrence")
    core=build/"libtriplebit_core.a"
    helper_obj=build/"CMakeFiles"/(TARGET+".dir")/(HELPER+".o")
    objects={name:build/"CMakeFiles/triplebit_core.dir"/(name+".o") for name in CORE}
    members=run("ar","t",str(core)).decode().splitlines()
    need(members==[p.name for p in objects.values()],"exact archive order and membership")
    need(len(set(members))==len(members),"unique archive member names")
    object_hashes={}
    for n,p in objects.items():
        q=filehash(p);need(sha(run("ar","p",str(core),p.name))==q,"archive member exact")
        object_hashes[n]=q
    all_objects={p for p in build.rglob("*.o") if "CompilerIdCXX" not in p.as_posix()}
    need(all_objects==set(objects.values())|{helper_obj},"exact actual built object inventory")
    binary=build/TARGET
    link=shlex.split((build/"CMakeFiles"/(TARGET+".dir")/"link.txt").read_text())
    need(pathlib.Path(link[0]).resolve(strict=True)==compiler,"exact link compiler")
    need(not any("WORK_COUNTERS" in x or x.startswith("@") for x in link),"no timing hook")
    need(link.count(FEATURE)==int(mode=="on"),"uniform compile/link flag")
    need(link.count("libtriplebit_core.a")==1,"exact archive link")
    need(link.count("CMakeFiles/"+TARGET+".dir/"+HELPER+".o")==1,"exact helper link")
    elf=run("readelf","-h",str(binary)).decode()
    header={k:v.strip() for k,v in re.findall(r"^ +([^:\n]+):\s+([^\n]+)$",elf,re.M) if k.strip() in ("Class","Data","Type","Machine")}
    need(len(header)==4,"exact ELF static metadata")
    needed=re.findall(r"Shared library: \[([^\]]+)\]",run("readelf","-d",str(binary)).decode())
    need(all(re.fullmatch(r"[A-Za-z0-9_.+-]+",x) for x in needed),"bounded dynamic dependency names")
    proof={"kind":"sprc-long-read-exact-pair-build-only-v1","mode":mode,"source":source,
        "compiler_version":run(str(compiler),"--version").decode().splitlines()[0],"compiler_sha256":filehash(compiler),
        "compile_controls":controls,"link_controls":[x.replace(str(src),"<SOURCE>").replace(str(build),"<BUILD>") for x in link if x!=FEATURE],
        "core_object_sha256":object_hashes,"helper_object_sha256":filehash(helper_obj),
        "archive_sha256":filehash(core),"binary_sha256":filehash(binary),"binary_bytes":binary.stat().st_size,
        "needed_libraries":needed,"elf_header":header,"feature_sources":feature_seen,
        "runtime_executed":False}
    previous=PREVIOUS[mode]
    need(sha(canonical(object_hashes).encode())==previous["core_map_sha256"] and proof["archive_sha256"]==previous["archive_sha256"] and proof["compiler_sha256"]==previous["compiler_sha256"],"exact prior per-mode qualified core and compiler")
    proof["previous_core_exact"]=True
    dest=out/mode;dest.mkdir(parents=True,exist_ok=False)
    shutil.copyfile(binary,dest/TARGET)
    os.chmod(dest/TARGET,0o755)
    (dest/"manifest.json").write_text(canonical(proof)+"\n")
    checksum="".join(filehash(dest/name)+"  "+name+"\n" for name in ("manifest.json",TARGET))
    (dest/"SHA256SUMS").write_text(checksum)
    if mode=="on":
        off=json.loads((out/"off/manifest.json").read_text())
        for key in ("source","compiler_version","compiler_sha256","compile_controls","link_controls","needed_libraries","elf_header"):
            need(proof[key]==off[key],"pair equality "+key)
        need(set(proof["core_object_sha256"])==set(off["core_object_sha256"])==set(CORE),"core object set")
        changed={k for k in CORE if proof["core_object_sha256"][k]!=off["core_object_sha256"][k]}
        # Global ABI flag changes Cursor's Iterator layout. The read-only
        # whole-repo source audit found these exact core Cursor users.
        allowed={"src/query/algebra.cpp","src/query/execution.cpp","src/query/explore.cpp",
                 "src/storage/scan.cpp","src/storage/snapshot.cpp","src/storage/storage.cpp"}
        need({"src/storage/scan.cpp","src/storage/storage.cpp"}<=changed<=allowed,
             "only audited Cursor-layout or posting code objects may differ")
        need(proof["helper_object_sha256"]!=off["helper_object_sha256"],"uniform feature/ABI helper differs")
        need(proof["binary_sha256"]!=off["binary_sha256"],"binary feature difference")
        (out/"pair.json").write_text(canonical({"kind":"sprc-long-read-exact-pair-build-only-v1",
         "source":source,"off_manifest_sha256":filehash(out/"off/manifest.json"),
         "on_manifest_sha256":filehash(out/"on/manifest.json"),"differing_core_objects":sorted(changed),
         "abi_macro_uniform":True,"previous_core_exact":True,"runtime_executed":False})+"\n")

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("src",type=pathlib.Path);p.add_argument("build",type=pathlib.Path)
    p.add_argument("out",type=pathlib.Path);p.add_argument("mode",choices=("off","on"))
    a=p.parse_args();capture(a.src.resolve(strict=True),a.build.resolve(strict=True),a.out.resolve(),a.mode)
