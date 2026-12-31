"""HARD source-only exact W/R route receipt model, no native or provider entry."""
import hashlib,json,functools
import rank_oracle as rank
a,p,q,r=rank.a,rank.p,rank.q,rank.r
slot,iri,number,checksum=rank.slot,rank.iri,rank.number,rank.checksum
CAP=65536
FIELDS=("preflight","decline","preflight_code","so_attempt","so_accept","so_block","so_reason",
        "os_attempt","os_accept","os_block","os_reason","plan","defer_delete","so_encoded","os_encoded",
        "so_installed","os_installed","legacy","noop_return","changed_return","fusion_return")
def need(x,m):
    if not x:raise ValueError(m)
def row(si,oi,alias=False):return (slot("s",si),p,slot("alt" if alias else "o",oi))
def trigger():return None,(slot("x",0),a,slot("y",1))
def seed(n,hubs,fanout=1):
    rows=[]
    for i in range(n):
        rows.extend([(slot("s",i),a,slot("alt",i)),(slot("s",i),p,slot("o",i))])
        if i<hubs:
            for f in range(fanout):
                rows.extend([(slot("s",i),q,iri(f"q{i:04d}-{f:02d}")),(slot("o",i),r,iri(f"r{i:04d}-{f:02d}"))])
    rows.extend((slot("x",i),a,slot("y",i)) for i in range(2048))
    need(len(rows)==len(set(rows)),"unique ordered seed")
    return rows
def graph_hash(rows):return checksum(sorted(rows))
def trace_values(role,frozen,ids,before,remove,insert,d,i,cancel=False):
    t=dict.fromkeys(FIELDS,0)
    if cancel:return [t[k] for k in FIELDS]
    count=(remove is not None)+(insert is not None)
    fusion=False
    if role:
        t["preflight"]=1
        if not frozen or count!=2:t["preflight_code"]=1
        elif not all(x.startswith("<") and x.endswith(">") and x in ids for x in remove+insert) or remove[1]!=insert[1] or remove==insert:
            t["preflight_code"]=4
        else:
            rows={v for v in before if v[1]==remove[1]}
            if not 4096<=len(rows)<=65536:t["preflight_code"]=5
            else:
                mapping={"key-span":1,"missing-or-duplicate":2,"neighbor-rank":3}
                for orient,name in ((False,"so"),(True,"os")):
                    t[name+"_attempt"]=1
                    z=rank.direction_plan(rows,remove,insert,ids,orient)
                    if not z.startswith("block"):
                        need(z in mapping,"exact known direction reject "+z)
                        t[name+"_reason"]=mapping[z]
                        break
                    t[name+"_accept"]=1;t[name+"_block"]=int(z[5:])+1
                if t["so_accept"] and t["os_accept"]:
                    fusion=True
                    for k in ("plan","defer_delete","so_encoded","os_encoded","so_installed","os_installed","fusion_return"):t[k]=1
        if not fusion:t["decline"]=1
    if not fusion:t["legacy"]=count
    t["changed_return"]=int(d+i>0);t["noop_return"]=int(d+i==0)
    return [t[k] for k in FIELDS]
class Model:
    def __init__(self,role,order,lines):
        self.role=role;self.rs=set(order);self.ids={};self.frozen=False;self.lines=lines
        for row0 in order:
            for x in row0:
                if x not in self.ids:self.ids[x]=len(self.ids)+1
    def step(self,label,op,cancel=False):
        old=self.rs.copy();remove,insert=op;d=int(remove is not None and remove in old);i=int(insert is not None and insert not in old-{remove})
        if cancel:d=i=0
        t=trace_values(self.role,self.frozen,self.ids,old,remove,insert,d,i,cancel)
        if not cancel:
            if d:self.rs.remove(remove)
            if insert is not None:
                self.rs.add(insert)
                for x in insert:
                    if x not in self.ids:self.ids[x]=len(self.ids)+1
            if d+i:self.frozen=True
        self.lines.append(" ".join(map(str,["B1P_TRACE",label,d,i,len(old),len(self.rs),graph_hash(old),graph_hash(self.rs),*t])))
    def pin(self,label,rows):
        self.lines.append(f"B1P_PIN {label} {len(rows)} {graph_hash(rows)}")
    def read(self,k):
        for ori,pred in enumerate((q,r)):
            other={}
            for h,x,v in self.rs:
                if x==pred:other.setdefault(h,[]).append(v)
            join=sorted((u[2 if ori else 0],u[0 if ori else 2],v)
                        for u in self.rs if u[1]==p
                        for v in other.get(u[2 if ori else 0],[]))
            self.lines.append(f"B1P_BAG R{k} {ori} {len(join)} {checksum(join)}")
            kinds=range(5) if k<=2 else (0,3,4) if k==3 else (0,)
            for kind in kinds:
                n=len({v[1] for v in join}) if kind==4 else len(join)
                route=int(kind==3);batches=(len(join)+63)//64 if route==0 and kind<4 else 0
                self.lines.append(f"B1P_COUNT R{k} {ori} {kind} {n} {route} {len(join)} {batches}")
