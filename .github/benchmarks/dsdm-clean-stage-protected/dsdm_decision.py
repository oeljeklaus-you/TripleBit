"""Numerical DSDM independent group model. Never grants performance authority."""
from fractions import Fraction
import scope
def need(ok,why):
    if not ok:raise ValueError(why)
def decide_tiny(arms,physical):
    # Immutable parent receiver target flag is kept as historical wire metadata.
    # Isolated tiny selector targets only C04 and C10. All other old classes
    # are controls for this experiment, including historical T01-T08.
    need(type(arms) is type(physical) is list and len(arms)==len(physical)==4 and len({a["group"] for a in arms})==1,"one fixed original group")
    need(tuple(p["role"] for p in physical)==scope.ORDER and all(p["verified"] is True for p in physical),"independent exact both-ON physical gate")
    labels=[r["label"] for r in arms[0]["classes"]]
    need(all([r["label"] for r in a["classes"]]==labels for a in arms),"matched class inventory")
    targets={"C04_tiny_changed_n2","C10_tiny_noop_n2"}
    if not all(r["adequate"] is True for a in arms for r in a["classes"]):
        return {"status":"HOLD_UNDERFLOOR","ratios":None,"underfloor":[[i,r["label"]] for i,a in enumerate(arms) for r in a["classes"] if not r["adequate"]],"tiny_p99_rescue":"HOLD_UNDERFLOOR","all_holdouts_required_for_rescue":True}
    failures=[];rescue_failures=[];ratios=[]
    for o,n in scope.PAIRS:
        for a,b in zip(arms[o]["classes"],arms[n]["classes"]):
            need((a["accepted"],a["deleted"],a["inserted"])==(b["accepted"],b["deleted"],b["inserted"]),"matched exact work")
            target=a["label"] in targets
            rr={"pair":[o,n],"label":a["label"],"isolated_tiny_target":target,"historical_parent_target":a["target"],"qps":{},"latency":{}}
            for clk,lat in (("direct_ns","direct_latency"),("wall_ns","full_latency")):
                aa,bb=a[clk],b[clk];rr["qps"][clk]=[aa,bb]
                if 100*aa<95*bb or (target and 100*aa<110*bb):failures.append([o,n,a["label"],clk,"qps"])
                rr["latency"][lat]={}
                for p in ("p50","p95","p99"):
                    u,v=a[lat][p],b[lat][p];rr["latency"][lat][p]=[v,u]
                    if p in ("p95","p99") and (100*v>105*u or (target and p=="p95" and 100*v>90*u)):failures.append([o,n,a["label"],lat,p])
                    if p=="p99" and target and 100*v>90*u:rescue_failures.append([o,n,a["label"],lat,p])
            ratios.append(rr)
        for key in ("child_retained_rss","child_peak_hwm","aggregate_peak_rss"):
            a,b=physical[o][key],physical[n][key]
            need(type(a) is type(b) is int and min(a,b)>0,"exact raw memory receipts")
            if 100*b>105*a:failures.append([o,n,key,"memory"])
    rescue=("NOT_APPLICABLE_NO_TINY_TARGET" if not targets.intersection(labels) else ("HOLD_TINY_P99_RESCUE" if rescue_failures or failures else "ORIGINAL_TINY_TARGETS_NUMERICAL_RESCUE_ONLY"))
    return {"status":"HOLD_REGRESSION" if failures else "NUMERICAL_PASS_ONLY","failures":failures,"ratios":ratios,"tiny_p99_rescue":rescue,"tiny_p99_rescue_failures":rescue_failures,"all_holdouts_required_for_rescue":True,"automatic_merge":False}
def model(group,arms,batch_ns,receiver,expected):
    need(type(group) is int and 0<=group<4 and type(arms) is list and len(arms)==4 and tuple(a["mode"] for a in arms)==scope.ORDER and type(batch_ns) is int and 0<batch_ns<=scope.BATCH_NS,"only one fixed ABBA group")
    name,count,attempts,samples=scope.GROUPS[group];ex=expected["groups"][group]
    need(ex["name"]==name and len(ex["classes"])==count,"fixed fixture group")
    parsed=[];physical=[]
    for a in arms:
        need(a["group"]==group and type(a["body_upper_ns"]) is type(a["arm_ns"]) is int and 0<a["body_upper_ns"]<scope.BODY_NS and a["body_upper_ns"]<=a["arm_ns"]<scope.ARM_NS,"actual body enclosing shape")
        rows=a["classes"];need(len(rows)==count and sum(x["accepted"] for x in rows)==attempts and sum(x["sample_count"] for x in rows)==samples and sum(x["wall_ns"] for x in rows)<=a["body_upper_ns"],"exact work and G-to-kernel stop enclosing")
        for x,c in zip(rows,ex["classes"]):
            need((x["label"],x["accepted"],x["deleted"],x["inserted"],x["sample_count"])==(c["label"],c["attempts"],c["deleted"],c["inserted"],1024),"exact accepted work, typed receipt and fixed samples")
            need(x["seed_sha256"]==c["seed"]["sha256"] and x["final_sha256"]==c["final"]["sha256"] and x["receipt_sha256"]==c["ordered_request_receipt_sha256"] and x["sample_ordinals_sha256"]==c["sample_ordinals_sha256"],"exact old/current graph and request/sample digests")
            d,w=x["direct_ns"],x["wall_ns"];need(type(d) is type(w) is int and 0<d<=w and x["adequate"] is (d>=scope.FLOOR_NS and w>=scope.FLOOR_NS),"exact two clocks and floor")
            need(x["target"] is x["label"].startswith("T"),"exact target/control class")
            for k in ("direct_latency","full_latency"):
                q=x[k];need(set(q)=={"p50","p95","p99"} and all(type(q[i]) is int and q[i]>0 for i in q) and q["p50"]<=q["p95"]<=q["p99"],"positive nearest-rank sampled clocks")
            need(all(x["full_latency"][i]>=x["direct_latency"][i] for i in ("p50","p95","p99")),"nested dual sampled clocks")
        mem=a["memory"];need(set(mem)=={"retained_child_rss","whole_process_child_peak_hwm","stopped_child_vms","aggregate_at_stop","peak_aggregate_rss"} and all(type(v) is int and v>0 for v in mem.values()),"closed exact resource shape")
        need(mem["retained_child_rss"]<=mem["whole_process_child_peak_hwm"]<=scope.AS_SOFT and mem["retained_child_rss"]<=mem["stopped_child_vms"]<=scope.AS_SOFT and mem["retained_child_rss"]<=mem["aggregate_at_stop"]<=mem["peak_aggregate_rss"]<=scope.AGG_RSS_MAX,"original absolute memory caps")
        parsed.append({"group":group,"classes":rows});physical.append({"role":a["mode"],"verified":True,"child_retained_rss":mem["retained_child_rss"],"child_peak_hwm":mem["whole_process_child_peak_hwm"],"aggregate_peak_rss":mem["peak_aggregate_rss"]})
    need(sum(a["arm_ns"] for a in arms)<=batch_ns,"sum of arms inside one group batch")
    # Exact existing parent receiver numerical contract: P50 reported, P95/P99 gating,
    # direct/full QPS and three RSS metrics. Never pool between groups or discard outlier.
    r=decide_tiny(parsed,physical)
    return {"group":group,"group_name":name,"status":"MODEL_ONLY_"+r["status"],"decision":r,"native_authority":False,"automatic_merge":False,"performance_claim":False}
def decide_actual(*args,**kwargs):
    raise RuntimeError("HARD HOLD: exact current DSDM group authority and actual raw proof absent")
