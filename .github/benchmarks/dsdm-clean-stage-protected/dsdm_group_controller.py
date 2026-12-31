"""One fixed DSDM group controller, HARD until complete external source review.
Four groups independently; no direct native entry or generic argv.
"""
import hashlib,json,math,os,pathlib,stat,subprocess,sys,time
import scope
import dsdm_provider as provider
import dsdm_actual_binding as binding
import dsdm_expiry as expiry
import dsdm_offline as offline
import recovery_guard as g
import observe_prework_probe as observer
import benign_probe as benign
import dsdm_source_custody as custody

W=pathlib.Path("/bench")
CODE=pathlib.Path("/bench-code")
LAUNCHER_SHA="7db91146c4a8fb8fbb35a6d7754d731e790d4f5d0224ea435fd49854f6d09a20"
OBSERVER_SHA="5e49df8fde9e95603da5ed11a0eef50e363b58cb6220f4045b897e14a48c033f"
def need(ok,why):
    if not ok:raise ValueError(why)
def now():
    x=time.monotonic_ns();need(scope.u64_ns(x),"actual monotonic uint64 coordinate");return x
def utc():
    x=time.time_ns();need(scope.u64_ns(x),"actual UTC uint64 coordinate");return x
def read_sealed(path,limit,empty=False):
    fd=os.open(path,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW|os.O_CLOEXEC)
    try:
        a=os.fstat(fd)
        def ident(x):return (x.st_dev,x.st_ino,x.st_mode,x.st_uid,x.st_nlink,x.st_size,x.st_mtime_ns,x.st_ctime_ns)
        need(stat.S_ISREG(a.st_mode) and a.st_uid==os.getuid() and a.st_nlink==1 and stat.S_IMODE(a.st_mode)==0o400 and (0 if empty else 1)<=a.st_size<=limit,"owned bounded immutable evidence")
        with os.fdopen(fd,"rb",closefd=False) as h:b=h.read(a.st_size+1)
        need(len(b)==a.st_size and ident(a)==ident(os.fstat(fd))==ident(path.lstat()),"stable complete evidence read")
        return b
    finally:os.close(fd)
def write_sealed(path,raw,limit=scope.OUTPUT_MAX,empty=False):
    need(type(raw) is bytes and (0 if empty else 1)<=len(raw)<=limit,"bounded exact new evidence")
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600)
    try:
        with os.fdopen(fd,"wb",closefd=False) as h:h.write(raw);h.flush()
        os.fchmod(fd,0o400)
    finally:os.close(fd)
    need(read_sealed(path,limit,empty)==raw,"exact sealed evidence readback")
def seal_guard(directory):
    expected={"terminal.json","completion.json","native.stdout","native.stderr","gate-status.partial"}
    need(directory.resolve(strict=True)==directory and set(x.name for x in directory.iterdir())==expected,"closed exact native guard evidence")
    out={}
    for n in sorted(expected):
        p=directory/n;fd=os.open(p,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW|os.O_CLOEXEC)
        try:
            a=os.fstat(fd);need(stat.S_ISREG(a.st_mode) and a.st_uid==os.getuid() and a.st_nlink==1 and stat.S_IMODE(a.st_mode) in (0o400,0o600),"exact owned guard receipt")
            os.fchmod(fd,0o400)
        finally:os.close(fd)
        out[n]=read_sealed(p,scope.OUTPUT_MAX,n in {"native.stdout","native.stderr","gate-status.partial"})
    return out
BENIGN_NAMES=("prework-observer-normal-return.json","prework-probe-observed.json","prework-probe-proof/approval.json","prework-probe-proof/attempt-once.json","prework-probe-run1/terminal.json","prework-probe-run1/completion.json","prework-probe-run1/native.stdout","prework-probe-run1/native.stderr","prework-probe-run1/gate-status.partial","prework-probe-run1/probe-verification.json")
def sealed_benign_members():
    return {n:read_sealed(W/n,scope.OUTPUT_MAX,n.endswith(("native.stderr","gate-status.partial"))) for n in BENIGN_NAMES}
def benign_raw_digest(members):
    need(set(members)==set(BENIGN_NAMES),"exact same-job benign raw inventory")
    return binding.sha(binding.canonical({n:binding.pin(b) for n,b in sorted(members.items())}))
