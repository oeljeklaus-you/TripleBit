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

def summary(c,index,eo,ro,role_mode):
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
    skip=sum(expected_skips(c,role_mode))
    s[35]=s[36]=len(c["events"]);s[37]=s[38]=len(c["events"])-skip
    s[39]=a["present"] if a else 0;s[40]=a["absent"] if a else 0
    s[41]=a["present"] if a else 0;s[42]=a["last"] if a else 0;s[43]=a["adjacent"] if a else 0
    s[44]=0;s[45]=a["zero"] if a else 0;s[46]=len(c["out"])
    s[47]=skip;s[48]=s[50]=s[51]=0;s[49]=(a['absent'] if a else 0)-skip
    s[52]=int(mode!="dataset-suppressed");s[53]=int(mode=="dataset-suppressed")
    s[54]=int(mode=="filter-false");s[55]=role_mode*s[39];s[56]=len(c["events"]);s[57]=len(c["out"])
    s[58]=eo;s[59]=ro;s[60]=0xfca1;s[61]=0;s[62]=1;s[63]=role_mode if a else 0
    return tuple(s)

def event_words(e):
    need(1<=e["root"]<=512 and 0<=e["pattern"]<=3 and 0<=e["depth"]<=3,"event range")
    flags=((e["root"]-1)|(e["pattern"]<<9)|(e["depth"]<<11)|
           (int(e["present"])<<13)|(int(e["last"])<<14)|(int(e["adjacent"])<<15))
    return (flags,*e["key"],*e["slots"])


def expected_skips(c,mode):
    negative=None;out=[]
    for e in c['events']:
        key=e['key']
        hit=bool(mode and negative==key and not e['present'])
        out.append(hit)
        if e['present']:negative=None
        else:negative=key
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

def analyzed_root(rows):
    def stats(edges,endpoint):
        hist={}
        for r in edges:hist[r[endpoint]]=hist.get(r[endpoint],0)+1
        mode=min(hist,key=lambda k:(-hist[k],k))
        return (len(hist),mode,hist[mode],hist)
    best=None
    for i in range(4):
        for j in range(i+1,4):
            share=set(PATS[i])&set(PATS[j])
            if len(share)!=1:continue
            v=next(iter(share))
            nl,a,ap,ah=stats(rows[i],PATS[i].index(v));nr,b,bp,bh=stats(rows[j],PATS[j].index(v))
            l=len(rows[i])-ap;r=len(rows[j])-bp;nl-=1;nr-=1
            if a==b:joined=Fraction(ap*bp)
            else:
                ab=min(l,ah.get(b,0));ba=min(r,bh.get(a,0));joined=Fraction(ba*ap+ab*bp)
                l-=ab;r-=ba;nl-=int(ab>0);nr-=int(ba>0)
            if nl and nr:joined+=Fraction(l*r,max(nl,nr))
            cost=min(len(rows[i]),len(rows[j]))+joined
            if best is None or cost<best[0]:best=(cost,j if len(rows[j])<len(rows[i]) else i)
    need(best is not None,'analyzed pair available')
    return best[1]

