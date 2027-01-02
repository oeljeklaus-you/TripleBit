"""One exact existing ON selector diagnostic ELF --qualify only; no timing."""
import hashlib,importlib.util,io,json,os,re,shutil,stat,sys,time,types,zipfile
from pathlib import Path
if not __debug__:raise RuntimeError("optimized Python disables checks")
PARENT="c03cfe4dd8d21705c07cd2cdb9a5ff47db23a7b4"
TREE="e3f2d3d1cb4a7d63f7dba1b561a1a74ee7ba35f0"
MAIN="c488ccf8c06819e51d739878225f368909c0ad56"
BRANCH="validation/mcs-v4-same-on-selector-untimed-qualify-20270102"
WORKFLOW=".github/workflows/mcs-v4-same-on-selector-untimed-qualify.yml"
WORKFLOW_NAME="MCS same ON selector exact untimed qualification only"
FOLDER=".github/benchmarks/mcs-v4-same-on-selector-qualify"
OLD=".github/benchmarks/mcs-v4-same-on-selector"
META_NAME="mcs-selector-qualify-provider"
PINS_SHA="ab3457b299f253b3c4c6bdc46d5eeee4f38a397028ee832b75233782078a28c7"
PINS={".github/benchmarks/mcs-v4-same-on-selector/driver.py":{"bytes":24032,"sha256":"4ae7a02e74207caf6a7db84de476e1a6e8a4cbc8b86bcf3782d512d192cd725b","git_blob":"785c759a34abfa5237d149130958efc1db7dcf5f"},".github/benchmarks/mcs-v4-same-on-selector/selector_diagnostic.cpp":{"bytes":10755,"sha256":"f027b6d6f55183cc00a84676bcb9413c60b3a1293ddb956950d78f887307f9e7","git_blob":"ff595251b6b1a230fd39f96865ea266b2b57b962"},".github/benchmarks/mcs-v4-same-on-selector/selector_receiver.py":{"bytes":6078,"sha256":"49f2d441ad88e5a30d7eff3ab04901ab45b3e986920a0ddb44cba3925d8e8310","git_blob":"ba433ec6cbeaf70ac18aa9a95233d5616a925325"},".github/benchmarks/mcs-v4-same-on-selector/PARENT-PROVIDER.json":{"bytes":47986,"sha256":"725e739302a666da08ba3304e8fcd7e6eb5f97aa2a8352e842395a473816a7c8","git_blob":"0113adf9889e23706e5e72695e4a10da8168a677"},".github/workflows/mcs-v4-same-on-selector-clean-compile.yml":{"bytes":6218,"sha256":"2c9379b235a48bb7d521eddf30d4d7c9abc1724e5382ac30c1be216ac4badfd2","git_blob":"2da356106d77c90fae30a895c70ab3973bc1380b"}}
ELF={"bytes":2849064,"sha256":"73b483a1ea0d6317911ad11e010f970bfd1cab86bbf15907a7500e10556aba7e"}
PREVIOUS_WORK=Path("/home/runner/work/_temp/mcs-selector-compiler-work")
CAP=65536;MEMBER=16*1024*1024;TOTAL=32*1024*1024;BATCH=360_000_000_000;AGE=30_000_000_000
def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def info(b):return {"bytes":len(b),"sha256":sha(b)}
def load(path,name):
    spec=importlib.util.spec_from_file_location(name,path);need(spec is not None and spec.loader is not None,"exact source import")
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
def read_pin(path,pin):
    before=path.lstat();need(stat.S_ISREG(before.st_mode) and stat.S_IMODE(before.st_mode)==0o644 and before.st_size==pin["bytes"]<=2_000_000,"exact bounded regular source")
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        st=os.fstat(fd);need((st.st_dev,st.st_ino,st.st_size)==(before.st_dev,before.st_ino,before.st_size),"same source inode")
        with os.fdopen(fd,"rb",closefd=False) as h:b=h.read(st.st_size+1)
        after=os.fstat(fd);need(after.st_size==st.st_size and after.st_mtime_ns==st.st_mtime_ns and info(b)=={k:pin[k] for k in ("bytes","sha256")},"exact source bytes")
    finally:os.close(fd)
