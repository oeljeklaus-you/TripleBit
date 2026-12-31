"""Pure Posting frame/memory adapter. Never launches or grants authority."""
import hashlib,re,math
import verify_performance as verifier
import posting_receipt_model as model
READY=model.READY
ORDER=model.ORDER
AS_SOFT=model.AS_SOFT
RSS_MAX=model.AGG_RSS_MAX
need=model.need
def sha(v):return hashlib.sha256(v).hexdigest()
def exact_receipt(stdout,stderr,mode,group):
    need(__debug__ and type(group) is int and group==0 and mode in ORDER,"exact fixed role/group")
    v=model._decode_guarded(stdout,stderr,0,verifier)
    rows=v["classes"]
    need(sum(x["accepted"] for x in rows)==35840 and sum(x["sample_count"] for x in rows)==5000,"exact attempts and raw samples")
    return {"verified":True,"mode":mode,"group":group,"classes":rows,"accepted_attempts":35840,"direct_class_sum_ns":sum(x["direct_ns"] for x in rows),"class_wall_sum_ns":sum(x["class_wall_ns"] for x in rows),"operation":"PRIVATE_SERIAL_STAGE","stdout_sha256":sha(stdout),"body_stdout_sha256":sha(stdout[len(READY):]),"prework_marker_sha256":sha(READY),"complete_stage_footer":True}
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
def summarize(arms,batch_ns):
    need(type(arms) is list and tuple(x["mode"] for x in arms)==ORDER,"exact externally admitted role sequence")
    adapted=[]
    for a in arms:
        need(a["group"]==0 and a["operation"]=="PRIVATE_SERIAL_STAGE" and a["accepted_attempts"]==35840 and a["complete_stage_footer"] is True and a["verified"] is True,"exact fixed private stage receipt")
        need(a["direct_class_sum_ns"]==sum(x["direct_ns"] for x in a["classes"]) and a["class_wall_sum_ns"]==sum(x["class_wall_ns"] for x in a["classes"]) and sum(x["accepted"] for x in a["classes"])==35840,"exact work and clocks")
        mem=a["memory"]
        adapted.append({"role":a["mode"],"classes":a["classes"],"arm_ns":int(a["controller_elapsed_s"]*1000000000),"body_upper_ns":a["body_upper_ns"],"retained_rss":mem["retained_child_rss"],"child_hwm":mem["whole_process_child_peak_hwm"],"aggregate_peak":mem["peak_aggregate_rss"]})
    return model._decision_model(adapted,batch_ns)
