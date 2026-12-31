"""Pure exact group/approval shape; actual authority unconditionally blocked."""
import re,json
import scope
def need(ok,why):
    if not ok:raise ValueError(why)
def canonical(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)
def digest(x):return type(x) is str and re.fullmatch(r"[0-9a-f]{64}",x) is not None
CURRENT_STOCK=None
CURRENT_PROVIDER=None
CURRENT_BENIGN=None
EXACT_RUNTIME_SOURCE=None
ROOT_GROUP_FIRST_REF_AUTHORITY=None
def require_frozen_authority():
    raise RuntimeError("HARD HOLD: current ordinary stock/live provider/renewed benign/exact root group approvals absent")
def validate_approval_shape(x,pins):
    keys={"kind","ci","group","index","mode","scope","role_elf","plan_sha256","source_set_sha256","provider_sha256","same_job_benign_sha256","attempt_once","argv","allocator","limits","native_capability","corpus","performance_claim"}
    need(type(x) is dict and set(x)==keys and x["kind"]=="dsdm-fixed-private-stage-runtime-approval-v1" and type(x["index"]) is int and 0<=x["index"]<4 and x["mode"]==scope.ORDER[x["index"]] and type(x["group"]) is int and 0<=x["group"]<4 and x["scope"]==scope.SCOPE,"fixed group and arm approval shape")
    role=pins["roles"][x["mode"]];need(type(role["mode"]) is int and role["mode"]==scope.COMPILE_MODE==1 and role["variant"]==x["mode"],"exact explicit ON selector role, not macro OFF")
    need(all(digest(x[k]) for k in ("plan_sha256","source_set_sha256","provider_sha256","same_job_benign_sha256")) and canonical(x["role_elf"])==canonical(role["elf"]),"actual static ELF pins")
    need(x["argv"]==[scope.group_argv(x["group"])] and x["attempt_once"] is True and x["allocator"]=="single-arena" and x["native_capability"] is x["corpus"] is x["performance_claim"] is False,"hard nonlaunchable exact fixed single group argv")
    need(canonical(x["limits"])==canonical({"as_soft":scope.AS_SOFT,"as_hard":scope.AS_HARD,"aggregate_rss":scope.AGG_RSS_MAX,"output":scope.OUTPUT_MAX,"scratch":scope.SCRATCH_MAX,"body_seconds":175,"cleanup_seconds":5,"batch_seconds":720,"postexec_fds":[0,1,2]}),"unchanged original synthetic caps")
    return {"shape_only":True,"native_authority":False}
def verify_actual_approval(*args,**kwargs):
    return require_frozen_authority()
def validate_sequence(group,coords,arms,batch_start,batch_finish):
    need(type(group) is int and 0<=group<4 and type(coords) is type(arms) is list and len(coords)==len(arms)==4 and scope.u64_ns(batch_start) and scope.u64_ns(batch_finish) and batch_start<batch_finish and batch_finish-batch_start<=scope.BATCH_NS,"one independently enclosed same-host ABBA group")
    last=batch_start;identity=None;seen=set()
    keys={"group","index","mode","ci","source_sha256","provider_sha256","same_job_benign_sha256","start_ns","finish_ns","normal_return_sha256","terminal_sha256","stdout_sha256"}
    for i,(x,a) in enumerate(zip(coords,arms)):
        need(set(x)==keys and type(x["index"]) is type(x["group"]) is int and x["index"]==i and x["group"]==group and x["mode"]==scope.ORDER[i]==a["mode"] and type(a["group"]) is int and a["group"]==group and all(digest(x[k]) for k in ("source_sha256","provider_sha256","same_job_benign_sha256","normal_return_sha256","terminal_sha256","stdout_sha256")),"exact group arm coordinates")
        ids=(x["ci"],x["source_sha256"],x["provider_sha256"],x["same_job_benign_sha256"])
        if identity is None:identity=ids
        need(identity==ids,"same group job/source/provider/benign")
        need(scope.u64_ns(x["start_ns"]) and scope.u64_ns(x["finish_ns"]) and last<=x["start_ns"]<x["finish_ns"]<=batch_finish and x["finish_ns"]-x["start_ns"]<scope.ARM_NS,"absolute nonoverlapping outer arm deadlines")
        need(scope.u64_ns(a["body_upper_ns"]) and scope.u64_ns(a["arm_ns"]) and 0<a["body_upper_ns"]<=a["arm_ns"]<=x["finish_ns"]-x["start_ns"] and a["body_upper_ns"]<scope.BODY_NS and all(x[k]==a[k] for k in ("normal_return_sha256","terminal_sha256","stdout_sha256")),"cross-bind exact raw returned arm and enclosing clock")
        need(x["normal_return_sha256"] not in seen,"distinct actual outer return receipts in model");seen.add(x["normal_return_sha256"]);last=x["finish_ns"]
    return {"shape_only":True,"native_authority":False,"group":group,"batch_ns":batch_finish-batch_start}
