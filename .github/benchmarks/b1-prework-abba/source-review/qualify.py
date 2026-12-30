"""Branch-only B1 unchanged product + pre-work-barrier paired helper; build ONLY."""
import argparse
from contextlib import contextmanager
import hashlib
import io
import json
import os
from pathlib import Path
import shlex
import shutil
import stat
import struct
import subprocess
import sys
import tarfile
import tempfile

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
PREFIX="tests/private_b1_block_pair/"
WORKFLOW=".github/workflows/b1-block-pair-validation.yml"
PARENT="1c937500c0a47107cddea98dbf7bafb86a2f3a6b"
BASE_TREE="05b8a6bf2f61db42254b8cb7415eeef635c61b64"
PRODUCT_TREE="19f48e0e4adb76181facd60469aa3453671a1698"
FROZEN_PRODUCT_TREE="363e798a916b328c53b4e8d3e8c2282c876233ca"
BRANCH="refs/heads/validation/b1-block-pair-prework-20261230"
VALIDATION_PARENT="15e5c979dc1fb4e18b0238903ed5572051a0ef30"
VALIDATION_PARENT_TREE="d10336bf97218502930784edc752587bbcebcce3"
VALIDATION_DELTA={WORKFLOW,PREFIX+"inputs.json",PREFIX+"qualify.py",PREFIX+"w0_writer.cpp"}
OLD_WRITER_SHA="ebef87b17e50e4d8e63e677bd4ce867844bbfd516ba8c176dd2b5bf701874cec"
PREWORK={"protocol":"b1-main-entry-grant-eof-v1","ready_stdout_hex":"42315f574f524b4c4f41445f52454144595f56310a","grant_stdin_hex":"47","stdin_eof_required":True,"before_fixture_graph_seed_and_threads":True,"benchmark_body_receipts":518,"timing_excludes_handshake":True}
COMMON_MACRO="-DTRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY=1"
MACRO="-DTRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION=1"
CHANGED={"src/storage/graph.hpp","src/storage/storage.cpp","src/storage/snapshot.cpp"}
CORE="""src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp
src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp
src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp
src/query/execution.cpp src/query/explore.cpp src/query/parallel/parallel_scan.cpp
src/query/parallel/query_workers.cpp src/storage/storage.cpp src/storage/wal_changes.cpp
src/storage/wal_dictionary.cpp src/storage/scan.cpp src/storage/snapshot.cpp
src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp""".split()
BENCH={"tests/benchmark.cpp","tests/parallel_matrix.cpp","tests/benchmark_vectors.cpp",
       "tests/benchmark_retrieval.cpp","tests/benchmark_eager_metadata_counts.cpp"}
W0="triplebit_w0_concurrent_benchmark"; WRITER="tests/w0_benchmark/writer.cpp"
HEADER="src/storage/memory_graph_set.hpp"
TEST="triplebit_private_b1_block_pair_test"; TESTSRC="tests/b1_block_pair_private.cpp"
FIXSHA="4987a4f8a4d0453d38872ea2f105d2a18e8f9917ec4267ea771085f279a15cfb"
SHORT_DIGESTS=["0f98c90a722982a847c0f1a09fd684d9a44f9957873174e50c81d8db21e29bb7",
               "f3138e86fa7f0ba5ab3e20f90488f604145692b5ead1ffc018e5b79da86c11fc",
               "22e419012619ee5ccf0d384a469dbac248587910f17b26496a064376c03e07ea",
               "af5d3e4b3d778dc73985de8baa4846d8f04855d1ff4860d35be39e520d45c8c4"]
MIB=1024**2
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def sha_bytes(b):return hashlib.sha256(b).hexdigest()
def sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def git_hash(kind,b):return hashlib.sha1(f"{kind} {len(b)}\0".encode()+b).hexdigest()
def pin(b,mode="100644"):
    return {"mode":mode,"blob":git_hash("blob",b),"sha256":sha_bytes(b),"size":len(b)}
def safe_path(path):
    return Path(path).as_posix()==path and not Path(path).is_absolute() and ".." not in Path(path).parts and bool(path)
def check_pin(path,p):
    need(path.is_file() and not path.is_symlink() and 0<path.stat().st_size<=32*MIB,"missing/bounded pinned file")
    mode="100755" if path.stat().st_mode&stat.S_IXUSR else "100644"
    need(pin(path.read_bytes(),mode)==p,"physical pin differs: "+str(path))
def run(args,cwd=ROOT,timeout=180,env=None):
    subprocess.run(list(map(str,args)),cwd=cwd,check=True,timeout=timeout,env=env)
def checked(args,cwd=ROOT,timeout=30,bound=4*MIB):
    b=subprocess.check_output(list(map(str,args)),cwd=cwd,timeout=timeout)
    need(len(b)<=bound,"bounded checked output");return b