def role_identity(mode,pins):
    path=W/"dsdm-artifacts"/(mode+"-binary")
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
    try:
        a=os.fstat(fd)
        need(stat.S_ISREG(a.st_mode) and a.st_uid==os.getuid() and a.st_nlink==1 and stat.S_IMODE(a.st_mode)==0o500,"exact owned read/execute-only role")
        role=pins["roles"][mode];need(type(role["mode"]) is int and role["mode"]==scope.COMPILE_MODE==1 and role["variant"]==mode,"exact explicit ON selector role")
        pin=role["elf"]
        need(a.st_size==pin["bytes"],"exact role length")
        digest,b=g.hash_fd(fd,16*g.MIB)
        need(digest==pin["sha256"] and (a.st_dev,a.st_ino,a.st_size,a.st_mode,a.st_ctime_ns,a.st_mtime_ns)==(b.st_dev,b.st_ino,b.st_size,b.st_mode,b.st_ctime_ns,b.st_mtime_ns),"exact live role bytes")
        return {"dev":a.st_dev,"ino":a.st_ino,"bytes":a.st_size,"sha256":digest,"mode":mode,"before_sha256":digest,"after_sha256":digest}
    finally:os.close(fd)
def record_expiry(group,stage,index,checks,observed):
    # exact same process observations of actual UTC and monotonic clock.
    m=utc();v=expiry.model(stage,m,provider.EXPIRY_ARTIFACTS);row={"group":group,"stage":stage,"index":index,"moment_ns":m,"receipt":v};checks.append(row)
    observed.append({"group":group,"stage":stage,"index":index,"monotonic_ns":now(),"utc_receipt_sha256":binding.sha(binding.canonical(row))})
def do_group(ci,source,provider_raw,benign_raw,proof_dir):
    provider.require_frozen_authority()
    group=ci["group"];need(type(group) is int and 0<=group<4,"one exact group")
    source_raw=binding.canonical(source);source_pin=binding.sha(source_raw);provider_pin=binding.sha(provider_raw);benign_pin=binding.sha(benign_raw)
    ci_pin=provider.current_ci_shape(ci,source)
    pins=provider.role_pins()
    checks=[];observed=[];coords=[];arms=[];ids=[]
    # Controller is entered only after exact same-job benign proof and fresh
    # group attempt sealed; no native execution outside fixed fresh arm scripts.
    record_expiry(group,"batch",-1,checks,observed)
    batch_start=now();need(batch_start<=scope.UINT64_MAX-scope.BATCH_NS,"exact absolute batch deadline")
    deadline=batch_start+scope.BATCH_NS
    for i,mode in enumerate(scope.ORDER):
        before=role_identity(mode,pins)
        approval={"kind":"dsdm-fixed-private-stage-runtime-approval-v1","ci":ci_pin,"group":group,"index":i,"mode":mode,"scope":scope.SCOPE,"role_elf":pins["roles"][mode]["elf"],"plan_sha256":source["source_set_sha256"],"source_set_sha256":source["source_set_sha256"],"provider_sha256":provider_pin,"same_job_benign_sha256":benign_pin,"attempt_once":True,"argv":[scope.group_argv(group)],"allocator":"single-arena","limits":{"as_soft":scope.AS_SOFT,"as_hard":scope.AS_HARD,"aggregate_rss":scope.AGG_RSS_MAX,"output":scope.OUTPUT_MAX,"scratch":scope.SCRATCH_MAX,"body_seconds":175,"cleanup_seconds":5,"batch_seconds":720,"postexec_fds":[0,1,2]},"native_capability":False,"corpus":False,"performance_claim":False}
        import dsdm_admission as admission
        need(admission.validate_approval_shape(approval,pins)["shape_only"] is True,"fixed one arm approval shape")
        write_sealed(proof_dir/f"arm-{i}-approval.json",binding.canonical(approval))
        record_expiry(group,"arm",i,checks,observed)
        cmd=[sys.executable,"-B",str(CODE/"dsdm_arm_runner.py"),str(group),str(i)]
        env={k:os.environ[k] for k in ("PATH","LANG","LC_ALL","TZ","GITHUB_ACTIONS","GITHUB_RUN_ID","GITHUB_RUN_ATTEMPT","GITHUB_SHA","GITHUB_JOB","DSDM_SOURCE_SHA") if k in os.environ}
        if "GITHUB_REF" in os.environ:env["GITHUB_REF"]=os.environ["GITHUB_REF"]
        start=now();need(deadline-start>=scope.ARM_NS,"full original 175+5-second arm budget remains before launch")
        t=time.monotonic()
        result=subprocess.run(cmd,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=180,check=False)
        elapsed=time.monotonic()-t;finish=now()
        record_expiry(group,"finish",i,checks,observed)
        need(result.returncode==0 and not result.stderr and 0<len(result.stdout)<=scope.OUTPUT_MAX and 0<elapsed<180 and finish<deadline,"actual normal bounded independent launcher return")
        after=role_identity(mode,pins);need(before==after,"exact byte and inode identity before and after")
        raw=seal_guard(W/f"dsdm-group-{group}-arm-{i}")
        raw["launcher.stdout"]=result.stdout;raw["launcher.stderr"]=result.stderr
        raw["launcher-return.json"]=binding.canonical({"returncode":result.returncode,"elapsed_s":elapsed,"stdout_sha256":binding.sha(result.stdout),"stderr_sha256":binding.sha(result.stderr)})
        review=offline.replay_pure_physical(raw,mode,group,before,pins)
        coord={"group":group,"index":i,"mode":mode,"ci":ci_pin,"source_sha256":source_pin,"provider_sha256":provider_pin,"same_job_benign_sha256":benign_pin,"start_ns":start,"finish_ns":finish,**{k:review[k] for k in ("normal_return_sha256","terminal_sha256","stdout_sha256")}}
        coords.append(coord);arms.append(raw);ids.append(before)
        need(g.logical_size((W,))<=scope.SCRATCH_MAX,"original total scratch cap")
    batch_finish=now();record_expiry(group,"finish",-1,checks,observed)
    need(batch_finish<deadline,"original complete batch deadline")
    packet=binding.pure_group_packet(group,ci,source_raw,provider_raw,benign_raw,arms,ids,coords,pins,batch_start,batch_finish,checks,provider.EXPIRY_ARTIFACTS,observed)
    out={"group-source.json":source_raw,"group-provider.json":provider_raw,"group-benign.json":benign_raw,"group-expiry.json":binding.canonical({"group":group,"checks":checks,"artifact_projection":provider.EXPIRY_ARTIFACTS,"monotonic_observed":observed}),"group-coordinates.json":binding.canonical({"group":group,"ci":ci,"batch_start_ns":batch_start,"batch_finish_ns":batch_finish,"coords":coords}),"group-summary.json":binding.canonical(packet)}
    for i,raw in enumerate(arms):
        prefix=f"arm-{i}/"
        out.update({prefix+k:v for k,v in raw.items()});out[prefix+"role-identity.json"]=binding.canonical(ids[i]);out[prefix+"arm-binding.json"]=binding.canonical(packet["bindings"][i])
    # Controller final materialization must also stage complete actual raw
    # provider/benign/source custody files, not just these 47 core members.
    need(now()<deadline,"complete group receipt construction within original 720s")
    return out,packet
