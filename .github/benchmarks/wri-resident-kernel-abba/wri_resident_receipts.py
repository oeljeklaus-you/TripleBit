"""Exact WRI resident public SELECT compact matched receipts; no pooling."""
import json,struct,math
SPEC=json.loads(r'''{"classes":[{"id":0,"name":"dense-mixed","rows":1855,"hash":"13689032431920421598","target":true,"planned_wri_admit":true,"subject_predicates":2041,"object_predicates":2041,"common_predicates":2041,"wah_code_bytes":[6,6]},{"id":1,"name":"dense-all","rows":2041,"hash":"17504611236712704532","target":true,"planned_wri_admit":true,"subject_predicates":2041,"object_predicates":2041,"common_predicates":2041,"wah_code_bytes":[6,6]},{"id":2,"name":"partial","rows":500,"hash":"14845993272135400691","target":true,"planned_wri_admit":true,"subject_predicates":1000,"object_predicates":1000,"common_predicates":500,"wah_code_bytes":[5,4]},{"id":3,"name":"common-false","rows":0,"hash":"14695981039346656037","target":true,"planned_wri_admit":true,"subject_predicates":2041,"object_predicates":2041,"common_predicates":2041,"wah_code_bytes":[6,6]},{"id":4,"name":"onebound-so","rows":2721,"hash":"15498747187061980702","target":false,"planned_wri_admit":false,"subject_predicates":2041,"object_predicates":2041,"common_predicates":2041,"wah_code_bytes":[6,6]},{"id":5,"name":"onebound-os","rows":2722,"hash":"12477872113257251381","target":false,"planned_wri_admit":false,"subject_predicates":2041,"object_predicates":2041,"common_predicates":2041,"wah_code_bytes":[6,6]},{"id":6,"name":"alternating-disjoint","rows":0,"hash":"14695981039346656037","target":true,"planned_wri_admit":true,"subject_predicates":1000,"object_predicates":1000,"common_predicates":0,"wah_code_bytes":[286,286]},{"id":7,"name":"long-zero-disjoint","rows":0,"hash":"14695981039346656037","target":true,"planned_wri_admit":true,"subject_predicates":1000,"object_predicates":1000,"common_predicates":0,"wah_code_bytes":[14,13]},{"id":8,"name":"separated-disjoint","rows":0,"hash":"14695981039346656037","target":true,"planned_wri_admit":true,"subject_predicates":1000,"object_predicates":1000,"common_predicates":0,"wah_code_bytes":[4,5]},{"id":9,"name":"early-limit","rows":1,"hash":"14792189718265319928","target":false,"planned_wri_admit":true,"subject_predicates":2041,"object_predicates":2041,"common_predicates":2041,"wah_code_bytes":[6,6]},{"id":10,"name":"late-limit","rows":1,"hash":"9903780693480757026","target":true,"planned_wri_admit":true,"subject_predicates":2041,"object_predicates":2041,"common_predicates":2041,"wah_code_bytes":[6,6]},{"id":11,"name":"tiny","rows":8,"hash":"8371060086763951077","target":false,"planned_wri_admit":true,"subject_predicates":8,"object_predicates":8,"common_predicates":8,"wah_code_bytes":[2,2]},{"id":12,"name":"sparse-gap","rows":16,"hash":"1388564062421895373","target":false,"planned_wri_admit":false,"subject_predicates":16,"object_predicates":16,"common_predicates":16,"wah_code_bytes":[46,46]},{"id":13,"name":"raw","rows":8,"hash":"3211519940444237674","target":false,"planned_wri_admit":false,"subject_predicates":8,"object_predicates":8,"common_predicates":8,"wah_code_bytes":[null,null]},{"id":14,"name":"skew","rows":8,"hash":"8371060086763951077","target":false,"planned_wri_admit":false,"subject_predicates":8,"object_predicates":7161,"common_predicates":8,"wah_code_bytes":[2,19]},{"id":15,"name":"fixed-predicate","rows":1,"hash":"11311196160253229958","target":false,"planned_wri_admit":false,"subject_predicates":8,"object_predicates":8,"common_predicates":8,"wah_code_bytes":[2,2]},{"id":16,"name":"tiny-onebound","rows":8,"hash":"8371060086763951077","target":false,"planned_wri_admit":false,"subject_predicates":8,"object_predicates":8,"common_predicates":8,"wah_code_bytes":[2,2]}],"bundles":[{"id":0,"width":4,"samples":32768,"wire_with_marker":262733,"cases":[[0,4096],[1,4096],[2,8192],[3,8192],[4,4096],[5,4096]]},{"id":1,"width":3,"samples":147456,"wire_with_marker":884973,"cases":[[6,32768],[7,114688]]},{"id":2,"width":3,"samples":172032,"wire_with_marker":1032517,"cases":[[8,81920],[9,81920],[10,8192]]},{"id":3,"width":3,"samples":172032,"wire_with_marker":1032605,"cases":[[11,57344],[12,24576],[13,49152],[14,40960]]},{"id":4,"width":3,"samples":172032,"wire_with_marker":1032429,"cases":[[15,114688],[16,57344]]}]}''')
READY=b"B1_WORKLOAD_READY_V1\n"
MIN_NS=100_000_000
ORDER=("OFF","ON","ON","OFF")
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
    need(raw[off:off+8]==b"WRIBIN1\n","wire header");off+=8
    head=struct.unpack_from("<IIII",raw,off);off+=16
    need(head==(bundle,len(b["cases"]),b["samples"],b["width"]),"fixed bundle header")
    classes=[]
    width=b["width"]
    for cid,count in b["cases"]:
        expected=SPEC["classes"][cid]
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
    need(raw[off:off+8]==b"WRIDONE\n","complete wire footer");off+=8
    elapsed,=struct.unpack_from("<Q",raw,off);off+=8
    need(off==len(raw) and elapsed>=sum(c["class_wall_ns"] for c in classes)>0,"total wall bounds")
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
        enough=all(c["api_ns"]>=MIN_NS and c["class_wall_ns"]>=MIN_NS for c in group)
        record={"name":group[0]["name"],"target":group[0]["target"],"adequate":enough,"api_ns":[c["api_ns"] for c in group],"class_wall_ns":[c["class_wall_ns"] for c in group],"pass_gate":False,"pairs":[]}
        if enough:
            for old,new in ((0,1),(3,2)):
                a,b=metrics(group[old]),metrics(group[new])
                delta={k:b[k]/a[k]-1 for k in a}
                control=delta["qps"]>=-0.05 and delta["wall_qps"]>=-0.05 and all(delta[key]<=0.05 for key in ("p50","p95","p99","wall_p50","wall_p95","wall_p99"))
                target=not record["target"] or (delta["qps"]>=0.05 and delta["p95"]<=-0.05)
                record["pairs"].append({"off":a,"on":b,"delta":delta,"pass_gate":control and target})
            record["pass_gate"]=all(x["pass_gate"] for x in record["pairs"])
        result.append(record)
    return result
