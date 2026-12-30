"""Exact isolated WAS product focused correctness, diagnostic counters separate. No timing."""
import argparse, hashlib, json, os, pathlib, re, shlex, shutil, subprocess, tempfile
P=pathlib.Path
BASE="c488ccf8c06819e51d739878225f368909c0ad56"
TREE="109d22dd74be764bb604a05f738b98ec49ecacb1"
BRANCH="validation/was-product-focused-linux-20261230"
TEST="tests/private_was/oracle.cpp"
SRC={"src/storage/graph.hpp":"7236c29becfe43c6b5fc9b4bf57994e05ac51728","src/storage/storage.cpp":"53b7a5ec5a3d52245b5b4560a3bad394d9118c8d","src/storage/scan.cpp":"024d023dad259846a424045f2771984139ffa0d6","src/storage/snapshot.cpp":"fc8329302a1c93db32e651ebcd4153dcadd6b75b"}
FILES={"src/storage/graph.hpp","src/storage/scan.cpp",".github/workflows/ci.yml",".github/workflows/was-focused-diagnostic.yml",TEST,"tests/private_was/qualify.py","tests/private_was/inputs.json"}
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def run(args,cwd,timeout=120,env=None):
    r=subprocess.run(list(map(str,args)),cwd=cwd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout,env=env)
    need(r.returncode==0 and len(r.stdout)+len(r.stderr)<=32*1024*1024,"failed "+str(args[:3])+" stderr="+repr(r.stderr[-4096:]))
    return r.stdout,r.stderr
