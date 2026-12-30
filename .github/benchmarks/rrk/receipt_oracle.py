"""Independent fixed relational oracle/parser; no product invocation."""
import hashlib,json,math,re,sys
from pathlib import Path
READY=b"B1_WORKLOAD_READY_V1\n"
MASK=(1<<64)-1
CAP=1048576
SAMPLE_COUNT=4096
TARGET_NS=130_000_000
# Observed minimum total timers across all four exact V2 ABBA arms.
PREVIOUS_MIN_NS={
    'SO_near_hit': 1280537,
    'SO_near_miss': 1049179,
    'SO_far_hit': 1312509,
    'SO_far_miss': 1066366,
    'SO_high_fanout': 1648406,
    'SO_same_key_no_anchor': 14555746,
    'SO_tiny_small_bucket': 600543,
    'SO_short': 767790,
    'SO_both_bound': 1103492,
    'SO_full_scan': 22155267,
    'OS_near_hit': 1287827,
    'OS_near_miss': 1056738,
    'OS_far_hit': 1283589,
    'OS_far_miss': 1046889,
    'OS_high_fanout': 1630082,
    'OS_same_key_no_anchor': 14318289,
    'OS_tiny_small_bucket': 591913,
    'OS_short': 750850,
    'OS_both_bound': 1127228,
    'OS_full_scan': 22130106,
}
def need(ok,msg):
    if not ok:raise ValueError(msg)
def expected():
    classes=[]
    # Derive expected query results via fixture relationships directly,
    # no graph input generation, ID assignment or cursor algorithm.
    for ns in ("SO","OS"):
        def term(part,i=0):return f"<urn:rrk-pair:{ns}:{part}:{i}>"
        def row(k,shape,v,j):
            t=(term("key",k),term("pred-"+shape),term(v,j))
            return t if ns=="SO" else t[::-1][0:1]+t[1:2]+t[0:1]
        def group(name,bags,count):
            h=14695981039346656037
            for bag in bags:
                for t in sorted(bag):
                    for item in t:
                        for b in item.encode("ascii")+b"\0":h=((h^b)*1099511628211)&MASK
                h=((h^255)*1099511628211)&MASK
            classes.append(dict(name=f"{ns}_{name}",probes=len(bags),rows=sum(map(len,bags)),digest=h,
                                warm=4*len(bags),samples=count))
        keys=[(i*1543)%2048*2 for i in range(256)]
        for shape,v,ofs in (("near","near",0),("far","far-pad",16384)):
            group(shape+"_hit",[[row(k,shape,v,k+ofs)] for k in keys],4096)
            group(shape+"_miss",[[] for k in keys],4096)
        fan=[(i*97)%128 for i in range(128)]
        group("high_fanout",[[row(k,"fanout","far-pad",k*96+j) for j in range(96)] if k%2==0 else [] for k in fan],2048)
        group("same_key_no_anchor",[[row(2000,"same","far-pad",j) for j in range(1300)]],1024)
        for name,shape,mod,step in (("tiny_small_bucket","tiny",14,11),("short","short",34,19)):
            keys2=[(i*step)%mod for i in range(128)]
            group(name,[[row(k,shape,"near",k)] if k%2==0 else [] for k in keys2],4096)
        group("both_bound",[[row(k,"near","near",k)] if i%2==0 else [] for i,k in enumerate(keys[:128])],4096)
        group("full_scan",[[row(k,"near","near",k) for k in range(0,4096,2)]],1024)
    for c in classes:
        old_samples=c["samples"];minimum=PREVIOUS_MIN_NS[c["name"]]
        denom=minimum*SAMPLE_COUNT
        stride=(TARGET_NS*old_samples+denom-1)//denom
        stride+=int(stride%2==0)
        c.update(old_samples=old_samples,old_min_sum_ns=minimum,samples=SAMPLE_COUNT,
                 stride=stride,calls=SAMPLE_COUNT*stride)
        need(stride%2==1 and math.gcd(stride,c["probes"])==1 and SAMPLE_COUNT%c["probes"]==0 and c["calls"]<=2_000_000,
             "fixed bounded uniform round-robin")
    need(len(classes)==20 and sum(c["samples"] for c in classes)==81920 and sum(c["calls"] for c in classes)==8273920,
         "oracle exact class/call/sample total")
    return classes
