"""Numerical DSDM independent group model. Never grants performance authority."""
from fractions import Fraction
import scope
def need(ok,why):
    if not ok:raise ValueError(why)
# These six are predeclared source-predicted route-change targets, not native route telemetry.
SELECTOR_TARGETS=frozenset(("T01_sparse_permuted_4096_k1","T02_sparse_permuted_8192_k2","T04_skew_16384_k2","T05_block_cross_16384_k4","T06_sparse_32768_k4","T08_skew_65536_k4"))
HISTORICAL_TARGETS=SELECTOR_TARGETS|{"T03_dense_8192_k4","T07_dense_65536_k1"}
def selector_decision(arms,physical,strict8):
    need(type(strict8) is bool and len(arms)==len(physical)==4 and len({a["group"] for a in arms})==1,"one fixed explicit ON-to-ON group")
    need(tuple(p["role"] for p in physical)==scope.ORDER and all(p["verified"] is True for p in physical),"exact explicit prior_on/adaptive_on physical roles")
    labels=[r["label"] for r in arms[0]["classes"]]
    need(len(labels)==len(set(labels)) and all([r["label"] for r in a["classes"]]==labels for a in arms),"exact matched class inventory")
    need(all(type(r["target"]) is bool and r["target"] is (r["label"] in HISTORICAL_TARGETS) for a in arms for r in a["classes"]),"preserve exact historical T flags")
    under=[[i,r["label"]] for i,a in enumerate(arms) for r in a["classes"] if not r["adequate"]]
    if under:return {"status":"HOLD_UNDERFLOOR","ratios":None,"underfloor":under}
    targets=HISTORICAL_TARGETS if strict8 else SELECTOR_TARGETS
    failures=[];ratios=[]
    for o,n in scope.PAIRS:
        for a,b in zip(arms[o]["classes"],arms[n]["classes"]):
            need((a["accepted"],a["deleted"],a["inserted"])==(b["accepted"],b["deleted"],b["inserted"]),"matched exact work")
            is_target=a["label"] in targets
            rr={"pair":[o,n],"label":a["label"],"qps":{},"latency":{}}
            for clk,lat in (("direct_ns","direct_latency"),("wall_ns","full_latency")):
                aa,bb=a[clk],b[clk];rr["qps"][clk]=[aa,bb]
                if 100*aa<95*bb or (is_target and 100*aa<110*bb):failures.append([o,n,a["label"],clk,"qps"])
                rr["latency"][lat]={}
                for p in ("p50","p95","p99"):
                    u,v=a[lat][p],b[lat][p];rr["latency"][lat][p]=[v,u]
                    if p in ("p95","p99") and (100*v>105*u or (is_target and p=="p95" and 100*v>90*u)):failures.append([o,n,a["label"],lat,p])
            ratios.append(rr)
        for key in ("child_retained_rss","child_peak_hwm","aggregate_peak_rss"):
            a,b=physical[o][key],physical[n][key]
            need(type(a) is type(b) is int and min(a,b)>0,"exact raw memory receipts")
            if 100*b>105*a:failures.append([o,n,key,"memory"])
    return {"status":"HOLD_REGRESSION" if failures else "NUMERICAL_PASS_ONLY","failures":failures,"ratios":ratios,"automatic_merge":False}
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
    # The immutable parent parser retains its historical T labels. Its decide()
    # is explicitly OFF/ON-only and must not receive relabelled ON/ON arms.
    r=selector_decision(parsed,physical,False)
    strict=selector_decision(parsed,physical,True)
    return {"group":group,"group_name":name,"status":"MODEL_ONLY_"+r["status"],"decision":r,"strict8_sensitivity":{"descriptive_only":True,"historical_OFF_ON_HOLD_preserved":True,"decision":strict},"native_authority":False,"automatic_merge":False,"performance_claim":False}
def decide_actual(*args,**kwargs):
    raise RuntimeError("HARD HOLD: exact current DSDM group authority and actual raw proof absent")
