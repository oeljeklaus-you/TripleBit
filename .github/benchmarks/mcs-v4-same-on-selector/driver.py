"""Compiler-only selector diagnostic; exact previous ON archive, no generated execution."""
import hashlib,importlib.util,json,os,re,shlex,shutil,stat,struct,sys,time
from pathlib import Path
if not __debug__:raise RuntimeError("optimized Python disables checks")
PARENT="4676a7ddcf3b2be2ba89e414484265498ef6928f"
TREE="aa1793218aa97168a6c9270fc3cec78e38b0d301"
QUALIFIER="55c0411d58214826a0c54af2f9ad6efe494de195"
MAIN="c488ccf8c06819e51d739878225f368909c0ad56"
BRANCH="validation/mcs-v4-same-on-selector-clean-compile-20270102"
WORKFLOW=".github/workflows/mcs-v4-same-on-selector-clean-compile.yml"
FOLDER=".github/benchmarks/mcs-v4-same-on-selector"
OLD=".github/benchmarks/mcs-clean-synthetic"
DONOR=".github/benchmarks/mcs-v4-protected-timing"
HELPER=FOLDER+"/selector_diagnostic.cpp"
RECEIVER=FOLDER+"/selector_receiver.py"
PARENT_PINS=FOLDER+"/PARENT-PROVIDER.json"
PINS={".github/benchmarks/mcs-v4-protected-timing/driver.py":{"bytes":48206,"sha256":"be71c5a2aa8f4ea5e3ba8db67f0772b499905f7ec73780b24377b64c1e4f3179","git_blob":"1d45fb8e7ee1efaad0434c9a854b4c06a936fcde"},".github/benchmarks/mcs-v4-protected-timing/PRIOR-PINS.json":{"bytes":62135,"sha256":"b878a7770505fcfd5fa56be1151acef63cc994f876cd0c1037a6ecf79ff77fb9","git_blob":"28e60f9991fcb65eb20aa01ad72be20f3e0b78fe"},".github/benchmarks/mcs-v4-protected-timing/NUMERIC-ANALYZER.py":{"bytes":3863,"sha256":"9d90e22dcd65b0a931173215a88078e30ecbd3ff697a03ae840f61a3f29a9140","git_blob":"829819f437b4d52374923a3234a5d075135d2196"},".github/workflows/mcs-v4-protected-timing.yml":{"bytes":13510,"sha256":"cb71f90d46667c695b47278f0fc198fa49169d3d79077b48147de4265b85b6db","git_blob":"31f9c3eab14974537158219dd83599507f072e0c"},"src/query/execution.cpp":{"bytes":64301,"sha256":"4c04e919c39dde08b41a2d0de96c8c25d6d57ee7d0d093fee4e3739275b98ac9","git_blob":"6d63ce0b31fa73c13b2f1f0aac302acdc2550387"},"CMakeLists.txt":{"bytes":29682,"sha256":"9be975ef8d8203ff0a85cd83b2c4494254a1e02b36b184eb8cf388875c50393d","git_blob":"928745574f551c718cea069a6e7a19b66860138b"},"src/query/mandatory_count_dispatch.hpp":{"bytes":675,"sha256":"dd3da02ae62283663e71d880d87a08bc1e229d30dfe94a186aa9da90fdff9f57","git_blob":"c1550ad09560476074c2de815f64e83205ba1bc7"},"src/query/mandatory_count_dispatch.cpp":{"bytes":15907,"sha256":"1653b3ca190feade0487c31b8d5aea09a9d3fd951cdd6c0fa20e7ccdeb08449f","git_blob":"1c58599601f5c151a728261d0206c540aacfe3e8"},".github/benchmarks/mcs-clean-synthetic/fixtures.hpp":{"bytes":1595,"sha256":"31343d5300472984bffd65621adf5108ddea89c2d16475d37d531d73dc441d81","git_blob":"a5500e8abb66fee1c7f14e86841bc3378493bdb2"},".github/benchmarks/mcs-clean-synthetic/timing_driver.cpp":{"bytes":9295,"sha256":"09b76c828932f3951e405f24951461e969eb7ed49016424cea2907da199ded97","git_blob":"b21dcfbf25f9e8879a374821a8ca0702f3e821cd"},".github/benchmarks/mcs-clean-synthetic/timing_receiver.py":{"bytes":6721,"sha256":"ebe94dc9081eb25f823630968d5da4fc674c768f2ba63ae55b02198c7e4ddc4f","git_blob":"109143f58dcc4513d213a55217ee3b74a9b8cef0"},".github/benchmarks/mcs-clean-synthetic/ROSTER.json":{"bytes":3772,"sha256":"79aaf3fb6fdfc648c4730ad56e20513ab0717ae794fe172055a75bb1a78034a0","git_blob":"802a90a6029dcd9deda71093b8ebeaf66b5d6ebb"},".github/benchmarks/mcs-clean-synthetic/compile.py":{"bytes":11642,"sha256":"f3e6f68d6160ecfceb3bc85e419a2ce363f8ca8706eda733c4a63e7fcf8abe04","git_blob":"05d7d27904690fd6c32ac67813db4ac1cad22cd9"},".github/benchmarks/mcs-clean-synthetic/qualification_receiver.py":{"bytes":4071,"sha256":"ace064f9f9203914b5b569ae51d6c8d48a9fb3d511e169119ade895b9802c082","git_blob":"a484664fb2a8c699cc457ed4806d0e90e5b3bf1f"},".github/benchmarks/mcs-clean-synthetic/external_abi_gate.py":{"bytes":10188,"sha256":"17f09616b30e4689df4fce5164f1d135a45eb034e89a419912644edaeea3e32f","git_blob":"ed91229254142a5b324ec22141783267ec6bb6ac"},".github/benchmarks/mcs-clean-synthetic/controller.py":{"bytes":73028,"sha256":"26a7a3daea65780de00e8ac0ee818f47bab082c78b7f31f6290af454111f349a","git_blob":"64f198552827c67420ba8058fe2b16e4a5f8662c"},".github/workflows/mcs-separate-tu-v4-clean-qualify.yml":{"bytes":6006,"sha256":"6d3bbd12f91d616b5c273f9ebb1ee56820e4d08a31109cddeebcaab8c8fa8d4e","git_blob":"801dec0c0a4a533500475d041ec578a994a57f54"}}
NEW_PINS={HELPER:{"sha256":"f027b6d6f55183cc00a84676bcb9413c60b3a1293ddb956950d78f887307f9e7","bytes":10755},RECEIVER:{"sha256":"49f2d441ad88e5a30d7eff3ab04901ab45b3e986920a0ddb44cba3925d8e8310","bytes":6078},PARENT_PINS:{"sha256":"725e739302a666da08ba3304e8fcd7e6eb5f97aa2a8352e842395a473816a7c8","bytes":47986}}
ARCHIVE={"bytes":5466930,"sha256":"a77b8c95d1f099d7b1e611617291c1f8ee0d1d509bd5a42c9bc81e68eeca7ec6"}
MEMBER=16*1024*1024;TOTAL=32*1024*1024;CAP=65536
ROOT={"source.json","provider.json","prior-qualification.json","role.json","host.json","cleanup.json"}
COMP={"qualification.zip","selector.o","selector.o.d","selector","compiler.log","elf-headers.txt","elf-dynamic.txt"}
REPO_DEPS={HELPER,OLD+"/fixtures.hpp","include/triplebit.hpp","src/query/algebra.hpp","src/query/mandatory_count_dispatch.hpp","src/storage/graph.hpp","src/storage/dataset_blanks.hpp","src/storage/wal_dictionary.hpp","src/storage/wal_changes.hpp","src/storage/overlay_estimates.hpp"}
DIRECT_SYS={"algorithm","array","chrono","cstdint","functional","iostream","limits","sstream","stdexcept","string","string_view","type_traits","vector","stop_token","span","map","memory_resource","unordered_map"}
def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def info(b):return {"bytes":len(b),"sha256":sha(b)}
def load(path,name):
    spec=importlib.util.spec_from_file_location(name,path);need(spec is not None and spec.loader is not None,"exact import")
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
def source_pin(path,pin):
    before=path.lstat()
    need(stat.S_ISREG(before.st_mode) and stat.S_IMODE(before.st_mode)==0o644 and before.st_size==pin["bytes"]<=2_000_000,"exact bounded regular source")
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        opened=os.fstat(fd)
        need((opened.st_dev,opened.st_ino,opened.st_size)==(before.st_dev,before.st_ino,before.st_size),"exact source inode")
        with os.fdopen(fd,"rb",closefd=False) as f:raw=f.read(before.st_size+1)
        after=os.fstat(fd)
        need(after.st_size==opened.st_size and after.st_mtime_ns==opened.st_mtime_ns and info(raw)=={k:pin[k] for k in ("bytes","sha256")},"exact source bytes")
    finally:os.close(fd)
