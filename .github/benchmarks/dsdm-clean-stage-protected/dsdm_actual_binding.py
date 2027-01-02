"""DSDM V2 final actual-binding integration PRE-DRAFT.
No native/process/ref/materialization authority. Pure validation shapes only.
Never accept a caller-supplied parsed numerical result as actual execution.
"""
import hashlib,io,json,math,os,re,stat,zipfile
from pathlib import Path,PurePosixPath
import scope
import dsdm_observation as observation
import dsdm_offline as offline
import dsdm_admission as admission
import dsdm_expiry as expiry
import dsdm_decision as decision
from dsdm_source_custody import safe_path,bounded_regular,source_inventory_shape,exact_parent_inputs

CURRENT_STOCK_BY_S2={0:{"run":53269936837,"head":"4eeb6944cb8ddac83808947c877a5a34ae36e716","tree":"cafe11b47f684986118b099fd35ff56f967f1e6f","proof_bytes":46643,"proof_sha256":"0d3a5d6f97fc573adcc61e7dd6c9a0a335a524bb5873f245c76db101cb0d82b7","all_four_first_attempt":True,"run_attempt":1,"mac_only_attempt2":False,"first_attempt_failure_retained":False,"first_attempt_proof_sha256":"0d3a5d6f97fc573adcc61e7dd6c9a0a335a524bb5873f245c76db101cb0d82b7","artifact_count":0,"releases_skipped":True},1:{"run":53269917782,"head":"caae0f39fe8bfba49e5a1d6cff0beeef513dcf22","tree":"f7cda67db71f7bfd7a10ad17e4e43dc09b8d1e6d","proof_bytes":46627,"proof_sha256":"e899144cc23ce54893ed0c6ee0fe577b230b117c398b4334a22d559091348c7c","all_four_first_attempt":True,"run_attempt":1,"mac_only_attempt2":False,"first_attempt_failure_retained":False,"first_attempt_proof_sha256":"e899144cc23ce54893ed0c6ee0fe577b230b117c398b4334a22d559091348c7c","artifact_count":0,"releases_skipped":True}}
def current_stock(group):
    x=CURRENT_STOCK_BY_S2[scope.s2_group(group)]
    need(x is not None,"HARD HOLD: exact current MDNP matched ordinary stock proof absent")
    return x
CURRENT_V3_STOCK_AUTHORITY=None
CURRENT_LIVE_PROVIDER=None
RENEWED_BENIGN_AUTHORITY=None
FINAL_SOURCE=None
ROOT_GROUP_FIRST_REF_AUTHORITY=None
NATIVE_AUTHORITY=None
SOURCE_CAP=64*1024*1024  # unchanged matched compiler source cap
STATIC_MEMBER_CAP=16*1024*1024
STATIC_ZIP_CAP=32*1024*1024
RAW_NAMES={"terminal.json","completion.json","native.stdout","native.stderr","gate-status.partial","launcher-return.json","launcher.stdout","launcher.stderr"}
def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def digest(s):return type(s) is str and re.fullmatch(r"[0-9a-f]{64}",s) is not None
def git_digest(s):return type(s) is str and re.fullmatch(r"[0-9a-f]{40}",s) is not None and s!="0"*40
def canonical(obj):return json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False).encode()+b"\n"
def unique(raw,cap=scope.OUTPUT_MAX,canonical_required=True):
    need(type(raw) is bytes and 0<len(raw)<=cap,"bounded JSON")
    def pairs(xs):
        out={}
        for k,v in xs:need(k not in out,"duplicate JSON key");out[k]=v
        return out
    def no_special(x):raise ValueError("nonfinite JSON token")
    def finite(n):
        v=float(n);need(math.isfinite(v),"finite JSON number");return v
    x=json.loads(raw.decode("utf-8","strict"),object_pairs_hook=pairs,parse_constant=no_special,parse_float=finite)
    need(canonical_required is False or raw==canonical(x),"exact canonical JSON bytes")
    return x
