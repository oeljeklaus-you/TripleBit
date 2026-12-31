"""NONLAUNCHABLE pure Posting performance receipt contract. No guard integration or execution."""
import struct
from fractions import Fraction
from hashlib import sha256

READY=b"B1_WORKLOAD_READY_V1\n"
ORDER=("off","on","on","off")
TARGETS=(2,3,4,5)
CONTROLS=(1,6,7,8)
FLOOR_NS=100_000_000
ARM_BODY_NS=175_000_000_000
ARM_TOTAL_NS=180_000_000_000
BATCH_TOTAL_NS=720_000_000_000
AGG_RSS_MAX=1_073_741_824
AS_SOFT=268_435_456
ACTUAL_PROTECTED_ROLE_PINS=None
ACTUAL_PROVIDER_AND_ROOT_REVIEW=None

def need(ok,message):
    if not ok:raise ValueError(message)

def _decode_guarded(raw,stderr,code,verifier):
    """Pure fixed-frame parser, not a physical receipt or authority validator."""
    need(type(raw) is bytes and raw.startswith(READY),"exact leading READY")
    # No searching, replacement, trimming, or acceptance of a duplicate READY.
    body=raw[len(READY):]
    need(len(body)==20468 and len(raw)<=65536,"exact single protected payload")
    parsed=verifier.receive(body,stderr,code)
    off=12
    out=[]
    for row in parsed:
        header=verifier.HEADER.unpack_from(body,off);off+=verifier.HEADER.size
        ns=header[5];samples=struct.unpack_from("<"+"I"*ns,body,off);off+=4*ns
        need(row["sample_count"]==ns,"exact full raw samples")
        need(sum(samples)+(header[3]-ns)<=header[8],"positive minimum for every unsampled attempt")
        item=dict(row)
        item["stage_qps_exact"]=[row["stage_qps_exact"].numerator,row["stage_qps_exact"].denominator]
        item["serial_loop_qps_exact"]=[row["serial_loop_qps_exact"].numerator,row["serial_loop_qps_exact"].denominator]
        item["samples_ns"]=list(samples)
        out.append(item)
    need(body[off:]==b"TBPM1END","exact complete measured frames")
    return {"verified":True,"synthetic_private_serial_only":True,"raw_stdout_sha256":sha256(raw).hexdigest(),"body_sha256":sha256(body).hexdigest(),"classes":out,"body_bytes":len(body)}

def receive_actual(*args,**kwargs):
    # No launch or caller-provided arbitrary role/authority pin. Exact root
    # external review and actual protected receiver adapter are still missing.
    need(ACTUAL_PROTECTED_ROLE_PINS is not None and ACTUAL_PROVIDER_AND_ROOT_REVIEW is not None,"HOLD missing protected role, provider and root review")
    raise ValueError("HOLD no actual physical receiver integration")

def frac(pair):
    need(type(pair) is list and len(pair)==2 and all(type(x) is int and x>0 for x in pair),"exact rational")
    return Fraction(*pair)

def ratio(c,a):
    return Fraction(c,a)

def encoded(x):
    return [x.numerator,x.denominator]

def _decision_model(arms,batch_ns):
    # Inputs MUST be outputs of a future exact independent physical/provenance
    # receiver; this function alone cannot verify guard/child/source authority.
    need(type(arms) is list and len(arms)==4 and tuple(a["role"] for a in arms)==ORDER,"exact externally bound ABBA")
    need(type(batch_ns) is int and 0<batch_ns<=BATCH_TOTAL_NS,"inclusive batch cap")
    need(all(type(a["arm_ns"]) is int and 0<a["arm_ns"]<=ARM_TOTAL_NS and type(a["body_upper_ns"]) is int and 0<a["body_upper_ns"]<=ARM_BODY_NS and a["body_upper_ns"]<=a["arm_ns"] and type(a["retained_rss"]) is int and 0<a["retained_rss"]<=a["child_hwm"] and type(a["child_hwm"]) is int and 0<a["child_hwm"]<=AS_SOFT and type(a["aggregate_peak"]) is int and 0<a["aggregate_peak"]<=AGG_RSS_MAX for a in arms),"bounded measured physical envelope")
    need(sum(a["arm_ns"] for a in arms)<=batch_ns,"serial arm sum within batch")
    keys=("scene","accepted","deleted","inserted","sample_count")
    for a in arms:
        need(len(a["classes"])==8 and tuple(x["scene"] for x in a["classes"])==tuple(range(1,9)),"fixed class order")
        need(sum(x["class_wall_ns"] for x in a["classes"])<=a["body_upper_ns"],"all measured class wall within actual G-to-stop")
    base=arms[0]["classes"]
    need(all(all(tuple(x[k] for k in keys)==tuple(y[k] for k in keys) for x,y in zip(a["classes"],base)) for a in arms),"same accepted operation inventory")
    if not all(x["direct_ns"]>=FLOOR_NS and x["class_wall_ns"]>=FLOOR_NS and x["adequate"] is True for a in arms for x in a["classes"]):
        return {"status":"HOLD_UNDERFLOOR","ratios":None,"automatic_merge":False,"no_automatic_merge":True}
    pairs=[];violations=[]
    for ai,bi in ((0,1),(3,2)):
        a,b=arms[ai],arms[bi]
        classes=[]
        for x,y in zip(a["classes"],b["classes"]):
            qd=frac(y["stage_qps_exact"])/frac(x["stage_qps_exact"])
            qw=frac(y["serial_loop_qps_exact"])/frac(x["serial_loop_qps_exact"])
            pp={k:ratio(y[k],x[k]) for k in ("p50_ns","p95_ns","p99_ns")}
            if min(qd,qw)<Fraction(95,100) or max(pp.values())>Fraction(105,100):
                violations.append([ai,bi,x["scene"],"regression"])
            if x["scene"] in TARGETS and (min(qd,qw)<Fraction(110,100) or pp["p95_ns"]>Fraction(90,100)):
                violations.append([ai,bi,x["scene"],"target"])
            classes.append({"scene":x["scene"],"stage_qps_ratio":encoded(qd),"loop_qps_ratio":encoded(qw),**{k+"_ratio":encoded(t) for k,t in pp.items()}})
        memory={k:ratio(b[k],a[k]) for k in ("retained_rss","child_hwm","aggregate_peak")}
        for k,t in memory.items():
            if t>Fraction(105,100):violations.append([ai,bi,k,"regression"])
        pairs.append({"off_index":ai,"on_index":bi,"classes":classes,"memory_ratios":{k:encoded(t) for k,t in memory.items()}})
    return {"status":"HOLD_REGRESSION_OR_TARGET" if violations else "MODEL_ONLY_GATE_PASS_REQUIRES_ACTUAL_PROTECTED_REVIEW","pairs":pairs,"violations":violations,"automatic_merge":False,"no_automatic_merge":True}

def decide_actual(*args,**kwargs):
    raise ValueError("HOLD actual source and independent physical/provider/root binding incomplete")
