"""Independent mathematical class oracle and bounded raw receipt parser."""
import functools,hashlib,json,math,re,sys
from pathlib import Path
MASK=(1<<64)-1
CAP=1048576
TARGET_NS=150_000_000
PREVIOUS_MIN_NS={'SO_early_hit': 32233208, 'SO_early_miss': 30678867, 'SO_mid_hit': 61357936, 'SO_mid_miss': 59753857, 'SO_late_hit': 43614750, 'SO_late_miss': 42751945, 'SO_small': 5409455, 'SO_sparse': 3525059, 'SO_dense': 12624945, 'OS_early_hit': 32182152, 'OS_early_miss': 30454708, 'OS_mid_hit': 61884062, 'OS_mid_miss': 60309894, 'OS_late_hit': 43692412, 'OS_late_miss': 42500473, 'OS_small': 5160450, 'OS_sparse': 3721356, 'OS_dense': 12522732, 'overlap': 1459048923, 'disjoint': 291975592, 'small_overlap': 1903372, 'SO_variable': 732627422, 'OS_variable': 646161261, 'small_variable': 2456597, 'sparse_variable': 1331584, 'full_scan_p': 135933, 'SO_enum': 7833810, 'OS_enum': 7871831}
def need(ok,msg):
    if not ok:raise ValueError(msg)
def term(part,i=0):return f"<urn:sprc-read:{part}:{i}>"
def row(s,p,o,oi=0):return (term(s),term("p",p),term(o,oi))
def fnv(payload):
    h=14695981039346656037
    for b in payload:h=((h^b)*1099511628211)&MASK
    return h