def entries(commit):
    out={}
    for row in checked(["git","ls-tree","-rz",commit]).split(b"\0"):
        if not row:continue
        a,n=row.split(b"\t",1);mode,kind,blob=a.decode().split();n=n.decode()
        need(kind=="blob" and mode in ("100644","100755") and safe_path(n) and n not in out,"invalid tree leaf")
        out[n]={"mode":mode,"blob":blob}
    return out
def tree_hash(e):
    root={}
    for name,p in e.items():
        d=root;parts=name.split("/")
        for n in parts[:-1]:d=d.setdefault(n,{})
        d[parts[-1]]=(p["mode"],p["blob"])
    def go(d):
        data=b""
        for n,v in sorted(d.items(),key=lambda x:x[0]+("/" if isinstance(x[1],dict) else "")):
            mode,h=("40000",go(v)) if isinstance(v,dict) else v
            data+=mode.encode()+b" "+n.encode()+b"\0"+bytes.fromhex(h)
        return git_hash("tree",data)
    return go(root)
def leaves(root):
    out={}
    for p in sorted(root.rglob("*")):
        need(not p.is_symlink(),"source symlink")
        if not p.is_file():continue
        n=p.relative_to(root).as_posix();need(safe_path(n) and p.stat().st_size<=32*MIB,"source leaf bound")
        out[n]=pin(p.read_bytes(),"100755" if p.stat().st_mode&stat.S_IXUSR else "100644")
    return out
def thin(e):return {n:{k:p[k] for k in ("mode","blob")} for n,p in e.items()}
def prove_source_unchanged(root,before,phase):
    actual=leaves(root)
    missing=sorted(set(before)-set(actual));added=sorted(set(actual)-set(before))
    changed=sorted(n for n in set(before)&set(actual) if before[n]!=actual[n])
    if missing or added or changed:
        print(json.dumps({"source_proof_phase":phase,"missing_count":len(missing),"added_count":len(added),
                 "changed_count":len(changed),"missing":missing[:32],
                 "added":[{"path":n,"pin":actual[n]} for n in added[:32]],
                 "changed":[{"path":n,"before":before[n],"after":actual[n]} for n in changed[:32]]},
                 sort_keys=True),flush=True)
        raise RuntimeError("exact source inventory changed: "+phase)

@contextmanager
def read_only_source(root):
    # CI test #63 launches pinned offline_batch scripts with python -I.
    # Isolated Python ignores PYTHONDONTWRITEBYTECODE, including inherited
    # env from the parent -E -B drill. Protect the *entire* verified source
    # instead of deleting or ignoring guessed generated-cache files.
    # Only the ephemeral exact extracted source tree is chmod'd. Build and
    # test working/scratch dirs outside it remain writable and unmodified.
    temp=Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
    need(root.resolve(strict=True)==root and root.is_relative_to(temp)
         and root!=temp and os.geteuid()!=0,
         "read-only guard requires owned temporary source and unprivileged CI")
    paths=[root,*root.rglob("*")]
    need(all(not p.is_symlink() and (p.is_dir() or p.is_file()) for p in paths),"unexpected source path type")
    modes=[(p,stat.S_IMODE(p.stat().st_mode)) for p in paths]
    changed=[]
    try:
        # Files and deepest dirs first; preserve every executable/read bit.
        for p,mode in sorted(modes,key=lambda e:len(e[0].parts),reverse=True):
            p.chmod(mode&~0o222);changed.append((p,mode))
        need(all(not os.access(p,os.W_OK) and stat.S_IMODE(p.stat().st_mode)==(mode&~0o222)
                 for p,mode in modes),"read-only source protection not effective")
        yield
    finally:
        # Restore exactly the recorded permission bits for temp cleanup.
        # Do not delete any path or chmod a new/symlinked path after work.
        unrestored=[]
        for p,mode in sorted(changed,key=lambda e:len(e[0].parts)):
            try:
                if p.is_symlink() or not p.is_relative_to(root) or p.resolve(strict=True)!=p:
                    unrestored.append(p.relative_to(root).as_posix());continue
                p.chmod(mode)
            except (OSError,RuntimeError):
                unrestored.append(p.relative_to(root).as_posix())
        need(not unrestored,"source path/mode restore failures: "+repr(unrestored[:32]))