def simulate_control(fixture_data,execute_mode=0,forced_root=None,limit=None):
    rows,pred,terms=fixture_data
    incidents=[sorted([(i,pat.index(v),len(rows[i])) for i,pat in enumerate(PATS) if v in pat],
                      key=lambda x:x[2]) for v in range(4)]
    shared=sorted((0,1,2),key=lambda v:incidents[v][0][2]);domains={}
    scan_budget,probe_budget=4096,8192
    def in_domains(i,row,slot):
        return all(v==slot or v not in domains or row[e] in domains[v] for e,v in enumerate(PATS[i]))
    for v in shared:
        (seed,endpoint,est),*rest=incidents[v]
        scan_budget-=est;need(scan_budget>=0,'control scan budget')
        domain={r[endpoint] for r in rows[seed] if in_domains(seed,r,v)};domains[v]=domain
        for j,end,_ in rest:
            probe_budget-=len(domain);need(probe_budget>=0,'control probe budget')
            for x in tuple(domain):
                if not any(r[end]==x and in_domains(j,r,v) for r in rows[j]):domain.remove(x)
        need(bool(domain),'control must retain domains')
    binding=[0]*4;chosen=set();out=[];events=[];root=None;wrong=sentinel=reaudit=clears=0
    negative=invalidated=None;eligible=reset=first=skip=0
    def estimate(i):
        u,v=PATS[i];x,y=binding[u],binding[v];count=len(rows[i])
        if x:count=min(count,sum(r[0]==x for r in rows[i]))
        if y:count=min(count,sum(r[1]==y for r in rows[i]))
        return count
    def rec(depth):
        nonlocal root,wrong,sentinel,reaudit,clears,negative,invalidated,eligible,reset,first,skip
        if depth==4:
            out.append(tuple(binding));return limit is not None and len(out)==limit
        rank=[]
        if depth==0 and forced_root is not None:best=forced_root
        else:
            for i in range(4):
                if i in chosen:continue
                count=estimate(i)
                if not count:
                    if depth==3:sentinel+=1;invalidated=negative;negative=None
                    return False
                u,v=PATS[i];rank.append((count,-(1+bool(binding[u])+bool(binding[v])),i))
            best=min(rank)[2]
        if depth==0:root=best
        u,v=PATS[best];found=[r for r in rows[best] if (not binding[u] or binding[u]==r[0]) and (not binding[v] or binding[v]==r[1])]
        if depth==3:
            key=(binding[u],pred[best],binding[v]);ok=best==2 and all(key) and all(binding)
            if not ok:
                wrong+=1
                if negative is not None:invalidated=negative
                negative=None;events.append(('wrong',best,key,tuple(binding),bool(found)))
            else:
                eligible+=1;events.append(('eligible',best,key,tuple(binding),bool(found)))
                if invalidated is not None and invalidated!=key:invalidated=None
                if execute_mode and negative==key:
                    need(not found and invalidated is None,'safe modeled repeat')
                    skip+=1;return False
                reset+=1;first+=1
                if found:
                    clears+=int(bool(execute_mode));negative=None;invalidated=None
                else:
                    reaudit+=int(invalidated==key);invalidated=None;negative=key
        chosen.add(best)
        for row in found:
            if not in_domains(best,row,-1):continue
            ou,ov=binding[u],binding[v];binding[u],binding[v]=row
            done=rec(depth+1);binding[u],binding[v]=ou,ov
            if done:chosen.remove(best);return True
        chosen.remove(best);return False
    rec(0)
    return {'root':root,'pair':forced_root if forced_root is not None else NA,'eligible':eligible,'reset':reset,
            'first':first,'skip':skip,'wrong':wrong,'sentinel':sentinel,'reaudit':reaudit,'clears':clears,
            'out':out,'events':events,'terms':terms,'wrong_disarm':wrong if execute_mode else 0}

