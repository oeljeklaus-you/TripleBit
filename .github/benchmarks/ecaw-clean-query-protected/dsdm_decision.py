"""Pure ECAW primary17 numerical decision. No native, authority or full-wall sample fabrication."""
import scope
def need(ok,why):
    if not ok:raise ValueError(why)
def model(group,arms,batch_ns,receiver,expected,projected):
    need(type(group) is int and 0<=group<4 and type(arms) is list and len(arms)==4 and tuple(a["mode"] for a in arms)==scope.ORDER and type(batch_ns) is int and 0<batch_ns<=scope.BATCH_NS,"only same-host fixed ABBA group")
    name,count,attempts,samples=scope.GROUPS[group];cert=[c for c in receiver["expected"](expected,projected)["classes"] if c["group"]==group]
    need(len(cert)==count,"exact fixed fixture group")
    for arm in arms:
        need(type(arm["group"]) is int and arm["group"]==group and type(arm["body_upper_ns"]) is type(arm["arm_ns"]) is int and 0<arm["body_upper_ns"]<scope.BODY_NS and arm["body_upper_ns"]<=arm["arm_ns"]<scope.ARM_NS,"exact arm body enclosing shape")
        rows=arm["classes"];need(len(rows)==count and sum(r["calls"] for r in rows)==attempts and sum(r["sample_count"] for r in rows)==samples and sum(r["wall_ns"] for r in rows)<=arm["body_upper_ns"],"exact query work and enclosing")
        for r,c in zip(rows,cert):
            need((r["id"],r["label"],r["gate"],r["rows"],r["calls"],r["total_rows"],r["sample_count"])==(c["id"],c["label"],c["gate"],c["rows"],c["n"],c["rows"]*c["n"],1024) and all(type(r[k]) is int for k in ("id","rows","calls","total_rows","sample_count")),"exact typed query class and row count")
            need(all(r["fixture_"+k]==c[k] for k in ("data_sha256","query_sha256","ordered_sha256","bag_sha256","sample_sha256")),"exact lexical fixture and ordinal pins")
            d,w=r["direct_ns"],r["wall_ns"];need(type(d) is type(w) is int and 0<d<=w and r["adequate"] is (d>=scope.FLOOR_NS and w>=scope.FLOOR_NS),"exact both-clock adequate floor")
            x=[r[k] for k in ("p50_ns","p95_ns","p99_ns")];need(all(type(v) is int and v>0 for v in x) and x==sorted(x) and r["p99_ns"]<=d,"exact direct sampled latency only")
            need(type(r["sample_sha256"]) is str and len(r["sample_sha256"])==64,"exact raw direct sample pin")
        mem=arm["memory"];need(set(mem)=={"retained_child_rss","whole_process_child_peak_hwm","stopped_child_vms","aggregate_at_stop","peak_aggregate_rss"} and all(type(v) is int and v>0 for v in mem.values()),"closed exact resource shape")
        need(mem["retained_child_rss"]<=mem["whole_process_child_peak_hwm"]<=scope.AS_SOFT and mem["retained_child_rss"]<=mem["stopped_child_vms"]<=scope.AS_SOFT and mem["retained_child_rss"]<=mem["aggregate_at_stop"]<=mem["peak_aggregate_rss"]<=scope.AGG_RSS_MAX,"original absolute memory caps")
    need(sum(a["arm_ns"] for a in arms)<=batch_ns,"sum of arms inside one group batch")
    under=[[i,r["label"]] for i,a in enumerate(arms) for r in a["classes"] if not r["adequate"]]
    if under:return {"group":group,"group_name":name,"status":"MODEL_ONLY_HOLD_UNDERFLOOR","decision":{"status":"HOLD_UNDERFLOOR","ratios":None,"underfloor":under},"native_authority":False,"automatic_merge":False,"performance_claim":False}
    failures=[];ratios=[]
    for o,n in scope.PAIRS:
        for a,b in zip(arms[o]["classes"],arms[n]["classes"]):
            target=a["gate"]=="target";need(a["gate"] in ("target","control"),"exact target class")
            row={"pair":[o,n],"label":a["label"],"qps":{},"direct_latency":{}}
            for k in ("direct_ns","wall_ns"):
                aa,bb=a[k],b[k];row["qps"][k]=[aa,bb]
                if 100*aa<(110 if target else 95)*bb:failures.append([o,n,a["label"],k,"qps"])
            for k in ("p50_ns","p95_ns","p99_ns"):
                u,v=a[k],b[k];row["direct_latency"][k]=[v,u]
                if k!="p50_ns" and 100*v>(90 if target and k=="p95_ns" else 105)*u:failures.append([o,n,a["label"],k,"direct_latency"])
            ratios.append(row)
        for k in ("retained_child_rss","whole_process_child_peak_hwm","peak_aggregate_rss"):
            if 100*arms[n]["memory"][k]>105*arms[o]["memory"][k]:failures.append([o,n,k,"memory"])
    status="HOLD_REGRESSION" if failures else "NUMERICAL_PASS_ONLY"
    return {"group":group,"group_name":name,"status":"MODEL_ONLY_"+status,"decision":{"status":status,"ratios":ratios,"failures":failures,"automatic_merge":False},"native_authority":False,"automatic_merge":False,"performance_claim":False}
def decide_actual(*args,**kwargs):
    raise RuntimeError("HARD HOLD: current exact actual authority absent")
