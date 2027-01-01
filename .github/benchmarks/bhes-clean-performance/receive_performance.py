"""Pure exact BHES query timing frame receiver, no data or native entry."""
import hashlib,json,struct
HEADER=b"B1_WORKLOAD_READY_V1\n"
CLASS=b"BHES_QUERY_CLASS_V1\n"
TERMINAL=b"BHES_QUERY_TERMINAL_V1 "
CAP=1048576; FLOOR=100000000; NANO_CAP=180000000000; AGGREGATE_CAP=175000000000
CERT_BYTES=10174;CERT_SHA="a90d676a56e9c63489904ba12db904c6a7495927ffce3fe3ca6991615429889e"
SAMPLES=1024
def need(ok,why):
    if not ok:raise ValueError(why)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def canon(x):return (json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False)+"\n").encode("ascii")
def expected(raw):
    need(type(raw) is bytes and len(raw)==CERT_BYTES and sha(raw)==CERT_SHA,"exact immutable independent fixture certificate")
    def pairs(items):
        result={}
        for k,v in items:
            need(k not in result,"duplicate certificate key");result[k]=v
        return result
    def bad(_):raise ValueError("nonfinite certificate")
    v=json.loads(raw.decode("ascii","strict"),object_pairs_hook=pairs,parse_constant=bad)
    need(canon(v)==raw and v["samples"]==SAMPLES and v["warmups"]==32 and len(v["classes"])==17,"exact canonical fixed certificate")
    return v
def percentile(seq,p):
    s=sorted(seq);return s[(len(s)*p+99)//100-1]
def parse(raw,certificate,group):
    need(type(group) is int and 0<=group<4 and type(raw) is bytes and HEADER==raw[:len(HEADER)] and 0<len(raw)<=CAP,"exact protected READY, group and bounded raw")
    fixed=expected(certificate);classes=[c for c in fixed["classes"] if c["group"]==group]
    records=[];offset=len(HEADER);wall_total=0
    for c in classes:
        need(raw[offset:offset+len(CLASS)]==CLASS,"exact canonical class frame order")
        offset+=len(CLASS)
        length=8*8+5*64+8*SAMPLES
        need(offset+length<=len(raw),"bounded complete class payload")
        fields=struct.unpack_from("<8Q",raw,offset);offset+=64
        g,i,rows,warmups,N,total,direct,wall=fields
        need((g,i,rows,warmups,N,total)==(group,c["id"],c["rows"],32,c["n"],c["rows"]*c["n"]),"exact group/id/work/row counts")
        for key in ("data_sha256","query_sha256","ordered_sha256","bag_sha256","sample_sha256"):
            need(raw[offset:offset+64]==c[key].encode("ascii"),"exact independently frozen "+key);offset+=64
        need(N>=SAMPLES and N%SAMPLES==0,"exact fixed sample stride")
        ordinals=[(i+1)*N//SAMPLES-1 for i in range(SAMPLES)]
        need(sha((" ".join(map(str,ordinals))+"\n").encode("ascii"))==c["sample_sha256"],"exact fixed sampled ordinal sequence")
        samples=list(struct.unpack_from("<"+str(SAMPLES)+"Q",raw,offset));offset+=8*SAMPLES
        need(all(0<t<NANO_CAP for t in samples),"positive bounded direct samples")
        need(sum(samples)+N-SAMPLES<=direct<=wall<NANO_CAP and wall_total<=AGGREGATE_CAP-wall,"coherent exact direct samples plus unsampled minimum and aggregate wall")
        wall_total+=wall
        records.append({"id":i,"label":c["label"],"gate":c["gate"],"rows":rows,"calls":N,"total_rows":total,"direct_ns":direct,"wall_ns":wall,"adequate":direct>=FLOOR and wall>=FLOOR,"sample_sha256":sha(struct.pack("<"+str(SAMPLES)+"Q",*samples)),"p50_ns":percentile(samples,50),"p95_ns":percentile(samples,95),"p99_ns":percentile(samples,99)})
    terminal=TERMINAL+str(group).encode("ascii")+b" "+str(len(classes)).encode("ascii")+b"\n"
    need(raw[offset:]==terminal,"exact terminal and EOF, no extra class or bytes")
    need(len(records)==fixed["groups"][group]["classes"] and sum(r["calls"] for r in records)==fixed["groups"][group]["calls"],"exact group work total")
    return {"group":group,"classes":records,"wall_total_ns":wall_total,"all_adequate":all(r["adequate"] for r in records),"performance_claim":False}
if __name__=="__main__":raise RuntimeError("HARD source-only receiver; no runtime authority")
