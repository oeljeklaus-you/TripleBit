"""Pure prospective raw validator; no source/compile/native/CI authority.
Usage: python receiver.py INVENTORY.json EXPECTED-MODEL.json ROLE stdout.txt
Source/compile/provider custody must be independently established; ROLE alone is not that proof.
"""
import base64,hashlib,json,re,sys
from pathlib import Path

CAP=64*1024
INV_SHA="803f922165100b2141410a2d822288dd4b036b69ed1b6ea242299736d29207df"
MODEL_SHA="77c793cdc623b2968155525f9f7aaf9cf54904e95d37476f3a6d3651db1e1549"
ROLES={"OLD":89,"OFF":89,"ON":89,"ON_DIAG":113}
FIELDS=("claimed planned os terminal n blocks headers header_rows upper hom mixed "
        "flush accepted accepted_rows scanned emitted arms rows preclear clear residual "
        "capacity peak destroyed fired group_scope cleared fault stopped reject_count reject_bytes reject_remaining").split()
BOOL=("claimed planned os destroyed fired group_scope cleared stopped").split()
FAULTS={"header":1,"homogeneous":2,"mixed-after-accepted":3,"flush":4,"complete":5,"allocation":6}
UINT=re.compile(r"0|[1-9][0-9]*",re.ASCII)

def require(condition,message):
    if not condition: raise ValueError(message)
def uint(s):
    require(bool(UINT.fullmatch(s)) and len(s)<=20,"noncanonical unsigned decimal")
    v=int(s)
    require(v<2**64,"unsigned overflow")
    return v
def read_bounded(path,maxbytes):
    with Path(path).open("rb") as f: raw=f.read(maxbytes+1)
    require(len(raw)<=maxbytes,"raw byte cap")
    return raw
def pinned(path,sha):
    raw=read_bounded(path,100000)
    require(hashlib.sha256(raw).hexdigest()==sha,"pinned input mismatch")
    return json.loads(raw)
def exact(d,**values):
    for k,v in values.items():require(d[k]==v,"field "+k+" expected "+str(v)+" got "+str(d[k]))
def zeros(d,fields):
    exact(d,**{k:0 for k in fields.split()})
def no_reject(d):
    zeros(d,"reject_count reject_bytes reject_remaining")
def budget_reject(d):
    require(d["reject_count"]==1 and d["reject_bytes"]>d["reject_remaining"],"no actual child refusal")
    require(d["reject_remaining"]<=d["capacity"] and d["peak"]>=d["capacity"]-d["reject_remaining"],"child refusal accounting")
def identity(d,m,os):
    exact(d,claimed=1,planned=1,group_scope=1,destroyed=1,os=int(os),n=m["n"],
          blocks=m["blocks"],capacity=65536,residual=0)
def headers(d,m):
    exact(d,headers=m["blocks"],header_rows=m["n"],upper=m["upper"])
def pairs_prefix(pairs,m,n):
    require(pairs==list(zip(range(3,3+n),m["degrees"][:n])),"accepted physical runs")
def complete(d,pairs,m,os,stopped=0):
    identity(d,m,os);headers(d,m);no_reject(d)
    exact(d,terminal=5,hom=m["homogeneous_rows"],mixed=m["mixed_rows"],scanned=m["n"],emitted=m["n"],
          accepted=m["groups"],accepted_rows=m["n"],flush=m["groups"],stopped=stopped)
    zeros(d,"arms rows preclear clear cleared fault fired")
    require(d["peak"]>0,"no observed map allocation")
    pairs_prefix(pairs,m,m["groups"])
def ordinary_replay(d,m):
    exact(d,cleared=1,clear=0,arms=1,rows=m["n"],fault=0,fired=0,stopped=0)
def fixture(d,pairs,m,os):
    identity(d,m,os)
    name=m["name"]
    if m["n"]<4096:
        exact(d,terminal=1);zeros(d,"headers header_rows upper hom mixed flush accepted accepted_rows scanned emitted preclear peak")
        no_reject(d);ordinary_replay(d,m);return
    headers(d,m)
    if not m["header_admits"]:
        exact(d,terminal=2);zeros(d,"hom mixed flush accepted accepted_rows scanned emitted preclear peak")
        no_reject(d);ordinary_replay(d,m);return
    if name in {"long_late","blank_late"}:
        exact(d,terminal=4 if name=="long_late" else 3,preclear=1,hom=3072,mixed=1024,scanned=4096,emitted=4095,accepted=1,accepted_rows=4095,flush=2)
        require(d["peak"]>0,"first run map allocation missing")
        pairs_prefix(pairs,m,1)
        if name=="long_late":
            budget_reject(d);require(d["reject_bytes"]>=70010,"long key request too small")
        else:no_reject(d)
        ordinary_replay(d,m);return
    if name in {"ratio256","hard512"} and d["terminal"]==4:
        k=d["accepted"]
        require(k<m["groups"],"Budget fallback after all runs")
        exact(d,hom=0,mixed=min(m["n"],16*(k+1)+1),scanned=16*(k+1),
              emitted=16*k,accepted_rows=16*k,flush=k+1,preclear=k)
        pairs_prefix(pairs,m,k);budget_reject(d);ordinary_replay(d,m);return
    complete(d,pairs,m,os)
