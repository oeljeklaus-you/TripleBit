"""Lossless 22-case clean FCR untimed receiver; fixture-local IDs encode exact observed lexical values."""
import sys,re
def need(ok,msg):
    if not ok: raise ValueError(msg)
def iri(s): return "<urn:fcr:"+s+">"
def a(i): return iri("a:"+str(i))
def b(i): return iri("b:"+str(i))
def c(i): return iri("c:"+str(i))
def z(i,j): return iri("z:"+str(i)+":"+str(j))
def encode(edges, rows):
    terms={}
    for pred, pairs in zip(("p","q","r","l"),edges):
        for left,right in pairs:
            for term in (left,iri(pred),right):
                if term not in terms:terms[term]=len(terms)+1
    return [tuple(terms[k] for k in row) for row in rows]
def fixture(f,kind):
    edges=[[(a(1),b(1)),(a(2),b(2))],[(a(1),c(1)),(a(2),c(2))],[],[(a(i),z(i,j)) for i in (1,2) for j in range(f)]]
    edges[2]=[(b(1),c(2)),(b(2),c(1))]
    if kind=="positive":edges[2]=[(b(1),c(1)),(b(2),c(2))]
    if kind=="mixed":edges[2].append((b(2),c(2)))
    if kind=="inner":edges[2].append((b(1),c(1)))
    if kind=="alternating":
        edges[1]+=[(a(1),c(3)),(a(2),c(4))]
        edges[2]+=[(b(1),c(4)),(b(2),c(3))]
    for i in range(3):
        while len(edges[i])<2*f+2+i:
            n=len(edges[i]);edges[i].append((iri(f"decoy:s:{i}:{n}"),iri(f"decoy:o:{i}:{n}")))
    need(sum(map(len,edges))==8*f+9,"exact fixture")
    roots={"positive":(1,2),"mixed":(2,),"inner":(1,)}.get(kind,())
    return encode(edges,[(a(i),b(i),c(i),z(i,j)) for i in roots for j in range(f)])
def wrong_final():
    q=iri("z:s")
    edges=[[(a(1),b(2)),(a(1),b(3)),(a(2),b(2))],[(a(1),c(2)),(a(2),c(1)),(a(2),c(2)),(a(3),c(3))],[(b(1),c(2)),(b(1),c(3)),(b(2),c(1)),(b(2),c(3)),(b(3),c(2))],[(a(1),q),(a(2),q),(a(3),q)]]
    return encode(edges,[(a(1),b(3),c(2),q),(a(2),b(2),c(1),q)])
def expected(role):
    need(role in ("OFF","ON"),"exact role")
    records=[f"FCR_CLEAN_UNTIMED_V1 {role} 22"];case=0;counts=[]
    def rec(rows, phases=None, before=(), after=()):
        nonlocal case
        case+=1; records.append(f"CASE {case}");records.extend(before)
        for i,row in enumerate(rows):
            phase=phases[i] if phases else "main"
            records.append("ROW "+phase+" "+" ".join(map(str,row)))
        records.extend(after);records.append(f"END {case} {len(rows)}");counts.append(len(rows))
    for f in (16,64,256):
        for kind in ("missing","positive","alternating","mixed"):rec(fixture(f,kind))
    rec([]);rec([]);rec([])
    rec([],before=("SCRATCH_CHECK built","SCRATCH_CHECK analyzed","ANALYZED 137 4 4","SCRATCH_CHECK selected","SCRATCH_ABSENT 1"))
    rec([]);rec(fixture(16,"positive")[:1]);rec([])
    rec(wrong_final())
    row=fixture(1,"mixed")[0];rec([row,row],["throw","old"],after=("THROW_OLD_FRESH 1 1 0",))
    rec([row,fixture(1,"inner")[0]],["outer","inner"])
    need(len(counts)==22 and sum(counts[:14])==1008 and sum(counts)==1015,"roster sums")
    records.append("DONE 22 1008 1015")
    return ("\n".join(records)+"\n").encode("ascii")
def receive(raw,role):
    need(type(raw) is bytes and 0<len(raw)<=65536,"bounded exact bytes")
    want=expected(role)
    scratch=[]
    clean=[]
    for line in raw.splitlines(keepends=True):
        if line.startswith(b"SCRATCH_CHECK "):
            m=re.fullmatch(rb"SCRATCH_CHECK (built|analyzed|selected) ([1-9][0-9]?) (0|[1-9][0-9]?) ([1-9][0-9]{0,4})\n",line)
            need(m is not None,"exact observed scratch receipt")
            f,d,n=map(int,m.groups()[1:]);need(f+d<=32 and n<=65536,"bounded snapshot scratch checkpoints")
            scratch.append([m[1].decode(),f,d,n])
            clean.append(b"SCRATCH_CHECK "+m[1]+b"\n")
        else:clean.append(line)
    need([s[0] for s in scratch]==["built","analyzed","selected"],"exact scratch checkpoint order")
    need(b"".join(clean)==want,"exact ordered lexical callbacks and public witnesses")
    return {"cases":22,"baseline_callbacks":1008,"total_callbacks":1015,"bytes":len(raw),"analyzed_public_witness":True,"scratch_absent":True,"scratch_checkpoints":scratch}

# Same exact prior encoded lexical roster, fixed target roles and operation sizes.
import math,struct,hashlib
SAMPLES=256;TICKS=1024;QUAL_PACKET=11174;TIMING_PACKET=42246;FLOOR=100_000_000;BODY=175_000_000_000
def rows():
    all_rows=[];phase={'main':0,'throw':1,'old':2,'fresh':3,'outer':4,'inner':5}
    for line in expected('OFF').decode('ascii').splitlines():
        if line.startswith('CASE '):all_rows.append([])
        elif line.startswith('ROW '):
            _,p,*v=line.split(' ');all_rows[-1].append((phase[p],*map(int,v)))
    need(len(all_rows)==22 and sum(map(len,all_rows))==1015,'prior exact ordered lexical roster')
    return all_rows