def setup(repo):
    global d,m,prior,abi,roster,receiver,p
    # Import prior timing module as a library only; no main/timer/role executable call.
    for path,pin in PINS.items():
        source_pin(repo/path,pin)
    for path,pin in NEW_PINS.items():source_pin(repo/path,pin)
    d=load(repo/DONOR/"driver.py","mcs_exact_actual_prior_timing_verifiers")
    m,_,roster=d.load_sources(repo);prior=d.prior;abi=d.abi_gate
    p=d.strict(d.read(repo/DONOR/"PRIOR-PINS.json"))
    need(info(d.read(repo/DONOR/"PRIOR-PINS.json"))=={k:PINS[DONOR+"/PRIOR-PINS.json"][k] for k in ("bytes","sha256")},"exact prior raw pins")
    prior.tools(m)
    receiver=load(repo/RECEIVER,"mcs_selector_exact_receiver")
    need(receiver.qualify(receiver.synthetic_qualify(roster),roster)["callbacks"]==26,"exact untimed pure model")
    for group in range(4):
        v=receiver.parse(receiver.synthetic(group,roster),group,roster)
        need(len(v["classes"])==6 and v["promotion"] is False,"exact diagnostic pure model")
def source_identity(repo):
    head=d.git(repo,"rev-parse","HEAD").decode().strip();tree=d.git(repo,"rev-parse","HEAD^{tree}").decode().strip()
    need(re.fullmatch("[0-9a-f]{40}",head) and re.fullmatch("[0-9a-f]{40}",tree) and os.environ.get("GITHUB_REF")=="refs/heads/"+BRANCH and os.environ.get("GITHUB_SHA")==head and os.environ.get("GITHUB_EVENT_NAME")=="push" and os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and os.environ.get("GITHUB_REPOSITORY")=="oeljeklaus-you/TripleBit" and os.environ.get("GITHUB_JOB")=="compiler" and os.environ.get("RUNNER_OS")=="Linux" and os.environ.get("RUNNER_ARCH")=="X64","exact first-created compiler source")
    event=d.strict(d.read(Path(os.environ["GITHUB_EVENT_PATH"]),2_000_000))
    want={"created":True,"deleted":False,"forced":False,"before":"0"*40,"after":head,"ref":"refs/heads/"+BRANCH}
    need(d.canon(d.pick(event,want))==d.canon(want) and event["repository"]["full_name"]=="oeljeklaus-you/TripleBit","exact first push")
    need(d.git(repo,"show","-s","--format=%P",head).decode().strip()==PARENT and d.git(repo,"rev-parse",PARENT+"^{tree}").decode().strip()==TREE and d.git(repo,"show","-s","--format=%P",PARENT).decode().strip()==QUALIFIER,"exact measured parent and qualified ancestor")
    additions={HELPER,RECEIVER,PARENT_PINS,FOLDER+"/driver.py",WORKFLOW}
    need(set(d.git(repo,"diff","--name-status","HEAD^","HEAD").decode().splitlines())=={"A\t"+x for x in additions} and d.git(repo,"diff","--check","HEAD^","HEAD")==b"" and d.git(repo,"status","--porcelain")==b"","exact five add-only files")
    need(d.git(repo,"ls-tree","-r","HEAD^",".github/workflows")==b"".join(x+b"\n" for x in d.git(repo,"ls-tree","-r","HEAD",".github/workflows").splitlines() if not x.endswith(b"\t"+WORKFLOW.encode())),"inherited workflows exact")
    for path,pin in PINS.items():need(d.git(repo,"rev-parse","HEAD:"+path).decode().strip()==pin["git_blob"],"exact inherited Git source")
    return {"head":head,"tree":tree,"parent":PARENT,"parent_tree":TREE,"first_push":want,"run_id":int(os.environ["GITHUB_RUN_ID"]),"job":"compiler","compiler_only":True,"native":False}
