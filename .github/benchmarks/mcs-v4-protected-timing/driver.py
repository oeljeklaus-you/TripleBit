"""MCS same-qualified-binary four-group timing controller; exact inherited physical guard."""
import hashlib,io,json,math,os,re,resource,shutil,stat,struct,subprocess,sys,time,zipfile
from datetime import datetime,timezone
from pathlib import Path
if not __debug__:raise RuntimeError("optimized Python disables required checks")
PARENT="55c0411d58214826a0c54af2f9ad6efe494de195"
PARENT_TREE="0e7fd8ebc3cccf819c549127444b7f3a221c5f41"
MAIN="c488ccf8c06819e51d739878225f368909c0ad56"
FOLDER=".github/benchmarks/mcs-v4-protected-timing"
OLD=".github/benchmarks/mcs-clean-synthetic"
WORKFLOW=".github/workflows/mcs-v4-protected-timing.yml"
BRANCH="validation/mcs-v4-protected-timing-20270102"
PINS_SHA="b878a7770505fcfd5fa56be1151acef63cc994f876cd0c1037a6ecf79ff77fb9"
NUMERIC_SHA="9d90e22dcd65b0a931173215a88078e30ecbd3ff697a03ae840f61a3f29a9140"
ORDER=("0-off","1-on","2-on","3-off")
MODES=(0,1,1,0)
CAP=65536;STATIC_CAP=32*1024*1024;MEMBER=16*1024*1024
BATCH=720_000_000_000
QUALIFY_WORK=Path("/home/runner/work/_temp/mcs-clean-synthetic-work")
def need(ok,why):
    if not ok:raise ValueError(why)
