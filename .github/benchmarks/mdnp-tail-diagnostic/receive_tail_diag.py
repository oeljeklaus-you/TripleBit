"""Exact bounded parser for the three-control MDNP tail diagnostic; never a performance gate."""
import hashlib,json,math,re,struct
CAP=1048576
ARM_NS=180000000000
BODY_NS=175000000000
ROSTER=("T04_all_missing","C02_dense_changed","C03_sparse_known_absent")
EXPECTED_SHA="e5fb7d2917678b97b135643711fd806a5398b8d94c2a56932ae32712621c44c8"
SAMPLE=struct.Struct("<IQQIIBB")
def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def uint(s):
    need(type(s) is bytes and re.fullmatch(rb"(?:0|[1-9][0-9]*)",s) is not None,"canonical decimal")
    x=int(s);need(x<1<<64,"uint64");return x
def pct(xs,p):
    need(type(xs) is list and len(xs)==1024,"exact fixed samples")
    return sorted(xs)[(len(xs)*p+99)//100-1]
def ordinals(n):
    v=sorted(2*((2*j+1)*(n//2)//1024)+p for p in range(2) for j in range(512))
    need(len(v)==len(set(v))==1024 and v[-1]<n,"exact original ordinals");return v
def parse(raw,fixture):
    need(type(raw) is bytes and 0<len(raw)<=CAP and type(fixture) is bytes and sha(fixture)==EXPECTED_SHA,"bounded exact diagnostic and original fixture")
    expected=[x for x in json.loads(fixture) if x["label"] in ROSTER]
    need(tuple(x["label"] for x in expected)==ROSTER and [x["count"] for x in expected]==[65536,4096,4096],"fixed three original classes")
    header=b"B1_WORKLOAD_READY_V1\n";need(raw.startswith(header),"original prework barrier header")
    pos=len(header)
    def line():
        nonlocal pos
        e=raw.find(b"\n",pos);need(e>=pos and e-pos<=512,"bounded complete line")
        v=raw[pos:e];pos=e+1;return v
    start=line().split(b" ");need(len(start)==2 and start[0]==b"MDNP_TAIL_DIAG_START","exact clock resolution header")
    res=uint(start[1]);need(0<res<1000000000,"valid clock resolution")
    rows=[]
    for x in expected:
        h=line().split(b" ");need(len(h)==11 and h[0]==b"MDNP_TAIL_DIAG_CLASS" and h[1]==x["label"].encode("ascii"),"exact ordered diagnostic class")
        n,d,a,direct,wall=map(uint,h[2:7]);need((n,d,a)==(x["count"],x["deleted"],x["inserted"]) and 0<direct<=wall and wall<BODY_NS and uint(h[10])==1024,"exact accepted typed counts and bounded elapsed")
        need(h[7:10]==[x[k].encode("ascii") for k in ("seed_sha","final_sha","receipt_sha")],"exact original semantic digests")
        end=pos+1024*SAMPLE.size;need(end<len(raw) and raw[end:end+1]==b"\n","exact 30-byte sample record closure")
        samples=list(SAMPLE.iter_unpack(raw[pos:end]));pos=end+1
        want=ordinals(n);need([s[0] for s in samples]==want and sha((" ".join(map(str,want))+"\n").encode())==x["sample_sha"],"exact original sample ordinal digest")
        need(all(0<s[1]<BODY_NS and 0<=s[2]<BODY_NS and (s[5],s[6])==tuple(x["counts"][s[0]%2]) for s in samples),"exact positive wall, bounded enclosing CPU, unchanged receipt")
        need(sum(s[1] for s in samples)<=direct,"sample wall totals enclosed")
        sw=[s[1] for s in samples]; cpu=[s[2] for s in samples]; gap=[max(0,s[1]-s[2]) for s in samples]
        top=sorted(samples,key=lambda s:(s[1],s[0]))[-11:]
        rows.append({"label":x["label"],"accepted":n,"sample_count":1024,
          "stage_wall":{str(p):pct(sw,p) for p in (50,95,99)},
          "enclosing_cpu":{str(p):pct(cpu,p) for p in (50,95,99)},
          "wall_minus_enclosing_cpu_lower":{str(p):pct(gap,p) for p in (50,95,99)},
          "top11_ordinal":[s[0] for s in top],
          "top11_switch_positive":sum(bool(s[3] or s[4]) for s in top),
          "top11_involuntary_positive":sum(bool(s[4]) for s in top),
          "total_switch_positive":sum(bool(s[3] or s[4]) for s in samples),
          "total_involuntary_positive":sum(bool(s[4]) for s in samples)})
    need(line()==b"MDNP_TAIL_DIAG_TERMINAL 3" and pos==len(raw),"exact diagnostic terminal and EOF")
    return {"classes":rows,"clock_resolution_ns":res,"accepted":sum(x["accepted"] for x in rows),"samples":sum(x["sample_count"] for x in rows),"diagnostic_only":True,"performance_claim":False}
