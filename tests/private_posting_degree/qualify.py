"""Independent branch-only posting-degree build and functional qualification. No timed workload."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import resource
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import tarfile
import tempfile
import time

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
PARENT="c659ad79740804313959d580304361ee31010796"
BASE_TREE="e5b4f93474c3ae36ff1c90fa969428acd4b6fa9a"
PRODUCT_TREE="5c642264ae735cc953228efa7d37dd84550f7628"
BRANCH="refs/heads/validation/posting-degree-20261229"
MACRO="TRIPLEBIT_PRIVATE_MEMORY_POSTING_DEGREE_ONLY"
FIXED="TRIPLEBIT_PRIVATE_MEMORY_POSTING_DELTA"
NAMES=["src/cli/main.cpp","src/storage/graph.hpp","src/storage/memory_session.hpp","src/storage/snapshot.cpp","src/storage/storage.cpp"]
FIXTURES={"delta_caps_fixture":"tests-private/posting_delta.cpp","delta_degree_fixture":"tests-private/posting_degree.cpp"}

CORE="""src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp
src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp
src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp src/query/execution.cpp
src/query/explore.cpp src/query/parallel/parallel_scan.cpp src/query/parallel/query_workers.cpp
src/storage/storage.cpp src/storage/wal_changes.cpp src/storage/wal_dictionary.cpp src/storage/scan.cpp
src/storage/snapshot.cpp src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp""".split()
BENCH={"tests/benchmark.cpp":"triplebit_bench","tests/parallel_matrix.cpp":"triplebit_parallel_bench",
       "tests/benchmark_vectors.cpp":"triplebit_vector_bench","tests/benchmark_retrieval.cpp":"triplebit_retrieval_bench",
       "tests/benchmark_eager_metadata_counts.cpp":"triplebit_eager_count_bench"}
MIB=1024*1024
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def file_sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def git_hash(kind,data):return hashlib.sha1(f"{kind} {len(data)}".encode()+b"\0"+data).hexdigest()
def checked(args,cwd=ROOT):
    return subprocess.check_output(list(map(str,args)),cwd=cwd,timeout=30)
def leaves(path):
    out={}
    for p in sorted(path.rglob("*")):
        need(not p.is_symlink(),"source symlink")
        if not p.is_file():continue
        b=p.read_bytes();name=p.relative_to(path).as_posix()
        need(len(b)<=32*MIB,"oversized source file")
        out[name]={"mode":"100755" if p.stat().st_mode&stat.S_IXUSR else "100644",
                   "blob":git_hash("blob",b),"sha256":sha(b),"size":len(b)}
    return out
def tree_hash(entries):
    root={}
    for path,e in entries.items():
        d=root;parts=path.split("/")
        for part in parts[:-1]:d=d.setdefault(part,{})
        d[parts[-1]]=(e["mode"],e["blob"])
    def go(d):
        data=b""
        for name,v in sorted(d.items(),key=lambda x:x[0]+("/" if isinstance(x[1],dict) else "")):
            mode,h=("40000",go(v)) if isinstance(v,dict) else v
            data+=mode.encode()+b" "+name.encode()+b"\0"+bytes.fromhex(h)
        return git_hash("tree",data)
    return go(root)
def read_git_tree(commit):
    entries={}
    for r in checked(["git","ls-tree","-rz",commit]).split(b"\0"):
        if not r:continue
        a,name=r.split(b"\t",1);mode,kind,blob=a.decode().split()
        path=name.decode();need(kind=="blob" and mode in ("100644","100755"),"unexpected git mode")
        need(Path(path).as_posix()==path and not Path(path).is_absolute() and ".." not in Path(path).parts,"invalid git path")
        entries[path]={"mode":mode,"blob":blob}
    return entries
def extract(commit,path,entries):
    raw=checked(["git","archive","--format=tar",commit])
    need(len(raw)<=128*MIB,"source archive limit")
    path.mkdir();seen=set()
    with tarfile.open(fileobj=io.BytesIO(raw),mode="r:") as t:
        for m in t:
            name=m.name;need(Path(name).as_posix()==name and not Path(name).is_absolute() and ".." not in Path(name).parts,"invalid tar name")
            if m.isdir():continue
            need(m.isfile() and name in entries and name not in seen and m.size<=32*MIB,"unexpected archived source")
            seen.add(name);b=t.extractfile(m).read()
            need(len(b)==m.size and git_hash("blob",b)==entries[name]["blob"],"archive blob mismatch")
            p=path/name;p.parent.mkdir(parents=True,exist_ok=True)
            with p.open("xb") as f:f.write(b)
            p.chmod(int(entries[name]["mode"],8)&0o777)
    need(seen==set(entries),"archive leaf inventory")
    actual=leaves(path)
    need(tree_hash(actual)==BASE_TREE,"exact original source tree")
    return actual
def source_proof(expected_sha):
    need(sys.platform=="linux" and os.environ.get("GITHUB_EVENT_NAME")=="push" and os.environ.get("GITHUB_REF")==BRANCH,"wrong branch/event/runner")
    head=checked(["git","rev-parse","HEAD"]).decode().strip()
    need(head==os.environ.get("GITHUB_SHA"),"checkout not head")
    headers=checked(["git","cat-file","-p","HEAD"]).split(b"\n\n",1)[0].splitlines()
    need([x.decode().split()[1] for x in headers if x.startswith(b"parent ")]==[PARENT],"wrong sole parent")
    need(not checked(["git","status","--porcelain","--untracked-files=no"]),"dirty tracked sources")
    manifest=HERE/"inputs.json";need(file_sha(manifest)==expected_sha,"input manifest digest")
    pins=json.loads(manifest.read_text());need(pins["parent"]==PARENT and pins["base_tree"]==BASE_TREE and pins["product_tree"]==PRODUCT_TREE,"input manifest identity")
    for name,e in pins["files"].items():
        p=ROOT/name;need(p.is_file() and not p.is_symlink() and p.stat().st_size==e["size"] and file_sha(p)==e["sha256"] and git_hash("blob",p.read_bytes())==e["blob"],"input drift: "+name)
    need(set(checked(["git","diff","--name-only",PARENT,head]).decode().splitlines())==set(pins["changes"]),"unexpected changed source path")
    need(checked(["git","rev-parse",PARENT+"^{tree}"]).decode().strip()==BASE_TREE,"parent tree")
    return head,checked(["git","rev-parse","HEAD^{tree}"]).decode().strip()

def link_for_comparison(tokens, mode):
    need(mode in ("off","on") and not any(MACRO in x or FIXED in x for x in tokens),"unexpected TU macro in link")
    return list(tokens),0

def token_differences(left,right):
    from itertools import zip_longest
    return [{"position":i,"stock":None if a is None else a[:256],"candidate":None if b is None else b[:256]}
            for i,(a,b) in enumerate(zip_longest(left,right)) if a!=b][:16]

def compare_controls(label, left_db,right_db,left_links,right_links):
    # Inputs have only already verified source/build path placeholders; do
    # not redact or normalize any semantic flag or arbitrary external path.
    dbdiff=[]
    for name in sorted(set(left_db)|set(right_db)):
        if left_db.get(name)!=right_db.get(name):
            dbdiff.append({"tu":name,"tokens":token_differences(left_db.get(name,[]),right_db.get(name,[]))})
    linkdiff=[]; counts={}
    for target in sorted(set(left_links)|set(right_links)):
        l=left_links.get(target,[]);r=right_links.get(target,[])
        try:
            ln,lc=link_for_comparison(l,"off");rn,rc=link_for_comparison(r,"on")
        except RuntimeError:
            print(json.dumps({"control":label,"target":target,"raw_link_token_differences":token_differences(l,r)},sort_keys=True),file=sys.stderr,flush=True)
            raise
        counts[target]={"stock":lc,"candidate":rc}
        if target not in left_links or target not in right_links or ln!=rn:
            linkdiff.append({"target":target,"tokens":token_differences(ln,rn),"raw_token_differences":token_differences(l,r)})
    if dbdiff or linkdiff:
        print(json.dumps({"control":label,"compile_mismatch_count":len(dbdiff),"compile_differences":dbdiff[:5],
                          "link_mismatch_count":len(linkdiff),"link_differences":linkdiff[:3]},sort_keys=True),file=sys.stderr,flush=True)
        raise RuntimeError("same compiler/flags/link control: unexpected normalized token difference")
    print(json.dumps({"control":label,"exact_link_macro_operand_count":counts,"other_tokens_exact":True},sort_keys=True),flush=True)
    return counts

def cxx_driver(name):
    # The executable's invocation spelling determines the Clang driver mode.
    # Preserve clang++/g++ as argv[0]; resolve separately only for byte identity.
    found=shutil.which(name)
    need(found is not None,"missing C++ driver "+name)
    driver=Path(os.path.abspath(found))
    target=driver.resolve(strict=True)
    need(driver.name==name and target.is_file() and os.access(driver,os.X_OK),"wrong C++ driver path")
    macros=subprocess.run([str(driver),"-std=c++20","-dM","-E","-x","c++","-"],input=b"",capture_output=True,timeout=20)
    need(macros.returncode==0 and len(macros.stdout)+len(macros.stderr)<=256*1024 and
         b"#define __cplusplus 202002L" in macros.stdout.splitlines(),"C++20 driver macro")
    # -### prints the invocation without executing compile/link subcommands.
    dry=subprocess.run([str(driver),"-std=c++20","-###","-x","c++","-","-o","/dev/null"],
                       input=b"",capture_output=True,timeout=20)
    need(dry.returncode==0 and len(dry.stdout)+len(dry.stderr)<=64*1024,"bounded compiler-driver link diagnostic")
    tokens=shlex.split(dry.stderr.decode(errors="strict"))
    need("-lstdc++" in tokens or "-lc++" in tokens,"C++ runtime absent from compiler-driver dry link")
    proof={"invocation_basename":driver.name,"resolved_basename":target.name,"resolved_sha256":file_sha(target),
           "version":checked([driver,"--version"]).decode().splitlines()[0],"cplusplus":"202002L",
           "driver_link_runtime":"-lstdc++" if "-lstdc++" in tokens else "-lc++"}
    print(json.dumps({"compiler_driver":proof},sort_keys=True),flush=True)
    return driver,proof

def prove_cmake_driver(build,compiler,targets):
    lines=(build/"CMakeCache.txt").read_text().splitlines()
    entries=[line.split("=",1)[1] for line in lines if line.startswith(("CMAKE_CXX_COMPILER:FILEPATH=","CMAKE_CXX_COMPILER:STRING="))]
    need(entries==[str(compiler)],"CMake did not preserve C++ invocation path")
    for e in json.loads((build/"compile_commands.json").read_text()):
        args=e.get("arguments") or shlex.split(e["command"])
        need(args and args[0]==str(compiler),"compile DB C++ invocation drift")
    for target in targets:
        tokens=shlex.split((build/f"CMakeFiles/{target}.dir/link.txt").read_text())
        need(tokens and tokens[0]==str(compiler),"link C++ invocation drift")
        print(json.dumps({"driver_target":target,"driver_basename":compiler.name,
                         "link_diagnostic":[t.replace(str(build),"<build>")[:256] for t in tokens[:96]],
                         "link_token_count":len(tokens)},sort_keys=True),flush=True)

def main():
    a=argparse.ArgumentParser();a.add_argument("--input-sha",required=True);a.add_argument("--output",type=Path,required=True);args=a.parse_args()
    need(__debug__ and not os.environ.get("PYTHONOPTIMIZE"),"unoptimized Python required")
    start=time.monotonic();deadline=start+1500
    output=args.output.resolve()
    run_temp=Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
    need(output.parent==run_temp and not output.exists(),"fresh bounded artifact destination")
    scope=Path(tempfile.mkdtemp(prefix="triplebit-posting-degree-",dir=run_temp));logs=scope/"logs";logs.mkdir()
    receipts={};serial=0
    def run(label,cmd,cwd=ROOT,limit=120,env=None,expected=0):
        nonlocal serial
        serial+=1
        remain=deadline-time.monotonic();need(remain>0,"overall validation wall limit")
        path=logs/f"{serial:02d}-{label}.log"
        proc=None
        with path.open("xb") as stream:
            try:
                proc=subprocess.Popen(list(map(str,cmd)),cwd=cwd,env=env,stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
                until=min(deadline,time.monotonic()+limit)
                while proc.poll() is None:
                    need(time.monotonic()<until,label+" wall limit")
                    need(path.stat().st_size<=8*MIB,label+" log limit")
                    time.sleep(.1)
                need(path.stat().st_size<=8*MIB,label+" final log limit")
                need(proc.returncode==expected,label+" unexpected exit")
            except BaseException:
                if proc is not None and proc.poll() is None:
                    os.killpg(proc.pid,signal.SIGKILL);proc.wait(timeout=5)
                print(path.read_bytes()[-16384:].decode(errors="replace"),file=sys.stderr)
                raise
        text=path.read_text(errors="replace")
        receipts[label]={"exit":expected,"log_sha256":file_sha(path)}
        print(f"{label}: PASS log_sha256={receipts[label]['log_sha256']}",flush=True)
        return text
    head,tree=source_proof(args.input_sha)
    base=scope/"A-source";stock=read_git_tree(PARENT)
    need(len(stock)==1488 and tree_hash(stock)==BASE_TREE,"base full tree")
    base_entries=extract(PARENT,base,stock)
    candidate=scope/"B-source";shutil.copytree(base,candidate)
    run("check-product-patch",["git","apply","--check",HERE/"product.patch"],candidate,30)
    run("apply-product-patch",["git","apply",HERE/"product.patch"],candidate,30)
    candidate_entries=leaves(candidate)
    need(len(candidate_entries)==1488 and tree_hash(candidate_entries)==PRODUCT_TREE,"candidate full tree")
    need({k for k in base_entries if base_entries[k]!=candidate_entries[k]}==set(NAMES),"unexpected product file scope")
    for name in NAMES:need((ROOT/name).read_bytes()==(candidate/name).read_bytes(),"HEAD candidate product mismatch")
    gcc,gcc_proof=cxx_driver("g++")
    clang,clang_proof=cxx_driver("clang++")
    def compile_db(src,build,mode,friend=False):
        run(f"{build.name}-configured-abi",[sys.executable,HERE/"verify_compile_abi.py",src,build,"--mode",mode,*(["--friend"] if friend else [])],limit=30)
        normal={}
        for e in json.loads((build/"compile_commands.json").read_text()):
            name=Path(e["file"]).resolve().relative_to(src).as_posix()
            argv=e.get("arguments") or shlex.split(e["command"])
            argv=[x.replace(str(src),"<source>").replace(str(build),"<build>") for x in argv]
            if name=="src/cli/main.cpp":
                need(argv.count("-D"+FIXED+"=1")==1,"fixed delta-on CLI macro")
            else:need(not any(FIXED in x for x in argv),"fixed macro outside CLI TU")
            if mode=="on" and name in ("src/storage/storage.cpp","tests-private/posting_degree.cpp"):
                need(argv.count("-D"+MACRO+"=1")==1,"one expected source-local macro")
                argv.remove("-D"+MACRO+"=1")
            else:need(not any(MACRO in x for x in argv),"macro outside allowed TU")
            normal[name]=argv
        need(len(normal)==27+(2 if friend else 0),"configured scope")
        return normal
    def identity(src,build,friend=False):
        actual={p.relative_to(build).as_posix() for p in build.rglob("*.o")}
        allowed={f"CMakeFiles/triplebit_core.dir/{k}.o" for k in CORE}|{"CMakeFiles/triplebit.dir/src/cli/main.cpp.o"}
        if friend:allowed|={f"CMakeFiles/{target}.dir/{name}.o" for target,name in FIXTURES.items()}
        # Ignore only CMake's exact compiler-ID probe object if generated.
        extra=actual-allowed
        need(all(x.startswith("CMakeFiles/") and "/CompilerIdCXX/" in x for x in extra) and allowed<=actual,"unexpected built object inventory")
        for name,target in BENCH.items():
            need(not (build/target).exists() and not (build/f"CMakeFiles/{target}.dir/{name}.o").exists(),"excluded target was built")
        archive=build/"libtriplebit_core.a"
        members=checked(["ar","t",archive],cwd=build).decode().splitlines()
        need(members==[Path(k).name+".o" for k in CORE],"exact core archive members/order")
        obj_hash={}
        for name,member in zip(CORE,members):
            obj=build/f"CMakeFiles/triplebit_core.dir/{name}.o"
            obj_hash[name]=file_sha(obj)
            need(sha(checked(["ar","p",archive,member],cwd=build))==obj_hash[name],"archive object bytes differ")
        links={}
        for target in ["triplebit"]+(list(FIXTURES) if friend else []):
            link=build/f"CMakeFiles/{target}.dir/link.txt";tokens=shlex.split(link.read_text())
            target_obj=f"CMakeFiles/{target}.dir/"+("src/cli/main.cpp.o" if target=="triplebit" else FIXTURES[target]+".o")
            resolved=lambda x:(build/x).resolve()
            need(sum(resolved(x)==(build/target_obj).resolve() for x in tokens)==1 and
                 sum(resolved(x)==archive.resolve() for x in tokens)==1,"wrong target link object/core")
            need(tokens.count("-o")==1 and resolved(tokens[tokens.index("-o")+1])==(build/target).resolve(),"wrong target output")
            need(not any(x.endswith(".o") and resolved(x)!=(build/target_obj).resolve() for x in tokens),"foreign link object")
            links[target]=[x.replace(str(src),"<source>").replace(str(build),"<build>") for x in tokens]
        return {"core_sha256":file_sha(archive),"core_size":archive.stat().st_size,"core_members":members,
                "objects":obj_hash,"link_tokens":links}
    def build_one(src,name,mode,compiler,friend=False):
        build=scope/(name+"-build")
        flags=""
        linker=""
        if friend:flags+=" -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer";linker="-fsanitize=address,undefined"
        run(name+"-configure",["cmake","-G","Unix Makefiles","-S",src,"-B",build,
            "-DCMAKE_BUILD_TYPE="+("Debug" if friend else "Release"),"-DBUILD_TESTING=OFF","-DTRIPLEBIT_INSTALL_MEMORY_EXPLORER=OFF",
            "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON","-DCMAKE_CXX_COMPILER="+str(compiler),
            "-DCMAKE_CXX_FLAGS="+flags.strip(),"-DCMAKE_EXE_LINKER_FLAGS="+linker,"-DCMAKE_CXX_COMPILER_LAUNCHER="],limit=60)
        db=compile_db(src,build,mode,friend)
        prove_cmake_driver(build,compiler,["triplebit"]+(list(FIXTURES) if friend else []))
        run(name+"-build",["cmake","--build",build,"--parallel","2","--target","triplebit",*(list(FIXTURES) if friend else [])],limit=420)
        return build,db,identity(src,build,friend)
    def build_source(label,mode,friend=False):
        src=scope/(label+"-source");shutil.copytree(candidate,src)
        if friend:
            run(label+"-overlay-check",["git","apply","--check",HERE/"friend-only.patch"],src,30)
            run(label+"-overlay",["git","apply",HERE/"friend-only.patch"],src,30)
            (src/"tests-private").mkdir()
            for name in FIXTURES.values():
                shutil.copyfile(HERE/Path(name).name,src/name)
            with (src/"CMakeLists.txt").open("ab") as f:f.write(b"\n"+(HERE/"friend-target.cmake").read_bytes())
        with (src/"CMakeLists.txt").open("a") as f:
            f.write('\nset_source_files_properties(src/cli/main.cpp PROPERTIES COMPILE_DEFINITIONS "'+FIXED+'=1")\n')
            if mode=="on":
                f.write('set_source_files_properties(src/storage/storage.cpp PROPERTIES COMPILE_DEFINITIONS "'+MACRO+'=1")\n')
                if friend:f.write('set_source_files_properties(tests-private/posting_degree.cpp PROPERTIES COMPILE_DEFINITIONS "'+MACRO+'=1")\n')
        return src,leaves(src)
    aa,aae=build_source("product-off","off");ba,bae=build_source("product-on","on")
    a,adb,ap=build_one(aa,"off","off",gcc)
    b,bdb,bp=build_one(ba,"on","on",gcc)
    product_link_macro=compare_controls("release",adb,bdb,ap["link_tokens"],bp["link_tokens"])
    need(leaves(aa)==aae and leaves(ba)==bae,"product source modified by build")
    ab=a/"triplebit";bb=b/"triplebit"
    protocol_logs={}
    for label,binary in [("off-protocol",ab),("on-protocol",bb)]:
        scratch=scope/label;scratch.mkdir()
        env={**os.environ,"TMPDIR":str(scratch)}
        protocol_logs[label]=run(label,[sys.executable,HERE/"protocol.py",binary],limit=180,env=env)
        need(not list(scratch.iterdir()),"volatile test scratch not cleaned")
    def normalized(text):
        # Same exact semantic normalization as the previous independently
        # qualified delta pair. Both tests already prove blank-node structure.
        records=[json.loads(line) for line in text.splitlines()]
        need(records[-1]=={"event":"complete","pass_":True},"protocol not complete")
        blank=0
        for rec in records:
            if rec["event"]=="ready":del rec["epoch"]
            elif rec["event"]=="frame":
                del rec["elapsed_ms"]
                if (rec["kind"],rec["version"],rec["type"])==("Q",4,"text/tab-separated-values"):
                    del rec["sha256"];del rec["bytes"];blank+=1
        need(blank==1,"unexpected blank trace scope")
        return records
    need(normalized(protocol_logs["off-protocol"])==normalized(protocol_logs["on-protocol"]),"protocol semantic trace mismatch")
    print("exact paired protocol semantics (only epoch/timing/blank labels normalized)",flush=True)
    run("product-durable-pair",[sys.executable,HERE/"durable_pair.py",ab,bb],limit=150,env={**os.environ,"TMPDIR":str(scope)})
    fa,fae=build_source("friend-off","off",True)
    fb,fbe=build_source("friend-on","on",True)
    a2,ad2,ap2=build_one(fa,"friend-off","off",clang,True)
    b2,bd2,bp2=build_one(fb,"friend-on","on",clang,True)
    friend_link_macro=compare_controls("sanitizer",ad2,bd2,ap2["link_tokens"],bp2["link_tokens"])
    need(leaves(fa)==fae and leaves(fb)==fbe,"friend source modified by build")
    env={**os.environ,"ASAN_OPTIONS":"detect_leaks=1:halt_on_error=1:abort_on_error=1","UBSAN_OPTIONS":"halt_on_error=1:print_stacktrace=1","TMPDIR":str(scope)}
    def friend_run(label,build,target,mode,ready,pass_line):
        result=run(label,[sys.executable,HERE/"strict_friend_guard.py",build/target,mode],limit=125,env=env)
        need(ready+"\n"+pass_line+"\n" in result and "positively_bound_owner_reaped_tracer=1" in result and "observer_authorized_exit=1" in result,"missing strict actual sanitizer proof")
    for mode,build in [("off",a2),("on",b2)]:
        friend_run(mode+"-caps",build,"delta_caps_fixture","caps",
                   "READY posting-delta-test-v1","PASS exact posting delta caps, reseal, SO/OS, stage/fallback, pinned, blank, numeric and errors")
        friend_run(mode+"-degree",build,"delta_degree_fixture","degree",
                   "READY posting-degree-test-v1","PASS exact degree-only posting, buffers, generic fallback and invariants")
    need(leaves(base)==base_entries and leaves(candidate)==candidate_entries and leaves(aa)==aae and leaves(ba)==bae and leaves(fa)==fae and leaves(fb)==fbe,"source modified by tests")
    need(not checked(["git","status","--porcelain","--untracked-files=no"]),"tracked source changed")
    need(time.monotonic()<deadline,"overall validation wall limit")
    output.mkdir(mode=0o700)
    files={}
    for name,path in [("triplebit-posting-degree-off",ab),("triplebit-posting-degree-on",bb)]:
        size=path.stat().st_size;need(0<size<=16*MIB,"artifact size bound")
        data=path.read_bytes();need(data[:6]==b"\x7fELF\x02\x01" and data[18:20]==b">\0","expected ELF64 x86-64")
        dest=output/name;dest.write_bytes(data);dest.chmod(0o700)
        files[name]={"sha256":file_sha(dest),"size":size}
    proof={"kind":"posting-degree-c659-v1","source":head,"tree":tree,"parent":PARENT,"baseline_commit":PARENT,
           "base_tree":BASE_TREE,"candidate_product_tree":PRODUCT_TREE,"input_manifest_sha256":args.input_sha,
           "macro_off_core":ap,"macro_on_core":bp,"friend_off_core":ap2,"friend_on_core":bp2,
           "compiler":gcc_proof,"sanitizer_compiler":clang_proof,
           "compile_db_equal_after_exact_macro_and_path_normalization":True,"link_macro_operand_counts":{"product":product_link_macro,"friend":friend_link_macro},"other_link_tokens_exact":True,"configured_product_tus":27,"configured_friend_tus":29,
           "built_core_tus_each":21,"same_candidate_source_macro_off_on":True,
           "strict_friend_modes":4,"fixed_cli_delta_macro":FIXED+"=1","exact_normalized_protocol_pair":True,"functional_checks":receipts,"performance_benchmark_executed":False,"files":files}
    (output/"manifest.json").write_text(json.dumps(proof,sort_keys=True,indent=2)+"\n")
    (output/"SHA256SUMS").write_text("".join(f"{file_sha(output/n)}  {n}\n" for n in [*files,"manifest.json"]))
    print("PASS posting-degree exact prior-delta-on controls and strict cap/degree plus product durable qualification; no performance benchmark")
if __name__=="__main__":main()