def prework_source_proof(m):
    # Recover the exact prior source by removing the only allowed additions.
    # This proves fixture, seeding, graph setup, worker and timing code unchanged.
    raw=(HERE/"w0_writer.cpp").read_bytes()
    additions=(b"#include <cerrno>\n#include <unistd.h>\n",b"// Source-pinned CI-only pre-work protocol. No graph, fixture or worker exists yet.\n// A zero-length read resolves the POSIX read path without consuming input.\n// The exact READY frame is atomic on a blocking pipe; any partial write fails.\n// The only accepted grant is one ASCII G followed by EOF, before run() begins.\nstatic bool prework_barrier() noexcept {\n  constexpr char ready[]=\"B1_WORKLOAD_READY_V1\\n\";\n  unsigned char grant=0, extra=0;\n  ssize_t k;\n  do{k=::read(STDIN_FILENO,&grant,0);}while(k<0&&errno==EINTR);\n  if(k!=0)return false;\n  do{k=::write(STDOUT_FILENO,ready,sizeof ready-1);}while(k<0&&errno==EINTR);\n  if(k!=static_cast<ssize_t>(sizeof ready-1))return false;\n  do{k=::read(STDIN_FILENO,&grant,1);}while(k<0&&errno==EINTR);\n  if(k!=1||grant!='G')return false;\n  do{k=::read(STDIN_FILENO,&extra,1);}while(k<0&&errno==EINTR);\n  return k==0;\n}\n",b"  if(!prework_barrier())return 2;\n")
    need(all(raw.count(x)==1 for x in additions),"exact uniquely contained pre-work additions")
    need(raw.count(b'int main(int argc,char** argv){\n'+additions[2])==1,"grant barrier is first main statement")
    previous=raw
    for x in additions:previous=previous.replace(x,b"",1)
    need(sha_bytes(previous)==OLD_WRITER_SHA,"exact original helper after removing pre-work-only additions")
    need(m["prework_barrier"]==PREWORK and m["original_writer_sha256"]==OLD_WRITER_SHA,"exact pre-work manifest protocol")
    return True

def prework_model():
    # Pure protocol sequence model; it never launches a product/helper process.
    # Actual FD/identity/barrier proof is a separate authorized runtime gate.
    marker=bytes.fromhex(PREWORK["ready_stdout_hex"]);grant=bytes.fromhex(PREWORK["grant_stdin_hex"])
    expected=[("ready",marker),("positive_live_exec",True),("grant",grant),("stdin_eof",True),("work",True)]
    def accepted(events):
        return type(events) is list and len(events)==len(expected) and all(type(x) is tuple and len(x)==2 and type(x[1]) is type(y[1]) and x==y for x,y in zip(events,expected))
    need(accepted(expected),"exact pre-work model success")
    invalid=[expected[:i]+expected[i+1:] for i in range(len(expected))]
    invalid.extend([expected[:2]+[("grant",b"X")]+expected[3:],
                    expected[:2]+[("grant",b"GG")]+expected[3:],
                    [expected[0],expected[2],expected[1],*expected[3:]],
                    expected[:3]+[expected[4],expected[3]],
                    expected[:3]+[("stdin_eof",False)]+expected[4:],
                    [("ready",marker[:-1]),*expected[1:]],
                    expected[:1]+[("positive_live_exec",False)]+expected[2:],
                    expected+[("grant",grant)]])
    need(all(not accepted(x) for x in invalid),"pre-work model must reject all incomplete/malformed/early sequences")
    print("PASS pure pre-work sequence model (no native helper execution)",flush=True)