def fault(d,pairs,m,os,name):
    identity(d,m,os)
    exact(d,terminal=0,fault=FAULTS[name],fired=1,stopped=int(name!="allocation"))
    zeros(d,"arms rows preclear clear cleared");no_reject(d)
    if name=="header":
        zeros(d,"headers header_rows upper hom mixed flush accepted accepted_rows scanned emitted peak")
        return
    headers(d,m)
    expected={
        "homogeneous":(0,0,0,0,0,0),
        "flush":(1024,2,0,0,1025,0),
        "mixed-after-accepted":(1024,2,1,1,1026,1025),
        "allocation":(4096,1024,2,1,4096,1025),
        "complete":(7168,1024,3,3,8192,8192)}
    h,mixed,flush,accepted,scanned,emitted=expected[name]
    exact(d,hom=h,mixed=mixed,flush=flush,accepted=accepted,scanned=scanned,emitted=emitted,accepted_rows=emitted)
    require((d["peak"]>0)==(accepted>0),"fault partial map peak")
    pairs_prefix(pairs,m,accepted)
def check_diag(tokens,label,e,model):
    require(len(tokens)>=len(FIELDS),"truncated diagnostic fields")
    d=dict(zip(FIELDS,map(uint,tokens[:len(FIELDS)])))
    require(all(d[k] in (0,1) for k in BOOL),"invalid boolean")
    require(d["terminal"]<=5 and d["fault"]<=6 and d["accepted"]<=512,"enum/count range")
    require(len(tokens)==len(FIELDS)+d["accepted"],"run count mismatch")
    pairs=[]
    for raw in tokens[len(FIELDS):]:
        seg=raw.split(":")
        require(len(seg)==2,"run field")
        a,b=map(uint,seg)
        require(0<a<=2**32-1 and b>0,"run ID/count range")
        pairs.append((a,b))
    require(all(a[0]<b[0] for a,b in zip(pairs,pairs[1:])),"run key order")
    require(sum(v for k,v in pairs)==d["accepted_rows"]==d["emitted"],"run sum mismatch")
    require(d["flush"]>=d["accepted"] and d["peak"]<=d["capacity"]<=65536 and d["residual"]==0,"budget/flush range")
    kind=e["kind"]; os="/OS" in label
    if kind=="fixture":fixture(d,pairs,model[e["fixture"]],e["os"])
    elif kind in {"recheck","callback"}:
        complete(d,pairs,model["cross8192"],os,stopped=int(kind=="callback" and label.endswith("callback-stop")))
    elif kind=="prestop":
        exact(d,**{k:int(k=="stopped") for k in FIELDS})
    elif kind=="fault":fault(d,pairs,model["cross8192"],os,label.split("/fault-",1)[1])
    elif kind=="excluded":
        # Explain returns after planning before group scratch. All other fixed
        # controls enter grouped algebra and construct the zero-cap child.
        scope=int(not label.endswith("/control-explain"))
        exact(d,**{k:1 if k=="claimed" else scope if k in {"group_scope","destroyed"} else 0 for k in FIELDS})
    elif kind=="sparse":
        m=model["hom8192"]
        identity(d,m,not os)
        exact(d,headers=8,header_rows=8192,upper=8192,terminal=2)
        zeros(d,"hom mixed flush accepted accepted_rows scanned emitted preclear peak")
        no_reject(d);ordinary_replay(d,m)
    else:raise ValueError("unknown diagnostic case kind")
def check_observed_ordinals(encoded,count):
    require(type(count) is int and 0<=count<=8192,"ordinal position cap")
    require(len(encoded)==4*((count+2)//3),"ordinal encoded size")
    raw=base64.b64decode(encoded,validate=True)
    require(len(raw)==count,"ordinal decoded size")
    require(base64.b64encode(raw).decode("ascii")==encoded,"noncanonical ordinal encoding")
    previous=0
    for i,delta in enumerate(raw):
        value=delta if i==0 else previous+delta
        require(i==0 or value>previous,"nonincreasing observed ordinal")
        require(value==i,"ordered ordinals mismatch")
        previous=value

def main():
    require(__debug__,"optimized Python prohibited")
    require(len(sys.argv)==5,"exact argc required")
    role=sys.argv[3]
    require(role in ROLES,"unknown role")
    inv=pinned(sys.argv[1],INV_SHA)
    model={x["name"]:x for x in pinned(sys.argv[2],MODEL_SHA)["table"]}
    labels=inv["roles"][role]
    require(len(labels)==ROLES[role] and len(set(labels))==len(labels),"role inventory")
    raw=read_bounded(sys.argv[4],CAP)
    require(raw.endswith(b"\n") and all(b==10 or 32<=b<=126 for b in raw),"raw printable ASCII LF framing")
    lines=raw[:-1].decode("ascii").split("\n")
    require(len(lines)==ROLES[role]+2 and lines[0]=="ROLE "+role and lines[-1]=="REG_FOCUSED_END","role framing")
    for line,label in zip(lines[1:-1],labels):
        e=inv["cases"][label]
        parts=line.split(" diag ")
        require(len(parts)==1+(role=="ON_DIAG" and e["kind"]!="parse_error"),"diagnostic role framing")
        head,sep,ordinals=parts[0].partition(":")
        require(sep==":","ordinal delimiter")
        require(head==label+" "+e["terminal"]+" "+str(e["count"]),"header/terminal/count mismatch")
        check_observed_ordinals(ordinals,e["count"])
        if len(parts)==2:
            tokens=parts[1].split(" ")
            require(all(tokens),"noncanonical diagnostic spacing")
            check_diag(tokens,label,e,model)
    print("PROSPECTIVE_RECEIVER_PASS",role,len(labels))
if __name__=="__main__":
    try:main()
    except Exception as e:
        print("PROSPECTIVE_RECEIVER_HOLD",str(e)[:160],file=sys.stderr)
        sys.exit(1)
