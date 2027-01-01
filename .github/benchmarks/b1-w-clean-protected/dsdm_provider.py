"""Pure static matched DSDM artifact validator. Hard deny all native/materialization."""
import hashlib,io,json,stat,zipfile
CAP=32*1024*1024
def need(ok,why):
    if not ok:raise ValueError(why)
def sha(b):return hashlib.sha256(b).hexdigest()
def pin(b):return {"bytes":len(b),"sha256":sha(b)}
def unique(raw):
    def pairs(rows):
        d={}
        for k,v in rows:need(k not in d,"duplicate key");d[k]=v
        return d
    def finite(v):
        import math
        x=float(v);need(math.isfinite(x),"finite JSON number");return x
    return json.loads(raw,object_pairs_hook=pairs,parse_float=finite,parse_constant=lambda v: (_ for _ in ()).throw(ValueError(v)))
def validate_pair_zip(raw,p):
    need(type(p) is dict and type(p.get("group")) is int and p["group"] in (0,1) and all(p[k] is None for k in ("current_inherited_stock","renewed_current_benign_authority","current_exact_provider_projection","runtime_authority")),"exact W pure selection, no runtime authority")
    a=p["artifact"]
    need(type(raw) is bytes and type(a["bytes"]) is int and len(raw)==a["bytes"]<=CAP and sha(raw)==a["sha256"],"exact independently audited matched W static ZIP")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        xs=z.infolist();names=[x.filename for x in xs]
        need(type(a["members"]) is type(a["raw_bytes"]) is int and len(names)==len(set(names))==a["members"]==71 and set(names)==set(p["member_pins"]) and sum(x.file_size for x in xs)==a["raw_bytes"]<=CAP,"exact whole W archive, both helper routes")
        need(all(not x.is_dir() and stat.S_IFMT(x.external_attr>>16) in (0,stat.S_IFREG) and not x.flag_bits&1 and 0<x.file_size<=16*1024*1024 for x in xs),"bounded normal static members")
        f={x.filename:z.read(x) for x in xs}
    need(all(type(p["member_pins"][n]["bytes"]) is int and pin(b)==p["member_pins"][n] for n,b in f.items()),"all actual independently audited raw member pins")
    need(f["SHA256SUMS"]==''.join(sha(b)+"  "+n+"\n" for n,b in sorted(f.items()) if n!="SHA256SUMS").encode(),"exact checksum closure")
    source=unique(f["source.json"]);summary=unique(f["summary.json"])
    need(json.dumps(source,sort_keys=True,allow_nan=False)==json.dumps(p["source"],sort_keys=True,allow_nan=False) and type(p["summary_pin"]["bytes"]) is int and pin(f["summary.json"])==p["summary_pin"],"exact full static source and summary records")
    need(source["scope"]=="same-job B1 dual posting OFF/ON with B1 and S2 fixed1 MCS0 compiler-only, no runtime" and summary["status"]=="PASS_B1_DUAL_POSTING_W_CLEAN_MATCHED_COMPILER_ONLY" and summary["same_helpers"]==["performance_wa","performance_wb"] and summary["native"] is summary["data"] is summary["timing"] is summary["runtime_authority"] is False,"no native compiler-only proof")
    helper=("performance_wa","performance_wb")[p["group"]]
    for role in ("off","on"):
        r=unique(f[role+"/role.json"]);s=p["roles"][role]
        need(type(r["mode"]) is int and r["mode"]==int(role=="on") and r["role"]==role and all(type(s[k]) is dict and set(s[k])=={"bytes","sha256"} and type(s[k]["bytes"]) is int and s[k]["bytes"]>0 for k in ("elf","archive","entry")) and pin(f[role+"/"+helper])==s["elf"] and pin(f[role+"/libtriplebit_core.a"])==s["archive"] and pin(f[role+"/"+helper+".o"])==s["entry"],"exact selected fixed group/role ELF object and archive")
        need(set(r["entries"])=={"performance_wa","performance_wb"} and all(f[role+"/"+n] for n in r["entries"]) and json.dumps(r["entries"][helper]["binary"],sort_keys=True)==json.dumps(s["elf"],sort_keys=True) and all(r["entries"][helper]["entry"][k]==s["entry"][k] and type(r["entries"][helper]["entry"][k]) is type(s["entry"][k]) for k in ("bytes","sha256")),"both fixed helper entries and selected role exact raw record")
    for name in ("performance_wa","performance_wb"):
        need(f["off/"+name+".o"]==f["on/"+name+".o"] and f["off/"+name+".o.d"]==f["on/"+name+".o.d"],"same exact helper objects/dependencies across roles")
    return {"static_only":True,"zip":pin(raw),"roles":p["roles"],"runtime_authority":None}

