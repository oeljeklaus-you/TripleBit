"""PBOR predeclared four-ABBA strict numerical policy; raw timing only.
Physical/source/provider gates are independently mandatory. No launch entry.
"""
import math
ORDER=(0,1,1,0)
CALLS=56000
CALLBACKS=11306240
FLOOR=100_000_000
def need(ok,msg):
    if not ok:raise ValueError(msg)
def percentile(samples,n):
    need(type(samples) is list and len(samples)==32 and all(type(x) is int and x>0 for x in samples),"exact individual query samples")
    return sorted(samples)[(len(samples)*n+99)//100-1]
def clock_floor(clock):
    need(type(clock) is list and len(clock)==64 and all(type(x) is int and 0<=x<=1_000_000_000 for x in clock),"exact 64 clock observations")
    x=sorted(clock);return max(1000,10*(x[31]+x[32]))
def work(parsed,receiver,elapsed):
    need(type(parsed) is dict and set(parsed)=={"clock","records"} and type(parsed["records"]) is list and len(parsed["records"])==20,"exact original timing records")
    rs=parsed["records"]
    need([(x["id"],x["inner"],x["target"]) for x in rs]==[(receiver.ROSTER[o]["id"],i,t) for o,i,t in receiver.TIMING],"exact original order/target roster")
    need(sum(x["calls"] for x in rs)==CALLS and sum(x["callbacks"] for x in rs)==CALLBACKS and sum(x["target"] for x in rs)==5,"exact total observed measured work")
    for x in rs:
        need(type(x["target"]) is bool and type(x["calls"]) is int and type(x["callbacks"]) is int and type(x["api_ns"]) is type(x["wall_ns"]) is int and 0<x["api_ns"]<=x["wall_ns"]<=175_000_000_000,"exact timed API/wall partition")
        percentile(x["samples_ns"],50)
    need(type(elapsed) is int and 0<elapsed<=175_000_000_000 and sum(x["wall_ns"] for x in rs)<=elapsed,"all measured regions within protected child wall")
    clock_floor(parsed["clock"])
def group(raws,rss,receiver,elapsed):
    need(type(raws) in (list,tuple) and len(raws)==4 and type(rss) is list and len(rss)==4 and type(elapsed) is list and len(elapsed)==4,"exact ABBA raw and resource inputs")
    need(all(type(x) is int and 0<x<=1048576 for x in rss),"original absolute RSS cap")
    arms=[receiver.timing(b,m) for b,m in zip(raws,ORDER)]
    floors=[clock_floor(x["clock"]) for x in arms]
    for x,e in zip(arms,elapsed):work(x,receiver,e)
    out=[];passed=0;under=0
    for j,(ordinal,inner,target) in enumerate(receiver.TIMING):
        a=[x["records"][j] for x in arms];r=receiver.ROSTER[ordinal]
        need(all(x["sequence"]==a[0]["sequence"] for x in a),"exact lexical pre/post and all arm sequence")
        good=[x["api_ns"]>=FLOOR and x["wall_ns"]>=FLOOR and min(x["samples_ns"])>=f for x,f in zip(a,floors)]
        pairs=[]
        for oi,ni in ((0,1),(3,2)):
            x,y=a[oi],a[ni]
            if not all(good):
                pairs.append({"state":"UNDERFLOOR","ratios":None,"pass":False});under+=1;continue
            ap=(x["api_ns"],y["api_ns"]);wa=(x["wall_ns"],y["wall_ns"])
            p50=(percentile(y["samples_ns"],50),percentile(x["samples_ns"],50))
            p95=(percentile(y["samples_ns"],95),percentile(x["samples_ns"],95))
            p99=(percentile(y["samples_ns"],99),percentile(x["samples_ns"],99))
            ratios={"api_qps":ap,"wall_qps":wa,"p50":p50,"p95":p95,"p99":p99}
            gates={"api_qps":100*ap[0]>=(110 if target else 95)*ap[1],
                   "wall_qps":100*wa[0]>=(110 if target else 95)*wa[1],
                   "p50":100*p50[0]<=105*p50[1],"p95":100*p95[0]<=(95 if target else 105)*p95[1],
                   "p99":100*p99[0]<=105*p99[1]}
            ok=all(gates.values());passed+=int(ok)
            pairs.append({"state":"COMPLETE","ratios":{k:list(v) for k,v in ratios.items()},"pass":ok,"gates":gates})
        out.append({"id":r["id"],"target":target,"floor_by_arm":good,"pairs":pairs})
    memory=[(rss[1],rss[0]),(rss[2],rss[3]),(max(rss[1:3]),max(rss[0],rss[3]))]
    memory_ok=[100*a<=105*b for a,b in memory]
    return {"status":"RAW_NUMERIC_PASS" if passed==40 and all(memory_ok) else "RAW_NUMERIC_HOLD",
            "provider_qualified":False,"class_denominator":20,"target_denominator":5,"control_denominator":15,
            "comparison_count":40,"pass_count":passed,"underfloor_count":under,"clock_floor_ns":floors,
            "rss_pairs":[list(x) for x in memory],"rss_pass":memory_ok,"classes":out}
def four(groups):
    # Inputs must already be independently raw/physical/source verified using
    # the fixed controller; distinct actual runner, job and single run checked here.
    need(type(groups) is list and len(groups)==4 and {x["group"] for x in groups}=={0,1,2,3},"exact four groups")
    need(len({x["runner_id"] for x in groups})==len({x["job_id"] for x in groups})==4 and len({x["run_id"] for x in groups})==1,"four distinct runners/jobs, one actual run")
    ms=[x["metrics"] for x in groups]
    need(all(m["comparison_count"]==40 and m["target_denominator"]==5 and m["control_denominator"]==15 and len(m["classes"])==20 and len(m["rss_pass"])==3 for m in ms),"fixed numerical denominators")
    tc=sum(int(p["pass"]) for m in ms for c in m["classes"] if c["target"] for p in c["pairs"])
    cc=sum(int(p["pass"]) for m in ms for c in m["classes"] if not c["target"] for p in c["pairs"])
    mc=sum(sum(m["rss_pass"]) for m in ms)
    need(tc+cc==sum(m["pass_count"] for m in ms),"exact closed comparison result")
    return {"status":"PASS_NUMERIC_ONLY" if (tc,cc,mc)==(40,120,12) else "HOLD_NUMERIC",
            "target_pass":tc,"target_total":40,"control_pass":cc,"control_total":120,
            "rss_pass":mc,"rss_total":12,"underfloor_count":sum(m["underfloor_count"] for m in ms),
            "comparisons":160,"provider_qualified":False}
