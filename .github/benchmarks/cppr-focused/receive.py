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
 ("optional_scope_fallback",9,F,False,"",None),
 ("throw_first_true_replay_row",9,F[:16],True,"cppr-fixture-throw",(5,5,5,"throw_replay")),
 ("reentry_first_true_replay",9,F,True,"",(5,5,5,"normal")),
 ("repeat1",2,expected(["q"])[:1],True,"",(1,2,1,"normal")),
 ("repeat2",3,expected(["q"])[:2],True,"",(1,2,1,"normal")),
 ("repeat3",4,expected(["q"])[:3],True,"",(1,2,1,"normal")),
 ("self_loop_four",5,expected(["a"]),True,"",(1,1,1,"normal")),
 ("alternating_keys",6,[(iri("tag0"),iri("x")),(iri("tag1"),iri("y")),(iri("tag2"),iri("x")),(iri("tag3"),iri("y"))],True,"",(1,2,1,"alternating")),
 ("pre_cancel",9,[],True,"query cancelled",None),
 ("dataset_named",9,F,True,"",None),
 ("dataset_from",5,expected(["q"]),True,"",None),
 ("duplicate_projection",9,[(x[1],x[1]) for x in F],True,"",(5,5,5,"normal")),
 ("unbound_projection_fallback",9,[(x[0],"") for x in F],True,"",None),
 ("extra_payload_fallback",9,F,True,"",None),
 ("missing_seed",9,[],True,"",(0,0,0,"seed_missing")),
 ("equal_seed_variables_fallback",2,[(iri("a"),iri("q"))],True,"",None),
 ("analyzed_fallback",9,F,True,"",None),
 ("disk_fallback",9,F,True,"",None),
 ("dataset_blank_fallback",6,expected(["q"]),True,"",None)]
# Source-linked event protocol. Dynamic actual pointer and dictionary IDs
# are validated by exact per-trace lexical/identity constraints, not guessed.
ROOT,EXIT,SEED,FIRST,SECOND,BEGIN,END,CAPTURE,STORED,CAP_END,READY,REPLAY_BEGIN,REPLAY,REPLAY_END,OVERFLOW,DECLINE,DECLINED,INVALID,ERROR,CALLBACK,BUSY,UNEXPECTED=range(22)
def model(ident,spec,want):
    n,resets,edges,kind=spec
    repeats=int(ident[-1]) if ident in ('repeat1','repeat2','repeat3') else 4
    backward=int(ident=='backward_cycle')
    keys=[] if kind=='seed_missing' else (['a']*repeats if kind!='alternating' else ['a','b','a','b'])
    target=[r[-1][5:-1] for r in want[:n]] if n else []
    if kind=='alternating':target=['x']
    groups=[target]*repeats if kind!='alternating' else [['x'],['y'],['x'],['y']]
    # Old rows are exact public order. Capture/replay use the same target stream.
    cutoff=len(want) if kind in ('throw','throw_replay') else None
    events=[(ROOT,'graph',0,'')];cnt=[0]*15;cnt[0]=1;off_reset=off_edge=0
    state='empty';previous=None;ordinal=0;stopped=False
    def ev(k,a=0,b=0,lex=''):events.append((k,a,b,lex))
    for key,targets in zip(keys,groups):
        cnt[1]+=1;ev(SEED,'id',backward,iri(key))
        same=key==previous
        if kind=='missing':
            cnt[2]+=1;ev(INVALID,'key',0);previous=None
            continue
        if not same or state=='empty':
            state='one';previous=key;cnt[3]+=1;ev(FIRST);path='ordinary'
        elif state=='one':
            state='two';ev(SECOND);path='ordinary'
        elif state=='two':
            cnt[4]+=1;ev(CAPTURE);path='capture'
        elif state=='ready':
            cnt[7]+=1;ev(REPLAY_BEGIN,len(targets));path='replay'
        elif state=='declined':
            cnt[11]+=1;ev(DECLINED);path='ordinary'
        else:raise AssertionError('unexpected source state')
        if path!='replay':ev(BEGIN)
        for j,t in enumerate(targets):
            if path=='capture':
                if j<32:
                    cnt[5]+=1;ev(STORED,'id',0,iri(t))
                elif j==32:
                    cnt[9]+=1;ev(OVERFLOW,'id',0,iri(t))
            elif path=='replay':
                cnt[8]+=1;ev(REPLAY,'id',0,iri(t))
            ordinal+=1;ev(CALLBACK,ordinal)
            if cutoff is not None and ordinal==cutoff:
                need(j==0,'fixed throw on first target of occurrence')
                stopped=True;cnt[12]+=1;ev(ERROR)
                off_reset+=1;off_edge+=1
                if path!='replay':cnt[13]+=1;cnt[14]+=1
                break
        if stopped:break
        off_reset+=resets;off_edge+=edges
        if path=='replay':ev(REPLAY_END)
        else:cnt[13]+=resets;cnt[14]+=edges;ev(END)
        if path=='capture':
            ev(CAP_END,min(len(targets),32))
            if not targets or len(targets)>32:
                state='declined';cnt[10]+=1;ev(DECLINE,int(len(targets)>32))
            else:
                state='ready';cnt[6]+=1;ev(READY,len(targets))
    ev(EXIT,int(stopped))
    need(ordinal==len(want),'exact route model public callback closure')
    return tuple(cnt),(0,)*13+(off_reset,off_edge),events