def source_proof(expected):
    need(__debug__ and not os.environ.get("PYTHONOPTIMIZE"),"unoptimized verifier")
    need(sys.platform in ("linux","darwin") and os.environ.get("GITHUB_EVENT_NAME")=="push" and os.environ.get("GITHUB_REF")==BRANCH,"branch-only CI")
    head=checked(["git","rev-parse","HEAD"]).decode().strip()
    need(head==os.environ.get("GITHUB_SHA"),"checkout SHA")
    h=checked(["git","cat-file","-p","HEAD"]).split(b"\n\n",1)[0].splitlines()
    need([x.decode().split()[1] for x in h if x.startswith(b"parent ")]==[VALIDATION_PARENT],"exact sole B1 validation parent")
    need(checked(["git","rev-parse",VALIDATION_PARENT+"^{tree}"]).decode().strip()==VALIDATION_PARENT_TREE,"exact prior qualified B1 tree")
    need(set(checked(["git","diff","--name-only","--no-renames",VALIDATION_PARENT,head]).decode().splitlines())==VALIDATION_DELTA,"exact four-path pre-work-only delta")
    need(checked(["git","rev-parse",PARENT+"^{tree}"]).decode().strip()==BASE_TREE,"exact parent tree")
    need(not checked(["git","status","--porcelain","--untracked-files=no"]),"dirty tracked source")
    manifest=HERE/"inputs.json";need(sha(manifest)==expected,"input manifest SHA")
    m=json.loads(manifest.read_text())
    need((m["parent"],m["base_tree"],m["product_tree"],m["frozen_product_tree"])==(PARENT,BASE_TREE,PRODUCT_TREE,FROZEN_PRODUCT_TREE),"input identity")
    need((m["validation_parent"],m["validation_parent_tree"],m["branch"])==(VALIDATION_PARENT,VALIDATION_PARENT_TREE,BRANCH.removeprefix("refs/heads/")) and set(m["validation_delta"])==VALIDATION_DELTA,"exact stage parent, branch and pre-work-only scope")
    need(set(m["product_files"])==CHANGED and set(m["files"])==set(m["changes"])-{PREFIX+"inputs.json",WORKFLOW},"pin scope")
    need(set(checked(["git","diff","--name-only","--no-renames",PARENT,head]).decode().splitlines())==set(m["changes"]),"changed paths")
    base,actual=entries(PARENT),entries(head)
    prior=entries(VALIDATION_PARENT);need(len(prior)==1498 and tree_hash(prior)==VALIDATION_PARENT_TREE and {n for n in set(prior)|set(actual) if prior.get(n)!=actual.get(n)}==VALIDATION_DELTA,"exact actual prior/source four-leaf delta")
    need(len(base)==1489 and tree_hash(base)==BASE_TREE and len(actual)==m["validation_leaves"],"base/head leaves")
    full=checked(["git","rev-parse","HEAD^{tree}"]).decode().strip()
    need(tree_hash(actual)==full,"actual head tree")
    product={**base,**{n:actual[n] for n in CHANGED}}
    need(len(product)==1489 and tree_hash(product)==PRODUCT_TREE,"exact product-only tree")
    frozen={**product,"src/storage/snapshot.cpp":{"mode":"100644","blob":"92df5793a3311e74819485cc889c22a998ca4395"}}
    need(tree_hash(frozen)==FROZEN_PRODUCT_TREE,"exact prior frozen tree")
    for n,p in m["files"].items():
        check_pin(ROOT/n,p);need(actual[n]==thin({n:p})[n],"source blob differs")
    need(all(m["files"][n]==m["product_files"][n] for n in CHANGED),"product pins")
    need(all(base[n]==thin({n:p})[n] for n,p in m["base_files"].items()),"base pins")
    need(prework_source_proof(m) is True,"exact pre-work-only helper delta")
    return head,full,base,product,m
def extract_base(path,base):
    raw=checked(["git","archive","--format=tar",PARENT],timeout=45,bound=128*MIB)
    path.mkdir();seen=set()
    with tarfile.open(fileobj=io.BytesIO(raw),mode="r:") as t:
        for a in t:
            n=a.name;need(safe_path(n),"unsafe archive path")
            if a.isdir():continue
            need(a.isfile() and n in base and n not in seen and a.size<=32*MIB,"unexpected archive member")
            b=t.extractfile(a).read();need(len(b)==a.size and git_hash("blob",b)==base[n]["blob"],"archive leaf mismatch")
            f=path/n;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(b);f.chmod(int(base[n]["mode"],8)&0o777);seen.add(n)
    need(seen==set(base) and tree_hash(leaves(path))==BASE_TREE,"exact extracted base")
def copy_pinned(source,dest,p):
    check_pin(source,p);dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_bytes(source.read_bytes());dest.chmod(int(p["mode"],8)&0o777);check_pin(dest,p)
def prepare(path,base,product,m,kind):
    extract_base(path,base)
    for n,p in m["product_files"].items():copy_pinned(ROOT/n,path/n,p)
    need(thin(leaves(path))==product and tree_hash(product)==PRODUCT_TREE,"exact physical product tree")
    if kind=="product":return PRODUCT_TREE
    if kind=="test":
        patch=HERE/"test-overlay.patch"
        run(["git","apply","--check",patch],cwd=path,timeout=30)
        run(["git","apply",patch],cwd=path,timeout=30)
        for n,p in m["test_overlay_files"].items():check_pin(path/n,p)
        over={**product,**thin(m["test_overlay_files"])}
        need(thin(leaves(path))==over and tree_hash(over)==m["test_overlay_tree"],"exact friend/test-only tree")
        addition={TESTSRC:"block-pair.cpp"};fragment=m["test_fragment"]
    elif kind=="pair":
        # No friend or injection/counter overlay in either benchmark binary.
        over=product;addition={HEADER:"memory_graph_set.hpp",WRITER:"w0_writer.cpp"};fragment=m["pair_fragment"]
    else:raise RuntimeError("bad source kind")
    for dest,n in addition.items():
        need(dest not in over and not (path/dest).exists(),"private target source collision")
        copy_pinned(HERE/n,path/dest,m["files"][PREFIX+n])
    c=path/"CMakeLists.txt";old=c.read_bytes();need(pin(old)==m["base_files"]["CMakeLists.txt"],"stock CMake identity")
    c.write_bytes(old+fragment.encode())
    want={**over,**{n:thin({n:m["files"][PREFIX+f]})[n] for n,f in addition.items()},
          "CMakeLists.txt":thin({"CMakeLists.txt":pin(old+fragment.encode())})["CMakeLists.txt"]}
    actual=leaves(path);need(thin(actual)==want,"unexpected private source leaf")
    result=tree_hash(actual);need(result==m[kind+"_source_tree"],"private source tree pin")
    return result
