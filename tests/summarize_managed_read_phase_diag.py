"""Summarize complete raw phase diagnostic; duration shares paired per request."""
import json, math, statistics,sys
from collections import defaultdict,Counter
rows=[json.loads(x) for x in open(sys.argv[1])]
assert rows[-1]["kind"]=="final"
samples=defaultdict(list);phases=defaultdict(list)
for x in rows:
    if x.get("warm",True):continue
    key=(x["transport"],x["order"],x["mode"],x["variant"],x["shape"])
    if x["kind"]=="sample":samples[key].append(x)
    elif x["kind"]=="phase":phases[key].append(x)
def pct(values,p):return sorted(values)[math.ceil(p*len(values))-1]
def stats(vals):return [round(statistics.median(vals)/1e6,3),round(pct(vals,.95)/1e6,3)]
assert len(samples)==216 and sum(map(len,samples.values()))==6480
assert len(phases)==144 and sum(map(len,phases.values()))==4320
print("transport order mode variant shape p50/p95(ms) route count open(ms) per-request-median-share(%)")
for key,items in sorted(samples.items()):
    assert len(items)==30
    p=phases.get(key,[])
    detail=""
    if p:
        assert len(p)==30 and [x["id"] for x in items]==[x["id"] for x in p]
        routes=Counter((x["native"]["route"],x["native"]["graphs"]) for x in p);assert len(routes)==1
        def med(f):return round(statistics.median([f(x) for x in p]),3)
        ratios={
            "body":med(lambda x:100*x["native"]["body"]/x["wire"]),
            "parse_scope":med(lambda x:100*(x["native"]["parse"]+x["native"]["scope"])/x["wire"]),
            "pin":med(lambda x:100*x["native"]["pin"]/x["wire"]),
            "layout":med(lambda x:100*x["native"]["layout"]/x["wire"]),
            "graph_other":med(lambda x:100*(x["native"]["graph"]-x["native"]["layout"])/x["wire"]),
            "open_other":med(lambda x:100*(x["native"]["open"]-x["native"]["pin"]-x["native"]["graph"])/x["wire"]),
            "open_all":med(lambda x:100*x["native"]["open"]/x["wire"]),
            "query":med(lambda x:100*x["native"]["query"]/x["wire"]),
            "response":med(lambda x:100*x["native"]["response"]/x["wire"]),
            "native_total":med(lambda x:100*x["native"]["total"]/x["wire"]),
        }
        if key[0]=="http":
            ratios["protocol_span"]=med(lambda x:100*(x["socket"]["native_protocol_end"]-x["socket"]["native_protocol_start"])/x["wire"])
        detail=f"{list(routes)[0]} open={med(lambda x:x['native']['open']/1e6)} ratios={ratios}"
    print(*key,stats([x["wire"] for x in items]),*([detail] if detail else []))