# Actual launch authority remains external and separate from source.
# The controller first checks actual exact first-created branch event and provider.
import os,pathlib,sys
import recovery_guard as g
import live_expiry as live
import trace_prework_guard as h
import kernel_exit_observer as kernel_oracle
import scope
from dsdm_source_custody import source_inventory_shape,bounded_regular
import dsdm_expiry as expiry
CODE=pathlib.Path(__file__).resolve(strict=True).parent
PINS_SHA="f34c770f096c0939707721d7f1defba46a311407fcacfac32f735ca679f39010"
KERNEL_PINS_SHA='e90f4de97eb0d2f3980b64b7a4fe709aa5c8c06fbe60d630f0f90b76658896ac'
PROVIDER_PINS_SHA="0f48c04df3af7dc059fa1e5d08d74ec235711e27507a51c67901761cf8552287"
GROUP_BRANCHES=scope.GROUP_BRANCHES
EXPIRY_ARTIFACTS=[
    {
        "id": 18375804211,
        "created_utc": "2027-01-01T02:37:07Z",
        "expires_utc": "2027-01-02T02:37:04Z"
    },
    {
        "id": 18401627039,
        "created_utc": "2027-01-01T12:31:44Z",
        "expires_utc": "2027-01-02T12:31:44Z"
    },
    {
        "id": 18400798705,
        "created_utc": "2027-01-01T12:36:47Z",
        "expires_utc": "2027-01-08T12:36:46Z"
    }
]
def read_source(n,cap,digest=None):
    raw=bounded_regular(CODE,n,cap,"100644")
    need(digest is None or sha(raw)==digest,"exact source pin "+n)
    return raw
def selected_role_pins(raw,group):
    need(type(group) is int and group in (0,1) and type(raw) is bytes and sha(raw)==PINS_SHA,"exact independently dual-audited W static map and fixed group")
    q=unique(raw)
    need(set(q)=={"kind","artifact","member_pins","source","summary_pin","groups","current_inherited_stock","renewed_current_benign_authority","current_exact_provider_projection","runtime_authority"} and set(q["groups"])=={"0","1"} and q["source"]["head"]=="6bf5ae01f4baa127f2c421f28275f05c69acf7ca" and q["source"]["tree"]=="e761d042ba32c7dfbc96732d5384ae36ba218025" and q["source"]["parent"]=="c488ccf8c06819e51d739878225f368909c0ad56","exact current matched static custody")
    return {**{k:v for k,v in q.items() if k!="groups"},"group":group,"roles":q["groups"][str(group)]}
def role_pins():
    ref=os.environ.get("GITHUB_REF")
    need(type(ref) is str and ref.startswith("refs/heads/") and ref[11:] in GROUP_BRANCHES,"one exact W first-ref role scope")
    group=GROUP_BRANCHES.index(ref[11:])
    return selected_role_pins(read_source("ROLE-PINS.json",g.MIB,PINS_SHA),group)
def provider_pins():
    return unique(read_source("PROVIDER-PINS.json",g.MIB,PROVIDER_PINS_SHA))
def verify_source_inventory(source_sha):
    need(type(source_sha) is str and len(source_sha)==64,"exact external source manifest hash")
    raw=read_source("SOURCE-INVENTORY.json",g.MIB,source_sha)
    m=unique(raw)
    need(set(m)=={"files","dirs"},"exact source inventory manifest")
    files=dict(m["files"]);files["SOURCE-INVENTORY.json"]={**pin(raw),"git_blob":hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest(),"mode":"100644"}
    return source_inventory_shape(CODE,files,m["dirs"])
def check_run(run,expected):
    fields={"id":expected["id"],"head_sha":expected["head"],"head_branch":expected["branch"],"run_attempt":1,"event":"push","status":"completed","conclusion":"success"}
    need(all(run.get(k)==v and type(run.get(k)) is type(v) for k,v in fields.items()) and type(run["repository"]["id"]) is type(run["head_repository"]["id"]) is int and run["repository"]["id"]==run["head_repository"]["id"]==1478038091,"exact actual successful provider first attempt")
