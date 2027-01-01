"""Pure full raw DSDM receipt replay. External same-job provider/normal-return verification remains required."""
import math
import dsdm_actual_binding as b
import dsdm_provider as p
import dsdm_admission as admission
import dsdm_expiry as expiry
import dsdm_group_controller as controller
import dsdm_source_custody as custody
import scope
import recovery_guard as g
import prework_probe as probe
import observe_prework_probe as observer
import kernel_exit_observer as kernel
import prepare_benign_input as benign_build

def need(ok,why):
    if not ok:raise ValueError(why)
PROVIDER_NAMES={"prior-provider.json","current-ci.json","current-ci-origin.json","first-created-event.json","renewed-build-verification.json","kernel-qualification.zip"}
BENIGN_NAMES=set(controller.BENIGN_NAMES)|{"benign-expiry.json","observer-outer-return.json"}
APPROVAL_NAMES={"batch-attempt.json"}|{f"arm-{i}-{k}.json" for i in range(4) for k in ("approval","attempt","expiry")}
CORE={"group-source.json","group-provider.json","group-benign.json","group-expiry.json","group-coordinates.json","group-summary.json"}
for i in range(4):CORE|={f"arm-{i}/"+n for n in b.RAW_NAMES|{"role-identity.json","arm-binding.json"}}
EXACT=CORE|{"provider/"+n for n in PROVIDER_NAMES}|{"benign/"+n for n in BENIGN_NAMES}|{"approval/"+n for n in APPROVAL_NAMES}|{"source-custody.json","SHA256SUMS"}
def source_custody(raw,source,ci_pin):
    x=b.unique(raw);need(set(x)=={"host","container_before","container_after","parent_before","parent_after","source_set_sha256"} and x["source_set_sha256"]==source["source_set_sha256"],"exact closed source custody shape")
    host=x["host"];need(set(host)=={"before","after","source_set_sha256","parent_inputs","ci_sha256"} and host["source_set_sha256"]==x["source_set_sha256"] and host["ci_sha256"]==ci_pin,"exact actual host source/CI crossbinding")
    inventory=p.read_source("SOURCE-INVENTORY.json",g.MIB,x["source_set_sha256"])
    inv=b.unique(inventory,canonical_required=False)
    expected={"source_shape_only":True,"leaves":len(inv["files"])+1,"dirs":len(inv["dirs"]),"bytes":sum(y["bytes"] for y in inv["files"].values())+len(inventory),"native_authority":False}
    need(all(b.canonical(v)==b.canonical(expected) for v in (host["before"],host["after"],x["container_before"],x["container_after"])),"exact independently pinned host/container source inventory before and after")
    parent={"receive_performance.py":{"bytes":5796,"sha256":custody.PARENT_RECEIVER_SHA},"EXPECTED-FIXTURES.json":{"bytes":20084,"sha256":custody.PARENT_EXPECTED_SHA}}
    need(host["parent_inputs"]==x["parent_before"]==x["parent_after"]==parent,"exact two immutable parent sources, no corpus")
    return True
