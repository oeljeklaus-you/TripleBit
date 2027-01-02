"""Bounded old/new ON CPU/off-CPU diagnostic projection; never a performance gate."""
import scope
ROSTER=("T04_all_missing","C02_dense_changed","C03_sparse_known_absent")
def need(ok,why):
    if not ok:raise ValueError(why)
def model(group,arms,batch_ns,receiver,fixture):
    import json
    need(type(group) is int and group==0 and type(arms) is list and len(arms)==4 and tuple(a["mode"] for a in arms)==scope.ORDER and type(batch_ns) is int and 0<batch_ns<=scope.BATCH_NS,"one fixed protected ABBA diagnostic")
    expected=[x for x in json.loads(fixture) if x["label"] in ROSTER]
    need(tuple(c["label"] for c in expected)==ROSTER,"immutable original controls")
    summaries=[]
    for a in arms:
        need(type(a["group"]) is int and a["group"]==0 and type(a["body_upper_ns"]) is type(a["arm_ns"]) is int and 0<a["body_upper_ns"]<scope.BODY_NS and a["body_upper_ns"]<=a["arm_ns"]<scope.ARM_NS,"actual body/arm enclosing clock")
        rows=a["classes"];need(len(rows)==3 and tuple(x["label"] for x in rows)==ROSTER and sum(x["accepted"] for x in rows)==73728 and sum(x["sample_count"] for x in rows)==3072 and sum(x["wall_ns"] for x in rows)<=a["body_upper_ns"],"exact work and G-to-kernel-stop envelope")
        for x,c in zip(rows,expected):
            need((x["accepted"],x["deleted"],x["inserted"],x["sample_count"])==(c["count"],c["deleted"],c["inserted"],1024),"unchanged exact work")
            need(x["seed_sha256"]==c["seed_sha"] and x["final_sha256"]==c["final_sha"] and x["receipt_sha256"]==c["receipt_sha"] and x["sample_ordinals_sha256"]==c["sample_sha"],"exact semantic and sample digests")
            need(type(x["direct_ns"]) is type(x["wall_ns"]) is int and 0<x["direct_ns"]<=x["wall_ns"],"exact bounded enclosing class times")
            for k in ("stage_wall","enclosing_cpu","wall_minus_enclosing_cpu_lower"):
                q=x[k];need(set(q)=={"50","95","99"} and all(type(v) is int and v>=0 for v in q.values()) and q["50"]<=q["95"]<=q["99"],"typed nearest-rank diagnostic intervals")
            need(x["stage_wall"]["50"]>0 and len(x["top11_joint"])==11 and len(set(x["top11_ordinal"]))==11 and [v["ordinal"] for v in x["top11_joint"]]==x["top11_ordinal"],"exact top11 joint wall/CPU/switch evidence")
            for v in x["top11_joint"]:
                need(set(v)=={"ordinal","stage_wall_ns","enclosing_thread_cpu_ns","off_cpu_lower_bound_ns","voluntary_delta","involuntary_delta"} and all(type(z) is int and z>=0 for z in v.values()) and v["stage_wall_ns"]>0 and v["off_cpu_lower_bound_ns"]==max(0,v["stage_wall_ns"]-v["enclosing_thread_cpu_ns"]),"conservative off-CPU gap only")
        mem=a["memory"];need(set(mem)=={"retained_child_rss","whole_process_child_peak_hwm","stopped_child_vms","aggregate_at_stop","peak_aggregate_rss"} and all(type(v) is int and v>0 for v in mem.values()),"closed physical resource shape")
        need(mem["retained_child_rss"]<=mem["whole_process_child_peak_hwm"]<=scope.AS_SOFT and mem["retained_child_rss"]<=mem["stopped_child_vms"]<=scope.AS_SOFT and mem["retained_child_rss"]<=mem["aggregate_at_stop"]<=mem["peak_aggregate_rss"]<=scope.AGG_RSS_MAX,"original resource caps")
        need(type(a["clock_resolution_ns"]) is int and 0<a["clock_resolution_ns"]<1000000000,"exact per-arm clock resolution")
        summaries.append({"role":a["mode"],"clock_resolution_ns":a["clock_resolution_ns"],"classes":[{k:x[k] for k in ("label","stage_wall","enclosing_cpu","wall_minus_enclosing_cpu_lower","top11_joint","top11_switch_positive","top11_involuntary_positive","total_switch_positive","total_involuntary_positive")} for x in rows],"physical":mem})
    need(sum(a["arm_ns"] for a in arms)<=batch_ns,"sum of four disjoint arms inside original batch")
    pairs=[]
    for old_i,new_i in scope.PAIRS:
        old,new=summaries[old_i],summaries[new_i];need((old["role"],new["role"])==("old","new"),"exact chronological ABBA comparisons")
        classes=[]
        for x,y in zip(old["classes"],new["classes"]):
            need(x["label"]==y["label"],"same class")
            # Use integer delta pairs, not an unqualified throughput ratio.
            classes.append({"label":x["label"],"stage_wall_p99_ns":[x["stage_wall"]["99"],y["stage_wall"]["99"]],"enclosing_cpu_p99_ns":[x["enclosing_cpu"]["99"],y["enclosing_cpu"]["99"]],"gap_lower_p99_ns":[x["wall_minus_enclosing_cpu_lower"]["99"],y["wall_minus_enclosing_cpu_lower"]["99"]],"top11_switch_positive":[x["top11_switch_positive"],y["top11_switch_positive"]],"top11_involuntary_positive":[x["top11_involuntary_positive"],y["top11_involuntary_positive"]]})
        pairs.append({"old_arm":old_i,"new_arm":new_i,"classes":classes})
    return {"kind":"MDNP_OLD_NEW_ON_TAIL_DIAGNOSTIC_ONLY","group":0,"accepted":294912,"samples":12288,"arms":summaries,"adjacent_pairs":pairs,"native_authority":False,"performance_claim":False,"automatic_merge":False,"interpretation":"Thread CPU encloses direct stage, wall-minus-enclosing-CPU is a lower bound on off-CPU time; clock/probe and context-switch evidence are descriptive, not causal or unbiased throughput."}
def decide_actual(*args,**kwargs):
    raise RuntimeError("HARD HOLD: exact protected current source, provider and same-job benign authority required")
