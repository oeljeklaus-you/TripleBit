"""Independent mathematical class oracle and bounded raw receipt parser."""
import base64,binascii,functools,hashlib,json,math,re,sys
from pathlib import Path
MASK=(1<<64)-1
CAP=1048576
TARGET_NS=150_000_000
PREVIOUS_MIN_NS={'SO_early_hit': 32233208, 'SO_early_miss': 30678867, 'SO_mid_hit': 61357936, 'SO_mid_miss': 59753857, 'SO_late_hit': 43614750, 'SO_late_miss': 42751945, 'SO_small': 5409455, 'SO_sparse': 3525059, 'SO_dense': 12624945, 'OS_early_hit': 32182152, 'OS_early_miss': 30454708, 'OS_mid_hit': 61884062, 'OS_mid_miss': 60309894, 'OS_late_hit': 43692412, 'OS_late_miss': 42500473, 'OS_small': 5160450, 'OS_sparse': 3721356, 'OS_dense': 12522732, 'overlap': 1459048923, 'disjoint': 291975592, 'small_overlap': 1903372, 'SO_variable': 732627422, 'OS_variable': 646161261, 'small_variable': 2456597, 'sparse_variable': 1331584, 'full_scan_p': 135933, 'SO_enum': 7833810, 'OS_enum': 7871831}
def need(ok,msg):
    if not ok:raise ValueError(msg)
def term(part,i=0):return f"<urn:sprc-read:{part}:{i}>"
def row(s,p,o,oi=0):return (term(s),term("p",p),term(o,oi))
def fnv(payload):
    h=14695981039346656037
    for b in payload:h=((h^b)*1099511628211)&MASK
    return h