def provider(meta,repo,source):
    def get(n):return d.strict(d.read(meta/n,2_000_000))
    old={k:{x:get(k+"-"+x+".json") for x in ("run","jobs","artifacts")} for k in ("qualification","ordinary")}
    old["commit"]=get("qualification-commit.json");previous=d.prior_packet(old,p)
    parent={}
    for k in ("timing","timing-ordinary"):
        name="ordinary" if k=="timing-ordinary" else k
        parent[name]={"run":d.run_projection(get(k+"-run.json")),"jobs":d.jobs_projection(get(k+"-jobs.json")),"artifacts":d.artifacts_projection(get(k+"-artifacts.json"))}
    c=get("timing-commit.json");parent["commit"]={"sha":c["sha"],"tree":c["tree"]["sha"],"parents":[x["sha"] for x in c["parents"]]}
    frozen=d.strict(d.read(repo/PARENT_PINS));need(d.canon(parent)==d.canon(frozen),"exact actual successful historical measured CI and ordinary projections, numeric HOLD retained")
    need(parent["commit"]=={"sha":PARENT,"tree":TREE,"parents":[QUALIFIER]},"exact measured parent")
    for name in ("timing","ordinary"):
        rr=parent[name]["run"];need(rr["status"]=="completed" and rr["conclusion"]=="success" and rr["head_sha"]==PARENT and rr["run_attempt"]==1,"actual original first attempt")
    need({j["name"]:j["conclusion"] for j in parent["ordinary"]["jobs"]["jobs"]}=={**{x:"success" for x in ("build (ubuntu-latest)","build (macos-latest)","sanitizer","container")},"release-artifacts":"skipped","publish-release":"skipped"},"actual parent ordinary all four")
    need({j["name"]:j["conclusion"] for j in parent["timing"]["jobs"]["jobs"]}=={"mcs-v4-timing-group-"+str(i):"success" for i in range(4)},"actual parent four groups raw, not numeric acceptance")
    main=get("main.json");need(main["ref"]=="refs/heads/main" and main["object"]["sha"]==MAIN,"exact live main")
    # Compiler-only current identity; no physical/native admission is claimed.
    current=d.run_projection(get("current-run.json"))
    need(current["id"]==source["run_id"] and current["run_attempt"]==1 and current["head_sha"]==source["head"] and current["head_tree"]==source["tree"] and current["head_branch"]==BRANCH and current["path"]==WORKFLOW and current["event"]=="push" and current["repository_id"]==current["head_repository_id"]==1478038091 and current["status"] in ("queued","in_progress","requested","waiting") and current["conclusion"] is None,"exact current compiler first attempt")
    return {"qualified":previous,"measured_parent":parent,"current":current,"main":MAIN}
