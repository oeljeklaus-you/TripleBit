"""Host-only source/metadata and static pair preparation; no native execution."""
import json,os,pathlib,stat,subprocess,sys,time
import dsdm_actual_binding as binding
import dsdm_source_custody as custody
import dsdm_group_controller as controller
import dsdm_provider as provider
import dsdm_expiry as expiry
import scope
import recovery_guard as g

PARENTS=("4eeb6944cb8ddac83808947c877a5a34ae36e716","caae0f39fe8bfba49e5a1d6cff0beeef513dcf22")
PARENT_TREES=("cafe11b47f684986118b099fd35ff56f967f1e6f","f7cda67db71f7bfd7a10ad17e4e43dc09b8d1e6d")
ARTS_BY_S2=((18454637214,18401627039,18400778480),(18453738808,18401627039,18400778480))
def need(ok,why):
    if not ok:raise ValueError(why)
def git(*args):
    r=subprocess.run(["git",*args],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30,check=True)
    need(not r.stderr and len(r.stdout)<=scope.OUTPUT_MAX,"bounded Git source metadata")
    return r.stdout.decode("ascii","strict").strip()
def read_regular(path,cap):
    # Host fetched metadata/archives, not arbitrary input; exact regular private
    # path, inode and bounded size before/after. No symlink/nonregular read.
    a=path.lstat();need(stat.S_ISREG(a.st_mode) and a.st_uid==os.getuid() and a.st_nlink==1 and 0<a.st_size<=cap,"exact bounded owned host input")
    fd=os.open(path,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW|os.O_CLOEXEC)
    try:
        def ident(x):return (x.st_dev,x.st_ino,x.st_mode,x.st_uid,x.st_nlink,x.st_size,x.st_mtime_ns,x.st_ctime_ns)
        need(ident(a)==ident(os.fstat(fd)),"same exact host input inode")
        with os.fdopen(fd,"rb",closefd=False) as h:b=h.read(a.st_size+1)
        need(len(b)==a.st_size and ident(a)==ident(os.fstat(fd))==ident(path.lstat()),"stable exact bounded host input")
        return b
    finally:os.close(fd)
def current_origin(run,jobs):
    # Narrow public-safe provider evidence. No unneeded environment/credential.
    r={k:run[k] for k in ("id","head_sha","head_branch","run_attempt","event","status","conclusion")}
    r.update(repository_id=run["repository"]["id"],head_repository_id=run["head_repository"]["id"])
    j={"total_count":jobs["total_count"],"jobs":[{k:x[k] for k in ("id","run_id","run_attempt","head_sha","name","status","conclusion","runner_id")} for x in jobs["jobs"]]}
    return {"run":r,"jobs":j}
def prior_projection(run,jobs,arts,commit):
    r={k:run[k] for k in ("id","head_sha","head_branch","run_attempt","event","status","conclusion")}
    r.update(repository={"id":run["repository"]["id"]},head_repository={"id":run["head_repository"]["id"]})
    j={"total_count":jobs["total_count"],"jobs":[{**{k:x[k] for k in ("id","run_id","run_attempt","head_sha","name","status","conclusion")},"steps":[{k:s[k] for k in ("name","status","conclusion")} for s in x.get("steps",[])]} for x in jobs["jobs"]]}
    a={"total_count":arts["total_count"],"artifacts":[{k:x[k] for k in ("id","name","size_in_bytes","digest","expired","created_at","expires_at","workflow_run")} for x in arts["artifacts"]]}
    c={"sha":commit["sha"],"tree":{"sha":commit["tree"]["sha"]},"parents":[{"sha":x["sha"]} for x in commit["parents"]]}
    if r["id"] in provider.STOCK_RUNS:j=provider.stock_jobs_projection(jobs)
    return {"run":r,"jobs":j,"artifacts":a,"commit":c}
def stock_attempt_projection(run,jobs):
    return {"run":provider.stock_run_projection(run),"jobs":provider.stock_jobs_projection(jobs)}
