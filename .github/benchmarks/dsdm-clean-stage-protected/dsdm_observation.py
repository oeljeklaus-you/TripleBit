"""Pure MDNP qualification-only semantic and enclosing physical receipt.
Only inherited bounded read-only parent source adapter; no launcher or native authority.
"""
import hashlib,json,math,re,types
import scope
from pathlib import Path
READY=b"B1_WORKLOAD_READY_V1\n"
AS_SOFT=scope.AS_SOFT
RSS_MAX=scope.AGG_RSS_MAX
SOURCE_PINS=json.loads("{\"fixture_oracle.py\":\"d6e4fd6bdd0bd833b78e69d63fec6c1d3bfb856c6ba18618f59667c90cb7c2c4\",\"EXPECTED-FIXTURES.json\":\"e5fb7d2917678b97b135643711fd806a5398b8d94c2a56932ae32712621c44c8\",\"receive_performance.py\":\"cb054268ca836b64f14da64d755c7c30965ccb326dc80a7e39c83b812e96471a\",\"qualification_receiver.py\":\"f7e4161f8763a51a78d05c8c6f46a6f4efe8409495fd80ff292d6e9783ab15da\"}")
def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(v):return hashlib.sha256(v).hexdigest()
def load_exact_inputs(raw_sources):
    need(type(raw_sources) is dict and set(raw_sources)==set(SOURCE_PINS),"exact four inherited qualifier source inputs")
    need(all(type(raw_sources[n]) is bytes and 0<len(raw_sources[n])<=65536 and sha(raw_sources[n])==p for n,p in SOURCE_PINS.items()),"exact independently frozen source bytes")
    modules={}
    for n in ("fixture_oracle.py","receive_performance.py","qualification_receiver.py"):
        m=types.ModuleType(n[:-3]);exec(compile(raw_sources[n],n,"exec"),m.__dict__);modules[n]=m
    expected=json.loads(raw_sources["EXPECTED-FIXTURES.json"])
    need(expected==modules["fixture_oracle.py"].specs(),"exact independent original20 fixture oracle")
    return modules["qualification_receiver.py"],modules["fixture_oracle.py"],expected,modules["receive_performance.py"]
def receipt_with_inputs(stdout,stderr,mode,group,qualifier,oracle,expected,timing):
    need(__debug__ and type(group) is int and group in (0,1) and type(mode) is str and mode in scope.ROLES and type(stdout) is bytes and 0<len(stdout)<=scope.OUTPUT_MAX and stderr==b"","exact qualification state/role bounded stdout zero stderr")
    parsed=qualifier.parse(stdout,oracle,expected,timing,scope.s2_group(group),scope.ROLES.index(mode))
    need(parsed["qualification_only"] is True and parsed["performance_claim"] is False and parsed["classes"]==20 and parsed["stages"]==40 and parsed["original_controls"]==10,"exact original qualification closure no timing")
    return {"verified":True,"mode":mode,"group":group,"s2":scope.s2_group(group),"qualification_only":True,"performance_claim":False,"timing_executed":False,"classes":20,"accepted_stages":40,"original_controls":10,"stdout_sha256":sha(stdout),"body_stdout_sha256":sha(stdout[len(READY):]),"prework_marker_sha256":sha(READY),"raw":parsed}
def exact_inputs():
    from dsdm_source_custody import exact_qualification_inputs
    code=Path(__file__).resolve().parent
    folder=Path("/dsdm-clean-performance") if code==Path("/bench-code") else code.parent/"mdnp-clean-performance"
    return load_exact_inputs(exact_qualification_inputs(folder))
def exact_receipt(stdout,stderr,mode,group):
    return receipt_with_inputs(stdout,stderr,mode,group,*exact_inputs())
def memory_from_verified_exit(raw_status,aggregate_at_stop,peak_aggregate,child_vms):
    """Only after exact independent kernel-stop identity verifier succeeds.
    Raw Linux proc status belongs to exact normal-exit child, not supervisor.
    No process inspection/actions or grants here.
    """
    need(type(raw_status) is str and raw_status.isascii() and 0<len(raw_status)<=65536,'bounded exact raw child status')
    def kb(key):
        # Collect every exact named row first, including malformed/zero rows.
        # Parsing only matching positives would silently hide duplicate errors.
        fields=[line for line in raw_status.splitlines() if line.startswith(key+':')]
        need(len(fields)==1,'unique named '+key)
        tokens=fields[0].split()
        need(len(tokens)==3 and tokens[0]==key+':' and tokens[2]=='kB' and re.fullmatch(r'[1-9][0-9]*',tokens[1]) is not None,'canonical positive kB '+key)
        return int(tokens[1])*1024
    rss,hwm,vms=kb('VmRSS'),kb('VmHWM'),kb('VmSize')
    need(type(child_vms) is int and child_vms==vms and 0<rss<=hwm<=AS_SOFT and rss<=vms<=AS_SOFT,'exact stopped child memory within original AS bound')
    need(type(aggregate_at_stop) is type(peak_aggregate) is int and rss<=aggregate_at_stop<=peak_aggregate<=RSS_MAX,'original aggregate resource cap and stop cross-check')
    return {'retained_child_rss':rss,'whole_process_child_peak_hwm':hwm,'stopped_child_vms':vms,'aggregate_at_stop':aggregate_at_stop,'peak_aggregate_rss':peak_aggregate}


def enclosing_ns(d,result):
    # The original G-to-normal-kernel-stop limit is physical only;
    # no measured class clocks exist in the untimed qualifier.
    a=d["positive_prework"]["grant_elapsed_s"];b=d["ptrace_exit_stop"]["wait_elapsed_s"]
    need(type(a) in (int,float) and type(b) in (int,float) and math.isfinite(a) and math.isfinite(b) and 0<a<b<175,"actual G-to-kernel-stop bounds")
    ns=int((b-a)*1000000000)
    need(ns>0 and result["verified"] is result["qualification_only"] is True and result["timing_executed"] is result["performance_claim"] is False,"physical enclosing only; no performance samples")
    return ns

def verified_memory(d,result):
    # No self RSS counter in DSDM helper. Exact retained child RSS/HWM and aggregate peak from original kernel stop only.
    x=d["ptrace_exit_stop"]
    return memory_from_verified_exit(x["proc_status"],x["sample"]["rss"],d["peak_aggregate_rss"],x["child_vms"])