def final_raw_inventory(core,approval_docs,provider_docs,benign_docs,source_receipt,group,zip_cap):
    # Pure exact packet assembly, no native or file materialization here.
    # Full previous donor benign raw evidence, no duplicate stdout exclusion.
    need(type(core) is dict and len(core)==46 and type(group) is int and 0<=group<4,"exact raw core before checksum")
    fixed_provider={"prior-provider.json","current-ci.json","current-ci-origin.json","first-created-event.json","renewed-build-verification.json","kernel-qualification.zip"}
    fixed_benign=set(BENIGN_NAMES)|{"benign-expiry.json","observer-outer-return.json"}
    fixed_approvals={"batch-attempt.json"}|{f"arm-{i}-{k}.json" for i in range(4) for k in ("approval","attempt","expiry")}
    need(set(approval_docs)==fixed_approvals and set(provider_docs)==fixed_provider and set(benign_docs)==fixed_benign and type(source_receipt) is bytes,"exact closed provider/benign/source raw record")
    members={**core,**{"approval/"+n:v for n,v in approval_docs.items()},**{"provider/"+n:v for n,v in provider_docs.items()},**{"benign/"+n:v for n,v in benign_docs.items()},"source-custody.json":source_receipt}
    need(len(members)==78 and all(type(v) is bytes and 0<=len(v)<=scope.OUTPUT_MAX for v in members.values()),"exact bounded closed full group receipt members")
    members["SHA256SUMS"]="".join(binding.sha(v)+"  "+n+"\n" for n,v in sorted(members.items())).encode()
    all_pins={k:binding.pin(v) for k,v in members.items()}
    need(sum(x["bytes"] for x in all_pins.values())<=zip_cap,"complete raw group cap")
    return members,all_pins
def seal_owned(path,limit=scope.OUTPUT_MAX,empty=False):
    fd=os.open(path,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW|os.O_CLOEXEC)
    try:
        a=os.fstat(fd);need(stat.S_ISREG(a.st_mode) and a.st_uid==os.getuid() and a.st_nlink==1 and stat.S_IMODE(a.st_mode) in (0o400,0o600),"exact owned evidence prior sealing")
        os.fchmod(fd,0o400)
    finally:os.close(fd)
    return read_sealed(path,limit,empty)
