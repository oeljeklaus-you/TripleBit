"""Source-pinned build-only pair. No product/native executable is ever invoked."""
from __future__ import annotations
import argparse, hashlib, io, json, os, pathlib, shlex, shutil, subprocess, tarfile, tempfile
P=pathlib.Path
BASE="c488ccf8c06819e51d739878225f368909c0ad56"
TREE="109d22dd74be764bb604a05f738b98ec49ecacb1"
BASE_BLOBS={'src/storage/graph.hpp': '597cec6b4f2e830e7920150bee26806b444e2dd9', 'src/storage/scan.cpp': '57f1d8f80a81c98c6dbd8db47a265d57da942c16', 'src/storage/storage.cpp': '53b7a5ec5a3d52245b5b4560a3bad394d9118c8d', 'src/storage/snapshot.cpp': 'fc8329302a1c93db32e651ebcd4153dcadd6b75b'}
PRODUCT_BLOBS={'src/storage/graph.hpp': '663ff7a959011818c9911385dca3743d4aa6a240', 'src/storage/scan.cpp': 'be4a45cb077a0f330a1ed4be4008d53bfd2cc430', 'src/storage/storage.cpp': '6c02e918f1b7abbb1fffe0d34f1d2995eb63c028', 'src/storage/snapshot.cpp': '3654fe7bd6a645459337ebc97145d03aa29595b9'}
FROZEN=""
DELTA="-DTRIPLEBIT_PRIVATE_PAIR_FENCE_ROUTING=1"
BRANCH="validation/pfr-prework-long-build-20261230"
PATH="tests/private_pfr_pair"
HELPER=f"{PATH}/counter.cpp"
TARGET="pfr_counter"
ADDED={f"{PATH}/counter.cpp",f"{PATH}/fixture.json",f"{PATH}/build_pair.py",".github/workflows/pfr-prework-build.yml"}
CI_CHANGE=".github/workflows/ci.yml"
MIB=1048576
def need(x,reason):
    if not x:raise RuntimeError(reason)
def sha(x):return hashlib.sha256(x).hexdigest()
def canon(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()
def read(path,bound=32*MIB):
    need(path.is_file() and not path.is_symlink() and path.stat().st_size<=bound,f"bounded regular file {path}")
    raw=path.read_bytes();need(len(raw)==path.stat().st_size,"read size");return raw
def cmd(argv,cwd,timeout=90,bound=64*MIB):
    r=subprocess.run(list(map(str,argv)),cwd=cwd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout,check=False)
    need(r.returncode==0 and len(r.stdout)+len(r.stderr)<=bound,f"command failed: {argv[:3]} {r.stderr[-2048:]!r}")
    return r.stdout
def git(repo,*args):return cmd(["git",*args],repo)
def leaves(repo,ref):
    out={}
    for row in git(repo,"ls-tree","-rz","--full-tree",ref).split(b'\0'):
        if not row:continue
        a,b=row.split(b'\t',1);mode,kind,oid=a.decode('ascii').split();path=b.decode('utf8')
        need(kind=="blob" and mode in ("100644","100755") and path not in out,"exact file tree")
        out[path]=[mode,oid]
    return out
def blob(raw):return hashlib.sha1(b"blob "+str(len(raw)).encode()+b'\0'+raw).hexdigest()
def export(repo,src,base):
    raw=git(repo,"archive","--format=tar",BASE)
    wit={}
    with tarfile.open(fileobj=io.BytesIO(raw),mode="r:") as t:
        for row in t:
            if row.isdir():continue
            q=P(row.name)
            need(row.isfile() and not q.is_absolute() and ".." not in q.parts and row.name in base and row.name not in wit,"exact regular archive member")
            f=t.extractfile(row);need(f is not None and row.size<=32*MIB,"bounded source member")
            data=f.read();need(len(data)==row.size and blob(data)==base[row.name][1],"source blob identity")
            path=src/q;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data);path.chmod(0o755 if base[row.name][0]=="100755" else 0o644);wit[row.name]=True
    need(set(wit)==set(base),"every exact product file exported")