def setup(repo):
    global c,d,m,prior,p,receiver,roster,adapter
    for path,pin in PINS.items():read_pin(repo/path,pin)
    c=load(repo/OLD/"driver.py","mcs_exact_selector_compiler")
    c.setup(repo);d=c.d;m=c.m;prior=c.prior;roster=c.roster;receiver=c.receiver
    raw=d.read(repo/FOLDER/"PRIOR-PINS.json");need(sha(raw)==PINS_SHA,"exact prior selector pins")
    p=d.strict(raw)
    need(p["elf"]==ELF and p["entry"]!=c.p["qualification"]["roles"]["on"]["entry"],"exact actual new selector ELF")
    class Receiver:
        @staticmethod
        def parse(raw,mode,roster):
            need(type(mode) is int and mode==1,"one exact ON diagnostic role")
            return receiver.qualify(raw,roster)
    adapter=Receiver()
    need(adapter.parse(receiver.synthetic_qualify(roster),1,roster)["callbacks"]==26,"exact untimed pure qualification model")
def source_identity(repo):
    head=d.git(repo,"rev-parse","HEAD").decode().strip();tree=d.git(repo,"rev-parse","HEAD^{tree}").decode().strip()
    need(re.fullmatch("[0-9a-f]{40}",head) and re.fullmatch("[0-9a-f]{40}",tree) and os.environ.get("GITHUB_REF")=="refs/heads/"+BRANCH and os.environ.get("GITHUB_SHA")==head and os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and os.environ.get("GITHUB_EVENT_NAME")=="push" and os.environ.get("GITHUB_REPOSITORY")=="oeljeklaus-you/TripleBit" and os.environ.get("GITHUB_JOB")=="qualify" and os.environ.get("RUNNER_OS")=="Linux" and os.environ.get("RUNNER_ARCH")=="X64","exact first created untimed branch")
    e=d.strict(d.read(Path(os.environ["GITHUB_EVENT_PATH"]),2_000_000))
    want={"created":True,"deleted":False,"forced":False,"before":"0"*40,"after":head,"ref":"refs/heads/"+BRANCH}
    need(d.canon(d.pick(e,want))==d.canon(want) and e["repository"]["full_name"]=="oeljeklaus-you/TripleBit","exact first push event")
    need(d.git(repo,"show","-s","--format=%P",head).decode().strip()==PARENT and d.git(repo,"rev-parse",PARENT+"^{tree}").decode().strip()==TREE,"exact sole actual compiler parent")
    additions={FOLDER+"/driver.py",FOLDER+"/PRIOR-PINS.json",WORKFLOW}
    need(set(d.git(repo,"diff","--name-status","HEAD^","HEAD").decode().splitlines())=={"A\t"+x for x in additions} and d.git(repo,"diff","--check","HEAD^","HEAD")==b"" and d.git(repo,"status","--porcelain")==b"","exact three validation-only additions")
    need(d.git(repo,"ls-tree","-r","HEAD^",".github/workflows")==b"".join(x+b"\n" for x in d.git(repo,"ls-tree","-r","HEAD",".github/workflows").splitlines() if not x.endswith(b"\t"+WORKFLOW.encode())),"exact inherited workflows")
    for path,pin in PINS.items():need(d.git(repo,"rev-parse","HEAD:"+path).decode().strip()==pin["git_blob"],"exact inherited five source Git pins")
    return head,tree,want
def compiler_zip(raw):
    need(type(raw) is bytes and info(raw)==p["zip"] and len(raw)<=MEMBER,"exact actual prior selector compiler ZIP")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        xs=z.infolist();names=[x.filename for x in xs]
        need(len(xs)==len(set(names))==14 and set(names)==set(p["members"]),"exact 14 unique raw compiler members")
        out={}
        for x in xs:
            n=x.filename;pin=p["members"][n]
            need(not x.is_dir() and not x.flag_bits&1 and stat.S_IFMT(x.external_attr>>16) in (0,stat.S_IFREG) and not n.startswith("/") and "\\" not in n and all(v not in ("",".","..") for v in n.split("/")),"safe exact member")
            need(type(pin["bytes"]) is int and 0<x.file_size==pin["bytes"]<=MEMBER,"bounded raw member")
            v=z.read(x);need(info(v)==pin,"exact actual raw CRC/SHA");out[n]=v
    need(sum(map(len,out.values()))<=TOTAL and out["SHA256SUMS"]=="".join(sha(v)+"  "+n+"\n" for n,v in sorted(out.items()) if n!="SHA256SUMS").encode(),"exact static raw checksum closure")
    need(info(out["compiler/selector"])==p["elf"]==ELF and info(out["compiler/selector.o"])==p["entry"],"exact actual typed selector ELF/new entry")
    return out
