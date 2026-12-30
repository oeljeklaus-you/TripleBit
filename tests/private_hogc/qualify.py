"""Exact isolated HOGC focused native correctness and work receipts, no timing."""
import argparse, hashlib, io, json, os, pathlib, re, shlex, shutil, subprocess, tarfile, tempfile
P=pathlib.Path
BASE="c488ccf8c06819e51d739878225f368909c0ad56"
TREE="109d22dd74be764bb604a05f738b98ec49ecacb1"
BRANCH="validation/hogc-focused-linux-20261230"
TEST="tests/private_hogc/oracle.cpp"
CHECK="tests/private_hogc/qualify.py"
INPUT="tests/private_hogc/inputs.json"
WORKFLOW=".github/workflows/hogc-focused-linux.yml"
OLD={"src/storage/graph.hpp":"597cec6b4f2e830e7920150bee26806b444e2dd9",
     "src/storage/storage.cpp":"53b7a5ec5a3d52245b5b4560a3bad394d9118c8d",
     "src/query/algebra.cpp":"75e0698d0219202fc8224f30b7c150a4bb46d258"}
NEW={"src/query/algebra.cpp":"17fc515abce4b5f178d692a08b75638d2b9f3b13","src/storage/graph.hpp":"8f8adb9c0dd2b65b01c2c8c95e99d5dd270369fa","src/storage/storage.cpp":"c20701d1150f66d969a520f6983189f5bbfe1f34"}
FILES=set(OLD)|{TEST,CHECK,INPUT,WORKFLOW,".github/workflows/ci.yml"}
MACRO="-DTRIPLEBIT_PRIVATE_HEADER_GROUP_COUNT=1"
DIAG="-DTRIPLEBIT_PRIVATE_HOGC_DIAGNOSTICS=1"
MAX=["-DTRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY=1",
     "-DTRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA=1",
     "-DTRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION=1"]
# name, distinct graph rows, exact output groups, trial status, headers,
# decoded, folded, trial groups, bounded lexical fallback, admitted groups
CASES=[
 ("single8k",8192,1,6,8,0,8192,1,0,1),
 ("single64k",65536,1,6,64,0,65536,1,0,1),
 ("aligned32",32768,32,6,32,0,32768,32,0,32),
 ("mixed2",14340,3,6,15,2048,12292,3,0,3),
 ("mixed3",11267,4,3,4,0,0,0,0,0),
 ("late-mixed",33795,33,3,33,0,0,0,0,0),
 ("group-cap",8262,71,5,9,64,8192,64,0,0),
 ("sparse",8192,8192,3,3,0,0,0,0,0),
 ("tiny",1024,1,1,0,0,0,0,0,0),
 ("density",7169,1,4,8,0,0,0,0,0),
 ("huge",65537,1,1,0,0,0,0,0,0),
 ("partial-tail",8193,2,6,9,0,8193,2,0,2),
 ("lex-budget",8193,2,6,9,0,8193,2,1,0),
]
MIB=1048576
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def read(path,n=32*MIB):
    need(path.is_file() and not path.is_symlink() and path.stat().st_size<=n,"bounded regular file")
    b=path.read_bytes();need(len(b)==path.stat().st_size,"stable file size");return b
def run(args,cwd,timeout=120,env=None):
    r=subprocess.run(list(map(str,args)),cwd=cwd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout,env=env)
    need(r.returncode==0 and len(r.stdout)+len(r.stderr)<=32*MIB,
         "failed "+str(args[:3])+" stderr="+repr(r.stderr[-8192:])+" stdout="+repr(r.stdout[-8192:]))
    return r.stdout,r.stderr
def git(root,*a):return run(["git",*a],root)[0]
def tree(root,rev):
    out={}
    for r in git(root,"ls-tree","-rz","--full-tree",rev).split(b"\0"):
        if not r:continue
        meta,raw=r.split(b"\t",1);mode,kind,oid=meta.decode().split();p=raw.decode()
        need(kind=="blob" and mode in ("100644","100755") and p not in out,"exact regular tree leaves")
        out[p]=(mode,oid)
    return out
def export(root,src,rev,leaves):
    seen=set()
    with tarfile.open(fileobj=io.BytesIO(git(root,"archive","--format=tar",rev)),mode="r:") as t:
        for e in t:
            if e.isdir():continue
            q=P(e.name)
            need(e.isfile() and not q.is_absolute() and ".." not in q.parts and e.name in leaves and e.name not in seen and e.size<=32*MIB,"safe exact archive")
            f=t.extractfile(e);need(f is not None,"regular source file");b=f.read()
            need(len(b)==e.size and blob(b)==leaves[e.name][1],"exact archive bytes")
            p=src/q;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b);p.chmod(0o755 if leaves[e.name][0]=="100755" else 0o644);seen.add(e.name)
    need(seen==set(leaves),"all exact source files exported")
