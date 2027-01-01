"""Pure DSDM raw receiver and enclosing memory/clock projection; no native authority."""
import hashlib,importlib.util,json,math,re,struct,sys
from pathlib import Path
import scope
READY=b"B1_WORKLOAD_READY_V1\n"
AS_SOFT=scope.AS_SOFT
RSS_MAX=scope.AGG_RSS_MAX
def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(v):return hashlib.sha256(v).hexdigest()
PARENT_RECEIVER_SHA="e2b13de49fefd51bc78185862cdc663eda9ae8b59aa8582da32779fa77f351e8"
PARENT_EXPECTED_SHA="30a447c8c272c72509df2a8b7ff496c18189ce944ff99ec003c74c66287c8cbe"
def parent_input_folder(code_file):
    code=Path(code_file).parent
    if code==Path("/bench-code"):
        return Path("/b1-w-clean-performance")
    need(code.name=="b1-w-clean-protected" and code.parent.name=="benchmarks" and code.parent.parent.name==".github","exact host sibling or container fixed parent source")
    return code.parent/"b1-w-clean-performance"
def exact_inputs():
    from dsdm_source_custody import exact_parent_inputs
    return exact_parent_inputs(parent_input_folder(Path(__file__).resolve(strict=True)))
def validate_positive_clock_residual(raw,rows,group):
    # The immutable native helper uses ns() (>0) for every direct call and
    # samples 512 complete nested direct/full intervals at fixed ordinals.
    # Parent parsing already validates all syntax, ordinals and receipts.
    # Re-read only the exact accepted headers and sample blocks to establish
    # necessary integer bounds that its receiver did not previously enforce.
    offset=len(READY);max_u64=(1<<64)-1
    for x in rows:
        end=raw.find(b"\n",offset)
        need(end>=offset and end-offset<=1024,"bounded exact validated header")
        t=raw[offset:end].decode("ascii","strict").split(" ")
        need(len(t)==11 and t[:2]==["DSDM_CLASS",x["label"]],"validated exact class label")
        vals=t[2:7]
        need(all(0<len(v)<=20 and v.isascii() and v.isdecimal() and str(int(v))==v and int(v)<=max_u64 for v in vals),"canonical uint64 header fields")
        N,d,a,direct,wall=map(int,vals)
        need((N,d,a,direct,wall)==(x["accepted"],x["deleted"],x["inserted"],x["direct_ns"],x["wall_ns"]) and N>=512 and x["sample_count"]==512,"exact re-read work and clocks")
        offset=end+1;stop=offset+512*22
        need(stop<len(raw) and raw[stop:stop+1]==b"\n","exact validated binary frame")
        sampled_direct=sampled_full=0
        for _,dn,fn,_,_ in struct.iter_unpack("<IQQBB",raw[offset:stop]):
            need(0<dn<=fn,"positive nested recorded samples")
            sampled_direct+=dn;sampled_full+=fn
        unsampled=N-512
        residual=direct-sampled_direct
        need(residual>=unsampled and (unsampled!=0 or residual==0),"each unsampled direct call positive; all-sampled direct sum exact")
        # Every sampled full interval and every unsampled direct interval
        # is disjoint within the enclosing class wall. Stronger than just
        # comparing each independently with wall.
        need(wall>=sampled_full+residual,"wall encloses sampled full plus unsampled direct")
        offset=stop+1
    need(raw[offset:]==f"DSDM_CLEAN_STAGE_TERMINAL {group} {len(rows)}\n".encode(),"validated terminal follows exact sample inventory")
    return True
def receipt_with_inputs(stdout,stderr,mode,group,receiver,expected):
    need(__debug__ and type(group) is int and 0<=group<2 and mode in scope.ROLES and stderr==b"","fixed DSDM mode/group and zero stderr")
    r=receiver["parse"](stdout,expected,group);rows=r["classes"];name,classes,attempts,samples=scope.GROUPS[group]
    need(validate_positive_clock_residual(stdout,rows,group),"exact necessary native clock residual bounds")
    need(expected["groups"][group]["name"]==name and len(rows)==classes and sum(x["accepted"] for x in rows)==attempts and sum(x["sample_count"] for x in rows)==samples,"exact group accepted work and sample counts")
    labels=(("W1","W2","W3","W4"),("W5","W6","W7","W8"))
    need(type(expected["groups"][group]["group"]) is int and expected["groups"][group]["group"]==group and [x["label"] for x in rows]==list(labels[group]) and all(type(x["label"]) is str and x["target"] is (x["label"] in ("W1","W2","W3")) for x in rows),"exact independent typed frozen W targets and controls")
    # Parent receiver verifies all seed/final/ordered request receipt hashes and each typed sampled receipt.
    # Bind semantic fields from the exact immutable fixture without changing measured clocks.
    for x,c in zip(rows,expected["groups"][group]["classes"]):
        need((x["label"],x["accepted"],x["deleted"],x["inserted"])==(c["label"],c["attempts"],c["deleted"],c["inserted"]),"exact semantic work")
        x["seed_sha256"]=c["seed"]["sha256"];x["final_sha256"]=c["final"]["sha256"];x["receipt_sha256"]=c["ordered_request_receipt_sha256"];x["sample_ordinals_sha256"]=c["sample_ordinals_sha256"]
    return {"verified":True,"mode":mode,"group":group,"group_name":name,"classes":rows,"accepted_attempts":attempts,"samples":samples,"direct_class_sum_ns":sum(x["direct_ns"] for x in rows),"class_wall_sum_ns":sum(x["wall_ns"] for x in rows),"operation":"PRIVATE_MEMORYSESSION_STAGE","stdout_sha256":sha(stdout),"body_stdout_sha256":sha(stdout[len(READY):]),"prework_marker_sha256":sha(READY),"complete_DSDM_footer":True}
def exact_receipt(stdout,stderr,mode,group):
    receiver,expected=exact_inputs()
    return receipt_with_inputs(stdout,stderr,mode,group,receiver,expected)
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
