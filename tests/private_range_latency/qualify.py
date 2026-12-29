"""Branch-only matched Release range latency artifact; no timing."""
import hashlib,json,os,pathlib,re,shlex,shutil,subprocess,sys
import range_latency_fixture as fixture
PARENT="adcb63a1fd9553fd06ae578704d7ea411b11f11f"
BASE_TREE="d3803f372df07e23babe7dde6c330f9440565004"
BRANCH="refs/heads/validation/range-latency-adcb63a1"
MACRO="TRIPLEBIT_PRIVATE_RANGE_OFFSET_REUSE"
ROOT=pathlib.Path(__file__).resolve().parents[2]
HERE=pathlib.Path(__file__).resolve().parent
CORE="""src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp
src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp
src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp src/query/execution.cpp
src/query/explore.cpp src/query/parallel/parallel_scan.cpp src/query/parallel/query_workers.cpp
src/storage/storage.cpp src/storage/wal_changes.cpp src/storage/wal_dictionary.cpp src/storage/scan.cpp
src/storage/snapshot.cpp src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp""".split()
CHANGES={"CMakeLists.txt",".github/workflows/range-latency-build.yml",
         "tests/private_range_latency/range_latency_fixture.py",
         "tests/private_range_latency/range_latency_worker.cpp",
         "tests/private_range_latency/qualify.py"}
PIN_BLOBS={"src/storage/scan.cpp":"887a3bfc9552ad537ab1fb15be62a2a7cc0c0bbd",
           "src/storage/storage.cpp":"d76331eb1796d8db3d8cf352ac0dc0931b0bea9e",
           "src/storage/graph.hpp":"efa20f720a499d0e51de7b06c899f048e8e0358f",
           "src/cli/worker_deadline.hpp":"a4bf603f46b380c46cc2a1cc6eca0e7cffdada88",
           "include/triplebit.hpp":"9356be6b7a1e97e1f7d1a83572253cb3c1820241"}
PIN_SHA={"src/storage/scan.cpp":"2517d2cad064d479c6dd9d02bdad383a0e48b03ffca4baf2cf4401aad4638594",
         "tests/private_range_latency/range_latency_fixture.py":"876cbc3fd1c170a352c8b457a5c198216105dca81a7d7d60219a41c82ef4a98c",
         "tests/private_range_latency/range_latency_worker.cpp":"a27582925ca9d5958cf9d9c39ffd7a498f013ff839a3939cd4f0282104538fb1"}
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def sha(p):return hashlib.file_digest(pathlib.Path(p).open("rb"),"sha256").hexdigest()
def sha_bytes(b):return hashlib.sha256(b).hexdigest()
def blob(p):
    b=p.read_bytes();return hashlib.sha1(("blob "+str(len(b))+"\0").encode()+b).hexdigest()
def run(args,timeout=90,**kw):
    return subprocess.run([str(x) for x in args],cwd=ROOT,check=True,timeout=timeout,**kw)
def check(args,**kw):
    return run(args,stdout=subprocess.PIPE,**kw).stdout
def git(*args):return check(["git",*args]).decode().strip()
def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":")).encode()
def normalize(args,mode,build):
    m="-D"+MACRO+"=1"
    hits=[x for x in args if MACRO in x]
    need(hits==([m] if mode=="on" else []),"offset macro exact token")
    need(not any("TRIPLEBIT_FORCE_SCALAR_ID_DECODE" in x or "TRIPLEBIT_PRIVATE_SWAR_ID_DECODE" in x for x in args),"SWAR defaults only")
    def norm(x):return x.replace(str(build),"<BUILD>").replace(build.name,"<BUILD>")
    return [norm(x) for x in args if x!=m]
def proof(mode,build):
    entries=json.loads((build/"compile_commands.json").read_text())
    seen={};actual=[]
    for e in entries:
        args=e.get("arguments") or shlex.split(e["command"])
        src=pathlib.Path(e["file"]).resolve().relative_to(ROOT).as_posix()
        norm=normalize(args,mode,build)
        # Key includes normalized output token; distinct targets may share a source.
        idx=norm.index("-o");key=src+"|"+norm[idx+1]
        need(key not in seen,"duplicate configured TU")
        seen[key]={"tokens":norm,"source_blob":blob(ROOT/src),"source_sha256":sha(ROOT/src)}
        actual.append(src)
    for src in CORE+["src/cli/main.cpp","tests/private_range_latency/range_latency_worker.cpp"]:
        need(actual.count(src)==1,"exact product/worker source inventory "+src)
    core=build/"libtriplebit_core.a"
    expected=[pathlib.Path(src).name+".o" for src in CORE]
    members=check(["ar","t",core]).decode().splitlines()
    need(members==expected,"core member inventory/order")
    objects={src:sha(build/"CMakeFiles/triplebit_core.dir"/(src+".o")) for src in CORE}
    links={}
    for target in ("triplebit","triplebit_range_latency_worker"):
        link=shlex.split((build/"CMakeFiles"/(target+".dir")/"link.txt").read_text())
        links[target]=normalize(link,mode,build)
        need(sum(z.endswith("libtriplebit_core.a") for z in links[target])==1,"one linked core")
    return {"compile_db":seen,"link_tokens":links,"core_members":members,"core_sha256":sha(core),"objects":objects}
