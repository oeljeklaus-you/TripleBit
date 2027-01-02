"""Independent FCR baseline-only fixed binary receiver. Source draft; no timing."""
import struct

CAP=65536
HEADER=64
SUMMARY=128
EVENT=16
ROW=8
TRAILER=32
NCASE=14
NEVENT=3360
NROW=1008
SIZE=63712
SCHEMA_SHA=bytes.fromhex("cfd777b2c6974fd1a13cf3fc3f55daa74c527c5cb8c6829aa7837d8710d1d83b")
NA=65535
PATS=((0,1),(0,2),(1,2),(0,3))
KIND={"missing":1,"positive":2,"alternating-missing":3,"mixed":4,"dataset-suppressed":5,"filter-false":6}

def need(ok, why):
    if not ok:
        raise ValueError("FCR receipt: "+why)

def iri(s):
    return "<urn:fcr:"+s+">"

def fixture(f,mode):
    graph_mode={"dataset-suppressed":"missing","filter-false":"positive"}.get(mode,mode)
    p=[("a:1","b:1"),("a:2","b:2")]
    q=[("a:1","c:1"),("a:2","c:2")]
    r=([("b:1","c:1"),("b:2","c:2")] if graph_mode=="positive" else
       [("b:1","c:2"),("b:2","c:1"),("b:2","c:2")] if graph_mode=="mixed" else
       [("b:1","c:2"),("b:2","c:1")])
    if graph_mode=="alternating-missing":
        q.extend([("a:1","c:3"),("a:2","c:4")])
        r.extend([("b:1","c:4"),("b:2","c:3")])
    l=[("a:"+str(i),"z:"+str(i)+":"+str(j)) for i in (1,2) for j in range(f)]
    raw=[p,q,r,l]
    for i in range(3):
        while len(raw[i])<2*f+2+i:
            k=len(raw[i])
            raw[i].append((f"decoy:s:{i}:{k}",f"decoy:o:{i}:{k}"))
    terms=[""]; ids={}
    def intern(label):
        lexical=iri(label)
        if lexical not in ids:
            ids[lexical]=len(terms)
            terms.append(lexical)
        return ids[lexical]
    rows=[]; predicates=[]
    for i,edges in enumerate(raw):
        pairs=[]
        for start,end in edges:
            si=intern(start); pi=intern(("p","q","r","l")[i]); oi=intern(end)
            pairs.append((si,oi))
        predicates.append(pi)
        rows.append(sorted(pairs))
    need(sum(map(len,rows))==8*f+9 and len(terms)<=NA,"fixture row/term count")
    return rows,predicates,terms