def verify_benign(m,ci,source,group_proof,coords,provider_raw,source_raw):
    z={n:m["benign/"+n] for n in controller.BENIGN_NAMES}
    need(z["prework-observer-normal-return.json"]==z["prework-probe-observed.json"],"exact observer-return and proof raw bytes")
    ob=b.unique(z["prework-probe-observed.json"]);x=b.unique(m["benign/observer-outer-return.json"])
    need(set(x)=={"returncode","elapsed_s","start_ns","finish_ns","stdout_sha256","stderr_sha256"} and type(x["returncode"]) is int and x["returncode"]==0 and type(x["elapsed_s"]) in (int,float) and math.isfinite(x["elapsed_s"]) and 0<x["elapsed_s"]<180 and scope.u64_ns(x["start_ns"]) and scope.u64_ns(x["finish_ns"]) and x["start_ns"]<x["finish_ns"] and int(x["elapsed_s"]*1e9)<=x["finish_ns"]-x["start_ns"] and x["stdout_sha256"]==b.sha(z["prework-observer-normal-return.json"]) and x["stderr_sha256"]==b.sha(b""),"exact actual bounded normal harmless observer return")
    inner_ci={"run_id":str(ci["run_id"]),"run_attempt":"1","head_sha":ci["head"],"job":"dsdm-protected-group"}
    need(ob["ci"]==inner_ci and type(ob["elapsed_s"]) in (int,float) and 0<ob["elapsed_s"]<=x["elapsed_s"],"same actual CI and nested harmless observer duration")
    ar=z["prework-probe-proof/approval.json"];approval_sha=b.sha(ar);a=probe.approval_schema(ar,approval_sha,controller.LAUNCHER_SHA)
    need(a["ci"]==inner_ci,"same-job exact harmless one-attempt approval")
    attempt=z["prework-probe-proof/attempt-once.json"]
    need(attempt==g.canon({"kind":"benign-prework-attempt-once-v1","approval_sha256":approval_sha,"prework_guard_sha256":probe.PREWORK_SHA,"launcher_sha256":controller.LAUNCHER_SHA})+b"\n","exact consumed benign attempt")
    root="prework-probe-run1/";t=z[root+"terminal.json"];marker=z[root+"completion.json"];d=b.unique(t);out=z[root+"native.stdout"];err=z[root+"native.stderr"];status=z[root+"gate-status.partial"]
    v=probe.validate_completion({**d,"final_event":"PASS"},t,marker,out,err,status,a,ob["elapsed_s"])
    need(kernel.verify(d,out,err,status) is True,"same actual harmless direct kernel-stop proof")
    v.update({"approval_sha256":approval_sha,"prework_guard_sha256":probe.PREWORK_SHA,"launcher_sha256":controller.LAUNCHER_SHA,"attempt_sha256":b.sha(attempt),"ci":inner_ci})
    vr=z[root+"probe-verification.json"]
    need(vr==g.canon(v)+b"\n" and ob==observer.observation(v,vr,controller.LAUNCHER_SHA,controller.OBSERVER_SHA,inner_ci,ob["elapsed_s"]),"exact recomputed same-job benign proof and normal observation")
    times=b.unique(m["benign/benign-expiry.json"])
    need(type(times) is list and len(times)==3,"exact original before approval, before probe, after probe expiry stages")
    u=-1;t0=-1
    for row in times:
        need(set(row)=={"stage","monotonic_ns","receipt"} and row["stage"]=="batch" and scope.u64_ns(row["monotonic_ns"]) and row["monotonic_ns"]>=t0,"exact ordered harmless monotonic expiry")
        moment=row["receipt"]["moment_ns"];need(scope.u64_ns(moment) and moment>=u and row["receipt"]==expiry.model("batch",moment,p.expiry_artifacts(ci["group"])),"exact ordered harmless UTC receipt for all consumed artifacts");u=moment;t0=row["monotonic_ns"]
    need(times[1]["monotonic_ns"]<=x["start_ns"]<x["finish_ns"]<=times[2]["monotonic_ns"]<=group_proof["completed_monotonic_ns"]<=coords["batch_start_ns"] and scope.u64_ns(group_proof["completed_monotonic_ns"]),"actual observer/benign/group monotonic enclosure")
    need(group_proof=={"group":ci["group"],"ci_sha256":p.current_ci_shape(ci,source),"source_sha256":b.sha(source_raw),"provider_sha256":b.sha(provider_raw),"normal_return":True,"raw_members_sha256":controller.benign_raw_digest(z),"completed_monotonic_ns":group_proof["completed_monotonic_ns"],"authority":False},"exact same-job benign raw projection")
    return True
def verify_renewed_build(raw):
    x=b.unique(raw,canonical_required=False)
    expected={"kind":"benign-compile-only-provider-verification-v1","run_id":benign_build.RUN,"job_id":benign_build.JOB,"artifact_id":benign_build.ARTIFACT,"head_sha":benign_build.BUILD_HEAD,"zip_sha256":benign_build.ZIP_SHA,"zip_size":3871,"members":{n:list(t) for n,t in benign_build.MEMBERS.items()},"product_native_executed":False,"native_executed":False}
    need(b.canonical(x)==b.canonical(expected) and x["product_native_executed"] is False and x["native_executed"] is False,"exact renewed original build-only verified provider envelope")