@functools.lru_cache(maxsize=3)
def wire(phase,role):
    need(type(role) is int and ((phase=="W" and role in (0,1)) or (phase=="R" and role==1)),"exact W/R roles MCS0")
    lines=[]
    if phase=="W":
        m=Model(role,rank.ordered_seed(),lines);pins=[m.rs.copy()]
        for i,op in enumerate(rank.ops(),1):
            m.step("O"+str(i),op);pins.append(m.rs.copy())
        m.step("O_CANCEL",(None,(slot("s",3),p,iri("cancelled"))),True)
        for j,rows in enumerate(pins):m.pin("O"+str(j),rows)
        for k in range(1,9):
            label="W"+str(k);m=Model(role,seed(8192,1024) if k==2 else seed(4097,512) if k==3 else rank.ordered_seed(),lines)
            m.step(label+"_FREEZE",trigger())
            if k==6:m.step(label+"_LOW",(row(2,2),None))
            start=m.rs.copy()
            if k<=6:
                x,y=row(511,511),row(512,511,True)
                if k==2:x,y=row(4095,4095),row(4094,4095,True)
                if k==3:x,y=row(4096,4096),row(4096,4096,True)
                if k==4:y=row(511,1025,True)
                if k==5:y=row(1025,511,True)
                m.step(label+"_F",(x,y));m.step(label+"_R",(y,x))
            elif k==7:m.step(label+"_F",(row(2,2),None));m.step(label+"_R",(None,row(2,2)))
            else:
                for suffix in ("_F","_R"):m.step(label+suffix,(row(123,123,True),row(0,0)))
            need(m.rs==start,"exact inverse/noop")
        need(sum(v.startswith("B1P_TRACE ") for v in lines)==36 and sum(v.startswith("B1P_PIN ") for v in lines)==11,"fixed W trace/pin inventory")
        lines.append(f"B1P_TERMINAL W {role} 36 11 0")
    else:
        for k,(n,hubs,fanout,i) in enumerate(((4096,512,1,511),(8192,1024,8,511),(4096,257,1,127),(4096,256,1,127),(4096,127,1,63)),1):
            m=Model(role,rank.ordered_seed() if k==1 else seed(n,hubs,fanout),lines);label="R"+str(k)
            m.step(label+"_FREEZE",trigger());m.step(label+"_STAGE",(row(i,i),row(i+1,i,True)));m.read(k)
        need(sum(v.startswith("B1P_TRACE ") for v in lines)==10 and sum(v.startswith("B1P_BAG ") for v in lines)==10 and sum(v.startswith("B1P_COUNT ") for v in lines)==30,"fixed R inventory")
        lines.append("B1P_TERMINAL R 1 10 0 30")
    b=("\n".join(lines)+"\n").encode("ascii");need(0<len(b)<=CAP,"raw cap")
    return b
def receive(raw,phase,role):
    need(type(raw) is bytes and 0<len(raw)<=CAP and raw==wire(phase,role),"exact ordered typed route/graph/bag/scalar wire")
    return {"phase":phase,"role":role,"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),"native":False,"timing":False}
if __name__=="__main__":raise SystemExit(78)
