"""Source-only UTC shape. Historical Posting authority cannot authorize DSDM.
All exact current artifact metadata and ordinary stock must be frozen separately.
"""
from datetime import datetime,timezone
import re
import scope
HEADROOM={"batch":900,"arm":185,"finish":0}
CURRENT_PROJECTION=None
def need(ok,why):
    if not ok:raise ValueError(why)
def epoch(s):
    need(type(s) is str and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z",s),"canonical UTC seconds")
    delta=datetime.fromisoformat(s[:-1]+"+00:00")-datetime(1970,1,1,tzinfo=timezone.utc)
    value=(delta.days*86400+delta.seconds)*1000000000
    need(scope.u64_ns(value),"UTC instant outside unsigned 64-bit nanoseconds")
    return value
def model(stage,moment,artifacts):
    # Pure numerical model only. Actual provider list must later be frozen
    # from trusted exact successful runs, not accepted from this argument.
    need(stage in HEADROOM and scope.u64_ns(moment) and type(artifacts) is list and len(artifacts)>0,"fixed UTC model shape")
    need(len({x["id"] for x in artifacts})==len(artifacts),"unique artifact IDs")
    result=[]
    for x in artifacts:
        need(set(x)=={"id","created_utc","expires_utc"} and type(x["id"]) is int and x["id"]>0,"exact source artifact lifetime shape")
        a,b=epoch(x["created_utc"]),epoch(x["expires_utc"])
        need(a<=moment<b and b-moment>=HEADROOM[stage]*1000000000,"no expired or insufficient headroom artifact")
        result.append({**x,"remaining_ns":b-moment})
    return {"stage":stage,"moment_ns":moment,"required_headroom_s":HEADROOM[stage],"earliest":min(result,key=lambda x:x["remaining_ns"])["id"],"artifacts":sorted(result,key=lambda x:x["id"]),"actual_authority":False}
def require_live(*args,**kwargs):
    raise RuntimeError("HARD HOLD: exact current all-artifact authority absent")
def validate_group_stages(group,checks,artifacts):
    need(type(group) is int and 0<=group<2 and type(checks) is list and len(checks)==10,"one exact group expiry schedule")
    schedule=[("batch",-1),*(p for i in range(4) for p in (("arm",i),("finish",i))),("finish",-1)]
    last=-1
    for row,(stage,index) in zip(checks,schedule):
        need(type(row) is dict and set(row)=={"group","stage","index","moment_ns","receipt"} and type(row["group"]) is type(row["index"]) is int and row["group"]==group and type(row["stage"]) is str and row["stage"]==stage and row["index"]==index and scope.u64_ns(row["moment_ns"]) and row["moment_ns"]>=last,"exact before/after UTC group/arm checkpoints")
        need(row["receipt"]==model(stage,row["moment_ns"],artifacts),"exact same bounded artifact expiry receipt")
        last=row["moment_ns"]
    return {"group":group,"checkpoints":10,"actual_authority":False}