def num(n):return n.to_bytes(8,"little")
def string(v):return v.encode("ascii")+b"\0"
@functools.lru_cache(maxsize=1)
def expected():
    classes=[]
    def add(name,kind,ops,rows,digest,samples):
        classes.append(dict(name=name,kind=kind,ops=ops,rows=rows,digest=digest,warm=16,samples=samples))
    for direction in ("SO","OS"):
        for label,start in (("early",0),("mid",2048),("late",4032)):
            for hit in (True,False):
                keys=[2*(start+i*29%64)+(0 if hit else 1) for i in range(256)]
                values=[0 if not hit else (1 if direction=="OS" else 2+(k<32)) for k in keys]
                add(f"{direction}_{label}_{'hit' if hit else 'miss'}","degree_batch",256,sum(values),fnv(b"".join(map(num,values))),4096)
        for shape in ("small","sparse","dense"):
            if shape=="small":values=[int(i*11%32<16) for i in range(256)]
            elif shape=="sparse":values=[int((i//10)%2==0) for i in range(256)]
            else:values=[int(i%2==0) for i in range(256)]
            add(f"{direction}_{shape}","degree_batch",256,sum(values),fnv(b"".join(map(num,values))),2048)
    def cursor(name,rows):
        rows=sorted(rows)
        add(name,"cursor",1,len(rows),fnv(b"".join(string(v) for r in rows for v in r)),1024)
    evens=range(0,8192,2)
    target=[row("hub",i,"target") for i in evens]
    overlap=[row("hub",i,"small-overlap") for i in range(0,32,2)]
    cursor("overlap",target)
    cursor("disjoint",[])
    cursor("small_overlap",overlap)
    cursor("SO_variable",target+overlap+[row("hub",i,"extra",i) for i in evens])
    cursor("OS_variable",target)
    cursor("small_variable",[row("small-s",i,"small-o") for i in range(16)])
    cursor("sparse_variable",[row("sparse-s",i*1700,"sparse-o") for i in range(10)])
    cursor("full_scan_p",[row("seed-s",0,"seed-o"),row("hub",0,"target"),row("hub",0,"extra"),
                          row("hub",0,"small-overlap"),row("small-s",0,"small-o"),row("sparse-s",0,"sparse-o"),row("dense-s",0,"dense-o")])
    for direction in ("SO","OS"):
        pairs=sorted((term("p",i),1 if direction=="OS" else 2+(i<32)) for i in evens)
        add(direction+"_enum","enum",1,len(pairs),fnv(b"".join(string(p)+num(n) for p,n in pairs)),1024)
    for c in classes:
        old=c["samples"];minimum=PREVIOUS_MIN_NS[c["name"]]
        samples=2048 if c["kind"]!="degree_batch" and minimum<100_000_000 else old
        stride=max(1,(TARGET_NS*old+minimum*samples-1)//(minimum*samples))
        c.update(old_samples=old,old_min_sum_ns=minimum,samples=samples,stride=stride,calls=samples*stride)
        need(1024<=samples<=4096 and 0<stride and c["calls"]<=2_000_000,"exact bounded fixed sampling")
    need(len(classes)==28 and sum(c["samples"] for c in classes)==77824 and sum(c["calls"] for c in classes)==1974272,"oracle exact class/call/sample count")
    return classes

GROUP_A={"SO_early_miss","SO_mid_miss","SO_late_miss","SO_small","OS_early_miss","OS_mid_miss","OS_late_miss","OS_dense","OS_variable","small_variable","full_scan_p","OS_enum"}
def schedule(group):
    need(group in ("A","B"),"fixed group")
    return [x for x in expected() if (x["name"] in GROUP_A)==(group=="A")]
class Gamma:
    def __init__(self,text,bits):
        need(len(text)<=CAP,"encoded bound")
        try:self.raw=base64.b64decode(text,validate=True)
        except binascii.Error:raise ValueError("base64")
        need(base64.b64encode(self.raw).decode("ascii")==text and bits>0 and len(self.raw)==(bits+7)//8,"canonical base64 and exact bit length")
        need(not (self.raw[-1]&((1<<(8-bits%8))-1)) if bits%8 else True,"zero padding")
        self.bits=bits;self.i=0
    def bit(self):
        need(self.i<self.bits,"gamma EOF")
        bit=(self.raw[self.i//8]>>(7-self.i%8))&1
        self.i+=1;return bit
    def positive(self):
        z=0
        while not self.bit():
            z+=1;need(z<34,"bounded gamma integer")
        n=1
        for _ in range(z):n=(n<<1)|self.bit()
        return n
def parse(raw,mode,group):
    need(type(raw) is bytes and len(raw)<=CAP and raw.endswith(b"\n"),"bounded receipt")
    need(mode in ("OFF","ON"),"policy")
    classes=schedule(group)
    lines=raw.decode("ascii").splitlines()
    need(len(lines)==5+2*len(classes) and lines[:2]==["B1_WORKLOAD_READY_V1","SPRC ADAPTIVE BUFFERED V1 "+mode+" "+group],"exact group framing")
    policy={}
    for i,direction in enumerate(("SO","OS")):
        m=re.fullmatch(r"POLICY "+direction+r" (0) (1171) ([1-9][0-9]{0,8}) (0|19) (0|[1-9][0-9]{0,7}) (4096) ([1-9][0-9]{0,8}) (64) (223)",lines[2+i])
        need(m is not None,"actual raw/typed hub policy")
        first,stream,rawcap,records,dircap,counts,countcap,g64,r64=map(int,m.groups())
        need(rawcap>=stream and countcap>=counts,"actual vector capacities")
        need(records==dircap==0 if mode=="OFF" else records==19 and dircap>=records and rawcap+dircap*8+4<counts*4,"typed/raw capacity policy")
        policy[direction]=dict(first_group=first,raw_bytes=stream,raw_capacity=rawcap,directory_records=records,directory_capacity=dircap,count_size=counts,count_capacity=countcap,second_group=g64,second_rank=r64)
    out=[];total=wall_sum=call_count=0
    for i,c in enumerate(classes):
        head=f"CLASS {c['name']} {c['kind']} {c['ops']} {c['rows']} {c['digest']} {c['warm']} {c['calls']}"
        match=re.fullmatch(re.escape(head)+r" ([1-9][0-9]{0,6}) ([1-9][0-9]{0,7}) ([1-9][0-9]{0,11}) ([1-9][0-9]{0,11})",lines[4+2*i])
        need(match is not None,"exact oracle and fixed class")
        distinct,bits,elapsed,class_wall=map(int,match.groups());need(distinct<=c["calls"] and elapsed<=class_wall<180_000_000_000,"exact class bounds")
        need(lines[5+2*i].startswith("HIST "),"exact histogram framing")
        decoder=Gamma(lines[5+2*i][5:],bits)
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
    return dict(kind="SPRC adaptive current source complete lossless frequency receipt",raw_sha256=hashlib.sha256(raw).hexdigest(),mode=mode,group=group,wall_ns=int(m[1]),classes=out,policy=policy,chronology_available=False)
def gamma_encode(pairs):
    bits=[]
    def add(n):
        v=bin(n)[2:];bits.extend([0]*(len(v)-1));bits.extend(map(int,v))
    for a,b in pairs:add(a);add(b)
    n=len(bits);raw=bytearray((n+7)//8)
    for i,b in enumerate(bits):
        if b:raw[i//8]|=128>>(i%8)
    return n,base64.b64encode(raw).decode("ascii")
def synthetic(mode,group):
    lines=["B1_WORKLOAD_READY_V1","SPRC ADAPTIVE BUFFERED V1 "+mode+" "+group]
    for direction in ("SO","OS"):
        lines.append(f"POLICY {direction} 0 1171 2048 {'0 0' if mode=='OFF' else '19 19'} 4096 4096 64 223")
    total=wall=nc=0
    for c in schedule(group):
        # Mixed two values, every exact sample occurrence kept.
        n=c["calls"];a=n//2;b=n-a;ns=1000*a+1003*b;bits,h=gamma_encode([(1000,a),(3,b)])
        cw=ns+1000;total+=ns;wall+=cw;nc+=n
        lines.append(f"CLASS {c['name']} {c['kind']} {c['ops']} {c['rows']} {c['digest']} {c['warm']} {n} 2 {bits} {ns} {cw}")
        lines.append("HIST "+h)
    lines.append(f"DONE {len(schedule(group))} {nc} {total} {wall} {wall+1000}")
    return ("\n".join(lines)+"\n").encode()
def bounds(group):
    rows=schedule(group);n=sum(c["calls"] for c in rows)
    # For class k distinct times, gamma bit length <=
    # 2k[1+log2(e*S*n/k^3)] via weighted AM-GM and k! >= (k/e)^k.
    # Max over k gives (6/ln2)*(2*S*n/e^2)^(1/3).
    # Sum across classes with total API S<=180e9; Holder gives bound below.
    sum_sqrt=sum(math.sqrt(c["calls"]) for c in rows)
    bits=6/math.log(2)*(2*180e9/(math.e**2))**(1/3)*sum_sqrt**(2/3)
    # Round each class's gamma bytes and base64 independently, overhead
    # <= two padding bytes and one byte rounding per class, <8 base64 chars.
    # Integer margin +1% protects display/float rounding; source actual cap
    # additionally checks full buffered text (never trims).
    max_bits=math.ceil(bits*1.01)
    max_output=4*((max_bits+23)//24)+8*len(rows)+256*len(rows)+256+512
    need(max_output<CAP,"proved conservative output cap")
    return dict(group=group,classes=len(rows),all_calls=n,max_class_calls=max(c["calls"] for c in rows),
        max_latency_vector_bytes=8*max(c["calls"] for c in rows),bound_gamma_bits_with_margin=max_bits,
        bounded_ascii_receipt_bytes=max_output,cap=CAP)
if __name__=="__main__":
    if len(sys.argv)==4:print(json.dumps(parse(Path(sys.argv[1]).read_bytes(),sys.argv[2],sys.argv[3]),indent=2))
    else:
        need(len(sys.argv)==1,"usage [raw MODE GROUP]")
        positive=negative=0
        for group in ("A","B"):
            for mode in ("OFF","ON"):
                raw=synthetic(mode,group);r=parse(raw,mode,group);need(all(x["p50_ns"]==1000 and x["p95_ns"]==1003 and x["p99_ns"]==1003 for x in r["classes"]),"exact synthetic quantiles");positive+=1
            raw=synthetic("OFF",group);first=schedule(group)[0]
            bad=[raw[:-1],raw+b"X\n",raw.replace(b"B1_WORKLOAD_READY_V1",b"B1_WORKLOAD_READY_V2",1),
                 raw.replace(f"SPRC ADAPTIVE BUFFERED V1 OFF {group}".encode(),f"SPRC ADAPTIVE BUFFERED V1 ON {group}".encode(),1),
                 raw.replace(str(first["digest"]).encode(),b"0",1),raw.replace(b"HIST ",b"HIST !",1),raw.replace(b"POLICY SO",b"POLICY XX",1),raw.replace(b" 4096 4096 64 223",b" 4096 1 64 223",1),
                 raw.replace(f" {first['calls']} 2 ".encode(),f" {first['calls']-1} 2 ".encode(),1),
                 raw.replace(b"HIST ",b"HIST A",1),b"x"*(CAP+1)]
            for broken in bad:
                try:parse(broken,"OFF",group)
                except (ValueError,UnicodeError):negative+=1
                else:raise AssertionError("negative accepted")
        print(json.dumps(dict(kind="pure exact receipt model, no timing",positive=positive,negative=negative,bounds=[bounds(x) for x in ("A","B")],classes=expected()),sort_keys=True))
