"""Exact CPPR fixed public lexical receipt and path-local counters. No timing."""
import hashlib,re
CAP=65536
def need(ok,msg):
    if not ok:raise ValueError(msg)
def iri(s):return "<urn:"+s+">"
def expected(ts):return [(iri("tag"+str(i)),iri(t)) for i in range(4) for t in ts]
F=expected(["b","e","c","a","d"])
B=expected(["c","b","a"])
ROSTER=[
 ("forward_cycle",9,F,True,"",(5,5,5,"normal")),
 ("backward_cycle",9,B,True,"",(3,3,3,"normal")),
 ("projection_multiplicity",9,[(x[1],) for x in F],True,"",(5,5,5,"normal")),
 ("cap32",36,expected(["n"+str(i) for i in range(1,33)]),True,"",(32,33,32,"normal")),
 ("overflow33",37,expected(["n"+str(i) for i in range(1,34)]),True,"",(33,34,33,"overflow")),
 ("empty_positive",5,[],True,"",(0,1,0,"empty")),
 ("missing_predicate",9,[],True,"",(0,0,0,"missing")),
 ("limit",9,F[:2],True,"",None),
 ("offset",9,F[2:],True,"",None),
 ("distinct",9,[(iri(t),) for t in ["a","b","c","d","e"]],False,"",None),
 ("profile",9,F,True,"",None),
 ("workers2",9,F,True,"",None),
 ("stoppable_unrequested",9,F,True,"",None),
 ("cancel_after_one",9,F[:1],True,"query cancelled",None),
 ("throw_first_replay_row",9,F[:11],True,"cppr-fixture-throw",(5,5,5,"throw")),
 ("new_snapshot",8,expected(["b","e","c","a"]),True,"",(4,4,4,"normal")),
 ("old_snapshot_pin",9,F,True,"",(5,5,5,"normal")),
 ("fresh_query_same_ids",5,expected(["q"]),True,"",(1,2,1,"normal")),
 ("filter_scope_fallback",9,[r for r in F if r[0]==iri("tag1")],False,"",None),
 ("star_scope_fallback",9,expected(["a","b","e","c","d"]),False,"",None),
 ("sequence_scope_fallback",9,expected(["c"]),False,"",None),
 ("both_bound_fallback",9,[],True,"",None),
 ("values_scope_fallback",9,[(iri(t),) for _ in range(2) for t in ["b","e","c","a","d"]],False,"",None),
 ("optional_scope_fallback",9,F,False,"",None)]
# Trace fields: Admit, Attempt, Invalid, Seen, Capture, Stored, Ready, Hit,
# Replay, Overflow, Decline, Declined, Exception, Reset, Edge.
def target(mode,spec):
    n,resets,edges,kind=spec
    if mode==0:
        return (0,)*13+((2*resets+1,2*edges+1) if kind=="throw" else (4*resets,4*edges))
    if kind=="missing":return (1,4,4,0,0,0,0,0,0,0,0,0,0,0,0)
    if kind in ("empty","overflow"):
        return (1,4,0,1,1,min(n,32),0,0,0,int(kind=="overflow"),1,2,0,4*resets,4*edges)
    if kind=="throw":return (1,3,0,1,1,n,1,1,1,0,0,0,1,2*resets,2*edges)
    return (1,4,0,1,1,n,1,2,2*n,0,0,0,0,2*resets,2*edges)
def number(s):
    need(re.fullmatch(r"0|[1-9][0-9]{0,5}",s) is not None,"canonical bounded unsigned integer")
    return int(s)
def blob(n,s):
    size=number(n)
    need(size<=64 and len(s)==size*2 and re.fullmatch(r"[0-9a-f]*",s) is not None,"exact length/hex")
    return bytes.fromhex(s).decode("ascii","strict")
def lexical(row):
    parts=row.split(":")
    count=number(parts[0]);need(1<=count<=2 and len(parts)==1+2*count,"exact row width")
    return tuple(blob(parts[j],parts[j+1]) for j in range(1,len(parts),2))
def verify_packet(raw,stderr,mode):
    need(type(mode) is int and mode in (0,1) and type(stderr) is bytes and stderr==b"","exact role/stderr")
    need(type(raw) is bytes and 0<len(raw)<=CAP and raw.endswith(b"\n") and b"\r" not in raw,"bounded complete receipt")
    lines=raw.decode("ascii","strict").split("\n")
    need(len(lines)==27 and lines[0]=="CPPR_FOCUSED_V1 "+("ON" if mode else "OFF")+" 24" and lines[-2:]==["DONE 24",""],"exact fixed roster")
    out=[]
    for line,(ident,size,want,ordered,error,spec) in zip(lines[1:25],ROSTER):
        seg=line.split(" |");head=seg[0].split(" ")
        nested_rows=[]
        if "N" in seg:
            need(seg.count("N")==1,"one exact nested lexical delimiter")
            at=seg.index("N");nested_rows=[lexical(x) for x in seg[at+1:]];seg=seg[:at]
        need(len(head)==36 and head[:2]==["CASE",ident],"exact typed case fields")
        need(number(head[2])==size and number(head[3])==len(want)==len(seg)-1,"exact graph/row count")
        err=head[4].split(":");need(len(err)==2 and blob(*err)==error,"exact exception")
        trace=tuple(map(number,head[5:20]));entered=number(head[20]);nested=tuple(map(number,head[21:36]))
        rows=[lexical(x) for x in seg[1:]]
        need((rows==want if ordered else sorted(rows)==sorted(want)),"exact independent lexical sequence/bag")
        if spec is not None:need(trace==target(mode,spec),"exact source-derived path evidence "+ident)
        else:need(trace[:13]==(0,)*13 and 0<=trace[13]<=256 and 0<=trace[14]<=256,"wholly fallback path evidence")
        need(entered==int(ident=="forward_cycle") and nested_rows==(expected(["q"]) if entered else []),"exact reentrant callback and full nested lexical order")
        need(nested==(target(mode,(1,2,1,"normal")) if entered else (0,)*15),"isolated nested evaluator witness")
        out.append({"id":ident,"rows":rows,"error":error,"trace":trace,"nested":nested,"nested_rows":nested_rows})
    return {"cases":out,"raw_sha256":hashlib.sha256(raw).hexdigest(),"native_performance":False}
def wireblob(s):return str(len(s))+":"+s.encode("ascii").hex()
def synthetic_packet(mode):
    need(type(mode) is int and mode in (0,1),"exact role")
    lines=["CPPR_FOCUSED_V1 "+("ON" if mode else "OFF")+" 24"]
    for ident,size,want,_,err,spec in ROSTER:
        trace=target(mode,spec) if spec is not None else (0,)*13+(1,1)
        entered=int(ident=="forward_cycle");nested=target(mode,(1,2,1,"normal")) if entered else (0,)*15
        line=" ".join(["CASE",ident,str(size),str(len(want)),wireblob(err),*map(str,trace),str(entered),*map(str,nested)])
        for row in want:line+=" |"+str(len(row))+":"+":".join(map(wireblob,row))
        if entered:
            line+=" |N"
            for row in expected(["q"]):line+=" |"+str(len(row))+":"+":".join(map(wireblob,row))
        lines.append(line)
    return ("\n".join(lines+["DONE 24"])+"\n").encode("ascii")