def host_group_prepare(meta,w,parent_inputs,source_sha):
    # No native execution, and all path/authority operations remain fixed.
    need(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and os.environ.get("GITHUB_JOB")=="dsdm-protected-group" and os.environ.get("GITHUB_EVENT_NAME")=="push","exact dedicated first attempt host CI")
    ref=os.environ["GITHUB_REF"];branch=ref.removeprefix("refs/heads/")
    need(branch in provider.GROUP_BRANCHES and ref=="refs/heads/"+branch,"one exact fixed branch")
    group=provider.GROUP_BRANCHES.index(branch)
    PARENT=PARENTS[group];PARENT_TREE=PARENT_TREES[group]
    event_all=provider.unique(read_regular(pathlib.Path(os.environ["GITHUB_EVENT_PATH"]),scope.OUTPUT_MAX))
    event={k:event_all[k] for k in ("created","deleted","forced","before","after","ref")}
    head=os.environ["GITHUB_SHA"]
    need(event=={"created":True,"deleted":False,"forced":False,"before":"0"*40,"after":head,"ref":ref} and event["created"] is True and event["deleted"] is False and event["forced"] is False,"exact trusted first-created branch event")
    need(git("rev-parse","HEAD")==head and git("show","-s","--format=%P","HEAD")==PARENT and git("rev-parse",PARENT+"^{tree}")==PARENT_TREE,"exact frozen lineage")
    source={"group":group,"head":head,"tree":git("rev-parse","HEAD^{tree}"),"parent":PARENT,"branch":branch,"source_set_sha256":source_sha}
    before=provider.verify_source_inventory(source_sha)
    def load(name):return binding.unique(read_regular(meta/name,32*g.MIB),32*g.MIB,False)
    prior={}
    for k in provider.provider_pins(group):
        prior[k]=prior_projection(load(k+"-run.json"),load(k+"-jobs.json"),load(k+"-artifacts.json"),load(k+"-commit.json"))
        if k==str(provider.stock_run(group)):prior[k]["attempts"]={str(i):stock_attempt_projection(load(k+"-attempt"+str(i)+"-run.json"),load(k+"-attempt"+str(i)+"-jobs.json")) for i in (1,)}
    need(provider.check_provider_packet(prior,group),"exact prior provider metadata packets")
    origin=current_origin(load("current-run.json"),load("current-jobs.json"))
    need(origin["jobs"]["total_count"]==1 and len(origin["jobs"]["jobs"])==1,"one current dedicated job")
    actual=origin["jobs"]["jobs"][0]
    ci={"repository":"oeljeklaus-you/TripleBit","run_id":int(os.environ["GITHUB_RUN_ID"]),"job_id":actual["id"],"runner_id":actual["runner_id"],"attempt":1,"head":head,"ref":ref,"event":event,"group":group}
    ci_pin=provider.current_ci_shape(ci,source)
    need(provider.verify_current_job(origin,ci,source),"same actual current CI job and runner")
    expiry.model("batch",time.time_ns(),provider.expiry_artifacts(group))
    for n in ("current-ci.json","current-ci-origin.json","first-created-event.json","prior-provider.json","group-source.json","group-provider.json"):
        need(not (w/n).exists() and not (w/n).is_symlink(),"fresh exact private host metadata")
    raw_origin=binding.canonical(origin);raw_prior=binding.canonical(prior);raw_event=binding.canonical(event);raw_source=binding.canonical(source)
    raw_live=binding.canonical({"prior_sha256":binding.sha(raw_prior),"current_origin_sha256":binding.sha(raw_origin),"first_event_sha256":binding.sha(raw_event)})
    q=provider.role_pins(group)
    p={"group":group,"ci_sha256":ci_pin,"source_sha256":binding.sha(raw_source),"static_zip":{k:q["artifact"][k] for k in ("bytes","sha256")},"artifact_projection":provider.expiry_artifacts(group),"current_stock_sha256":binding.current_stock(group)["proof_sha256"],"live_provider_raw_sha256":binding.sha(raw_live),"authority":False}
    for n,b in {"current-ci.json":binding.canonical(ci),"current-ci-origin.json":raw_origin,"first-created-event.json":raw_event,"prior-provider.json":raw_prior,"group-source.json":raw_source,"group-provider.json":binding.canonical(p)}.items():
        controller.write_sealed(w/n,b)
    # Four exact immutable parent source leaves. No corpus or extra parent path.
    root=pathlib.Path.cwd()/".github/benchmarks/mdnp-clean-performance"
    parent_inputs.mkdir(mode=0o700)
    parent_files={}
    for n,length,digest in custody.PARENT_QUALIFICATION_PINS:
        raw=custody.bounded_regular(root,n,length,"100644");need(binding.pin(raw)=={"bytes":length,"sha256":digest},"exact parent immutable source leaf")
        path=parent_inputs/n
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600)
        try:
            with os.fdopen(fd,"wb",closefd=False) as h:h.write(raw);h.flush()
            os.fchmod(fd,0o644)
        finally:os.close(fd)
        need(custody.bounded_regular(parent_inputs,n,length,"100644")==raw,"exact copied immutable parent input")
        parent_files[n]=binding.pin(raw)
    need({x.name for x in parent_inputs.iterdir()}==set(parent_files),"only four immutable source inputs")
    pair=read_regular(meta/"matched-pair.zip",32*g.MIB)
    need(binding.closed_static_zip_shape(pair,q)["static_only"] is True,"exact prior actual raw static pair")
    # Prior direct kernel proof and exact harmless build still required.
    raw_kernel=read_regular(meta/"kernel-qualification.zip",g.MIB)
    need(provider.verify_kernel_qualification(meta/"kernel-qualification.zip") is True,"exact prior direct harmless kernel proof")
    controller.write_sealed(w/"kernel-qualification.zip",raw_kernel)
    after=provider.verify_source_inventory(source_sha);need(before==after,"exact host source custody before/after")
    controller.write_sealed(w/"host-source-custody.json",binding.canonical({"before":before,"after":after,"source_set_sha256":source_sha,"parent_inputs":parent_files,"ci_sha256":ci_pin}))
    provider.materialize(pair,w/"dsdm-artifacts")
    expiry.model("batch",time.time_ns(),provider.expiry_artifacts(group))
    return group
def main():
    temp=pathlib.Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
    meta=temp/"dsdm-provider";w=temp/"dsdm-bounded";parents=temp/"dsdm-parent-inputs"
    print(host_group_prepare(meta,w,parents,os.environ["DSDM_SOURCE_SHA"]),flush=True)
if __name__=="__main__":main()
