"""Independent exact C fixture and lossless receipt oracle; no native."""
import base64,hashlib,json,math,re,sys
from pathlib import Path
from benchmark_sprc_adaptive_buffer_receipts import Gamma,need,fnv,num,CAP
def expected():
    rows=[]
    for direction in ("SO","OS"):
        for shape in ("before_first","far_raw_hit","far_raw_miss"):
            n=65536 if shape=="before_first" else 16384
            result=1 if shape=="far_raw_hit" else 0
            rows.append(dict(name=direction+"_"+shape,kind="degree_batch",ops=256,rows=result*256,
                             digest=fnv(num(result)*256),warm=16,calls=n))
    need(len(rows)==6 and sum(x["calls"] for x in rows)==196608,"exact fixed control work")
    return rows
def parse(raw,mode):
    need(type(raw) is bytes and len(raw)<=CAP and raw.endswith(b"\n"),"bounded receipt")
    need(mode in ("OFF","ON"),"exact mode")
    classes=expected();lines=raw.decode("ascii").splitlines()
    need(len(lines)==7+2*len(classes) and lines[:2]==["B1_WORKLOAD_READY_V1","SPRC FUSED CONTROL BUFFERED V1 "+mode+" C"],"exact group C framing")
    policy={}
    for i,(direction,shape) in enumerate((("SO","HIGH"),("SO","RAW"),("OS","HIGH"),("OS","RAW"))):
        m=re.fullmatch(r"CONTROL_POLICY "+direction+r" "+shape+r" ([1-9][0-9]{0,5}) ([1-9][0-9]{0,5}) ([1-9][0-9]{0,8}) (0|19) (0|[1-9][0-9]{0,7}) ([1-9][0-9]{0,5}) ([1-9][0-9]{0,8}) ([1-9][0-9]{0,5}) ([1-9][0-9]{0,5})",lines[2+i])
        need(m is not None,"exact policy record")
        first,stream,rawcap,n,dircap,counts,countcap,second,rank=map(int,m.groups())
        need((first,stream,counts,second,rank)==((1170,1171,4096,1234,222) if shape=="HIGH" else (293,128,128,357,64)),"exact independent geometry")
        need(rawcap>=stream and countcap>=counts,"actual capacities")
        if shape=="HIGH" and mode=="ON":need(n==19 and dircap>=n and rawcap+dircap*8+4<counts*4,"high typed budget")
        else:need(n==dircap==0,"raw control no directory")
        policy[direction+"_"+shape]=dict(first_group=first,raw_bytes=stream,raw_capacity=rawcap,directory_records=n,directory_capacity=dircap,count_size=counts,count_capacity=countcap,second_group=second,second_rank=rank)
    # independent predicate-ID assignment arithmetic from seed RDF order.
    need(all((4096+(i*29)%64+3)//7<1170 for i in range(256)),"all before first")
    need(all((2048+7*(96+(i*29)%32)+3+d)//7-293>=64 for i in range(256) for d in (0,1)),"all far no-directory")
    out=[];total=wall_sum=call_count=0
    for i,c in enumerate(classes):
        head=f"CLASS {c['name']} {c['kind']} {c['ops']} {c['rows']} {c['digest']} {c['warm']} {c['calls']}"
        match=re.fullmatch(re.escape(head)+r" ([1-9][0-9]{0,6}) ([1-9][0-9]{0,7}) ([1-9][0-9]{0,11}) ([1-9][0-9]{0,11})",lines[6+2*i])
        need(match is not None,"exact oracle and fixed class")
        distinct,bits,elapsed,class_wall=map(int,match.groups());need(distinct<=c["calls"] and elapsed<=class_wall<180_000_000_000,"exact class bounds")
        need(lines[7+2*i].startswith("HIST "),"exact histogram framing")
        decoder=Gamma(lines[7+2*i][5:],bits)
        prior=count=sum_ns=0;quantiles=[];targets=[(c["calls"]+1)//2,(95*c["calls"]+99)//100,(99*c["calls"]+99)//100]
        for _ in range(distinct):
            n=prior+decoder.positive();freq=decoder.positive()
            need(prior<n<10_000_000_000 and 0<freq<=c["calls"]-count,"bounded exact ordered frequency")
            prior=n;count+=freq;sum_ns+=n*freq
            need(sum_ns<=elapsed,"actual sum")
            while len(quantiles)<3 and count>=targets[len(quantiles)]:quantiles.append(n)
        need(decoder.i==bits and count==c["calls"] and sum_ns==elapsed and len(quantiles)==3,"complete exact full frequency/EOF")
        call_count+=count;total+=elapsed;wall_sum+=class_wall
        out.append({**c,"sample_unit":"256-probe degree batch" if c["kind"]=="degree_batch" else "query",
                    "actual_count":count,"distinct":distinct,"p50_ns":quantiles[0],"p95_ns":quantiles[1],"p99_ns":quantiles[2],
                    "sum_ns_all_calls":elapsed,"class_wall_ns":class_wall,
                    "timed_ops_per_second_all_calls":count*c["ops"]*1e9/elapsed,
                    "class_wall_ops_per_second":count*c["ops"]*1e9/class_wall,
                    "adequate_all_call_duration":elapsed>=100_000_000 and class_wall>=100_000_000})
    m=re.fullmatch(f"DONE {len(classes)} {call_count} {total} {wall_sum} ([1-9][0-9]{{0,11}})",lines[-1])
    need(m is not None and total<=wall_sum<=int(m[1])<180_000_000_000,"exact whole-group wall")
    return dict(kind="SPRC fused controls complete lossless frequency receipt",raw_sha256=hashlib.sha256(raw).hexdigest(),mode=mode,group="C",wall_ns=int(m[1]),classes=out,policy=policy,chronology_available=False)
def gamma_encode(pairs):
    bits=[]
    def add(n):
        v=bin(n)[2:];bits.extend([0]*(len(v)-1));bits.extend(map(int,v))
    for a,b in pairs:add(a);add(b)
    n=len(bits);raw=bytearray((n+7)//8)
    for i,b in enumerate(bits):
        if b:raw[i//8]|=128>>(i%8)
    return n,base64.b64encode(raw).decode("ascii")
def synthetic(mode):
    lines=["B1_WORKLOAD_READY_V1","SPRC FUSED CONTROL BUFFERED V1 "+mode+" C"]
    for d in ("SO","OS"):
        lines.append(f"CONTROL_POLICY {d} HIGH 1170 1171 2048 {'19 19' if mode=='ON' else '0 0'} 4096 4096 1234 222")
        lines.append(f"CONTROL_POLICY {d} RAW 293 128 128 0 0 128 128 357 64")
    total=wall=nc=0
    for c in expected():
        n=c["calls"];a=n//2;b=n-a;ns=1000*a+1003*b;bits,h=gamma_encode([(1000,a),(3,b)])
        cw=ns+1000;total+=ns;wall+=cw;nc+=n
        lines.append(f"CLASS {c['name']} {c['kind']} {c['ops']} {c['rows']} {c['digest']} {c['warm']} {n} 2 {bits} {ns} {cw}")
        lines.append("HIST "+h)
    lines.append(f"DONE 6 {nc} {total} {wall} {wall+1000}")
    return ("\n".join(lines)+"\n").encode()
def bounds():
    rows=expected();n=sum(x["calls"] for x in rows)
    bits=math.ceil(6/math.log(2)*(2*180e9/(math.e**2))**(1/3)*sum(math.sqrt(x["calls"]) for x in rows)**(2/3)*1.01)
    output=4*((bits+23)//24)+8*len(rows)+256*len(rows)+256+1024
    need(output<CAP,"proved complete receipt bound")
    return dict(group="C",classes=len(rows),all_calls=n,max_class_calls=max(x["calls"] for x in rows),max_latency_vector_bytes=8*max(x["calls"] for x in rows),bound_gamma_bits_with_margin=bits,bounded_ascii_receipt_bytes=output,cap=CAP)
if __name__=="__main__":
    if len(sys.argv)==3:print(json.dumps(parse(Path(sys.argv[1]).read_bytes(),sys.argv[2]),indent=2))
    else:
        need(len(sys.argv)==1,"usage [raw MODE]")
        pos=neg=0
        for mode in ("OFF","ON"):
            r=synthetic(mode);p=parse(r,mode)
            need(all(c["p50_ns"]==1000 and c["p95_ns"]==1003 and c["p99_ns"]==1003 for c in p["classes"]),"exact scalar quantile")
            pos+=1
            bad=[r[:-1],r+b"X\n",r.replace(b"CONTROL_POLICY SO HIGH 1170",b"CONTROL_POLICY SO HIGH 1171",1),
                 r.replace(b"CONTROL_POLICY SO RAW 293 128 128 0 0",b"CONTROL_POLICY SO RAW 293 128 128 19 19",1),
                 r.replace(b" 1234 222",b" 1234 223",1),r.replace(b"HIST ",b"HIST !",1),
                 r.replace(b" 65536 2 ",b" 65535 2 ",1),r.replace(b" 256 0 ",b" 256 1 ",1)]
            for x in bad:
                try:parse(x,mode)
                except (ValueError,UnicodeError):neg+=1
                else:raise AssertionError("negative accepted")
        print(json.dumps(dict(kind="pure exact C receipt model, no timing",positive=pos,negative=neg,bounds=bounds(),classes=expected()),sort_keys=True))
