"""B1 W1–W8 exact clean performance fixture certificate; pure source only."""
import hashlib,json,sys
def sha(x):return hashlib.sha256(x.encode("ascii")).hexdigest()
def iri(x):return "<urn:b1m:"+x+">"
def slot(x,i):return iri(f"{x}{i:04d}")
def number(n):return f'"{n}"^^<http://www.w3.org/2001/XMLSchema#integer>'
a,p,q,r=map(iri,("a","p","q","r"))
def triple(si,oi,alias=False):return (slot("s",si),p,slot("alt" if alias else "o",oi))
def line(t):return " ".join(t)+" ."
def bag(rows):return "".join(line(t)+"\n" for t in sorted(rows))
def seed(n,hubs,default):
    rows=[]
    for i in range(n):
        rows.extend([(slot("s",i),a,slot("alt",i)),triple(i,i)])
        if i<hubs:
            if default:
                rows.extend([(slot("s",i),q,number(7) if i==7 else slot("q",i)),(slot("o",i),r,slot("r",i))])
            else:
                rows.extend([(slot("s",i),q,iri(f"q{i:04d}-00")),(slot("o",i),r,iri(f"r{i:04d}-00"))])
    rows.extend((slot("x",i),a,slot("y",i)) for i in range(2048))
    assert len(rows)==len(set(rows))
    return rows
TRIGGER=(slot("x",0),a,slot("y",1))
LOW=triple(2,2)
def spec(name,n,hubs,default,low,first,second,kind,N):
    return dict(label=name,n=n,hubs=hubs,default=default,low=low,old=first,new=second,kind=kind,attempts=N,group=0 if name in ('W1','W2','W3','W4') else 1)
SPECS=[
spec("W1",4096,512,True,False,triple(511,511),triple(512,511,True),"swap",1024),
spec("W2",8192,1024,False,False,triple(4095,4095),triple(4094,4095,True),"swap",1024),
spec("W3",4097,512,False,False,triple(4096,4096),triple(4096,4096,True),"swap",1024),
spec("W4",4096,512,True,False,triple(511,511),triple(511,1025,True),"swap",1024),
spec("W5",4096,512,True,False,triple(511,511),triple(1025,511,True),"swap",1024),
spec("W6",4096,512,True,True,triple(511,511),triple(512,511,True),"swap",1024),
spec("W7",4096,512,True,False,LOW,LOW,"oneop",1024),
spec("W8",4096,512,True,False,triple(123,123,True),triple(0,0),"noop",8192),
]
def operation(c,i):
    x,y=c["old"],c["new"]
    if c["kind"]=="swap":return (x,y) if i%2==0 else (y,x)
    if c["kind"]=="oneop":return (x,None) if i%2==0 else (None,x)
    assert c["kind"]=="noop";return x,y
def request(d,a):
    out="DELETE DATA { "+line(d)+" }" if d else ""
    if a:out+=("; " if out else "")+"INSERT DATA { "+line(a)+" }"
    assert 0<len(out)<512
    return out
def step(rows,d,a):
    dc=0;ac=0
    if d and d in rows:rows.remove(d);dc=1
    if a and a not in rows:rows.add(a);ac=1
    return dc,ac
def ordinals(N):return sorted(2*((2*j+1)*(N//2)//512)+p for p in (0,1) for j in range(256))
def certificate(c):
    rows=seed(c["n"],c["hubs"],c["default"]);base=set(rows);ids={}
    for t in rows:
        for x in t:
            if x not in ids:ids[x]=len(ids)+1
    assert len(ids)+1>=16384 and TRIGGER not in base and all(x in ids for x in TRIGGER)
    setup=[request(None,TRIGGER)];base.add(TRIGGER)
    if c["low"]:
        assert LOW in base;base.remove(LOW);setup.append(request(LOW,None))
    assert all(x in ids for e in (c["old"],c["new"]) for x in e)
    # Independently derive fixed parity expected state, restore exact starting set.
    odd=set(base);d0,a0=step(odd,*operation(c,0));back=set(odd);d1,a1=step(back,*operation(c,1));assert back==base
    state=set(base);D=A=changed=0;h=hashlib.sha256()
    for i in range(c["attempts"]):
        d,a=operation(c,i);t=request(d,a);dc,ac=step(state,d,a);D+=dc;A+=ac;changed+=bool(dc or ac)
        assert len(state)==(len(odd) if i%2==0 else len(base))
        h.update(f"{i}|{dc}|{ac}|{len(t)}|{t}\n".encode("ascii"))
    assert state==base
    sample=ordinals(c["attempts"]);assert len(set(sample))==len(sample)==512 and sample[-1]<c["attempts"] and sum(i%2==0 for i in sample)==256
    return {**c,"target":c["label"] in ("W1","W2","W3"),"input_rows":len(rows),"slots":len(ids)+1,"input_sha256":sha("".join(line(t)+"\n" for t in rows)),"setup_sha256":sha("\n".join(setup)+"\n"),"seed":{"rows":len(base),"sha256":sha(bag(base))},"odd":{"rows":len(odd),"sha256":sha(bag(odd))},"final":{"rows":len(state),"sha256":sha(bag(state))},"delete_insert_parity":[[d0,a0],[d1,a1]],"changed":changed,"deleted":D,"inserted":A,"ordered_request_receipt_sha256":h.hexdigest(),"sample_ordinals_sha256":sha(" ".join(map(str,sample))+"\n")}
def generate():
    groups=[{"group":g,"name":("WA","WB")[g],"classes":[certificate(c) for c in SPECS if c["group"]==g]} for g in (0,1)]
    sums=[[sum(x[k] for x in g["classes"]) for k in ("attempts","changed","deleted","inserted")] for g in groups]
    assert sums==[[4096,4096,4096,4096],[11264,3072,2560,2560]]
    return {"kind":"B1 W clean exact fixture source","groups":groups,"samples_per_class":512,"warmup":2}
def cpp(doc):
    def T(x):return "{"+",".join(json.dumps(e) for e in x)+"}"
    def B(x):return "true" if x else "false"
    rows=[]
    for g in doc["groups"]:
        for c in g["classes"]:
            # Exact full terms rather than re-derived string ordinals in helper.
            f=[c["group"],json.dumps(c["label"]),json.dumps(c["kind"]),c["n"],c["hubs"],B(c["default"]),B(c["low"]),T(c["old"]),T(c["new"]),c["attempts"],c["input_rows"],c["slots"],c["seed"]["rows"],c["odd"]["rows"],c["changed"],c["deleted"],c["inserted"],"{"+",".join("{"+",".join(map(str,p))+"}" for p in c["delete_insert_parity"])+"}",json.dumps(c["input_sha256"]),json.dumps(c["setup_sha256"]),json.dumps(c["seed"]["sha256"]),json.dumps(c["odd"]["sha256"]),json.dumps(c["final"]["sha256"]),json.dumps(c["ordered_request_receipt_sha256"]),json.dumps(c["sample_ordinals_sha256"])]
            rows.append("  {"+",".join(map(str,f))+"},")
    return "\n".join(rows)
if __name__=="__main__":
    d=generate()
    if sys.argv[1:]==["--cpp"]:print(cpp(d))
    elif not sys.argv[1:]:print(json.dumps(d,sort_keys=True,indent=2))
    else:raise ValueError("pure fixed fixtures")
