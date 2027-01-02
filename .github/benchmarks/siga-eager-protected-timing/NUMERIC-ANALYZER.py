"""Strict prospective SIGA fixed-arm timing parser. Never starts a process.
Original per-arm physical custody remains a separate required gate."""
import hashlib, re
from fractions import Fraction
CAP=65536
MAX_CALL_NS=175_000_000_000
MIN_GROUP_ACTION_NS=100_000_000
WARMUPS=4
SAMPLES=64
CASES=(
 ("S1024_ONE",1024,1,1,"target"),("S1024_EIGHT",1024,1,8,"target"),
 ("S1024_NINE",1024,1,9,"control"),("S1024_NOOP",1024,1,1,"control"),
 ("S8192_ONE",8192,2,1,"target"),("S8192_EIGHT",8192,2,8,"target"),
 ("S8192_NINE",8192,2,9,"control"),("S8192_NOOP",8192,2,1,"control"),
 ("D32768_ONE",32768,16,1,"target"),("D32768_EIGHT",32768,16,8,"target"),
 ("D32768_NINE",32768,16,9,"control"),("D32768_NOOP",32768,16,1,"control"),
 ("D8704_HIGH17",8704,17,1,"control"),("S8192_RAW65",8192,2,1,"control"))
ORDERS=("OFF ON ON OFF","ON OFF OFF ON","OFF ON ON OFF","ON OFF OFF ON")
def need(ok,message):
    if not ok:raise ValueError(message)
def parse(raw,role):
    need(role in ("OFF","ON") and type(raw) is bytes and 0<len(raw)<=CAP and raw.endswith(b'\n') and all(b==10 or 32<=b<=126 for b in raw),"bounded exact ASCII arm wire")
    lines=raw.decode("ascii").split("\n")[:-1]
    need(len(lines)==2+len(CASES)*(1+SAMPLES) and lines[0]==f"SIGA_CLEAN_WRITE_V1 {role} {len(CASES)} {WARMUPS} {SAMPLES}" and lines[-1]==f"DONE {len(CASES)}","exact complete arm roster")
    out={};pos=1
    for key,size,degree,k,kind in CASES:
        need(lines[pos]==f"CASE {key} {size} {degree} {k} {WARMUPS} {SAMPLES}","exact case shape "+key);pos+=1
        left=[];right=[]
        for i in range(SAMPLES):
            row=re.fullmatch(r"PAIR (0|[1-9][0-9]?) ([1-9][0-9]{0,11}) ([1-9][0-9]{0,11})",lines[pos]);pos+=1
            need(row is not None and int(row[1])==i,"exact sample order")
            a,b=int(row[2]),int(row[3]);need(max(a,b)<=MAX_CALL_NS,"positive bounded samples")
            left.append(a);right.append(b)
        out[key]=(left,right)
    need(sum(sum(a)+sum(b) for a,b in out.values())<=MAX_CALL_NS,"measured time fits original body bound")
    return out
def nearest(values,percent):
    need(len(values)==2*SAMPLES and percent in (95,99),"fixed group sample count")
    return sorted(values)[(len(values)*percent+99)//100-1]
def ratio(a,b):
    return [a,b] # exact numerator, denominator; never rounded for decision
def assess(groups):
    """Only numeric assessment; caller must independently bind actual raw arm identities,
    provider first-attempt, clean compiler and process/resource/cleanup receipts."""
    need(type(groups) is list and len(groups)==4,"exact four independently bound groups")
    result=[];ok=True
    seen_digests=set()
    for group,expected in zip(groups,ORDERS):
        need(type(group) is list and len(group)==4,"four fixed alternating arms")
        byrole={"OFF":[],"ON":[]};rss={"OFF":[],"ON":[]}
        for item,role in zip(group,expected.split()):
            need(type(item) is dict and set(item)=={"role","stdout","max_rss_kib","identity"} and item["role"]==role,"exact arm shape and role")
            # Identity is independently supplied by original physical receiver, not by stdout.
            i=item["identity"]
            need(type(i) is str and i not in seen_digests and re.fullmatch(r"[0-9a-f]{64}",i),"distinct externally bound arm identity");seen_digests.add(i)
            memory=item["max_rss_kib"];need(type(memory) is int and 0<memory<=1048576,"original absolute RSS cap")
            byrole[role].append(parse(item["stdout"],role));rss[role].append(memory)
        rss_ok=100*max(rss["ON"])<=105*max(rss["OFF"]);ok&=rss_ok
        detail=[];counts={"pass":0,"underfloor":0,"numeric_hold":0}
        for key,size,degree,k,kind in CASES:
            for index,action in enumerate(("insert","delete")):
                a=sum((arm[key][index] for arm in byrole["OFF"]),[]);b=sum((arm[key][index] for arm in byrole["ON"]),[])
                sa,sb=sum(a),sum(b);pa,pb=nearest(a,95),nearest(b,95);qa,qb=nearest(a,99),nearest(b,99)
                floor=min(sa,sb)>=MIN_GROUP_ACTION_NS
                if kind=="target":
                    good=(100*sa>=110*sb and 100*pb<=95*pa and 100*qb<=105*qa)
                else:
                    good=(100*sa>=95*sb and 100*pb<=105*pa and 100*qb<=105*qa)
                status="underfloor" if not floor else "pass" if good else "numeric_hold";counts[status]+=1;ok&=status=="pass"
                detail.append({"case":key,"action":action,"kind":kind,"samples_each":2*SAMPLES,"off_sum_ns":sa,"on_sum_ns":sb,
                    "throughput_ratio_on_over_off":ratio(sa,sb),"p95_ratio_on_over_off":ratio(pb,pa),"p99_ratio_on_over_off":ratio(qb,qa),"status":status})
        result.append({"order":expected,"rss_off_kib":rss["OFF"],"rss_on_kib":rss["ON"],"rss_max_pair_ratio":ratio(max(rss["ON"]),max(rss["OFF"])),"rss_pass":rss_ok,"counts":counts,"cases":detail})
    return {"status":"NUMERIC_PASS_ONLY" if ok else "NUMERIC_HOLD","groups":result,
        "native_performance_requires_independent_physical_source_custody":True,"merge_authorized":False}