def verify(m,pins):
    need(type(m) is dict and set(m)==EXACT and len(m)==79 and all(type(v) is bytes and len(v)<=scope.OUTPUT_MAX for v in m.values()),"exact complete closed runtime group raw inventory")
    need(m["SHA256SUMS"]=="".join(b.sha(v)+"  "+n+"\n" for n,v in sorted(m.items()) if n!="SHA256SUMS").encode(),"exact raw checksum closure")
    source_raw=m["group-source.json"];provider_raw=m["group-provider.json"];benign_raw=m["group-benign.json"]
    source=b.unique(source_raw);group=source["group"];need(type(group) is int and 0<=group<4 and b.canonical(pins)==b.canonical(p.role_pins(group)),"exact selected ECPP S2 role pins");co=b.unique(m["group-coordinates.json"]);ex=b.unique(m["group-expiry.json"]);ci=co["ci"];ci_pin=p.current_ci_shape(ci,source)
    need(type(group) is int and 0<=group<4 and type(co["group"]) is type(ex["group"]) is int and co["group"]==ex["group"]==group,"exact group coordinate/expiry scope")
    need(set(co)=={"group","ci","batch_start_ns","batch_finish_ns","coords"} and set(ex)=={"group","checks","artifact_projection","monotonic_observed"} and ex["artifact_projection"]==p.expiry_artifacts(ci["group"]),"exact fixed coordinates and all consumed artifacts")
    prior=m["provider/prior-provider.json"];origin=m["provider/current-ci-origin.json"];event=m["provider/first-created-event.json"]
    need(b.unique(m["provider/current-ci.json"])==ci and b.unique(event)==ci["event"] and p.check_provider_packet(b.unique(prior)) and p.verify_current_job(b.unique(origin),ci,source),"exact prior and actual current provider evidence")
    live=b.canonical({"prior_sha256":b.sha(prior),"current_origin_sha256":b.sha(origin),"first_event_sha256":b.sha(event)})
    provider_doc={"group":group,"ci_sha256":ci_pin,"source_sha256":b.sha(source_raw),"static_zip":{k:pins["artifact"][k] for k in ("bytes","sha256")},"artifact_projection":p.expiry_artifacts(ci["group"]),"current_stock_sha256":b.current_stock(group)["proof_sha256"],"live_provider_raw_sha256":b.sha(live),"authority":False}
    need(provider_raw==b.canonical(provider_doc),"exact group provider crossbinding")
    verify_renewed_build(m["provider/renewed-build-verification.json"])
    need(p.verify_kernel_qualification_raw(m["provider/kernel-qualification.zip"]) is True,"exact prior direct kernel raw qualification replay")
    need(source_custody(m["source-custody.json"],source,ci_pin),"exact source custody proof")
    benign_doc=b.unique(benign_raw);need(verify_benign(m,ci,source,benign_doc,co,provider_raw,source_raw),"complete actual same-job benign raw replay")
    expected_attempt={"group":group,"ci_sha256":ci_pin,"source_sha256":b.sha(source_raw),"provider_sha256":b.sha(provider_raw),"same_job_benign_sha256":b.sha(benign_raw),"attempt_once":True}
    need(m["approval/batch-attempt.json"]==b.canonical(expected_attempt),"exact consumed one group attempt")
    raw_arms=[];role_ids=[]
    for i,mode in enumerate(scope.ORDER):
        ar=m[f"approval/arm-{i}-approval.json"];a=b.unique(ar)
        need(admission.validate_approval_shape(a,pins)["shape_only"] is True and a["ci"]==ci_pin and a["group"]==group and a["index"]==i and a["mode"]==mode and a["plan_sha256"]==a["source_set_sha256"]==source["source_set_sha256"] and a["provider_sha256"]==b.sha(provider_raw) and a["same_job_benign_sha256"]==b.sha(benign_raw),"exact arm approval source, group, role, CI/provider/benign")
        need(m[f"approval/arm-{i}-attempt.json"]==b.canonical({"group":group,"index":i,"mode":mode,"approval_sha256":b.sha(ar),"ci_sha256":ci_pin}),"exact consumed one-arm attempt")
        inner=b.unique(m[f"approval/arm-{i}-expiry.json"]);before=ex["checks"][1+2*i];after=ex["checks"][2+2*i];coord=co["coords"][i]
        need(set(inner)=={"group","index","mode","ci_sha256","approval_sha256","pre","post"} and type(inner["group"]) is type(inner["index"]) is int and inner["group"]==group and inner["index"]==i and inner["mode"]==mode and inner["ci_sha256"]==ci_pin and inner["approval_sha256"]==b.sha(ar),"exact actual inner arm expiry coordinate")
        u0=before["moment_ns"];u1=after["moment_ns"]
        pre=inner["pre"];post=inner["post"];need(all(type(y) is dict and set(y)=={"monotonic_ns","receipt"} and scope.u64_ns(y["monotonic_ns"]) for y in (pre,post)) and coord["start_ns"]<=pre["monotonic_ns"]<=post["monotonic_ns"]<=coord["finish_ns"],"exact inner monotonic arm enclosure")
        m0=pre["receipt"]["moment_ns"];m1=post["receipt"]["moment_ns"]
        need(scope.u64_ns(m0) and scope.u64_ns(m1) and u0<=m0<=m1<=u1 and pre["receipt"]==expiry.model("arm",m0,p.expiry_artifacts(ci["group"])) and post["receipt"]==expiry.model("finish",m1,p.expiry_artifacts(ci["group"])),"exact inner arm UTC before/after all artifacts")
        pref=f"arm-{i}/";raw_arms.append({n:m[pref+n] for n in b.RAW_NAMES});role_ids.append(b.unique(m[pref+"role-identity.json"]))
    result=b.pure_group_packet(group,ci,source_raw,provider_raw,benign_raw,raw_arms,role_ids,co["coords"],pins,co["batch_start_ns"],co["batch_finish_ns"],ex["checks"],p.expiry_artifacts(ci["group"]),ex["monotonic_observed"])
    for i,row in enumerate(result["bindings"]):need(m[f"arm-{i}/arm-binding.json"]==b.canonical(row),"exact recomputed raw arm binding")
    need(m["group-summary.json"]==b.canonical(result),"exact recomputed raw group summary")
    return result
