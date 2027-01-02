"""Exact TBC clean timing receiver. No provider/physical authority."""
import struct,math
SAMPLES=256
PACKET=42816
BODY_NS=175_000_000_000
FLOOR=100_000_000
ROSTER=[{"id":"three_netzero_4096","n":4096,"inner":4,"target":True,"operations":3,"raw":3,"inserted":1,"deleted":1,"before":4354,"after":4354,"calls":1024},{"id":"four_changed_4096","n":4096,"inner":4,"target":True,"operations":4,"raw":4,"inserted":2,"deleted":2,"before":4354,"after":4354,"calls":1024},{"id":"sixteen_toggle_4096","n":4096,"inner":2,"target":True,"operations":16,"raw":16,"inserted":8,"deleted":8,"before":4354,"after":4354,"calls":512},{"id":"eight_changed_8192","n":8192,"inner":2,"target":True,"operations":8,"raw":8,"inserted":4,"deleted":4,"before":8450,"after":8450,"calls":512},{"id":"sixteen_changed_32768","n":32768,"inner":1,"target":True,"operations":16,"raw":16,"inserted":8,"deleted":8,"before":33026,"after":33026,"calls":256},{"id":"three_toggle_65536","n":65536,"inner":1,"target":True,"operations":3,"raw":3,"inserted":1,"deleted":2,"before":65794,"after":65793,"calls":256},{"id":"bucket4095","n":4095,"inner":4,"target":False,"operations":4,"raw":4,"inserted":2,"deleted":2,"before":4353,"after":4353,"calls":1024},{"id":"bucket65537","n":65537,"inner":1,"target":False,"operations":3,"raw":3,"inserted":1,"deleted":2,"before":65795,"after":65794,"calls":256},{"id":"one_operation","n":4096,"inner":4,"target":False,"operations":1,"raw":1,"inserted":0,"deleted":1,"before":4354,"after":4353,"calls":1024},{"id":"two_operations","n":4096,"inner":4,"target":False,"operations":2,"raw":2,"inserted":1,"deleted":1,"before":4354,"after":4354,"calls":1024},{"id":"seventeen_decline","n":4096,"inner":2,"target":False,"operations":17,"raw":17,"inserted":8,"deleted":9,"before":4354,"after":4353,"calls":512},{"id":"multiple_predicates","n":4096,"inner":4,"target":False,"operations":3,"raw":5,"inserted":2,"deleted":2,"before":4354,"after":4354,"calls":1024},{"id":"unknown_insert","n":4096,"inner":4,"target":False,"operations":3,"raw":3,"inserted":2,"deleted":1,"before":4354,"after":4355,"calls":1024},{"id":"literal_insert","n":4096,"inner":4,"target":False,"operations":3,"raw":3,"inserted":2,"deleted":1,"before":4354,"after":4355,"calls":1024},{"id":"raw33_decline","n":4096,"inner":4,"target":False,"operations":3,"raw":33,"inserted":1,"deleted":1,"before":4354,"after":4354,"calls":1024},{"id":"three_noop","n":4096,"inner":8,"target":False,"operations":3,"raw":3,"inserted":0,"deleted":0,"before":4354,"after":4354,"calls":2048}]
def need(ok,why):
    if not ok:raise ValueError(why)
def nearest(data,p):
    return sorted(data)[math.ceil(len(data)*p/100)-1]
def receive(raw,expected_role):
    need(type(raw) is bytes and len(raw)==PACKET,"exact packet length")
    need(raw[:8]==b"TBCTIM01","exact magic")
    role,n,total=struct.unpack_from("<3Q",raw,8)
    need(type(expected_role) is int and role==expected_role and role in (0,1) and n==16 and total==PACKET,"fixed role/count/length")
    off=32
    clock=list(struct.unpack_from("<1024Q",raw,off));off+=8192
    clock_p50=nearest(clock,50);sample_floor=max(1000,20*clock_p50)
    elapsed_sum=sum(clock);seen=[];calls=rows=changes=0
    for i,c in enumerate(ROSTER):
        ix,inner,cnt,got,changed,api,wall,before,after,ins,deleted,setup,pre,post=struct.unpack_from("<14Q",raw,off);off+=112
        points=list(struct.unpack_from("<256Q",raw,off));off+=2048
        need(ix==i and inner==c["inner"] and cnt==c["calls"]==inner*SAMPLES and got==cnt*c["raw"] and changed==cnt*(c["inserted"]+c["deleted"]) and before==c["before"] and after==c["after"] and ins==c["inserted"] and deleted==c["deleted"],"exact class count/order")
        need(sum(points)<=api<=wall,"actual timing consistency")
        if inner==1:need(sum(points)==api,"all queries sampled for inner1")
        elapsed_sum+=setup+pre+post+wall
        calls+=cnt;rows+=got;changes+=changed
        floor_ok=clock_p50>0 and api>=FLOOR and wall>=FLOOR and min(points)>=sample_floor
        seen.append({"id":c["id"],"target":c["target"],"calls":cnt,"raw":got,"changes":changed,"api_ns":api,"wall_ns":wall,"floor_ok":floor_ok,
                     "p50":nearest(points,50),"p95":nearest(points,95),"p99":nearest(points,99),"sample_min_ns":min(points),"sample_floor_ns":sample_floor,"setup_ns":setup,"pre_ns":pre,"post_ns":post})
    fc,fr,fv,ft=struct.unpack_from("<4Q",raw,off);off+=32
    need(off==PACKET and ft==PACKET and fc==calls==13568 and fr==rows==92160 and fv==changes==52224,"exact totals")
    need(elapsed_sum<=BODY_NS,"nonoverlap bounded body")
    return {"role":role,"clock_p50_ns":clock_p50,"classes":seen,"elapsed_nonoverlap_ns":elapsed_sum,"floor_all":all(x["floor_ok"] for x in seen)}
