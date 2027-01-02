"""TLBC fixed 14-class clean timing receiver. No actual timing authority."""
import math,struct,hashlib
ROSTER=[{"id":"thin4","ordinal":0,"roots":128,"fan":1,"steps":4,"mask":1,"longChars":0,"mode":"normal","inner":64,"target":True,"graph":512,"expected":128,"calls":16384,"callbacks":2097152},{"id":"dense4","ordinal":1,"roots":8,"fan":4,"steps":4,"mask":1,"longChars":0,"mode":"normal","inner":2,"target":True,"graph":128,"expected":2048,"calls":512,"callbacks":1048576},{"id":"long6","ordinal":2,"roots":16,"fan":2,"steps":6,"mask":1,"longChars":96,"mode":"normal","inner":4,"target":True,"graph":192,"expected":1024,"calls":1024,"callbacks":1048576},{"id":"long8","ordinal":3,"roots":4,"fan":2,"steps":8,"mask":1,"longChars":96,"mode":"normal","inner":4,"target":True,"graph":64,"expected":1024,"calls":1024,"callbacks":1048576},{"id":"sparse8","ordinal":4,"roots":128,"fan":1,"steps":8,"mask":1,"longChars":0,"mode":"normal","inner":64,"target":True,"graph":1024,"expected":128,"calls":16384,"callbacks":2097152},{"id":"dense_partial4","ordinal":5,"roots":8,"fan":3,"steps":4,"mask":3,"longChars":0,"mode":"normal","inner":8,"target":True,"graph":96,"expected":648,"calls":2048,"callbacks":1327104},{"id":"full4","ordinal":6,"roots":8,"fan":4,"steps":4,"mask":31,"longChars":0,"mode":"normal","inner":2,"target":False,"graph":128,"expected":2048,"calls":512,"callbacks":1048576},{"id":"full8","ordinal":7,"roots":4,"fan":2,"steps":8,"mask":511,"longChars":96,"mode":"normal","inner":4,"target":False,"graph":64,"expected":1024,"calls":1024,"callbacks":1048576},{"id":"one_dead4","ordinal":8,"roots":8,"fan":3,"steps":4,"mask":15,"longChars":0,"mode":"normal","inner":8,"target":False,"graph":96,"expected":648,"calls":2048,"callbacks":1327104},{"id":"no_filter4","ordinal":9,"roots":128,"fan":1,"steps":4,"mask":1,"longChars":0,"mode":"no_filter","inner":64,"target":False,"graph":512,"expected":128,"calls":16384,"callbacks":2097152},{"id":"distinct4","ordinal":10,"roots":8,"fan":4,"steps":4,"mask":1,"longChars":0,"mode":"distinct","inner":2,"target":False,"graph":128,"expected":8,"calls":512,"callbacks":4096},{"id":"unsupported4","ordinal":11,"roots":8,"fan":3,"steps":4,"mask":1,"longChars":0,"mode":"unsupported","inner":8,"target":False,"graph":96,"expected":648,"calls":2048,"callbacks":1327104},{"id":"analyzed","ordinal":12,"roots":3,"fan":2,"steps":3,"mask":1,"longChars":0,"mode":"analyzed","inner":256,"target":False,"graph":111,"expected":4,"calls":65536,"callbacks":262144},{"id":"disk","ordinal":13,"roots":3,"fan":2,"steps":3,"mask":1,"longChars":0,"mode":"disk","inner":16,"target":False,"graph":111,"expected":4,"calls":4096,"callbacks":16384}]
SAMPLES=256;PACKET=62208;BODY_NS=175_000_000_000;FLOOR=100_000_000
def need(ok,msg):
    if not ok:raise ValueError(msg)
def nearest(v,p):
    return sorted(v)[math.ceil(len(v)*p/100)-1]
def expected(e):
    if e['mode'] in ('analyzed','disk'):return [0]*4
    fan=e['fan'];steps=e['steps'];span=fan**steps
    if e['mode']=='distinct':return [r*span for r in range(e['roots'])]
    out=[]
    for r in range(e['roots']):
        for full in range(span):
            v=full;code=r*span
            for slot in range(steps):
                v,j=divmod(v,fan)
                if e['mask']&(2<<slot):code+=j*fan**slot
            out.append(code)
    return sorted(out)
