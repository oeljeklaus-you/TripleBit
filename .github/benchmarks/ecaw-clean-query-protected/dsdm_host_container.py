"""Exact nonprivileged host container invocation and separate raw outer receipt."""
import io,json,os,pathlib,re,selectors,stat,subprocess,sys,time,types,zipfile
import scope
import dsdm_provider as provider
import dsdm_group_controller as controller
import dsdm_actual_binding as binding
import dsdm_expiry as expiry
import dsdm_full_receipt as full
import dsdm_source_custody as custody
import recovery_guard as g
def need(ok,msg):
    if not ok:raise ValueError(msg)
BASE_IMAGE="python@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f"
CONTAINER_SCOPE={"network":"none","cap_drop":["ALL"],"no_new_privileges":True,"read_only":True,"tmpfs_bytes":3221225472,"source_mount":"/bench-code","parent_mount":"/ecaw-clean-performance","scratch_mount":"/bench"}
def host_mark(stage):
    m=controller.utc();return {"stage":stage,"monotonic_ns":controller.now(),"receipt":expiry.model(stage,m,provider.EXPIRY_ARTIFACTS)}
def outer_verify(members,pins):
    need(type(members) is dict and set(members)=={"group/"+x for x in full.EXACT}|{"host/container-return.json","host/expiry.json","host/container.stdout","host/container.stderr","host/custody.json","SHA256SUMS"},"exact closed outer group raw inventory")
    need(members["SHA256SUMS"]=="".join(binding.sha(v)+"  "+n+"\n" for n,v in sorted(members.items()) if n!="SHA256SUMS").encode(),"exact outer raw checksum closure")
    group={n:members["group/"+n] for n in full.EXACT};result=full.verify(group,pins)
    co=binding.unique(group["group-coordinates.json"]);ci=co["ci"]
    src=binding.unique(group["source-custody.json"]);cust=binding.unique(members["host/custody.json"])
    need(set(cust)=={"source_before","source_after","parent_before","parent_after","pair_before","pair_after"} and binding.canonical(cust["source_before"])==binding.canonical(cust["source_after"])==binding.canonical(src["host"]["before"]) and binding.canonical(cust["parent_before"])==binding.canonical(cust["parent_after"])==binding.canonical(src["parent_before"]) and cust["pair_before"] is cust["pair_after"] is True,"actual exact host source/parent/role-pair before and after container")
    x=binding.unique(members["host/container-return.json"])
    stdout=members["host/container.stdout"];stderr=members["host/container.stderr"]
    need(set(x)=={"returncode","elapsed_ns","start_ns","finish_ns","stdout_sha256","stderr_sha256","group_summary_sha256","ci_sha256","image_id","base_image","container_scope","capture_overflow"} and type(x["capture_overflow"]) is dict and set(x["capture_overflow"])=={"stdout","stderr"} and x["capture_overflow"]["stdout"] is x["capture_overflow"]["stderr"] is False and type(x["image_id"]) is str and re.fullmatch(r"sha256:[0-9a-f]{64}",x["image_id"]) is not None and x["base_image"]==BASE_IMAGE and binding.canonical(x["container_scope"])==binding.canonical(CONTAINER_SCOPE) and type(x["returncode"]) is int and x["returncode"]==0 and scope.u64_ns(x["start_ns"]) and scope.u64_ns(x["finish_ns"]) and scope.u64_ns(x["elapsed_ns"]) and 0<x["elapsed_ns"]<=x["finish_ns"]-x["start_ns"] and x["stdout_sha256"]==binding.sha(stdout) and stderr==b"" and x["stderr_sha256"]==binding.sha(stderr) and x["group_summary_sha256"]==binding.sha(group["group-summary.json"]) and x["ci_sha256"]==binding.sha(binding.canonical(ci)),"actual bounded normal container return bound to exact group raw")
    need(stdout==binding.canonical({"kind":"DSDM_GROUP_RAW_COMPLETE","group":ci["group"],"members":len(group),"summary_sha256":x["group_summary_sha256"],"performance_authority":False}),"exact normally returned container result, no performance authority")
    checks=binding.unique(members["host/expiry.json"]);need(type(checks) is list and len(checks)==4,"exact host before fetch, after provider, before container and finish expiry")
    old_u=-1;old_m=-1
    for row,stage in zip(checks,("batch","batch","batch","finish")):
        need(set(row)=={"stage","monotonic_ns","receipt"} and row["stage"]==stage and scope.u64_ns(row["monotonic_ns"]) and row["monotonic_ns"]>=old_m,"exact ordered host monotonic shape")
        moment=row["receipt"]["moment_ns"];need(scope.u64_ns(moment) and moment>=old_u and row["receipt"]==expiry.model(stage,moment,provider.EXPIRY_ARTIFACTS),"exact ordered host UTC all-artifact lifetime");old_m=row["monotonic_ns"];old_u=moment
    need(checks[2]["monotonic_ns"]<=x["start_ns"]<x["finish_ns"]<=checks[3]["monotonic_ns"],"actual host/container normal-return monotonic enclosure")
    # Host and container UTC are the same runner clock domain, but retain
    # separate monotonic coordinates. All group's UTC and benign UTC enclosed.
    check=binding.unique(group["group-expiry.json"])["checks"];ben=binding.unique(group["benign/benign-expiry.json"])
    need(checks[2]["receipt"]["moment_ns"]<=ben[0]["receipt"]["moment_ns"]<=ben[-1]["receipt"]["moment_ns"]<=check[0]["moment_ns"]<=check[-1]["moment_ns"]<=checks[3]["receipt"]["moment_ns"],"exact actual host/benign/group UTC enclosure")
    return result
