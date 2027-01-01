"""Exact fixed ECPP clean synthetic fixture/oracle. Pure source only; no native."""
import hashlib,json,sys
from collections import OrderedDict
def sha(b):return hashlib.sha256(b if type(b)is bytes else b.encode("ascii")).hexdigest()
def term(n):return f"<urn:dsdm:v{n:08d}>"
def pred(p):return f"<urn:dsdm:p{p}>"
def row(e):return f"{term(e[0])} {pred(e[1])} {term(e[2])} ."
def bag(rows):return "".join(row(e)+"\n" for e in sorted(rows))
def req(insert,rows):return ("INSERT DATA { " if insert else "DELETE DATA { ")+"".join(row(e)+" " for e in sorted(rows))+"}"
def dense(E,P,n):
    x={(i,p,100+i) for p in range(P) for i in range(n)}
    for p in range(P):
        for i in range(n):
            for j in range(n):
                if len(x)==E:return x
                x.add((i,p,100+j))
    assert len(x)==E
    return x
def seed(c):
    return {(i,0,20000+(17*i)%4096) for i in range(4096)} if c["shape"]=="sparse" else dense(c["E"],c["P"],c["n"])
def add_case(group,label,shape,E,P,n,N,kind,first,retained=False):
    c=dict(group=group,label=label,shape=shape,E=E,P=P,n=n,attempts=N,kind=kind,first_insert=first,retained=retained)
    base=seed(c)
    if shape=="sparse":edit=[(0,0,20000)];absent=(0,0,20001)
    else:
        assert (0,0,100) in base
        missing=next(((i,p,100+j) for p in range(P) for i in range(n) for j in range(n) if (i,p,100+j) not in base),None)
        absent=missing or (0,0,50000)
        edit=[absent if first and kind=="changed" else (0,0,100)]
    if kind=="multirow":edit=[(0,0,100),(1,0,101)]
    if kind=="multiop":edit=[(0,0,100)];assert absent not in base
    c["edits"]=edit;c["absent"]=absent;c["k"]=0 if kind=="noop" else len(edit)
    return c
CASES=[
 add_case(0,"T01_dense4096","dense",4096,1,64,2048,"changed",False),
 add_case(0,"T02_dense8192_p8_wah","dense",8192,8,32,1024,"changed",False),
 add_case(0,"T03_threshold_above_2080_2081","dense",2080,1,64,2048,"changed",True),
 add_case(0,"C01_threshold_cross_2079_2080","dense",2079,1,64,2048,"changed",True),
 add_case(1,"C02_sparse4096","sparse",4096,1,4096,2048,"changed",False),
 add_case(1,"C03_threshold_below_2078_2079","dense",2079,1,64,2048,"changed",False),
 add_case(1,"C04_known_noop4095","dense",4095,1,64,4096,"noop",False),
 add_case(1,"C05_novel4096","dense",4096,1,64,1024,"novel",True),
 add_case(1,"C06_multi_row4096","dense",4096,1,64,2048,"multirow",False),
 add_case(1,"C07_multi_op4095","dense",4095,1,64,2048,"multiop",False),
 add_case(2,"T04_retained_dense4096","dense",4096,1,64,2048,"changed",False,True),
 add_case(2,"T05_retained_dense8192_p8","dense",8192,8,32,1024,"changed",False,True),
 add_case(2,"C08_retained_known_noop4095","dense",4095,1,64,4096,"noop",False,True),
 add_case(2,"C09_retained_novel4096","dense",4096,1,64,1024,"novel",True,True),
]
def filler(c):return {(10000+2*i,9,10001+2*i) for i in range(8192)} if c["retained"] else set()
def input_text(c,base):
    head=[(0,p,100) for p in range(c["P"])] if c["shape"]=="dense" else []
    assert set(head)<=base
    return "".join(row(e)+"\n" for e in head)+bag(base-set(head))+bag(filler(c))