def driver(name):
    f=shutil.which(name);need(f is not None,"missing C++ compiler")
    p=Path(os.path.abspath(f));target=p.resolve(strict=True)
    need(target.is_file() and os.access(target,os.X_OK),"compiler identity")
    return str(p),{"path_basename":p.name,"sha256":sha(target),"version":checked([str(p),"--version"]).decode().splitlines()[0]}
def configure(src,build,compiler,mode,tests=False,sanitize=False):
    need(mode in ("off","on"),"mode")
    flags=COMMON_MACRO+(" "+MACRO if mode=="on" else "")
    kind="Release"
    if sanitize:
        flags+=" -O1 -fsanitize=address,undefined -fno-omit-frame-pointer -g"
        kind="Debug"
    run(["cmake","-S",src,"-B",build,"-G","Unix Makefiles",
         f"-DCMAKE_BUILD_TYPE:STRING={kind}",f"-DBUILD_TESTING:BOOL={'ON' if tests else 'OFF'}",
         "-DTRIPLEBIT_INSTALL_MEMORY_EXPLORER:BOOL=OFF","-DCMAKE_EXPORT_COMPILE_COMMANDS:BOOL=ON",
         f"-DCMAKE_CXX_COMPILER:FILEPATH={compiler}",f"-DCMAKE_CXX_FLAGS:STRING={flags}",
         "-DCMAKE_CXX_COMPILER_LAUNCHER:STRING=","-DCMAKE_EXE_LINKER_FLAGS:STRING="],timeout=90)
    cache=(build/"CMakeCache.txt").read_text().splitlines()
    for x in (f"CMAKE_BUILD_TYPE:STRING={kind}",f"BUILD_TESTING:BOOL={'ON' if tests else 'OFF'}",
              "TRIPLEBIT_INSTALL_MEMORY_EXPLORER:BOOL=OFF","CMAKE_EXPORT_COMPILE_COMMANDS:BOOL=ON",
              f"CMAKE_CXX_FLAGS:STRING={flags}"):
        need(x in cache,"exact cache entry missing "+x)
    lines=[x.split("=",1)[1] for x in cache if x.startswith(("CMAKE_CXX_COMPILER:FILEPATH=","CMAKE_CXX_COMPILER:STRING="))]
    need(len(lines)==1 and Path(lines[0]).resolve(strict=True)==Path(compiler).resolve(strict=True),"actual C++ compiler")
    # Verify common frozen/B1 policy in every configured TU, including
    # ordinary CTest targets and sanitized builds. Release pair checks below
    # additionally compare every other compile/link token.
    database=json.loads((build/"compile_commands.json").read_text())
    need(bool(database),"nonempty actual compile database")
    for e in database:
        tokens=e.get("arguments") or shlex.split(e["command"])
        need(bool(tokens),"configured compiler invocation")
        one_macro(tokens,mode)
def one_macro(tokens,mode):
    common=[x for x in tokens if "TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY" in x]
    actual=[x for x in tokens if "TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION" in x]
    need(common==[COMMON_MACRO] and actual==([MACRO] if mode=="on" else []),"same frozen macro / exact B1 macro difference")
    return [x for x in tokens if x!=MACRO]
def normalized_tokens(tokens,build,mode):
    # Only normalize exact known build path prefixes and one macro.
    return [t.replace(str(build),"<build>") for t in one_macro(tokens,mode)]
def compile_control(src,build,mode,compiler,helper):
    db=json.loads((build/"compile_commands.json").read_text());out={}
    expected=set(CORE)|BENCH|{"src/cli/main.cpp",helper}
    for e in db:
        p=Path(e["file"]).resolve(strict=True)
        n=p.relative_to(src).as_posix();need(n in expected and n not in out,"unexpected/duplicate configured TU")
        directory=Path(e["directory"]).resolve(strict=True);need(directory==build,"unexpected compile directory")
        argv=e.get("arguments") or shlex.split(e["command"]);need(argv and not any(x.startswith("@") for x in argv),"compiler command")
        need(Path(argv[0]).resolve(strict=True)==Path(compiler).resolve(strict=True),"compile driver differs")
        normalized=normalized_tokens(argv,build,mode)
        definitions=[x for x in normalized if x.startswith(("-D","-U"))]
        need(definitions==[COMMON_MACRO,"-DNDEBUG"] and all(x in normalized for x in ("-O3","-DNDEBUG","-std=c++20","-c","-o")),"unexpected definition/release flags")
        out[n]=normalized
    need(set(out)==expected and len(out)==28,"exact configured inventory")
    return out