def core_inventory(cmake):
    # Fixed core target only, all named product paths.
    text=cmake.decode("utf8")
    section=text.split("add_library(triplebit_core\n",1)[1].split("\n)",1)[0]
    core=[x.strip() for x in section.splitlines() if x.strip()]
    need(len(core)==21 and len(set(core))==21 and all(x.startswith("src/") and x.endswith(".cpp") for x in core),"exact core inventory")
    return core
def norm(tokens,build,mode):
    need(not any("TRIPLEBIT_PRIVATE_MEMORY_" in t for t in tokens),"other optional memory knobs both OFF")
    need([t for t in tokens if "TRIPLEBIT_PRIVATE_PAIR_FENCE_ROUTING" in t]==([DELTA] if mode=="on" else []),"only experimental macro difference")
    return [x.replace(str(build),"<build>") for x in tokens if x!=DELTA]
def build(src,work,mode,core,compiler):
    b=work/mode;flags=DELTA if mode=="on" else ""
    cmd(["cmake","-S",src,"-B",b,"-G","Unix Makefiles","-DCMAKE_BUILD_TYPE:STRING=Release","-DBUILD_TESTING:BOOL=OFF","-DTRIPLEBIT_INSTALL_MEMORY_EXPLORER:BOOL=OFF","-DCMAKE_EXPORT_COMPILE_COMMANDS:BOOL=ON",f"-DCMAKE_CXX_COMPILER:FILEPATH={compiler}",f"-DCMAKE_CXX_FLAGS:STRING={flags}","-DCMAKE_CXX_COMPILER_LAUNCHER:STRING=","-DCMAKE_EXE_LINKER_FLAGS:STRING="],work)
    cache=read(b/"CMakeCache.txt").decode().splitlines()
    for x in (f"CMAKE_CXX_FLAGS:STRING={flags}","CMAKE_BUILD_TYPE:STRING=Release","BUILD_TESTING:BOOL=OFF","CMAKE_EXPORT_COMPILE_COMMANDS:BOOL=ON","TRIPLEBIT_INSTALL_MEMORY_EXPLORER:BOOL=OFF"):
        need(x in cache,f"exact cache {x}")
    db={}
    for e in json.loads(read(b/"compile_commands.json")):
        file=P(e["file"]).resolve(strict=True).relative_to(src).as_posix()
        tokens=e.get("arguments") or shlex.split(e["command"])
        need(file not in db and P(e["directory"]).resolve()==b and P(tokens[0]).resolve()==compiler and not any(x.startswith('@') for x in tokens),"exact compiler command")
        n=norm(tokens,b,mode)
        need([x for x in n if x.startswith(("-D","-U"))]==["-DNDEBUG"] and all(x in n for x in ("-O3","-std=c++20","-c","-o")),"uniform exact release flags")
        db[file]=n
    need(set(core+[HELPER]).issubset(db),"exact core/helper compile identities")
    cmd(["cmake","--build",b,"--parallel","2","--target",TARGET],work,timeout=720)
    lib=b/"libtriplebit_core.a";obj=b/"CMakeFiles"/(TARGET+".dir")/(HELPER+".o");binary=b/TARGET
    need(read(binary,16*MIB)[:4]==b"\x7fELF" and binary.stat().st_mode&0o111,"built native ELF")
    link=shlex.split(read(b/"CMakeFiles"/(TARGET+".dir")/"link.txt").decode())
    nlink=norm(link,b,mode)
    def linkpath(x):return (b/x).resolve() if not x.startswith('-') else None
    need(sum(linkpath(x)==obj for x in link)==1 and sum(linkpath(x)==lib for x in link)==1 and link.count("-o")==1 and linkpath(link[link.index("-o")+1])==binary,"actual exact archive/object link")
    members=cmd(["ar","t",lib],b).decode().splitlines()
    need(members==[P(x).name+".o" for x in core] and len(members)==len(set(members)),"exact archive membership")
    objects={b/"CMakeFiles"/"triplebit_core.dir"/(x+".o") for x in core}|{obj}
    need({x for x in b.rglob("*.o") if "CompilerIdCXX" not in x.as_posix()}==objects,"no excess built objects")
    hashes={}
    for path,n in zip(core,members):
        raw=cmd(["ar","p",lib,n],b,bound=32*MIB);h=sha(raw)
        need(h==sha(read(b/"CMakeFiles"/"triplebit_core.dir"/(path+".o"))),"exact archive object bytes")
        hashes[path]=h
    def deps_for(o):
        deps=read(o.with_suffix(".o.d")).decode().replace("\\\n"," ").split(":",1)[1]
        return sorted({P(b/x).resolve().relative_to(src).as_posix() for x in shlex.split(deps) if P(b/x).resolve().is_relative_to(src)})
    srcdeps=deps_for(obj)
    need(HELPER in srcdeps and "include/triplebit.hpp" in srcdeps and "src/storage/graph.hpp" not in srcdeps,"actual public-only helper source dependencies")
    coredeps={n:deps_for(b/"CMakeFiles"/"triplebit_core.dir"/(n+".o")) for n in core}
    need(all(n in ds for n,ds in coredeps.items()),"actual exact all core source dependencies")
    return binary,{"binary_sha256":sha(read(binary,16*MIB)),"size":binary.stat().st_size,"helper_object_sha256":sha(read(obj)),"core_sha256":sha(read(lib)),"core_members":hashes,"compile_commands":db,"link":nlink,"source_dependencies":srcdeps,"core_source_dependencies":coredeps}