def parent_mount_receipt():
    root=pathlib.Path("/dsdm-clean-performance")
    need(root.resolve(strict=True)==root and set(x.name for x in root.iterdir())=={"receive_performance.py","EXPECTED-FIXTURES.json"} and os.statvfs(root).f_flag&os.ST_RDONLY,"exact two-leaf read-only parent source mount")
    result={}
    for n,length,digest in (("receive_performance.py",5730,custody.PARENT_RECEIVER_SHA),("EXPECTED-FIXTURES.json",41088,custody.PARENT_EXPECTED_SHA)):
        b=custody.bounded_regular(root,n,length,"100644");need(binding.pin(b)=={"bytes":length,"sha256":digest},"exact immutable parent leaf");result[n]=binding.pin(b)
    return result
def run_benign_once(ci,source):
    # Original donor's actual independent bounded launcher with same-job proof.
    provider.require_frozen_authority()
    prior=[]
    def mark(stage):
        moment=utc();mono=now();prior.append({"stage":stage,"monotonic_ns":mono,"receipt":expiry.model(stage,moment,provider.EXPIRY_ARTIFACTS)})
    mark("batch")
    cmd=[sys.executable,"-B",str(CODE/"prepare_approval.py")]
    result=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30,check=False)
    need(result.returncode==0 and not result.stderr and len(result.stdout)==65 and result.stdout[-1:]==b"\n","exact benign approval preparation only")
    approval=result.stdout[:-1].decode("ascii","strict");need(binding.digest(approval),"exact benign approval digest")
    mark("batch")
    start=now()
    cmd=[sys.executable,"-B",str(CODE/"observe_prework_probe.py"),"--workspace",str(W),"--approval-sha256",approval,"--launcher-sha256",LAUNCHER_SHA,"--observer-sha256",OBSERVER_SHA]
    t=time.monotonic();result=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=180,check=False);elapsed=time.monotonic()-t;finish=now()
    need(result.returncode==0 and result.stderr==b"" and 0<len(result.stdout)<=g.MIB and 0<elapsed<180 and finish>start,"actual outer normal harmless observer return")
    write_sealed(W/"prework-observer-normal-return.json",result.stdout)
    for n in BENIGN_NAMES:
        seal_owned(W/n,scope.OUTPUT_MAX,n.endswith(("native.stderr","gate-status.partial")))
    members=sealed_benign_members();need(members["prework-observer-normal-return.json"]==members["prework-probe-observed.json"],"actual harmless observer normal stdout equals exact observed proof")
    normal=observer.verify_observed_prework_probe(W,LAUNCHER_SHA,OBSERVER_SHA,benign.ci_context(),binding.sha(result.stdout))
    need(normal==binding.unique(result.stdout),"actual independent same-job physical benign proof")
    mark("batch")
    raw={"returncode":result.returncode,"elapsed_s":elapsed,"start_ns":start,"finish_ns":finish,"stdout_sha256":binding.sha(result.stdout),"stderr_sha256":binding.sha(result.stderr)}
    write_sealed(W/"observer-outer-return.json",binding.canonical(raw));write_sealed(W/"benign-expiry.json",binding.canonical(prior))
    completed=now()
    ci_pin=provider.current_ci_shape(ci,source);provider_raw=read_sealed(W/"group-provider.json",g.MIB)
    b={"group":ci["group"],"ci_sha256":ci_pin,"source_sha256":binding.sha(binding.canonical(source)),"provider_sha256":binding.sha(provider_raw),"normal_return":True,"raw_members_sha256":benign_raw_digest(members),"completed_monotonic_ns":completed,"authority":False}
    write_sealed(W/"group-benign.json",binding.canonical(b))
    return binding.canonical(b)
def verify_full_raw(members):
    # Separate complete raw receiver; exact core/extra member closure and actual
    # cross-bind, not an alternate raw numerical parser or proof of provider
    # execution without independent external CI metadata.
    import dsdm_full_receipt as full
    return full.verify(members,provider.role_pins())
