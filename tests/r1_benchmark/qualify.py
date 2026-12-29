"""R1 branch-only shared-core build proof; no benchmark execution."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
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
PRODUCT_TREE="3acdef8dd62178e20ef81e71cdc21c03e0f40922"
BRANCH="refs/heads/validation/r1-reclaim-c659"
CORE="""src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp
src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp
src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp src/query/execution.cpp
src/query/explore.cpp src/query/parallel/parallel_scan.cpp src/query/parallel/query_workers.cpp
src/storage/storage.cpp src/storage/wal_changes.cpp src/storage/wal_dictionary.cpp src/storage/scan.cpp
src/storage/snapshot.cpp src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp""".split()
PRODUCT={"CMakeLists.txt","Makefile","src/storage/memory_generation.hpp","tests/memory_generation_reclaim.cpp"}
VALIDATION={".github/workflows/r1-validation.yml","tests/r1_benchmark/driver.cpp","tests/r1_benchmark/qualify.py","tests/r1_benchmark/inputs.json"}
DRIVER="tests/r1_benchmark/driver.cpp"
HDR={"include/triplebit.hpp","src/sparql/syntax.hpp","src/storage/memory_generation.hpp","src/storage/memory_session.hpp"}
OWNER="src/storage/memory_generation.hpp"
MIB=1024*1024

def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def file_sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def git_hash(kind,data):return hashlib.sha1(f"{kind} {len(data)}".encode()+b"\0"+data).hexdigest()
def checked(args,cwd=ROOT,timeout=30):
    return subprocess.check_output(list(map(str,args)),cwd=cwd,timeout=timeout)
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

def extract(commit,path,entries,skip=frozenset()):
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
            if name in skip:continue
            p=path/name;p.parent.mkdir(parents=True,exist_ok=True)
            with p.open("xb") as f:f.write(b)
            p.chmod(int(entries[name]["mode"],8)&0o777)
    need(seen==set(entries),"archive leaf inventory")
    return leaves(path)

def source_proof(expected_sha):
    need(sys.platform=="linux" and os.environ.get("GITHUB_EVENT_NAME")=="push" and os.environ.get("GITHUB_REF")==BRANCH,"wrong branch/event/runner")
    head=checked(["git","rev-parse","HEAD"]).decode().strip()
    need(head==os.environ.get("GITHUB_SHA"),"checkout not head")
    headers=checked(["git","cat-file","-p","HEAD"]).split(b"\n\n",1)[0].splitlines()
    need([x.decode().split()[1] for x in headers if x.startswith(b"parent ")]==[PARENT],"wrong sole parent")
    need(not checked(["git","status","--porcelain","--untracked-files=no"]),"dirty tracked sources")
    manifest=HERE/"inputs.json";need(file_sha(manifest)==expected_sha,"input manifest digest")
    pins=json.loads(manifest.read_text())
    need(pins["parent"]==PARENT and pins["base_tree"]==BASE_TREE and pins["product_tree"]==PRODUCT_TREE,"input manifest identity")
    need(set(pins["files"])==PRODUCT|{DRIVER,"tests/r1_benchmark/qualify.py"},"exact pinned files")
    for name,e in pins["files"].items():
        p=ROOT/name;need(p.is_file() and not p.is_symlink() and p.stat().st_size==e["size"] and file_sha(p)==e["sha256"] and git_hash("blob",p.read_bytes())==e["blob"],"input drift: "+name)
    need(set(checked(["git","diff","--name-only",PARENT,head]).decode().splitlines())==PRODUCT|VALIDATION,"unexpected changed source path")
    need(checked(["git","rev-parse",PARENT+"^{tree}"]).decode().strip()==BASE_TREE,"parent tree")
    tree=checked(["git","rev-parse","HEAD^{tree}"]).decode().strip()
    stock=read_git_tree(PARENT);cand=read_git_tree(head)
    need(len(stock)==1488 and len(cand)==1493,"source inventory")
    need(tree_hash(stock)==BASE_TREE and tree_hash(cand)==tree,"full source tree hashes")
    need(tree_hash({k:v for k,v in cand.items() if k not in VALIDATION})==PRODUCT_TREE,"unexpected candidate product tree")
    return head,tree,stock,cand

def dep_paths(compiler,src,flags,translation_unit,build,driver=False):
    raw=checked([compiler,*flags,"-MM","-MT","proof",translation_unit],cwd=build,timeout=30)
    need(len(raw)<256*1024,"dependency output limit")
    txt=raw.decode().replace("\\\n"," ")
    need(txt.startswith("proof:"),"dependency target")
    deps={}
    for item in shlex.split(txt[len("proof:"):]):
        p=(build/item).resolve(strict=True)
        if p==Path(translation_unit).resolve() and driver:
            name=DRIVER
        else:
            need(p.is_relative_to(src),"unexpected non-repository non-system dependency")
            name=p.relative_to(src).as_posix()
        need(name not in deps and p.is_file() and not p.is_symlink(),"unexpected dependency")
        deps[name]=file_sha(p)
    return deps

def core_db(src,build,compiler):
    db={}
    for e in json.loads((build/"compile_commands.json").read_text()):
        raw=e.get("arguments") or shlex.split(e["command"])
        path=Path(e["file"]).resolve()
        if not path.is_relative_to(src):raise RuntimeError("out-of-tree compile input")
        name=path.relative_to(src).as_posix()
        if name not in CORE:continue
        need(name not in db and raw[0]==str(compiler) and Path(e["directory"]).resolve()==build,"core compiler/path")
        need(raw.count("-c")==1 and raw.count("-o")==1 and raw[-2:]==["-c",str(path)],"unexpected compile command suffix")
        o=raw.index("-o")
        need(raw[o+1]=="CMakeFiles/triplebit_core.dir/"+name+".o","core object target")
        flags=raw[1:o]+raw[o+2:-2]
        need(flags==["-I"+str(src/"include"),"-I"+str(src/"src"),"-O3","-DNDEBUG","-std=c++20"],"unexpected core compile flags: "+repr(flags))
        db[name]=flags
    need(set(db)==set(CORE),"21 core compile command inventory")
    return db

def main():
    parser=argparse.ArgumentParser();parser.add_argument("--input-sha",required=True);parser.add_argument("--output",type=Path,required=True);a=parser.parse_args()
    need(__debug__ and not os.environ.get("PYTHONOPTIMIZE"),"unoptimized Python required")
    start=time.monotonic();deadline=start+900
    output=a.output.resolve();run_temp=Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
    need(output.parent==run_temp and not output.exists(),"fresh bounded artifact destination")
    scope=Path(tempfile.mkdtemp(prefix="triplebit-r1-",dir=run_temp))
    receipts={};serial=0
    def run(label,cmd,cwd=scope,limit=120):
        nonlocal serial
        serial+=1
        need(time.monotonic()<deadline,"overall validation wall limit")
        path=scope/f"{serial:02d}-{label}.log"
        with path.open("xb") as stream:
            proc=subprocess.Popen(list(map(str,cmd)),cwd=cwd,stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
            try:
                until=min(deadline,time.monotonic()+limit)
                while proc.poll() is None:
                    need(time.monotonic()<until,label+" wall limit")
                    need(path.stat().st_size<=8*MIB,label+" log limit")
                    time.sleep(.1)
                need(path.stat().st_size<=8*MIB,label+" final log limit")
                need(proc.returncode==0,label+" unexpected exit")
                try:os.killpg(proc.pid,0)
                except ProcessLookupError:pass
                else:raise RuntimeError(label+" process group still alive")
            except BaseException:
                try:os.killpg(proc.pid,signal.SIGKILL)
                except ProcessLookupError:pass
                proc.wait(timeout=5)
                print(path.read_bytes()[-16384:].decode(errors="replace"),file=sys.stderr)
                raise
        receipts[label]={"exit":0,"log_sha256":file_sha(path)}
        print(f"{label}: PASS log_sha256={receipts[label]['log_sha256']}",flush=True)
        return path.read_text(errors="strict")
    head,tree,stock,cand=source_proof(a.input_sha)
    base=scope/"A-source";candidate=scope/"B-source"
    base_entries=extract(PARENT,base,stock);candidate_entries=extract(head,candidate,cand,VALIDATION)
    need(len(base_entries)==1488 and tree_hash(base_entries)==BASE_TREE and len(candidate_entries)==1489 and tree_hash(candidate_entries)==PRODUCT_TREE,"physical source tree identity")
    need({k for k in set(base_entries)|set(candidate_entries) if base_entries.get(k)!=candidate_entries.get(k)}==PRODUCT,"exact four product changes")
    compiler=Path(os.path.abspath(shutil.which("g++") or "missing"))
    need(compiler.name=="g++" and compiler.is_file() and os.access(compiler,os.X_OK),"missing g++ driver")
    compiler_proof={"path":str(compiler),"sha256":file_sha(compiler.resolve()),"version":checked([compiler,"--version"]).decode().splitlines()[0]}
    builds={}
    databases={}
    for label,src in [("stock",base),("candidate",candidate)]:
        build=scope/(label+"-build");builds[label]=build
        run(label+"-configure",["cmake","-G","Unix Makefiles","-S",src,"-B",build,"-DCMAKE_BUILD_TYPE=Release","-DBUILD_TESTING=OFF","-DTRIPLEBIT_INSTALL_MEMORY_EXPLORER=OFF","-DCMAKE_EXPORT_COMPILE_COMMANDS=ON","-DCMAKE_CXX_COMPILER="+str(compiler),"-DCMAKE_CXX_COMPILER_LAUNCHER=","-DCMAKE_CXX_FLAGS="],limit=60)
        databases[label]=core_db(src,build,compiler)
    core_dependencies={}
    for unit in CORE:
        a_dep=dep_paths(compiler,base,databases["stock"][unit],base/unit,builds["stock"])
        b_dep=dep_paths(compiler,candidate,databases["candidate"][unit],candidate/unit,builds["candidate"])
        need(a_dep==b_dep and unit in a_dep and OWNER not in a_dep,"different shared-core dependency closure: "+unit)
        need(all(base_entries[k]["sha256"]==h and candidate_entries[k]["sha256"]==h for k,h in a_dep.items()),"core dependency pin mismatch")
        core_dependencies[unit]=a_dep
    # Build exactly one core archive and use it unchanged for both helpers.
    run("same-core-build",["cmake","--build",builds["stock"],"--parallel","2","--target","triplebit_core"],limit=450)
    archive=builds["stock"]/"libtriplebit_core.a";need(archive.is_file() and 0<archive.stat().st_size<=64*MIB,"core archive bound")
    members=checked(["ar","t",archive]).decode().splitlines()
    expected=[Path(x).name+".o" for x in CORE]
    need(members==expected and len(set(members))==21,"core archive member identity")
    core_hash=file_sha(archive);driver=HERE/"driver.cpp";helper_results={}
    output.mkdir(mode=0o700)
    for label,src in [("stock",base),("candidate",candidate)]:
        build=builds[label];flags=["-I"+str(src/"include"),"-I"+str(src/"src"),"-O3","-DNDEBUG","-std=c++20"]
        if label=="candidate":flags.append("-DR1_CANDIDATE=1")
        deps=dep_paths(compiler,src,flags,driver,build,driver=True)
        need(set(deps)==HDR|{DRIVER} and deps[DRIVER]==file_sha(driver),"exact helper dependency set")
        need(all(deps[k]==(base_entries if label=="stock" else candidate_entries)[k]["sha256"] for k in HDR),"helper dependency pin mismatch")
        obj=scope/(label+".o")
        run(label+"-helper-compile",[compiler,*flags,"-c",driver,"-o",obj],limit=60)
        dest=output/("r1-"+label)
        run(label+"-helper-link",[compiler,"-O3","-DNDEBUG",obj,archive,"-lpcre2-8","-lcrypto","-pthread","-o",dest],limit=60)
        need(file_sha(archive)==core_hash,"shared archive altered")
        data=dest.read_bytes();need(0<len(data)<=16*MIB and data[:6]==b"\x7fELF\x02\x01" and data[18:20]==b">\0","bounded Linux x86_64 ELF")
        helper_results[label]={"name":dest.name,"size":len(data),"sha256":sha(data),"object_sha256":file_sha(obj),"dependencies":deps,"compile_flags":[x.replace(str(src),"<source>") for x in flags],"shared_core_sha256":core_hash}
    need(helper_results["stock"]["dependencies"][OWNER]!=helper_results["candidate"]["dependencies"][OWNER],"candidate owner header not selected")
    need(all(helper_results["stock"]["dependencies"][k]==helper_results["candidate"]["dependencies"][k] for k in (HDR|{DRIVER})-{OWNER}),"non-owner helper dependency changed")
    # Deterministic fixture only; these are correctness tests, not timing workloads.
    for label,test,expected_text in [
        ("candidate-owner","tests/memory_generation.cpp","PASS volatile 2/4/8 readers, atomic old/new, serialized writer, bounds and lifetime\n"),
        ("candidate-reclaim","tests/memory_generation_reclaim.cpp","PASS tracked old-generation release after unlock, strict completion fence, cap2/3 and old pins\n")]:
        testbin=scope/label
        run(label+"-compile",[compiler,"-I"+str(candidate/"include"),"-I"+str(candidate/"src"),"-O3","-DNDEBUG","-std=c++20",candidate/test,archive,"-lpcre2-8","-lcrypto","-pthread","-o",testbin],limit=60)
        out=run(label+"-correctness",[testbin],limit=30)
        need(out==expected_text,"fixture exact pass output")
    need(leaves(base)==base_entries and leaves(candidate)==candidate_entries,"source changed during build")
    need(not checked(["git","status","--porcelain","--untracked-files=no"]),"tracked source changed")
    need(file_sha(archive)==core_hash and time.monotonic()<deadline,"final archive/deadline")
    proof={"kind":"r1-shared-core-build-v1","source":head,"tree":tree,"parent":PARENT,"base_tree":BASE_TREE,"candidate_product_tree":PRODUCT_TREE,"inputs_sha256":a.input_sha,"compiler":compiler_proof,"core_dependencies":core_dependencies,"core_archive":{"sha256":core_hash,"size":archive.stat().st_size,"members":members},"helpers":helper_results,"same_core_21_tus":True,"only_owner_header_diff_and_candidate_selector":True,"functional_checks":receipts,"performance_benchmark_executed":False}
    (output/"manifest.json").write_text(json.dumps(proof,indent=2,sort_keys=True)+"\n")
    names=["r1-stock","r1-candidate","manifest.json"];(output/"SHA256SUMS").write_text("".join(f"{file_sha(output/n)}  {n}\n" for n in names))
    print("PASS exact R1 shared-core build and deterministic correctness; no hosted benchmark",flush=True)
if __name__=="__main__":main()