def check_provider_packet(packet):
    q=provider_pins()
    need(type(packet) is dict and set(packet)==set(q),"all four exact metadata/provider groups")
    for key,wanted in q.items():
        v=packet[key];need(set(v)=={"run","jobs","artifacts","commit"},"exact raw provider packet")
        check_run(v["run"],wanted)
        c=v["commit"];need(c["sha"]==wanted["head"] and c["tree"]["sha"]==wanted["tree"] and [x["sha"] for x in c["parents"]]==[wanted["parent"]],"exact source lineage")
        jobs=v["jobs"]["jobs"];arts=v["artifacts"]["artifacts"]
        need(type(v["jobs"]["total_count"]) is type(v["artifacts"]["total_count"]) is int and v["jobs"]["total_count"]==len(jobs)==len(wanted["jobs"]) and len({x["id"] for x in jobs})==len(jobs) and v["artifacts"]["total_count"]==len(arts)==len(wanted["artifacts"]) and len({x["id"] for x in arts})==len(arts),"closed provider jobs and artifacts")
        for got,pinjob in zip(sorted(jobs,key=lambda x:x["id"]),sorted(wanted["jobs"],key=lambda x:x["id"])):
            need(type(got["id"]) is type(got["run_id"]) is int and got["id"]==pinjob["id"] and got["name"]==pinjob["name"] and got["conclusion"]==pinjob["conclusion"] and got["status"]=="completed" and got["run_id"]==wanted["id"] and type(got["run_attempt"]) is int and got["run_attempt"]==1 and got["head_sha"]==wanted["head"],"exact current job identity")
            steps=got.get("steps",[]);need([{"name":x["name"],"conclusion":x["conclusion"]} for x in steps]==pinjob["steps"] and all(x["status"]=="completed" for x in steps),"exact provider named step results")
        need(all(x["expired"] is False for x in arts) and json.dumps([{k:x[k] for k in ("id","name","size_in_bytes","digest","expired","created_at","expires_at","workflow_run")} for x in arts],sort_keys=True)==json.dumps(wanted["artifacts"],sort_keys=True),"exact live provider artifact metadata")
    return True
def verify_current_job(origin,ci,source):
    need(type(origin) is dict and set(origin)=={"run","jobs"},"exact current host provider metadata envelope")
    r=origin["run"];j=origin["jobs"]
    need(set(r)=={"id","head_sha","head_branch","run_attempt","event","status","conclusion","repository_id","head_repository_id"} and type(r["id"]) is int and r["id"]==ci["run_id"] and r["head_sha"]==ci["head"] and r["head_branch"]==source["branch"] and type(r["run_attempt"]) is int and r["run_attempt"]==1 and r["event"]=="push" and r["status"]=="in_progress" and r["conclusion"] is None and type(r["repository_id"]) is type(r["head_repository_id"]) is int and r["repository_id"]==r["head_repository_id"]==1478038091,"exact actual current running first-created workflow")
    need(type(j) is dict and set(j)=={"total_count","jobs"} and type(j["total_count"]) is int and j["total_count"]==1 and type(j["jobs"]) is list and len(j["jobs"])==1,"sole one-group actual running job")
    x=j["jobs"][0]
    need(set(x)=={"id","run_id","run_attempt","head_sha","name","status","conclusion","runner_id"} and all(type(x[k]) is int and x[k]>0 for k in ("id","run_id","run_attempt","runner_id")) and x["id"]==ci["job_id"] and x["run_id"]==ci["run_id"] and x["run_attempt"]==1 and x["head_sha"]==ci["head"] and x["name"]=="b1-w-protected-group" and x["status"]=="in_progress" and x["conclusion"] is None and x["runner_id"]==ci["runner_id"],"exact positive current job/runner coordinates")
    return True
def current_ci_shape(c,source):
    need(type(c) is dict and type(source) is dict,"trusted host context shape")
    group=c["group"];need(type(group) is int and 0<=group<2 and source["branch"]==GROUP_BRANCHES[group],"one exact branch scope")
    import dsdm_actual_binding as binding
    return binding.ci_shape(c,source,group)
