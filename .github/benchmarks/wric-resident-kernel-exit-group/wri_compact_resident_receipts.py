"""Exact WRI resident public SELECT compact matched receipts; no pooling."""
import json,struct,math
SPEC=json.loads(r'''{"question":"Original WRI ON versus compact WRI ON; cursor reset/legacy route footprint and run intersection preservation; not old legacy/WRI timing","classes":[{"id":1,"name":"dense-all","rows":2041,"hash":"17504611236712704532","target":false,"planned_wri_admit":true,"subject_predicates":2041,"object_predicates":2041,"common_predicates":2041,"wah_code_bytes":[6,6]},{"id":2,"name":"partial","rows":500,"hash":"14845993272135400691","target":false,"planned_wri_admit":true,"subject_predicates":1000,"object_predicates":1000,"common_predicates":500,"wah_code_bytes":[5,4]},{"id":3,"name":"common-false","rows":0,"hash":"14695981039346656037","target":false,"planned_wri_admit":true,"subject_predicates":2041,"object_predicates":2041,"common_predicates":2041,"wah_code_bytes":[6,6]},{"id":4,"name":"onebound-so","rows":2721,"hash":"15498747187061980702","target":false,"planned_wri_admit":false,"subject_predicates":2041,"object_predicates":2041,"common_predicates":2041,"wah_code_bytes":[6,6]},{"id":5,"name":"onebound-os","rows":2722,"hash":"12477872113257251381","target":false,"planned_wri_admit":false,"subject_predicates":2041,"object_predicates":2041,"common_predicates":2041,"wah_code_bytes":[6,6]},{"id":6,"name":"alternating-disjoint","rows":0,"hash":"14695981039346656037","target":false,"planned_wri_admit":true,"subject_predicates":1000,"object_predicates":1000,"common_predicates":0,"wah_code_bytes":[286,286]},{"id":7,"name":"long-zero-disjoint","rows":0,"hash":"14695981039346656037","target":false,"planned_wri_admit":true,"subject_predicates":1000,"object_predicates":1000,"common_predicates":0,"wah_code_bytes":[14,13]},{"id":10,"name":"late-limit","rows":1,"hash":"9903780693480757026","target":false,"planned_wri_admit":true,"subject_predicates":2041,"object_predicates":2041,"common_predicates":2041,"wah_code_bytes":[6,6]},{"id":12,"name":"sparse-gap","rows":16,"hash":"1388564062421895373","target":false,"planned_wri_admit":false,"subject_predicates":16,"object_predicates":16,"common_predicates":16,"wah_code_bytes":[46,46]},{"id":17,"name":"small-onebound-so","rows":10,"hash":"15724901682240827107","target":true,"planned_wri_admit":false,"common_predicates":8},{"id":18,"name":"small-onebound-os","rows":10,"hash":"15724901682240827107","target":true,"planned_wri_admit":false,"common_predicates":8},{"id":19,"name":"medium-onebound-so","rows":160,"hash":"12223219881824975688","target":true,"planned_wri_admit":false,"common_predicates":128},{"id":20,"name":"medium-onebound-os","rows":160,"hash":"12223219881824975688","target":true,"planned_wri_admit":false,"common_predicates":128},{"id":21,"name":"known-fixed-miss","rows":0,"hash":"14695981039346656037","target":false,"planned_wri_admit":false,"common_predicates":0},{"id":22,"name":"unbound-scan32","rows":32,"hash":"7839204668400941301","target":false,"planned_wri_admit":false,"common_predicates":1},{"id":23,"name":"fixed-hit32","rows":32,"hash":"9132337897449807613","target":false,"planned_wri_admit":false,"common_predicates":1}],"bundles":[{"id":0,"width":4,"samples":36864,"wire_with_marker":295501,"cases":[[1,4096],[2,8192],[3,8192],[4,4096],[5,4096],[10,8192]]},{"id":1,"width":4,"samples":114688,"wire_with_marker":917829,"cases":[[6,32768],[12,49152],[23,32768]]},{"id":2,"width":3,"samples":172032,"wire_with_marker":1032341,"cases":[[7,172032]]},{"id":3,"width":4,"samples":126976,"wire_with_marker":1015957,"cases":[[17,126976]]},{"id":4,"width":4,"samples":126976,"wire_with_marker":1015957,"cases":[[18,126976]]},{"id":5,"width":4,"samples":114688,"wire_with_marker":917829,"cases":[[19,32768],[20,32768],[22,49152]]},{"id":6,"width":3,"samples":172032,"wire_with_marker":1032341,"cases":[[21,172032]]}],"excluded_prior_classes":[0,8,9,11,13,14,15,16],"original_wri_performance_hold":true}''')
CLASS_BY_ID={x["id"]:x for x in SPEC["classes"]}
assert len(CLASS_BY_ID)==len(SPEC["classes"])==16
assert set(CLASS_BY_ID)=={cid for bundle in SPEC["bundles"] for cid,_ in bundle["cases"]}
READY=b"B1_WORKLOAD_READY_V1\n"
MIN_NS=100_000_000
ORDER=("ORIGINAL","COMPACT","COMPACT","ORIGINAL")
def need(ok,why):
    if not ok:raise ValueError(why)
