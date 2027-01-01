"""ECAW primary17 fixed resident query receipt and original G-to-kernel memory projection. Pure, no authority."""
import hashlib,math,re
from pathlib import Path
import scope
READY=b"B1_WORKLOAD_READY_V1\n"
AS_SOFT=scope.AS_SOFT
RSS_MAX=scope.AGG_RSS_MAX
def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(v):return hashlib.sha256(v).hexdigest()
PARENT_RECEIVER_SHA="7a83dff478010f38d046c43fe27517b3339461e7783903ea513e6b97307e0e60"
PARENT_EXPECTED_SHA="a90d676a56e9c63489904ba12db904c6a7495927ffce3fe3ca6991615429889e"
def exact_parent_folder(code):
    need(type(code) is type(Path("/")) and code.is_absolute(),"exact absolute code root")
    if code==Path("/bench-code"):
        return Path("/ecaw-clean-performance")
    need(code.name=="ecaw-clean-query-protected" and code.parent.name=="benchmarks" and code.parent.parent.name==".github","exact actual repository BHES code root")
    return code.parent/"ecaw-clean-performance"
def exact_inputs():
    from dsdm_source_custody import exact_parent_inputs
    code=Path(__file__).resolve(strict=True).parent
    folder=exact_parent_folder(code)
    need(folder.resolve(strict=True)==folder,"exact real parent source path")
    return exact_parent_inputs(folder)
def receipt_with_inputs(stdout,stderr,mode,group,receiver,expected,projected):
    need(__debug__ and type(group) is int and 0<=group<4 and mode in scope.ROLES and type(stdout) is bytes and type(stderr) is bytes and stderr==b"","fixed BHES query mode/group and zero stderr")
    r=receiver["parse"](stdout,expected,projected,group);rows=r["classes"];name,classes,attempts,samples=scope.GROUPS[group]
    fixed=receiver["expected"](expected,projected);cert=[c for c in fixed["classes"] if c["group"]==group]
    need(type(r["group"]) is int and r["group"]==group and len(rows)==classes==len(cert) and sum(x["calls"] for x in rows)==attempts and samples==len(rows)*1024 and type(r["all_adequate"]) is bool and r["all_adequate"] is all(x["adequate"] for x in rows),"exact fixed query work, sample inventory and adequacy")
    for x,c in zip(rows,cert):
        need((x["id"],x["label"],x["gate"],x["rows"],x["calls"],x["total_rows"])==(c["id"],c["label"],c["gate"],c["rows"],c["n"],c["rows"]*c["n"]),"exact query ordinal/shape/rows")
        x["sample_count"]=1024
        for k in ("data_sha256","query_sha256","ordered_sha256","bag_sha256","sample_sha256"):
            x["fixture_"+k]=c[k]
    return {"verified":True,"mode":mode,"group":group,"group_name":name,"classes":rows,"timed_queries":attempts,"samples":samples,"direct_class_sum_ns":sum(x["direct_ns"] for x in rows),"class_wall_sum_ns":sum(x["wall_ns"] for x in rows),"operation":"RESIDENT_STORE_QUERY","stdout_sha256":sha(stdout),"body_stdout_sha256":sha(stdout[len(READY):]),"prework_marker_sha256":sha(READY),"complete_BHES_footer":True}
def exact_receipt(stdout,stderr,mode,group):
    receiver,expected,projected=exact_inputs()
    return receipt_with_inputs(stdout,stderr,mode,group,receiver,expected,projected)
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
    # grant logged immediately after sole G write; actual helper cannot run
    # until its second read sees EOF, so this time is a conservative start.
    a=d["positive_prework"]["grant_elapsed_s"];b=d["ptrace_exit_stop"]["wait_elapsed_s"]
    need(type(a) in (int,float) and type(b) in (int,float) and math.isfinite(a) and math.isfinite(b) and 0<a<b<175,"actual G-to-kernel-stop bounds")
    ns=int((b-a)*1000000000)
    need(0<result["direct_class_sum_ns"]<=result["class_wall_sum_ns"]<=ns,"exact measured summed direct/class wall enclosed by G-to-kernel-stop")
    return ns

def verified_memory(d,result):
    # No self RSS counter in BHES helper. Exact retained child RSS/HWM and aggregate peak from original kernel stop only.
    x=d["ptrace_exit_stop"]
    return memory_from_verified_exit(x["proc_status"],x["sample"]["rss"],d["peak_aggregate_rss"],x["child_vms"])