def git(root,*args):return run(["git",*args],root)[0]
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def receipt(raw,mode):
    lines=raw.decode("ascii").splitlines()
    need(len(lines)==59 and lines[-3]=="WAS_SORTED_SPARSE PASS 128 exact vector cases" and lines[-2]==f"WAS_PRODUCT_MODE {mode.upper()} exact" and lines[-1]=="WAS_PRODUCT_ORACLE PASS 26 exact graph groups; no timing","complete exact product output inventory")
    pure=[x for x in lines if x.startswith("WAS_DIAGNOSTIC ")]
    integrated=[x for x in lines if x.startswith("WAS_PRODUCT ")]
    reset=[x for x in lines if x.startswith("WAS_CROSS_RESET ")]
    cancel=[x for x in lines if x.startswith("WAS_PUBLIC_CANCEL ")]
    need(len(pure)==len(integrated)==26 and len(reset)==2 and len(cancel)==1 and lines.count("WAS_PUBLIC_COMPATIBILITY PASS exact old pin/eager/disk/WAL/legacy/cancellation")==1,"complete actual graph, reuse, compatibility and cancellation inventory")
    ncancel=int(cancel[0].split()[1]);need(0<ncancel<=11,"actual bounded public cancellation")
    rows=[];at=0
    for reverse in (0,1):
      for n,shape in [(n,shape) for n in (32,1024,2048) for shape in (0,1,2)]+[(32,5),(2,3),(1024,4),(32,6)]:
        tok=pure[at].split()
        need(len(tok)==16 and tok[:2]==["WAS_DIAGNOSTIC",f"{n}:{shape}"] and all(re.fullmatch(r"0|[1-9][0-9]{0,12}",x) for x in tok[2:]),"canonical fixed diagnostic row")
        rev,admit,candidates,other,bytes_,matches,exact,so,oo,bw,bc,sw,sc,state=map(int,tok[2:])
        yes=int(shape not in (3,4))
        need(rev==reverse and admit==yes and candidates==n and other>=n and matches<=n and exact<=matches and so+oo==matches and state<=32,"actual shape/ABI/cardinality")
        if shape==0 or shape==5 or shape==4:need(matches==n,"all positive membership")
        if shape in (1,6):need(matches==0 and exact==0,"all negative membership")
        if shape==6:need(bw==sw==0,"below first WAH group exact zero code work")
        if shape==2:need(matches==n//2,"mixed membership")
        if shape==3:need(matches==2,"tiny fallback membership")
        if yes:need(bytes_>=256 and sw<=bytes_+n and sw<=bw and sc==0,"bounded monotone actual posting replay")
        else:need((bw,bc)==(sw,sc),"fallback work unchanged")
        row=integrated[at].split();at+=1
        need(len(row)==9 and row[:4]==["WAS_PRODUCT",f"{n}:{shape}",str(rev),str(admit)] and all(re.fullmatch(r"0|[1-9][0-9]{0,12}",x) for x in row[4:]),"exact actual integrated cursor receipt")
        visits,rows_count,chunks,decoded,cursor_bytes=map(int,row[4:])
        need(rows_count==exact and chunks==so+oo and cursor_bytes>0 and visits==(sw if mode=="on_diag" and yes else 0),"actual integrated exact visits and result")
        rows.append(dict(n=n,shape=shape,reverse=rev,admit=admit,other=other,wah_bytes=bytes_,matches=matches,exact=exact,so=so,os=oo,old_wah=bw,old_cmp=bc,new_wah=sw,new_cmp=sc,state_bytes=state,actual_product_visits=visits,rows=rows_count,chunks=chunks,decoded=decoded,cursor_bytes=cursor_bytes))
    resets=[]
    for rev,l in enumerate(reset):
        tok=l.split();need(len(tok)==6 and tok[:2]==["WAS_CROSS_RESET",str(rev)],"exact cross-reset inventory")
        a,b,late,early=map(int,tok[2:]);need(a==10 and b==11 and ((late>early>0) if mode=="on_diag" else late==early==0),"actual late→early different endpoint pair reset proof")
        resets.append(dict(reverse=rev,late_rows=a,early_rows=b,late_visits=late,early_visits=early))
    return dict(rows=rows,cross_reset=resets,cancel=ncancel)
def paired(recs):
    a,b,c=[recs[m] for m in ("off","on","on_diag")]
    for x,y,z in zip(a["rows"],b["rows"],c["rows"],strict=True):
        need(all(x[k]==y[k]==z[k] for k in x if k not in ("actual_product_visits","cursor_bytes")),"exact actual bag, orientation, original compressed triple decode and replay work")
        need(0<=y["cursor_bytes"]-x["cursor_bytes"]<=40 and 0<=z["cursor_bytes"]-x["cursor_bytes"]<=48,"bounded cursor state only")
    need(a["cancel"]==b["cancel"]==c["cancel"],"exact public cancellation progression")
    return True
def main():
    p=argparse.ArgumentParser();p.add_argument("--manifest-sha256",required=True);p.add_argument("--mode",choices=("pair","san"),required=True);a=p.parse_args()
    root=P.cwd().resolve();head=git(root,"rev-parse","HEAD").decode().strip()
    need(os.environ.get("GITHUB_REF")=="refs/heads/"+BRANCH and os.environ.get("GITHUB_SHA")==head and os.environ.get("GITHUB_EVENT_NAME")=="push" and os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and os.environ.get("RUNNER_OS")=="Linux","isolated first attempt")
    need(git(root,"rev-list","--parents","-n1",head).decode().split()==[head,BASE] and git(root,"rev-parse",BASE+"^{tree}").decode().strip()==TREE,"exact sole parent")
    need(set(git(root,"diff","--name-only","-z",BASE,head).decode().split("\0"))-{""}==FILES,"exact product two paths and validation-only additions")
    need(all(blob((root/n).read_bytes())==h for n,h in SRC.items()),"exact product source")
    need(blob(git(root,"show",BASE+":src/storage/graph.hpp"))=="597cec6b4f2e830e7920150bee26806b444e2dd9" and blob(git(root,"show",BASE+":src/storage/scan.cpp"))=="57f1d8f80a81c98c6dbd8db47a265d57da942c16","exact parent product source")
    oldci=git(root,"show",BASE+":.github/workflows/ci.yml")
    need((root/".github/workflows/ci.yml").read_bytes()==oldci.replace(b"  push:\n",("  push:\n    branches-ignore: ["+BRANCH+"]\n").encode(),1),"ordinary branch exclusion only")
    need(not git(root,"status","--porcelain","--untracked-files=all"),"exact clean checkout")
    manifest=(root/"tests/private_was/inputs.json").read_bytes();need(sha(manifest)==a.manifest_sha256,"exact nested pins")
    m=json.loads(manifest);need(set(m)=={"files","graph_groups"} and m["graph_groups"]==26 and set(m["files"])=={TEST,"tests/private_was/qualify.py"},"exact manifest shape")
    for n,h in m["files"].items():need(sha((root/n).read_bytes())==h,"pinned validation payload")
    with tempfile.TemporaryDirectory(prefix="was-diagnostic-",dir=os.environ["RUNNER_TEMP"]) as td:
        work=P(td);src=work/"source";src.mkdir()
        # Export exact checked tree. Archive filenames all fixed known repo regular entries.
        leaves={}
        for record in git(root,"ls-tree","-rz","--full-tree",head).split(b"\0"):
            if not record:continue
            meta,path=record.split(b"\t",1);mode,kind,oid=meta.decode().split();n=path.decode()
            need(kind=="blob" and mode in ("100644","100755") and n not in leaves,"exact regular tree leaves")
            leaves[n]=(mode,oid)
        archive=git(root,"archive","--format=tar",head)
        import io,tarfile
        seen=set()
        with tarfile.open(fileobj=io.BytesIO(archive),mode="r:") as tar:
            for ent in tar:
                if ent.isdir():continue
                path=P(ent.name);need(ent.isfile() and not path.is_absolute() and ".." not in path.parts and ent.name in leaves and ent.name not in seen and ent.size<=32*1024*1024,"safe regular source archive")
                obj=tar.extractfile(ent);need(obj is not None,"regular archive entry")
                data=obj.read();need(len(data)==ent.size and blob(data)==leaves[ent.name][1],"stable exact archive bytes")
                target=src/path;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data);target.chmod(0o755 if leaves[ent.name][0]=="100755" else 0o644);seen.add(ent.name)
        expected=set(leaves)
        need(seen==expected and all(blob((src/n).read_bytes())==h for n,h in SRC.items()) and all(sha((src/n).read_bytes())==h for n,h in m["files"].items()),"complete exact source/test export")
        cm=src/"CMakeLists.txt";original=cm.read_bytes()
        fragment=b'\nadd_executable(was_diagnostic tests/private_was/oracle.cpp)\ntarget_include_directories(was_diagnostic PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")\ntarget_link_libraries(was_diagnostic PRIVATE triplebit_core OpenSSL::Crypto)\n'
        cm.write_bytes(original+fragment)
        san=a.mode=="san";compiler=P(shutil.which("c++") or "").resolve(strict=True)
        recs={}
        for mode in (("on_diag",) if san else ("off","on","on_diag")):
            macros=[] if mode=="off" else ["-DTRIPLEBIT_PRIVATE_WAH_MONOTONE_SWEEP=1"]
            if mode=="on_diag":macros.append("-DTRIPLEBIT_PRIVATE_WAH_MONOTONE_WORK_COUNTERS=1")
            flags=" ".join(macros+(["-O1","-g","-fsanitize=address,undefined","-fno-omit-frame-pointer"] if san else []))
            build=work/mode
            run(["cmake","-S",src,"-B",build,"-G","Unix Makefiles","-DBUILD_TESTING:BOOL=OFF","-DTRIPLEBIT_INSTALL_MEMORY_EXPLORER:BOOL=OFF","-DCMAKE_EXPORT_COMPILE_COMMANDS:BOOL=ON",f"-DCMAKE_CXX_COMPILER:FILEPATH={compiler}",f"-DCMAKE_BUILD_TYPE:STRING={'Debug' if san else 'Release'}",f"-DCMAKE_CXX_FLAGS:STRING={flags}","-DCMAKE_CXX_COMPILER_LAUNCHER:STRING="],src)
            db=json.loads((build/"compile_commands.json").read_text());names=set()
            for e in db:
                n=P(e["file"]).resolve(strict=True).relative_to(src).as_posix();t=e.get("arguments") or shlex.split(e["command"])
                need([x for x in t if "TRIPLEBIT_PRIVATE_" in x]==macros,"uniform exact header/counter macros")
                for f in ("-fsanitize=address,undefined","-fno-omit-frame-pointer"):need((f in t)==san,"uniform sanitizer mode")
                names.add(n)
            need({TEST,"src/storage/storage.cpp","src/storage/scan.cpp","src/storage/snapshot.cpp"}<=names,"all exact product and helper TUs")
            run(["cmake","--build",build,"--parallel","2","--target","was_diagnostic"],build,timeout=900)
            env=dict(os.environ)
            if san:env.update(ASAN_OPTIONS="detect_leaks=1:halt_on_error=1:abort_on_error=1",UBSAN_OPTIONS="halt_on_error=1:print_stacktrace=1")
            raw,err=run([build/"was_diagnostic"],build,timeout=600,env=env);need(not err,"empty sanitizer/native stderr")
            recs[mode]=receipt(raw,mode);need(cm.read_bytes()==original+fragment and all(blob((src/n).read_bytes())==h for n,h in SRC.items()),"unchanged source during build")
            print("WAS_ACTUAL_PRODUCT",mode,"san" if san else "release",json.dumps(recs[mode],separators=(",",":")),flush=True)
        if not san:need(paired(recs),"actual paired exact product evidence")
        print("WAS_PRODUCT_CORRECTNESS PASS 26 exact groups per mode, no timing",flush=True)
if __name__=="__main__":main()