def sha(b):return hashlib.sha256(b).hexdigest()
def info(b):return {"bytes":len(b),"sha256":sha(b)}
def canon(v):return json.dumps(v,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def strict(b):
    need(type(b) is bytes and 0<len(b)<=2_000_000,"bounded JSON")
    def pairs(rows):
        d={}
        for k,v in rows:need(k not in d,"duplicate JSON key");d[k]=v
        return d
    def bad(_):raise ValueError("nonfinite")
    def finite(s):
        v=float(s);need(math.isfinite(v),"nonfinite");return v
    return json.loads(b.decode("utf-8","strict"),object_pairs_hook=pairs,parse_constant=bad,parse_float=finite)
def pick(x,keys):return {k:x[k] for k in keys}
def run_projection(r):
    return {**pick(r,("id","run_attempt","head_sha","head_branch","path","event","status","conclusion","workflow_id")),
      "repository_id":r["repository"]["id"],"head_repository_id":r["head_repository"]["id"],"head_tree":r["head_commit"]["tree_id"]}
def jobs_projection(j):
    return {"total_count":j["total_count"],"jobs":sorted([{**pick(x,("id","run_id","run_attempt","head_sha","head_branch","name","status","conclusion","runner_id")),
      "steps":[pick(s,("number","name","status","conclusion")) for s in x["steps"]]} for x in j["jobs"]],key=lambda x:x["id"])}
def artifacts_projection(a):
    return {"total_count":a["total_count"],"artifacts":[pick(x,("id","name","size_in_bytes","expired","digest","created_at","expires_at","workflow_run")) for x in a["artifacts"]]}
def prior_packet(raw,p):
    v={}
    for k in ("qualification","ordinary"):
        x=raw[k]
        v[k]={"run":run_projection(x["run"]),"jobs":jobs_projection(x["jobs"]),"artifacts":artifacts_projection(x["artifacts"])}
    c=raw["commit"];v["commit"]={"sha":c["sha"],"tree":c["tree"]["sha"],"parents":[x["sha"] for x in c["parents"]]}
    check_prior(v,p)
    return v
def check_prior(v,p):
    need(canon(v)==canon(p["prior_provider"]),"exact fresh successful prior qualifier and ordinary provider projections")
    need(v["commit"]=={"sha":PARENT,"tree":PARENT_TREE,"parents":[MAIN]},"exact prior qualified sole parent")
    for k,name in (("qualification","qualify"),("ordinary",None)):
        r=v[k]["run"];j=v[k]["jobs"]
        need(type(r["id"]) is type(r["run_attempt"]) is int and r["run_attempt"]==1 and r["head_sha"]==PARENT and r["head_tree"]==PARENT_TREE and r["repository_id"]==r["head_repository_id"]==1478038091 and r["event"]=="push" and r["status"]=="completed" and r["conclusion"]=="success","exact prior actual first-attempt success")
        need(type(j["total_count"]) is int and j["total_count"]==len(j["jobs"]) and all(x["run_attempt"]==1 and x["head_sha"]==PARENT and x["status"]=="completed" for x in j["jobs"]),"exact prior job closure")
        by={x["name"]:x["conclusion"] for x in j["jobs"]}
        want={"qualify":"success"} if name else {**{n:"success" for n in ("build (ubuntu-latest)","build (macos-latest)","container","sanitizer")},"release-artifacts":"skipped","publish-release":"skipped"}
        need(by==want,"exact prior qualified job or all four ordinary successes and no release")
    need(v["ordinary"]["artifacts"]=={"total_count":0,"artifacts":[]} and v["qualification"]["artifacts"]["total_count"]==1,"exact prior artifact count")
    a=v["qualification"]["artifacts"]["artifacts"][0]
    need(a["expired"] is False and a["id"]==18453420468 and {"bytes":a["size_in_bytes"],"sha256":a["digest"].removeprefix("sha256:")}==p["qualification"]["zip"],"exact unexpired provider artifact")
    return True
def utc_epoch(s):
    need(type(s) is str and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z",s),"canonical UTC")
    return int(datetime.fromisoformat(s[:-1]+"+00:00").timestamp())
def expiry_receipt(p,stage,moment):
    need(stage in ("before","finish") and type(moment) is int and moment>0,"exact UTC receipt")
    a=p["prior_provider"]["qualification"]["artifacts"]["artifacts"][0]
    created,expires=utc_epoch(a["created_at"])*1_000_000_000,utc_epoch(a["expires_at"])*1_000_000_000
    required=900_000_000_000 if stage=="before" else 0
    need(created<=moment<expires and expires-moment>=required,"prior artifact live with required group headroom")
    return {"stage":stage,"artifact":a["id"],"moment_ns":moment,"expires_ns":expires,"remaining_ns":expires-moment,"required_ns":required}
GROUP_PREFIX="mcs-v4-timing-group-"
GROUP_ENV="MCS_GROUP"
META_NAME="mcs-v4-protected-timing-provider"
EXPECTED_WORKFLOW_ID=None # New exact path has no assigned provider ID before first ref; live positive matching ID is mandatory.
EXPECTED_WORKFLOW_NAME="MCS exact same-qualified-binary protected timing"
def exact_workflow_projection(w,run):
    x=pick(w,("id","name","path","state"))
    need(type(x["id"]) is int and x["id"]>0 and x["id"]==run["workflow_id"] and (EXPECTED_WORKFLOW_ID is None or x["id"]==EXPECTED_WORKFLOW_ID) and x["name"]==EXPECTED_WORKFLOW_NAME and x["path"]==WORKFLOW and x["state"]=="active","exact live provider workflow identity")
    return x
PENDING_CURRENT={"queued","requested","waiting"}
CURRENT_AGE_NS=30_000_000_000
AUTH_JOB_FIELDS=("id","run_id","run_attempt","head_sha","name","status","conclusion","runner_id","runner_name","head_branch","workflow_name","created_at","started_at","completed_at","labels")
def exact_matrix_job(j,group,head,run_id):
    need(type(j["total_count"]) is int and j["total_count"]==len(j["jobs"])==4,"exact four attempt jobs")
    jobs=[pick(z,AUTH_JOB_FIELDS) for z in j["jobs"]]
    need(set(z["name"] for z in jobs)=={GROUP_PREFIX+str(i) for i in range(4)} and len({z["id"] for z in jobs})==4,"exact distinct matrix jobs in attempt")
    o=next(z for z in jobs if z["name"]==GROUP_PREFIX+str(group))
    need(type(o["id"]) is int and o["id"]>0 and type(o["run_id"]) is int and o["run_id"]==run_id and type(o["run_attempt"]) is int and o["run_attempt"]==1 and o["head_sha"]==head and o["head_branch"]==BRANCH and o["workflow_name"]==EXPECTED_WORKFLOW_NAME,"exact attempt-specific own job stable identity")
    return o
def check_job_authority(a,cur):
    need(type(a) is dict and set(a)=={"current_list","attempt_one_list","local_runner_name","run_created_at","run_started_at","observed_utc_ns"},"closed independently queried active job authority")
    x,y=a["current_list"],a["attempt_one_list"]
    need(type(x) is dict and set(x)==set(AUTH_JOB_FIELDS) and x==y and all(x[k]==cur["job"][k] for k in cur["job"]),"exact independently queried matching own job")
    need(x["status"]=="in_progress" and x["conclusion"] is None and x["completed_at"] is None and type(x["id"]) is type(x["runner_id"]) is type(x["run_id"]) is type(x["run_attempt"]) is int and x["id"]>0 and x["runner_id"]>0 and x["run_attempt"]==1 and x["head_branch"]==BRANCH and x["workflow_name"]==EXPECTED_WORKFLOW_NAME and x["labels"]==["ubuntu-24.04"],"exact current hosted active job")
    need(type(a["local_runner_name"]) is str and 0<len(a["local_runner_name"])<=200 and a["local_runner_name"]==x["runner_name"],"exact local runner and provider name")
    created,run_start,job_created,job_start=(utc_epoch(z)*1_000_000_000 for z in (a["run_created_at"],a["run_started_at"],x["created_at"],x["started_at"]))
    observed=a["observed_utc_ns"]
    need(type(observed) is int and created<=run_start<=job_start<=observed and created<=job_created<=job_start and observed-job_start<=2_700_000_000_000,"exact current job dates inside original 45 minute job envelope")
    return True
def active_job_authority(r,j,attempt_jobs,group,head,run_id,observed,local_runner):
    x=exact_matrix_job(j,group,head,run_id);y=exact_matrix_job(attempt_jobs,group,head,run_id)
    allowed=PENDING_CURRENT|{"in_progress"}
    need(x["status"] in allowed and y["status"] in allowed and x["conclusion"] is None and y["conclusion"] is None and x["completed_at"] is None and y["completed_at"] is None,"no terminal or unexpected own-job authority state")
    need(x["id"]==y["id"],"exact independently queried own job ID")
    if x["status"]!="in_progress" or y["status"]!="in_progress":return None
    a={"current_list":x,"attempt_one_list":y,"local_runner_name":local_runner,"run_created_at":r["created_at"],"run_started_at":r["run_started_at"],"observed_utc_ns":observed}
    return a

def current_preflight_projection(r,j,attempt_jobs,group,head,tree,run_id,observed,local_runner):
    x=run_projection(r)
    want={"id":run_id,"run_attempt":1,"head_sha":head,"head_tree":tree,"head_branch":BRANCH,"path":WORKFLOW,"repository_id":1478038091,"head_repository_id":1478038091,"event":"push"}
    bad=[k for k,v in want.items() if type(x[k]) is not type(v) or x[k]!=v]
    # Only selected public identity/state fields are logged; never serialize the raw response or credentials.
    print("CURRENT_RUN_PROJECTION "+canon({**{k:x[k] for k in want},"status":x["status"],"conclusion":x["conclusion"],"workflow_id":x["workflow_id"],"mismatch":bad}).decode("ascii"),flush=True)
    need(not bad,"current stable identity mismatch: "+",".join(bad))
    need(type(x["workflow_id"]) is int and x["workflow_id"]>0 and (EXPECTED_WORKFLOW_ID is None or x["workflow_id"]==EXPECTED_WORKFLOW_ID),"exact current workflow ID")
    need(type(j["total_count"]) is int and j["total_count"]==len(j["jobs"])==4,"exact four provider matrix jobs")
    jobs=[pick(z,("id","run_id","run_attempt","head_sha","name","status","conclusion","runner_id")) for z in j["jobs"]]
    need(set(z["name"] for z in jobs)=={GROUP_PREFIX+str(i) for i in range(4)} and len({z["id"] for z in jobs})==4,"exact four distinct named matrix jobs")
    own=[z for z in jobs if z["name"]==GROUP_PREFIX+str(group)]
    need(len(own)==1,"exact own matrix job")
    o=own[0]
    print("CURRENT_JOB_PROJECTION "+canon(o).decode("ascii"),flush=True)
    need(type(o["run_id"]) is int and o["run_id"]==run_id and type(o["run_attempt"]) is int and o["run_attempt"]==1 and o["head_sha"]==head and type(o["id"]) is int and o["id"]>0,"exact own stable matrix identity")
    allowed=PENDING_CURRENT|{"in_progress"}
    need(x["status"] in allowed and o["status"] in allowed and x["conclusion"] is None and o["conclusion"] is None,"current provider terminal or unexpected state")
    if o["status"]=="in_progress":need(type(o["runner_id"]) is int and o["runner_id"]>0,"exact own in-progress runner identity")
    authority=active_job_authority(r,j,attempt_jobs,group,head,run_id,observed,local_runner)
    if x["status"] not in ("queued","in_progress") or o["status"]!="in_progress" or authority is None:return None
    cur=current_projection(r,j,group,head,tree,run_id,authority)
    print("CURRENT_JOB_AUTHORITY "+canon(authority).decode("ascii"),flush=True)
    return cur,authority
def validate_admission(a,cur):
    need(type(a) is dict and set(a)=={"attempt","fetch_start_ns","admitted_ns","runtime_read_ns","run_sha256","jobs_sha256","projection_sha256","workflow_sha256","workflow","attempt_jobs_sha256","job_authority","runtime_utc_ns"} and type(a["attempt"]) is int and 1<=a["attempt"]<=3,"closed bounded metadata admission")
    need(all(type(a[k]) is int and a[k]>0 for k in ("fetch_start_ns","admitted_ns","runtime_read_ns")) and a["fetch_start_ns"]<=a["admitted_ns"]<=a["runtime_read_ns"] and a["runtime_read_ns"]-a["fetch_start_ns"]<=CURRENT_AGE_NS,"fresh exact same-run metadata admission")
    need(all(type(a[k]) is str and re.fullmatch(r"[0-9a-f]{64}",a[k]) for k in ("run_sha256","jobs_sha256","projection_sha256","workflow_sha256","attempt_jobs_sha256")) and a["projection_sha256"]==sha(canon(cur)),"exact admitted current projection digest")
    need(exact_workflow_projection(a["workflow"],cur["run"])==a["workflow"],"exact admitted provider workflow proof")
    need(check_job_authority(a["job_authority"],cur),"exact admitted independently authenticated active job authority")
    need(type(a["runtime_utc_ns"]) is int and 0<=a["runtime_utc_ns"]-a["job_authority"]["observed_utc_ns"]<=CURRENT_AGE_NS,"exact same active job UTC freshness")
    return True
def preflight_current():
    repo=Path(os.environ["GITHUB_WORKSPACE"]).resolve(strict=True);runner=Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
    gs=os.environ.get(GROUP_ENV);need(gs in ("0","1","2","3"),"exact fixed matrix group")
    group=int(gs);praw=read(repo/FOLDER/"PRIOR-PINS.json");need(sha(praw)==PINS_SHA,"exact prior pins source")
    head,tree,event=source_identity(repo,group,strict(praw))
    meta=runner/META_NAME
    attempt=int(os.environ["CURRENT_FETCH_ATTEMPT"]);start=int(os.environ["CURRENT_FETCH_START_NS"])
    deadline=int(os.environ["CURRENT_PREFLIGHT_DEADLINE_NS"])
    need(1<=attempt<=3 and 0<deadline-start<=CURRENT_AGE_NS and start<=time.monotonic_ns()<deadline,"bounded fresh read-only current provider attempt")
    rb=read(meta/"current-run.json",2_000_000);jb=read(meta/"current-jobs.json",2_000_000)
    wb=read(meta/"current-workflow.json",2_000_000);run=strict(rb)
    workflow=exact_workflow_projection(strict(wb),run_projection(run))
    print("CURRENT_WORKFLOW_PROJECTION "+canon(workflow).decode("ascii"),flush=True)
    ab=read(meta/"current-attempt-jobs.json",2_000_000);observed=time.time_ns()
    pair=current_preflight_projection(run,strict(jb),strict(ab),group,head,tree,int(os.environ["GITHUB_RUN_ID"]),observed,os.environ.get("RUNNER_NAME"))
    need(time.monotonic_ns()<deadline,"entire current metadata preflight deadline even when pending")
    if pair is None:
        print("CURRENT_PROVIDER_PENDING exact identities; no native admission",flush=True)
        return 75
    cur,authority=pair
    now=time.monotonic_ns();need(now<deadline,"bounded entire current metadata preflight")
    a={"attempt":attempt,"fetch_start_ns":start,"admitted_ns":now,"runtime_read_ns":now,"run_sha256":sha(rb),"jobs_sha256":sha(jb),"projection_sha256":sha(canon(cur)),"workflow_sha256":sha(wb),"workflow":workflow,"attempt_jobs_sha256":sha(ab),"job_authority":authority,"runtime_utc_ns":observed}
    need(validate_admission(a,cur),"exact admission")
    with (meta/"current-admitted.json").open("xb") as h:h.write(canon(a))
    return 0

def current_projection(r,j,group,head,tree,run_id,authority):
    x=run_projection(r)
    need(x["id"]==run_id and type(x["id"]) is int and x["run_attempt"]==1 and x["head_sha"]==head and x["head_tree"]==tree and x["head_branch"]==BRANCH and x["path"]==WORKFLOW and type(x["workflow_id"]) is int and x["workflow_id"]>0 and (EXPECTED_WORKFLOW_ID is None or x["workflow_id"]==EXPECTED_WORKFLOW_ID) and x["repository_id"]==x["head_repository_id"]==1478038091 and x["event"]=="push" and x["status"] in ("queued","in_progress") and x["conclusion"] is None,"actual dedicated first attempt with separately verified active own job")
    need(type(j["total_count"]) is int and j["total_count"]==len(j["jobs"])==4,"exact four provider matrix jobs")
    jobs=[pick(z,("id","run_id","run_attempt","head_sha","name","status","conclusion","runner_id")) for z in j["jobs"]]
    need(set(z["name"] for z in jobs)=={"mcs-v4-timing-group-"+str(i) for i in range(4)} and len({z["id"] for z in jobs})==4,"exact four distinct named matrix jobs")
    own=[z for z in jobs if z["name"]=="mcs-v4-timing-group-"+str(group)]
    need(len(own)==1 and own[0]["status"]=="in_progress" and own[0]["conclusion"] is None and own[0]["run_id"]==run_id and own[0]["run_attempt"]==1 and own[0]["head_sha"]==head and type(own[0]["runner_id"]) is int and own[0]["runner_id"]>0 and type(own[0]["id"]) is int and own[0]["id"]>0,"same actual current matrix job and runner")
    result={"run":x,"job":own[0],"matrix_names":sorted(z["name"] for z in jobs)}
    need(check_job_authority(authority,result),"exact independently authenticated active own-job authority")
    return result
def check_current(x,group,head,tree,run_id):
    need(type(x) is dict and set(x)=={"run","job","matrix_names"},"closed current provider projection")
    r,j=x["run"],x["job"]
    need(set(r)=={"id","run_attempt","head_sha","head_branch","path","event","status","conclusion","workflow_id","repository_id","head_repository_id","head_tree"} and set(j)=={"id","run_id","run_attempt","head_sha","name","status","conclusion","runner_id"},"closed current run/job projection")
    need(r["id"]==run_id and type(r["id"]) is int and type(r["run_attempt"]) is int and r["run_attempt"]==1 and r["head_sha"]==head and r["head_tree"]==tree and r["head_branch"]==BRANCH and r["path"]==WORKFLOW and type(r["workflow_id"]) is int and r["workflow_id"]>0 and (EXPECTED_WORKFLOW_ID is None or r["workflow_id"]==EXPECTED_WORKFLOW_ID) and r["repository_id"]==r["head_repository_id"]==1478038091 and r["event"]=="push" and r["status"] in ("queued","in_progress") and r["conclusion"] is None,"exact current run with separate active job authority")
    need(x["matrix_names"]==["mcs-v4-timing-group-"+str(i) for i in range(4)] and j["name"]=="mcs-v4-timing-group-"+str(group) and j["run_id"]==run_id and type(j["run_attempt"]) is int and j["run_attempt"]==1 and j["head_sha"]==head and j["status"]=="in_progress" and j["conclusion"] is None and type(j["id"]) is type(j["runner_id"]) is int and j["id"]>0 and j["runner_id"]>0,"exact current group runner identity")
    return True
def prior_zip(raw,p):
    q=p["qualification"];need(type(raw) is bytes and 0<len(raw)<=STATIC_CAP and info(raw)==q["zip"],"exact actual qualified prior ZIP")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        xs=z.infolist();names=[x.filename for x in xs]
        need(len(xs)==len(set(names))==88 and set(names)==set(q["members"]),"exact prior closed 88-member inventory")
        out={}
        for x in xs:
            n=x.filename
            need(not x.is_dir() and not x.flag_bits&1 and stat.S_IFMT(x.external_attr>>16) in (0,stat.S_IFREG) and not n.startswith("/") and "\\" not in n and all(s not in ("",".","..") for s in n.split("/")),"safe exact regular raw member")
            pin=q["members"][n];need(type(pin["bytes"]) is int and 0<=x.file_size==pin["bytes"]<=MEMBER,"bounded prior raw member")
            v=z.read(x);need(info(v)==pin,"exact prior CRC and SHA");out[n]=v
    need(sum(len(v) for n,v in out.items() if n.startswith("compiler/") or n=="identity.json")<=STATIC_CAP and sum(len(v) for n,v in out.items() if not n.startswith("compiler/"))<=1048576,"original prior static and native aggregate caps")
    need(out["SHA256SUMS"]=="".join(sha(v)+"  "+n+"\n" for n,v in sorted(out.items()) if n!="SHA256SUMS").encode(),"exact prior raw checksum closure")
    need(canon(strict(out["source.json"]))==canon(q["source"]),"exact qualified source identity")
    for role in ("off","on"):
        prefix="compiler/"+role+"/";v=strict(out[prefix+"role.json"]);r=q["roles"][role]
        stable={k:v[k] for k in ("phase","mode","objects","archive","entry","binary","needed","recipes")}
        need(sha(canon(stable))==q["role_stable_sha256"][role],"exact previously independently audited stable full qualified role")
        need(canon(v["archive"])==canon(r["archive"])==canon(info(out[prefix+"libtriplebit_core.a"])) and canon(v["binary"])==canon(r["elf"])==canon(info(out[prefix+"focus"])) and canon({k:v["entry"][k] for k in ("bytes","sha256")})==canon(r["entry"])==canon(info(out[prefix+"focus.o"])),"exact actual qualified archive/entry/ELF")
    return out
def read(p,cap=CAP,empty=False):
    st=p.lstat();need(stat.S_ISREG(st.st_mode) and (0 if empty else 1)<=st.st_size<=cap,"bounded regular input")
    fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
    try:
        def ident(v):return (v.st_dev,v.st_ino,v.st_mode,v.st_size,v.st_mtime_ns,v.st_ctime_ns)
        need(ident(st)==ident(os.fstat(fd)),"same stable input")
        with os.fdopen(fd,"rb",closefd=False) as h:b=h.read(st.st_size+1)
        need(len(b)==st.st_size and ident(st)==ident(os.fstat(fd))==ident(p.lstat()),"exact stable complete input")
        return b
    finally:os.close(fd)
def git(repo,*args):return subprocess.check_output(["/usr/bin/git",*args],cwd=repo,timeout=90)
def source_identity(repo,group,p):
    head=git(repo,"rev-parse","HEAD").decode().strip();tree=git(repo,"rev-parse","HEAD^{tree}").decode().strip()
    need(type(group) is int and 0<=group<4 and os.environ.get("MCS_GROUP")==str(group) and re.fullmatch(r"[0-9a-f]{40}",head) and re.fullmatch(r"[0-9a-f]{40}",tree) and os.environ.get("GITHUB_REF")=="refs/heads/"+BRANCH and os.environ.get("GITHUB_SHA")==head and os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and os.environ.get("GITHUB_EVENT_NAME")=="push" and os.environ.get("GITHUB_REPOSITORY")=="oeljeklaus-you/TripleBit" and os.environ.get("GITHUB_JOB")=="timing" and os.environ.get("RUNNER_OS")=="Linux" and os.environ.get("RUNNER_ARCH")=="X64","exact first-created matrix source")
    e=strict(read(Path(os.environ["GITHUB_EVENT_PATH"]),2_000_000))
    want={"created":True,"deleted":False,"forced":False,"before":"0"*40,"after":head,"ref":"refs/heads/"+BRANCH}
    need(canon(pick(e,want))==canon(want),"exact first-created event")
    need(git(repo,"show","-s","--format=%P","HEAD").decode().strip()==PARENT and git(repo,"rev-parse",PARENT+"^{tree}").decode().strip()==PARENT_TREE,"exact qualified sole parent")
    additions={FOLDER+"/driver.py",FOLDER+"/PRIOR-PINS.json",FOLDER+"/NUMERIC-ANALYZER.py",WORKFLOW}
    need(set(git(repo,"diff","--name-status","HEAD^","HEAD").decode().splitlines())=={"A\t"+x for x in additions} and git(repo,"diff","--check","HEAD^","HEAD")==b"" and git(repo,"status","--porcelain")==b"","exact four add-only source files; no product/helper/workflow modification")
    before=git(repo,"ls-tree","-r","HEAD^",".github/workflows")
    after=b"".join(x+b"\n" for x in git(repo,"ls-tree","-r","HEAD",".github/workflows").splitlines() if not x.endswith(b"\t"+WORKFLOW.encode()))
    need(before==after,"all inherited workflows exact")
    for x in p["source"]:
        v=read(repo/x["path"],2_000_000)
        need(info(v)==pick(x,("bytes","sha256")) and stat.S_IMODE((repo/x["path"]).lstat().st_mode)==0o644 and git(repo,"rev-parse","HEAD:"+x["path"]).decode().strip()==x["git_blob"],"exact inherited qualified source "+x["path"])
    need(sha(read(repo/FOLDER/"NUMERIC-ANALYZER.py"))==NUMERIC_SHA,"exact predeclared external numeric policy")
    return head,tree,want
def load_local(path,name):
    import importlib.util
    spec=importlib.util.spec_from_file_location(name,path)
    need(spec is not None and spec.loader is not None,"exact source import")
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
def load_sources(repo):
    # The inherited helper, compiler metadata and full physical/ABI verifier are unchanged.
    global prior,raw,exact,strict_json,record_json,cap_witness,scratch_snapshot,native_env,limit_argv,wait_body_scratch,cleanup_group,preserve_first,validate_scratch_receipt,resource_ok,check_result,final_role_receipt,actual_limit_rows,cgroup_receipt,qualification_receiver,abi_gate
    prior=load_local(repo/OLD/"controller.py","mcs_qualified_physical_donor")
    names=("raw","exact","strict_json","record_json","cap_witness","scratch_snapshot","native_env","limit_argv","wait_body_scratch","cleanup_group","preserve_first","validate_scratch_receipt","resource_ok","check_result","final_role_receipt","actual_limit_rows","cgroup_receipt")
    globals().update({n:getattr(prior,n) for n in names})
    m=prior.load_module(repo/OLD/"compile.py","mcs_exact_compiler_metadata_only")
    receiver=prior.load_module(repo/OLD/"timing_receiver.py","mcs_exact_timing_receiver")
    qualification_receiver=prior.load_module(repo/OLD/"qualification_receiver.py","mcs_exact_qualification_receiver")
    abi_gate=prior.load_module(repo/OLD/"external_abi_gate.py","mcs_exact_external_full_abi_gate")
    roster=strict(read(repo/OLD/"ROSTER.json"))
    need(type(roster) is list and len(roster)==10 and roster[-1]["id"]=="filter_fallback" and sum(x["inner"]*384 for x in roster)==49152 and sum(x["target"] for x in roster)==3,"exact original 10 cases and 49152 calls per arm")
    need(canon(receiver.selftest(roster))==canon({"packet_size":17456,"rejects":20,"modeled_only":True}),"exact original timing receiver pure model")
    need(canon(qualification_receiver.selftest(roster))==canon({"packet_bytes":3534,"rejected":20,"modeled_only":True}),"exact original qualification receiver pure model")
    return m,receiver,roster

def build_prior_stage(z,p,stage):
    need(not stage.exists() and not stage.is_symlink(),"fresh non-executable static role staging")
    stage.mkdir(mode=0o700)
    for r in ("off","on"):
        dest=stage/"compiler"/r;dest.mkdir(parents=True,mode=0o700)
        elf=z["compiler/"+r+"/focus"];x=dest/"focus"
        with x.open("xb") as f:f.write(elf)
        x.chmod(0o644);need(info(read(x,MEMBER))==p["qualification"]["roles"][r]["elf"],"exact prior static binary, no execute permission")
    return stage
def verify_prior(z,p,stage,repo,m,receiver,roster):
    context=prior.static_context(repo,m,PARENT,QUALIFY_WORK,stage)
    need(context["tree"]==PARENT_TREE,"exact inherited qualified static source")
    context["abi_gate"]=abi_gate
    host=strict(z["host.json"])["observations"][0]["state"]
    need(sha(canon(host["tool_library"]))==p["qualification"]["tool_library_sha256"],"exact prior audited tool/library projection")
    result=prior.verify_all(z,context,qualification_receiver,roster,p["qualification"]["source"],host,True)
    need(result["status"]=="QUALIFICATION_COMPLETE_CORRECTNESS_ONLY" and result["performance_claim"] is False and result["metrics"]["cases_per_role"]==19 and result["metrics"]["callbacks_per_role"]==57 and result["metrics"]["role_sha256"]==["0323acba963f32bc112290859a97af234a8651b0f0435a2d61ac9ea3ed8c718c","5b1b1845d2dd43e833845243aff1f068fb83ff39cda7496fce43c35ef06fe36b"],"exact prior 38 same-binary cases and full raw physical/ABI replay")
    for r in ("off","on"):
        path=stage/"compiler"/r/"focus";need(stat.S_IMODE(path.lstat().st_mode)==0o644 and info(read(path,MEMBER))==p["qualification"]["roles"][r]["elf"],"exact qualified static ELF after replay")
    # verify_all reaches corrected full object/TLS/RELA ABI comparator before returning.
    need(prior.PRIOR_ABI_RESULT==p["qualification"]["abi"],"exact previously audited full ABI result")
    return {"qualification":result,"same_job_full_abi":prior.PRIOR_ABI_RESULT},host
def source_receipt(head,tree,event,group,cur,main):
    need(main==MAIN,"exact live main at runtime admission")
    j=cur["job"]
    return {"repository":"oeljeklaus-you/TripleBit","head":head,"tree":tree,"parent":PARENT,"parent_tree":PARENT_TREE,"first_push":event,"group":group,"run_id":cur["run"]["id"],"job_id":j["id"],"runner_id":j["runner_id"],"run_attempt":1,"job":"timing","live_main":main}
def read_provider(meta,p,group,head,tree):
    def get(n):return strict(read(meta/n,2_000_000))
    incoming={k:{x:get(k+"-"+x+".json") for x in ("run","jobs","artifacts")} for k in ("qualification","ordinary")}
    incoming["commit"]=get("qualification-commit.json")
    old=prior_packet(incoming,p)
    run_id=int(os.environ["GITHUB_RUN_ID"])
    rb=read(meta/"current-run.json",2_000_000);jb=read(meta/"current-jobs.json",2_000_000)
    ab=read(meta/"current-attempt-jobs.json",2_000_000);run=strict(rb);jobs=strict(jb)
    admission=get("current-admitted.json")
    authority=active_job_authority(run,jobs,strict(ab),group,head,run_id,admission["job_authority"]["observed_utc_ns"],os.environ.get("RUNNER_NAME"))
    need(authority==admission["job_authority"] and authority is not None,"same exact dual current job proof bytes and runner")
    cur=current_projection(run,jobs,group,head,tree,run_id,authority)
    wb=read(meta/"current-workflow.json",2_000_000)
    workflow=exact_workflow_projection(strict(wb),cur["run"])
    need(admission["run_sha256"]==sha(rb) and admission["jobs_sha256"]==sha(jb) and admission["workflow_sha256"]==sha(wb) and admission["attempt_jobs_sha256"]==sha(ab) and admission["workflow"]==workflow and admission["runtime_read_ns"]==admission["admitted_ns"] and admission["runtime_utc_ns"]==authority["observed_utc_ns"],"exact same admitted raw metadata bytes")
    admission["runtime_read_ns"]=time.monotonic_ns();admission["runtime_utc_ns"]=time.time_ns()
    need(validate_admission(admission,cur),"fresh same-job original strict admission")
    curmain=get("main.json")
    need(curmain["ref"]=="refs/heads/main" and curmain["object"]["type"]=="commit" and curmain["object"]["sha"]==MAIN,"exact live main")
    return {"prior":old,"current":cur,"current_admission":admission,"main":MAIN}
def exact_timing_work(parsed,mode,elapsed):
    need(type(parsed["mode"]) is int and parsed["mode"]==mode and type(parsed["cases"]) is list and len(parsed["cases"])==10 and sum(x["calls"] for x in parsed["cases"])==49152 and all(len(x["samples"])==384 for x in parsed["cases"]) and sum(x["wall_ns"] for x in parsed["cases"])<=elapsed,"exact original MCS raw work and enclosing owned child wall")
    return True

def run_arm(src,pin,name,mode,ordinal,out,m,receiver,roster,custody,copyroot,aggregate_deadline):
    out.mkdir();cap_witness(out)
    scratch=copyroot/('private-cwd-'+name);scratch.mkdir(mode=0o700)
    need(scratch_snapshot(scratch)=={'bytes':0,'files':0,'dirs':0,'member':0},'exact initial empty scratch')
    witness={'fresh_empty':True,'samples':0,'max_bytes':0,'max_files':0,'max_dirs':0,'max_member':0}
    need(stat.S_IMODE(src.lstat().st_mode)==0o644,'static ELF nonexecuting mode')
    exact(src,pin,m.MEMBER)
    binary=copyroot/name
    with binary.open('xb') as dest:dest.write(raw(src,m.MEMBER))
    binary.chmod(0o644);exact(binary,pin,m.MEMBER)
    snap=binary.lstat();static=src.lstat()
    need((snap.st_dev,snap.st_ino)!=(static.st_dev,static.st_ino) and snap.st_nlink==1,'distinct private role ELF')
    binary.chmod(0o500);need(stat.S_IMODE(binary.lstat().st_mode)==0o500,'private execute mode')
    exact(binary,pin,m.MEMBER)
    argv=['/usr/bin/timeout','--signal=TERM','--kill-after=5s','175s','/usr/bin/time','-v','-o',str(out/'resource.txt'),*limit_argv(),str(binary)]
    with (out/'stdout').open('xb') as stdout,(out/'stderr').open('xb') as stderr:
        start_ns=time.monotonic_ns();started=start_ns/1e9
        need(start_ns+180_000_000_000<=aggregate_deadline,'aggregate protected timing time available before launch')
        child=subprocess.Popen(argv,cwd=scratch,env=native_env(scratch),stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,start_new_session=True)
        custody['native_started']=True;custody['absence_verified']=False
        body_ok=False;first_error=None;elapsed=None
        try:
            body_ok=wait_body_scratch(child.pid,started+175,scratch,witness)
            elapsed=time.monotonic_ns()-start_ns
            body_ok=body_ok and 0<elapsed<=175_000_000_000
        except BaseException as exc:first_error=exc
        finally:
            try:
                code,group=cleanup_group(child,body_ok,started+180)
                custody['absence_verified']=group['absence_verified']
                if first_error is not None:group['first_error']=type(first_error).__name__+': '+str(first_error)
                record_json(out/'process-group-cleanup.json',group)
                if time.monotonic()>started+180:
                    group['status']='HOLD';group['error']='fixed total watchdog deadline during receipt'
                    record_json(out/'process-group-cleanup.json',group)
            except BaseException as cleanup_error:preserve_first(first_error,cleanup_error)
        if first_error is not None:raise first_error
        need(group['status']=='CLEAN' and group['absence_verified'] and code is not None,'timing group cleanup HOLD')
    need(scratch_snapshot(scratch)=={'bytes':0,'files':0,'dirs':0,'member':0},'exact actual scratch absent after owned group')
    scratch.rmdir();need(not scratch.exists(),'exact removed private cwd')
    witness.update({'empty_after_group':True,'removed':True,'aggregate_sampled_not_hard':True})
    validate_scratch_receipt(witness);record_json(out/'scratch-witness.json',witness)
    (out/'exit-status.txt').write_text(str(code)+'\n')
    exact(src,pin,m.MEMBER);exact(binary,pin,m.MEMBER)
    after=binary.lstat();need((after.st_dev,after.st_ino,after.st_nlink)==(snap.st_dev,snap.st_ino,1),'same private ELF identity')
    (out/'binary-after.sha256').write_text(pin['sha256']+'\n')
    stdout=raw(out/'stdout',CAP,True)
    parsed=receiver.parse(stdout,mode,roster)
    exact_timing_work(parsed,mode,elapsed)
    rss=check_result(stdout,raw(out/'stderr',CAP,True),lambda b:need(b==stdout,'raw role bytes'),code,raw(out/'resource.txt'))
    receipt={'binary':pin,'stdout':info(stdout),'exit':0,'max_rss_kib':rss,'resource_only':False,'benchmark':True,'argv_count':0,
             'status':'PASS_NATIVE_TIMING_PACKET','elapsed_ns':elapsed,'ordinal':ordinal,'mode':mode,'pid':child.pid,'binary_inode':[snap.st_dev,snap.st_ino]}
    final_role_receipt(out,receipt,started+180)
    return receipt
def native_receipt(files,name,pin,mode,receiver,roster,host):
    f=lambda k:files['native/'+name+'/'+k]
    r=strict_json(f('receipt.json'));group=strict_json(f('process-group-cleanup.json'))
    need(type(r) is dict and set(r)=={'binary','stdout','exit','max_rss_kib','resource_only','benchmark','argv_count','status','elapsed_ns','ordinal','mode','pid','binary_inode'} and
         canon(r['binary'])==canon(pin) and canon(r['stdout'])==canon(info(f('stdout'))) and type(r['exit']) is int and r['exit']==0 and
         r['resource_only'] is False and r['benchmark'] is True and type(r['argv_count']) is int and r['argv_count']==0 and r['status']=='PASS_NATIVE_TIMING_PACKET' and
         type(r['mode']) is int and r['mode']==mode and type(r['ordinal']) is int and r['ordinal']==ORDER.index(name) and
         type(r['pid']) is int and r['pid']>0 and type(r['elapsed_ns']) is int and 0<r['elapsed_ns']<=175_000_000_000 and
         type(r['binary_inode']) is list and len(r['binary_inode'])==2 and all(type(x) is int and x>0 for x in r['binary_inode']),'exact native timing receipt')
    expected_group={'pid':r['pid'],'body_completed':True,'term_sent':False,'kill_sent':False,'initial_survivors':0,'leader_reaped':True,'absence_verified':True,'status':'CLEAN'}
    need(canon(group)==canon(expected_group),'exact clean owned-group custody')
    need(f('exit-status.txt')==b'0\n' and f('stderr')==b'' and f('binary-after.sha256')==(pin['sha256']+'\n').encode('ascii'),'exact native exit/stderr/hash')
    need(type(r['max_rss_kib']) is int and r['max_rss_kib']==resource_ok(f('resource.txt')),'exact native max RSS witness')
    actual_limit_rows(f('actual-process-limits.txt'))
    inherited=strict_json(f('inherited-limits.json'))
    need(type(inherited) is dict and set(inherited)=={'as','fsize'},'closed inherited limit types')
    for key,want in (('as',[268435456,1073741824]),('fsize',[65536,65536])):
        i=inherited[key]
        need(type(i) is dict and set(i)=={'inherited','requested'} and canon(i['requested'])==canon(want) and type(i['inherited']) is list and len(i['inherited'])==2 and all(type(a) is int and (a==resource.RLIM_INFINITY or a>=b) for a,b in zip(i['inherited'],want)),'inherited limit not raised')
    cg=cgroup_receipt(f('observed-cgroup.txt'))
    need(canon(cg)==canon({'normalized':host['cgroup'],'evidence':host['cgroup_evidence']}),'exact same host raw cgroup ancestry witness')
    validate_scratch_receipt(strict_json(f('scratch-witness.json')))
    parsed=receiver.parse(f('stdout'),mode,roster)
    exact_timing_work(parsed,mode,r['elapsed_ns'])
    return r,parsed
ROOT={"source.json","provider.json","prior-qualification.json","host.json","expiry.json","cleanup.json","summary.json"}
def output_names(checksums):
    o=ROOT|{"compiler/qualification.zip"}|{"native/"+r+"/"+n for r in ORDER for n in prior.NATIVE_RECEIPTS}
    if checksums:o.add("SHA256SUMS")
    need(len(o)==(53 if checksums else 52),"closed four-arm artifact inventory")
    return o
def validate_group(files,p,source,provider,prior_proof,current_host,receiver,roster,checksums):
    need(type(files) is dict and set(files)==output_names(checksums),"exact full four-arm artifact")
    if checksums:
        want="".join(sha(v)+"  "+n+"\n" for n,v in sorted(files.items()) if n!="SHA256SUMS").encode("ascii")
        need(files["SHA256SUMS"]==want,"exact group raw checksums")
    need(canon(strict(files["source.json"]))==canon(source) and canon(strict(files["provider.json"]))==canon(provider) and canon(strict(files["prior-qualification.json"]))==canon(prior_proof),"exact source, provider and independently qualified prior raw binding")
    need(info(files["compiler/qualification.zip"])==p["qualification"]["zip"],"exact prior qualification ZIP retained with raw timing")
    need(set(provider)=={"prior","current","current_admission","main"} and validate_admission(provider["current_admission"],provider["current"]) and provider["main"]==source["live_main"]==MAIN and check_prior(provider["prior"],p),"exact old successful provider and live main")
    group=source["group"];cur=provider["current"]
    need(type(source) is dict and set(source)=={"repository","head","tree","parent","parent_tree","first_push","group","run_id","job_id","runner_id","run_attempt","job","live_main"} and source["repository"]=="oeljeklaus-you/TripleBit" and type(source["run_attempt"]) is int and source["run_attempt"]==1 and source["job"]=="timing" and canon(source["first_push"])==canon({"created":True,"deleted":False,"forced":False,"before":"0"*40,"after":source["head"],"ref":"refs/heads/"+BRANCH}) and type(group) is int and 0<=group<4 and source["parent"]==PARENT and source["parent_tree"]==PARENT_TREE and check_current(cur,group,source["head"],source["tree"],source["run_id"]) and cur["job"]["id"]==source["job_id"] and cur["job"]["runner_id"]==source["runner_id"],"exact current group provider and source")
    h=strict(files["host.json"])
    need(type(h) is dict and set(h)=={"observations","elapsed_ns"} and type(h["observations"]) is list and len(h["observations"])==10 and type(h["elapsed_ns"]) is int and 0<h["elapsed_ns"]<=BATCH,"exact original complete four-arm bounded host envelope")
    labels=["before"]+[z for name in ORDER for z in ("before-"+name,"after-"+name)]+["after"]
    need(all(canon(x)==canon({"label":label,"state":current_host}) for x,label in zip(h["observations"],labels)),"exact same actual runner host across all four arms")
    exp=strict(files["expiry.json"])
    need(type(exp) is list and len(exp)==2 and exp[0]["moment_ns"]<=exp[1]["moment_ns"] and all(canon(x)==canon(expiry_receipt(p,stage,x["moment_ns"])) for x,stage in zip(exp,("before","finish"))),"exact two prior artifact live UTC observations")
    rec=[];raws=[]
    for name,mode in zip(ORDER,MODES):
        role=("off","on")[mode];pin=p["qualification"]["roles"][role]["elf"]
        r,parsed=native_receipt(files,name,pin,mode,receiver,roster,current_host)
        need(exact_timing_work(parsed,mode,r["elapsed_ns"]),"exact original per-arm MCS query work")
        rec.append(r);raws.append(files["native/"+name+"/stdout"])
    need(len({tuple(x["binary_inode"]) for x in rec})==4 and len({x["pid"] for x in rec})==4,"four distinct private exact ELF inodes and owned process leaders")
    need(sum(x["elapsed_ns"] for x in rec)<=min(h["elapsed_ns"],700_000_000_000),"four complete nonoverlapping body intervals inside original group wall")
    compared=receiver.pair(raws,roster)
    need(len(compared["cases"])==10 and sum(x["target"] for x in compared["cases"])==3 and compared["mode_order"]==[0,1,1,0] and compared["rss_and_physical_external_gate_required"] is True and compared["no_general_database_claim"] is True,"exact original raw ABBA receiver")
    want={"status":"RAW_GROUP_COMPLETE_INDEPENDENT_REVIEW_PENDING","group":group,"runner_id":source["runner_id"],"run_id":source["run_id"],"job_id":source["job_id"],"performance_claim":False,"merge_authorized":False,"native":True,"measured_calls":196608,"measured_samples":15360,"metrics":compared,"resource_max_rss_kib":[r["max_rss_kib"] for r in rec]}
    need(canon(strict(files["summary.json"]))==canon(want),"exact raw-derived group summary")
    need(canon(strict(files["cleanup.json"]))==canon({"qualified_prior_replayed":True,"private_static_absent":True,"copyroot_absent":True,"four_owned_groups_absent":True}),"exact private work cleanup")
    return want
def verify_only(repo,runner,out,group,p,head,tree,event,m,receiver,roster):
    stage=runner/"mcs-v4-protected-timing-verify-static"
    need(not stage.exists() and not (runner/"mcs-v4-protected-timing-static").exists() and not (runner/"mcs-v4-protected-timing-private").exists(),"no private binary or scratch work survivor")
    files=prior.collect_set(out,output_names(True));provider=strict(files["provider.json"])
    source=source_receipt(head,tree,event,group,provider["current"],provider["main"])
    need(source["run_id"]==int(os.environ["GITHUB_RUN_ID"]),"same current real run")
    z=prior_zip(files["compiler/qualification.zip"],p)
    try:
        build_prior_stage(z,p,stage)
        proof,old_host=verify_prior(z,p,stage,repo,m,receiver,roster)
        current=prior.host_state(m);need(canon(current["tool_library"])==canon(old_host["tool_library"]),"same exact originally qualified tool and library bytes")
        want=validate_group(files,p,source,provider,proof,current,receiver,roster,True)
    finally:
        if stage.exists():shutil.rmtree(stage)
    need(not stage.exists(),"exact nonexecuting verify staging cleanup")
    return want
def main(verify):
    repo=Path(os.environ["GITHUB_WORKSPACE"]).resolve(strict=True);runner=Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
    gs=os.environ.get("MCS_GROUP");need(gs in ("0","1","2","3"),"exact fixed matrix group")
    group=int(gs);praw=read(repo/FOLDER/"PRIOR-PINS.json");need(sha(praw)==PINS_SHA,"exact prior pins source")
    p=strict(praw);head,tree,event=source_identity(repo,group,p)
    m,receiver,roster=load_sources(repo);prior.tools(m)
    out=runner/"mcs-v4-protected-timing-receipts"
    if verify:
        verify_only(repo,runner,out,group,p,head,tree,event,m,receiver,roster)
        return
    meta=runner/"mcs-v4-protected-timing-provider";stage=runner/"mcs-v4-protected-timing-static";copyroot=runner/"mcs-v4-protected-timing-private"
    need(not out.exists() and not stage.exists() and not copyroot.exists(),"exact fresh group output/static/private roots")
    provider=read_provider(meta,p,group,head,tree)
    source=source_receipt(head,tree,event,group,provider["current"],provider["main"])
    need(source["run_id"]==int(os.environ["GITHUB_RUN_ID"]),"exact current real provider run")
    expiry_receipt(p,"before",time.time_ns())
    zraw=read(meta/"qualification.zip",STATIC_CAP);z=prior_zip(zraw,p)
    # Exact old raw compiler and native qualification before a product launch.
    # The inherited helper is only copied as an exact byte-identical ELF, not rebuilt.
    prior.actual_cgroup()
    custody={"native_started":False,"absence_verified":True}
    try:
        build_prior_stage(z,p,stage)
        proof,old_host=verify_prior(z,p,stage,repo,m,receiver,roster)
        current=prior.host_state(m);need(canon(current["tool_library"])==canon(old_host["tool_library"]),"same exactly qualified tools and runtime library bytes")
        prior.group_models();prior.scratch_models()
        out.mkdir(mode=0o700);(out/"compiler").mkdir();native=out/"native";native.mkdir();copyroot.mkdir(mode=0o700)
        with (out/"compiler"/"qualification.zip").open("xb") as dest:dest.write(zraw)
        need(info(read(out/"compiler"/"qualification.zip",STATIC_CAP))==p["qualification"]["zip"],"exact retained prior raw ZIP")
        exp=[expiry_receipt(p,"before",time.time_ns())]
        start=time.monotonic_ns();deadline=start+BATCH
        obs=[];rec=[];raws=[]
        def observe(label):
            h=prior.host_state(m);need(canon(h)==canon(current),"same actual runner host/resource/tool observation");obs.append({"label":label,"state":h})
        observe("before")
        for i,(name,mode) in enumerate(zip(ORDER,MODES)):
            need(time.monotonic_ns()<deadline,"original aggregate timing watchdog")
            observe("before-"+name)
            role=("off","on")[mode];pin=p["qualification"]["roles"][role]["elf"]
            r=run_arm(stage/"compiler"/role/"focus",pin,name,mode,i,native/name,m,receiver,roster,custody,copyroot,deadline)
            rec.append(r);raws.append(raw(native/name/"stdout"));observe("after-"+name)
        observe("after");elapsed=time.monotonic_ns()-start
        need(0<elapsed<=BATCH and sum(r["elapsed_ns"] for r in rec)<=min(elapsed,700_000_000_000) and custody["absence_verified"],"exact bounded normal four-arm closure")
        # Same prior role bytes, source and tool identities after execution.
        need(source_identity(repo,group,p)==(head,tree,event),"exact current source after group")
        for role in ("off","on"):
            need(info(read(stage/"compiler"/role/"focus",MEMBER))==p["qualification"]["roles"][role]["elf"],"exact original qualified role bytes after group")
        shutil.rmtree(copyroot);shutil.rmtree(stage)
        need(not copyroot.exists() and not stage.exists(),"exact private custody cleanup")
        exp.append(expiry_receipt(p,"finish",time.time_ns()))
        record_json(out/"source.json",source);record_json(out/"provider.json",provider);record_json(out/"prior-qualification.json",proof)
        record_json(out/"host.json",{"observations":obs,"elapsed_ns":elapsed});record_json(out/"expiry.json",exp)
        record_json(out/"cleanup.json",{"qualified_prior_replayed":True,"private_static_absent":True,"copyroot_absent":True,"four_owned_groups_absent":True})
        record_json(out/"summary.json",{"status":"RAW_GROUP_COMPLETE_INDEPENDENT_REVIEW_PENDING","group":group,"runner_id":source["runner_id"],"run_id":source["run_id"],"job_id":source["job_id"],"performance_claim":False,"merge_authorized":False,"native":True,"measured_calls":196608,"measured_samples":15360,"metrics":receiver.pair(raws,roster),"resource_max_rss_kib":[r["max_rss_kib"] for r in rec]})
        files=prior.collect_set(out,output_names(False))
        validate_group(files,p,source,provider,proof,current,receiver,roster,False)
        (out/"SHA256SUMS").write_bytes("".join(sha(v)+"  "+n+"\n" for n,v in sorted(files.items())).encode("ascii"))
        validate_group(prior.collect_set(out,output_names(True)),p,source,provider,proof,current,receiver,roster,True)
        need(time.monotonic_ns()<deadline,"complete final group raw receipt within original deadline")
    finally:
        if custody["absence_verified"]:
            for path in (stage,copyroot):
                if path.exists():shutil.rmtree(path)
    need(not stage.exists() and not copyroot.exists(),"no private role or scratch survivor")
if __name__=="__main__":
    need(sys.argv[1:] in ([],["--verify"],["--current-preflight"]),"fixed group controller argv")
    if sys.argv[1:]==["--current-preflight"]:sys.exit(preflight_current())
    main(sys.argv[1:]==["--verify"])