def link_control(build,target,source,mode):
    raw=shlex.split((build/"CMakeFiles"/(target+".dir")/"link.txt").read_text())
    core=(build/"libtriplebit_core.a").resolve(strict=True)
    obj=(build/"CMakeFiles"/(target+".dir")/(source+".o")).resolve(strict=True)
    binary=(build/target).resolve(strict=True)
    def path(tok):
        if tok.startswith("-"):return None
        try:return (build/tok).resolve(strict=True)
        except (OSError,RuntimeError):return None
    need(sum(path(x)==core for x in raw)==1 and sum(path(x)==obj for x in raw)==1 and raw.count("-o")==1 and
         path(raw[raw.index("-o")+1])==binary,"exact core/object/output linkage")
    return normalized_tokens(raw,build,mode)
def build_target(build,target):
    run(["cmake","--build",build,"--parallel","2","--target",target],timeout=720)
def core_and_helper(src,build,target,helper):
    core=build/"libtriplebit_core.a";members=checked(["ar","t",core],cwd=build).decode().splitlines()
    need(members==[Path(n).name+".o" for n in CORE] and len(set(members))==21,"actual archive membership")
    root=build/"CMakeFiles";wanted={root/"triplebit_core.dir"/(n+".o") for n in CORE}
    wanted.add(root/(target+".dir")/(helper+".o"))
    objects={p for p in build.rglob("*.o") if "CompilerIdCXX" not in p.as_posix()}
    need(objects==wanted,"unexpected built object")
    object_hashes={}
    for n in CORE:
        raw=checked(["ar","p",core,Path(n).name+".o"],cwd=build,bound=32*MIB)
        object_hashes[n]=sha(root/"triplebit_core.dir"/(n+".o"))
        need(sha_bytes(raw)==object_hashes[n],"archive object mismatch")
    targetdir=root/(target+".dir");dep=targetdir/(helper+".o.d")
    rhs=dep.read_text().replace("\\\n"," ").split(":",1)[1]
    deps=set()
    for x in shlex.split(rhs):
        p=(build/x).resolve(strict=True)
        if p.is_relative_to(src):deps.add(p.relative_to(src).as_posix())
    return {"core_sha256":sha(core),"core_size":core.stat().st_size,"core_members":members,"core_object_sha256":object_hashes,"helper_object_sha256":sha(targetdir/(helper+".o")),"repo_dependencies":sorted(deps)}
def functional(src,work,compiler):
    bins={};dbs={};links={}
    for mode in ("off","on"):
        b=work/("test-"+mode);configure(src,b,compiler,mode);dbs[mode]=compile_control(src,b,mode,compiler,TESTSRC)
        build_target(b,TEST);links[mode]=link_control(b,TEST,TESTSRC,mode)
        core_and_helper(src,b,TEST,TESTSRC)
        bins[mode]=b/TEST;run([bins[mode]],cwd=work,timeout=180)
        actual=checked([bins[mode],"admission"],cwd=work,timeout=240,bound=64*1024).decode()
        warm,timed=(16,128) if mode=="on" else (0,0)
        expected="".join(f"ADMISSION lane={i} warm_hits={warm} timed_hits={timed} final_rows=8192 revision=160\n" for i in range(4))
        expected+=f"PASS B1 exact rank/encoded bytes/restart/posting/old pin and fault regression mode={mode}\n"
        need(actual==expected,"exact untimed four-lane admission receipts/bags")
        print(actual,end="",flush=True)
    need(dbs["off"]==dbs["on"] and links["off"]==links["on"],"test source/flags/link controls differ")
    for writer,reader in (("off","on"),("on","off")):
        p=work/(writer+".tb")
        run([bins[writer],"write",p],cwd=work,timeout=180)
        run([bins[reader],"verify",p],cwd=work,timeout=120)
    # Both starting files are independently exact. Each mutation tests the
    # other mode's save format, before/after WAL and pinned disk view.
    for writer,reader in (("off","on"),("on","off")):
        run([bins[reader],"wal",work/(writer+".tb")],cwd=work,timeout=180)
    print("PASS same test source, normalized ABI controls, exact both-mode fixture, cross-format write/read/WAL/checkpoint/backup/restore",flush=True)