def exact_commands(work):
    src=work/"source";build=work/"build";obj=build/"selector.o";exe=build/"selector";archive=build/"libtriplebit_core.a"
    return [[m.GXX,"-I"+str(src/"include"),"-I"+str(src/"src"),"-I"+str(src/OLD),"-DTRIPLEBIT_PRIVATE_MANDATORY_COUNT_SINK=1","-O3","-DNDEBUG","-std=c++20","-MD","-MF",str(build/"selector.o.d"),"-c",str(src/HELPER),"-o",str(obj)],
        [m.GXX,"-O3","-DNDEBUG","-pie","-Wl,-z,noexecstack",str(obj),"-o",str(exe),str(archive),*m.LIBS]]
def prior_system(z):
    # Every actual helper system dependency must be an identical previous
    # ON role's archived live dependency, not a newly unpinned header.
    role=d.strict(z["compiler/on/role.json"])
    out={}
    for v in [*role["objects"].values(),role["entry"]]:
        for path,digest in v["dependencies"]["system"].items():
            need(path not in out or out[path]==digest,"same prior archived system hash")
            out[path]=digest
    needed={"/usr/include/c++/13/"+x for x in DIRECT_SYS}
    need(needed<=set(out),"known direct system headers in actual prior ON role")
    return out,needed
