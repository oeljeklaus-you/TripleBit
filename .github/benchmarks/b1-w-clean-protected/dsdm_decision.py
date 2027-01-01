"""Numerical DSDM independent group model. Never grants performance authority."""
from fractions import Fraction
import scope
GROUP_LABELS=[["W1","W2","W3","W4"],["W5","W6","W7","W8"]]
TARGETS=frozenset(("W1","W2","W3"))
def need(ok,why):
    if not ok:raise ValueError(why)
def model(group,arms,batch_ns,receiver,expected):
    need(type(group) is int and 0<=group<2 and type(arms) is list and len(arms)==4 and all(type(a) is dict and type(a.get("mode")) is str for a in arms) and tuple(a["mode"] for a in arms)==scope.ORDER and type(batch_ns) is int and 0<batch_ns<=scope.BATCH_NS,"only one fixed ABBA group")
    name,count,attempts,samples=scope.GROUPS[group]
    need(type(expected) is dict and type(expected.get("groups")) is list and len(expected["groups"])==2 and all(type(v) is dict and type(v.get("group")) is int and v["group"]==i and v.get("name")==("WA","WB")[i] and type(v.get("classes")) is list and all(type(c) is dict and type(c.get("label")) is str and c.get("target") is (c["label"] in TARGETS) for c in v["classes"]) and [c["label"] for c in v["classes"]]==GROUP_LABELS[i] for i,v in enumerate(expected["groups"])),"exact frozen W class groups")
    ex=expected["groups"][group]
    need(ex["name"]==name and len(ex["classes"])==count,"fixed fixture group")
    parsed=[];physical=[]
    for a in arms:
        need(type(a.get("group")) is int and a["group"]==group and type(a["body_upper_ns"]) is type(a["arm_ns"]) is int and 0<a["body_upper_ns"]<scope.BODY_NS and a["body_upper_ns"]<=a["arm_ns"]<scope.ARM_NS,"actual body enclosing shape")
        rows=a["classes"];need(len(rows)==count and sum(x["accepted"] for x in rows)==attempts and sum(x["sample_count"] for x in rows)==samples and sum(x["wall_ns"] for x in rows)<=a["body_upper_ns"],"exact work and G-to-kernel stop enclosing")
        for x,c in zip(rows,ex["classes"]):
            need(all(type(x[k]) is int for k in ("accepted","deleted","inserted","sample_count")) and (x["label"],x["accepted"],x["deleted"],x["inserted"],x["sample_count"])==(c["label"],c["attempts"],c["deleted"],c["inserted"],512),"exact accepted work, typed receipt and fixed samples")
            need(x["seed_sha256"]==c["seed"]["sha256"] and x["final_sha256"]==c["final"]["sha256"] and x["receipt_sha256"]==c["ordered_request_receipt_sha256"] and x["sample_ordinals_sha256"]==c["sample_ordinals_sha256"],"exact old/current graph and request/sample digests")
            d,w=x["direct_ns"],x["wall_ns"];need(type(d) is type(w) is int and 0<d<=w and x["adequate"] is (d>=scope.FLOOR_NS and w>=scope.FLOOR_NS),"exact two clocks and floor")
            need(type(x["label"]) is str and x["label"] in GROUP_LABELS[group] and x["target"] is (x["label"] in TARGETS),"exact frozen W class target/control")
            for k in ("direct_latency","full_latency"):
                q=x[k];need(set(q)=={"p50","p95","p99"} and all(type(q[i]) is int and q[i]>0 for i in q) and q["p50"]<=q["p95"]<=q["p99"],"positive nearest-rank sampled clocks")
            need(all(x["full_latency"][i]>=x["direct_latency"][i] for i in ("p50","p95","p99")),"nested dual sampled clocks")
        mem=a["memory"];need(set(mem)=={"retained_child_rss","whole_process_child_peak_hwm","stopped_child_vms","aggregate_at_stop","peak_aggregate_rss"} and all(type(v) is int and v>0 for v in mem.values()),"closed exact resource shape")
        need(mem["retained_child_rss"]<=mem["whole_process_child_peak_hwm"]<=scope.AS_SOFT and mem["retained_child_rss"]<=mem["stopped_child_vms"]<=scope.AS_SOFT and mem["retained_child_rss"]<=mem["aggregate_at_stop"]<=mem["peak_aggregate_rss"]<=scope.AGG_RSS_MAX,"original absolute memory caps")
        parsed.append({"group":group,"classes":rows});physical.append({"role":a["mode"],"verified":True,"child_retained_rss":mem["retained_child_rss"],"child_peak_hwm":mem["whole_process_child_peak_hwm"],"aggregate_peak_rss":mem["peak_aggregate_rss"]})
    need(sum(a["arm_ns"] for a in arms)<=batch_ns,"sum of arms inside one group batch")
    # Exact existing parent receiver numerical contract: P50/P95/P99 gating,
    # direct/full QPS and three RSS metrics. Never pool between groups or discard outlier.
    r=receiver["decide"](parsed,physical)
    return {"group":group,"group_name":name,"status":"MODEL_ONLY_"+r["status"],"decision":r,"native_authority":False,"automatic_merge":False,"performance_claim":False}
def decide_actual(*args,**kwargs):
    raise RuntimeError("HARD HOLD: exact current DSDM group authority and actual raw proof absent")
