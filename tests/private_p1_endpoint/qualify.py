"""Branch-only frozen lexical-owner qualification. Paired helper build ONLY."""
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
PREFIX="tests/private_p1_endpoint/"
WORKFLOW=".github/workflows/p1-endpoint-validation.yml"
PARENT="1c937500c0a47107cddea98dbf7bafb86a2f3a6b"
BASE_TREE="05b8a6bf2f61db42254b8cb7415eeef635c61b64"
OFF_TREE="363e798a916b328c53b4e8d3e8c2282c876233ca"
PRODUCT_TREE="294852388a3d7b063db60b0154f009f1c5f95a7c"
BRANCH="refs/heads/validation/p1-endpoint-20261229"
VALIDATION_PARENT="9dfe055ae2db635b867db5486682832396f606ec"
VALIDATION_PARENT_TREE="b315a61cf83bc04d881820327badf9de9b4651e7"
CORRECTION_PATHS={WORKFLOW,PREFIX+"qualify.py",PREFIX+"inputs.json"}
FROZEN="-DTRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY=1"
MACRO="-DTRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA=1"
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
TEST="triplebit_private_p1_endpoint_test"; TESTSRC="tests/p1_endpoint_private.cpp"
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

def source_proof(expected):
    need(__debug__ and not os.environ.get("PYTHONOPTIMIZE"),"unoptimized verifier")
    need(sys.platform in ("linux","darwin") and os.environ.get("GITHUB_EVENT_NAME")=="push" and os.environ.get("GITHUB_REF")==BRANCH,"branch-only CI")
    head=checked(["git","rev-parse","HEAD"]).decode().strip()
    need(head==os.environ.get("GITHUB_SHA"),"checkout SHA")
    h=checked(["git","cat-file","-p","HEAD"]).split(b"\n\n",1)[0].splitlines()
    need([x.decode().split()[1] for x in h if x.startswith(b"parent ")]==[VALIDATION_PARENT],"exact corrective parent")
    previous=checked(["git","cat-file","-p",VALIDATION_PARENT]).split(b"\n\n",1)[0].splitlines()
    need([x.decode().split()[1] for x in previous if x.startswith(b"parent ")]==[PARENT],"exact independent base ancestor")
    need(checked(["git","rev-parse",VALIDATION_PARENT+"^{tree}"]).decode().strip()==VALIDATION_PARENT_TREE,"exact previous validation tree")
    need(set(checked(["git","diff","--name-only","--no-renames",VALIDATION_PARENT,head]).decode().splitlines())==CORRECTION_PATHS,
         "qualification-only correction paths")
    need(not checked(["git","status","--porcelain","--untracked-files=no"]),"dirty tracked source")
    manifest=HERE/"inputs.json";need(sha(manifest)==expected,"input manifest SHA")
    m=json.loads(manifest.read_text())
    need((m["parent"],m["base_tree"],m["product_tree"],m["off_tree"])==(PARENT,BASE_TREE,PRODUCT_TREE,OFF_TREE) and (m["validation_parent"],m["validation_parent_tree"])==(VALIDATION_PARENT,VALIDATION_PARENT_TREE) and set(m["correction_paths"])==CORRECTION_PATHS,"input identity")
    need(set(m["product_files"])==CHANGED and set(m["files"])==set(m["changes"])-{PREFIX+"inputs.json",WORKFLOW},"pin scope")
    need(set(checked(["git","diff","--name-only","--no-renames",PARENT,head]).decode().splitlines())==set(m["changes"]),"changed paths")
    base,actual=entries(PARENT),entries(head)
    need(len(base)==1489 and tree_hash(base)==BASE_TREE and len(actual)==m["validation_leaves"],"base/head leaves")
    full=checked(["git","rev-parse","HEAD^{tree}"]).decode().strip()
    need(tree_hash(actual)==full,"actual head tree")
    product={**base,**{n:actual[n] for n in CHANGED}}
    need(len(product)==1489 and tree_hash(product)==PRODUCT_TREE,"exact product-only tree")
    for n,p in m["files"].items():
        check_pin(ROOT/n,p);need(actual[n]==thin({n:p})[n],"source blob differs")
    need(all(m["files"][n]==m["product_files"][n] for n in CHANGED),"product pins")
    need(all(base[n]==thin({n:p})[n] for n,p in m["base_files"].items()),"base pins")
    # Prove the switch-off source is byte-identical to the qualified frozen
    # dictionary product, not merely semantically claimed.
    frozen=base.copy()
    for n in CHANGED:
        stripped=[];depth=0;keep=True
        for line in (ROOT/n).read_text().splitlines(keepends=True):
            if line=="#ifdef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA\n":
                need(depth==0,"nested guard");depth=1;keep=False;continue
            if depth:
                if line.startswith(("#if ","#ifdef ","#ifndef ")):depth+=1
                elif line.startswith("#endif"):
                    depth-=1
                    if not depth:keep=True;continue
                elif line=="#else\n" and depth==1:keep=True;continue
            if keep:stripped.append(line)
        need(depth==0,"unclosed macro guard")
        frozen[n]=thin({n:pin("".join(stripped).encode())})[n]
        need(frozen[n]==thin({n:m["frozen_files"][n]})[n],"OFF byte mismatch")
    need(tree_hash(frozen)==OFF_TREE,"OFF product tree")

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
        addition={TESTSRC:"endpoint_oracle.cpp"};fragment=m["test_fragment"]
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
    flags=FROZEN+(" "+MACRO if mode=="on" else "")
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
def one_macro(tokens,mode):
    need([x for x in tokens if "TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY" in x]==[FROZEN],"frozen dictionary ON in both modes")
    actual=[x for x in tokens if "TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA" in x]
    need(actual==([MACRO] if mode=="on" else []),"exact one macro difference")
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
        need(definitions==[FROZEN,"-DNDEBUG"] and all(x in normalized for x in ("-O3","-DNDEBUG","-std=c++20","-c","-o")),"unexpected definition/release flags")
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
    for n in CORE:
        raw=checked(["ar","p",core,Path(n).name+".o"],cwd=build,bound=32*MIB)
        need(sha_bytes(raw)==sha(root/"triplebit_core.dir"/(n+".o")),"archive object mismatch")
    targetdir=root/(target+".dir");dep=targetdir/(helper+".o.d")
    rhs=dep.read_text().replace("\\\n"," ").split(":",1)[1]
    deps=set()
    for x in shlex.split(rhs):
        p=(build/x).resolve(strict=True)
        if p.is_relative_to(src):deps.add(p.relative_to(src).as_posix())
    return {"core_sha256":sha(core),"core_members":members,"helper_object_sha256":sha(targetdir/(helper+".o")),"repo_dependencies":sorted(deps)}