def run_actual_group():
    ci,source=provider.verify_runtime_context(W);provider.require_frozen_authority()
    need(benign.ci_context()=={"run_id":str(ci["run_id"]),"run_attempt":"1","head_sha":ci["head"],"job":"dsdm-protected-group"},"same actual unprivileged isolated job")
    need(CODE.resolve(strict=True)==CODE and os.statvfs(CODE).f_flag&os.ST_RDONLY,"exact read-only reviewed source mount")
    source_sha=source["source_set_sha256"];before=provider.verify_source_inventory(source_sha);parent_before=parent_mount_receipt()
    provider.validate_pair_directory(W/"dsdm-artifacts")
    need(provider.verify_kernel_qualification(W/"kernel-qualification.zip") is True,"prior exact direct harmless raw kernel qualification")
    braw=run_benign_once(ci,source);praw=read_sealed(W/"group-provider.json",g.MIB)
    provider_proof=W/"dsdm-provider-proof";need(not provider_proof.exists() and not provider_proof.is_symlink(),"fresh closed static provider evidence root")
    provider_proof.mkdir(mode=0o700)
    copied_names=("group-source.json","group-provider.json","group-benign.json","current-ci.json","current-ci-origin.json","prior-provider.json","first-created-event.json","renewed-build-verification.json","kernel-qualification.zip","host-source-custody.json","benign-expiry.json","observer-outer-return.json")
    for n in copied_names:write_sealed(provider_proof/n,read_sealed(W/n,g.MIB))
    need(g.logical_size((W,))<=scope.SCRATCH_MAX,"actual complete initial scratch cap")
    proof=W/"dsdm-batch-proof";need(not proof.exists() and not proof.is_symlink(),"fresh group proof")
    proof.mkdir(mode=0o700)
    attempt={"group":ci["group"],"ci_sha256":provider.current_ci_shape(ci,source),"source_sha256":binding.sha(binding.canonical(source)),"provider_sha256":binding.sha(praw),"same_job_benign_sha256":binding.sha(braw),"attempt_once":True}
    write_sealed(proof/"batch-attempt.json",binding.canonical(attempt))
    core,packet=do_group(ci,source,praw,braw,proof)
    coord=binding.unique(core["group-coordinates.json"]);deadline=coord["batch_start_ns"]+scope.BATCH_NS
    need(scope.u64_ns(deadline) and now()<deadline,"original complete group deadline after core")
    need(set(x.name for x in provider_proof.iterdir())==set(copied_names) and all(read_sealed(provider_proof/n,g.MIB)==read_sealed(W/n,g.MIB) for n in copied_names),"exact provider proof custody after group")
    after=provider.verify_source_inventory(source_sha);parent_after=parent_mount_receipt();need(before==after and parent_before==parent_after,"exact current source and immutable parent mount before/after")
    host=read_sealed(W/"host-source-custody.json",g.MIB)
    source_receipt=binding.canonical({"host":binding.unique(host),"container_before":before,"container_after":after,"parent_before":parent_before,"parent_after":parent_after,"source_set_sha256":source_sha})
    approvals={x.name:read_sealed(x,g.MIB) for x in proof.iterdir()}
    providers={n:read_sealed(W/n,g.MIB) for n in ("prior-provider.json","current-ci.json","current-ci-origin.json","first-created-event.json","renewed-build-verification.json","kernel-qualification.zip")}
    benign_docs=sealed_benign_members();benign_docs.update({n:read_sealed(W/n,g.MIB) for n in ("benign-expiry.json","observer-outer-return.json")})
    members,pins=final_raw_inventory(core,approvals,providers,benign_docs,source_receipt,ci["group"],scope.SCRATCH_MAX)
    need(verify_full_raw(members)==packet,"exact complete raw current group replay, including benign and approval chain")
    expiry.model("finish",utc(),provider.EXPIRY_ARTIFACTS)
    out=W/"dsdm-group-result";need(not out.exists() and not out.is_symlink(),"fresh exact positive artifact")
    out.mkdir(mode=0o700)
    for n,raw in members.items():
        path=out.joinpath(*custody.safe_path(n));path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        write_sealed(path,raw,scope.OUTPUT_MAX,True)
    for n,raw in members.items():need(read_sealed(out.joinpath(*custody.safe_path(n)),scope.OUTPUT_MAX,True)==raw,"exact final raw readback")
    need(g.logical_size((W,))<=scope.SCRATCH_MAX and now()<deadline,"original final scratch and complete group deadline")
    expiry.model("finish",utc(),provider.EXPIRY_ARTIFACTS)
    sys.stdout.buffer.write(binding.canonical({"kind":"DSDM_GROUP_RAW_COMPLETE","group":ci["group"],"members":len(members),"summary_sha256":binding.sha(core["group-summary.json"]),"performance_authority":False}));sys.stdout.buffer.flush()
if __name__=="__main__":run_actual_group()