def deps_check(dep,work,expected,z):
    def system(q):
        path=q.resolve(strict=True)
        need(str(path).startswith(("/usr/include/","/usr/lib/")),"ordinary system header")
        return str(path),sha(m.read(path,empty=True))
    out=prior.dep_receipt(dep,HELPER,"selector.o",expected,work,system)
    old,needed=prior_system(z)
    need(set(out["repo"])==REPO_DEPS and needed<=set(out["system"])<=set(old) and all(old[k]==v for k,v in out["system"].items()),"exact helper project closure and known previous system bytes")
    return out
def target_ref_kind(section,code,at,typ,addend):
    # Exact bounded address materialization forms only. No PLT32/direct
    # call/jump to either role from the helper object itself.
    if section[2]&4:
        need(2<=at<=len(code)-4 and addend==-4,"bounded executable address relocation")
        if typ==2:
            need(code[at-2]==0x8d and code[at-1]&0xc7==0x05,"RIP-relative LEA, not direct call")
            return "rip_lea"
        if typ in (9,41,42):
            need(code[at-2]==0x8b and code[at-1]&0xc7==0x05,"RIP-relative GOT load")
            return "got_load"
        raise ValueError("unsupported executable target-address relocation")
    need(section[2]&2 and typ==1 and addend==0 and at%8==0 and at<=len(code)-8,"exact allocated data pointer")
    return "data_pointer"
def function_projection(e,s):
    section=e.sec[s[3]];start=s[4]-(0 if e.e[0]==1 else section[3]);raw=e.data(s[3])[start:start+s[5]]
    need(len(raw)==s[5] and 0<len(raw)<=4096,"bounded common invocation function")
    return {"name":s[0],"section":e.names[s[3]],"value":s[4],"bytes":len(raw),"sha256":sha(raw),"hex":raw.hex()}
def common_symbols(e):
    prefix="_ZN12_GLOBAL__N_16invokeE"
    f=[s for s in e.symbols if s[0].startswith(prefix) and s[1]&15==2 and s[3]!=0]
    main=[s for s in f if "." not in s[0]]
    need(len(main)==1 and len(f)<=2 and all(s is main[0] or s[0]==main[0][0]+".cold" for s in f),"one common invocation symbol, at most named exception cold split, no mode-specific clone")
    return [function_projection(e,s) for s in f]
def static_selector(entry,binary):
    a,b=abi.Elf(entry),abi.Elf(binary,3)
    targets={}
    for n in (abi.OLD,abi.NEW):
        x=a.find(n);need(len(x)==1 and x[0][1][1:]==(16,0,0,0,0),"exact undefined helper role entry")
        targets[x[0][0]]=n
        b.defined_function(n)
    b.tls()
    refs={n:[] for n in targets.values()}
    for idx,section in enumerate(a.sec):
        if section[1] not in (4,9):continue
        need(section[1]==4 and section[6]==a.symidx and section[9]==24 and section[5]%24==0 and 0<section[7]<len(a.sec),"exact helper RELA format")
        owner=a.sec[section[7]];code=a.data(section[7])
        for at0 in range(0,section[5],24):
            at,packed,addend=abi.unpack("<QQq",a.data(idx),at0);si,typ=packed>>32,packed&0xffffffff
            need(si<len(a.symbols),"bounded helper relocation symbol")
            if si not in targets:continue
            kind=target_ref_kind(owner,code,at,typ,addend)
            refs[targets[si]].append({"section":a.names[section[7]],"offset":at,"type":typ,"addend":addend,"kind":kind})
    need(all(refs.values()),"both exact role addresses materialized")
    return {"status":"COMMON_SYMBOL_AND_ROLE_ADDRESSES_RAW_STATIC_REVIEW_REQUIRED","entry_symbols":common_symbols(a),"linked_symbols":common_symbols(b),"target_relocations":refs,"linked_single_tls":True,"independent_instruction_boundary_and_timed_callsite_review_required":True,"native":False}
