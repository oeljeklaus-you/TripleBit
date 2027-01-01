"""HARD MDNP fixed-S2 matched static custody. No actual launch authority."""
import hashlib,io,json,stat,zipfile,re
CAP=32*1024*1024
def need(ok,why):
    if not ok:raise ValueError(why)
def sha(b):return hashlib.sha256(b).hexdigest()
def pin(b):return {"bytes":len(b),"sha256":sha(b)}
def canon(v):return json.dumps(v,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def unique(raw):
    need(type(raw) is bytes and 0<len(raw)<=2_000_000,"bounded strict JSON")
    def pairs(rows):
        d={}
        for k,v in rows:need(k not in d,"duplicate key");d[k]=v
        return d
    def bad(_):raise ValueError("nonfinite JSON")
    def finite(t):
        v=float(t);need(v==v and v not in (float("inf"),float("-inf")),"finite JSON");return v
    return json.loads(raw.decode("utf-8","strict"),object_pairs_hook=pairs,parse_constant=bad,parse_float=finite)
def validate_pair_zip(raw,p):
    a=p["artifact"]
    need(type(p["s2"]) is int and p["s2"]==0 and all(p[k] is None for k in ("current_inherited_stock","renewed_current_benign_authority","current_exact_provider_projection","runtime_authority","root_external")),"HARD source exact fixed S2 pair")
    need(type(raw) is bytes and len(raw)<=CAP and canon(pin(raw))==canon({k:a[k] for k in ("bytes","sha256")}),"exact actual MDNP static ZIP")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        xs=z.infolist();names=[x.filename for x in xs]
        need(type(a["members"]) is type(a["raw_bytes"]) is int and len(names)==len(set(names))==a["members"]==63 and set(names)==set(p["member_pins"]) and sum(x.file_size for x in xs)==a["raw_bytes"]<=CAP,"closed raw 63 member inventory/cap")
        need(all(not x.is_dir() and stat.S_IFMT(x.external_attr>>16) in (0,stat.S_IFREG) and not x.flag_bits&1 and 0<x.file_size<=16*1024*1024 and not x.filename.startswith("/") and ".." not in x.filename.split("/") and "\\" not in x.filename for x in xs),"bounded ordinary unencrypted raw members")
        f={x.filename:z.read(x.filename) for x in xs}
    need(all(canon(pin(b))==canon(p["member_pins"][n]) for n,b in f.items()),"actual CRC and raw typed member identity")
    need(f["SHA256SUMS"]=="".join(sha(b)+"  "+n+"\n" for n,b in sorted(f.items()) if n!="SHA256SUMS").encode(),"exact raw checksum closure")
    def doc(n):
        b=f[n];v=unique(b);need(b==canon(v)+b"\n","canonical typed exact static receipt");return v
    source,identity,summary=doc("source.json"),doc("identity.json"),doc("summary.json")
    need(canon(source)==canon(p["source"]) and source["macro"]=="TRIPLEBIT_PRIVATE_MEMORY_MDNP_IRI_LENGTH_FENCE" and source["head"]==p["parent"] and source["tree"]==p["parent_tree"] and type(source["provider"]["run_id"]) is int and type(p["run"]) is int and p["run"]>0 and source["provider"]["run_id"]==p["run"] and type(source["s2"]) is int and source["s2"]==p["s2"] and source["native_executed"] is source["timing_executed"] is source["data_acquired"] is False,"exact source-only same-host S2 provider")
    need(canon(identity)==canon(p["identity"]) and type(identity["s2"]) is int and identity["s2"]==p["s2"] and identity["same_helper"] is True and identity["native_executed"] is False and identity["changed_core"]==["src/storage/storage.cpp","src/storage/snapshot.cpp"] and len(identity["same_core"])==19,"exact independently reviewed static identity")
    need(canon(summary)==canon(p["summary"]) and canon(summary)==canon({"status":"PASS_MATCHED_COMPILER_ONLY","native_executed":False,"data_acquired":False,"timing_executed":False,"performance_claim":False,"cleanup_verified":True}) and canon(doc("cleanup.json"))==canon({"work_absent":True,"native_executed":False}),"exact compiler-only terminal")
    for i,role in enumerate(("off","on")):
        r=doc(role+"/role.json");q=p["roles"][role];e=r["entry"]
        need(type(r["mode"]) is type(q["mode"]) is int and r["mode"]==q["mode"]==i and type(r["s2"]) is type(q["s2"]) is int and r["s2"]==q["s2"]==p["s2"] and r["phase"]=="compiler-only" and len(r["recipes"])==25 and sum("-c" in a for a in r["recipes"])==22 and len(r["objects"])==21,"exact MDNP macro and fixed S2 core/helper")
        need(canon(r["clean_source"])==canon(r["source_before"])==canon(r["source_after"])==canon(q["source_before"]) and canon(r["archive"])==canon(q["archive"])==canon(pin(f[role+"/libtriplebit_core.a"])),"exact projected source and archived bytes")
        need(canon(r["binary"])==canon(q["elf"])==canon(pin(f[role+"/performance"])) and canon({k:e[k] for k in ("bytes","sha256")})==canon(q["entry"])==canon(pin(f[role+"/performance.o"])),"exact raw neutral helper and ELF role pins")
    need(f["off/performance.o"]==f["on/performance.o"] and f["off/performance.o.d"]==f["on/performance.o.d"] and f["off/performance"]!=f["on/performance"],"exact neutral helper object/deps and distinct ELFs")
    return {"static_only":True,"zip":pin(raw),"roles":p["roles"],"selected_helper":"performance","runtime_authority":None}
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
PINS_SHA="d0ddba569a011c3f49cadd97a74159b50926ba073944528e3b3418bcd69623be"
KERNEL_PINS_SHA="3cb90d87da7735cd468bd10f740d94f28aa5d1150caf835849044d47ac1e8f1d"
KERNEL_SUMMARY_SHA="73bdaa7853c3fb8cc6390ded1379c2f841ebe4dc4f8db6c9ea34a4dd162f6e0b"
GROUP_BRANCHES=tuple("validation/mdnp-iri-length-fence-clean-protected-g"+str(i)+"-20270101" for i in range(4))
STATIC_EXPIRY=(
    {"id":18405177415,"created_utc":"2027-01-01T14:00:45Z","expires_utc":"2027-01-02T14:00:43Z"},
)
BENIGN_EXPIRY=(
    {"id":18401627039,"created_utc":"2027-01-01T12:31:44Z","expires_utc":"2027-01-02T12:31:44Z"},
    {"id":18400778480,"created_utc":"2027-01-01T12:36:51Z","expires_utc":"2027-01-08T12:36:50Z"},
)
def selected_group(group=None):
    if group is not None:scope.wire_group(group);return group
    ref=os.environ.get("GITHUB_REF");matches=[i for i,b in enumerate(GROUP_BRANCHES) if ref=="refs/heads/"+b]
    need(len(matches)==1,"exact first-created group branch")
    return matches[0]
def expiry_artifacts(group=None):
    return [STATIC_EXPIRY[scope.s2_group(selected_group(group))],*BENIGN_EXPIRY]
def read_source(n,cap,digest=None):
    raw=bounded_regular(CODE,n,cap,"100644")
    need(digest is None or sha(raw)==digest,"exact source pin "+n)
    return raw
def role_pins(group=None):
    g0=selected_group(group)
    q=unique(read_source("ROLE-PINS.json",g.MIB,PINS_SHA))
    need(type(q) is dict and set(q)=={"kind","pairs"} and q["kind"]=="MDNP_STATIC_PAIR_HARD_CUSTODY" and set(q["pairs"])=={"0"},"exact single fixed S2-absent pair source pins")
    v=q["pairs"][str(scope.s2_group(g0))]
    need(type(v["s2"]) is int and v["s2"]==scope.s2_group(g0) and v["artifact"]["id"]==expiry_artifacts(g0)[0]["id"],"selected exact group static pair and S2")
    return v
def provider_pins():
    q=unique(read_source("PROVIDER-PINS.json",g.MIB,"aad0fe2168892c1e193f0e10367e90872f13aab9faf24f45da8b4c304f77e3ff"))
    need(type(q) is dict and set(q)=={"53148316033","53148316004","53138815459","53139346662"},"exact four current matched/stock and prior harmless provider groups")
    need(all(type(x) is dict for x in q.values()),"exact complete matched ordinary and prior provider projection")
    return q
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
STOCK_RUN=53148316004
STOCK_RUN_FIELDS=("id","run_attempt","head_sha","head_branch","path","event","status","conclusion","workflow_id","repository","created_at","updated_at","run_started_at","jobs_url","head_tree")
STOCK_JOB_FIELDS=("id","run_id","run_attempt","head_sha","head_branch","name","status","conclusion","created_at","started_at","completed_at","runner_id","runner_name","labels","steps")
STOCK_STEP_FIELDS=("number","name","status","conclusion","started_at","completed_at")
def stock_run_projection(raw):
    # Exact field order of the separately observed public provider projection.
    return {k:(raw["repository"]["full_name"] if k=="repository" else raw["head_commit"]["tree_id"] if k=="head_tree" else raw[k]) for k in STOCK_RUN_FIELDS}
def stock_jobs_projection(raw):
    def one(x):
        return {k:([ [s[a] for a in STOCK_STEP_FIELDS] for s in x["steps"]] if k=="steps" else x[k]) for k in STOCK_JOB_FIELDS}
    return {"total_count":raw["total_count"],"jobs":[one(x) for x in raw["jobs"]]}
def stock_compact(v):
    # Ordered UTF8 compact JSON with no LF reproduces the frozen observed JS JSON.stringify projection.
    return json.dumps(v,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode("utf-8")
def stock_ordered_run(v):
    need(type(v) is dict and set(v)==set(STOCK_RUN_FIELDS),"closed exact stock attempt run projection")
    return {k:v[k] for k in STOCK_RUN_FIELDS}
def stock_ordered_jobs(v):
    need(type(v) is dict and set(v)=={"total_count","jobs"} and type(v["total_count"]) is int and type(v["jobs"]) is list and v["total_count"]==len(v["jobs"])==6,"closed six exact ordinary attempt jobs")
    jobs=[]
    for j in v["jobs"]:
        need(type(j) is dict and set(j)==set(STOCK_JOB_FIELDS) and type(j["id"]) is int and type(j["run_id"]) is int and j["run_id"]==STOCK_RUN and type(j["run_attempt"]) is int and type(j["steps"]) is list and all(type(x) is list and len(x)==6 and type(x[0]) is int for x in j["steps"]),"closed exact numbered job/step projection")
        jobs.append({k:j[k] for k in STOCK_JOB_FIELDS})
    need(len({j["id"] for j in jobs})==len({j["name"] for j in jobs})==6,"unique exact ordinary jobs")
    return {"total_count":v["total_count"],"jobs":jobs}
def check_stock_attempt(v,wanted,attempt,head):
    need(type(v) is dict and set(v)=={"run","jobs"} and type(attempt) is int and attempt in (1,2),"closed one exact ordinary attempt")
    r=stock_ordered_run(v["run"]);j=stock_ordered_jobs(v["jobs"])
    need(canon(r)==canon(wanted["run"]["projection"]) and canon(pin(stock_compact(r)))==canon({k:wanted["run"][k] for k in ("bytes","sha256")}),"exact actually observed attempt-specific run projection")
    need(r["id"]==STOCK_RUN and type(r["id"]) is int and r["run_attempt"]==attempt and type(r["run_attempt"]) is int and r["head_sha"]==head and r["status"]=="completed" and r["conclusion"]==("failure" if attempt==1 else "success"),"original attempt failure and exact second attempt success")
    need(canon(pin(stock_compact(j)))==canon({k:wanted["jobs"][k] for k in ("bytes","sha256")}) and j["total_count"]==wanted["jobs"]["count"] and all(x["head_sha"]==head and x["run_attempt"]==attempt and x["status"]=="completed" for x in j["jobs"]),"exact actually observed attempt-specific jobs and SHA")
    need(canon([[x["id"],sha(stock_compact(x))] for x in j["jobs"]])==canon(wanted["jobs"]["job_hashes"]),"every exact ordered job projection hash")
    return {x["name"]:x for x in j["jobs"]}
def check_stock_two_attempts(v,wanted):
    # Only exact ordinary stock53148316004 has the separately approved Mac-only
    # second attempt. All other provider groups and current protected first-attempt
    # checks remain untouched, and latest metadata refuses any later retry.
    need(wanted["id"]==STOCK_RUN and type(wanted["id"]) is int and type(wanted["run_attempt"]) is int and wanted["run_attempt"]==2 and set(v["attempts"])==set(wanted["attempts"])=={"1","2"},"exact stock-only two attempt custody")
    fields={"id":STOCK_RUN,"head_sha":wanted["head"],"head_branch":wanted["branch"],"run_attempt":2,"event":"push","status":"completed","conclusion":"success","repository":{"id":1478038091},"head_repository":{"id":1478038091}}
    need(canon(v["run"])==canon(fields),"exact current latest stock run; no later retry")
    before=check_stock_attempt(v["attempts"]["1"],wanted["attempts"]["1"],1,wanted["head"])
    after=check_stock_attempt(v["attempts"]["2"],wanted["attempts"]["2"],2,wanted["head"])
    latest=stock_ordered_jobs(v["jobs"])
    need(canon(sorted(latest["jobs"],key=lambda x:x["id"]))==canon(sorted(after.values(),key=lambda x:x["id"])),"latest provider jobs exact attempt2 closure, no later retry")
    need(set(before)==set(after)=={"container","build (ubuntu-latest)","build (macos-latest)","sanitizer","release-artifacts","publish-release"},"exact six named ordinary jobs")
    oldmac=before["build (macos-latest)"];newmac=after["build (macos-latest)"]
    need(oldmac["id"]==164581538022 and oldmac["conclusion"]=="cancelled" and type(oldmac["runner_id"]) is int and oldmac["runner_id"]==0 and oldmac["steps"]==[] and newmac["id"]==164588828376 and newmac["conclusion"]=="success" and type(newmac["runner_id"]) is int and newmac["runner_id"]>0 and len(newmac["steps"])==72 and newmac["started_at"]>oldmac["completed_at"],"only fresh Mac execution after original unrun cancellation")
    carry=wanted["carry_forward"]
    need(type(carry) is list and len(carry)==3 and {x["name"] for x in carry}=={"container","build (ubuntu-latest)","sanitizer"},"exact three carried required jobs")
    for x in carry:
        a,b=before[x["name"]],after[x["name"]]
        need(a["id"]==x["old"] and b["id"]==x["new"] and a["conclusion"]==b["conclusion"]=="success" and a["runner_id"]==b["runner_id"]==x["runner_id"] and a["runner_name"]==b["runner_name"] and a["started_at"]==b["started_at"]==x["started_at"] and a["completed_at"]==b["completed_at"]==x["completed_at"] and len(a["steps"])==len(b["steps"])==x["step_count"] and canon(a["steps"])==canon(b["steps"]),"exact carried execution; no extra rerun")
    need(all(before[k]["conclusion"]==after[k]["conclusion"]=="skipped" and before[k]["steps"]==after[k]["steps"]==[] and before[k]["runner_id"] is None and after[k]["runner_id"] is None for k in ("release-artifacts","publish-release")),"no release or publication in either attempt")
    return True
def check_provider_packet(packet):
    q=provider_pins()
    need(type(packet) is dict and set(packet)==set(q),"exact metadata-only or consumed provider groups")
    for key,wanted in q.items():
        v=packet[key];is_stock=key=="53148316004"
        need(set(v)==({"run","jobs","artifacts","commit","attempts"} if is_stock else {"run","jobs","artifacts","commit"}),"exact raw provider packet")
        if is_stock:check_stock_two_attempts(v,wanted)
        else:check_run(v["run"],wanted)
        c=v["commit"];need(c["sha"]==wanted["head"] and c["tree"]["sha"]==wanted["tree"] and [x["sha"] for x in c["parents"]]==[wanted["parent"]],"exact source lineage")
        jobs=v["jobs"]["jobs"];arts=v["artifacts"]["artifacts"]
        need(type(v["jobs"]["total_count"]) is type(v["artifacts"]["total_count"]) is int and v["jobs"]["total_count"]==len(jobs)==len(wanted["jobs"]) and len({x["id"] for x in jobs})==len(jobs) and v["artifacts"]["total_count"]==len(arts)==len(wanted["artifacts"]) and len({x["id"] for x in arts})==len(arts),"closed provider jobs and artifacts")
        for got,pinjob in zip(sorted(jobs,key=lambda x:x["id"]),sorted(wanted["jobs"],key=lambda x:x["id"])):
            if is_stock:continue  # latest stock exact details already checked above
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
    need(set(x)=={"id","run_id","run_attempt","head_sha","name","status","conclusion","runner_id"} and all(type(x[k]) is int and x[k]>0 for k in ("id","run_id","run_attempt","runner_id")) and x["id"]==ci["job_id"] and x["run_id"]==ci["run_id"] and x["run_attempt"]==1 and x["head_sha"]==ci["head"] and x["name"]=="dsdm-protected-group" and x["status"]=="in_progress" and x["conclusion"] is None and x["runner_id"]==ci["runner_id"],"exact positive current job/runner coordinates")
    return True
def current_ci_shape(c,source):
    need(type(c) is dict and type(source) is dict,"trusted host context shape")
    group=c["group"];need(type(group) is int and 0<=group<4 and source["branch"]==GROUP_BRANCHES[group],"one exact branch scope")
    import dsdm_actual_binding as binding
    return binding.ci_shape(c,source,group)
def verify_runtime_context(workspace=pathlib.Path("/bench")):
    # Exact host context, current source inventory, and all provider proofs.
    # Called only after the external root's exact first-ref approval.
    need(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and os.environ.get("GITHUB_JOB")=="dsdm-protected-group","actual dedicated first-attempt CI")
    source_sha=os.environ["DSDM_SOURCE_SHA"];verify_source_inventory(source_sha)
    import dsdm_group_controller as controller
    ci=unique(controller.read_sealed(workspace/"current-ci.json",g.MIB));source=unique(controller.read_sealed(workspace/"group-source.json",g.MIB))
    event=unique(controller.read_sealed(workspace/"first-created-event.json",g.MIB))
    origin=unique(controller.read_sealed(workspace/"current-ci-origin.json",g.MIB))
    packet=unique(controller.read_sealed(workspace/"prior-provider.json",g.MIB))
    current_ci_shape(ci,source);need(ci["event"]==event and source["source_set_sha256"]==source_sha,"exact external source event/pin")
    need(verify_current_job(origin,ci,source),"actual exact current host job evidence")
    need(ci["run_id"]==int(os.environ["GITHUB_RUN_ID"]) and ci["head"]==os.environ["GITHUB_SHA"] and ci["ref"]==os.environ["GITHUB_REF"],"actual same-job host and container context")
    need(check_provider_packet(packet),"exact live prior provider receipts")
    expiry.model("finish",__import__("time").time_ns(),expiry_artifacts())
    return ci,source
def require_frozen_authority():
    # Exact external first-ref approval required separately before a source ref.
    need(CODE==pathlib.Path("/bench-code") and os.statvfs(CODE).f_flag&os.ST_RDONLY,"exact reviewed read-only isolated runtime source")
    ci,source=verify_runtime_context(pathlib.Path("/bench"))
    import benign_probe as normal
    need(normal.ci_context()=={"run_id":str(ci["run_id"]),"run_attempt":"1","head_sha":ci["head"],"job":"dsdm-protected-group"},"exact current unprivileged no-network no-capability container")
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
            need(len(b)==pin0["bytes"] and b==z.read(mode+"/performance") and stat.S_IMODE(path.stat().st_mode)==0o500,"exact retained private role ELF")
    return True
def materialize(raw,directory):
    temp=pathlib.Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
    need(directory==temp/"dsdm-bounded"/"dsdm-artifacts" and directory.parent.resolve(strict=True)==directory.parent,"only exact host static materialization destination")
    verify_runtime_context(directory.parent)
    p=role_pins();need(validate_pair_zip(raw,p)["static_only"] is True,"exact reviewed raw compiler-only pair")
    need(not directory.exists() and not directory.is_symlink(),"fresh private role directory")
    directory.mkdir(mode=0o700)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for name,data,mode in [("artifact.zip",raw,0o400),*( (role+"-binary",z.read(role+"/performance"),0o500) for role in scope.ROLES)]:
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
    q=kernel_pins();summary=g.unique_json(g.read_regular(CODE/'kernel-proof-summary.json',g.MIB,KERNEL_SUMMARY_SHA))
    g.need(type(raw) is bytes and g.sha(raw)==q["zip_sha256"],"exact prior raw kernel ZIP bytes")
    g.need(len(raw)==q['zip_size'] and q['ptrace_revision']==kernel_oracle.REVISION and q['kernel_exit_stop_observed'] is True and q['compact_proof_sha256']==KERNEL_SUMMARY_SHA and q['kind']=='independent-renewed-kernel-exit-benign-qualification-v1' and q['independent_raw_proof_sha256']==summary['independent_raw_proof_sha256'],'exact prior actual direct kernel-stop qualification pin')
    g.need(summary['artifact_id']==q['artifact'] and summary['zip_sha256']==q['zip_sha256'] and summary['zip_bytes']==q['zip_size'] and summary['kernel_exit_stop_observed'] is True and summary['normal_return_log_matches'] is True and summary['actual_benign_only'] is True and summary['product_native_executed'] is False and summary['performance_claim'] is False,'independent prior actual raw audit')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        expected=q['members'];g.need(len(z.infolist())==len(expected)==20 and set(z.namelist())==set(expected)==set(summary['members']),'exact bounded prior qualification archive')
        for i in z.infolist():
            m=expected[i.filename];sm=summary['members'][i.filename]
            g.need(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1 and i.file_size==m['size']==sm['bytes'] and g.sha(z.read(i))==m['sha256']==sm['sha256'],'independent exact prior raw qualification member')
        pref='prework-benign-bounded/'
        ob=z.read(pref+'prework-probe-observed.json');g.need(ob==z.read(pref+'prework-observer-normal-return.json'),'actual prior independent normal return bytes')
        v=g.unique_json(ob);ci={'head_sha':q['head_sha'],'job':'kernel-exit-stop-benign','run_attempt':'1','run_id':str(q['run'])}
        g.need(v['kind']=='benign-prework-kernel-exit-observed-v1' and v['returncode']==0 and v['ci']==summary['ci']==ci and v['ptrace_revision']==kernel_oracle.REVISION and v['kernel_exit_stop_observed'] is True and v['ptrace_evidence_sha256']==summary['ptrace_evidence_sha256'],'actual direct prior harmless kernel stop')
        g.need(v['base_guard_sha256']=='1d750c5428655ecdbb38b92d3bfaf441d81297abaa8305c0622cd046c29b5ef0' and v['prework_guard_sha256']=='d2cb783bf51910747e6cce79c39da5be6ac497f8846fea63165c61119951adcb' and v['launcher_sha256']=='aebaf396947a9ed7eb76103daf240a4336c6f88de66295c35366be80de968727' and v['observer_sha256']=='5e49df8fde9e95603da5ed11a0eef50e363b58cb6220f4045b897e14a48c033f','exact prior kernel guard/launcher/observer')
        n=pref+'prework-probe-run1/';t=z.read(n+'terminal.json');d=g.unique_json(t);marker=z.read(n+'completion.json');stdout=z.read(n+'native.stdout');stderr=z.read(n+'native.stderr');status=z.read(n+'gate-status.partial')
        vr=z.read(n+'probe-verification.json');vrx=g.unique_json(vr)
        g.need(g.sha(t)==v['terminal_sha256'] and g.sha(marker)==v['completion_candidate_sha256'] and g.sha(vr)==v['verification_sha256']==v['stdout_sha256'] and v['stderr_sha256']==g.sha(b'') and v['approval_sha256']==g.sha(z.read(pref+'prework-probe-proof/approval.json')) and v['attempt_sha256']==g.sha(z.read(pref+'prework-probe-proof/attempt-once.json')),'exact prior raw proof pins')
        g.need(vrx['final_event']=='PREWORK_PROBE_PASS' and vrx['product_native_executed'] is False and vrx['product_ci_pass'] is False and vrx['performance_claim'] is False and vrx['kernel_exit_stop_observed'] is True,'prior harmless result, not product timing')
        g.need(stdout==h.PREWORK_READY+b'B1_PREWORK_BENIGN_PASS_V1\n' and stderr==status==b'' and d['fd_exit_race'] is None and d['exit_race'] is None and g.sha(g.canon([d[k] for k in ('ptrace_attach','ptrace_exit_stop','ptrace_continue','ptrace_actions')]))==v['ptrace_evidence_sha256'],'exact prior direct kernel proof, old race paths null')
        g.need(h.validate_completion({**d,'final_event':'PASS'},t,marker,stdout,stderr,status,v['elapsed_s'])==d and kernel_oracle.verify(d,stdout,stderr,status) is True,'independently verify actual prior harmless direct stop/receipt/CONT/reap')
        # Independently replay exact eight historical renewed authority UTC
        # records from the original raw ZIP (no rehydrated JS clock numbers).
        chronological=(('host-before-fetch','batch'),('host-before-zip','batch'),('host-after-provider','batch'),('host-before-container','batch'),('container-preapproval','arm'),('container-preprobe','arm'),('container-postprobe','finish'),('host-final','finish'))
        records={}
        for name,stage in chronological:
            path=('prework-benign-bounded/' if name.startswith('container-') else 'prework-benign-provider/')+name+'.json'
            b=z.read(path);rec=g.unique_json(b)
            g.need(rec==live.evaluate(stage,rec['observed_utc_epoch_ns']) and b==(json.dumps(rec,sort_keys=True)+'\n').encode(),'exact renewed historical UTC record')
            records[name]=rec
        times=[records[name]['observed_utc_epoch_ns'] for name,stage in chronological]
        g.need(times==sorted(times),'exact renewed historical chronology')
        chain=z.read('prework-benign-provider/utc-chain.json');provider=z.read('prework-benign-provider/verification.json')
        expected_chain={'actual_cutoff_pass':True,'kind':'renewed-benign-utc-chain-v1','observed_sha256':g.sha(ob),'provider_sha256':g.sha(provider),'records':records}
        g.need(g.sha(chain)==summary['utc_chain_sha256'] and g.sha(ob)==summary['observed_sha256'] and g.sha(provider)==summary['provider_sha256'] and g.unique_json(chain)==expected_chain and chain==(json.dumps(expected_chain,sort_keys=True)+'\n').encode(),'exact historical renewed proof bound to full actual UTC chain')
        prior=g.unique_json(provider)
        g.need(prior['artifact_id']==18401627039 and prior['run_id']==53138815459 and prior['job_id']==164551670154 and prior['head_sha']=='4b635f6b9eda783d30adff2661b6cd53bfc962dd' and prior['zip_sha256']=='ef9492cd2b34d4a5922f0b90d5b33a03ad65cfe5b0fc4f5082c6dd341d2d0a00' and prior['zip_size']==3873 and prior['product_native_executed'] is False and prior['native_executed'] is False,'actual renewed original compiler-only provider')
    return True