def exact_u64_decimal(value):
    need(type(value) is str and value.isascii() and value.isdecimal() and (value=="0" or not value.startswith("0")),"canonical uint64 decimal text")
    n=int(value,10)
    need(0<=n<1<<64,"uint64 exact range")
    return n
def parse(raw,bundle,mode):
    need(type(raw) is bytes and type(bundle) is int and 0<=bundle<len(SPEC["bundles"]) and mode in ORDER,"exact arm inputs")
    b=SPEC["bundles"][bundle]
    need(len(raw)==b["wire_with_marker"] and len(raw)<1048576 and raw.startswith(READY),"exact bounded body")
    off=len(READY)
    need(raw[off:off+8]==b"WRICMP2\n","wire header");off+=8
    head=struct.unpack_from("<IIII",raw,off);off+=16
    need(head==(bundle,len(b["cases"]),b["samples"],b["width"]),"fixed bundle header")
    classes=[]
    width=b["width"]
    for cid,count in b["cases"]:
        expected=CLASS_BY_ID[cid]
        got=struct.unpack_from("<6I8Q",raw,off);off+=88
        ident,n,warm,rows,strategy,actual_width,baghash,opens,scanned,chunks,decoded,api_sum,wall_sum,class_wall=got
        need((ident,n,warm,rows,strategy,actual_width,baghash,opens,scanned)==(cid,count,32,expected["rows"],2,width,exact_u64_decimal(expected["hash"]),1,expected["rows"]),"exact lexical bag/profile/route frame")
        if expected["common_predicates"]==0 and expected["rows"]==0:
            need(chunks==decoded==0,"no common predicate exact negative scan")
        else:need(chunks>0,"actual checked scan chunk evidence")
        api=[];wall=[]
        for _ in range(n):
            a=int.from_bytes(raw[off:off+width],"little");off+=width
            w=int.from_bytes(raw[off:off+width],"little");off+=width
            need(0<a<=w,"positive lossless nested API/wall duration")
            api.append(a);wall.append(w)
        need(sum(api)==api_sum and sum(wall)==wall_sum and 0<api_sum<=wall_sum<=class_wall,"exact nonoverlapping per-call and class wall")
        classes.append({"id":cid,"name":expected["name"],"target":expected["target"],"planned_wri_admit":expected["planned_wri_admit"],"n":n,"rows":rows,"bag_hash":str(baghash),"strategy":strategy,"opens":opens,"scan_rows":scanned,"chunks":chunks,"decoded_bytes":decoded,"api_ns":api_sum,"call_wall_ns":wall_sum,"class_wall_ns":class_wall,"api_samples":api,"wall_samples":wall})
    need(raw[off:off+8]==b"WRICEND\n","complete wire footer");off+=8
    elapsed,=struct.unpack_from("<Q",raw,off);off+=8
    need(off==len(raw) and 0<sum(c["class_wall_ns"] for c in classes)<=elapsed<180_000_000_000,"total wall bounds")
    return {"bundle":bundle,"mode":mode,"classes":classes,"total_wall_ns":elapsed}
def quantile(samples,percent):
    ordered=sorted(samples)
    return ordered[(len(ordered)*percent+99)//100-1]
def metrics(c):
    out={"qps":c["n"]*1e9/c["api_ns"],"wall_qps":c["n"]*1e9/c["class_wall_ns"]}
    for q in (50,95,99):
        out["p"+str(q)]=quantile(c["api_samples"],q)
        out["wall_p"+str(q)]=quantile(c["wall_samples"],q)
    return out
def compare(arms):
    need(type(arms) is list and len(arms)==4 and tuple(x["mode"] for x in arms)==ORDER,"exact ABBA identity")
    bundle=arms[0]["bundle"];need(all(x["bundle"]==bundle for x in arms),"no mixed bundle")
    result=[]
    static=("id","name","target","planned_wri_admit","n","rows","bag_hash","strategy","opens","scan_rows","chunks","decoded_bytes")
    for index,(cid,n) in enumerate(SPEC["bundles"][bundle]["cases"]):
        group=[a["classes"][index] for a in arms]
        need(all(all(c[k]==group[0][k] for k in static) for c in group),"same exact work/profile scope across arms")
        enough=all(c["api_ns"]>=MIN_NS and c["call_wall_ns"]>=MIN_NS and c["class_wall_ns"]>=MIN_NS for c in group)
        record={"name":group[0]["name"],"target":group[0]["target"],"adequate":enough,"api_ns":[c["api_ns"] for c in group],"class_wall_ns":[c["class_wall_ns"] for c in group],"pass_gate":False,"pairs":[]}
        if enough:
            for old,new in ((0,1),(3,2)):
                a,b=metrics(group[old]),metrics(group[new])
                delta={k:b[k]/a[k]-1 for k in a}
                control=delta["qps"]>=-0.05 and delta["wall_qps"]>=-0.05 and all(delta[key]<=0.05 for key in ("p50","p95","p99","wall_p50","wall_p95","wall_p99"))
                target=not record["target"] or (delta["qps"]>=0.05 and delta["p95"]<=-0.05)
                record["pairs"].append({"original":a,"compact":b,"delta":delta,"pass_gate":control and target})
            record["pass_gate"]=all(x["pass_gate"] for x in record["pairs"])
        result.append(record)
    return result