def receipt(raw,mode):
    lines=raw.decode("ascii").splitlines();diag=mode in ("on_diag","max_diag")
    expect=[];rows=[];work=[]
    for orientation in ("SO","OS"):
        for label,graph,groups,status,h,d,f,g,b,e in CASES:
            if diag:
                expect.append(" ".join(map(str,["HOGC_WORK",label,orientation,status,h,d,f,g,b,e])))
                work.append(dict(label=label,orientation=orientation,status=status,headers=h,decoded=d,folded=f,trial_groups=g,budget_fallback=b,emitted=e))
            expect.append(f"HOGC_CASE {label} {orientation} {graph} {groups}")
            rows.append(dict(label=label,orientation=orientation,graph_rows=graph,group_rows=groups))
    if diag:expect.append("HOGC_CANCEL PASS 2 checkpoints")
    expect.extend([f"HOGC_MODE {mode.upper()}","HOGC_ORACLE PASS 26 fixtures 26 controls"])
    need(lines==expect,"complete exact native lexical/work/cancel receipts")
    return dict(mode=mode,fixtures=rows,work=work,controls=26,diagnostic_cancel=2 if diag else 0)
def mode_build(src,build,mode,compiler,san=False):
    macros=[] if mode=="off" else [MACRO]
    if mode in ("on_diag","max_diag"):macros.append(DIAG)
    if mode=="max_diag":macros.extend(MAX)
    flags=" ".join(macros+(["-O1","-g","-fsanitize=address,undefined","-fno-omit-frame-pointer"] if san else []))
    kind="Debug" if san else "Release"
    run(["cmake","-S",src,"-B",build,"-G","Unix Makefiles",f"-DCMAKE_BUILD_TYPE:STRING={kind}",
         "-DBUILD_TESTING:BOOL=OFF","-DTRIPLEBIT_INSTALL_MEMORY_EXPLORER:BOOL=OFF","-DCMAKE_EXPORT_COMPILE_COMMANDS:BOOL=ON",
         f"-DCMAKE_CXX_COMPILER:FILEPATH={compiler}",f"-DCMAKE_CXX_FLAGS:STRING={flags}","-DCMAKE_CXX_COMPILER_LAUNCHER:STRING="],src)
    cache=read(build/"CMakeCache.txt").decode().splitlines()
    need(f"CMAKE_CXX_FLAGS:STRING={flags}" in cache and f"CMAKE_BUILD_TYPE:STRING={kind}" in cache and "BUILD_TESTING:BOOL=OFF" in cache,"exact uniform feature and sanitizer flags")
    db=json.loads(read(build/"compile_commands.json"));shown=set()
    for e in db:
        n=P(e["file"]).resolve(strict=True).relative_to(src).as_posix()
        tokens=e.get("arguments") or shlex.split(e["command"])
        need([x for x in tokens if "TRIPLEBIT_PRIVATE_" in x]==macros,"uniform exact header/product/counter macros")
        need(n not in shown,"one compile command per translation unit");shown.add(n)
        for f in ("-fsanitize=address,undefined","-fno-omit-frame-pointer"):
            need((f in tokens)==san,"uniform sanitizer mode")
    need({TEST,"src/storage/storage.cpp","src/storage/scan.cpp","src/storage/snapshot.cpp","src/query/algebra.cpp","src/query/execution.cpp","tests/frozen_dictionary.cpp"}<=shown,"all exact product and helper TUs")
    need(blob(read(src/"src/storage/graph.hpp"))==NEW["src/storage/graph.hpp"],"exact pinned header, not standalone TU")
    targets=["hogc_oracle"]+(["hogc_frozen_regression"] if mode=="max_diag" else [])
    run(["cmake","--build",build,"--parallel","2","--target",*targets],build,timeout=1200)
    env=dict(os.environ)
    if san:env.update(ASAN_OPTIONS="detect_leaks=1:halt_on_error=1:abort_on_error=1",UBSAN_OPTIONS="halt_on_error=1:print_stacktrace=1")
    raw,err=run([build/"hogc_oracle"],build,timeout=900,env=env);need(not err,"empty actual native/sanitizer stderr")
    out=receipt(raw,mode)
    if mode=="max_diag":
        extra,err=run([build/"hogc_frozen_regression"],build,timeout=300,env=env)
        need(extra==b"PASS frozen dictionary threshold, exact retained generations, novel fallback, blank, endpoint delta, block pair and durable roundtrip\n" and not err,"actual existing max B1/P1/Frozen regression")
        print("HOGC_MAX_FROZEN_REGRESSION "+extra.decode().strip(),flush=True)
    print("HOGC_ACTUAL_PRODUCT",mode,"san" if san else "release","uniform",len(shown),"TUs",json.dumps(out,separators=(",",":")),flush=True)
    return out