def compare_abba(packets):
    need(type(packets) in (tuple,list) and len(packets)==4,"exact four arms")
    arms=[receive(x,r) for x,r in zip(packets,(0,1,1,0))]
    classes=[]
    for i,c in enumerate(ROSTER):
        pairs=[]
        class_floor=all(a["classes"][i]["floor_ok"] for a in arms)
        for off,on in ((arms[0],arms[1]),(arms[3],arms[2])):
            a,b=off["classes"][i],on["classes"][i]
            if not class_floor:
                pairs.append({"state":"UNDERFLOOR","ratio":None});continue
            # Integer gates. No float rounding or pooling.
            target=c["target"]
            q_ok=(10*a["api_ns"]>=11*b["api_ns"] and 10*a["wall_ns"]>=11*b["wall_ns"]) if target else (100*a["api_ns"]>=95*b["api_ns"] and 100*a["wall_ns"]>=95*b["wall_ns"])
            p95_ok=10*b["p95"]<=9*a["p95"] if target else 100*b["p95"]<=105*a["p95"]
            p50_ok=100*b["p50"]<=105*a["p50"]
            p99_ok=100*b["p99"]<=105*a["p99"]
            pairs.append({"state":"VALID_RAW_PAIR","qps_gate":q_ok,"p50_gate":p50_ok,"p95_gate":p95_ok,"p99_gate":p99_ok,
                "api_qps_ratio":a["api_ns"]/b["api_ns"],"wall_qps_ratio":a["wall_ns"]/b["wall_ns"],"p50_ratio":b["p50"]/a["p50"],"p95_ratio":b["p95"]/a["p95"],"p99_ratio":b["p99"]/a["p99"]})
        classes.append({"id":c["id"],"target":c["target"],"pairs":pairs})
    passed=all(len(x["pairs"])==2 and all(y["state"]=="VALID_RAW_PAIR" and all(y[k] for k in ("qps_gate","p50_gate","p95_gate","p99_gate")) for y in x["pairs"]) for x in classes)
    return {"state":"NUMERIC_RAW_PASS_ONLY" if passed else "NUMERIC_HOLD","class_denominator":16,"target_denominator":6,"control_denominator":10,"classes":classes,"provider_qualified":False}

# Same-binary qualification, exact fixed stage-only public route, no clocks.
def expected_qual(role):
    need(type(role) is int and role in (0,1),'exact qualification role')
    lines=['TBC_QUAL_START '+str(role)]
    for c in ROSTER:
        lines.append('TBC_QUAL_CASE '+c['id']+' '+ ' '.join(str(c[k]) for k in ('n','operations','raw','inserted','deleted','before','after'))+' 1 1 1 1')
    raw=3*sum(c['raw'] for c in ROSTER);changes=3*sum(c['inserted']+c['deleted'] for c in ROSTER)
    lines.append(f'TBC_QUAL_END 16 48 {raw} {changes} 16')
    return ('\n'.join(lines)+'\n').encode('ascii')
def qualify(raw,role):
    need(type(raw) is bytes and len(raw)<=65536 and raw==expected_qual(role),'exact all 16 stage, count, snapshot and cancellation receipts')
    return {'role':role,'cases':16,'accepted_stages':48,'cancelled':16,'raw_rows':3*sum(c['raw'] for c in ROSTER),'changes':3*sum(c['inserted']+c['deleted'] for c in ROSTER),'bytes':len(raw)}
def compare_qual(off,on):
    a,b=qualify(off,0),qualify(on,1)
    need(a['accepted_stages']==b['accepted_stages']==48 and a['raw_rows']==b['raw_rows'] and a['changes']==b['changes'],'exact paired qualification totals')
    return {'cases':32,'accepted_stages':96,'cancelled':32,'raw_rows':a['raw_rows']+b['raw_rows'],'changes':a['changes']+b['changes'],'performance_claim':False}