def pure_static_models():
    text=(0,1,4,0,0,8,0,0,0,0);data=(0,1,2,0,0,8,0,0,0,0)
    need(target_ref_kind(text,b"\x00\x00\x48\x8d\x05\x00\x00\x00\x00",5,2,-4)=="rip_lea","pure address LEA")
    need(target_ref_kind(text,b"\x00\x00\x48\x8b\x05\x00\x00\x00\x00",5,42,-4)=="got_load","pure address GOT")
    need(target_ref_kind(data,b"\x00"*8,0,1,0)=="data_pointer","pure data pointer")
    for args in ((text,b"\x00\x00\x00\xe8\x00\x00\x00\x00",4,4,-4),(text,b"\x00\x00\x48\x8d\x05\x00\x00\x00\x00",5,2,0),(data,b"\x00"*8,1,1,0),(text,b"\x00"*9,5,42,-4)):
        try:target_ref_kind(*args)
        except ValueError:continue
        raise AssertionError("bad address relocation accepted")
def names(checksums):
    x=ROOT|{"compiler/"+v for v in COMP}
    if checksums:x.add("SHA256SUMS")
    return x
def verify_raw(out,source,prov,proof,host,work,expected,z,checksums):
    files=prior.collect_set(out,names(checksums))
    r=d.strict(files["role.json"]);need(r["compiler_only"] is True and r["native"] is False and r["archive"]==ARCHIVE and r["recipes"]==exact_commands(work),"exact compiler-only role")
    need(d.canon(d.strict(files["source.json"]))==d.canon(source) and d.canon(d.strict(files["provider.json"]))==d.canon(prov) and d.canon(d.strict(files["prior-qualification.json"]))==d.canon(proof),"exact source/provider/prior ABI replay")
    need(d.canon(d.strict(files["host.json"]))==d.canon(host) and d.strict(files["cleanup.json"])=={"compiler_only":True,"native_started":False,"static_work_removed":True},"exact host/cleanup")
    need(info(files["compiler/qualification.zip"])==p["qualification"]["zip"] and info(z["compiler/on/libtriplebit_core.a"])==ARCHIVE,"exact retained prior archive bytes")
    log=files["compiler/compiler.log"].decode("utf-8","strict").splitlines()
    need([v for v in log if v.startswith((m.GXX+" ",m.AR+" ",m.RANLIB+" "))]==[shlex.join(v) for v in exact_commands(work)],"only one compile and one link recipes")
    need(r["clean_source"]==prior.source_receipt(expected,{str(q) for p in expected for q in Path(p).parents if str(q)!="."}),"exact staged source inventory receipt")
    need(r["entry"]==info(files["compiler/selector.o"]) and r["binary"]==info(files["compiler/selector"]) and r["entry"]!=p["qualification"]["roles"]["on"]["entry"] and r["binary"]!=p["qualification"]["roles"]["on"]["elf"],"new diagnostic entry and one linked ON ELF, old archive unchanged")
    need(r["dependencies"]==deps_check(files["compiler/selector.o.d"],work,expected,z),"exact raw .d closure")
    path=out/"compiler"/"selector";need(stat.S_IMODE(path.lstat().st_mode)==0o644,"nonexecutable static ELF custody")
    actual,h,dyn,needed=m.elf(path,path.parent)
    need(actual==r["binary"] and h.encode()==files["compiler/elf-headers.txt"] and dyn.encode()==files["compiler/elf-dynamic.txt"] and needed==r["needed"]==d.strict(z["compiler/on/role.json"])["needed"],"exact linked metadata and old runtime library set")
    need(r["static"]==static_selector(files["compiler/selector.o"],files["compiler/selector"]),"exact raw common-symbol and target-address proof")
    if checksums:need(files["SHA256SUMS"]=="".join(sha(v)+"  "+n+"\n" for n,v in sorted(files.items()) if n!="SHA256SUMS").encode(),"exact static raw checksum closure")
    return files