def verify_runtime_context(workspace=pathlib.Path("/bench")):
    # Exact host context, current source inventory, and all provider proofs.
    # Called only after the external root's exact first-ref approval.
    need(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and os.environ.get("GITHUB_JOB")=="b1-w-protected-group","actual dedicated first-attempt CI")
    source_sha=os.environ["DSDM_SOURCE_SHA"];verify_source_inventory(source_sha)
    import dsdm_group_controller as controller
    ci=unique(controller.read_sealed(workspace/"current-ci.json",g.MIB));source=unique(controller.read_sealed(workspace/"group-source.json",g.MIB))
    event=unique(controller.read_sealed(workspace/"first-created-event.json",g.MIB))
    origin=unique(controller.read_sealed(workspace/"current-ci-origin.json",g.MIB))
    packet=unique(controller.read_sealed(workspace/"prior-provider.json",g.MIB))
    current_ci_shape(ci,source);need(role_pins()["group"]==ci["group"] and ci["event"]==event and source["source_set_sha256"]==source_sha,"exact external source event/pin")
    need(verify_current_job(origin,ci,source),"actual exact current host job evidence")
    need(ci["run_id"]==int(os.environ["GITHUB_RUN_ID"]) and ci["head"]==os.environ["GITHUB_SHA"] and ci["ref"]==os.environ["GITHUB_REF"],"actual same-job host and container context")
    need(check_provider_packet(packet),"exact four live prior provider receipts")
    expiry.model("finish",__import__("time").time_ns(),EXPIRY_ARTIFACTS)
    return ci,source
def require_frozen_authority():
    # Root authorizes one exact first-created branch separately. All actual
    # source/provider/benign/current job gates below must still pass.
    need(CODE==pathlib.Path("/bench-code") and os.statvfs(CODE).f_flag&os.ST_RDONLY,"exact reviewed read-only isolated runtime source")
    ci,source=verify_runtime_context(pathlib.Path("/bench"))
    import benign_probe as normal
    need(normal.ci_context()=={"run_id":str(ci["run_id"]),"run_attempt":"1","head_sha":ci["head"],"job":"b1-w-protected-group"},"exact current unprivileged no-network no-capability container")
    return True
def frozen_role_pins():
    require_frozen_authority()
    return role_pins()["roles"]
def validate_pair_directory(directory):
    need(directory.resolve(strict=True)==directory and set(x.name for x in directory.iterdir())=={"artifact.zip","off-binary","on-binary"},"exact closed private matched pair")
    p=role_pins();raw=g.read_regular(directory/"artifact.zip",32*g.MIB,p["artifact"]["sha256"])
    need(stat.S_IMODE((directory/"artifact.zip").stat().st_mode)==0o400 and validate_pair_zip(raw,p)["static_only"] is True,"exact retained matched ZIP")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for mode in scope.ROLES:
            path=directory/(mode+"-binary");pin0=p["roles"][mode]["elf"];b=g.read_regular(path,4*g.MIB,pin0["sha256"])
            need(len(b)==pin0["bytes"] and b==z.read(mode+"/"+("performance_wa","performance_wb")[p["group"]]) and stat.S_IMODE(path.stat().st_mode)==0o500,"exact retained private role ELF")
    return True
def materialize(raw,directory):
    temp=pathlib.Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
    need(directory==temp/"dsdm-bounded"/"dsdm-artifacts" and directory.parent.resolve(strict=True)==directory.parent,"only exact host static materialization destination")
    verify_runtime_context(directory.parent)
    p=role_pins();need(validate_pair_zip(raw,p)["static_only"] is True,"exact reviewed raw compiler-only pair")
    need(not directory.exists() and not directory.is_symlink(),"fresh private role directory")
    directory.mkdir(mode=0o700)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for name,data,mode in [("artifact.zip",raw,0o400),*( (role+"-binary",z.read(role+"/"+("performance_wa","performance_wb")[p["group"]]),0o500) for role in scope.ROLES)]:
            dest=directory/name;fd=os.open(dest,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600)
            try:
                with os.fdopen(fd,"wb",closefd=False) as h0:h0.write(data);h0.flush()
                os.fchmod(fd,mode)
            finally:os.close(fd)
    need(validate_pair_directory(directory),"exact private role materialization")
    return True
def kernel_pins():
    return g.unique_json(g.read_regular(CODE/'kernel-qualification-pins.json',g.MIB,KERNEL_PINS_SHA))
def verify_kernel_qualification(path):
    q=kernel_pins();raw=g.read_regular(pathlib.Path(path),g.MIB,q["zip_sha256"])
    return verify_kernel_qualification_raw(raw)
