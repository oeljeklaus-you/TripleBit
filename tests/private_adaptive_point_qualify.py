"""A0 paired Release owner worker build-only proof; no timing."""
import hashlib,json,os,pathlib,re,shlex,shutil,subprocess,sys,io
ROOT=pathlib.Path(__file__).resolve().parents[1]
PARENT="1c937500c0a47107cddea98dbf7bafb86a2f3a6b"
FIX_PARENT="b9ee076100a59df7f84007b4ece8507df6d12b1d"
FIX_TREE="1c37d3e7694e39c63fb77a4cb92b34cfe787d8ec"
BASE_TREE="05b8a6bf2f61db42254b8cb7415eeef635c61b64"
BRANCH="refs/heads/validation/a0-adaptive-point-1c937500"
MACRO="TRIPLEBIT_PRIVATE_ADAPTIVE_POINT_INDEX"
CORE="""src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp
src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp
src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp src/query/execution.cpp
src/query/explore.cpp src/query/parallel/parallel_scan.cpp src/query/parallel/query_workers.cpp
src/storage/storage.cpp src/storage/wal_changes.cpp src/storage/wal_dictionary.cpp src/storage/scan.cpp
src/storage/snapshot.cpp src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp""".split()
CHANGES={"src/query/adaptive_point_index.hpp","src/query/execution.cpp","src/storage/memory_generation.hpp",
 "tests/private_adaptive_point.cpp","tests/private_adaptive_point_worker.cpp","tests/private_adaptive_point_qualify.py",
 "tests/private_adaptive_point.mk","tests/private_adaptive_point_fixture.py","CMakeLists.txt",".github/workflows/a0-adaptive-validation.yml"}
PINS={
  "tests/private_adaptive_point.cpp": "cd515c1f51d656b059200f48be405a112ae73ec059761591effaafc67c1a2cef",
  "tests/private_adaptive_point_worker.cpp": "950b97cc391bfb833a867fe237069ab63e9c5fff55986256e93651df037e7ad8",
  "tests/private_adaptive_point.mk": "dc01dfe36a85ddf48e48bddd2c18dd537c9b2a228fb52c9331f97ac37accf314",
  "tests/private_adaptive_point_fixture.py": "955be1afb797aa3ab94ba397d13ce352b0677846da9c278e076500ce7bf3dfdb",
  "CMakeLists.txt": "b166be6b583541b1b958f2e918a106cb2311d01e89ae5bbe5b6b0045fb6b0bca",
  "src/query/adaptive_point_index.hpp": "6412a0afdd61235eaf35c032d9293598d75675650f5f7265cb0cb74c7b0dc0fc",
  "src/query/execution.cpp": "3ebe070fa2ffa0a2152909ff65dc2293443fa03d16c3078c122379571cbb4bf1",
  "src/storage/memory_generation.hpp": "ee65129d11428dd694a8e625066979b2fc352c210cde278bf26b4c39d38a3219"
}
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def sha(p):
    with pathlib.Path(p).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def h(b):return hashlib.sha256(b).hexdigest()
def blob(p):
    b=p.read_bytes();return hashlib.sha1(("blob "+str(len(b))+"\0").encode()+b).hexdigest()
def run(args,timeout=180,**kw):
    return subprocess.run([str(x) for x in args],cwd=ROOT,check=True,timeout=timeout,**kw)
def check(args,**kw):return run(args,stdout=subprocess.PIPE,**kw).stdout
def git(*args):return check(["git",*args]).decode().strip()
def canon(v):return json.dumps(v,sort_keys=True,separators=(",",":")).encode()
def strip_off(text):
    inside=False;skip=False;out=[]
    for line in text.splitlines(keepends=True):
        if line==f"#if defined({MACRO}) && {MACRO}\n":
            need(not inside,"nested A0 guard");inside=True;skip=True;continue
        if inside and line=="#else\n":need(skip,"double else");skip=False;continue
        if inside and line=="#endif\n":inside=False;skip=False;continue
        if not skip:out.append(line)
    need(not inside,"unterminated guard");return "".join(out)
def norm(args,mode,b):
    marker="-D"+MACRO+"=1";hits=[x for x in args if MACRO in x]
    need(hits==([marker] if mode=="on" else []),"exact macro token")
    need(not any("TRIPLEBIT_FORCE_SCALAR_ID_DECODE" in x or "TRIPLEBIT_PRIVATE_SWAR_ID_DECODE" in x for x in args),"SWAR default")
    return [x.replace(str(b),"<BUILD>").replace(b.name,"<BUILD>") for x in args if x!=marker]