def num(n):return n.to_bytes(8,"little")
def string(v):return v.encode("ascii")+b"\0"
@functools.lru_cache(maxsize=1)
def expected():
    classes=[]
    def add(name,kind,ops,rows,digest,samples):
        classes.append(dict(name=name,kind=kind,ops=ops,rows=rows,digest=digest,warm=16,samples=samples))
    for direction in ("SO","OS"):
        for label,start in (("early",0),("mid",2048),("late",4032)):
            for hit in (True,False):
                keys=[2*(start+i*29%64)+(0 if hit else 1) for i in range(256)]
                values=[0 if not hit else (1 if direction=="OS" else 2+(k<32)) for k in keys]
                add(f"{direction}_{label}_{'hit' if hit else 'miss'}","degree_batch",256,sum(values),fnv(b"".join(map(num,values))),4096)
        for shape in ("small","sparse","dense"):
            if shape=="small":values=[int(i*11%32<16) for i in range(256)]
            elif shape=="sparse":values=[int((i//10)%2==0) for i in range(256)]
            else:values=[int(i%2==0) for i in range(256)]
            add(f"{direction}_{shape}","degree_batch",256,sum(values),fnv(b"".join(map(num,values))),2048)
    def cursor(name,rows):
        rows=sorted(rows)
        add(name,"cursor",1,len(rows),fnv(b"".join(string(v) for r in rows for v in r)),1024)
    evens=range(0,8192,2)
    target=[row("hub",i,"target") for i in evens]
    overlap=[row("hub",i,"small-overlap") for i in range(0,32,2)]
    cursor("overlap",target)
    cursor("disjoint",[])
    cursor("small_overlap",overlap)
    cursor("SO_variable",target+overlap+[row("hub",i,"extra",i) for i in evens])
    cursor("OS_variable",target)
    cursor("small_variable",[row("small-s",i,"small-o") for i in range(16)])
    cursor("sparse_variable",[row("sparse-s",i*1700,"sparse-o") for i in range(10)])
    cursor("full_scan_p",[row("seed-s",0,"seed-o"),row("hub",0,"target"),row("hub",0,"extra"),
                          row("hub",0,"small-overlap"),row("small-s",0,"small-o"),row("sparse-s",0,"sparse-o"),row("dense-s",0,"dense-o")])
    for direction in ("SO","OS"):
        pairs=sorted((term("p",i),1 if direction=="OS" else 2+(i<32)) for i in evens)
        add(direction+"_enum","enum",1,len(pairs),fnv(b"".join(string(p)+num(n) for p,n in pairs)),1024)
    for c in classes:
        old=c["samples"];minimum=PREVIOUS_MIN_NS[c["name"]]
        samples=2048 if c["kind"]!="degree_batch" and minimum<100_000_000 else old
        stride=max(1,(TARGET_NS*old+minimum*samples-1)//(minimum*samples))
        c.update(old_samples=old,old_min_sum_ns=minimum,samples=samples,stride=stride,calls=samples*stride)
        need(1024<=samples<=4096 and 0<stride and c["calls"]<=2_000_000,"exact bounded fixed sampling")
    need(len(classes)==28 and sum(c["samples"] for c in classes)==77824 and sum(c["calls"] for c in classes)==1974272,"oracle exact class/call/sample count")
    return classes
def parse(raw,mode):
    need(type(raw) is bytes and len(raw)<=CAP and raw.endswith(b"\n"),"bounded receipt")
    need(mode in ("OFF","ON"),"policy")
    lines=raw.decode("ascii").splitlines()
    need(len(lines)==59 and lines[:2]==["B1_WORKLOAD_READY_V1","SPRC LONG READ V1 "+mode],"exact framing")
    out=[];total=0
    for i,c in enumerate(expected()):
        head=f"CLASS {c['name']} {c['kind']} {c['ops']} {c['rows']} {c['digest']} {c['warm']} {c['calls']} {c['samples']} {c['stride']}"
        match=re.fullmatch(re.escape(head)+r" ([1-9][0-9]{0,11})",lines[2+2*i])
        need(match is not None,"exact oracle and fixed schedule")
        elapsed=int(match[1])
        line=lines[3+2*i].split(" ")
        need(line[0]=="NS" and len(line)==c["samples"]+1,"exact samples")
        need(all(re.fullmatch(r"[1-9][0-9]{0,9}",x) for x in line[1:]),"sample ns encoding")
        values=sorted(map(int,line[1:]));n=len(values);sampled_sum=sum(values);total+=elapsed
        need(sampled_sum<=elapsed<180_000_000_000,"bounded all-call sum includes sampled timers")
        need(max(values)<10_000_000_000,"sample cap")
        out.append({**c,"sample_unit":"batch" if c["kind"]=="degree_batch" else "query",
                    "sampled_p50_ns":values[math.ceil(n*.5)-1],"sampled_p95_ns":values[math.ceil(n*.95)-1],
                    "sampled_p99_ns":values[math.ceil(n*.99)-1],"timed_ops_per_second_all_calls":c["calls"]*c["ops"]*1e9/elapsed,
                    "sum_ns_all_calls":elapsed,"sum_ns_sampled":sampled_sum,"adequate_all_call_duration":elapsed>=100_000_000})
    m=re.fullmatch(r"DONE 28 1974272 77824 ([1-9][0-9]{0,11})",lines[-1])
    need(m is not None and total<=int(m[1])<180_000_000_000,"exact completion and bounded body")
    return dict(kind="SPRC long read exact receipt v1",raw_sha256=hashlib.sha256(raw).hexdigest(),mode=mode,wall_ns=int(m[1]),classes=out)
def synthetic(mode):
    lines=["B1_WORKLOAD_READY_V1","SPRC LONG READ V1 "+mode]
    for c in expected():
        lines.append(f"CLASS {c['name']} {c['kind']} {c['ops']} {c['rows']} {c['digest']} {c['warm']} {c['calls']} {c['samples']} {c['stride']} {c['calls']*1000}")
        lines.append("NS"+" 1000"*c["samples"])
    lines.append("DONE 28 1974272 77824 4000000000")
    return ("\n".join(lines)+"\n").encode()
if __name__=="__main__":
    if len(sys.argv)==3:
        print(json.dumps(parse(Path(sys.argv[1]).read_bytes(),sys.argv[2]),indent=2))
    else:
        need(len(sys.argv)==1,"usage [receipt-path mode]")
        good=synthetic("OFF");positive=[parse(synthetic(m),m) for m in ("OFF","ON")]
        first=expected()[0]
        bad=(good[:-1],good.replace(b"B1_WORKLOAD_READY_V1",b"B1_WORKLOAD_READY_V2",1),
             good.replace(b"SPRC LONG READ V1 OFF",b"SPRC LONG READ V1 ON",1),
             good.replace(str(first["digest"]).encode(),b"0",1),
             good.replace(b"NS 1000",b"NS 0",1),
             good.replace(b"NS 1000",b"NS 10000000000",1),
             good.replace(b"NS 1000 1000",b"NS 1000",1),
             good.replace(b"DONE 28 1974272 77824",b"DONE 28 1974272 77823"),good+b"X\n",
             good.replace(f" {first['calls']} {first['samples']} {first['stride']} ".encode(), f" {first['calls']} {first['samples']} {first['stride']+1} ".encode(),1),
             good.replace(f" {first['calls']*1000}\nNS".encode(),b" 1\nNS",1),
             good.replace(b"DONE 28 1974272 77824 4000000000",b"DONE 28 1974272 77824 1"),b"x"*(CAP+1))
        for r in bad:
            try:parse(r,"OFF")
            except (ValueError,UnicodeError):continue
            raise AssertionError("negative receipt accepted")
        print(json.dumps(dict(kind="synthetic long oracle only",raw_bytes=len(good),classes=expected(),positive=len(positive),negative_rejected=len(bad))))