def functional(src,work,compiler):
    bins={};dbs={};links={}
    for mode in ("off","on"):
        b=work/("test-"+mode);configure(src,b,compiler,mode);dbs[mode]=compile_control(src,b,mode,compiler,TESTSRC)
        build_target(b,TEST);links[mode]=link_control(b,TEST,TESTSRC,mode)
        core_and_helper(src,b,TEST,TESTSRC)
        bins[mode]=b/TEST;run([bins[mode]],cwd=work,timeout=360)
    need(dbs["off"]==dbs["on"] and links["off"]==links["on"],"test source/flags/link controls differ")
    for writer,reader in (("off","on"),("on","off")):
        p=work/(writer+".tb")
        run([bins[writer],"write",p],cwd=work,timeout=360)
        run([bins[reader],"verify",p],cwd=work,timeout=120)
    # Both starting files are independently exact. Each mutation tests the
    # other mode's save format, before/after WAL and pinned disk view.
    for writer,reader in (("off","on"),("on","off")):
        run([bins[reader],"wal",work/(writer+".tb")],cwd=work,timeout=360)
    print("PASS same test source, normalized ABI controls, exact endpoint fixture, cross-format write/read/WAL/checkpoint/backup/restore",flush=True)
def sanitizer(src,work,compiler):
    b=work/"test-asan";configure(src,b,compiler,"on",sanitize=True);build_target(b,TEST)
    env=dict(os.environ,ASAN_OPTIONS="halt_on_error=1:abort_on_error=1:detect_leaks=1",
             UBSAN_OPTIONS="halt_on_error=1:print_stacktrace=1")
    run([b/TEST],cwd=work,timeout=480,env=env)
    p=work/"asan.tb"
    for arg in ("write","verify","wal"):run([b/TEST,arg,p],cwd=work,timeout=480,env=env)
    print("PASS strict ASan/UBSan/LSan endpoint ON fixture including durable modes",flush=True)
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
    dbs={};links={};binaries={};proofs={};cli_links={};cli_binaries={}
    for mode in ("off","on"):
        b=work/("pair-"+mode);configure(src,b,compiler,mode)
        dbs[mode]=compile_control(src,b,mode,compiler,WRITER)
        build_target(b,W0);links[mode]=link_control(b,W0,WRITER,mode);proofs[mode]=core_and_helper(src,b,W0,WRITER)
        need(set(proofs[mode]["repo_dependencies"])=={WRITER,HEADER,"src/storage/memory_generation.hpp","src/storage/memory_session.hpp","include/triplebit.hpp"},"exact writer repo dependencies")
        binary=b/W0;need(0<binary.stat().st_size<=16*MIB and os.access(binary,os.X_OK),"bounded executable")
        with binary.open("rb") as f:magic=f.read(20)
        need(magic[:6]==b"\x7fELF\x02\x01" and struct.unpack("<H",magic[18:20])[0]==62,"ELF64 x86-64")
        binaries[mode]={"sha256":sha(binary),"size":binary.stat().st_size}
        old_objects={p for p in b.rglob("*.o") if "CompilerIdCXX" not in p.as_posix()}
        build_target(b,"triplebit");cli_links[mode]=link_control(b,"triplebit","src/cli/main.cpp",mode)
        cli=b/"triplebit"
        need(0<cli.stat().st_size<=32*MIB and os.access(cli,os.X_OK),"bounded CLI")
        with cli.open("rb") as f:magic=f.read(20)
        need(magic[:6]==b"\x7fELF\x02\x01" and struct.unpack("<H",magic[18:20])[0]==62,"CLI ELF64 x86-64")
        need({p for p in b.rglob("*.o") if "CompilerIdCXX" not in p.as_posix()}==
            old_objects|{b/"CMakeFiles/triplebit.dir/src/cli/main.cpp.o"},"exact extra CLI object")
        need(sha(b/"libtriplebit_core.a")==proofs[mode]["core_sha256"],"CLI core differs")
        cli_binaries[mode]={"sha256":sha(cli),"size":cli.stat().st_size,"object_sha256":sha(b/"CMakeFiles/triplebit.dir/src/cli/main.cpp.o")}

    need(dbs["off"]==dbs["on"] and links["off"]==links["on"] and cli_links["off"]==cli_links["on"],"paired normalized compiler/link controls differ")
    need(tree_hash(leaves(src))==src_tree,"paired source changed during build")
    evidence={"kind":"p1-endpoint-w0-short512-cli-build-only-v1","source":head,"tree":tree,
              "parent":VALIDATION_PARENT,"parent_tree":VALIDATION_PARENT_TREE,"source_base":PARENT,"source_base_tree":BASE_TREE,"frozen_off_tree":OFF_TREE,
              "product_tree":PRODUCT_TREE,"paired_source_tree":src_tree,
              "input_manifest_sha256":expected,"compiler":cp,"flags":["-O3","-DNDEBUG","-std=c++20"],
              "macro_only_difference":MACRO,"common_frozen_macro":FROZEN,"compile_tus":28,
              "normalized_compile_sha256":sha_bytes(json.dumps(dbs["off"],sort_keys=True).encode()),
              "normalized_link_sha256":sha_bytes(json.dumps(links["off"]).encode()),
              "fixture_sha256":FIXSHA,"short_final_rdf_sha256":SHORT_DIGESTS,"writer_pin":m["files"][PREFIX+"w0_writer.cpp"],
              "graph_set_header_pin":m["files"][PREFIX+"memory_graph_set.hpp"],"graph_lanes":4,"rows_per_lane":8192,
              "warm_updates":64,"timed_updates":512,"timed_updates_per_lane":128,"retained_full_fixture":True,
              "required_rlimit_as_soft_bytes":256*MIB,"required_rlimit_as_hard_bytes":1024*MIB,"native_workload_executed":False,
              "benchmark_executed":False,"test_overlay_used":False,"proofs":proofs,"binaries":binaries,"cli_binaries":cli_binaries,"cli_normalized_link_sha256":sha_bytes(json.dumps(cli_links["off"]).encode())}
    pair=sha_bytes(json.dumps(evidence,sort_keys=True,separators=(",",":")).encode())
    out=Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)/"p1-endpoint-pair"
    out.mkdir()
    for mode in ("off","on"):
        dest=out/mode;dest.mkdir();binary=dest/W0
        shutil.copyfile(work/("pair-"+mode)/W0,binary);binary.chmod(0o700)
        need(sha(binary)==binaries[mode]["sha256"],"artifact copy")
        shutil.copyfile(work/("pair-"+mode)/"triplebit",dest/"triplebit");(dest/"triplebit").chmod(0o700)
        need(sha(dest/"triplebit")==cli_binaries[mode]["sha256"],"CLI artifact copy")
        manifest=dest/"manifest.json";manifest.write_text(json.dumps({**evidence,"pair_evidence_sha256":pair,"mode":mode,
                   "files":{W0:binaries[mode],"triplebit":{k:cli_binaries[mode][k] for k in ("sha256","size")}}},sort_keys=True,indent=2)+"\n")
        (dest/"SHA256SUMS").write_text("".join(f"{sha(dest/n)}  {n}\n" for n in (W0,"triplebit","manifest.json")))
    print(json.dumps({"pair_evidence_sha256":pair,"source":head,"tree":tree,"binaries":binaries,"proofs":proofs,
                      "benchmark_executed":False},sort_keys=True),flush=True)
def main():
    a=argparse.ArgumentParser()
    a.add_argument("--manifest-sha256",required=True)
    a.add_argument("--task",required=True,choices=("source","product-on","functional","sanitizer","pair"))
    x=a.parse_args();head,tree,base,product,m=source_proof(x.manifest_sha256)
    if x.task=="source":print("PASS exact parent/product and full validation scope");return
    need(x.task=="product-on" or sys.platform=="linux","private native correctness and pair Linux only")
    compiler,cp=driver("clang++" if x.task=="sanitizer" or sys.platform=="darwin" else "g++")
    tmp=Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="p1-qualified-",dir=tmp) as td:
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
