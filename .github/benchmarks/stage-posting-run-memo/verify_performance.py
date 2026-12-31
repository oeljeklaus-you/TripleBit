"""Pure receiver for the nonlaunchable synthetic stage benchmark design."""
import struct
from fractions import Fraction

NATIVE_BODY_NS=175_000_000_000
MIN_CLASS_NS=100_000_000
MAX_OUTPUT=65536
# id, seed/final graph rows, operations, stride, effective deletes, inserts
EXPECTED=((1,8202,512,1,1024,1024),(2,4096,512,1,256,256),
          (3,8202,512,1,256,256),(4,2050,512,1,256,256),
          (5,3315,512,1,256,256),(6,2,16384,17,8192,8192),
          (7,4096,16384,17,0,0),(8,4096,512,1,256,256))
HEADER=struct.Struct("<6I4Q")

def need(ok,reason):
    if not ok:raise ValueError(reason)

def percentile(samples,n):
    ordered=sorted(samples)
    return ordered[(n*len(ordered)+99)//100-1]

def receive(raw,stderr,code):
    need(type(code) is int and code==0 and type(raw) is bytes and 0<len(raw)<=MAX_OUTPUT and stderr==b"","exact bounded native receipt")
    need(raw[:8]==b"TBPM1\x00\x00\x00" and raw[8:12]==struct.pack("<I",len(EXPECTED)),"exact frame count")
    off=12;out=[]
    for ordinal,rows,count,stride,deletes,inserts in EXPECTED:
        need(off+HEADER.size<=len(raw),"complete header")
        i,s,f,n,k,ns,d,a,total,wall=HEADER.unpack_from(raw,off);off+=HEADER.size
        need((i,s,f,n,k,d,a)==(ordinal,rows,rows,count,stride,deletes,inserts),"exact scene/operation/receipt identity")
        need(ns==(count+stride-1)//stride and off+4*ns<=len(raw),"exact fixed sample inventory")
        samples=struct.unpack_from("<"+"I"*ns,raw,off);off+=ns*4
        need(all(samples) and 0<sum(samples)<=total<=wall<=NATIVE_BODY_NS,"positive checked samples/direct/wall clocks")
        need(stride!=1 or sum(samples)==total,"full sample total exact")
        out.append({"scene":ordinal,"accepted":count,"deleted":deletes,"inserted":inserts,
                    "direct_ns":total,"class_wall_ns":wall,"sample_count":ns,
                    "adequate":total>=MIN_CLASS_NS and wall>=MIN_CLASS_NS,
                    "p50_ns":percentile(samples,50),"p95_ns":percentile(samples,95),"p99_ns":percentile(samples,99),
                    "stage_qps_exact":Fraction(count*1_000_000_000,total),
                    "serial_loop_qps_exact":Fraction(count*1_000_000_000,wall)})
    need(raw[off:]==b"TBPM1END","exact end/no trailing bytes")
    need(sum(x["class_wall_ns"] for x in out)<=NATIVE_BODY_NS,"aggregate measured class wall bound")
    return out

def compare(control,candidate):
    # No result if any class is below threshold. Independent process-level
    # guard/RSS/total-wall and exact role/source binding remain external.
    need(len(control)==len(candidate)==len(EXPECTED),"exact paired frame groups")
    need(all(a["scene"]==b["scene"] and a["accepted"]==b["accepted"] and a["deleted"]==b["deleted"] and a["inserted"]==b["inserted"] for a,b in zip(control,candidate)),"exact matched operation receipts")
    if not all(row["adequate"] for row in control+candidate):return {"status":"HOLD_UNDERFLOOR"}
    return {"status":"DIAGNOSTIC_ONLY_REQUIRES_TWO_INDEPENDENT_PAIRS_AND_RSS",
            "per_class":[{"scene":a["scene"],"stage_qps_ratio":b["stage_qps_exact"]/a["stage_qps_exact"],
                          "loop_qps_ratio":b["serial_loop_qps_exact"]/a["serial_loop_qps_exact"],
                          "p95_ratio":Fraction(b["p95_ns"],a["p95_ns"]),
                          "p99_ratio":Fraction(b["p99_ns"],a["p99_ns"])} for a,b in zip(control,candidate)]}

def selftest():
    # Fabricated clock bytes exercise parser only; never performance evidence.
    def model(short=False):
        raw=bytearray(b"TBPM1\x00\x00\x00"+struct.pack("<I",len(EXPECTED)))
        for ordinal,rows,count,stride,d,a in EXPECTED:
            ns=(count+stride-1)//stride;sample=1 if short else 500_000
            samples=[sample]*ns;total=count*sample;wall=total+1
            raw.extend(HEADER.pack(ordinal,rows,rows,count,stride,ns,d,a,total,wall))
            raw.extend(struct.pack("<"+"I"*ns,*samples))
        raw.extend(b"TBPM1END");return bytes(raw)
    good=model();x=receive(good,b"",0)
    need(len(x)==8 and all(r["adequate"] for r in x) and compare(x,x)["per_class"][0]["p99_ratio"]==1,"positive pure receiver")
    need(compare(x,receive(model(True),b"",0))["status"]=="HOLD_UNDERFLOOR","underfloor no promotion")
    bads=(good+b"x",good[:-1],good[:12]+struct.pack("<I",2)+good[16:],
          good[:12+HEADER.size]+b"\x00"*4+good[12+HEADER.size+4:],
          good[:12+24+16]+struct.pack("<Q",1)+good[12+24+24:])
    for bad in bads:
        try:receive(bad,b"",0)
        except ValueError:pass
        else:raise AssertionError("invalid synthetic model accepted")
    return len(good)