def number(s,maximum=2**64-1):
    need(re.fullmatch(r"0|[1-9][0-9]{0,19}",s) is not None,"canonical bounded unsigned integer")
    x=int(s);need(x<=maximum,"bounded integer");return x
def blob(n,s):
    size=number(n,64)
    need(len(s)==size*2 and re.fullmatch(r"[0-9a-f]*",s) is not None,"exact length/hex")
    return bytes.fromhex(s).decode("ascii","strict")
def lexical(row):
    parts=row.split(":")
    count=number(parts[0],2);need(1<=count<=2 and len(parts)==1+2*count,"exact row width")
    return tuple(blob(parts[j],parts[j+1]) for j in range(1,len(parts),2))
def event_wire(token):
    x=token.split(',')
    need(len(x)==4,'exact event fields')
    lex=x[3].split(':');need(len(lex)==2,'exact event lexical')
    return (number(x[0],21),number(x[1]),number(x[2]),blob(*lex))
def events(seg,label):
    xs=seg.split(' ');need(xs[0]==label and len(xs)<=769,'exact bounded event section')
    return [event_wire(x) for x in xs[1:]]
def prove_events(observed,expected_events):
    need(len(observed)==len(expected_events),'exact causal event count')
    ids={};rev={};graph=0;key=0
    for (kind,a,b,lex),(k,v,w,text) in zip(observed,expected_events):
        need((kind,b,lex)==(k,w,text),'exact causal stage/direction/lexical payload')
        if v=='graph':
            need(a>0 and graph==0,'exact once root immutable graph token');graph=a
        elif v=='id':
            need(0<a<=256 and (a not in ids or ids[a]==lex) and (lex not in rev or rev[lex]==a),'exact consistent actual dictionary identity')
            ids[a]=lex;rev[lex]=a
            if k==SEED:key=a
        elif v=='key':need(a==key and a>0,'actual invalid predicate same seed key')
        else:need(a==v,'exact causal numeric value')
    return graph
def route(ident,spec,mode,want,entered):
    edge=0 if ident=='pre_cancel' else 1
    dataset=int(ident in ('dataset_named','dataset_from'))
    execute=edge-dataset
    generic=int(bool(edge) and (not mode or spec is None))
    wrapper=int(bool(edge) and bool(mode))
    mask={'dataset_named':8,'dataset_from':16,'analyzed_fallback':2,'disk_fallback':3,'dataset_blank_fallback':4}.get(ident,0)
    nested_generic=int(bool(entered) and not mode)
    nested_wrapper=int(bool(entered) and bool(mode))
    return (execute,dataset,wrapper,generic,entered,0,nested_wrapper,nested_generic,
            mask if wrapper else 0,mask if generic else 0,0,0,int(bool(want)),1)

