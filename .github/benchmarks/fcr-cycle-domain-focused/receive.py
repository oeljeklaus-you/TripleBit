"""Independent matched FCR focused binary receiver; no timing."""
import struct
from fractions import Fraction

CAP=65536
HEADER=64
SUMMARY=128
EVENT=16
ROW=8
TRAILER=32
NCASE=14
NEVENT=3360
NROW=1008
BITMAP=420
CONTROL=64
NCONTROL=8
SIZE=65484
SCHEMA_SHA=bytes.fromhex("c1d0b5089e1e93006918fca7d7b0e1ecfb2c7aaa6301e822134501b63d2953a6")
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
       [("b:1","c:2"),("b:2","c:1"),("b:1","c:1")] if graph_mode=="inner-mixed" else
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
    a["domain_values"]=[sorted(domains[i]) for i in (0,1,2)]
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

def custom_wrong_fixture():
    raw=[[("a:1","b:2"),("a:1","b:3"),("a:2","b:2")],
         [("a:1","c:2"),("a:2","c:1"),("a:2","c:2"),("a:3","c:3")],
         [("b:1","c:2"),("b:1","c:3"),("b:2","c:1"),("b:2","c:3"),("b:3","c:2")],
         [("a:1","z:s"),("a:2","z:s"),("a:3","z:s")]]
    terms=[''];ids={};rows=[];pred=[]
    def intern(x):
        x=iri(x)
        if x not in ids:ids[x]=len(terms);terms.append(x)
        return ids[x]
    for i,edges in enumerate(raw):
        p=[];pi=None
        for x,y in edges:
            a=intern(x);pi=intern(('p','q','r','l')[i]);b=intern(y);p.append((a,b))
        pred.append(pi);rows.append(sorted(p))
    return rows,pred,terms


import re
FIELDS=("force","generic","special","proof","gate","probes","present","absent","unknown","budget","staged","committed","erased","complete","unchanged","kept","a","b","c","a2","b2","c2","bound","per_bound")
NRECORD=37
def lexical(f,mode):
    rows,p,terms=fixture(f,mode)
    graph=sum(map(len,rows))
    if mode not in ("positive","mixed","inner-mixed"):return graph,[]
    out=[tuple(terms.index(iri(s)) for s in (f"a:{i}",f"b:{i}",f"c:{i}",f"z:{i}:{j}")) for i in (1,2) if mode=="positive" or (mode=="mixed" and i==2) or (mode=="inner-mixed" and i==1) for j in range(f)]
    return graph,out
def wide():
    raw=[[],[],[],[]]
    for i in range(1,6):
        raw[0].append((f"a:{i}",f"b:{i}"));raw[1].append((f"a:{i}",f"c:{i}"));raw[2].append((f"b:{i}",f"c:{i}"))
        raw[3].extend((f"a:{i}",f"z:{i}:{j}") for j in range(32))
    for k in range(3):
        while len(raw[k])<162+k:
            n=len(raw[k]);raw[k].append((f"decoy:s:{k}:{n}",f"decoy:o:{k}:{n}"))
    terms=[""];ids={}
    def term(s):
        if s not in ids:ids[s]=len(terms);terms.append(s)
        return ids[s]
    for k,edges in enumerate(raw):
        for a,b in edges:term(a);term(("p","q","r","l")[k]);term(b)
    return sum(map(len,raw)),[tuple(ids[s] for s in (f"a:{i}",f"b:{i}",f"c:{i}",f"z:{i}:{j}")) for i in range(1,6) for j in range(32)],[sorted(ids[f"{p}:{i}"] for i in range(1,6)) for p in ("a","b","c")]
def repeated():
    raw=[[("a:1","b:1"),("a:2","b:2"),("b:1","c:1"),("b:2","c:2")],[("a:1","c:1"),("a:2","c:2")],[],[(f"a:{i}",f"z:{i}:{j}") for i in (1,2) for j in range(16)]]
    for k in range(3):
        while len(raw[k])<34+k:
            n=len(raw[k]);raw[k].append((f"decoy:s:{k}:{n}",f"decoy:o:{k}:{n}"))
    ids={}
    def intern(s):
        if s not in ids:ids[s]=len(ids)+1
        return ids[s]
    for k,edges in enumerate(raw):
        for a,b in edges:intern(a);intern(("p","q","r","l")[k]);intern(b)
    return sum(map(len,raw)),[tuple(ids[s] for s in (f"a:{i}",f"b:{i}",f"c:{i}",f"z:{i}:{j}")) for i in (1,2) for j in range(16)],[sorted(ids[f"{v}:{i}"] for i in (1,2)) for v in ("a","b","c")]