def sanitizer(src,work,compiler):
    b=work/"test-asan";configure(src,b,compiler,"on",sanitize=True);build_target(b,TEST)
    db=json.loads((b/"compile_commands.json").read_text());configured=set()
    for e in db:
        n=Path(e["file"]).resolve(strict=True).relative_to(src).as_posix()
        need(n not in configured,"sanitizer configured TU uniqueness");configured.add(n)
        argv=e.get("arguments") or shlex.split(e["command"]);one_macro(argv,"on")
        need(all(x in argv for x in ("-fsanitize=address,undefined","-fno-omit-frame-pointer","-O1","-g","-std=c++20")),"sanitizer exact flags")
    need(configured==set(CORE)|BENCH|{"src/cli/main.cpp",TESTSRC},"sanitizer exact 28 configured TUs")
    link=link_control(b,TEST,TESTSRC,"on")
    need("-fsanitize=address,undefined" in link and COMMON_MACRO in link,"sanitizer exact linked flags")
    core=b/"libtriplebit_core.a";members=checked(["ar","t",core],cwd=b).decode().splitlines()
    need(members==[Path(n).name+".o" for n in CORE] and len(set(members))==21,"sanitizer archive members")
    proof={"core_sha256":sha(core),"core_size":core.stat().st_size,"core_members":members,
           "helper_object_sha256":sha(b/"CMakeFiles"/(TEST+".dir")/(TESTSRC+".o"))}
    print(json.dumps({"sanitizer_core_proof":proof,"compiler":compiler},sort_keys=True),flush=True)
    env=dict(os.environ,ASAN_OPTIONS="halt_on_error=1:abort_on_error=1:detect_leaks=1",
             UBSAN_OPTIONS="halt_on_error=1:print_stacktrace=1")
    run([b/TEST],cwd=work,timeout=240,env=env)
    run([b/TEST,"admission"],cwd=work,timeout=240,env=env)
    p=work/"asan.tb"
    for arg in ("write","verify","wal"):run([b/TEST,arg,p],cwd=work,timeout=240,env=env)
    print("PASS strict ASan/UBSan/LSan B1 ON fixture including exact untimed admission and durable modes",flush=True)