def batch(worker,mode,snapshot,metadata,oracle,rdf):
    full="SELECT ?s ?p ?o { ?s ?p ?o } ORDER BY ?s ?p ?o"
    specs=[("Q","full-first",full,rdf,None)]
    for key,a in metadata["classes"].items():
        specs.append(("Q",key,a["query"],oracle[key],a))
        specs.append(("P",key,a["query"],oracle[key],a))
    specs.append(("Q","full-last",full,rdf,None))
    payload=b"".join((kind+" "+str(len(q.encode()))+"\n").encode()+q.encode() for kind,_,q,_,_ in specs)+b"X\n"
    out=check([worker,mode,snapshot],input=payload)
    import io
    stream=io.BytesIO(out)
    need(stream.readline()==f"READY {mode} {metadata['distinct']}\n".encode(),"worker ready")
    results={}
    for i,(kind,key,_,truth,a) in enumerate(specs):
        parts=stream.readline().decode("ascii").split()
        need(len(parts)==10 and parts[0]==("PROFILE" if kind=="P" else "OK"),"frame header")
        seq,rows,size,*counters=map(int,parts[1:])
        need(seq==i and 0<=size<=2*1024**2 and len(counters)==6 and min(counters)>=0,"frame values")
        body=stream.read(size);need(body==truth,"exact independent result "+key)
        expected=metadata["distinct"] if a is None else a["result_rows"]
        need(rows==expected,"exact row count")
        need(kind=="P" or counters==[0]*6,"timed command cannot profile")
        results[kind+"-"+key]={"rows":rows,"bytes":size,"sha256":sha_bytes(body),"counters":counters}
    need(stream.readline()==f"END {len(specs)}\n".encode() and stream.read()==b"","exact EOF")
    return results
