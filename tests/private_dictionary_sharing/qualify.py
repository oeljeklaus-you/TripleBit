"""Independent branch-only S2 build and functional qualification. No timed workload."""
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
PREVIOUS="8222f9478b1a0b2d7195dfa8e8738c0cc8971667"
PREVIOUS_TREE="ad716a03c639b04479a6264ba806d3c3d946fefc"
FIRST_FAILED="cc8c8f7ff9638164b9b384774102101e266dff41"
FIRST_FAILED_TREE="87334d0eeff43f2bf29cde9e1b45e883ba1a22fd"
BASE_TREE="e5b4f93474c3ae36ff1c90fa969428acd4b6fa9a"
PRODUCT_TREE="49f595d86fb1c3d2f5930e5ed9aea836ffa2e42a"
BRANCH="refs/heads/validation/s2-dictionary-sharing-20261228"
MACRO="TRIPLEBIT_EXPERIMENTAL_M0_DICTIONARY_SHARING"
NAMES=["src/storage/graph.hpp","src/storage/storage.cpp","src/storage/snapshot.cpp",
       "src/storage/memory_session.hpp","src/cli/main.cpp"]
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
    need([x.decode().split()[1] for x in headers if x.startswith(b"parent ")]==[PREVIOUS],"wrong correction parent")
    previous=checked(["git","cat-file","-p",PREVIOUS]).split(b"\n\n",1)[0].splitlines()
    need([x.decode().split()[1] for x in previous if x.startswith(b"parent ")]==[FIRST_FAILED],"wrong first proof correction sole parent")
    first=checked(["git","cat-file","-p",FIRST_FAILED]).split(b"\n\n",1)[0].splitlines()
    need([x.decode().split()[1] for x in first if x.startswith(b"parent ")]==[PARENT],"wrong original sole parent")
    need(checked(["git","rev-parse",FIRST_FAILED+"^{tree}"]).decode().strip()==FIRST_FAILED_TREE,"first failed candidate tree")
    need(checked(["git","rev-parse",PREVIOUS+"^{tree}"]).decode().strip()==PREVIOUS_TREE,"previous failed candidate tree")
    need(set(checked(["git","diff","--name-only",PREVIOUS,head]).decode().splitlines())=={"tests/private_dictionary_sharing/qualify.py","tests/private_dictionary_sharing/inputs.json",".github/workflows/ci.yml"},"unexpected proof correction scope")
    need(not checked(["git","status","--porcelain","--untracked-files=no"]),"dirty tracked sources")
    manifest=HERE/"inputs.json";need(file_sha(manifest)==expected_sha,"input manifest digest")
    pins=json.loads(manifest.read_text());need(pins["parent"]==PARENT and pins["base_tree"]==BASE_TREE and pins["product_tree"]==PRODUCT_TREE and pins["correction_parent"]==PREVIOUS and pins["previous_failed_tree"]==PREVIOUS_TREE and pins["first_failed_parent"]==FIRST_FAILED and pins["first_failed_tree"]==FIRST_FAILED_TREE,"input manifest identity")
    for name,e in pins["files"].items():
        p=ROOT/name;need(p.is_file() and not p.is_symlink() and p.stat().st_size==e["size"] and file_sha(p)==e["sha256"] and git_hash("blob",p.read_bytes())==e["blob"],"input drift: "+name)
    need(set(checked(["git","diff","--name-only",PARENT,head]).decode().splitlines())==set(pins["changes"]),"unexpected changed source path")
    need(checked(["git","rev-parse",PARENT+"^{tree}"]).decode().strip()==BASE_TREE,"parent tree")
    return head,checked(["git","rev-parse","HEAD^{tree}"]).decode().strip()

