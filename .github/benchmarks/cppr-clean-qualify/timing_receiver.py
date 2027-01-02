"""Clean CPPR qualification and timing packet receiver. No native execution."""
import bisect,hashlib,math,struct
CAP=65536;N=14;SAMPLES=256;WARMUPS=32;QSIZE=29880;TSIZE=53536
def need(ok,msg):
    if not ok:raise ValueError(msg)
def node(r,k):return f'<urn:cp:root{r}n{k}>'
def tag(r,k):return f'<urn:cp:root{r}tag{k}>'
def expected(e):
    mode=e['mode'];n=e['n'];kind=e['kind'];rows=[]
    if mode=='backward':targets=list(range(n))
    elif mode=='sequence':targets=[2]
    elif mode=='star':targets=list(range(n+1))
    elif kind in ('cycle','dense'):targets=list(range(n))
    else:targets=list(range(1,n+1))
    for r in range(e['roots']):
        for t in range(e['tags']):
            if mode=='filter' and (r or t):continue
            if mode=='distinct' and t:continue
            for k in targets:
                rows.append((node(r,k),) if e['width']==1 else (tag(r,t),node(r,k)))
    rows.sort();need(len(rows)==e['rows'],'independent lexical row count')
    return [bisect.bisect_left(rows,row) for row in rows]
def base(raw,mode,roster,magic,size):
    need(type(raw) is bytes and len(raw)==size<=CAP and type(mode) is int and mode in (0,1),'exact raw role/size')
    need(type(roster) is list and len(roster)==N and raw[:8]==magic and struct.unpack_from('<3Q',raw,8)==(mode,N,size),'exact fixed header')
def codes_from(raw,at,e):
    codes=struct.unpack_from('<'+str(e['rows'])+'I',raw,at)
    need(sorted(codes)==expected(e),'complete independent lexical ordinal bag')
    return codes,at+4*e['rows']
def qualify(raw,mode,roster):
    base(raw,mode,roster,b'CPPRQ001',QSIZE);at=32;records=[]
    for ix,e in enumerate(roster):
        need(struct.unpack_from('<4Q',raw,at)==(ix,e['graph'],e['rows'],e['width']),'exact qualifying graph/row count');at+=32
        codes,at=codes_from(raw,at,e);records.append(codes)
    need(at+24==QSIZE and struct.unpack_from('<3Q',raw,at)==(7344,14688,QSIZE),'exact untimed closure')
    return {'mode':mode,'codes':records,'sha256':hashlib.sha256(raw).hexdigest(),'untimed':True}
def qualify_pair(raws,roster):
    need(type(raws) is list and len(raws)==2,'exact qualification roles')
    a,b=[qualify(x,m,roster) for x,m in zip(raws,(0,1))]
    need(a['codes']==b['codes'],'exact complete ordered lexical code stream')
    return {'cases_per_role':N,'pre_rows_per_role':7344,'pre_post_rows_per_role':14688,'sha256':[a['sha256'],b['sha256']],'untimed':True}
def parse(raw,mode,roster):
    base(raw,mode,roster,b'CPPRT001',TSIZE);at=32;clock=struct.unpack_from('<1024Q',raw,at);at+=8192
    p50=sorted(clock)[511];need(p50>0,'positive clock median')
    records=[];calls_total=rows_total=codes_total=0;elapsed=sum(clock)
    for ix,e in enumerate(roster):
        ix2,g,n,w,inner,calls,rows,api,wall,setup,pre,warm,post,nwarm=struct.unpack_from('<14Q',raw,at);at+=112
        need((ix2,g,n,w,inner,calls,rows,nwarm)==(ix,e['graph'],e['rows'],e['width'],e['inner'],e['calls'],e['callbacks'],WARMUPS),'exact class denominator')
        d=struct.unpack_from('<256I',raw,at);at+=1024
        codes,at=codes_from(raw,at,e)
        unsampled=calls-SAMPLES
        need(all(x>0 for x in d) and sum(d)+unsampled<=api<=sum(d)+unsampled*(2**32-1) and api<=wall,'positive actual timing sums')
        floor=api>=100_000_000 and wall>=100_000_000 and min(d)>=max(1000,20*p50)
        elapsed+=setup+pre+warm+wall+post;calls_total+=calls;rows_total+=rows;codes_total+=n
        records.append({'id':e['id'],'target':e['target'],'api_ns':api,'wall_ns':wall,'calls':calls,'callbacks':rows,'samples':d,'codes':codes,'floor':floor})
    need(at+32==TSIZE and struct.unpack_from('<4Q',raw,at)==(calls_total,rows_total,codes_total,TSIZE)==(65536,28213248,7344,TSIZE) and elapsed<=175_000_000_000,'exact timing aggregate and original body')
    return {'mode':mode,'cases':records,'elapsed_nonoverlap_ns':elapsed,'sha256':hashlib.sha256(raw).hexdigest()}