def proof(mode,b):
    seen={};sources=[]
    for e in json.loads((b/"compile_commands.json").read_text()):
        args=e.get("arguments") or shlex.split(e["command"])
        src=pathlib.Path(e["file"]).resolve().relative_to(ROOT).as_posix()
        c=norm(args,mode,b);key=src+"|"+c[c.index("-o")+1]
        need(key not in seen,"configured TU distinct")
        seen[key]={"tokens":c,"sha256":sha(ROOT/src),"blob":blob(ROOT/src)}
        sources.append(src)
    for src in CORE+["tests/private_adaptive_point_worker.cpp"]:
        need(sources.count(src)==1,"exact core/worker inventory "+src)
    archive=b/"libtriplebit_core.a"
    members=check(["ar","t",archive]).decode().splitlines()
    need(members==[pathlib.Path(src).name+".o" for src in CORE],"exact core order")
    obj={src:sha(b/"CMakeFiles/triplebit_core.dir"/(src+".o")) for src in CORE}
    link=norm(shlex.split((b/"CMakeFiles/triplebit_a0_worker.dir/link.txt").read_text()),mode,b)
    need(sum(t.endswith("libtriplebit_core.a") for t in link)==1,"one linked core")
    return {"compile_db":seen,"core_members":members,"core_objects":obj,"core_sha256":sha(archive),"link_tokens":link}
def semantic(worker,mode):
    # Small exact protocol smoke separate from the native targeted suite.
    # No timing; no forced admission; worker must be raw matched Store owner.
    frames=[
       ("U","INSERT DATA { <urn:a> <urn:p> <urn:b> . <urn:a> <urn:seed> <urn:b> . }",1,1,b"2 0\n"),
       ("Q","SELECT ?s ?o { ?s <urn:seed> ?o . ?s <urn:p> ?o }",1,1,b"<urn:a>\t<urn:b>\n"),
       ("A","ASK { <urn:a> <urn:p> <urn:b> }",1,1,b"TRUE\n"),
       ("U","INSERT DATA { <urn:a> <urn:p> <urn:b> . }",1,1,b"0 0\n"),
       ("D","",1,1,None),
       ("U","DELETE DATA { <urn:a> <urn:p> <urn:b> . }",2,1,b"0 1\n"),
       ("Q","SELECT ?s ?o { ?s <urn:seed> ?o . ?s <urn:p> ?o }",2,0,b""),
       ("A","ASK { <urn:a> <urn:p> <urn:b> }",2,1,b"FALSE\n"),
       ("D","",2,1,None)]
    request=b"".join((kind+" "+str(len(q.encode()))+"\n").encode()+q.encode() if kind!="D" else b"D\n"
                      for kind,q,_,_,_ in frames)+b"X\n"
    out=check([worker],input=request)
    bio=io.BytesIO(out)
    need(re.fullmatch(rb"READY a0-v1 [0-9]+-[0-9]+-[0-9]+-[0-9]+ 0\n",bio.readline()) is not None,"ready epoch")
    result=[]
    for i,(kind,q,rev,rows,expected) in enumerate(frames):
        hdr=bio.readline().decode().split()
        need(len(hdr)==6 and hdr[:2]==["OK",kind],"response frame")
        seq,version,n,size=map(int,hdr[2:])
        need((seq,version,n)==(i,rev,rows) and 0<=size<=2*1024**2,"response accounting")
        body=bio.read(size);need(len(body)==size,"response length")
        if kind=="D":
            fields=body.decode().split()
            need(fields[0]==mode.upper() and fields[1:]==["0"]*15,"cold ineligible diagnostics")
        else:need(body==expected,"independent exact Q/A/U")
        result.append({"kind":kind,"seq":i,"version":rev,"rows":rows,"sha256":h(body),"bytes":size})
    need(bio.readline()==f"END {len(frames)} 2\n".encode() and bio.read()==b"","exact EOF")
    return result
