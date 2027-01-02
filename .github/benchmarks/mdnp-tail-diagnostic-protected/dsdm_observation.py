"""Exact old/new ON raw diagnostic adapter; physical helpers inherited unchanged."""
import hashlib,json,math,re,struct
from pathlib import Path
import scope
READY=b"B1_WORKLOAD_READY_V1\n"
AS_SOFT=scope.AS_SOFT
RSS_MAX=scope.AGG_RSS_MAX
ROSTER=("T04_all_missing","C02_dense_changed","C03_sparse_known_absent")
SAMPLE=struct.Struct("<IQQIIBB")
PARENT_RECEIVER_SHA="211177468d79505691996017a5771022e3a06bf127371739b719c6f124669847"
PARENT_EXPECTED_SHA="e5fb7d2917678b97b135643711fd806a5398b8d94c2a56932ae32712621c44c8"
def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(v):return hashlib.sha256(v).hexdigest()
def exact_inputs():
    from dsdm_source_custody import exact_parent_inputs
    code=Path(__file__).resolve().parent
    folder=Path("/mdnp-tail-diagnostic") if code==Path("/bench-code") else code.parent/"mdnp-tail-diagnostic"
    return exact_parent_inputs(folder)
def receipt_with_inputs(stdout,stderr,mode,group,receiver,fixture):
    need(__debug__ and type(group) is int and group==0 and mode in scope.ROLES and stderr==b"","one fixed diagnostic group and zero stderr")
    need(type(fixture) is bytes and sha(fixture)==PARENT_EXPECTED_SHA,"immutable original fixture")
    result=receiver["parse"](stdout,fixture)
    need(set(result)=={"classes","clock_resolution_ns","accepted","samples","diagnostic_only","performance_claim"} and result["diagnostic_only"] is True and result["performance_claim"] is False and result["accepted"]==73728 and result["samples"]==3072,"exact diagnostic parser semantics")
    expected=[x for x in json.loads(fixture) if x["label"] in ROSTER]
    need(tuple(x["label"] for x in expected)==ROSTER,"exact ordered fixture subset")
    offset=len(READY);need(stdout.startswith(READY),"exact prework marker")
    def line():
        nonlocal offset
        end=stdout.find(b"\n",offset);need(end>=offset and end-offset<=512,"bounded validated diagnostic header")
        out=stdout[offset:end];offset=end+1;return out
    start=line().split(b" ");need(start[0]==b"MDNP_TAIL_DIAG_START" and len(start)==2 and int(start[1])==result["clock_resolution_ns"],"exact diagnostic clock resolution")
    rows=[]
    for x,c in zip(result["classes"],expected):
        h=line().split(b" ");need(len(h)==11 and h[0]==b"MDNP_TAIL_DIAG_CLASS" and h[1].decode("ascii")==c["label"]==x["label"],"exact ordered raw header")
        n,d,a,direct,wall=map(int,h[2:7]);need((n,d,a)==(c["count"],c["deleted"],c["inserted"]) and 0<direct<=wall<scope.BODY_NS and int(h[10])==1024,"exact bounded diagnostic clocks and work")
        need(h[7:10]==[c[k].encode("ascii") for k in ("seed_sha","final_sha","receipt_sha")],"exact original semantic fingerprints")
        end=offset+1024*SAMPLE.size;need(end<len(stdout) and stdout[end:end+1]==b"\n","exact 30-byte sample frame closure")
        sampled=list(SAMPLE.iter_unpack(stdout[offset:end]));offset=end+1
        # Every unsampled direct interval is positive too. No inference that
        # enclosing thread CPU must be below direct wall: probes bracket it.
        need(direct-sum(v[1] for v in sampled)>=n-1024,"positive unsampled direct-clock residual")
        top=sorted(sampled,key=lambda v:(v[1],v[0]))[-11:]
        top_rows=[{"ordinal":v[0],"stage_wall_ns":v[1],"enclosing_thread_cpu_ns":v[2],"off_cpu_lower_bound_ns":max(0,v[1]-v[2]),"voluntary_delta":v[3],"involuntary_delta":v[4]} for v in top]
        need([v["ordinal"] for v in top_rows]==x["top11_ordinal"] and sum(bool(v["voluntary_delta"] or v["involuntary_delta"]) for v in top_rows)==x["top11_switch_positive"],"exact raw top11 joint evidence")
        rows.append({**x,"deleted":d,"inserted":a,"direct_ns":direct,"wall_ns":wall,"seed_sha256":c["seed_sha"],"final_sha256":c["final_sha"],"receipt_sha256":c["receipt_sha"],"sample_ordinals_sha256":c["sample_sha"],"top11_joint":top_rows})
    need(line()==b"MDNP_TAIL_DIAG_TERMINAL 3" and offset==len(stdout),"complete diagnostic terminal and exact EOF")
    need(sum(x["accepted"] for x in rows)==73728 and sum(x["sample_count"] for x in rows)==3072,"closed diagnostic scope")
    return {"verified":True,"mode":mode,"group":group,"group_name":scope.GROUPS[group][0],"classes":rows,"accepted_attempts":73728,"samples":3072,"direct_class_sum_ns":sum(x["direct_ns"] for x in rows),"class_wall_sum_ns":sum(x["wall_ns"] for x in rows),"operation":"PRIVATE_MEMORYSESSION_STAGE_TAIL_DIAG","stdout_sha256":sha(stdout),"body_stdout_sha256":sha(stdout[len(READY):]),"prework_marker_sha256":sha(READY),"complete_DSDM_footer":True,"clock_resolution_ns":result["clock_resolution_ns"]}
def exact_receipt(stdout,stderr,mode,group):
    receiver,fixture=exact_inputs()
    return receipt_with_inputs(stdout,stderr,mode,group,receiver,fixture)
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
    # No self RSS counter in DSDM helper. Exact retained child RSS/HWM and aggregate peak from original kernel stop only.
    x=d["ptrace_exit_stop"]
    return memory_from_verified_exit(x["proc_status"],x["sample"]["rss"],d["peak_aggregate_rss"],x["child_vms"])
