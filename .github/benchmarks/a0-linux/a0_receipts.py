"""A0 exact 1024 qualified layout / separate 2048 collision-control workloads.
Pure fixture and receipt adapter; no filesystem, process, or timing operations.
"""
import hashlib,json,re
from dataclasses import dataclass
P="<urn:a0:p>";SEED="<urn:a0:seed>";BAL="<urn:a0:seed-balanced>"
NAMES=("window","pending","index","builds","build_failures","build_rows","build_bytes",
       "evictions","hits","misses","unknown","probes","sampled","sampled_bytes","tables")
MASK=(1<<64)-1
def sha(b):return hashlib.sha256(b).hexdigest()
def mix(x):
    x=((x^(x>>30))*0xbf58476d1ce4e5b9)&MASK
    x=((x^(x>>27))*0x94d049bb133111eb)&MASK
    return x^(x>>31)
def key(s,o):return (s<<32)|o
def term(c,i):return f"<urn:a0:{c}:{i}>"
def triple(s,p,o):return (s,p,o)
def nt(t):return " ".join(t)+" ."
def rows_bytes(rows):return "".join("\t".join(t)+"\n" for t in sorted(rows)).encode()
def ids(i):return (1,3) if i==0 else (2*i+2,2*i+3)
def target(i):return (term("s",i),P,term("o",i))
def point_layout(n):
    assert n in (1024,2048)
    rows=[target(i) for i in range(n)]
    hits=[];balanced=[]
    # This 1024 insertion order exactly mirrors corrected native fixture.
    # Separate 2048 control keeps natural 16:1 target/seed ratio.
    for i in range(64):
        k=(i*37+13)%n
        if n==1024:
            rows.extend([(term("s",k),BAL,term("o",k)),(term("s",k),BAL,term("o",(k+3)%n))])
            balanced.append((term("s",k),term("o",k)))
        if n==2048 or i<32:
            rows.extend([(term("s",k),SEED,term("o",k)),(term("s",k),SEED,term("o",(k+3)%n))])
            hits.append((term("s",k),term("o",k)))
    assert len(set(rows))==len(rows)
    return rows,hits,balanced
def query(p):
    return f"SELECT ?s ?o {{ ?s {p} ?o . ?s {P} ?o }}"