def expiry(stage,moment):
    need(stage in ("before","finish") and type(moment) is int and moment>0,"exact UTC expiry witness")
    a=p["provider"]["compiler"]["artifacts"]["artifacts"][0]
    created,expires=[d.utc_epoch(x)*1_000_000_000 for x in (a["created_at"],a["expires_at"])]
    required=900_000_000_000 if stage=="before" else 0
    need(created<=moment<expires and expires-moment>=required,"exact previous compiler artifact live")
    # Original embedded qualifier authority must also remain live; no cap relaxation.
    underlying=d.expiry_receipt(c.p,stage,moment)
    return {"stage":stage,"artifact":a["id"],"moment_ns":moment,"expires_ns":expires,"remaining_ns":expires-moment,"required_ns":required,"underlying":underlying}
def prior_provider(meta):
    def get(n):return d.strict(d.read(meta/n,2_000_000))
    out={}
    for k in ("compiler","ordinary"):
        out[k]={"run":d.run_projection(get(k+"-run.json")),"jobs":d.jobs_projection(get(k+"-jobs.json")),"artifacts":d.artifacts_projection(get(k+"-artifacts.json"))}
    cc=get("compiler-commit.json");out["commit"]={"sha":cc["sha"],"tree":cc["tree"]["sha"],"parents":[x["sha"] for x in cc["parents"]]}
    need(d.canon(out)==d.canon(p["provider"]) and out["commit"]=={"sha":PARENT,"tree":TREE,"parents":["4676a7ddcf3b2be2ba89e414484265498ef6928f"]},"exact prior static compiler and ordinary provider projections")
    for k in ("compiler","ordinary"):
        r=out[k]["run"];need(r["head_sha"]==PARENT and r["head_tree"]==TREE and r["repository_id"]==r["head_repository_id"]==1478038091 and r["run_attempt"]==1 and r["status"]=="completed" and r["conclusion"]=="success","exact prior first attempt success")
    need({j["name"]:j["conclusion"] for j in out["compiler"]["jobs"]["jobs"]}=={"compiler":"success"} and {j["name"]:j["conclusion"] for j in out["ordinary"]["jobs"]["jobs"]}=={**{n:"success" for n in ("build (ubuntu-latest)","build (macos-latest)","sanitizer","container")},"release-artifacts":"skipped","publish-release":"skipped"},"exact compiler and all four ordinary jobs")
    a=out["compiler"]["artifacts"];need(a["total_count"]==len(a["artifacts"])==1 and a["artifacts"][0]["id"]==18456155675 and a["artifacts"][0]["expired"] is False and {"bytes":a["artifacts"][0]["size_in_bytes"],"sha256":a["artifacts"][0]["digest"].removeprefix("sha256:")}==p["zip"],"exact prior selector artifact")
    need(out["ordinary"]["artifacts"]=={"total_count":0,"artifacts":[]},"no prior ordinary release artifact")
    main=get("main.json");need(main["ref"]=="refs/heads/main" and main["object"]["sha"]==MAIN,"exact live main")
    return out