def verify_kernel_qualification_raw(raw):
    q=kernel_pins()
    need(type(raw) is bytes and len(raw)==q["zip_size"]==13150 and sha(raw)==q["zip_sha256"] and q["actual_benign_only"] is True and q["product_native_executed"] is q["performance_claim"] is False,"exact prior compatible harmless raw archive")
    import prework_probe as probe
    import observe_prework_probe as observer
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        xs=z.infolist();need(len(xs)==20 and len(set(z.namelist()))==20 and set(z.namelist())==set(q["members"]) and sum(i.file_size for i in xs)==q["raw_bytes"]==22594,"exact complete prior compatible harmless member inventory")
        for i in xs:
            p=q["members"][i.filename]
            need(not i.is_dir() and stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG) and not i.flag_bits&1 and type(p["bytes"]) is int and i.file_size==p["bytes"] and sha(z.read(i))==p["sha256"],"exact prior raw member")
        w="prework-benign-bounded/";meta="prework-benign-provider/";proof=w+"prework-probe-proof/";n=w+"prework-probe-run1/"
        obraw=z.read(w+"prework-probe-observed.json");need(obraw==z.read(w+"prework-observer-normal-return.json"),"exact prior independent normal observation")
        ob=g.unique_json(obraw);a=z.read(proof+"approval.json");asha=g.sha(a);launcher=q["source_pins"]["launcher"];obs=q["source_pins"]["observer"]
        approval=probe.approval_schema(a,asha,launcher)
        need(approval["ci"]==ob["ci"]==q["ci"] and q["ci"]["job"]=="b1-w-fsize-harmless" and q["ci"]["head_sha"]==q["head_sha"] and q["ci"]["run_id"]==str(q["run"]),"exact prior one compatible harmless attempt")
        need(q["source_pins"]["base"]==probe.BASE_SHA and q["source_pins"]["trace"]==probe.PREWORK_SHA and g.shape(launcher) and g.shape(obs),"same exact prior compatible prework driver family")
        attempt=z.read(proof+"attempt-once.json")
        need(attempt==g.canon({"kind":"benign-prework-attempt-once-v1","approval_sha256":asha,"prework_guard_sha256":probe.PREWORK_SHA,"launcher_sha256":launcher})+b"\n","same exact attempt marker")
        t=z.read(n+"terminal.json");d=g.unique_json(t);marker=z.read(n+"completion.json");stdout=z.read(n+"native.stdout");stderr=z.read(n+"native.stderr");status=z.read(n+"gate-status.partial")
        need(kernel_oracle.verify(d,stdout,stderr,status) is True,"actual prior compatible FSIZE/zero-argv plus original kernel stop")
        v=probe.validate_completion({**d,"final_event":"PASS"},t,marker,stdout,stderr,status,approval,ob["elapsed_s"])
        v.update({"approval_sha256":asha,"prework_guard_sha256":probe.PREWORK_SHA,"launcher_sha256":launcher,"attempt_sha256":g.sha(attempt),"ci":q["ci"]})
        vr=z.read(n+"probe-verification.json")
        need(vr==g.canon(v)+b"\n" and obraw==g.canon(observer.observation(v,vr,launcher,obs,q["ci"],ob["elapsed_s"]))+b"\n","exact prior observed normal return proof")
        stages=(("host-before-fetch","batch"),("host-before-zip","batch"),("host-after-provider","batch"),("host-before-container","batch"),("container-preapproval","arm"),("container-preprobe","arm"),("container-postprobe","finish"),("host-final","finish"))
        records={};last=0
        for name,stage in stages:
            path=(w if name.startswith("container-") else meta)+name+".json";b=z.read(path);rec=g.unique_json(b)
            need(rec==live.evaluate(stage,rec["observed_utc_epoch_ns"]) and b==(json.dumps(rec,sort_keys=True)+"\n").encode() and rec["observed_utc_epoch_ns"]>=last,"exact prior chronological UTC record")
            last=rec["observed_utc_epoch_ns"];records[name]=rec
        provider=z.read(meta+"verification.json")
        prior=g.unique_json(provider)
        need(prior["artifact_id"]==18401627039 and prior["run_id"]==53138815459 and prior["job_id"]==164551670154 and prior["head_sha"]=="4b635f6b9eda783d30adff2661b6cd53bfc962dd" and prior["zip_sha256"]=="ef9492cd2b34d4a5922f0b90d5b33a03ad65cfe5b0fc4f5082c6dd341d2d0a00" and prior["zip_size"]==3873 and prior["product_native_executed"] is prior["native_executed"] is False,"exact original bounded benign build only")
        chain={"actual_cutoff_pass":True,"kind":"renewed-benign-utc-chain-v1","observed_sha256":g.sha(obraw),"provider_sha256":g.sha(provider),"records":records}
        need(z.read(meta+"utc-chain.json")==(json.dumps(chain,sort_keys=True)+"\n").encode(),"exact prior full raw UTC chronology")
    return True
