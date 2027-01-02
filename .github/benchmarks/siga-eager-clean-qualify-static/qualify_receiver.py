"""Pure exact SIGA qualification receiver. No execution or timing authority."""
import hashlib
CAP=65536
MASK=(1<<64)-1
CASES=(
 ("S1024_ONE",1024,1,1,"target"),("S1024_EIGHT",1024,1,8,"target"),
 ("S1024_NINE",1024,1,9,"control"),("S1024_NOOP",1024,1,1,"control"),
 ("S8192_ONE",8192,2,1,"target"),("S8192_EIGHT",8192,2,8,"target"),
 ("S8192_NINE",8192,2,9,"control"),("S8192_NOOP",8192,2,1,"control"),
 ("D32768_ONE",32768,16,1,"target"),("D32768_EIGHT",32768,16,8,"target"),
 ("D32768_NINE",32768,16,9,"control"),("D32768_NOOP",32768,16,1,"control"),
 ("D8704_HIGH17",8704,17,1,"control"),("S8192_RAW65",8192,2,1,"control"))
STATES=("initial","canceled_add","after_add","old_after_add","canceled_del","final","old_final","inserted_final")
ADDED={"after_add","canceled_del","inserted_final"}
def need(ok,message):
    if not ok:raise ValueError(message)
def mix(v):
    v=(v+0x9e3779b97f4a7c15)&MASK
    v=((v^(v>>30))*0xbf58476d1ce4e5b9)&MASK
    v=((v^(v>>27))*0x94d049bb133111eb)&MASK
    return v^(v>>31)
def witness(n):
    total=0;fold=0
    for i in range(n):
        v=mix(i);total=(total+v)&MASK;fold^=v
    return n,total,fold
def expected(role):
    need(type(role) is str and role in ("OFF","ON"),"exact clean role")
    out=[f"SIGA_CLEAN_QUALIFY_V1 {role} 14 8 2"];callbacks=0
    for key,n,degree,k,_ in CASES:
        changed=0 if key.endswith("_NOOP") else k
        out.append(f"QCASE {key} {n} {degree} {k} {changed} 0 0 {changed} 2")
        base=witness(n);inserted=witness(n+changed)
        for label in STATES:
            w=inserted if label in ADDED else base
            callbacks+=w[0];out.append(f"STATE {label} {w[0]} {w[1]} {w[2]}")
    out.append("QDONE 14 112 28")
    raw=("\n".join(out)+"\n").encode("ascii")
    need(len(raw)<=CAP,"exact qualification output bounded")
    return raw,callbacks
def parse(raw,role):
    need(type(raw) is bytes and 0<len(raw)<=CAP,"exact bounded qualification")
    want,count=expected(role)
    need(raw==want,"exact ordered 14 cases / 112 distinct snapshot witnesses / 28 pre-cancels")
    return {"role":role,"cases":14,"snapshot_witnesses":112,"pre_cancel":28,"exact_lexical_callbacks":count,"stdout_sha256":hashlib.sha256(raw).hexdigest(),"untimed":True,"performance_claim":False,"merge_authorized":False}