def main():
    need(sys.platform=="linux" and os.environ.get("GITHUB_EVENT_NAME")=="push"
         and os.environ.get("GITHUB_REF")==BRANCH,"authorized CI branch only")
    head=git("rev-parse","HEAD");tree=git("rev-parse","HEAD^{tree}")
    need(head==os.environ.get("GITHUB_SHA") and git("rev-parse","HEAD^")==PARENT
         and git("rev-parse",PARENT+"^{tree}")==BASE_TREE,"exact parent/ref")
    need(len(git("rev-list","--parents","-n1",head).split())==2,"sole parent")
    need(set(git("diff","--name-only",PARENT,head).splitlines())==CHANGES,"exact changed paths")
    need(not git("status","--porcelain","--untracked-files=no"),"dirty tracked source")
    for path,h in PIN_BLOBS.items():need(blob(ROOT/path)==h,"source blob "+path)
    for path,h in PIN_SHA.items():need(sha(ROOT/path)==h,"source SHA "+path)
    # Optional harness target append must be the only change to CMake.
    baseline=check(["git","show",PARENT+":CMakeLists.txt"])
    need((ROOT/"CMakeLists.txt").read_bytes()==baseline+b"\n"+b"""option(TRIPLEBIT_PRIVATE_RANGE_LATENCY_BUILD "Private range worker only" OFF)
if(TRIPLEBIT_PRIVATE_RANGE_LATENCY_BUILD)
    add_executable(triplebit_range_latency_worker tests/private_range_latency/range_latency_worker.cpp)
    target_include_directories(triplebit_range_latency_worker PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
    target_link_libraries(triplebit_range_latency_worker PRIVATE triplebit_core)
endif()
""","exact CMake append")
    compiler=pathlib.Path(shutil.which("g++")).resolve()
    need(compiler.is_file(),"compiler")
    abi=check([compiler,"-dM","-E","-x","c++","-std=c++20","/dev/null"]).decode()
    need("#define __cplusplus 202002L" in abi,"C++20 ABI")
    scratch=pathlib.Path(os.environ["RUNNER_TEMP"])/"range-latency-build"
    scratch.mkdir()
    artifact=scratch/"artifact";artifact.mkdir()
    proof_modes={}
    for mode in ("off","on"):
        b=scratch/("build-"+mode)
        flags="" if mode=="off" else "-D"+MACRO+"=1"
        run(["cmake","-S",ROOT,"-B",b,"-DCMAKE_BUILD_TYPE=Release","-DBUILD_TESTING=OFF",
             "-DTRIPLEBIT_PRIVATE_RANGE_LATENCY_BUILD=ON","-DCMAKE_EXPORT_COMPILE_COMMANDS=ON",
             "-DCMAKE_CXX_COMPILER="+str(compiler),"-DCMAKE_CXX_FLAGS="+flags,"-G","Unix Makefiles"])
        run(["cmake","--build",b,"--parallel","2","--target","triplebit","triplebit_range_latency_worker"],timeout=1200)
        proof_modes[mode]=proof(mode,b)
        for src,name in (("triplebit","cli"),("triplebit_range_latency_worker","worker")):
            dest=artifact/f"range-{name}-{mode}";shutil.copyfile(b/src,dest);dest.chmod(0o755)
            h=dest.read_bytes()[:20];need(h[:6]==b"\x7fELF\x02\x01" and h[18:20]==b">\0","ELF64 x86_64")
    a,b=[proof_modes[k] for k in ("off","on")]
    need(a["compile_db"]==b["compile_db"] and a["link_tokens"]==b["link_tokens"],"same source/flags/links")
    for name in ("cli","worker"):
        need(sha(artifact/f"range-{name}-off")!=sha(artifact/f"range-{name}-on"),"two distinct builds")
    semantic={};fixtures={}
    for incoming in (False,True):
        m,nt,rdf,oracle=fixture.model(incoming,True)
        direction=m["direction"];ntpath=artifact/(direction+".nt");ntpath.write_bytes(nt)
        snapshot=artifact/(direction+".tb")
        workers={mode:artifact/f"range-worker-{mode}" for mode in ("off","on")}
        need(check([workers["off"],"build",ntpath,snapshot])==f"BUILT {m['distinct']}\n".encode(),"build fixture")
        before=sha(snapshot);need(0<snapshot.stat().st_size<=16*1024**2,"bounded snapshot")
        fixtures[direction]=m
        for access in ("eager","disk"):
            p={mode:batch(w,access,snapshot,m,oracle,rdf) for mode,w in workers.items()}
            for key,x in p["off"].items():
                y=p["on"][key]
                need((x["rows"],x["bytes"],x["sha256"])==(y["rows"],y["bytes"],y["sha256"]),"exact result "+key)
                l=x["counters"];r=y["counters"]
                need(l[:5]==r[:5] and r[5]<=l[5],"exact logical counters / nonincrease "+key)
                if key=="P-broad-control":need(l==r,"broad control exact")
            semantic[direction+"-"+access]=p
        need(sha(snapshot)==before and set(x.name for x in artifact.iterdir() if x.name.startswith(direction+"."))=={direction+".nt",direction+".tb"},"snapshot unchanged/no sidecar")
    need(not git("status","--porcelain","--untracked-files=no"),"tracked source drift")
    members={p.name:{"size":p.stat().st_size,"sha256":sha(p)} for p in sorted(artifact.iterdir())}
    manifest={"kind":"range-latency-release-pair-v1","source":head,"tree":tree,"parent":PARENT,"base_tree":BASE_TREE,
        "branch":BRANCH,"run_id":int(os.environ["GITHUB_RUN_ID"]),"run_attempt":int(os.environ["GITHUB_RUN_ATTEMPT"]),
        "same_source_macro_off_on":True,"swar_default_both":True,"timed_benchmark_executed":False,
        "compiler":{"path":str(compiler),"sha256":sha(compiler),"version":check([compiler,"--version"]).decode(),
                    "cxx_standard":"202002L"},"core_tus":len(CORE),"proof":proof_modes,"fixtures":fixtures,
        "semantic":semantic,"files":members}
    (artifact/"manifest.json").write_bytes(canon(manifest)+b"\n")
    (artifact/"SHA256SUMS").write_text("".join(f"{sha(p)}  {p.name}\n" for p in sorted(artifact.iterdir())))
    print("QUALIFIED Release worker and CLI pair; exact unprofiled and profiled fixture semantics; no benchmark executed")
if __name__=="__main__":main()
