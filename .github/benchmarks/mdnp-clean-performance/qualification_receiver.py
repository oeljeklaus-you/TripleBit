"""MDNP exact clean same-entry untimed receiver, no native work or timing metrics."""
import hashlib
HEADER=b"B1_WORKLOAD_READY_V1\n"
CAP=1048576
def need(ok,why):
    if not ok:raise ValueError(why)
def sha(b):return hashlib.sha256(b).hexdigest()
def model(oracle,expected,timing,s2,mode):
    need(type(s2) is type(mode) is int and s2 in (0,1) and mode in (0,1),"exact separate S2 and MDNP role")
    timing.fixture_classes(expected)
    need(expected==oracle.specs(),"exact independent original fixture oracle")
    lines=["MDNP_QUALIFY_V1 %d %d 20 40"%(s2,mode)]
    seeds={"small":oracle.small,"emptied":oracle.small-{oracle.empty},"dense":oracle.dense,"sparse":oracle.sparse}
    for ordinal,x in enumerate(expected):
        base=set(seeds[x["kind"]]);cur=set(base);probe=tuple(x["probe"])
        need(len(base)==x["initial_count"] and oracle.sha(oracle.text(base))==x["seed_sha"],"exact initial graph")
        for i,(d,a) in enumerate(x["counts"]):
            if d:need(probe in cur,"exact deleted known triple");cur.remove(probe)
            if a:need(probe not in cur,"exact inserted absent triple");cur.add(probe)
            lines.append("MDNP_QUALIFY_STAGE %d %d %s %d %d %d %d %d %s %s %s"%(ordinal,x["group"],x["label"],i,d,a,len(cur),len(base),oracle.sha(oracle.text(cur)),oracle.sha(oracle.text(base)),sha(x["requests"][i].encode("utf-8"))))
        need(cur==base and oracle.sha(oracle.text(cur))==x["final_sha"],"exact two-stage restored graph")
    lines+=["MDNP_UNTIMED "+x for x in timing.UNTIMED]
    lines+=["MDNP_UNTIMED_TERMINAL 10","MDNP_QUALIFY_TERMINAL 20 40 10"]
    return HEADER+("\n".join(lines)+"\n").encode("ascii")
def parse(raw,oracle,expected,timing,s2,mode):
    want=model(oracle,expected,timing,s2,mode)
    need(type(raw) is bytes and len(raw)==len(want)<=CAP and raw==want,"exact ordered qualification bytes, actual lexical digests, typed receipts and original untimed controls")
    return {"s2":s2,"mode":mode,"classes":20,"stages":40,"original_controls":10,"qualification_only":True,"performance_claim":False,"sha256":sha(raw),"bytes":len(raw)}
def paired(off,on,oracle,expected,timing,s2):
    a=parse(off,oracle,expected,timing,s2,0);b=parse(on,oracle,expected,timing,s2,1)
    need(off.splitlines()[2:]==on.splitlines()[2:],"exact same-state OFF/ON raw semantic letters and counts")
    return {"s2":s2,"roles":[a,b],"class_roles":40,"stage_roles":80,"original_control_roles":20,"qualification_only":True,"performance_claim":False}
def selftest(oracle,expected,timing):
    results=[]
    for s2 in (0,1):
        a,b=[model(oracle,expected,timing,s2,mode) for mode in (0,1)]
        result=paired(a,b,oracle,expected,timing,s2)
        bad=[b"",a[:-1],a+b"\n",b,a.replace(b"MDNP_QUALIFY_V1 "+str(s2).encode(),b"MDNP_QUALIFY_V1 "+str(1-s2).encode(),1),a.replace(b"T04_all_missing",b"T04_replaced",1),a.replace(b"MDNP_QUALIFY_STAGE 3 0",b"MDNP_QUALIFY_STAGE 4 0",1),a.replace(b"MDNP_QUALIFY_TERMINAL 20 40 10",b"MDNP_QUALIFY_TERMINAL 20 41 10",1),a.replace(b"MDNP_UNTIMED pre_cancel 0 0 1",b"MDNP_UNTIMED pre_cancel 0 0 0",1)]
        # Independent lexical and receipt mutations on the first stage line.
        parts=a.splitlines(keepends=True);row=parts[2].split()
        for j in (5,6,7,8,9,10,11):
            mut=parts.copy();fields=row.copy();fields[j]=b"0" if j<9 else b"0"*64
            if fields==row:fields[j]=b"1"
            mut[2]=b" ".join(fields)+b"\n";bad.append(b"".join(mut))
        for raw in bad:
            try:parse(raw,oracle,expected,timing,s2,0)
            except ValueError:pass
            else:raise AssertionError("malformed qualification accepted")
        results.append({"s2":s2,"roles":result["roles"],"rejects":len(bad),"modeled_only":True})
    return results