def roster():
    names=[];graphs=[];inners=[];targets=[]
    for f,inner in ((16,256),(64,128),(256,32)):
        for kind in ('missing','positive','alternating','mixed'):
            names.append(kind+str(f));graphs.append(8*f+9);inners.append(inner);targets.append(kind in ('missing','mixed'))
    names+=['dataset','filter_false','parallel1','analyzed','reordered_projection','limit1','missing_predicate','wrong_final','throw_old_fresh','nested']
    graphs += [137]*7+[15,154,34];inners += [256]*10;targets += [False]*10
    return [dict(id=name,ordinal=i,graph=graphs[i],inner=inners[i],expected=len(seq),target=targets[i],ops=SAMPLES*inners[i],callbacks=SAMPLES*inners[i]*len(seq))
            for i,(name,seq) in enumerate(zip(names,rows()))]
ROSTER=roster()
def percentile(v,p):return sorted(v)[math.ceil(len(v)*p/100)-1]
def packet(raw,mode,qualification):
    size=QUAL_PACKET if qualification else TIMING_PACKET
    need(type(raw) is bytes and len(raw)==size and type(mode) is int and mode in (0,1),'exact fixed raw size/role')
    need(raw[:8]==(b'FCRQUAL1' if qualification else b'FCRTIME1') and struct.unpack_from('<3Q',raw,8)==(mode,22,size),'exact header')
    at=32;clock=[];floor=0
    if not qualification:
        clock=struct.unpack_from('<1024Q',raw,at);at+=8192
        need(all(0<t<=BODY for t in clock),'exact clock sample width')
        floor=max(1000,20*percentile(clock,50))
    result=[];totals=[0,0,0];elapsed=0;seqs=rows()
    for e,want in zip(ROSTER,seqs):
        ix,g,ops,n,count=struct.unpack_from('<5Q',raw,at);at+=40
        expected_ops=1 if qualification else e['ops']
        need((ix,g,ops,n,count)==(e['ordinal'],e['graph'],expected_ops,expected_ops*e['expected'],e['expected']),'complete exact public operation counts')
        values=[struct.unpack_from('<5H',raw,at+10*i) for i in range(count)] if qualification else None
        item={'id':e['id'],'ops':ops,'callbacks':n}
        if not qualification:
            api,wall=struct.unpack_from('<2Q',raw,at);at+=16
            latency=struct.unpack_from('<256I',raw,at);at+=1024
            need(0<api<=wall<=BODY and all(0<t<=api for t in latency) and sum(latency)<=api,'bounded exact individual sample durations')
            elapsed+=wall
            values=[struct.unpack_from('<5H',raw,at+10*i) for i in range(count)]
            item.update(api_ns=api,wall_ns=wall,latency=list(latency),floor_ok=api>=FLOOR and wall>=FLOOR and min(latency)>=floor)
        at+=10*count
        need(values==want,'exact independent ordered lexical phase and term IDs')
        totals=[totals[0]+ops,totals[1]+n,totals[2]+count]
        item['sequence']=values;result.append(item)
    need(at+112==len(raw),'exact footer size')
    footer=struct.unpack_from('<14Q',raw,at)
    need(footer[:5]==(*totals,size,1),'exact totals and scratch absence')
    checkpoints=[footer[5+3*i:8+3*i] for i in range(3)]
    need(all(f>0 and f+d<=32 and 0<n<=65536 for f,d,n in checkpoints),'exact three bounded snapshot checkpoints')
    need(totals[2]==1015 and elapsed<=BODY,'exact aggregate operation count/time')
    return {'mode':mode,'cases':22,'ops':totals[0],'callbacks':totals[1],'codes':totals[2],
            'records':result,'scratch_checkpoints':checkpoints,'elapsed_nonoverlap_ns':elapsed,'clock_floor_ns':floor,
            'raw_sha256':hashlib.sha256(raw).hexdigest()}
def qualify(raw,mode):return packet(raw,mode,True)
def compare_qual(off,on):
    a,b=qualify(off,0),qualify(on,1)
    need([v['sequence'] for v in a['records']]==[v['sequence'] for v in b['records']],'paired exact semantic phase sequence')
    return {'cases':44,'public_operations_each_phase':44,'callbacks_each_phase':2030,'all_three_phases_callbacks':6090,
            'performance_claim':False,'role_sha256':[a['raw_sha256'],b['raw_sha256']]}
def receive_timing(raw,mode):return packet(raw,mode,False)
def compare_abba(raws):
    need(type(raws) is list and len(raws)==4,'exact ABBA packet group')
    p=[receive_timing(b,m) for b,m in zip(raws,(0,1,1,0))]
    pairs=[]
    for a,b in ((p[0],p[1]),(p[3],p[2])):
        rec=[]
        for e,x,y in zip(ROSTER,a['records'],b['records']):
            need(x['sequence']==y['sequence'],'exact paired lexical phase sequence')
            vals=None
            if x['floor_ok'] and y['floor_ok']:
                vals={'api_qps_ratio':x['api_ns']/y['api_ns'],'wall_qps_ratio':x['wall_ns']/y['wall_ns']}
                for q in (50,95,99):vals[f'p{q}_ratio']=percentile(y['latency'],q)/percentile(x['latency'],q)
            rec.append({'id':e['id'],'target':e['target'],'valid':vals is not None,'ratios':vals})
        pairs.append(rec)
    return {'cases':88,'pairs':pairs,'performance_claim':False,'role_sha256':[v['raw_sha256'] for v in p]}
