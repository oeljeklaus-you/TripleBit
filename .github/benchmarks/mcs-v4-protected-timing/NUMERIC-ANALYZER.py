"""External original MCS V2 numeric and RSS gate; input is four independently raw-verified group summaries, never raw replacement."""
import json,sys
def need(ok,msg):
    if not ok:raise ValueError(msg)
ORDER=("sparse_left","dense_right","skew_shared","disjoint_zero","factorized_star","dense_distinct","below_count_threshold","ratio_threshold","same_predicate","filter_fallback")
def evaluate(groups):
    need(type(groups) is list and len(groups)==4 and all(type(g) is dict for g in groups),"four independently validated groups")
    need({g["group"] for g in groups}==set(range(4)) and len({g["runner_id"] for g in groups})==len({g["job_id"] for g in groups})==4 and len({g["run_id"] for g in groups})==1,"four separate runners in one exact timing run")
    result=[]
    for g in sorted(groups,key=lambda x:x["group"]):
        need(g["status"]=="RAW_GROUP_COMPLETE_INDEPENDENT_REVIEW_PENDING" and g["performance_claim"] is False and g["merge_authorized"] is False and g["native"] is True and g["measured_calls"]==196608 and g["measured_samples"]==15360,"exact group scope and no claim")
        r=g["resource_max_rss_kib"]
        need(type(r) is list and len(r)==4 and all(type(x) is int and 0<x<=1048576 for x in r),"original absolute 1GiB RSS ceiling")
        rss=[100*r[1]<=105*r[0],100*r[2]<=105*r[3],100*max(r[1:3])<=105*max(r[0],r[3])]
        m=g["metrics"];need(tuple(x["id"] for x in m["cases"])==ORDER and m["mode_order"]==[0,1,1,0] and m["rss_and_physical_external_gate_required"] is True and m["no_general_database_claim"] is True,"original exact receiver roster and ABBA")
        cases=[]
        for i,c in enumerate(m["cases"]):
            need(c["target"] is (i<3) and type(c["all_four_adequate"]) is bool and len(c["pairs"])==2,"original target classification and all-four floor")
            ps=[]
            for p in c["pairs"]:
                o,n=p["off"],p["on"]
                wanted={"api_ns","wall_ns","calls","p50_ns","p95_ns","p99_ns"}
                need(set(o)==set(n)==wanted and all(type(x) is int and x>0 for x in (*o.values(),*n.values())) and o["calls"]==n["calls"],"original exact pair metrics")
                if not c["all_four_adequate"]:
                    need(p["pass"] is False and p["status"]=="UNDERFLOOR_HOLD" and "ratios" not in p,"no underfloor ratios")
                    ps.append(False);continue
                need(min(o["api_ns"],o["wall_ns"],n["api_ns"],n["wall_ns"])>=100000000,"original 100ms per-arm floors")
                floor=110 if c["target"] else 95
                ok=all(100*o[k]>=floor*n[k] for k in ("api_ns","wall_ns")) and all(100*n[k]<=105*o[k] for k in ("p50_ns","p99_ns")) and 100*n["p95_ns"]<=(90 if c["target"] else 105)*o["p95_ns"]
                need(p["pass"] is ok and p["ratios"]=={"api_qps":[o["api_ns"],n["api_ns"]],"wall_qps":[o["wall_ns"],n["wall_ns"]],"p95":[n["p95_ns"],o["p95_ns"]],"p99":[n["p99_ns"],o["p99_ns"]]},"exact original integer pair gate")
                ps.append(ok)
            need(c["pass"] is all(ps),"exact class decision")
            cases.append({"id":c["id"],"pair_pass":ps,"floor":c["all_four_adequate"],"pass":all(ps)})
        need(m["numeric_pair_gates_pass"] is all(x["pass"] for x in cases),"exact receiver numeric closure")
        result.append({"group":g["group"],"rss_gates":rss,"classes":cases,"pass":all(rss) and all(x["pass"] for x in cases)})
    return {"groups":result,"numeric_gate_pass":all(x["pass"] for x in result),"performance_claim":False,"merge_authorized":False,"scope":"original 10 classes, four independent ABBA groups; no pooling"}
if __name__=="__main__":
    need(len(sys.argv)==5,"four raw-verified JSON summaries")
    with_paths=[]
    for p in sys.argv[1:]:
        with open(p,"rb") as f:with_paths.append(json.load(f))
    print(json.dumps(evaluate(with_paths),sort_keys=True,separators=(",",":")))