def ordinals(N):return sorted(2*((2*j+1)*(N//2)//1024)+p for p in (0,1) for j in range(512))
def operation(c,base,i):
    k=c["kind"];edit=set(c["edits"]);absent=c["absent"]
    if k=="novel":return set(),{(0,0,50000+i)}
    if k=="noop":return (set(),{min(base)}) if i%2==0 else ({absent},set())
    if k=="multiop":return (edit,{absent}) if i%2==0 else ({absent},edit)
    return (set(),edit) if ((i%2==0)==c["first_insert"]) else (edit,set())
def request(d,a):
    assert d or a
    return (req(False,d)+" ; "+req(True,a)) if d and a else req(bool(a),a or d)
def step(x,d,a):
    delete=len(x&d);x-=d
    insert=len(a-x);x|=a
    return delete,insert
def graph_pin(x):return {"rows":len(x),"sha256":sha(bag(x))}
def incidence(x):return len({e[0] for e in x})+len({e[2] for e in x})
def gate(x):return len(x)//8//(len({e[1] for e in x})+1)>=incidence(x)+2
def certificate(c):
    base=seed(c);assert len(base)==c["E"]
    init=input_text(c,base);assert len(set(init.splitlines()))==len(base)+len(filler(c))
    lexical={};next_id=1
    # Exact source insertion order and shared lexical endpoint vocabulary:
    # build_graph interns s,p,o sequentially, predicate head introduced first.
    for line in init.splitlines():
        for token in line.split()[:3]:
            if token not in lexical:lexical[token]=next_id;next_id+=1
    if c["P"]==8:
        ids=[lexical[pred(p)] for p in range(8)]
        assert ids==[2,4,5,6,7,8,9,10] and len(ids)>=8
    if c["retained"]:assert next_id>=16384 and len(filler(c))==8192
    anchors=sorted(filler(c));anchor_text=""
    for i in range(0,len(anchors),128):
        t=req(False,anchors[i:i+128]);assert len(t)==15+58*len(anchors[i:i+128]);anchor_text+=t+"\n"
    x=set(base);D=A=patch=0;h=hashlib.sha256()
    for i in range(c["attempts"]):
        d,a=operation(c,base,i);t=request(d,a)
        eligible=gate(x) if i<2 else observed[i%2] if c["kind"]=="changed" else False
        if i==0:observed=[eligible]
        elif i==1:observed.append(eligible)
        dc,ac=step(x,d,a);D+=dc;A+=ac
        if c["kind"]=="changed" and eligible:patch+=1
        h.update(f"{i}|{dc}|{ac}|{len(t)}|{t}\n".encode("ascii"))
    sample=ordinals(c["attempts"]);assert len(sample)==len(set(sample))==1024 and sample[-1]<c["attempts"]
    expected={**c,"deleted":D,"inserted":A,"seed":graph_pin(base),"final":graph_pin(x),"input_sha256":sha(init),"anchor_request_sha256":sha(anchor_text),"anchor_rows":len(anchors),"ordered_request_receipt_sha256":h.hexdigest(),"sample_ordinals_sha256":sha(" ".join(map(str,sample))+"\n"),"predicted_patch_count":patch,"initial_incidence":incidence(base),"dictionary_slots":next_id}
    return expected
def generate():
    groups=[{"group":g,"classes":[certificate(c) for c in CASES if c["group"]==g]} for g in range(3)]
    assert [sum(c["attempts"] for c in g["classes"]) for g in groups]==[7168,13312,8192]
    assert [sum(c["deleted"] for c in g["classes"]) for g in groups]==[3584,6144,1536]
    assert [sum(c["inserted"] for c in g["classes"]) for g in groups]==[3584,7168,2560]
    assert [sum(c["predicted_patch_count"] for c in g["classes"]) for g in groups]==[6144,0,3072]
    return {"kind":"ECPP clean exact synthetic stage fixtures","groups":groups,"samples_per_class":1024,"warmup":32}
def cpp(doc):
    def E(e):return "{"+",".join(map(str,e))+"}"
    def B(x):return "true" if x else "false"
    lines=[]
    for g in doc["groups"]:
        for c in g["classes"]:
            nums=[c["group"],json.dumps(c["label"]),json.dumps(c["kind"]),json.dumps(c["shape"]),c["E"],c["P"],c["n"],c["attempts"],B(c["first_insert"]),B(c["retained"]),"{"+",".join(E(x) for x in c["edits"])+"}",E(c["absent"]),c["anchor_rows"],c["dictionary_slots"],c["seed"]["rows"],c["final"]["rows"],c["deleted"],c["inserted"],*[json.dumps(c[k]) for k in ("input_sha256","anchor_request_sha256")],json.dumps(c["seed"]["sha256"]),json.dumps(c["final"]["sha256"]),json.dumps(c["ordered_request_receipt_sha256"]),json.dumps(c["sample_ordinals_sha256"])]
            lines.append("  {"+",".join(map(str,nums))+"},")
    return "\n".join(lines)
if __name__=="__main__":
    d=generate()
    if sys.argv[1:]==["--cpp"]:print(cpp(d))
    elif not sys.argv[1:]:print(json.dumps(d,sort_keys=True,indent=2))
    else:raise ValueError("pure fixed oracle only")