def main():
    p=argparse.ArgumentParser();p.add_argument("--manifest-sha256",required=True);p.add_argument("--task",choices=("pair","san","max"),required=True);a=p.parse_args()
    root=P.cwd().resolve();head=git(root,"rev-parse","HEAD").decode().strip()
    need(os.environ.get("GITHUB_REF")=="refs/heads/"+BRANCH and os.environ.get("GITHUB_SHA")==head and
         os.environ.get("GITHUB_EVENT_NAME")=="push" and os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and
         os.environ.get("RUNNER_OS")=="Linux","exact first-attempt isolated branch")
    need(git(root,"rev-list","--parents","-n1",head).decode().split()==[head,BASE] and git(root,"rev-parse",BASE+"^{tree}").decode().strip()==TREE,"exact sole parent")
    old=tree(root,BASE);new=tree(root,head);change={n for n in old.keys()|new.keys() if old.get(n)!=new.get(n)}
    need(change==FILES and all(old[n][1]==h for n,h in OLD.items()) and all(new[n][1]==h for n,h in NEW.items()),"only exact product and validation files")
    ci=git(root,"show",BASE+":.github/workflows/ci.yml")
    need(read(root/".github/workflows/ci.yml")==ci.replace(b"  push:\n",f"  push:\n    branches-ignore: [{BRANCH}]\n".encode(),1),"ordinary branch exclusion only")
    need(not git(root,"status","--porcelain","--untracked-files=all"),"clean exact checkout")
    manifest=read(root/INPUT);need(sha(manifest)==a.manifest_sha256,"exact nested pins")
    m=json.loads(manifest)
    need(set(m)=={"files","fixtures","controls"} and m["fixtures"]==26 and m["controls"]==26 and set(m["files"])==set(NEW)|{TEST,CHECK},"exact nested input inventory")
    for n,h in m["files"].items():need(sha(read(root/n))==h and blob(read(root/n))==new[n][1],"pinned payload")
    compiler=P(shutil.which("c++") or "").resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="hogc-focused-",dir=P(os.environ["RUNNER_TEMP"])) as td:
        work=P(td).resolve();src=work/"source";src.mkdir();export(root,src,head,new)
        original=read(src/"CMakeLists.txt")
        fragment=f'\nadd_executable(hogc_oracle {TEST})\ntarget_include_directories(hogc_oracle PRIVATE "${{CMAKE_CURRENT_SOURCE_DIR}}/src")\ntarget_link_libraries(hogc_oracle PRIVATE triplebit_core OpenSSL::Crypto)\n'.encode()
        fragment+=b'\nadd_executable(hogc_frozen_regression tests/frozen_dictionary.cpp)\ntarget_include_directories(hogc_frozen_regression PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")\ntarget_link_libraries(hogc_frozen_regression PRIVATE triplebit_core OpenSSL::Crypto)\n'
        (src/"CMakeLists.txt").write_bytes(original+fragment)
        modes=("off","on","on_diag") if a.task=="pair" else ("on_diag",) if a.task=="san" else ("max_diag",)
        recs={mode:mode_build(src,work/mode,mode,compiler,a.task=="san") for mode in modes}
        if a.task=="pair":
            need(recs["off"]["fixtures"]==recs["on"]["fixtures"]==recs["on_diag"]["fixtures"] and len(recs["on_diag"]["work"])==26,"actual matched independent lexical proof")
        need(read(src/"CMakeLists.txt")==original+fragment,"exact ephemeral CMake only")
        for n,(_,oid) in new.items():
            need(blob(original if n=="CMakeLists.txt" else read(src/n))==oid,"unchanged exact exported source")
    print("HOGC_FOCUSED_CORRECTNESS PASS 26 fixtures 26 controls per mode, timing_executed=false",flush=True)
if __name__=="__main__":main()