def parse(raw):
    need(type(raw) is bytes and len(raw)<=CAP and raw.endswith(b"\n"),"bounded terminated receipt")
    text=raw.decode("ascii");lines=text.splitlines()
    want=expected()
    need(len(lines)==43 and lines[:2]==["B1_WORKLOAD_READY_V1","RRK LONG V1"],"exact readiness/version/class framing")
    out=[];total=0
    for i,c in enumerate(want):
        prefix=f"CLASS {c['name']} {c['probes']} {c['rows']} {c['digest']} {c['warm']} {c['calls']} {c['samples']} {c['stride']}"
        match=re.fullmatch(re.escape(prefix)+r" ([1-9][0-9]{0,11})",lines[2+2*i])
        need(match is not None,"exact independent class and fixed sample schedule")
        elapsed=int(match[1])
        line=lines[3+2*i].split(" ")
        need(line[0]=="NS" and len(line)==c["samples"]+1,"exact raw sampled latency count")
        need(all(re.fullmatch(r"[1-9][0-9]{0,9}",x) for x in line[1:]),"bounded positive integer ns")
        values=list(map(int,line[1:]));need(max(values)<10_000_000_000,"sample bound")
        sampled_sum=sum(values);need(sampled_sum<=elapsed<180_000_000_000,"all-call timer includes every sampled timer")
        sorted_=sorted(values);n=len(values);total+=elapsed
        out.append({**c,"sampled_p50_ns":sorted_[math.ceil(n*.5)-1],"sampled_p95_ns":sorted_[math.ceil(n*.95)-1],
                    "sampled_p99_ns":sorted_[math.ceil(n*.99)-1],"timed_qps_all_calls":c["calls"]*1e9/elapsed,
                    "sum_ns_all_calls":elapsed,"sum_ns_sampled":sampled_sum,
                    "adequate_all_call_duration":elapsed>=100_000_000})
    m=re.fullmatch(r"DONE 20 8273920 81920 ([1-9][0-9]{0,11})",lines[-1])
    need(m is not None and total<=int(m[1])<180_000_000_000,"complete bounded body and summed all-call clock")
    return dict(kind="rrk-long-cursor-exact-receipt-v1",raw_sha256=hashlib.sha256(raw).hexdigest(),
                wall_ns=int(m[1]),classes=out)
def synthetic():
    lines=["B1_WORKLOAD_READY_V1","RRK LONG V1"]
    for c in expected():
        elapsed=max(c["calls"]*1000,200_000_000)
        lines.append(f"CLASS {c['name']} {c['probes']} {c['rows']} {c['digest']} {c['warm']} {c['calls']} {c['samples']} {c['stride']} {elapsed}")
        lines.append("NS"+" 1000"*c["samples"])
    lines.append("DONE 20 8273920 81920 40000000000")
    return ("\n".join(lines)+"\n").encode()
if __name__=='__main__':
    if len(sys.argv)==2:
        print(json.dumps(parse(Path(sys.argv[1]).read_bytes()),indent=2))
    else:
        need(len(sys.argv)==1,"usage [receipt-path]")
        good=synthetic();positive=parse(good)
        first=expected()[0]
        head=f"CLASS {first['name']} {first['probes']} {first['rows']} {first['digest']} {first['warm']} {first['calls']} {first['samples']} {first['stride']} {max(first['calls']*1000,200_000_000)}".encode()
        bad=[good[:-1],good.replace(b"B1_WORKLOAD_READY_V1",b"B1_WORKLOAD_READY_V2",1),
             good.replace(b"SO_near_hit 256 256",b"SO_near_hit 256 255",1),
             good.replace(b"NS 1000",b"NS 0",1),good.replace(b"NS 1000",b"NS 10000000000",1),
             good.replace(b"NS 1000 1000",b"NS 1000",1),good.replace(b"DONE 20 8273920",b"DONE 20 8273919",1),good+b"X\n",
             good.replace(b"DONE 20 8273920 81920 40000000000",b"DONE 20 8273920 81920 1"),b"x"*(CAP+1),
             good.replace(head,head.rsplit(b" ",1)[0]+b" 100",1),
             good.replace(head,head.replace(f" {first['stride']} ".encode(),f" {first['stride']+2} ".encode()),1)]
        for raw in bad:
            try:parse(raw)
            except (ValueError,UnicodeError):continue
            raise AssertionError("bad receipt accepted")
        print(json.dumps(dict(kind="synthetic-long-oracle-only",raw_bytes=len(good),classes=expected(),
                              positive=1,negative_rejected=len(bad))))