FULL="SELECT ?s ?p ?o { ?s ?p ?o }"
BROAD=f"SELECT ?s ?o {{ ?s {P} ?o }}"
def codec_model(n):
    pairs=[ids(i) for i in range(n)]
    lengths=[max(1,(s.bit_length()+6)//7)+max(1,((2*(o-s)).bit_length()+6)//7) for s,o in pairs]
    table=[0]*(2*n);max_insert=0;first_refusal=None
    for i,(s,o) in enumerate(pairs):
        k=key(s,o);j=mix(k)&(len(table)-1);p=1
        while table[j]:j=(j+1)&(len(table)-1);p+=1
        max_insert=max(max_insert,p)
        if p>16 and first_refusal is None:first_refusal=i
        table[j]=k
    def lookup(k):
        j=mix(k)&(len(table)-1)
        for _ in range(16):
            if table[j]==k:return "hit"
            if not table[j]:return "miss"
            j=(j+1)&(len(table)-1)
        return "unknown"
    def seek_bytes(t):
        i=next(i for i,p in enumerate(pairs) if p[0]==t[0])
        first=(i//1024)*1024;last=min(n,first+1024)
        lo,hi=0,(last-first+7)//8;count=0
        while lo<hi:
            mid=(lo+hi)//2;j=first+mid*8;count+=lengths[j]
            if pairs[j]<t:lo=mid+1
            else:hi=mid
        finish=min(last,first+lo*8);j=first if lo==0 else first+(lo-1)*8
        while j<finish:
            count+=lengths[j]
            if not pairs[j]<t:break
            j+=1
        if j<last:count+=sum(lengths[first+(j-first)//8*8:j+1])
        return count
    seeds=[]
    for i in range(32 if n==1024 else 64):
        k=(i*37+13)%n;s,o=pairs[k]
        seeds.extend([(s,o),(s,pairs[(k+3)%n][1])])
    seeds.sort();sample=[seek_bytes(v) for v in seeds[::16]]
    return {"n":n,"max_insert":max_insert,"first_refusal":first_refusal,
        "full_build_bytes":sum(lengths),"samples_per_read":len(sample),"sample_bytes_per_read":sum(sample),
        "bitmap_population":len({mix(key(s,o))&63 for s,o in seeds}),
        "hit_miss_unknown":[sum(lookup(key(*v))==kind for v in seeds) for kind in ("hit","miss","unknown")]}
@dataclass(frozen=True)
class Frame:
    kind:str
    request:str
    revision:int
    rows:int
    truth:bytes|None
    phase:str
    checkpoint:str|None=None
    def wire(self):
        return b"D\n" if self.kind=="D" else (self.kind+" "+str(len(self.request.encode()))+"\n").encode()+self.request.encode()
def schedule(n):
    rows,hits,balanced=point_layout(n);frames=[];rev=0
    for i in range(0,len(rows),64):
        chunk=rows[i:i+64];body="INSERT DATA { "+" ".join(nt(t) for t in chunk)+" }"
        assert len(body.encode())<=8192
        rev+=1;frames.append(Frame("U",body,rev,1,f"{len(chunk)} 0\n".encode(),"seed"))
    def d(name):frames.append(Frame("D","",rev,1,None,"diagnostic",name))
    def q(text,truth,phase):frames.append(Frame("Q",text,rev,truth.count(b"\n"),truth,phase))
    q(FULL,rows_bytes(rows),"full-before");d("zero")
    for i in range(1,257):
        q(query(SEED),rows_bytes(hits),"learn" if i<=128 else ("trigger" if i==129 else "after"))
        if i in (64,128,129,256):d(f"q{i}")
    if n==1024:
        # Distinct adverse controls, not pooled with hot workload timing.
        for _ in range(32):q(query(BAL),rows_bytes(balanced),"balanced-control")
        for _ in range(32):q(BROAD,rows_bytes([(term("s",i),term("o",i)) for i in range(n)]),"broad-control")
        d("controls")
    q(FULL,rows_bytes(rows),"full-after");d("final")
    return rows,frames
def ready(line):
    m=re.fullmatch(rb"READY a0-v1 ([0-9]+-[0-9]+-[0-9]+-[0-9]+) 0",line)
    if m is None:raise ValueError("READY")
    return m[1].decode()
def expected_diag(n,mode,checkpoint):
    if mode=="off":return {k:0 for k in NAMES}
    if mode!="on":raise ValueError("mode")
    if checkpoint=="zero":return {k:0 for k in NAMES}
    i={"q64":64,"q128":128,"q129":129,"q256":256,"controls":256,"final":256}[checkpoint]
    m=codec_model(n);cold=min(i,128) if n==1024 else i
    probes=n//16*i
    p={k:0 for k in NAMES};p.update(window=i//64,probes=probes,sampled=cold*m["samples_per_read"],
        sampled_bytes=cold*m["sample_bytes_per_read"])
    if i==128:p["pending"]=2
    if i>=129 and n==1024:
        p.update(index=2,builds=1,build_rows=1024,build_bytes=m["full_build_bytes"],
                 hits=32*(i-128),misses=32*(i-128),tables=1)
    if i>=129 and n==2048:
        # Exact model predicts bounded collision refusal; actual differs => HOLD,
        # never call absence of benefit a successful promotion.
        p.update(build_failures=1)
        # first refused insertion has still been decoded by broad cursor.
        refused=m["first_refusal"];p["build_rows"]=refused+1
        p["build_bytes"]=sum(max(1,(s.bit_length()+6)//7)+max(1,((2*(o-s)).bit_length()+6)//7)
                             for s,o in map(ids,range(refused+1)))
        if i==256:p["pending"]=2
    return p
def verify(frame,seq,header,body,n,mode):
    parts=header.decode("ascii").split()
    if len(parts)!=6 or parts[:2]!=["OK",frame.kind]:raise ValueError("status/header")
    idx,version,rows,size=map(int,parts[2:])
    if (idx,version,rows,size)!=(seq,frame.revision,frame.rows,len(body)) or size>2*1024**2:
        raise ValueError("sequence/revision/rows/size")
    if frame.kind=="D":
        x=body.decode("ascii").split()
        if len(x)!=16 or x[0]!=mode.upper() or not all(a.isdecimal() for a in x[1:]):
            raise ValueError("diagnostic format")
        c=dict(zip(NAMES,map(int,x[1:])))
        if c!=expected_diag(n,mode,frame.checkpoint):raise ValueError("diagnostic mismatch")
    elif frame.kind=="Q":
        lines=body.splitlines()
        if body and not body.endswith(b"\n"):raise ValueError("TSV newline")
        if len(lines)!=frame.rows or b"".join(x+b"\n" for x in sorted(lines))!=frame.truth:
            raise ValueError("exact RDF bag")
        c=None
    else:
        if body!=frame.truth:raise ValueError("exact update receipt")
        c=None
    return {"seq":seq,"revision":version,"phase":frame.phase,"rows":rows,
            "request_sha256":sha(frame.wire()),"response_sha256":sha(body),
            "bytes":size,"diagnostic":c}
def end(line,frames):
    return line==f"END {len(frames)} {frames[-1].revision}".encode()
def fixture_proof(n):
    rows,frames=schedule(n);c=codec_model(n)
    return {"n":n,"triples":len(rows),"ordered_nt_sha256":sha("".join(nt(t)+"\n" for t in rows).encode()),
            "rdf_sha256":sha(rows_bytes(rows)),"frames":len(frames),
            "seed_commits":sum(f.kind=="U" for f in frames),"seed_max_wire_bytes":max(len(f.wire()) for f in frames if f.kind=="U"),
            "timed_hot_reads":256,"controls":64 if n==1024 else 0,
            "schedule_sha256":sha(b"".join(f.wire() for f in frames)+b"X\n"),
            "codec_model":c,
            "diag_model":{f.checkpoint:expected_diag(n,"on",f.checkpoint) for f in frames if f.kind=="D"}}
if __name__=="__main__":
    print(json.dumps([fixture_proof(1024),fixture_proof(2048)],sort_keys=True,indent=2))