def current_projection(run,jobs,attempt,workflow,head,tree,observed,runner_name):
    r=d.run_projection(run);run_id=int(os.environ["GITHUB_RUN_ID"])
    want={"id":run_id,"run_attempt":1,"head_sha":head,"head_tree":tree,"head_branch":BRANCH,"path":WORKFLOW,"repository_id":1478038091,"head_repository_id":1478038091,"event":"push"}
    need(all(type(r[k]) is type(v) and r[k]==v for k,v in want.items()) and type(r["workflow_id"]) is int and r["workflow_id"]>0 and r["status"] in ("queued","requested","waiting","in_progress") and r["conclusion"] is None,"exact stable current run, nonterminal")
    w=d.pick(workflow,("id","name","path","state"));need(w=={"id":r["workflow_id"],"name":WORKFLOW_NAME,"path":WORKFLOW,"state":"active"},"exact actual positive workflow identity")
    def only(packet):
        need(type(packet["total_count"]) is int and packet["total_count"]==len(packet["jobs"])==1,"one exact own job")
        x=d.pick(packet["jobs"][0],d.AUTH_JOB_FIELDS)
        need(x["name"]=="selector-qualify" and type(x["id"]) is int and x["id"]>0 and type(x["run_id"]) is type(x["run_attempt"]) is int and x["run_id"]==run_id and x["run_attempt"]==1 and x["head_sha"]==head and x["head_branch"]==BRANCH and x["workflow_name"]==WORKFLOW_NAME and x["status"] in ("queued","requested","waiting","in_progress") and x["conclusion"] is None and x["completed_at"] is None,"exact independently queried own stable job")
        return x
    x,y=only(jobs),only(attempt);need(x["id"]==y["id"],"same dual own job id")
    if r["status"] not in ("queued","in_progress") or x["status"]!="in_progress" or y["status"]!="in_progress":return None
    need(x==y and type(x["runner_id"]) is int and x["runner_id"]>0 and type(runner_name) is str and 0<len(runner_name)<=200 and x["runner_name"]==runner_name and x["labels"]==["ubuntu-24.04"],"exact dual active same current runner")
    created,run_start,job_created,job_start=[d.utc_epoch(t)*1_000_000_000 for t in (run["created_at"],run["run_started_at"],x["created_at"],x["started_at"])]
    need(created<=run_start<=job_start<=observed and created<=job_created<=job_start and observed-job_start<=2_700_000_000_000,"exact active current job dates")
    return {"run":r,"job":x,"attempt_job":y,"workflow":w,"observed_utc_ns":observed,"runner":runner_name,"run_created_at":run["created_at"],"run_started_at":run["run_started_at"]}
def raw_current(meta,head,tree,observed):
    raw={k:d.read(meta/("current-"+k+".json"),2_000_000) for k in ("run","jobs","attempt-jobs","workflow")}
    result=current_projection(*(d.strict(raw[k]) for k in ("run","jobs","attempt-jobs","workflow")),head,tree,observed,os.environ.get("RUNNER_NAME"))
    return raw,result
def preflight():
    repo=Path(os.environ["GITHUB_WORKSPACE"]).resolve(strict=True);runner=Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
    setup(repo);head,tree,_=source_identity(repo);meta=runner/META_NAME
    n=int(os.environ["CURRENT_FETCH_ATTEMPT"]);start=int(os.environ["CURRENT_FETCH_START_NS"]);deadline=int(os.environ["CURRENT_PREFLIGHT_DEADLINE_NS"])
    need(1<=n<=3 and 0<deadline-start<=AGE and start<=time.monotonic_ns()<deadline,"bounded metadata attempt")
    observed=time.time_ns();raw,projection=raw_current(meta,head,tree,observed)
    need(time.monotonic_ns()<deadline,"entire metadata deadline, including pending")
    if projection is None:return 75
    admit=time.monotonic_ns();need(admit<deadline,"bounded admission")
    a={"attempt":n,"fetch_start_ns":start,"admitted_ns":admit,"raw":{k:sha(v) for k,v in raw.items()},"projection":projection}
    with (meta/"current-admitted.json").open("xb") as h:h.write(d.canon(a))
    return 0
def current_admission(meta,head,tree,verify,out):
    a=d.strict(d.read(meta/"current-admitted.json"))
    need(type(a) is dict and set(a)=={"attempt","fetch_start_ns","admitted_ns","raw","projection"} and type(a["attempt"]) is int and 1<=a["attempt"]<=3,"closed current metadata")
    raw,cur=raw_current(meta,head,tree,a["projection"]["observed_utc_ns"])
    need(cur is not None and cur==a["projection"] and a["raw"]=={k:sha(v) for k,v in raw.items()},"exact dual current raw authority")
    runtime=d.strict(d.read(out/"provider.json"))["current"]["runtime_read_ns"] if verify else time.monotonic_ns()
    need(all(type(x) is int and x>0 for x in (a["fetch_start_ns"],a["admitted_ns"],runtime)) and a["fetch_start_ns"]<=a["admitted_ns"]<=runtime and runtime-a["fetch_start_ns"]<=AGE,"exact original metadata freshness at runtime read")
    return {**a,"runtime_read_ns":runtime}