def pin(b):return {"bytes":len(b),"sha256":sha(b)}
def closed_static_zip_shape(raw,pins):
    import dsdm_provider as provider
    # Existing role provider receiver stays unchanged. Add closed raw path/type checks.
    need(type(raw) is bytes and 0<len(raw)<=STATIC_ZIP_CAP and canonical(pin(raw))==canonical({k:pins["artifact"][k] for k in ("bytes","sha256")}),"exact static archive identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        xs=z.infolist();need(len(xs)==63 and len({x.filename for x in xs})==63 and set(x.filename for x in xs)==set(pins["member_pins"]) and sum(x.file_size for x in xs)<=STATIC_ZIP_CAP,"closed static role ZIP")
        for x in xs:
            safe_path(x.filename);mode=stat.S_IFMT(x.external_attr>>16)
            need(not x.is_dir() and mode in (0,stat.S_IFREG) and 0<x.file_size<=STATIC_MEMBER_CAP and x.flag_bits&1==0,"bounded ordinary unencrypted static member")
    return provider.validate_pair_zip(raw,pins)

def bounded_group_receipt_zip_shape(raw,expected_archive_pin,exact_members,artifact_cap):
    # No new artifact cap: final independent review must bind artifact_cap to exact prior
    # provider/controller envelope. Draft shape is not a live receipt downloader.
    need(type(artifact_cap) is int and 0<artifact_cap<=scope.SCRATCH_MAX and type(raw) is bytes and 0<len(raw)<=artifact_cap and type(exact_members) is dict and canonical(pin(raw))==canonical(expected_archive_pin),"externally frozen exact raw artifact pin/cap and closed inventory shape")
    core={"group-source.json","group-provider.json","group-benign.json","group-expiry.json","group-coordinates.json","group-summary.json","SHA256SUMS"}
    for i in range(4):
        base=f"arm-{i}/"
        core|={base+n for n in RAW_NAMES|{"role-identity.json","arm-binding.json"}}
    need(core<=set(exact_members),"all four arm raw receipts plus group projection/summary/checksum required")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        xs=z.infolist();names=[x.filename for x in xs]
        need(len(names)==len(set(names)) and set(names)==set(exact_members) and sum(x.file_size for x in xs)<=artifact_cap,"exact closed receipt ZIP inventory and aggregate cap")
        out={}
        for x in xs:
            parts=safe_path(x.filename);mode=stat.S_IFMT(x.external_attr>>16);wanted=exact_members[x.filename]
            need(not x.is_dir() and mode in (0,stat.S_IFREG) and x.flag_bits&1==0 and type(wanted["bytes"]) is int and 0<=x.file_size==wanted["bytes"]<=STATIC_MEMBER_CAP,"ordinary bounded exact member size")
            if parts[0].startswith("arm-"):need(x.file_size<=scope.OUTPUT_MAX,"existing per-arm metadata/stream cap")
            b=z.read(x.filename);need(canonical(pin(b))==canonical(wanted),"CRC and complete raw exact SHA");out[x.filename]=b
    need(out["SHA256SUMS"]==''.join(sha(b)+"  "+n+"\n" for n,b in sorted(out.items()) if n!="SHA256SUMS").encode(),"closed canonical group checksums")
    return out

def ci_shape(ci,source,group):
    need(type(source) is dict and set(source)=={"group","head","tree","parent","branch","source_set_sha256"} and type(source["group"]) is int and type(source["branch"]) is str and type(group) is int and group in (0,1) and source["branch"]==("validation/mdnp-small-all-three-qualify-protected-s2-off-v2-20270102","validation/mdnp-small-all-three-qualify-protected-s2-on-v2-20270102")[group],"closed future group source shape; actual branch externally frozen")
    need(type(ci) is dict and set(ci)=={"repository","run_id","job_id","runner_id","attempt","head","ref","event","group"} and ci["repository"]=="oeljeklaus-you/TripleBit" and ci["attempt"]==1 and type(ci["attempt"]) is int and all(type(ci[k]) is int and ci[k]>0 for k in ("run_id","job_id","runner_id")),"exact one-group CI coordinate shape")
    need(type(group) is int and 0<=group<2 and type(ci["group"]) is int and ci["group"]==group and git_digest(ci["head"]) and ci["head"]==source["head"] and ci["ref"]=="refs/heads/"+source["branch"],"exact group head/ref")
    e=ci["event"];need(type(e) is dict and e=={"created":True,"deleted":False,"forced":False,"before":"0"*40,"after":ci["head"],"ref":ci["ref"]} and e["created"] is True and e["deleted"] is False and e["forced"] is False,"strict fresh-head event booleans")
    need(source["group"]==group and source["parent"]==("4eeb6944cb8ddac83808947c877a5a34ae36e716","caae0f39fe8bfba49e5a1d6cff0beeef513dcf22")[group] and git_digest(source["tree"]) and digest(source["source_set_sha256"]),"exact V3 parent and group-specific future source shape")
    return sha(canonical(ci))

def raw_arm_binding(group,index,mode,raw,role_id,parsed,pins,ci,source_pin,provider_pin,benign_pin,expiry_before,expiry_after):
    # Called by pure_group_packet only after strict V2 offline parser + donor physical replay.
    # No caller-supplied parsed result may become runtime authority.
    need(type(group) is int and 0<=group<2 and type(index) is int and 0<=index<4 and mode==scope.ORDER[index],"exact group arm role")
    need(type(raw) is dict and set(raw)==RAW_NAMES and all(type(v) is bytes and len(v)<=scope.OUTPUT_MAX for v in raw.values()),"closed bounded raw arm receipt bytes")
    need(len(raw["native.stdout"])+len(raw["native.stderr"])<=scope.OUTPUT_MAX and raw["native.stderr"]==raw["gate-status.partial"]==b"","original output cap and no error/status tail")
    t=unique(raw["terminal.json"]);c=unique(raw["completion.json"]);r=unique(raw["launcher-return.json"])
    returned=unique(raw["launcher.stdout"],canonical_required=False)
    need(canonical(c)==canonical({"kind":"new-guard-completion-candidate-v1","terminal_sha256":sha(raw["terminal.json"]),"completion_candidate":True}) and t["final_event"]=="PASS_PENDING_COMPLETION_MARKER" and canonical(returned)==canonical({**t,"final_event":"PASS"}),"candidate bound to exact normally returned terminal")
    need(set(r)=={"returncode","elapsed_s","stdout_sha256","stderr_sha256"} and type(r["returncode"]) is int and r["returncode"]==0 and type(r["elapsed_s"]) in (float,int) and math.isfinite(r["elapsed_s"]) and 0<r["elapsed_s"]<180 and r["stdout_sha256"]==sha(raw["launcher.stdout"]) and r["stderr_sha256"]==sha(raw["launcher.stderr"]) and raw["launcher.stderr"]==b"","exact external normal return evidence")
    need(parsed["mode"]==mode and type(parsed["group"]) is int and parsed["group"]==group and parsed["normal_return_sha256"]==sha(raw["launcher-return.json"]) and parsed["terminal_sha256"]==sha(raw["terminal.json"]) and parsed["stdout_sha256"]==sha(raw["native.stdout"]) and type(parsed["arm_ns"]) is int and parsed["arm_ns"]==int(r["elapsed_s"]*1000000000),"exact strict V2 physical replay result bound to raw")
    e=t["positive_exec"];pre=t["positive_preexec"];stop=t["ptrace_exit_stop"];attach=t["ptrace_attach"];grant=t["positive_prework"]
    i=e["identity"];need(set(i)=={"pid","start","sid","pgid","dev","ino"} and all(type(i[k]) is int and i[k]>0 for k in ("pid","start","sid","pgid","ino")) and type(i["dev"]) is int and i["dev"]>=0 and i["pid"]==i["sid"]==i["pgid"] and canonical(i)==canonical(pre["identity"])==canonical(stop["identity"])==canonical(attach["identity"])==canonical(grant["identity"]),"one exact owned child identity across all receipt stages")
    need(canonical(e["actual_exe"])==canonical(stop["exe"])==canonical([i["dev"],i["ino"]]),"same typed child actual ELF inode")
    elf=admission.validate_role_identity(role_id,mode,pins,e["actual_exe"])
    need(set(e["expected_fds"])==set(e["observed_fds"])=={"0","1","2"} and canonical(e["expected_fds"])==canonical(e["observed_fds"]) and "198" not in pre["observed_fds"] and len(pre["observed_fds"])==6,"unchanged synthetic FD custody")
    need(t["result"]["mode"]==mode and type(t["result"]["group"]) is int and t["result"]["group"]==group and t["result"]["stdout_sha256"]==parsed["stdout_sha256"],"exact typed DSDM group/role receipt")
    need(t["child_reaped"] is True and type(t["exitcode"]) is int and t["exitcode"]==0 and t["remaining_owned_children"]==[] and t["cleanup_errors"]==[] and t["ptrace_continue"]["owned"]==[],"positive exact normal child exit/reap")
    return {"group":group,"index":index,"mode":mode,"ci_sha256":ci,"source_sha256":source_pin,"provider_sha256":provider_pin,"same_job_benign_sha256":benign_pin,"expiry_before_sha256":expiry_before,"expiry_after_sha256":expiry_after,"role_elf":elf,"owned_child":i,"terminal_sha256":sha(raw["terminal.json"]),"completion_sha256":sha(raw["completion.json"]),"normal_return_sha256":sha(raw["launcher-return.json"]),"returned_stdout_sha256":sha(raw["launcher.stdout"]),"stdout_sha256":sha(raw["native.stdout"]),"raw_members":{k:pin(v) for k,v in sorted(raw.items())},"native_authority":False}
def validate_fresh_binding_shapes(bindings):
    need(type(bindings) is list and len(bindings)==4,"exact four binding records")
    group=bindings[0]["group"]
    need(type(group) is int and 0<=group<2 and all(type(x["group"]) is type(x["index"]) is int and x["group"]==group and x["index"]==i and x["mode"]==scope.ORDER[i] for i,x in enumerate(bindings)),"same exact group with fixed ABBA order")
    ids=[(x["owned_child"]["pid"],x["owned_child"]["start"],x["owned_child"]["sid"],x["owned_child"]["pgid"]) for x in bindings]
    need(len(set(ids))==4 and len({x["terminal_sha256"] for x in bindings})==4 and len({x["normal_return_sha256"] for x in bindings})==4,"four fresh owned children and distinct terminal/normal receipts")
    # Do not reject equal native stdout bytes; equal results and even raw frames
    # can occur in controls. Independent execution is proved by owned child/return identity.
    return True

def bind_expiry_monotonic(group,checks,observed,coords,batch_start,batch_finish):
    # Pure cross-domain shape. Final live wrapper obtains each UTC and monotonic
    # sample from actual trusted same-process provider checks, never from payload.
    need(type(group) is int and 0<=group<2 and type(checks) is type(observed) is list and len(observed)==len(checks)==10 and type(coords) is list and len(coords)==4 and scope.u64_ns(batch_start) and scope.u64_ns(batch_finish) and batch_start<batch_finish,"exact expiry observation envelope")
    schedule=[("batch",-1),*(p for i in range(4) for p in (("arm",i),("finish",i))),("finish",-1)]
    last=-1
    for x,r,(stage,index) in zip(observed,checks,schedule):
        need(type(x) is type(r) is dict and set(x)=={"group","stage","index","monotonic_ns","utc_receipt_sha256"} and set(r)=={"group","stage","index","moment_ns","receipt"},"closed UTC and monotonic expiry records")
        need(type(x["group"]) is type(r["group"]) is int and x["group"]==r["group"]==group and type(x["index"]) is type(r["index"]) is int and x["index"]==r["index"]==index and type(x["stage"]) is type(r["stage"]) is str and x["stage"]==r["stage"]==stage,"exact typed fixed expiry group/index/stage")
        need(scope.u64_ns(r["moment_ns"]) and x["utc_receipt_sha256"]==sha(canonical(r)) and scope.u64_ns(x["monotonic_ns"]) and x["monotonic_ns"]>=last,"exact unsigned 64-bit UTC and monotonic receipt sequence")
        last=x["monotonic_ns"]
    need(observed[0]["monotonic_ns"]<=batch_start and observed[-1]["monotonic_ns"]>=batch_finish,"batch before/after expiry enclosure")
    for i,x in enumerate(coords):
        pre,post=observed[1+2*i],observed[2+2*i]
        need(type(x) is dict and scope.u64_ns(x["start_ns"]) and scope.u64_ns(x["finish_ns"]) and batch_start<=pre["monotonic_ns"]<=x["start_ns"]<x["finish_ns"]<=post["monotonic_ns"]<=batch_finish,"per-arm before/after expiry enclosure")
    return True

def pure_group_packet(group,ci,source_raw,provider_raw,benign_raw,raw_arms,role_ids,coords,pins,batch_start,batch_finish,expiry_checks,projection,expiry_observed):
    # Draft only. All documents supplied here are shapes; current trusted provider/root and live benign authority absent.
    stock=current_stock(group)
    need(type(pins["s2"]) is int and pins["s2"]==scope.s2_group(group),"exact external group S2 static pair")
    source=unique(source_raw);provider=unique(provider_raw);benign=unique(benign_raw)
    ci_pin=ci_shape(ci,source,group);source_pin=sha(source_raw);provider_pin=sha(provider_raw);benign_pin=sha(benign_raw)
    need(set(provider)=={"group","ci_sha256","source_sha256","static_zip","artifact_projection","current_stock_sha256","live_provider_raw_sha256","authority"} and set(benign)=={"group","ci_sha256","source_sha256","provider_sha256","normal_return","raw_members_sha256","completed_monotonic_ns","authority"} and provider["authority"] is benign["authority"] is False and provider["current_stock_sha256"]==stock["proof_sha256"] and digest(provider["live_provider_raw_sha256"]),"closed provider/benign shape, no actual authority")
    need(type(provider["group"]) is type(benign["group"]) is int and provider["group"]==benign["group"]==group and provider["ci_sha256"]==benign["ci_sha256"]==ci_pin and provider["source_sha256"]==benign["source_sha256"]==source_pin and benign["provider_sha256"]==provider_pin,"exact same-job source/provider/benign shape")
    need(benign["normal_return"] is True and benign["raw_members_sha256"] and digest(benign["raw_members_sha256"]) and scope.u64_ns(benign["completed_monotonic_ns"]) and scope.u64_ns(batch_start) and benign["completed_monotonic_ns"]<=batch_start,"same-job benign completion before group batch")
    need(len(raw_arms)==len(role_ids)==len(coords)==4 and canonical(provider["static_zip"])==canonical({k:pins["artifact"][k] for k in ("bytes","sha256")}) and canonical(provider["artifact_projection"])==canonical(projection),"exact one group and actual static/provider artifact shape")
    exp=expiry.validate_group_stages(group,expiry_checks,projection)
    need(bind_expiry_monotonic(group,expiry_checks,expiry_observed,coords,batch_start,batch_finish),"exact expiry observations in group monotonic bounds")
    arms=[];bindings=[]
    for i,(raw,mode,role_id) in enumerate(zip(raw_arms,scope.ORDER,role_ids)):
        # Sole admitted pure path: exact V2 observation through donor prework/kernel replay.
        result=offline.replay_pure_physical(raw,mode,group,role_id,pins)
        coord=coords[i]
        need(type(coord["group"]) is type(coord["index"]) is int and coord["group"]==group and coord["index"]==i and coord["ci"]==ci_pin and coord["source_sha256"]==source_pin and coord["provider_sha256"]==provider_pin and coord["same_job_benign_sha256"]==benign_pin,"coordinate bound to exact current group source/provider/benign")
        before=expiry_checks[1+2*i];after=expiry_checks[2+2*i]
        bind=raw_arm_binding(group,i,mode,raw,role_id,result,pins,ci_pin,source_pin,provider_pin,benign_pin,sha(canonical({"utc":before,"monotonic":expiry_observed[1+2*i]})),sha(canonical({"utc":after,"monotonic":expiry_observed[2+2*i]})))
        bindings.append(bind);arms.append(result)
    need(validate_fresh_binding_shapes(bindings),"exact fresh binding identities")
    envelope=admission.validate_sequence(group,coords,arms,batch_start,batch_finish)
    qualifier,oracle,expected,timing=observation.exact_inputs()
    qualification=decision.model(group,arms,envelope["batch_ns"],qualifier,oracle,expected,timing)
    return {"kind":"PURE_ACTUAL_BINDING_PRE_DRAFT_ONLY","group":group,"source_sha256":source_pin,"provider_sha256":provider_pin,"same_job_benign_sha256":benign_pin,"expiry":exp,"envelope":envelope,"bindings":bindings,"qualification":qualification,"native_authority":False,"performance_claim":False}
def pure_group_zip_packet(group,raw_zip,expected_archive_pin,exact_members,artifact_cap,pins):
    # One closed raw entry; no alternate parsed-arm path or caller-supplied numerical receiver.
    members=bounded_group_receipt_zip_shape(raw_zip,expected_archive_pin,exact_members,artifact_cap)
    co=unique(members["group-coordinates.json"]);ex=unique(members["group-expiry.json"])
    need(set(co)=={"group","ci","batch_start_ns","batch_finish_ns","coords"} and type(co["group"]) is int and co["group"]==group and set(ex)=={"group","checks","artifact_projection","monotonic_observed"} and type(ex["group"]) is int and ex["group"]==group,"exact closed group coordinate/expiry documents")
    raw_arms=[];role_ids=[]
    for i in range(4):
        p=f"arm-{i}/"
        raw_arms.append({n:members[p+n] for n in RAW_NAMES})
        role_ids.append(unique(members[p+"role-identity.json"]))
    result=pure_group_packet(group,co["ci"],members["group-source.json"],members["group-provider.json"],members["group-benign.json"],raw_arms,role_ids,co["coords"],pins,co["batch_start_ns"],co["batch_finish_ns"],ex["checks"],ex["artifact_projection"],ex["monotonic_observed"])
    for i,x in enumerate(result["bindings"]):need(members[f"arm-{i}/arm-binding.json"]==canonical(x),"exact recomputed arm binding raw bytes")
    need(members["group-summary.json"]==canonical(result),"exact recomputed closed group summary")
    return result

def require_frozen_authority(*args,**kwargs):
    raise RuntimeError("HARD HOLD: exact final source, actual runtime stock binding, live provider, renewed same-job benign and explicit root group authority absent")
def run_actual_group(*args,**kwargs):
    return require_frozen_authority()
def verify_actual_group(*args,**kwargs):
    return require_frozen_authority()
def materialize_actual(*args,**kwargs):
    return require_frozen_authority()
def publish_or_merge(*args,**kwargs):
    return require_frozen_authority()
