"""MDNP clean performance independent closed binary receipt grammar. Pure draft, no files/ref/native."""
import hashlib, struct, math
HEADER=b"B1_WORKLOAD_READY_V1\n"; CAP=1048576; FLOOR=100000000
def need(ok,why):
    if not ok:raise ValueError(why)
GROUP_LABELS=[["T01_missing_subject","T02_missing_object","T03_missing_predicate","T04_all_missing","T05_predicate_only_as_subject","T06_predicate_only_as_object","T07_emptied"],["T08_dense_missing_subject","C01_dense_known_absent","C02_dense_changed"],["T09_sparse_missing_object","C03_sparse_known_absent","C04_sparse_changed"],["C05_known_absent","C06_literal_fallback","C07_nonascii_fallback","C08_small_changed","C09_set_missing_two","C10_multi_net_zero","C11_duplicate_insert"]]
TARGETS=frozenset(('T08_dense_missing_subject','T09_sparse_missing_object'))
def class_target(group,label):
    need(type(group) is int and 0<=group<4 and type(label) is str and label in GROUP_LABELS[group],"exact frozen class group")
    return label in TARGETS
def fixture_classes(expected):
    need(type(expected) is list and len(expected)==20 and all(type(x) is dict and type(x.get("group")) is int and type(x.get("label")) is str for x in expected),"typed complete fixture labels")
    need([(x["group"],x["label"]) for x in expected]==[(g,label) for g,labels in enumerate(GROUP_LABELS) for label in labels] and sum(class_target(x["group"],x["label"]) for x in expected)==2,"exact frozen 2-target/18-control fixture partition")
