"""Pure exact four-arm ABBA untimed qualifier closure. No performance or launch authority."""
import scope
def need(ok,msg):
    if not ok:raise ValueError(msg)
def model(group,arms,batch_ns,qualifier,oracle,expected,timing):
    need(type(group) is int and group in (0,1) and type(batch_ns) is int and 0<batch_ns<=scope.BATCH_NS and type(arms) is list and len(arms)==4,"original four-arm same-host qualification envelope")
    wanted={}
    for i,mode in enumerate(scope.ROLES):
        b=qualifier.model(oracle,expected,timing,scope.s2_group(group),i)
        wanted[mode]=qualifier.parse(b,oracle,expected,timing,scope.s2_group(group),i)["sha256"]
    records=[]
    for a,mode in zip(arms,scope.ORDER):
        need(type(a) is dict and a["kind"]=="PURE_PHYSICAL_REPLAY_ONLY_NOT_ACTUAL_AUTHORIZED" and a["mode"]==mode and a["group"]==group and a["qualification_only"] is True and a["timing_executed"] is a["performance_claim"] is a["native_authority"] is False,"exact qualification physical replay only")
        need(a["classes"]==20 and a["accepted_stages"]==40 and a["original_controls"]==10 and a["stdout_sha256"]==wanted[mode],"exact original20 x2 stages and ten original controls in each raw role")
        need(type(a["body_upper_ns"]) is type(a["arm_ns"]) is int and 0<a["body_upper_ns"]<=a["arm_ns"]<scope.ARM_NS,"original physical arm deadline only")
        records.append({"mode":mode,"stdout_sha256":a["stdout_sha256"],"classes":a["classes"],"accepted_stages":a["accepted_stages"],"original_controls":a["original_controls"]})
    need(sum(a["arm_ns"] for a in arms)<=batch_ns,"original disjoint four-arm physical enclosure")
    need(len({a["terminal_sha256"] for a in arms})==len({a["normal_return_sha256"] for a in arms})==4,"four fresh exact physical records, not a reused role result")
    return {"qualification_only":True,"timing_executed":False,"performance_claim":False,"native_authority":False,"s2":scope.s2_group(group),"roles":records,"class_roles":80,"accepted_stage_roles":160,"original_control_roles":40}