def receive(raw,mode):
    need(type(raw) is bytes and len(raw)==PACKET and type(mode) is int and mode in (0,1),'exact role/size')
    need(raw[:8]==b'TLBCTIM1' and struct.unpack_from('<3Q',raw,8)==(mode,14,PACKET),'exact header')
    off=32;clock=struct.unpack_from('<1024Q',raw,off);off+=8192
    clock_p50=nearest(clock,50);sample_floor=max(1000,20*clock_p50);elapsed=sum(clock)
    records=[];calls=callbacks=codes=0
    for i,e in enumerate(ROSTER):
        ix,graph,inner,cnt,got,pre,post,api,wall,setup_ns,pre_ns,post_ns,witness,aux=struct.unpack_from('<14Q',raw,off);off+=112
        points=struct.unpack_from('<256I',raw,off);off+=1024
        actual=struct.unpack_from('<'+str(e['expected'])+'I',raw,off);off+=4*e['expected']
        need((ix,graph,inner,cnt,got,pre,post)==(i,e['graph'],e['inner'],e['calls'],e['callbacks'],e['expected'],e['expected']),'exact graph/callback counts')
        need(sorted(actual)==expected(e) and cnt==inner*SAMPLES and got==cnt*pre,'exact independent lexical ordinal bag')
        if e['mode']=='analyzed':need(witness==aux==1,'actual analyzed pre-binding witness')
        elif e['mode']=='disk':need(witness==2 and 0<aux<=1_000_000_000,'actual disk access witness')
        else:need(witness==aux==0,'exact no unexpected witness')
        need(sum(points)<=api<=wall and (inner!=1 or sum(points)==api),'actual timing consistency')
        elapsed+=setup_ns+pre_ns+post_ns+wall;calls+=cnt;callbacks+=got;codes+=pre
        floor=clock_p50>0 and api>=FLOOR and wall>=FLOOR and min(points)>=sample_floor
        records.append({'id':e['id'],'target':e['target'],'api_ns':api,'wall_ns':wall,'samples':points,'p50':nearest(points,50),'p95':nearest(points,95),'p99':nearest(points,99),'floor_ok':floor,'sample_floor_ns':sample_floor,'sample_min_ns':min(points),'codes':actual,'disk_access':aux if witness==2 else None,'analyzed':witness==1})
    foot=struct.unpack_from('<4Q',raw,off);off+=32
    need(off==PACKET and foot==(calls,callbacks,codes,PACKET)==(129536,15798272,9512,PACKET),'exact footer')
    need(elapsed<=BODY_NS,'nonoverlap measured regions within original body')
    return {'role':mode,'classes':records,'elapsed_nonoverlap_ns':elapsed,'floor_all':all(r['floor_ok'] for r in records),'sha256':hashlib.sha256(raw).hexdigest()}
def compare_abba(raws):
    need(type(raws) is list and len(raws)==4,'exact four raw packets')
    roles=[receive(raw,mode) for raw,mode in zip(raws,(0,1,1,0))]
    entries=[]
    for i,e in enumerate(ROSTER):
        v=[r['classes'][i] for r in roles];need(all(z['codes']==v[0]['codes'] for z in v),'same complete ordered lexical code stream')
        adequate=all(z['floor_ok'] for z in v)
        pairs=[]
        for a,b in ((0,1),(3,2)):
            x,y=v[a],v[b]
            if not adequate:pairs.append({'status':'UNDERFLOOR_HOLD','ratios':None,'pass':False});continue
            ratios={'api_qps':[x['api_ns'],y['api_ns']],'wall_qps':[x['wall_ns'],y['wall_ns']],'p50':[y['p50'],x['p50']],'p95':[y['p95'],x['p95']],'p99':[y['p99'],x['p99']]}
            ok=all(100*x[k]>=(110 if e['target'] else 95)*y[k] for k in ('api_ns','wall_ns')) and all(100*y[k]<=105*x[k] for k in ('p50','p99')) and 100*y['p95']<=(95 if e['target'] else 105)*x['p95']
            pairs.append({'status':'VALID','ratios':ratios,'pass':ok})
        entries.append({'id':e['id'],'target':e['target'],'adequate':adequate,'pairs':pairs,'pass':all(r['pass'] for r in pairs)})
    return {'classes':entries,'numeric_pair_gates_pass':all(r['pass'] for r in entries),'external_physical_rss_ordinary_required':True,'performance_claim':False}

# Untimed qualification of the identical binary's public pre/core/post route.
QUAL_PACKET=38896
def qualify(raw,mode):
    need(type(raw) is bytes and len(raw)==QUAL_PACKET and type(mode) is int and mode in (0,1),'exact qualification packet size/role')
    need(raw[:8]==b'TLBCQLF1' and struct.unpack_from('<3Q',raw,8)==(mode,14,QUAL_PACKET),'qualification header')
    at=32;seq=[]
    for e in ROSTER:
        ix,graph,calls,n,post,witness,aux=struct.unpack_from('<7Q',raw,at);at+=56
        need((ix,graph,calls,n,post)==(e['ordinal'],e['graph'],1,e['expected'],e['expected']),'qualification exact class totals')
        want=1 if e['mode']=='analyzed' else 2 if e['mode']=='disk' else 0
        need(witness==want and (aux==1 if want==1 else aux>0 if want==2 else aux==0),'exact public analyzed/disk witness')
        codes=struct.unpack_from('<'+str(n)+'I',raw,at);at+=4*n
        need(sorted(codes)==expected(e),'independent qualification lexical bag')
        seq.append(list(codes))
    need(at+32==len(raw) and struct.unpack_from('<4Q',raw,at)==(14,9512,9512,QUAL_PACKET),'qualification terminal')
    return {'mode':mode,'cases':14,'pre_core_post_selects':42,'rows_each_phase':9512,'sequence':seq,'sha256':hashlib.sha256(raw).hexdigest()}
def compare_qual(off,on):
    a,b=qualify(off,0),qualify(on,1)
    need(a['sequence']==b['sequence'],'exact observed qualification role lexical order')
    return {'cases':28,'pre_core_post_selects':84,'callbacks':57072,'performance_claim':False,'role_sha256':[a['sha256'],b['sha256']]}