def qualify_pair(src,work,compiler,cp,head,tree,src_tree,expected,m):
    # Build-only: no executed helper, no hosted throughput or allocator test.
    fd=work/"fixture";fd.mkdir()
    copy_pinned(HERE/"generate_fixture.py",fd/"generate_fixture.py",m["files"][PREFIX+"generate_fixture.py"])
    run([sys.executable,"-B",fd/"generate_fixture.py"],cwd=fd,timeout=30)
    need(sha(fd/"fixture.json")==FIXSHA,"exact retained full fixture")
    fixture=json.loads((fd/"fixture.json").read_text())
    for lane,e in fixture["fixture"].items():
        need(len(e["edits"])==272 and all(x["target"]==2*((31*j)%4096) for j,x in enumerate(e["edits"])),"retained prefix")
        changed={x["target"] for x in e["edits"][:144]}
        rows=("\t".join((f"<urn:w0:l{lane}:s{i:05d}>",f"<urn:w0:l{lane}:p00>",f"<urn:w0:l{lane}:o{i+int(i in changed):05d}>")) for i in range(8192))
        need(sha_bytes("\n".join(rows).encode())==SHORT_DIGESTS[int(lane)],"exact short512 bag")
    dbs={};links={};binaries={};proofs={}
    for mode in ("off","on"):
        b=work/("pair-"+mode);configure(src,b,compiler,mode)
        dbs[mode]=compile_control(src,b,mode,compiler,WRITER)
        build_target(b,W0);links[mode]=link_control(b,W0,WRITER,mode);proofs[mode]=core_and_helper(src,b,W0,WRITER)
        need(set(proofs[mode]["repo_dependencies"])=={WRITER,HEADER,"src/storage/memory_generation.hpp","src/storage/memory_session.hpp","include/triplebit.hpp"},"exact writer repo dependencies")
        binary=b/W0;need(0<binary.stat().st_size<=16*MIB and os.access(binary,os.X_OK),"bounded executable")
        with binary.open("rb") as f:magic=f.read(20)
        need(magic[:6]==b"\x7fELF\x02\x01" and struct.unpack("<H",magic[18:20])[0]==62,"ELF64 x86-64")
        binaries[mode]={"sha256":sha(binary),"size":binary.stat().st_size}
    need(dbs["off"]==dbs["on"] and links["off"]==links["on"],"paired normalized compiler/link controls differ")
    need(proofs["off"]["helper_object_sha256"]==proofs["on"]["helper_object_sha256"],"exact identical pre-work helper object")
    co,cn=proofs["off"]["core_object_sha256"],proofs["on"]["core_object_sha256"]
    need(set(co)==set(cn)==set(CORE) and {n for n in CORE if co[n]!=cn[n]}=={"src/storage/snapshot.cpp"},"only B1 product object may differ")
    need(tree_hash(leaves(src))==src_tree,"paired source changed during build")
    evidence={"kind":"w0-b1-block-pair-short512-prework-build-only-v1","source":head,"tree":tree,
              "parent":VALIDATION_PARENT,"parent_tree":VALIDATION_PARENT_TREE,"source_base":PARENT,"source_base_tree":BASE_TREE,
              "frozen_product_tree":FROZEN_PRODUCT_TREE,
              "product_tree":PRODUCT_TREE,"paired_source_tree":src_tree,
              "input_manifest_sha256":expected,"compiler":cp,"flags":["-O3","-DNDEBUG","-std=c++20"],
              "common_macro":COMMON_MACRO,"macro_only_difference":MACRO,"compile_tus":28,
              "normalized_compile_sha256":sha_bytes(json.dumps(dbs["off"],sort_keys=True).encode()),
              "normalized_link_sha256":sha_bytes(json.dumps(links["off"]).encode()),
              "fixture_sha256":FIXSHA,"short_final_rdf_sha256":SHORT_DIGESTS,"writer_pin":m["files"][PREFIX+"w0_writer.cpp"],
              "graph_set_header_pin":m["files"][PREFIX+"memory_graph_set.hpp"],"graph_lanes":4,"rows_per_lane":8192,
              "warm_updates":64,"timed_updates":512,"timed_updates_per_lane":128,"retained_full_fixture":True,
              "prework_barrier":PREWORK,"original_writer_sha256":OLD_WRITER_SHA,"required_rlimit_as_soft_bytes":256*MIB,"required_rlimit_as_hard_bytes":1024*MIB,"native_workload_executed":False,
              "benchmark_executed":False,"test_overlay_used":False,"proofs":proofs,"binaries":binaries}
    pair=sha_bytes(json.dumps(evidence,sort_keys=True,separators=(",",":")).encode())
    out=Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)/"b1-block-pair-prework"
    out.mkdir()
    for mode in ("off","on"):
        dest=out/mode;dest.mkdir();binary=dest/W0
        shutil.copyfile(work/("pair-"+mode)/W0,binary);binary.chmod(0o700)
        need(sha(binary)==binaries[mode]["sha256"],"artifact copy")
        manifest=dest/"manifest.json";manifest.write_text(json.dumps({**evidence,"pair_evidence_sha256":pair,"mode":mode,
                   "files":{W0:binaries[mode]}},sort_keys=True,indent=2)+"\n")
        (dest/"SHA256SUMS").write_text("".join(f"{sha(dest/n)}  {n}\n" for n in (W0,"manifest.json")))
    print(json.dumps({"pair_evidence_sha256":pair,"source":head,"tree":tree,"binaries":binaries,"proofs":proofs,
                      "benchmark_executed":False},sort_keys=True),flush=True)
def main():
    a=argparse.ArgumentParser()
    a.add_argument("--manifest-sha256",required=True)
    a.add_argument("--task",required=True,choices=("source","product-on","functional","sanitizer","pair"))
    x=a.parse_args();head,tree,base,product,m=source_proof(x.manifest_sha256)
    if x.task=="source":
        prework_model();print("PASS exact B1 parent/product and pre-work-only validation scope");return
    need(x.task=="product-on" or sys.platform=="linux","private native correctness and pair Linux only")
    compiler,cp=driver("clang++" if x.task=="sanitizer" or sys.platform=="darwin" else "g++")
    tmp=Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="b1-qualified-",dir=tmp) as td:
        work=Path(td);src=work/"source"
        kind="product" if x.task=="product-on" else "test" if x.task in ("functional","sanitizer") else "pair"
        src_tree=prepare(src,base,product,m,kind)
        source_before=leaves(src)
        need(tree_hash(source_before)==src_tree,"source inventory before work")
        if x.task=="product-on":
            b=work/"on";configure(src,b,compiler,"on",tests=True)
            run(["cmake","--build",b,"--parallel","2"],timeout=1200)
            prove_source_unchanged(src,source_before,"after product configure/build before CTest")
            with read_only_source(src):
                try:run(["ctest","--test-dir",b,"--output-on-failure"],timeout=1200)
                finally:prove_source_unchanged(src,source_before,"after CTest while source read-only")
        elif x.task=="functional":functional(src,work,compiler)
        elif x.task=="sanitizer":sanitizer(src,work,compiler)
        else:qualify_pair(src,work,compiler,cp,head,tree,src_tree,x.manifest_sha256,m)
        prove_source_unchanged(src,source_before,"after qualification")
        need(tree_hash(leaves(src))==src_tree,"source changed after work")
if __name__=="__main__":main()