def model(f,mode):
    rows,pred,terms=fixture(f,mode)
    a={"f":f,"mode":mode,"graph_rows":sum(map(len,rows)),"pred":pred,"terms":terms,
       "events":[],"out":[],"counts":None}
    if mode in ("dataset-suppressed","filter-false"):
        return a
    incidents=[sorted([(i,pat.index(v),len(rows[i])) for i,pat in enumerate(PATS) if v in pat],
                      key=lambda x:x[2]) for v in range(4)]
    shared=sorted((0,1,2),key=lambda v:incidents[v][0][2])
    domains={}
    scan_budget,probe_budget=4096,8192
    def in_domains(i,row,slot):
        return all(v==slot or v not in domains or row[e] in domains[v] for e,v in enumerate(PATS[i]))
    for v in shared:
        (seed,endpoint,est),*rest=incidents[v]
        scan_budget-=est
        need(scan_budget>=0,"model scan budget")
        domain={r[endpoint] for r in rows[seed] if in_domains(seed,r,v)}
        domains[v]=domain
        for j,end,_ in rest:
            probe_budget-=len(domain)
            need(probe_budget>=0,"model probe budget")
            for x in tuple(domain):
                if not any(r[end]==x and in_domains(j,r,v) for r in rows[j]):
                    domain.remove(x)
        need(bool(domain),"model empty domain")
    binding=[0]*4; chosen=set()
    root=None; rr=0; prev=None; last=None; zero=0
    def estimate(i):
        u,v=PATS[i]; x,y=binding[u],binding[v]
        count=len(rows[i])
        if x: count=min(count,sum(row[0]==x for row in rows[i]))
        if y: count=min(count,sum(row[1]==y for row in rows[i]))
        return count
    def rec(depth):
        nonlocal root,rr,prev,last,zero
        if depth==4:
            a["out"].append(tuple(binding)); return
        rank=[]
        for i in range(4):
            if i in chosen: continue
            count=estimate(i)
            if not count:
                zero+=1; return
            u,v=PATS[i]
            rank.append((count,-(1+bool(binding[u])+bool(binding[v])),i))
        best=min(rank)[2]
        if depth==0: root=best
        u,v=PATS[best]
        found=[r for r in rows[best] if (not binding[u] or binding[u]==r[0]) and
                                      (not binding[v] or binding[v]==r[1])]
        if depth==3:
            key=(binding[u],pred[best],binding[v])
            slots=tuple(binding)
            same=lambda x:x is not None and x["pattern"]==best and x["key"]==key
            hit=same(last)
            adjacent=(same(prev) and not prev["present"] and prev["root"]!=rr and
                      (prev["slots"][0]!=slots[0] or prev["slots"][3]!=slots[3]))
            ev={"root":rr,"pattern":best,"depth":depth,"key":key,"slots":slots,
                "present":bool(found),"last":bool(hit),"adjacent":bool(adjacent)}
            need(best==2 and depth==3 and all(key) and all(slots) and len(found)<=1 and
                 not(ev["present"] and (hit or adjacent)),"model event")
            a["events"].append(ev)
            if not ev["present"]: last=ev
            prev=ev
        chosen.add(best)
        for row in found:
            if depth==0: rr+=1
            if not in_domains(best,row,-1): continue
            ou,ov=binding[u],binding[v]
            binding[u],binding[v]=row
            rec(depth+1)
            binding[u],binding[v]=ou,ov
        chosen.remove(best)
    rec(0)
    ev=a["events"]
    present=sum(x["present"] for x in ev)
    a["counts"]={"root":root,"rr":rr,"domain":[len(domains[i]) for i in (0,1,2)],
                 "present":present,"absent":len(ev)-present,
                 "last":sum(not x["present"] and x["last"] for x in ev),
                 "adjacent":sum(not x["present"] and x["adjacent"] for x in ev),
                 "zero":zero}
    return a

def cases():
    out=[model(f,m) for f in (16,64,256) for m in ("missing","positive","alternating-missing","mixed")]
    out += [model(16,"dataset-suppressed"),model(16,"filter-false")]
    need(len(out)==NCASE and sum(len(c["events"]) for c in out)==NEVENT and
         sum(len(c["out"]) for c in out)==NROW,"model closure")
    return out

def summary(c,index,eo,ro):
    s=[0]*64;a=c["counts"]; mode=c["mode"]
    s[0]=index;s[1]=KIND[mode];s[2]=c["f"];s[3]=c["graph_rows"]
    s[4]=2 if mode=="dataset-suppressed" else 1
    s[5]=1 if a else 2 if mode=="dataset-suppressed" else 3
    s[6]=1;s[7]=1 if a else NA;s[8]=1 if a else 2 if mode=="filter-false" else NA
    s[9]=1;s[10]=0;s[11]=s[12]=0 if a else NA
    s[13]=s[14]=4 if a else NA;s[15]=a["root"] if a else NA
    s[16]=2 if a else NA;s[17]=3 if a else NA
    s[18:26]=[v for pat in PATS for v in pat] if a else [NA]*8
    s[26:30]=c["pred"] if a else [NA]*4
    s[30:33]=a["domain"] if a else [NA]*3;s[33]=0 if a else NA
    s[34]=a["rr"] if a else 0
    s[35]=s[36]=s[37]=s[38]=len(c["events"])
    s[39]=a["present"] if a else 0;s[40]=a["absent"] if a else 0
    s[41]=a["present"] if a else 0;s[42]=a["last"] if a else 0;s[43]=a["adjacent"] if a else 0
    s[44]=0;s[45]=a["zero"] if a else 0;s[46]=len(c["out"])
    s[47]=s[48]=s[49]=s[50]=s[51]=0
    s[52]=int(mode!="dataset-suppressed");s[53]=int(mode=="dataset-suppressed")
    s[54]=int(mode=="filter-false");s[55]=1;s[56]=len(c["events"]);s[57]=len(c["out"])
    s[58]=eo;s[59]=ro;s[60]=0xfca1;s[61]=0;s[62]=1;s[63]=0
    return tuple(s)