def rebind_static(z,repo,stage):
    target=stage/"compiler-prior";target.mkdir(mode=0o700)
    for name,raw in z.items():
        path=target/name;path.parent.mkdir(parents=True,exist_ok=True)
        with path.open("xb") as h:h.write(raw)
        path.chmod(0o644);need(info(d.read(path,MEMBER))==p["members"][name],"exact retained prior raw member")
    oldz=d.prior_zip(z["compiler/qualification.zip"],c.p)
    need(info(oldz["compiler/on/libtriplebit_core.a"])==p["archive"],"exact old qualified ON archive preserved")
    oldstage=stage/"old-qualified";d.build_prior_stage(oldz,c.p,oldstage)
    proof,oldhost=d.verify_prior(oldz,c.p,oldstage,repo,m,None,roster)
    source=d.strict(z["source.json"]);prov=d.strict(z["provider.json"]);host=d.strict(z["host.json"])
    need(source["head"]==PARENT and source["tree"]==TREE and source["compiler_only"] is True and source["native"] is False,"exact prior selector compiler identity")
    need(d.check_prior(prov["qualified"],c.p) and d.canon(prov["measured_parent"])==d.canon(d.strict(d.read(repo/OLD/"PARENT-PROVIDER.json"))),"exact archived historical provider identities")
    expected,dirs=m.inventory(d.git(repo,"ls-tree","-r","-z",PARENT));need(len(expected)==1511 and len(dirs)==56,"exact previous source inventory")
    c.verify_raw(target,source,prov,proof,host,PREVIOUS_WORK,expected,oldz,True)
    current=prior.host_state(m)
    need(d.canon(current["tool_library"])==d.canon(host["tool_library"])==d.canon(oldhost["tool_library"]),"same old/new exact tool/library")
    # Independent actual instruction-boundary proof is bound by exact old raw
    # entry/ELF and independent recorded proof, not rebuilt or timed here.
    return target/"compiler"/"selector",current,{"prior_static":p["zip"],"entry":p["entry"],"elf":p["elf"],"archive":p["archive"],"independent_instruction":p["prior_instruction"],"prior_full_abi":proof,"same_job_raw":True}
ROOT={"source.json","provider.json","prior-static.json","host.json","expiry.json","summary.json","cleanup.json"}
def names(checksums):
    n=ROOT|{"compiler/selector-static.zip"}|{"native/1-on/"+v for v in prior.NATIVE_RECEIPTS}
    if checksums:n.add("SHA256SUMS")
    need(len(n)==(20 if checksums else 19),"exact bounded single role closure")
    return n
def verify_raw(out,source,provider,proof,host,checksums):
    files=prior.collect_set(out,names(checksums))
    need(d.canon(d.strict(files["source.json"]))==d.canon(source) and d.canon(d.strict(files["provider.json"]))==d.canon(provider) and d.canon(d.strict(files["prior-static.json"]))==d.canon(proof),"exact source/provider and same-job prior static rebind")
    need(info(files["compiler/selector-static.zip"])==p["zip"],"retained exact prior selector ZIP")
    h=d.strict(files["host.json"]);labels=["before","before-1-on","after-1-on","after"]
    need(type(h) is dict and set(h)=={"observations","elapsed_ns"} and type(h["elapsed_ns"]) is int and 0<h["elapsed_ns"]<=BATCH and len(h["observations"])==4 and all(d.canon(x)==d.canon({"label":label,"state":host}) for x,label in zip(h["observations"],labels)),"exact same current native host evidence")
    exp=d.strict(files["expiry.json"]);need(type(exp) is list and len(exp)==2 and exp[0]==expiry("before",exp[0]["moment_ns"]) and exp[1]==expiry("finish",exp[1]["moment_ns"]) and exp[0]["moment_ns"]<=exp[1]["moment_ns"],"exact prior artifact live before and after")
    rec,result=prior.native_receipt(files,"1-on",ELF,1,adapter,roster,host)
    need(rec["elapsed_ns"]<=min(h["elapsed_ns"],175_000_000_000),"actual untimed body within original bound")
    want={"status":"SELECTOR_UNTIMED_QUALIFICATION_ONLY","native":True,"qualification_only":True,"performance_claim":False,"metrics":result,"max_rss_kib":rec["max_rss_kib"]}
    need(d.canon(d.strict(files["summary.json"]))==d.canon(want) and d.strict(files["cleanup.json"])=={"native_started":True,"group_absent":True,"static_absent":True,"copyroot_absent":True},"exact qualification and cleanup")
    if checksums:need(files["SHA256SUMS"]=="".join(sha(v)+"  "+k+"\n" for k,v in sorted(files.items()) if k!="SHA256SUMS").encode(),"exact raw qualification checksum")
    return files