def link_for_comparison(tokens, mode):
    # CMake's global CXX_FLAGS may be copied to the compiler-driver link line.
    # Only the one exact compile-definition operand is permitted as a known
    # difference; every other flag and positional operand remains exact.
    marker="-D"+MACRO+"=1"
    hits=[x for x in tokens if MACRO in x]
    if mode=="off":
        need(not hits,"unexpected dictionary macro in stock link")
    else:
        need(mode=="on" and hits in ([],[marker]),"unexpected dictionary macro spelling/multiplicity in candidate link")
    result=list(tokens)
    if hits:result.remove(marker)
    return result,len(hits)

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
    scope=Path(tempfile.mkdtemp(prefix="triplebit-s2-",dir=run_temp));logs=scope/"logs";logs.mkdir()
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
    run("check-product-patch",["git","apply","--check",HERE/"dictionary-sharing.patch"],candidate,30)
    run("apply-product-patch",["git","apply",HERE/"dictionary-sharing.patch"],candidate,30)
    candidate_entries=leaves(candidate)
    need(len(candidate_entries)==1488 and tree_hash(candidate_entries)==PRODUCT_TREE,"candidate full tree")
    need({k for k in base_entries if base_entries[k]!=candidate_entries[k]}==set(NAMES),"five product files only")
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
            if mode=="on":
                need(argv.count("-D"+MACRO+"=1")==1,"one expected dictionary ABI flag")
                argv.remove("-D"+MACRO+"=1")
            normal[name]=argv
        need(len(normal)==27+(1 if friend else 0),"configured scope")
        return normal
    def identity(src,build,friend=False):
        actual={p.relative_to(build).as_posix() for p in build.rglob("*.o")}
        allowed={f"CMakeFiles/triplebit_core.dir/{k}.o" for k in CORE}|{"CMakeFiles/triplebit.dir/src/cli/main.cpp.o"}
        if friend:allowed.add("CMakeFiles/s2_dictionary_fixture.dir/tests-private/dictionary_sharing.cpp.o")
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
        for target in ["triplebit"]+(["s2_dictionary_fixture"] if friend else []):
            link=build/f"CMakeFiles/{target}.dir/link.txt";tokens=shlex.split(link.read_text())
            target_obj=f"CMakeFiles/{target}.dir/"+("src/cli/main.cpp.o" if target=="triplebit" else "tests-private/dictionary_sharing.cpp.o")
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
        flags=(" -D"+MACRO+"=1") if mode=="on" else ""
        linker=""
        if friend:flags+=" -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer";linker="-fsanitize=address,undefined"
        run(name+"-configure",["cmake","-G","Unix Makefiles","-S",src,"-B",build,
            "-DCMAKE_BUILD_TYPE="+("Debug" if friend else "Release"),"-DBUILD_TESTING=OFF","-DTRIPLEBIT_INSTALL_MEMORY_EXPLORER=OFF",
            "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON","-DCMAKE_CXX_COMPILER="+str(compiler),
            "-DCMAKE_CXX_FLAGS="+flags.strip(),"-DCMAKE_EXE_LINKER_FLAGS="+linker,"-DCMAKE_CXX_COMPILER_LAUNCHER="],limit=60)
        db=compile_db(src,build,mode,friend)
        prove_cmake_driver(build,compiler,["triplebit"]+(["s2_dictionary_fixture"] if friend else []))
        run(name+"-build",["cmake","--build",build,"--parallel","2","--target","triplebit",*(["s2_dictionary_fixture"] if friend else [])],limit=420)
        return build,db,identity(src,build,friend)
    # Four independent build trees; no ABI mixing or artifact reuse.
    a,adb,ap=build_one(base,"stock","off",gcc)
    b,bdb,bp=build_one(candidate,"candidate","on",gcc)
    product_link_macro=compare_controls("release",adb,bdb,ap["link_tokens"],bp["link_tokens"])
    need(leaves(base)==base_entries and leaves(candidate)==candidate_entries,"product source modified by build")
    ab=a/"triplebit";bb=b/"triplebit"
    for label,binary,extra in [("stock-protocol",ab,[]),("candidate-inline-protocol",bb,[]),("candidate-shared-protocol",bb,["--shared"])]:
        scratch=scope/label;scratch.mkdir()
        env={**os.environ,"TMPDIR":str(scratch)}
        run(label,[sys.executable,HERE/"protocol.py",binary,*extra],limit=180,env=env)
        need(not list(scratch.iterdir()),"volatile test scratch not cleaned")
    refused=subprocess.run([str(ab),"memory-session","--address-space-mib","256","--timeout-ms","5000","--experimental-dictionary-sharing"],
                           input=b"",capture_output=True,timeout=12,cwd=scope)
    need(refused.returncode!=0 and b"READY" not in refused.stdout and b"memory-session requires" in refused.stderr,"stock accepted opt-in")
    run("product-durable-pair",[sys.executable,HERE/"durable_pair.py",ab,bb],limit=150,env={**os.environ,"TMPDIR":str(scope)})
    def friend_copy(src,label,overlay):
        dst=scope/(label+"-source");shutil.copytree(src,dst)
        run(label+"-overlay-check",["git","apply","--check",HERE/overlay],dst,30)
        run(label+"-overlay",["git","apply",HERE/overlay],dst,30)
        (dst/"tests-private").mkdir();shutil.copyfile(HERE/"dictionary_sharing.cpp",dst/"tests-private/dictionary_sharing.cpp")
        with (dst/"CMakeLists.txt").open("ab") as f:f.write(b"\n"+(HERE/"friend-target.cmake").read_bytes())
        return dst
    fa=friend_copy(base,"friend-stock","stock-test-overlay.patch")
    fb=friend_copy(candidate,"friend-candidate","candidate-test-overlay.patch")
    a2,ad2,ap2=build_one(fa,"friend-stock","off",clang,True)
    b2,bd2,bp2=build_one(fb,"friend-candidate","on",clang,True)
    friend_link_macro=compare_controls("sanitizer",ad2,bd2,ap2["link_tokens"],bp2["link_tokens"])
    env={**os.environ,"ASAN_OPTIONS":"detect_leaks=1:halt_on_error=1:abort_on_error=1","UBSAN_OPTIONS":"halt_on_error=1:print_stacktrace=1","TMPDIR":str(scope)}
    def friend_run(label,build,mode,folder=None):
        result=run(label,[sys.executable,HERE/"strict_friend_guard.py",build/"s2_dictionary_fixture",mode,*([folder] if folder else [])],limit=125,env=env)
        need("READY dictionary-sharing-test-v1\nPASS "+mode+"\n" in result and "positively_bound_owner_reaped_tracer=1" in result,"missing strict actual sanitizer proof")
    friend_run("stock-inline-friend",a2,"inline")
    friend_run("candidate-inline-friend",b2,"inline")
    friend_run("candidate-shared-friend",b2,"share")
    for i,(writer,reader) in enumerate(((a2,b2),(b2,a2))):
        data=scope/f"friend-durable-{i}";data.mkdir()
        for j,(binary,mode) in enumerate(((writer,"seed"),(reader,"read-seed"),(reader,"wal"),(writer,"read-wal-close"),(reader,"read-restored"))):
            friend_run(f"friend-durable-{i}-{j}",binary,mode,data)
    need(leaves(base)==base_entries and leaves(candidate)==candidate_entries,"source modified by tests")
    need(not checked(["git","status","--porcelain","--untracked-files=no"]),"tracked source changed")
    need(time.monotonic()<deadline,"overall validation wall limit")
    output.mkdir(mode=0o700)
    files={}
    for name,path in [("triplebit-stock-c659",ab),("triplebit-dictionary-candidate",bb)]:
        size=path.stat().st_size;need(0<size<=16*MIB,"artifact size bound")
        data=path.read_bytes();need(data[:6]==b"\x7fELF\x02\x01" and data[18:20]==b">\0","expected ELF64 x86-64")
        dest=output/name;dest.write_bytes(data);dest.chmod(0o700)
        files[name]={"sha256":file_sha(dest),"size":size}
    proof={"kind":"s2-dictionary-sharing-c659-v1","source":head,"tree":tree,"parent":PREVIOUS,"baseline_commit":PARENT,
           "stock_tree":BASE_TREE,"candidate_product_tree":PRODUCT_TREE,"previous_failed_candidate":PREVIOUS,"previous_failed_tree":PREVIOUS_TREE,"first_failed_candidate":FIRST_FAILED,"first_failed_tree":FIRST_FAILED_TREE,"input_manifest_sha256":args.input_sha,
           "stock_core":ap,"candidate_core":bp,"friend_stock_core":ap2,"friend_candidate_core":bp2,
           "compiler":gcc_proof,"sanitizer_compiler":clang_proof,
           "compile_db_equal_after_exact_macro_and_path_normalization":True,"link_macro_operand_counts":{"product":product_link_macro,"friend":friend_link_macro},"other_link_tokens_exact":True,"configured_product_tus":27,"configured_friend_tus":28,
           "built_core_tus_each":21,"same_candidate_inline_shared_binary":True,"shared_flag":"--experimental-dictionary-sharing",
           "strict_friend_modes":13,"functional_checks":receipts,"performance_benchmark_executed":False,"files":files}
    (output/"manifest.json").write_text(json.dumps(proof,sort_keys=True,indent=2)+"\n")
    (output/"SHA256SUMS").write_text("".join(f"{file_sha(output/n)}  {n}\n" for n in [*files,"manifest.json"]))
    print("PASS S2 exact stock/default/share and strict friend/durable qualification; no performance benchmark")
if __name__=="__main__":main()