def roster():
    v=[]
    def add(id,graph,rows,route,proof="",terminal=0,owner=0,force=0):v.append(dict(id=id,graph=graph,rows=rows,route=route,kind=proof,terminal=terminal,owner=owner,force=force))
    for f in (16,64,256):
        for kind in ("missing","positive","alternating-missing","mixed"):
            c=model(f,kind);add(("alternating" if kind=="alternating-missing" else kind)+str(f),c["graph_rows"],c["out"],"special",kind)
    g,none=lexical(16,"missing");gp,pos=lexical(16,"positive")
    add("dataset_suppressed",g,[],"generic");add("filter_false",gp,[],"generic")
    for id in ("A","B","C"):add("control_"+id,g,[],"generic")
    add("control_D",gp,pos[:1],"generic");add("control_E",g,[],"special")
    wr,p,terms=custom_wrong_fixture();ww=[tuple(terms.index(iri(x)) for x in r) for r in (("a:1","b:3","c:2","z:s"),("a:2","b:2","c:1","z:s"))]
    add("control_F",sum(map(len,wr)),ww,"special")
    gm,mm=lexical(1,"mixed");gi,ii=lexical(1,"inner-mixed")
    add("control_G_throw",gm,mm,"special",terminal=1,owner=1);add("control_G_old",gm,mm,"special",owner=1);add("control_G_fresh",g,[],"special","missing",owner=1)
    add("control_H_outer",gm,mm,"special",owner=1);add("control_H_inner",gi,ii,"special",owner=1)
    add("proof_unknown",g,[],"special","unknown",force=1);add("proof_budget",g,[],"special","budget",force=2)
    add("wrong_topology",g,[],"generic");rg,rr,rd=repeated();add("repeat_predicate",rg,rr,"special","repeated")
    add("generic_precancel",gp,[],"generic",terminal=2)
    g1,r1=lexical(1,"positive");add("low_fanout",g1,r1,"special")
    gm16,mm16=lexical(16,"mixed");gp16,pp16=lexical(16,"positive")
    add("admitted_throw",gm16,mm16[:1],"special","mixed",terminal=1,owner=1);add("admitted_old",gm16,mm16,"special","mixed",owner=1);add("admitted_new_missing",gm16-1,[],"special","missing",owner=1)
    add("admitted_nested_outer",gm16,mm16,"special","mixed",owner=1);add("admitted_nested_inner",gp16,pp16,"special","positive",owner=1)
    wg,wr,wd=wide();add("domain_gt4",wg,wr,"special","wide")
    need(len(v)==NRECORD,"exact fixed record closure")
    return v
def baseline_trace(kind):
    a=b=2;c=4 if kind=="alternating-missing" else 2
    per=b+c+b*c;bound=a*per
    p,yes,no,dead={"missing":(10,4,6,2),"positive":(10,6,4,0),"mixed":(10,5,5,1),"alternating-missing":(16,6,10,2)}[kind]
    return dict(proof=1,gate=1,probes=p,present=yes,absent=no,unknown=0,budget=0,staged=dead,committed=1,erased=dead,complete=1,unchanged=int(dead==0),kept=int(dead!=a),a=a,b=b,c=c,a2=a-dead,b2=b,c2=c,bound=bound,per_bound=per)
def fixed_trace(case,mode):
    t={k:0 for k in FIELDS};t["force"]=case["force"]
    if mode==0 or case["route"]=="generic":t["generic"]=1;return t
    t["special"]=1;kind=case["kind"]
    if kind in ("missing","positive","mixed","alternating-missing"):t.update(baseline_trace(kind));return t
    if kind in ("unknown","budget"):
        t.update(proof=1,gate=1,probes=6 if kind=="unknown" else 5,present=2,absent=3,unknown=int(kind=="unknown"),budget=int(kind=="budget"),staged=1,committed=0,erased=0,complete=1,unchanged=1,kept=1,a=2,b=2,c=2,a2=2,b2=2,c2=2,bound=16,per_bound=8);return t
    if kind=="wide":t.update(proof=1,complete=1,unchanged=1,kept=1,a=5,b=5,c=5,a2=5,b2=5,c2=5);return t
    if kind=="repeated":t.update(proof=1,complete=1,unchanged=1,kept=1,a=2,b=2,c=2,a2=2,b2=2,c2=2);return t
    return t
def domain_expected(c,t):
    if not t["proof"]:return None
    if not c["kind"]:return None
    if c["kind"]=="wide":d=wide()[2]
    elif c["kind"]=="repeated":d=repeated()[2]
    else:
        kind=c["kind"] if c["kind"] not in ("unknown","budget") else "missing"
        f=int(re.search(r"(16|64|256)$",c["id"]).group()) if re.search(r"(16|64|256)$",c["id"]) else 16
        d=model(f,kind)["domain_values"]
    post=[x[:] for x in d]
    if c["kind"] in ("missing","alternating-missing"):post[0]=[]
    elif c["kind"]=="mixed":post[0]=post[0][1:]
    return d,post