def main():
    p=argparse.ArgumentParser();p.add_argument("--writer-sha256",required=True);p.add_argument("--fixture-sha256",required=True);p.add_argument("--script-sha256",required=True);x=p.parse_args()
    root=P.cwd().resolve();head=git(root,"rev-parse","HEAD").decode().strip()
    need(os.environ.get("GITHUB_REF")==f"refs/heads/{BRANCH}" and os.environ.get("GITHUB_SHA")==head and os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and os.environ.get("GITHUB_EVENT_NAME")=="push" and os.environ.get("RUNNER_OS")=="Linux","exact Linux first-attempt branch context")
    need(git(root,"rev-list","--parents","-n1",head).decode().split()==[head,BASE],"sole exact main parent")
    need(git(root,"rev-parse",BASE+"^{tree}").decode().strip()==TREE,"fixed product tree")
    base=leaves(root,BASE);proposed=leaves(root,head)
    need(all(base[n][1]==h for n,h in BASE_BLOBS.items()),"exact measured product blobs")
    changes={n for n in base.keys()|proposed.keys() if base.get(n)!=proposed.get(n)}
    need(changes==ADDED|{CI_CHANGE}|set(PRODUCT_BLOBS) and all(n not in base for n in ADDED),"only fixed validation additions and CI branch exclusion")
    old_ci=git(root,"show",BASE+":"+CI_CHANGE)
    new_ci=read(root/CI_CHANGE)
    need(new_ci==old_ci.replace(b"  push:\n",f"  push:\n    branches-ignore: [{BRANCH}]\n".encode(),1),"only specific validation branch ordinary-CI exclusion")
    need(all(proposed[n][1]==h and blob(read(root/n))==h for n,h in PRODUCT_BLOBS.items()),"exact previously qualified four PFR blobs")
    need(not git(root,"status","--porcelain","--untracked-files=all"),"checkout clean")
    files=({HELPER:x.writer_sha256,f"{PATH}/fixture.json":x.fixture_sha256,f"{PATH}/build_pair.py":x.script_sha256})
    for f,h in files.items():need(sha(read(root/f))==h and blob(read(root/f))==proposed[f][1],"pinned source/build script/fixture bytes")
    temp=P(os.environ["RUNNER_TEMP"]).resolve(strict=True);dest=temp/"pfr-pair";need(not dest.exists(),"fresh artifact output")
    compiler=P(shutil.which("c++") or "").resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="pfr-build-",dir=temp) as td:
        work=P(td).resolve();src=work/"source";src.mkdir()
        export(root,src,base)
        for n in PRODUCT_BLOBS:(src/n).write_bytes(read(root/n))
        cmake=read(src/"CMakeLists.txt");core=core_inventory(cmake)
        target=src/HELPER;target.parent.mkdir(parents=True);target.write_bytes(read(root/HELPER))
        fragment=f"\nadd_executable({TARGET} {HELPER})\ntarget_include_directories({TARGET} PRIVATE \"${{CMAKE_CURRENT_SOURCE_DIR}}/src\")\ntarget_link_libraries({TARGET} PRIVATE triplebit_core OpenSSL::Crypto)\n".encode()
        (src/"CMakeLists.txt").write_bytes(cmake+fragment)
        pair={}
        for mode in ("off","on"):
            binary,proof=build(src,work,mode,core,compiler);pair[mode]=proof
            out=dest/mode;out.mkdir(parents=True);shutil.copyfile(binary,out/TARGET);(out/TARGET).chmod(0o700)
        need(pair["off"]["compile_commands"]==pair["on"]["compile_commands"] and pair["off"]["link"]==pair["on"]["link"] and pair["off"]["helper_object_sha256"]==pair["on"]["helper_object_sha256"] and pair["off"]["source_dependencies"]==pair["on"]["source_dependencies"],"exact normalized pair controls and helper object")
        need(pair["off"]["core_source_dependencies"]==pair["on"]["core_source_dependencies"],"exact normalized all core dependencies")
        changed={n for n in core if pair["off"]["core_members"][n]!=pair["on"]["core_members"][n]}
        eligible={n for n,ds in pair["off"]["core_source_dependencies"].items() if "src/storage/graph.hpp" in ds}
        need({"src/storage/scan.cpp","src/storage/storage.cpp","src/storage/snapshot.cpp"}<=changed<=eligible,"exact changed object inventory constrained to graph-header dependencies")

        need(pair["off"]["binary_sha256"]!=pair["on"]["binary_sha256"] and pair["off"]["core_sha256"]!=pair["on"]["core_sha256"],"feature binaries differ")
        for f,(mode,oid) in base.items():
            raw=read(src/f)
            if f=="CMakeLists.txt":need(raw==cmake+fragment,"exact ephemeral fragment");raw=cmake
            need(blob(raw)==PRODUCT_BLOBS.get(f,oid),"product source unchanged during builds")
        need(sha(read(target))==x.writer_sha256 and set(f.relative_to(src).as_posix() for f in src.rglob('*') if f.is_file())==set(base)|{HELPER},"exact final source inventory")
        evidence={"kind":"pfr-fixed6291456-four-group-lossless-frequency-prework-long-build-only-v1","product":BASE,"product_tree":TREE,"head":head,"head_tree":git(root,"rev-parse","HEAD^{tree}").decode().strip(),"source_pins":files,"exact_product_blobs":PRODUCT_BLOBS,"compiler":str(compiler),"compiler_version":cmd([compiler,"--version"],work).decode(),"fixture":json.loads(read(root/f"{PATH}/fixture.json")),"ephemeral_cmake_fragment_sha256":sha(fragment),"ci":{"run_id":os.environ["GITHUB_RUN_ID"],"run_attempt":1,"job":os.environ["GITHUB_JOB"],"event":"push","ref":os.environ["GITHUB_REF"]},"prework_protocol":"b1-main-entry-grant-eof-v1","pair":pair,"changed_core_members":sorted(changed),"eligible_header_dependencies":sorted(eligible),"native_execution":False}
        ph=sha(canon(evidence))
        for mode in ("off","on"):
            out=dest/mode;manifest=out/"build-proof.json";manifest.write_bytes(canon({**evidence,"pair_evidence_sha256":ph,"mode":mode})+b'\n')
            (out/"SHA256SUMS").write_text(f"{sha(read(out/TARGET,16*MIB))}  {TARGET}\n{sha(read(manifest))}  build-proof.json\n")
        print(canon({"kind":evidence["kind"],"pair_evidence_sha256":ph,"head":head,"product":BASE,"binaries":{m:pair[m]["binary_sha256"] for m in pair},"native_execution":False}).decode())
if __name__=="__main__": main()
