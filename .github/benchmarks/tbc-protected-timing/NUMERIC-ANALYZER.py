"""TBC original four-group stage-only numeric gate; requires independently bound raw physical groups."""
def need(ok,why):
    if not ok:raise ValueError(why)
def analyze(groups,receiver):
    need(type(groups) is list and len(groups)==4 and [g["group"] for g in groups]==list(range(4)),"exact four ordered groups")
    need(len({g["runner_id"] for g in groups})==4 and len({g["job_id"] for g in groups})==4 and len({g["run_id"] for g in groups})==1,"four distinct hosted runners/jobs, same provider attempt")
    findings=[];passed=0;memory=0;target_pairs=0;control_pairs=0
    for g in groups:
        need(type(g) is dict and set(g)=={"group","runner_id","job_id","run_id","raw_physical_verified","packets","rss_kib"} and type(g["group"]) is int and all(type(g[k]) is int and g[k]>0 for k in ("runner_id","job_id","run_id")) and g["raw_physical_verified"] is True,"exact independently raw-bound group")
        result=receiver.compare_abba(g["packets"])
        need(result["class_denominator"]==16 and result["target_denominator"]==6 and result["control_denominator"]==10 and result["provider_qualified"] is False,"exact original raw receiver scope")
        rss=g["rss_kib"];need(type(rss) is list and len(rss)==4 and all(type(x) is int and 0<x<=1048576 for x in rss),"original absolute RSS")
        for pi,(a,b) in enumerate(((rss[0],rss[1]),(rss[3],rss[2]),(max(rss[0],rss[3]),max(rss[1],rss[2])))):
            memory+=1
            if 100*b>105*a:findings.append({"group":g["group"],"pair":pi if pi<2 else "groupmax","metric":"RSS","off":a,"on":b})
        for row,c in zip(result["classes"],receiver.ROSTER):
            need(row["id"]==c["id"] and row["target"] is c["target"] and type(row["pairs"]) is list and len(row["pairs"])==2,"exact original class target and pairs")
            need((row["pairs"][0]["state"]=="UNDERFLOOR")==(row["pairs"][1]["state"]=="UNDERFLOOR"),"all four arm floors or both ratios null")
            for pi,v in enumerate(row["pairs"]):
                if c["target"]:target_pairs+=1
                else:control_pairs+=1
                ident={"group":g["group"],"pair":pi,"class":c["id"],"target":c["target"]}
                if v["state"]=="UNDERFLOOR":
                    need(v=={"state":"UNDERFLOOR","ratio":None},"exact underfloor null ratio")
                    findings.append({**ident,"metric":"underfloor"})
                    continue
                need(v["state"]=="VALID_RAW_PAIR" and all(type(v[k]) is bool for k in ("qps_gate","p50_gate","p95_gate","p99_gate")),"original exact integer gates")
                bad=[k for k in ("qps_gate","p50_gate","p95_gate","p99_gate") if not v[k]]
                if not bad:passed+=1
                for k in bad:findings.append({**ident,"metric":k,"ratios":{q:v[q] for q in ("api_qps_ratio","wall_qps_ratio","p50_ratio","p95_ratio","p99_ratio")}})
    need((target_pairs,control_pairs,memory)==(48,80,12),"exact fixed denominators")
    return {"status":"PASS_NUMERIC" if passed==128 and not findings else "HOLD_NUMERIC","comparisons":128,"targets":48,"controls":80,"pass_count":passed,"memory_comparisons":12,"findings":findings,"merge_authorized":False}