def main():
    need(sys.platform=="linux" and os.environ.get("GITHUB_REF")==BRANCH and os.environ.get("GITHUB_EVENT_NAME")=="push","exact branch/event")
    head=git("rev-parse","HEAD");tree=git("rev-parse","HEAD^{tree}")
    need(head==os.environ.get("GITHUB_SHA") and git("rev-parse","HEAD^")==FIX_PARENT and len(git("rev-list","--parents","-n1",head).split())==2,"exact correction parent")
    need(git("rev-parse",FIX_PARENT+"^")==PARENT and len(git("rev-list","--parents","-n1",FIX_PARENT).split())==2 and git("rev-parse",FIX_PARENT+"^{tree}")==FIX_TREE and git("rev-parse",PARENT+"^{tree}")==BASE_TREE,"exact base/correction ancestry")
    need(set(git("diff","--name-only",FIX_PARENT,head).splitlines())=={"tests/private_adaptive_point.cpp","tests/private_adaptive_point_qualify.py",".github/workflows/a0-adaptive-validation.yml"},"test/proof correction only")
    need(set(git("diff","--name-only",PARENT,head).splitlines())==CHANGES,"exact staged scope")
    need(not git("status","--porcelain","--untracked-files=no"),"clean tracked source")
    for path,pin in PINS.items():need(sha(ROOT/path)==pin,"source SHA "+path)
    for path in ("src/query/execution.cpp","src/storage/memory_generation.hpp"):
        need(strip_off((ROOT/path).read_text()).encode()==check(["git","show",PARENT+":"+path]),"macro OFF original source "+path)
    compiler=pathlib.Path(shutil.which("g++")).resolve()
    abi=check([compiler,"-dM","-E","-x","c++","-std=c++20","/dev/null"]).decode()
    need("#define __cplusplus 202002L" in abi,"C++20 ABI")
    base=pathlib.Path(os.environ["RUNNER_TEMP"])/"a0-pair";base.mkdir()
    artifact=base/"artifact";artifact.mkdir()
    pair={};smoke={}
    for mode in ("off","on"):
        b=base/("build-"+mode)
        flags="" if mode=="off" else "-D"+MACRO+"=1"
        run(["cmake","-S",ROOT,"-B",b,"-DCMAKE_BUILD_TYPE=Release","-DBUILD_TESTING=OFF",
            "-DTRIPLEBIT_PRIVATE_A0_WORKER_BUILD=ON","-DCMAKE_EXPORT_COMPILE_COMMANDS=ON",
            "-DCMAKE_CXX_COMPILER="+str(compiler),"-DCMAKE_CXX_FLAGS="+flags,"-G","Unix Makefiles"])
        run(["cmake","--build",b,"--parallel","2","--target","triplebit_a0_worker"],timeout=1200)
        pair[mode]=proof(mode,b)
        out=artifact/("a0-worker-"+mode);shutil.copyfile(b/"triplebit_a0_worker",out);out.chmod(0o755)
        hd=out.read_bytes()[:20];need(hd[:6]==b"\x7fELF\x02\x01" and hd[18:20]==b">\0","ELF64 x86_64")
        smoke[mode]=semantic(out,mode)
    a,b=[pair[x] for x in ("off","on")]
    need(a["compile_db"]==b["compile_db"] and a["link_tokens"]==b["link_tokens"],"same source/flags/link")
    need(sha(artifact/"a0-worker-off")!=sha(artifact/"a0-worker-on"),"distinct binaries")
    need([x for x in smoke["off"] if x["kind"]!="D"]==[x for x in smoke["on"] if x["kind"]!="D"],"equal semantic work")
    shutil.copyfile(ROOT/"tests/private_adaptive_point_fixture.py",artifact/"fixture.py")
    need(not git("status","--porcelain","--untracked-files=no"),"unchanged tracked source")
    files={p.name:{"size":p.stat().st_size,"sha256":sha(p)} for p in sorted(artifact.iterdir())}
    manifest={"kind":"a0-release-owner-pair-v1","source":head,"tree":tree,"parent":FIX_PARENT,"base_commit":PARENT,"base_tree":BASE_TREE,
      "branch":BRANCH,"run_id":int(os.environ["GITHUB_RUN_ID"]),"run_attempt":int(os.environ["GITHUB_RUN_ATTEMPT"]),
      "same_source_macro_off_on":True,"swar_default_both":True,"timed_benchmark_executed":False,
      "compiler":{"path":str(compiler),"sha256":sha(compiler),"version":check([compiler,"--version"]).decode(),"cxx_standard":"202002L"},
      "core_tus":len(CORE),"proof":pair,"semantic_smoke":smoke,"files":files}
    (artifact/"manifest.json").write_bytes(canon(manifest)+b"\n")
    (artifact/"SHA256SUMS").write_text("".join(f"{sha(p)}  {p.name}\n" for p in sorted(artifact.iterdir())))
    print("QUALIFIED A0 matched owner workers; exact semantics, no benchmark executed")
if __name__=="__main__":main()