def pair(raws,roster):
    need(type(raws) is list and len(raws)==4,'exact ABBA')
    r=[parse(x,m,roster) for x,m in zip(raws,(0,1,1,0))];out=[]
    for ix,e in enumerate(roster):
        v=[x['cases'][ix] for x in r];need(all(x['codes']==v[0]['codes'] for x in v),'complete ordered lexical pair')
        adequate=all(x['floor'] for x in v);pairs=[]
        for i,j in ((0,1),(3,2)):
            a,b=v[i],v[j]
            def metrics(x):
                d=sorted(x['samples']);return {'api_ns':x['api_ns'],'wall_ns':x['wall_ns'],'p50_ns':d[127],'p95_ns':d[243],'p99_ns':d[253],'calls':x['calls'],'callbacks':x['callbacks']}
            off,on=metrics(a),metrics(b);entry={'off':off,'on':on}
            if adequate:
                entry['pass']=all(100*off[k]>=(110 if e['target'] else 95)*on[k] for k in ('api_ns','wall_ns')) and all(100*on[k]<=105*off[k] for k in ('p50_ns','p99_ns')) and 100*on['p95_ns']<=(95 if e['target'] else 105)*off['p95_ns']
                entry['ratios']={'api_qps':[off['api_ns'],on['api_ns']],'wall_qps':[off['wall_ns'],on['wall_ns']],'p95':[on['p95_ns'],off['p95_ns']]}
            else:entry['pass']=False;entry['status']='UNDERFLOOR_HOLD'
            pairs.append(entry)
        out.append({'id':e['id'],'target':e['target'],'adequate':adequate,'pairs':pairs,'pass':all(x['pass'] for x in pairs)})
    return {'cases':out,'numeric_pair_gates_pass':all(x['pass'] for x in out),'physical_rss_external_required':True,'performance_claim':False}
def model(mode,roster,timing=False,thin=False):
    raw=bytearray((b'CPPRT001' if timing else b'CPPRQ001')+struct.pack('<3Q',mode,N,TSIZE if timing else QSIZE))
    if timing:raw+=struct.pack('<1024Q',*[25]*1024)
    for i,e in enumerate(roster):
        if timing:
            d=max(3000,250_000_000//e['calls']+1000)
            if mode and e['target']:d=d*80//100
            if thin and i==0:d=1
            api=d*e['calls'];raw+=struct.pack('<14Q',i,e['graph'],e['rows'],e['width'],e['inner'],e['calls'],e['callbacks'],api,api+1,1,1,1,1,WARMUPS)
            raw+=struct.pack('<256I',*[d]*256)
        else:raw+=struct.pack('<4Q',i,e['graph'],e['rows'],e['width'])
        codes=expected(e);raw+=struct.pack('<'+str(len(codes))+'I',*codes)
    raw+=struct.pack('<4Q',65536,28213248,7344,TSIZE) if timing else struct.pack('<3Q',7344,14688,QSIZE)
    return bytes(raw)
def selftest(roster):
    a,b=[model(m,roster) for m in (0,1)];qualify_pair([a,b],roster)
    x,y=[model(m,roster,True) for m in (0,1)]
    need(pair([x,y,y,x],roster)['numeric_pair_gates_pass'],'exact pure timing positive')
    thin=[model(m,roster,True,True) for m in (0,1)];hold=pair([thin[0],thin[1],thin[1],thin[0]],roster)
    need(not hold['numeric_pair_gates_pass'] and all('ratios' not in p for p in hold['cases'][0]['pairs']),'underfloor suppresses ratios')
    rejected=0
    def reject(fn):
        nonlocal rejected
        try:fn()
        except ValueError:rejected+=1
        else:raise AssertionError('bad packet accepted')
    for raw,parsefn,offsets in ((a,qualify,[0,8,16,24,32,40,48,56,64,QSIZE-1]),(x,parse,[0,8,16,24,32+8192,32+8192+8,32+8192+16,32+8192+24,32+8192+32,32+8192+40,32+8192+48,32+8192+112+1024,TSIZE-1])):
        for p in offsets:
            z=bytearray(raw);z[p]^=128;reject(lambda:parsefn(bytes(z),0,roster))
        reject(lambda:parsefn(raw[:-1],0,roster))
    z=bytearray(b);z[64:68],z[68:72]=z[68:72],z[64:68];qualify(bytes(z),1,roster);reject(lambda:qualify_pair([a,bytes(z)],roster))
    reject(lambda:pair([x,y,x,y],roster))
    return {'qualify_bytes':QSIZE,'timing_bytes':TSIZE,'rejected':rejected,'pure_only':True}