def main(verify):
    repo=Path(os.environ["GITHUB_WORKSPACE"]).resolve(strict=True);runner=Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
    setup(repo);pure_static_models();source=source_identity(repo);meta=runner/"mcs-selector-compiler-provider";work=runner/"mcs-selector-compiler-work";out=runner/"mcs-selector-compiler-receipts"
    prov=provider(meta,repo,source);d.expiry_receipt(p,"before",time.time_ns())
    zraw=d.read(meta/"qualification.zip",TOTAL);z=d.prior_zip(zraw,p)
    need(not work.exists() and not work.is_symlink(),"exact fresh compiler/replay work")
    need(info(z["compiler/on/libtriplebit_core.a"])==ARCHIVE,"exact previously qualified ON archive")
    work.mkdir(mode=0o700)
    try:
        d.build_prior_stage(z,p,work/"prior")
        proof,oldhost=d.verify_prior(z,p,work/"prior",repo,m,None,roster)
        host=prior.host_state(m);need(d.canon(host["tool_library"])==d.canon(oldhost["tool_library"]),"same exact qualified tool/runtime bytes")
        expected,dirs=m.inventory(d.git(repo,"ls-tree","-r","-z",source["head"]))
        need(len(expected)==1511 and len(dirs)==56,"exact source inventory")
        if not verify:
            need(not out.exists() and not out.is_symlink(),"fresh output")
            out.mkdir(mode=0o700);od=out/"compiler";od.mkdir(mode=0o700)
            src=work/"source";build=work/"build";clean=m.stage(repo,source["head"],src,expected,dirs);build.mkdir()
            archive=build/"libtriplebit_core.a";archive.write_bytes(z["compiler/on/libtriplebit_core.a"]);archive.chmod(0o644)
            need(info(m.read(archive))==ARCHIVE,"exact link archive before")
            cmds=exact_commands(work);recipes=[];log=od/"compiler.log"
            for cmd in cmds:m.record_compile(cmd,build,log,recipes)
            need(recipes==cmds and info(m.read(archive))==ARCHIVE,"exact two recipes and same archive after")
            obj=build/"selector.o";dep=build/"selector.o.d";exe=build/"selector";exe.chmod(0o644)
            depinfo=deps_check(m.read(dep,m.LOG),work,expected,z)
            need(depinfo==m.dependencies(dep,obj,src,expected,src/HELPER,work),"actual and independent .d receipt")
            elf,hdr,dyn,needed=m.elf(exe,build)
            need(m.source_check(src,expected,dirs)==clean,"exact source before/after")
            need({x.name for x in build.iterdir()}=={"libtriplebit_core.a","selector.o","selector.o.d","selector"},"closed compiler outputs")
            (od/"qualification.zip").write_bytes(zraw)
            for v in (obj,dep,exe):(od/v.name).write_bytes(m.read(v,m.LOG if v==dep else MEMBER))
            (od/"selector").chmod(0o644)
            (od/"elf-headers.txt").write_text(hdr);(od/"elf-dynamic.txt").write_text(dyn)
            role={"compiler_only":True,"native":False,"archive":ARCHIVE,"recipes":recipes,"entry":info(m.read(obj)),"binary":elf,"dependencies":depinfo,"needed":needed,"static":static_selector(m.read(obj),m.read(exe)),"clean_source":clean}
            for n,value in (("source.json",source),("provider.json",prov),("prior-qualification.json",proof),("role.json",role),("host.json",host)):prior.record_json(out/n,value)
        need(d.canon(prior.host_state(m))==d.canon(host),"same host before/after static")
    finally:shutil.rmtree(work)
    need(not work.exists(),"exact static work removed")
    if not verify:prior.record_json(out/"cleanup.json",{"compiler_only":True,"native_started":False,"static_work_removed":True})
    files=verify_raw(out,source,prov,proof,host,work,expected,z,verify)
    if not verify:
        (out/"SHA256SUMS").write_text("".join(sha(v)+"  "+n+"\n" for n,v in sorted(files.items())))
        verify_raw(out,source,prov,proof,host,work,expected,z,True)
    need(source_identity(repo)==source,"exact source after compiler")
    d.expiry_receipt(p,"finish",time.time_ns());prior.tools(m)
if __name__=="__main__":
    if sys.argv==[sys.argv[0]]:main(False)
    elif sys.argv==[sys.argv[0],"--verify"]:main(True)
    else:raise SystemExit("fixed compiler-only argv")