def event_words(e):
    need(1<=e["root"]<=512 and 0<=e["pattern"]<=3 and 0<=e["depth"]<=3,"event range")
    flags=((e["root"]-1)|(e["pattern"]<<9)|(e["depth"]<<11)|
           (int(e["present"])<<13)|(int(e["last"])<<14)|(int(e["adjacent"])<<15))
    return (flags,*e["key"],*e["slots"])

def header():
    return b"FCRB0001"+struct.pack("<10H",1,NCASE,NEVENT,NROW,SIZE,EVENT,SUMMARY,ROW,1,0)+SCHEMA_SHA+struct.pack("<2H",HEADER,TRAILER)

def trailer():
    return b"FCR_BASELINE_CLOSED_V1".ljust(TRAILER,b"\x00")

def verify_packet(raw,stderr=b""):
    need(type(raw) is bytes and type(stderr) is bytes and not stderr,"raw binary/stderr")
    need(len(raw)==SIZE and len(raw)<=CAP,"exact size")
    need(raw[:HEADER]==header() and raw[-TRAILER:]==trailer(),"header/schema/role/trailer")
    ebase=HEADER+NCASE*SUMMARY
    rbase=ebase+NEVENT*EVENT
    need(rbase+NROW*ROW+TRAILER==SIZE,"layout")
    eo=ro=0
    checked=[]
    for index,c in enumerate(cases()):
        got=struct.unpack_from("<64H",raw,HEADER+index*SUMMARY)
        need(got==summary(c,index,eo,ro),"exact case summary")
        last=prev=None
        present=absent=last_hits=adj_hits=0
        for expected in c["events"]:
            words=struct.unpack_from("<8H",raw,ebase+eo*EVENT)
            need(words==event_words(expected),"actual chronological event")
            flags=words[0]; root=(flags&511)+1; pattern=(flags>>9)&3; depth=(flags>>11)&3
            yes=bool(flags&8192); hit=bool(flags&16384); adj=bool(flags&32768)
            key=words[1:4]; slots=words[4:8]
            need(pattern==2 and depth==3 and key[0]==slots[1] and key[2]==slots[2] and
                 key[1]==c["pred"][2] and all(slots) and all(k<len(c["terms"]) for k in (*key,*slots)) and
                 root<=c["counts"]["rr"],"actual event topology/id/root")
            same=lambda e:e is not None and e["pattern"]==pattern and e["key"]==key
            pred_last=same(last)
            pred_adj=(same(prev) and not prev["yes"] and prev["root"]!=root and
                      (prev["slots"][0]!=slots[0] or prev["slots"][3]!=slots[3]))
            need(hit==pred_last and adj==pred_adj and not(yes and(hit or adj)),"actual repeat replay")
            actual={"root":root,"pattern":pattern,"key":key,"slots":slots,"yes":yes}
            if yes: present+=1
            else:
                absent+=1;last_hits+=int(hit);adj_hits+=int(adj);last=actual
            prev=actual;eo+=1
        if c["counts"]:
            v=c["counts"]
            need((present,absent,last_hits,adj_hits)==(v["present"],v["absent"],v["last"],v["adjacent"]),
                 "actual raw counter reconciliation")
        for expected in c["out"]:
            gotrow=struct.unpack_from("<4H",raw,rbase+ro*ROW)
            need(gotrow==expected and all(0<x<len(c["terms"]) for x in gotrow),"exact lexical output row")
            need(tuple(c["terms"][x] for x in gotrow)==tuple(c["terms"][x] for x in expected),
                 "exact lexical output table")
            ro+=1
        checked.append((index,c["f"],c["mode"],len(c["events"]),len(c["out"]),present,absent,last_hits,adj_hits))
    need(eo==NEVENT and ro==NROW,"raw closure")
    return checked
