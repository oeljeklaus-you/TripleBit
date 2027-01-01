"""Pure bounded receipt replay shape. No process, file, provider, or launcher operation.
Future actual wrapper must bind source, current stock/live authority, same-job benign raw,
exact private ELF inode/custody, and externally observed normal return before using this.
This hard draft cannot authenticate any runtime evidence.
"""
import hashlib,json,math,stat,os
import scope
import dsdm_observation as receipt
def need(ok,why):
    if not ok:raise ValueError(why)
def sha(b):return hashlib.sha256(b).hexdigest()
def unique(b):
    def pairs(xs):
        d={}
        for k,v in xs:need(k not in d,"duplicate JSON key");d[k]=v
        return d
    def finite(v):
        x=float(v);need(math.isfinite(x),"finite JSON number");return x
    def invalid(v):raise ValueError("nonfinite JSON number")
    return json.loads(b,object_pairs_hook=pairs,parse_float=finite,parse_constant=invalid)
def canonical(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()+b"\n"
def verify_candidate_shape(raw,mode,group):
    # This validates a pure receipt packet shape only, even when byte-consistent.
    # No positive actual verdict or capability operation can be issued.
    names={"terminal.json","completion.json","native.stdout","native.stderr","gate-status.partial","launcher-return.json","launcher.stdout","launcher.stderr"}
    need(type(raw) is dict and set(raw)==names and all(type(b) is bytes and len(b)<=scope.OUTPUT_MAX for b in raw.values()),"exact bounded raw closed shape")
    get=raw.__getitem__
    d=unique(get("terminal.json"));marker=unique(get("completion.json"));ret=unique(get("launcher-return.json"))
    need(d["final_event"]=="PASS_PENDING_COMPLETION_MARKER" and get("terminal.json")==canonical(d) and canonical(marker)==canonical({"kind":"new-guard-completion-candidate-v1","terminal_sha256":sha(get("terminal.json")),"completion_candidate":True}) and get("completion.json")==canonical(marker),"candidate is not launch or PASS authority")
    need(set(ret)=={"returncode","elapsed_s","stdout_sha256","stderr_sha256"} and type(ret["returncode"]) is int and ret["returncode"]==0 and type(ret["elapsed_s"]) in (float,int) and math.isfinite(ret["elapsed_s"]) and 0<ret["elapsed_s"]<180 and get("launcher.stderr")==b"" and ret["stdout_sha256"]==sha(get("launcher.stdout")) and ret["stderr_sha256"]==sha(b""),"external return raw shape only")
    need(canonical(unique(get("launcher.stdout")))==canonical({**d,"final_event":"PASS"}),"exact returned positive versus candidate raw")
    stdout,stderr,status=(get(n) for n in ("native.stdout","native.stderr","gate-status.partial"))
    need(stderr==status==b"" and len(stdout)<=scope.NATIVE_OUTPUT_MAX and type(d["stdout_bytes"]) is int and len(stdout)==d["stdout_bytes"] and type(d["stderr_bytes"]) is int and d["stderr_bytes"]==0 and sha(stdout)==d["stdout_sha256"] and sha(stderr)==d["stderr_sha256"] and sha(status)==d["gate_status_sha256"],"exact raw output and guard hash shape")
    r=receipt.exact_receipt(stdout,stderr,mode,group)
    need(canonical(r)==canonical(d["result"]) and d["scope"]==scope.SCOPE and type(d["exitcode"]) is int and d["exitcode"]==0 and d["child_reaped"] is True and d["cleanup_errors"]==d["remaining_owned_children"]==[],"exact result shape, no actual physical authority")
    pre=d["positive_preexec"];ex=d["positive_exec"];need(set(ex["observed_fds"])==set(ex["expected_fds"])=={"0","1","2"} and ex["observed_fds"]==ex["expected_fds"] and len(pre["observed_fds"])==6 and "198" not in pre["observed_fds"],"exact synthetic FD inventory, no FD198")
    body=receipt.enclosing_ns(d,r);need(body<=int(ret["elapsed_s"]*1000000000),"enclosing clock shape")
    return {"kind":"PURE_MODEL_SHAPE_ONLY","body_upper_ns":body,"mode":mode,"group":group,"accepted_attempts":r["accepted_attempts"],"native_authority":False,"performance_claim":False}
def replay_pure_physical(raw,mode,group,role_identity,role_pins):
    # Exact donor physical validators remain pure when fed a received packet.
    # This is replay-only: the real caller must authenticate the same-job
    # provenance, private executable custody and externally observed return.
    import prework_guard as prior
    import dsdm_kernel_exit_observer as kernel
    shape=verify_candidate_shape(raw,mode,group)
    d=unique(raw["terminal.json"]);ret=unique(raw["launcher-return.json"])
    stdout,stderr,status=(raw[n] for n in ("native.stdout","native.stderr","gate-status.partial"))
    actual=unique(raw["launcher.stdout"])
    need(prior.validate_completion(actual,raw["terminal.json"],raw["completion.json"],stdout,stderr,status,ret["elapsed_s"])==d and kernel.verify(d,stdout,stderr,status) is True,"pure recheck exact inherited prework and DSDM kernel-stop proof")
    need(set(role_identity)=={"dev","ino","bytes","sha256","mode","before_sha256","after_sha256"} and type(role_identity["dev"]) is type(role_identity["ino"]) is int and role_identity["dev"]>=0 and role_identity["ino"]>0 and role_identity["mode"]==mode,"exact role custody record shape")
    expected=role_pins["roles"][mode]["elf"]
    need(type(role_identity["bytes"]) is int and {k:role_identity[k] for k in ("bytes","sha256")}==expected and role_identity["before_sha256"]==role_identity["after_sha256"]==expected["sha256"] and canonical(d["positive_exec"]["actual_exe"])==canonical([role_identity["dev"],role_identity["ino"]]),"exact actual role bytes/inode shape")
    need(d["positive_exec"]["expected_fds"]==d["positive_exec"]["observed_fds"] and set(d["positive_exec"]["expected_fds"])=={"0","1","2"},"no corpus FD capability")
    result=d["result"]
    mem=receipt.verified_memory(d,result)
    return {"kind":"PURE_PHYSICAL_REPLAY_ONLY_NOT_ACTUAL_AUTHORIZED","mode":mode,"group":group,"classes":result["classes"],"body_upper_ns":shape["body_upper_ns"],"arm_ns":int(ret["elapsed_s"]*1000000000),"memory":mem,"normal_return_sha256":sha(raw["launcher-return.json"]),"terminal_sha256":sha(raw["terminal.json"]),"stdout_sha256":sha(stdout),"native_authority":False,"performance_claim":False}
def verify_actual(*args,**kwargs):
    raise ValueError("HARD HOLD: actual normal return, inode, current live provider, same-job benign and dual full kernel proof not authorized")