def verify_outer_zip(raw,archive_pin,artifact_cap,pins):
    expected={"group/"+x for x in full.EXACT}|{"host/container-return.json","host/expiry.json","host/container.stdout","host/container.stderr","host/custody.json","SHA256SUMS"}
    need(type(artifact_cap) is int and 0<artifact_cap<=scope.SCRATCH_MAX and type(raw) is bytes and 0<len(raw)<=artifact_cap and binding.pin(raw)==archive_pin,"exact externally pinned bounded actual archive")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        xs=z.infolist();names=[x.filename for x in xs];need(len(names)==len(set(names))==len(expected)==85 and set(names)==expected and sum(x.file_size for x in xs)<=artifact_cap,"exact closed complete outer ZIP")
        out={}
        for x in xs:
            custody.safe_path(x.filename);need(not x.is_dir() and stat.S_IFMT(x.external_attr>>16) in (0,stat.S_IFREG) and not x.flag_bits&1 and 0<=x.file_size<=scope.OUTPUT_MAX,"exact bounded regular unencrypted ZIP member")
            b=z.read(x.filename);need(len(b)==x.file_size,"complete actual CRC member read");out[x.filename]=b
    return outer_verify(out,pins)
def capture_piece(buffers,overflow,name,chunk):
    # Existing host receipt cap, not a host AS/RSS claim. Never retain more
    # than the existing per-stream 1MiB bound; bounded reads continue to EOF.
    need(name in ("stdout","stderr") and type(chunk) is bytes and 0<len(chunk)<=65536,"fixed host stream capture chunk")
    buf=buffers[name];remaining=scope.OUTPUT_MAX-len(buf)
    need(0<=remaining<=scope.OUTPUT_MAX,"bounded host capture buffer")
    if len(chunk)>remaining:overflow[name]=True
    buf.extend(chunk[:remaining])

def bounded_host_capture(cmd):
    # Same fixed Docker argv and job deadline as before. Keep reading both
    # pipes after overflow so the observed container exits normally; never
    # alter native signal/cleanup/deadline semantics or claim host RSS bounds.
    buffers={"stdout":bytearray(),"stderr":bytearray()}
    overflow={"stdout":False,"stderr":False}
    with subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE) as child:
        with selectors.DefaultSelector() as sel:
            for name,stream in (("stdout",child.stdout),("stderr",child.stderr)):
                os.set_blocking(stream.fileno(),False)
                sel.register(stream,selectors.EVENT_READ,name)
            while sel.get_map():
                for key,event in sel.select():
                    if not event&selectors.EVENT_READ:continue
                    try:chunk=os.read(key.fd,65536)
                    except BlockingIOError:continue
                    if not chunk:sel.unregister(key.fileobj);continue
                    capture_piece(buffers,overflow,key.data,chunk)
        code=child.wait()
    return types.SimpleNamespace(returncode=code,stdout=bytes(buffers["stdout"]),stderr=bytes(buffers["stderr"]),overflow=overflow)

