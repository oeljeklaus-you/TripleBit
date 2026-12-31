"""Tiny both-ON holdout11 raw receipt grammar. Pure HARD source; no files/ref/native."""
import hashlib, struct, math
TARGETS=("H01_tiny64_changed","H02_tiny64_writer_known_noop")
U64=(1<<64)-1
GROUPS=("H1","H2","H3","H4")
HEADER=b"B1_WORKLOAD_READY_V1\n"; CAP=1048576; FLOOR=100000000
def need(ok,why):
    if not ok:raise ValueError(why)
def sha(b):return hashlib.sha256(b).hexdigest()
def ordinals(N):
    out=sorted(2*((2*j+1)*(N//2)//1024)+p for p in (0,1) for j in range(512))
    need(len(out)==len(set(out))==1024 and out[-1]<N,"fixed sample order")
    return out
def percentile(seq,p):
    s=sorted(seq);return s[(len(s)*p+99)//100-1]
def normalize(ex):
    need(type(ex) is dict and ex["kind"]=="tiny-dispatch independent predeclared holdout oracle model, not actual native/timing" and all(ex[k] is True for k in ("no_native","no_compiler","no_ref","no_data","no_timing")),"exact frozen holdout model scope")
    need(type(ex["classes"]) is list and len(ex["classes"])==11 and len({c["name"] for c in ex["classes"]})==11 and set(ex["groups"])==set(GROUPS),"exact eleven holdouts")
    out=[]
    for g in GROUPS:
        rows=[]
        for c in (v for v in ex["classes"] if v["group"]==g):
            need(type(c["target"]) is bool and c["target"] is (c["name"] in TARGETS) and type(c["attempts"]) is int and c["attempts"]>=1024 and c["attempts"]%2==0 and type(c["sample_count"]) is int and c["sample_count"]==1024 and type(c["warmup"]) is int and c["warmup"]==32,"exact target class, attempts and warmup")
            for k in ("deleted","inserted","initial_count","final_count"):need(type(c[k]) is int and c[k]>=0,"positive typed holdout count")
            need(c["initial_count"]==c["final_count"] and c["initial_sha256"]==c["final_sha256"],"exact stable cycle")
            edges=c["trace_edges"];need(type(edges) is list and len(edges)==4 and [a[0] for a in edges]==[0,1,c["attempts"]-2,c["attempts"]-1] and edges[0][1:]==edges[2][1:] and edges[1][1:]==edges[3][1:],"exact start/end alternating receipt model")
            parity=[tuple(a[1:3]) for a in edges[:2]]
            need(all(type(n) is int and 0<=n<=255 for row in parity for n in row) and c["deleted"]==(parity[0][0]+parity[1][0])*(c["attempts"]//2) and c["inserted"]==(parity[0][1]+parity[1][1])*(c["attempts"]//2),"exact parity typed write counts and totals")
            for k in ("initial_sha256","final_sha256","ordered_request_receipt_sha256","sample_ordinals_sha256"):need(type(c[k]) is str and len(c[k])==64 and all(v in "0123456789abcdef" for v in c[k]),"exact canonical digest")
            rows.append({"label":c["name"],"target":c["target"],"attempts":c["attempts"],"deleted":c["deleted"],"inserted":c["inserted"],"seed":{"sha256":c["initial_sha256"]},"final":{"sha256":c["final_sha256"]},"ordered_request_receipt_sha256":c["ordered_request_receipt_sha256"],"sample_ordinals_sha256":c["sample_ordinals_sha256"],"parity_receipts":[list(v) for v in parity]})
        wanted=ex["groups"][g];need(type(wanted) is dict and set(wanted)=={"classes","samples_per_arm","work_per_arm"} and all(type(v) is int for v in wanted.values()) and wanted=={"classes":len(rows),"samples_per_arm":len(rows)*1024,"work_per_arm":sum(v["attempts"] for v in rows)},"exact group closure")
        out.append({"name":g,"classes":rows})
    return {"groups":out}
def expected_receipt(c,i):
    return tuple(c["parity_receipts"][i%2])
def parse(raw,expected,group):
    need(type(raw) is bytes and 0<len(raw)<=CAP and raw.startswith(HEADER),"exact protected READY and bounded raw")
    need(type(group) is int and 0<=group<4,"fixed group")
    offset=len(HEADER);records=[]
    def line():
        nonlocal offset
        i=raw.find(b"\n",offset)
        need(i>=0 and i-offset<=1024,"bounded frame header")
        v=raw[offset:i];offset=i+1
        return v.decode("ascii","strict")
    for c in expected["groups"][group]["classes"]:
        t=line().split(" ")
        need(len(t)==11 and t[:2]==["DSDM_CLASS",c["label"]],"exact class order/header")
        vals=t[2:7]
        need(all(0<len(v)<=20 and v.isascii() and v.isdecimal() and str(int(v))==v and int(v)<=U64 for v in vals),"canonical decimal fields")
        N,d,a,direct,wall=map(int,vals)
        need((N,d,a)==(c["attempts"],c["deleted"],c["inserted"]) and 0<direct<=wall,"exact work and positive dual clocks")
        need(t[7:]==[c["seed"]["sha256"],c["final"]["sha256"],c["ordered_request_receipt_sha256"],"1024"],"exact expected seed/final/receipt digest and samples")
        wanted=ordinals(N)
        need(sha((" ".join(map(str,wanted))+"\n").encode())==c["sample_ordinals_sha256"],"independent ordinal pin")
        samples=[]
        for i in wanted:
            need(offset+22<=len(raw),"bounded binary frame")
            o,x,y,nd,na=struct.unpack_from("<IQQBB",raw,offset);offset+=22
            need(o==i and 0<x<=y and (nd,na)==expected_receipt(c,i),"exact sample ordinal, clocks and accepted receipt")
            samples.append((o,x,y,nd,na))
        need(raw[offset:offset+1]==b"\n","exact binary frame terminator");offset+=1
        need(sum(s[1] for s in samples)<=direct and sum(s[2] for s in samples)<=wall,"samples enclosed in full clocks")
        def stats(xs):return {name:percentile(xs,k) for name,k in (("p50",50),("p95",95),("p99",99))}
        records.append({"label":c["label"],"target":c["target"],"accepted":N,"deleted":d,"inserted":a,"direct_ns":direct,"wall_ns":wall,"direct_qps_exact":[N*10**9,direct],"full_qps_exact":[N*10**9,wall],
                         "adequate":direct>=FLOOR and wall>=FLOOR,"sample_count":len(samples),"sample_sha256":sha(b"".join(struct.pack("<IQQBB",*s) for s in samples)),
                         "direct_latency":stats([s[1] for s in samples]),"full_latency":stats([s[2] for s in samples]),
                         "parity":[{"p":p,"direct":stats([s[1] for s in samples if s[0]%2==p]),"full":stats([s[2] for s in samples if s[0]%2==p])} for p in (0,1)]})
    need(line()==f"DSDM_CLEAN_STAGE_TERMINAL {group+4} {len(records)}" and offset==len(raw),"exact terminal, no trailing bytes")
    return {"group":group,"raw_sha256":sha(raw),"raw_bytes":len(raw),"classes":records}
def decide(arms,physical):
    # Calls only after independent protected physical receipt gate; these numerical
    # checks alone do not qualify an actual arm or authorize a release.
    need(len(arms)==len(physical)==4 and len({a["group"] for a in arms})==1,"fixed ABBA group")
    need([p["role"] for p in physical]==["baseline","candidate","candidate","baseline"] and all(p["verified"] is True for p in physical),"independent exact physical gate required")
    labels=[r["label"] for r in arms[0]["classes"]]
    need(all([r["label"] for r in a["classes"]]==labels for a in arms),"matched class inventory")
    if not all(r["adequate"] for a in arms for r in a["classes"]):
        return {"status":"HOLD_UNDERFLOOR","ratios":None,"local_holdout_p99_rescue":None,"global_tiny_p99_rescue":False,"underfloor":[[i,r["label"]] for i,a in enumerate(arms) for r in a["classes"] if not r["adequate"]]}
    failures=[];ratios=[];rescue=[]
    for o,n in ((0,1),(3,2)):
        for a,b in zip(arms[o]["classes"],arms[n]["classes"]):
            need((a["accepted"],a["deleted"],a["inserted"])==(b["accepted"],b["deleted"],b["inserted"]),"matched exact work")
            rr={"pair":[o,n],"label":a["label"],"qps":{},"latency":{}}
            for clk,lat in (("direct_ns","direct_latency"),("wall_ns","full_latency")):
                aa,bb=a[clk],b[clk];rr["qps"][clk]=[aa,bb]
                if 100*aa<95*bb or (a["target"] and 100*aa<110*bb):failures.append([o,n,a["label"],clk,"qps"])
                rr["latency"][lat]={}
                for p in ("p50","p95","p99"):
                    u,v=a[lat][p],b[lat][p];rr["latency"][lat][p]=[v,u]
                    if p in ("p95","p99") and (100*v>105*u or (a["target"] and p=="p95" and 100*v>90*u)):failures.append([o,n,a["label"],lat,p])
                    if a["target"] and p=="p99":rescue.append({"pair":[o,n],"label":a["label"],"clock":lat,"target_p99_reduction_10pct":100*v<=90*u})
            ratios.append(rr)
        for key in ("child_retained_rss","child_peak_hwm","aggregate_peak_rss"):
            a,b=physical[o][key],physical[n][key]
            need(type(a) is type(b) is int and min(a,b)>0,"exact raw memory receipts")
            if 100*b>105*a:failures.append([o,n,key,"memory"])
    return {"status":"HOLD_REGRESSION" if failures else "NUMERICAL_PASS_ONLY","failures":failures,"ratios":ratios,"automatic_merge":False,"local_holdout_p99_rescue":None if not rescue else (not failures and all(v["target_p99_reduction_10pct"] for v in rescue)),"local_target_p99_pairs":rescue,"global_tiny_p99_rescue":False}

if __name__=="__main__":raise SystemExit(78)