def trace_ok(t,c,mode):
    exact=fixed_trace(c,mode)
    if mode==0 or c["route"]=="generic":
        # Direct Store entry enters execute_query exactly once, including
        # cancellation before execution. The prior Dataset/algebra controls
        # intentionally retain their prior bounded generic dispatch contract.
        count_ok=(1<=t["generic"]<=8 if c["id"] in ("dataset_suppressed","filter_false") else t["generic"]==1)
        need(count_ok and all(t[k]==exact[k] for k in FIELDS if k!="generic"),"exact direct generic / bounded Dataset-algebra; never specialized/proof");return
    if c["kind"]:need(t==exact,"exact admitted certificate/dynamic diagnostic fallback");return
    # Old nonprofitable/invalid shape controls may reach original reduction,
    # but never pass the proof gate. They are not promoted to a positive route.
    need(t["force"]==0 and t["special"]==1 and t["generic"]==0 and t["proof"] in (0,1),"exact specialized source route")
    need(all(t[k]==0 for k in ("gate","probes","present","absent","unknown","budget","staged","committed","erased","bound","per_bound")),"exact no-proof-billing control")
    need(t["complete"]==t["unchanged"]==t["kept"]==t["proof"] and (t["a"],t["b"],t["c"])==(t["a2"],t["b2"],t["c2"]), "declined original immutable domains")
    if not t["proof"]:need(t["a"]==t["b"]==t["c"]==0,"no invented domain snapshot")
def verify_packet(raw,stderr=b"",mode=0):
    need(type(mode) is int and mode in (0,1) and type(raw) is bytes and 0<len(raw)<=CAP and raw.endswith(b"\n") and all(x==10 or 32<=x<=126 for x in raw) and stderr==b"","exact role/wire")
    wire=raw.decode("ascii","strict").split("\n");need(wire.pop()=="","exact final LF")
    lines=iter(wire)
    def nextline():
        try:t=next(lines).split(" ")
        except StopIteration as ex:raise ValueError("truncated") from ex
        need(all(t),"exact field separators");return t
    def integers(tokens):
        need(all(re.fullmatch("0|[1-9][0-9]{0,4}",x) is not None and int(x)<=65535 for x in tokens),"canonical bounded fields")
        return list(map(int,tokens))
    need(nextline()==["FCR_CYCLE_FOCUS_V1",str(mode),"37"],"exact header")
    out=[]
    for case in roster():
        t=nextline();need(len(t)==6+len(FIELDS) and t[:2]==["CASE",case["id"]],"exact record order")
        graph,count,terminal,owner,*values=integers(t[2:])
        need([graph,count,terminal,owner]==[case["graph"],len(case["rows"]),case["terminal"],case["owner"]],"exact lexical/terminal/owner closure")
        trace=dict(zip(FIELDS,values));trace_ok(trace,case,mode)
        if trace["proof"]:
            observed=[[],[]]
            for slot,k in enumerate(("a","b","c")):
                x=nextline();need(len(x)>=4 and x[:2]==["DOMAIN",str(slot)],"exact raw domain slot")
                vals=integers(x[2:]);n=vals[0];need(n==trace[k] and len(vals)>=n+2,"exact before domain cardinality")
                first=vals[1:n+1];m=vals[n+1];last=vals[n+2:]
                need(m==trace[k+"2"] and len(last)==m and first==sorted(set(first)) and last==sorted(set(last)) and all(first) and all(last),"exact sorted domain IDs and after cardinality")
                need(set(last)<=set(first) and (slot==0 or first==last),"only A domain possible erasure")
                observed[0].append(first);observed[1].append(last)
            expected=domain_expected(case,trace)
            if expected is not None:need(tuple(observed)==expected,"exact independent actual domain members")
            else:need(observed[0]==observed[1],"no change on generic/invalid/low cost decline")
            need(len(observed[0][0])-len(observed[1][0])==trace["erased"],"exact raw A erase count")
        for want in case["rows"]:
            row=nextline();need(len(row)==5 and row[0]=="ROW" and tuple(integers(row[1:]))==want,"actual independent exact ordered lexical ID row")
        out.append(dict(id=case["id"],rows=count,terminal=terminal,owner=owner,trace=trace))
    need(nextline()==["DONE","37"] and next(lines,None) is None,"exact terminal closure")
    return dict(records=out,total_rows=sum(x["rows"] for x in out),original_top_level=22,new_top_level=9)
def synthetic_packet(mode):
    lines=[f"FCR_CYCLE_FOCUS_V1 {mode} 37"]
    for c in roster():
        t=fixed_trace(c,mode)
        lines.append("CASE "+" ".join(map(str,[c["id"],c["graph"],len(c["rows"]),c["terminal"],c["owner"]]+[t[k] for k in FIELDS])))
        if t["proof"]:
            d,p=domain_expected(c,t)
            for slot in range(3):lines.append("DOMAIN "+" ".join(map(str,[slot,len(d[slot]),*d[slot],len(p[slot]),*p[slot]])))
        lines.extend("ROW "+" ".join(map(str,row)) for row in c["rows"])
    return ("\n".join(lines+["DONE 37"])+"\n").encode("ascii")
