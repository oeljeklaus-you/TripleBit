"""Original predeclared ZWAJ V1 numeric decision retained for the same 21 classes.
Pure receiver only; no product action or qualification of provider/physical evidence.
All comparisons use exact integer cross multiplication, and affected group/class ratios
are unavailable if any of the four arms in that group fails the original floor.
"""
import hashlib,re

def need(ok,msg):
    if not ok:raise ValueError(msg)
def rss(raw):
    need(type(raw) is bytes and 0<len(raw)<=65536,"bounded resource receipt")
    rows=re.findall(rb'^\s*Maximum resident set size \(kbytes\): ([0-9]+)\s*$',raw,re.M)
    exits=re.findall(rb'^\s*Exit status: ([0-9]+)\s*$',raw,re.M)
    need(len(rows)==1 and exits==[b'0'] and 0<int(rows[0])<=1048576,"positive RSS and exact exit")
    return int(rows[0])
def work(parsed,receiver,elapsed):
    need(type(parsed) is dict and type(elapsed) is int and 0<elapsed<=175_000_000_000 and
         type(parsed["elapsed_nonoverlap_ns"]) is int and 0<=parsed["elapsed_nonoverlap_ns"]<=elapsed,
         "exact enclosing protected observed body")
    v=parsed["classes"]
    need(type(v) is list and len(v)==21 and [x["id"] for x in v]==[e["id"] for e in receiver.ROSTER] and
         sum(x["calls"] for x in v)==610560 and sum(x["callbacks"] for x in v)==16155392,
         "exact unchanged original measured class/call/callback closure")
    return True

def group(raws,rs,receiver,elapsed):
    need(type(raws) is list and len(raws)==4 and type(rs) is list and len(rs)==4 and
         all(type(x) is int and 0<x<=1048576 for x in rs) and type(elapsed) is list and len(elapsed)==4,
         "exact four role raw/physical inputs")
    roster=receiver.ROSTER
    need(type(roster) is list and len(roster)==21 and sum(e["role"]=="target" for e in roster)==8,"exact roster")
    roles=[receiver.receive(raw,mode) for raw,mode in zip(raws,(0,1,1,0))]
    for a,t in zip(roles,elapsed):work(a,receiver,t)
    memory=[{"off":rs[a],"on":rs[b],"ratio":[rs[b],rs[a]],"pass":rs[b]*100<=rs[a]*110} for a,b in ((0,1),(3,2))]
    peak={"off":max(rs[0],rs[3]),"on":max(rs[1],rs[2])};peak["ratio"]=[peak["on"],peak["off"]];peak["pass"]=peak["on"]*100<=peak["off"]*110
    cases=[];regressed=set()
    for i,e in enumerate(roster):
        v=[a["classes"][i] for a in roles];adequate=all(x["floor_ok"] for x in v)
        pairs=[]
        for a,b in ((0,1),(3,2)):
            off,on=v[a],v[b]
            if not adequate:
                pairs.append({"status":"UNDERFLOOR_HOLD","ratios":None,"pass":False});continue
            ratios={"api_qps":[off["api_ns"],on["api_ns"]],"wall_qps":[off["wall_ns"],on["wall_ns"]],
                    **{k:[on[k],off[k]] for k in ("p50","p95","p99")}}
            hard=all(100*off[k]>=(110 if e["role"]=="target" else 90)*on[k] for k in ("api_ns","wall_ns")) and all(100*on[k]<=110*off[k] for k in ("p50","p95","p99"))
            material=any(100*off[k]<97*on[k] for k in ("api_ns","wall_ns")) or any(100*on[k]>103*off[k] for k in ("p50","p95","p99"))
            if material:regressed.add(e["id"])
            pairs.append({"status":"VALID","ratios":ratios,"material_regression":material,"pass":hard})
        cases.append({"id":e["id"],"kind":e["role"],"adequate":adequate,"pairs":pairs,"pass":all(x["pass"] for x in pairs)})
    ok=all(x["pass"] for x in cases) and all(x["pass"] for x in memory) and peak["pass"]
    return {"class_denominator":21,"target_denominator":8,"control_denominator":13,"cases":cases,"rss_pairs":memory,"rss_peak":peak,
            "raw_sha256":[hashlib.sha256(v).hexdigest() for v in raws],"material_regression_classes":sorted(regressed),"pass":ok,"provider_qualified":False}
def analyze(groups,receiver,roster,expected_tree):
    # expected_tree is independently read from the reviewed exact candidate,
    # not derived from submitted group data or embedded circularly in tracked source.
    need(type(expected_tree) is str and re.fullmatch("[a-f0-9]{40}",expected_tree) is not None and expected_tree!="0"*40,"frozen expected candidate tree")
    need(type(groups) is list and len(groups)==4,"exact four groups")
    need(roster==receiver.ROSTER and len(roster)==21 and sum(e["role"]=="target" for e in roster)==8,"exact roster")
    required={"group","run","job","runner","head","tree","raw","resource","elapsed"}
    for i,g in enumerate(groups):
        need(type(g) is dict and set(g)==required and type(g["group"]) is int and g["group"]==i,"exact group order")
        need(all(type(g[k]) is int and g[k]>0 for k in ("run","job","runner")),"typed provider ids")
        need(type(g["head"]) is str and re.fullmatch("[a-f0-9]{40}",g["head"]) is not None and g["tree"]==expected_tree,"exact candidate head/tree")
        need(type(g["raw"]) is list and len(g["raw"])==4 and type(g["resource"]) is list and len(g["resource"])==4 and type(g["elapsed"]) is list and len(g["elapsed"])==4,"four exact raw packet/resource/body roles")
    need(len({g["run"] for g in groups})==len({g["head"] for g in groups})==1 and len({g["job"] for g in groups})==len({g["runner"] for g in groups})==4,"one run/head distinct runner and job")
    results=[];regressed=set()
    for g in groups:
        v=group(g["raw"],[rss(x) for x in g["resource"]],receiver,g["elapsed"])
        regressed.update(v["material_regression_classes"])
        results.append({"group":g["group"],"job":g["job"],"runner":g["runner"],**{k:v[k] for k in ("raw_sha256","cases","rss_pairs","rss_peak","pass")}})
    passed=all(g["pass"] for g in results) and len(regressed)<=1
    return {"decision":"NUMERIC_PASS_AWAIT_PHYSICAL_ORDINARY_REVIEW" if passed else "NUMERIC_HOLD","pass":passed,"class_denominator":21,"target_denominator":8,"control_denominator":13,"material_regression_classes":sorted(regressed),"material_regression_fraction":[len(regressed),21],"groups":results,"performance_claim":False}
