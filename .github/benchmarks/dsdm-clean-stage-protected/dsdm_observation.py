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
PARENT_RECEIVER_SHA="83580bce6cde03a49f3932d91cbd1928922af3f97fa78a84b6a505c87c731b7f"
PARENT_EXPECTED_SHA="73d1c9de4a545c247b2c92da5b3d1f707b311654583867e68c5dec1ef4f50f43"
def exact_inputs():
    from dsdm_source_custody import exact_parent_inputs
    folder=Path(__file__).resolve().parent.parent/"dsdm-clean-performance"
    return exact_parent_inputs(folder)
def validate_positive_clock_residual(raw,rows,group):
    # The immutable native helper uses ns() (>0) for every direct call and
    # samples 1024 complete nested direct/full intervals at fixed ordinals.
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
        need((N,d,a,direct,wall)==(x["accepted"],x["deleted"],x["inserted"],x["direct_ns"],x["wall_ns"]) and N>=1024 and x["sample_count"]==1024,"exact re-read work and clocks")
        offset=end+1;stop=offset+1024*22
        need(stop<len(raw) and raw[stop:stop+1]==b"\n","exact validated binary frame")
        sampled_direct=sampled_full=0
        for _,dn,fn,_,_ in struct.iter_unpack("<IQQBB",raw[offset:stop]):
            need(0<dn<=fn,"positive nested recorded samples")
            sampled_direct+=dn;sampled_full+=fn
        unsampled=N-1024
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
    need(__debug__ and type(group) is int and 0<=group<4 and mode in scope.ROLES and stderr==b"","fixed DSDM mode/group and zero stderr")
    wire=scope.wire_group(group)
    r=receiver["parse"](stdout,expected,wire);rows=r["classes"];name,classes,attempts,samples=scope.GROUPS[group]
    need(validate_positive_clock_residual(stdout,rows,wire),"exact necessary native clock residual bounds")
    need(type(expected["groups"][wire]["group"]) is int and expected["groups"][wire]["group"]==wire and len(rows)==classes and sum(x["accepted"] for x in rows)==attempts and sum(x["sample_count"] for x in rows)==samples,"exact group accepted work and sample counts")
    # Parent receiver verifies all seed/final/ordered request receipt hashes and each typed sampled receipt.
    # Bind semantic fields from the exact immutable fixture without changing measured clocks.
    for x,c in zip(rows,expected["groups"][wire]["classes"]):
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