def verify_packet(raw,stderr,mode):
    need(type(mode) is int and mode in (0,1) and type(stderr) is bytes and stderr==b"","exact role/stderr")
    need(type(raw) is bytes and 0<len(raw)<=CAP and raw.endswith(b"\n") and b"\r" not in raw,"bounded complete receipt")
    lines=raw.decode("ascii","strict").split("\n")
    need(len(lines)==46 and lines[0]=="CPPR_ROOT_V4 "+("ON" if mode else "OFF")+" 42" and lines[-2:]==["DONE 42",""],"exact fixed roster")
    scratch=lines[-3].split(' ');need(len(scratch)==4 and scratch[0]=='SCRATCH' and 1<=number(scratch[1],32) and 1<=number(scratch[2],1024*1024) and scratch[3]=='1','bounded actual closed local fixture scratch')
    out=[]
    for line,(ident,size,want,ordered,error,spec) in zip(lines[1:43],ROSTER):
        seg=line.split(" |");need(len(seg)>=3,'two exact causal event sections')
        observed=events(seg[-2],'E');nested_events=events(seg[-1],'NE');seg=seg[:-2]
        head=seg[0].split(" ");nested_rows=[]
        if "N" in seg:
            need(seg.count("N")==1,"one exact nested lexical delimiter")
            at=seg.index("N");nested_rows=[lexical(x) for x in seg[at+1:]];seg=seg[:at]
        need(len(head)==50 and head[:2]==["CASE",ident],"exact typed case fields")
        need(number(head[2])==size and number(head[3])==len(want)==len(seg)-1,"exact graph/row count")
        err=head[4].split(":");need(len(err)==2 and blob(*err)==error,"exact exception")
        trace=tuple(number(x,65536) for x in head[5:20]);entered=number(head[20],1);nested=tuple(number(x,65536) for x in head[21:36])
        route_values=tuple(number(x,31) for x in head[36:50]);need(route_values==route(ident,spec,mode,want,entered),"exact actual ABI route, context flags and TLS closure "+ident)
        rows=[lexical(x) for x in seg[1:]]
        need((rows==want if ordered else sorted(rows)==sorted(want)),"exact independent lexical sequence/bag")
        if spec is not None:
            a,b,ordered_events=model(ident,spec,want)
            need(trace==(a if mode else b),"exact physical path and route counts "+ident)
            graph=prove_events(observed,ordered_events if mode else [])
        else:
            need(trace[:13]==(0,)*13 and 0<=trace[13]<=256 and 0<=trace[14]<=256 and not observed,"wholly fallback path evidence")
            if ident=='pre_cancel':need(trace==(0,)*15,'pre-cancel before all path work')
            graph=0
        need(entered==int(ident in ('forward_cycle','reentry_first_true_replay')) and nested_rows==(expected(["q"]) if entered else []),"exact reentrant callback and full nested lexical order")
        if entered:
            a,b,e=model('nested',(1,2,1,'normal'),expected(['q']))
            need(nested==(a if mode else b),'isolated nested evaluator counters')
            nested_graph=prove_events(nested_events,e if mode else [])
        else:
            need(nested==(0,)*15 and not nested_events,'closed no nested evidence');nested_graph=0
        out.append({"id":ident,"rows":rows,"error":error,"trace":trace,"nested":nested,"nested_rows":nested_rows,"graph":graph,"nested_graph":nested_graph,"routes":route_values})
    if mode:
        by={x['id']:x for x in out};g=by['forward_cycle']['graph'];inner=by['forward_cycle']['nested_graph']
        need(g==by['old_snapshot_pin']['graph']==by['throw_first_true_replay_row']['graph']==by['reentry_first_true_replay']['graph'] and inner==by['reentry_first_true_replay']['nested_graph'] and len({g,inner,by['new_snapshot']['graph'],by['fresh_query_same_ids']['graph']})==4,'exact actual old/new graph pin and nested fresh identity')
    return {"cases":out,"raw_sha256":hashlib.sha256(raw).hexdigest(),"native_performance":False,"scratch":{"files":int(scratch[1]),"bytes":int(scratch[2]),"removed":True}}
def wireblob(s):return str(len(s))+":"+s.encode("ascii").hex()
def synthetic_events(spec,graph):
    ids={};key=0;out=[]
    for k,a,b,lex in spec:
        if a=='graph':a=graph
        elif a=='id':
            a=ids.setdefault(lex,len(ids)+1)
            if k==SEED:key=a
        elif a=='key':a=key
        out.append(f'{k},{a},{b},{wireblob(lex)}')
    return ''.join(' '+x for x in out)
def synthetic_packet(mode):
    need(type(mode) is int and mode in (0,1),"exact role")
    lines=["CPPR_ROOT_V4 "+("ON" if mode else "OFF")+" 42"]
    for i,(ident,size,want,_,err,spec) in enumerate(ROSTER):
        if spec is not None:
            a,b,e=model(ident,spec,want);trace=a if mode else b
        else:trace=(0,)*15 if ident=='pre_cancel' else (0,)*13+(1,1);e=[]
        entered=int(ident in ('forward_cycle','reentry_first_true_replay'))
        if entered:
            a,b,ne=model('nested',(1,2,1,'normal'),expected(['q']));nested=a if mode else b
        else:nested=(0,)*15;ne=[]
        line=" ".join(["CASE",ident,str(size),str(len(want)),wireblob(err),*map(str,trace),str(entered),*map(str,nested),*map(str,route(ident,spec,mode,want,entered))])
        for row in want:line+=" |"+str(len(row))+":"+":".join(map(wireblob,row))
        if entered:
            line+=" |N"
            for row in expected(["q"]):line+=" |"+str(len(row))+":"+":".join(map(wireblob,row))
        g=100+i
        if ident in ('forward_cycle','old_snapshot_pin','throw_first_true_replay_row','reentry_first_true_replay'):g=100
        line+=" |E"+synthetic_events(e if mode else [],g)+" |NE"+synthetic_events(ne if mode else [],501)
        lines.append(line)
    return ("\n".join(lines+["SCRATCH 12 4096 1","DONE 42"])+"\n").encode("ascii")