def sha(b):return hashlib.sha256(b).hexdigest()
def ordinals(N):
    out=sorted(2*((2*j+1)*(N//2)//1024)+p for p in (0,1) for j in range(512))
    need(len(out)==len(set(out))==1024 and out[-1]<N,"fixed sample order")
    return out
def percentile(seq,p):
    s=sorted(seq);return s[(len(s)*p+99)//100-1]
UNTIMED=("changed_literal_delete 1 0 0","empty_bucket_changed_delete 1 0 0","set_mixed 1 0 0","multi_delete_unknown_then_known 1 0 0","novel_insert 0 1 0","blank_insert 0 1 0","unsupported_where 0 0 1","malformed_input 0 0 1","original_workspace_budget 0 0 1","pre_cancel 0 0 1")
def expected_receipt(c,i):return tuple(c["counts"][i%2])
def parse(raw,expected,group):
    need(type(raw) is bytes and 0<len(raw)<=CAP and raw.startswith(HEADER),"exact protected READY and bounded raw")
    need(type(group) is int and 0<=group<4,"fixed group")
    fixture_classes(expected)
    offset=len(HEADER);records=[]
    def line():
        nonlocal offset
        i=raw.find(b"\n",offset)
        need(i>=0 and i-offset<=1024,"bounded frame header")
        v=raw[offset:i];offset=i+1
        return v.decode("ascii","strict")
    if group==3:
        for v in UNTIMED:need(line()=="MDNP_UNTIMED "+v,"exact untimed receipt order")
        need(line()=="MDNP_UNTIMED_TERMINAL 10","exact untimed terminal")
    for c in (x for x in expected if x["group"]==group):
        t=line().split(" ")
        need(len(t)==11 and t[:2]==["DSDM_CLASS",c["label"]],"exact class order/header")
        vals=t[2:7]
        need(all(v.isascii() and v.isdecimal() and str(int(v))==v for v in vals),"canonical decimal fields")
        N,d,a,direct,wall=map(int,vals)
        need((N,d,a)==(c["count"],c["deleted"],c["inserted"]) and 0<direct<=wall<=2**64-1 and all(0<=v<=2**64-1 for v in (N,d,a)),"exact work and positive dual clocks")
        need(t[7:]==[c["seed_sha"],c["final_sha"],c["receipt_sha"],"1024"],"exact expected seed/final/receipt digest and samples")
        wanted=ordinals(N)
        need(sha((" ".join(map(str,wanted))+"\n").encode())==c["sample_sha"],"independent ordinal pin")
        samples=[]
        for i in wanted:
            need(offset+22<=len(raw),"bounded binary frame")
            o,x,y,nd,na=struct.unpack_from("<IQQBB",raw,offset);offset+=22
            need(o==i and 0<x<=y and (nd,na)==expected_receipt(c,i),"exact sample ordinal, clocks and accepted receipt")
            samples.append((o,x,y,nd,na))
        need(raw[offset:offset+1]==b"\n","exact binary frame terminator");offset+=1
        sampled_direct=sum(s[1] for s in samples);sampled_full=sum(s[2] for s in samples)
        need(direct>=sampled_direct+N-1024 and (N!=1024 or direct==sampled_direct) and wall>=sampled_full+(direct-sampled_direct),"positive unsampled direct and enclosing combined clock")
        def stats(xs):return {name:percentile(xs,k) for name,k in (("p50",50),("p95",95),("p99",99))}
        records.append({"label":c["label"],"target":class_target(group,c["label"]),"accepted":N,"deleted":d,"inserted":a,"direct_ns":direct,"wall_ns":wall,"direct_qps_exact":[N*10**9,direct],"full_qps_exact":[N*10**9,wall],
                         "adequate":direct>=FLOOR and wall>=FLOOR,"sample_count":len(samples),"sample_sha256":sha(b"".join(struct.pack("<IQQBB",*s) for s in samples)),
                         "direct_latency":stats([s[1] for s in samples]),"full_latency":stats([s[2] for s in samples]),
                         "parity":[{"p":p,"direct":stats([s[1] for s in samples if s[0]%2==p]),"full":stats([s[2] for s in samples if s[0]%2==p])} for p in (0,1)]})
    need(len(records)==(7,3,3,7)[group] and line()==f"DSDM_CLEAN_STAGE_TERMINAL {group} {len(records)}" and offset==len(raw),"exact terminal, no trailing bytes")
    return {"group":group,"raw_sha256":sha(raw),"raw_bytes":len(raw),"classes":records}
def decide(arms,physical):
    # Calls only after independent protected physical receipt gate; these numerical
    # checks alone do not qualify an actual arm or authorize a release.
    need(type(arms) is list and type(physical) is list and len(arms)==len(physical)==4 and all(type(a) is dict and type(a.get("group")) is int and 0<=a["group"]<4 for a in arms) and len({a["group"] for a in arms})==1,"fixed typed ABBA group")
    group=arms[0]["group"]
    need([p["role"] for p in physical]==["off","on","on","off"] and all(p["verified"] is True for p in physical),"independent exact physical gate required")
    labels=GROUP_LABELS[group]
    need(all(type(a.get("classes")) is list and [r["label"] for r in a["classes"]]==labels and all(r["target"] is class_target(group,r["label"]) for r in a["classes"]) for a in arms),"exact class/target inventory for every arm")
    need(all(type(r[k]) is int for a in arms for r in a["classes"] for k in ("accepted","deleted","inserted","sample_count","direct_ns","wall_ns")) and all(r["sample_count"]==1024 and 0<r["direct_ns"]<=r["wall_ns"] and r["adequate"] is (r["direct_ns"]>=FLOOR and r["wall_ns"]>=FLOOR) for a in arms for r in a["classes"]),"exact typed work and dual-clock floor")
    if not all(r["adequate"] for a in arms for r in a["classes"]):
        return {"status":"HOLD_UNDERFLOOR","ratios":None,"underfloor":[[i,r["label"]] for i,a in enumerate(arms) for r in a["classes"] if not r["adequate"]]}
    failures=[];ratios=[]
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
            ratios.append(rr)
        for key in ("child_retained_rss","child_peak_hwm","aggregate_peak_rss"):
            a,b=physical[o][key],physical[n][key]
            need(type(a) is type(b) is int and min(a,b)>0,"exact raw memory receipts")
            if 100*b>105*a:failures.append([o,n,key,"memory"])
    return {"status":"HOLD_REGRESSION" if failures else "NUMERICAL_PASS_ONLY","failures":failures,"ratios":ratios,"automatic_merge":False}