def actual_container():
    temp=pathlib.Path(os.environ["RUNNER_TEMP"]).resolve(strict=True);w=temp/"dsdm-bounded";parents=temp/"dsdm-parent-inputs";code=pathlib.Path(__file__).resolve(strict=True).parent
    ci,source=provider.verify_runtime_context(w)
    need(os.getuid()!=0 and os.getgid()!=0 and os.getuid()==os.geteuid() and os.getgid()==os.getegid(),"same exact non-root host")
    image=os.environ["DSDM_IMAGE_ID"];need(re.fullmatch(r"sha256:[0-9a-f]{64}",image) is not None,"exact pinned freshly built image ID")
    pre=binding.unique(controller.read_sealed(w/"expiry-host-before-fetch.json",g.MIB));after=binding.unique(controller.read_sealed(w/"expiry-host-after-provider.json",g.MIB))
    def parent_inputs():
        need(parents.resolve(strict=True)==parents and set(x.name for x in parents.iterdir())=={"receive_performance.py","EXPECTED-FIXTURES.json","ECAW-PROJECTED-EXPECTED-FIXTURES.json"},"exact only three host parent input leaves")
        out={}
        for n,length,digest in (("receive_performance.py",4800,custody.PARENT_RECEIVER_SHA),("EXPECTED-FIXTURES.json",10174,custody.PARENT_EXPECTED_SHA),("ECAW-PROJECTED-EXPECTED-FIXTURES.json",10176,custody.PARENT_PROJECTED_SHA)):
            raw=custody.bounded_regular(parents,n,length,"100644");need(binding.pin(raw)=={"bytes":length,"sha256":digest},"exact host parent input source bytes");out[n]=binding.pin(raw)
        return out
    source_before=provider.verify_source_inventory(source["source_set_sha256"]);parent_before=parent_inputs();pair_before=provider.validate_pair_directory(w/"dsdm-artifacts")
    before=host_mark("batch");checks=[pre,after,before]
    cmd=["docker","run","--rm","--network","none","--cap-drop","ALL","--security-opt","no-new-privileges","--user",str(os.getuid())+":"+str(os.getgid()),"--read-only","--tmpfs","/tmp:rw,nosuid,nodev,size=3221225472","--mount",f"type=bind,src={code},dst=/bench-code,readonly","--mount",f"type=bind,src={parents},dst=/ecaw-clean-performance,readonly","--mount",f"type=bind,src={w},dst=/bench"]
    for k in ("GITHUB_ACTIONS","GITHUB_RUN_ID","GITHUB_RUN_ATTEMPT","GITHUB_SHA","GITHUB_JOB","GITHUB_REF","DSDM_SOURCE_SHA"):cmd+=["-e",k]
    cmd += [image,"/bin/bash","/bench-code/run_group.sh"]
    start=controller.now();t=time.monotonic_ns()
    actual=bounded_host_capture(cmd)
    elapsed=time.monotonic_ns()-t;finish=controller.now();checks.append(host_mark("finish"))
    # Preserve actual observation on failure too; no positive artifact on HOLD.
    controller.write_sealed(w/"host-container.stdout",actual.stdout,scope.OUTPUT_MAX,True);controller.write_sealed(w/"host-container.stderr",actual.stderr,scope.OUTPUT_MAX,True)
    if any(actual.overflow.values()):controller.write_sealed(w/"host-container.overflow.json",binding.canonical({"overflow":actual.overflow,"retained_stdout":len(actual.stdout),"retained_stderr":len(actual.stderr),"status":"HOLD_BOUNDED_HOST_CAPTURE"}))
    need(actual.overflow=={"stdout":False,"stderr":False} and actual.returncode==0 and actual.stderr==b"" and 0<len(actual.stdout)<=scope.OUTPUT_MAX and 0<elapsed<=finish-start,"actual normal complete isolated container return")
    out=w/"dsdm-group-result";need(out.resolve(strict=True)==out,"exact owned group result folder")
    found={x.relative_to(out).as_posix() for x in out.rglob("*") if not x.is_dir()}
    need(found==full.EXACT,"exact positive group raw inventory")
    group={n:controller.read_sealed(out.joinpath(*custody.safe_path(n)),scope.OUTPUT_MAX,True) for n in full.EXACT}
    result=full.verify(group,provider.role_pins())
    source_after=provider.verify_source_inventory(source["source_set_sha256"]);parent_after=parent_inputs();pair_after=provider.validate_pair_directory(w/"dsdm-artifacts")
    host_custody={"source_before":source_before,"source_after":source_after,"parent_before":parent_before,"parent_after":parent_after,"pair_before":pair_before,"pair_after":pair_after}
    record={"returncode":actual.returncode,"elapsed_ns":elapsed,"start_ns":start,"finish_ns":finish,"stdout_sha256":binding.sha(actual.stdout),"stderr_sha256":binding.sha(actual.stderr),"group_summary_sha256":binding.sha(group["group-summary.json"]),"ci_sha256":binding.sha(binding.canonical(ci)),"image_id":image,"base_image":BASE_IMAGE,"container_scope":CONTAINER_SCOPE,"capture_overflow":actual.overflow}
    members={"group/"+n:v for n,v in group.items()};members.update({"host/container-return.json":binding.canonical(record),"host/expiry.json":binding.canonical(checks),"host/container.stdout":actual.stdout,"host/container.stderr":actual.stderr,"host/custody.json":binding.canonical(host_custody)})
    members["SHA256SUMS"]="".join(binding.sha(v)+"  "+n+"\n" for n,v in sorted(members.items())).encode()
    need(outer_verify(members,provider.role_pins())==result,"complete exact outer normal-return replay")
    expiry.model("finish",controller.utc(),provider.EXPIRY_ARTIFACTS)
    final=w/"dsdm-actual-result";need(not final.exists() and not final.is_symlink(),"fresh exact positive final artifact")
    final.mkdir(mode=0o700)
    for n,v in members.items():
        path=final.joinpath(*custody.safe_path(n));path.parent.mkdir(mode=0o700,parents=True,exist_ok=True);controller.write_sealed(path,v,scope.OUTPUT_MAX,True)
    need(all(controller.read_sealed(final.joinpath(*custody.safe_path(n)),scope.OUTPUT_MAX,True)==v for n,v in members.items()) and g.logical_size((w,))<=scope.SCRATCH_MAX,"exact final raw readback and original scratch cap")
    expiry.model("finish",controller.utc(),provider.EXPIRY_ARTIFACTS)
    print("DSDM_GROUP_RAW_ARTIFACT_COMPLETE",ci["group"],len(members),binding.sha(group["group-summary.json"]),flush=True)
if __name__=="__main__":actual_container()