def control_expected(mode):
    missing=fixture(16,'missing');positive=fixture(16,'positive')
    plain_missing=simulate_control(missing)
    forced=analyzed_root(missing[0]);analyzed=simulate_control(missing,forced_root=forced)
    need(forced==3,'source-derived analyzed pair root3')
    limited=simulate_control(positive,limit=1)
    empty={'root':NA,'pair':NA,'eligible':0,'reset':0,'first':0,'skip':0,'wrong':0,'sentinel':0,
           'reaudit':0,'clears':0,'out':[],'events':[],'terms':missing[2],'wrong_disarm':0}
    wrong=simulate_control(custom_wrong_fixture(),execute_mode=mode)
    need(len(wrong['events'])==4 and [e[0] for e in wrong['events']]==['eligible','wrong','eligible','eligible']
         and wrong['events'][0][2]==wrong['events'][2][2] and not wrong['events'][0][4] and not wrong['events'][2][4]
         and wrong['reaudit']==1 and wrong['skip']==0 and len(wrong['out'])==2,'natural wrong-final negative re-audit')
    throw_fixture=fixture(1,'mixed');throws=simulate_control(throw_fixture,execute_mode=mode,limit=1);old_recheck=simulate_control(throw_fixture,execute_mode=mode);recheck=simulate_control(missing,execute_mode=mode)
    outer=simulate_control(fixture(1,'mixed'),execute_mode=mode)
    inner=simulate_control(fixture(1,'inner-mixed'),execute_mode=mode)
    roster=[([plain_missing],0,0,0,0,0,0,1),([analyzed],0,1,0,1,0,0,1),
            ([plain_missing],0,1,0,0,0,0,1),([limited],0,1,0,0,0,0,1),([empty],0,1,0,0,0,0,0),
            ([wrong],0,1,1,0,0,0,1),([throws,old_recheck,recheck],1,3,3,0,1,2,1),([outer,inner],0,2,2,0,1,1,1)]
    result=[]
    for i,(cases_,terminal,direct,admitted,stats,nested,second,route) in enumerate(roster,1):
        a=[0]*32;a[0]=i;a[1]=terminal;a[2]=len(cases_);a[3]=direct;a[4]=admitted;a[5]=route
        for slot,k in [(6,'eligible'),(7,'reset'),(8,'first'),(9,'skip'),(10,'wrong'),(11,'sentinel'),(27,'wrong_disarm'),(28,'reaudit'),(29,'clears')]:
            a[slot]=sum(c[k] for c in cases_)
        allrows=[r for c in cases_ for r in c['out']]
        need(len(allrows)<=2,'control exact two-row bound')
        a[12]=len(allrows);a[13]=terminal;a[14]=1;a[15]=mode*admitted
        for rowidx,row in enumerate(allrows):a[16+rowidx*4:20+rowidx*4]=row
        a[24]=cases_[0]['root'];a[25]=cases_[0]['pair'];a[26]=stats;a[30]=nested;a[31]=second
        need(all(type(v) is int and 0<=v<=NA for v in a),'control typed bounded field')
        result.append(tuple(a))
    return result

def header(mode):
    return b'FCRF0002'+struct.pack('<10H',2,NCASE,NEVENT,NROW,SIZE,EVENT,SUMMARY,ROW,1,mode)+SCHEMA_SHA+struct.pack('<2H',HEADER,TRAILER)