def main(verify):
    repo=Path(os.environ["GITHUB_WORKSPACE"]).resolve(strict=True);runner=Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
    setup(repo);head,tree,event=source_identity(repo);meta=runner/META_NAME
    out=runner/"mcs-selector-qualify-receipts";stage=runner/"mcs-selector-qualify-static";copy=runner/"mcs-selector-qualify-private"
    provider={"prior":prior_provider(meta),"current":current_admission(meta,head,tree,verify,out),"main":MAIN}
    source={"head":head,"tree":tree,"parent":PARENT,"parent_tree":TREE,"first_push":event,"run_id":int(os.environ["GITHUB_RUN_ID"]),"job_id":provider["current"]["projection"]["job"]["id"],"runner_id":provider["current"]["projection"]["job"]["runner_id"],"run_attempt":1,"job":"qualify","qualification_only":True,"performance_claim":False}
    zraw=d.read(meta/"selector-static.zip",MEMBER);z=compiler_zip(zraw)
    need(not stage.exists() and not stage.is_symlink() and not copy.exists() and not copy.is_symlink(),"exact fresh static/private roots")
    if not verify:expiry("before",time.time_ns())
    stage.mkdir(mode=0o700);custody={"native_started":False,"absence_verified":True}
    try:
        path,host,proof=rebind_static(z,repo,stage)
        if verify:
            verify_raw(out,source,provider,proof,host,True)
            return
        need(not out.exists() and not out.is_symlink(),"fresh output");out.mkdir(mode=0o700);(out/"compiler").mkdir();(out/"native").mkdir();copy.mkdir(mode=0o700)
        (out/"compiler"/"selector-static.zip").write_bytes(zraw)
        need(info(d.read(out/"compiler"/"selector-static.zip",MEMBER))==p["zip"],"exact retained ZIP")
        prior.group_models();prior.scratch_models()
        exp=[expiry("before",time.time_ns())]
        start=time.monotonic_ns();deadline=start+BATCH;observations=[]
        def observe(label):
            h=prior.host_state(m);need(d.canon(h)==d.canon(host),"unchanged current runner host");observations.append({"label":label,"state":h})
        observe("before");observe("before-1-on")
        # Exact inherited protected function invokes only --qualify, despite
        # historical name run_timing_role. No no-argument measured entry.
        rec=prior.run_timing_role(path,ELF,"1-on",1,1,out/"native"/"1-on",m,adapter,roster,custody,copy,deadline)
        observe("after-1-on");observe("after")
        exp.append(expiry("finish",time.time_ns()))
        need(custody["native_started"] and custody["absence_verified"],"positive owned session closure")
        result=adapter.parse(d.read(out/"native"/"1-on"/"stdout"),1,roster)
        elapsed=time.monotonic_ns()-start;need(0<elapsed<=BATCH,"original aggregate qualification")
        for n,v in (("source.json",source),("provider.json",provider),("prior-static.json",proof),("host.json",{"observations":observations,"elapsed_ns":elapsed}),("expiry.json",exp),("summary.json",{"status":"SELECTOR_UNTIMED_QUALIFICATION_ONLY","native":True,"qualification_only":True,"performance_claim":False,"metrics":result,"max_rss_kib":rec["max_rss_kib"]})):prior.record_json(out/n,v)
    finally:
        if custody["absence_verified"]:
            for q in (stage,copy):
                if q.exists():shutil.rmtree(q)
    need(not stage.exists() and not copy.exists() and custody["absence_verified"],"exact private roots absent")
    prior.record_json(out/"cleanup.json",{"native_started":True,"group_absent":True,"static_absent":True,"copyroot_absent":True})
    files=verify_raw(out,source,provider,proof,host,False)
    (out/"SHA256SUMS").write_text("".join(sha(v)+"  "+k+"\n" for k,v in sorted(files.items())))
    verify_raw(out,source,provider,proof,host,True)
    need(source_identity(repo)==(head,tree,event),"exact source after qualification")
    prior.tools(m)
if __name__=="__main__":
    need(sys.argv[1:] in ([],["--verify"],["--current-preflight"]),"exact fixed qualification-only controller")
    if sys.argv[1:]==["--current-preflight"]:sys.exit(preflight())
    main(sys.argv[1:]==["--verify"])