def trailer():return b'FCR_FOCUSED_CLOSED_V2'.ljust(TRAILER,b'\x00')
def verify_packet(raw,stderr=b'',mode=0):
    need(type(mode) is int and mode in (0,1) and type(raw) is bytes and type(stderr) is bytes and not stderr,'exact role/raw/stderr')
    need(len(raw)==SIZE and len(raw)<=CAP,'exact size')
    need(raw[:HEADER]==header(mode) and raw[-TRAILER:]==trailer(),'header/schema/role/trailer')
    ebase=HEADER+NCASE*SUMMARY;rbase=ebase+NEVENT*EVENT;bbase=rbase+NROW*ROW;cbase=bbase+3*BITMAP
    need(cbase+NCONTROL*CONTROL+TRAILER==SIZE and NEVENT%8==0,'layout')
    def bit(bitmap,i):return bool(raw[bbase+bitmap*BITMAP+i//8]&(1<<(i%8)))
    eo=ro=0;checked=[]
    for index,c in enumerate(cases()):
        got=struct.unpack_from('<64H',raw,HEADER+index*SUMMARY)
        need(got==summary(c,index,eo,ro,mode),'exact actual case summary')
        last=prev=None;negative=None;present=absent=last_hits=adj_hits=skipped=phys=0
        for expected in c['events']:
            words=struct.unpack_from('<8H',raw,ebase+eo*EVENT)
            need(words==event_words(expected),'actual chronological event')
            flags=words[0];root=(flags&511)+1;pattern=(flags>>9)&3;depth=(flags>>11)&3
            yes=bool(flags&8192);hit=bool(flags&16384);adj=bool(flags&32768);key=words[1:4];slots=words[4:8]
            need(pattern==2 and depth==3 and key[0]==slots[1] and key[2]==slots[2] and
                 key[1]==c['pred'][2] and all(slots) and all(0<k<len(c['terms']) for k in (*key,*slots)) and root<=c['counts']['rr'],'actual event topology/id/root')
            same=lambda e:e is not None and e['pattern']==pattern and e['key']==key
            pred_last=same(last)
            pred_adj=(same(prev) and not prev['yes'] and prev['root']!=root and (prev['slots'][0]!=slots[0] or prev['slots'][3]!=slots[3]))
            need(hit==pred_last and adj==pred_adj and not(yes and(hit or adj)),'actual logical repeat chronology')
            want=bool(mode and negative==key and not yes)
            actual_skip,actual_reset,actual_first=(bit(b,eo) for b in range(3))
            need(actual_skip==want and actual_reset==actual_first==(not want),'exact independent physical bitmap')
            if actual_skip:skipped+=1
            else:phys+=1
            if yes:negative=None
            else:negative=key
            actual={'root':root,'pattern':pattern,'key':key,'slots':slots,'yes':yes}
            if yes:present+=1
            else:absent+=1;last_hits+=int(hit);adj_hits+=int(adj);last=actual
            prev=actual;eo+=1
        if c['counts']:
            v=c['counts']
            need((present,absent,last_hits,adj_hits)==(v['present'],v['absent'],v['last'],v['adjacent']) and skipped==got[47] and phys==got[37],'actual raw counter reconciliation')
        for expected in c['out']:
            gotrow=struct.unpack_from('<4H',raw,rbase+ro*ROW)
            need(gotrow==expected and all(0<x<len(c['terms']) for x in gotrow),'exact lexical output row');ro+=1
        checked.append((index,c['f'],c['mode'],len(c['events']),len(c['out']),present,absent,skipped,phys))
    controls=control_expected(mode)
    for i,want in enumerate(controls):
        need(struct.unpack_from('<32H',raw,cbase+i*CONTROL)==want,'exact additional control '+str(i+1))
    need(eo==NEVENT and ro==NROW,'raw closure')
    need(sum(r[7] for r in checked)==(999 if mode else 0) and sum(r[8] for r in checked)==(2361 if mode else 3360),'exact aggregate physical attempts')
    return {'baseline':[list(x) for x in checked],'controls':[list(x) for x in controls],'logical':NEVENT,'callbacks':NROW,'skip':999 if mode else 0,'physical':2361 if mode else 3360}

def synthetic_packet(mode):
    # Pure receiver self-test only; never a native or provider receipt.
    summaries=[];events=[];rows=[];bitmaps=[bytearray(BITMAP) for _ in range(3)]
    for index,c in enumerate(cases()):
        summaries.append(summary(c,index,len(events),len(rows),mode))
        for e,hit in zip(c['events'],expected_skips(c,mode)):
            i=len(events);events.append(event_words(e))
            for b,set_bit in enumerate((hit,not hit,not hit)):
                if set_bit:bitmaps[b][i//8]|=1<<(i%8)
        rows.extend(c['out'])
    raw=header(mode)+b''.join(struct.pack('<64H',*x) for x in summaries)+b''.join(struct.pack('<8H',*x) for x in events)+b''.join(struct.pack('<4H',*x) for x in rows)+b''.join(bitmaps)+b''.join(struct.pack('<32H',*x) for x in control_expected(mode))+trailer()
    need(len(raw)==SIZE,'pure synthetic packet size');return raw
