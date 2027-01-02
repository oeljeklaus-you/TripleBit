"""Exact clean SFPF ABBA packet receiver. Source-only model never invokes product."""
import hashlib,struct,math
CAP=65536
CASES=17
SAMPLES=384
WARMUPS=32
CLEAN_CONTROLS=8
HEADER=64
META=104
RECORD=META+4*SAMPLES
TRAILER=b'SFPF_TIMING_CLOSED'
SIZE=HEADER+CASES*RECORD+len(TRAILER)
FLOOR_NS=100_000_000
MEASURED=226560
CALLBACKS=134480640
MASK=(1<<64)-1
def need(ok,msg):
    if not ok:raise ValueError(msg)
def parse(raw,mode,roster):
    need(type(raw) is bytes and len(raw)==SIZE==27962<=CAP and type(mode) is int and mode in (0,1),'exact packet and role')
    need(type(roster) is list and len(roster)==CASES,'exact frozen roster')
    need(raw[:8]==b'SFPFP001' and struct.unpack_from('<5I',raw,8)==(mode,CASES,SAMPLES,WARMUPS,CLEAN_CONTROLS),'exact header and clean controls')
    clock_min,clock_p50,clock_p99=struct.unpack_from('<3I',raw,28)
    need(0<=clock_min<=clock_p50<=clock_p99 and clock_p50>0,'clock witness')
    need(struct.unpack_from('<3Q',raw,40)==(MEASURED,CALLBACKS,WARMUPS*CASES),'exact aggregate denominator')
    need(raw[-len(TRAILER):]==TRAILER,'closed raw packet')
    results=[]
    for i,e in enumerate(roster):
        at=HEADER+i*RECORD
        ordinal,graph,rows,width,inner,calls,warm,target,workers,plan,planworkers,bag=struct.unpack_from('<12I',raw,at)
        need(e['ordinal']==i and (ordinal,graph,rows,width,inner,calls,warm,target,workers,bag)==
             (i,e['graph'],e['rows'],e['width'],e['inner'],SAMPLES*e['inner'],WARMUPS,int(e['target']),e['workers'],int(e['bag'])),'exact immutable fixture/query denominator')
        need(plan in e['plan'] and ((workers==1 and planworkers==1) or (workers==2 and (plan,planworkers) in ((2,1),(3,2)))),'exact permitted clean planned route')
        total,wall,before,after,fold,fold_accum,count=struct.unpack_from('<7Q',raw,at+48)
        need(before==after==int(e['fnv']) and fold==int(e['fold']) and fold_accum==(calls*fold)&MASK and count==calls*rows,'exact full clean lexical controls and actual measured sink denominator')
        d=struct.unpack_from('<384I',raw,at+META);un=calls-SAMPLES
        need(all(x>0 for x in d) and sum(d)+un<=total<=sum(d)+un*(2**32-1) and wall>=total,'positive exact API/wall and sampled aggregate')
        rank=lambda q:sorted(d)[math.ceil(q*SAMPLES)-1]
        floor=rank(.5)>=max(1000,20*clock_p50) and total>=FLOOR_NS and wall>=FLOOR_NS
        results.append({'id':e['id'],'samples':d,'total':total,'wall_ns':wall,'calls':calls,'callbacks':count,
                        'plan':[plan,planworkers],'floor':floor})
    need(sum(x['calls'] for x in results)==MEASURED and sum(x['callbacks'] for x in results)==CALLBACKS and
         sum(x['wall_ns'] for x in results)<=175_000_000_000,'exact full-arm denominator and body bound')
    return {'mode':mode,'cases':results,'clock_min':clock_min,'clock_p50':clock_p50,'clock_p99':clock_p99,'sha256':hashlib.sha256(raw).hexdigest()}
def pair(raws,roster):
    need(type(raws) is list and len(raws)==4,'exact ABBA packets')
    parsed=[parse(raw,m,roster) for raw,m in zip(raws,(0,1,1,0))]
    entries=[];passed=True
    for i,e in enumerate(roster):
        x=[p['cases'][i] for p in parsed]
        need(all(z['plan']==x[0]['plan'] and z['callbacks']==x[0]['callbacks'] for z in x),'exact matched clean route and sink work')
        entry={'id':e['id'],'target':e['target'],'all_four_adequate':all(z['floor'] for z in x),'plan':x[0]['plan'],'pairs':[]}
        for a,b in ((0,1),(3,2)):
            off,on=x[a],x[b]
            def metrics(z):
                d=sorted(z['samples'])
                return {'api_ns':z['total'],'wall_ns':z['wall_ns'],'calls':z['calls'],'callbacks':z['callbacks'],
                        'p50_ns':d[191],'p95_ns':d[364],'p99_ns':d[380],'latency_samples':SAMPLES}
            o,n=metrics(off),metrics(on);row={'off':o,'on':n}
            if entry['all_four_adequate']:
                floor=110 if e['target'] else 95
                row['pass']=all(100*o[k]>=floor*n[k] for k in ('api_ns','wall_ns')) and all(100*n[k]<=105*o[k] for k in ('p50_ns','p99_ns')) and 100*n['p95_ns']<=(90 if e['target'] else 105)*o['p95_ns']
                row['ratios']={'api_qps':[o['api_ns'],n['api_ns']],'wall_qps':[o['wall_ns'],n['wall_ns']],
                               'p95':[n['p95_ns'],o['p95_ns']],'p99':[n['p99_ns'],o['p99_ns']]}
            else:row['pass']=False;row['status']='UNDERFLOOR_HOLD'
            entry['pairs'].append(row)
        entry['pass']=all(z['pass'] for z in entry['pairs']);passed &= entry['pass'];entries.append(entry)
    return {'cases':entries,'mode_order':[0,1,1,0],'numeric_pair_gates_pass':passed,
            'rss_and_physical_external_gate_required':True,'no_general_database_claim':True}
def selftest(roster):
    def packet(mode,underfloor=False):
        raw=bytearray(b'SFPFP001'+struct.pack('<8I3Q',mode,CASES,SAMPLES,WARMUPS,CLEAN_CONTROLS,1,10,20,MEASURED,CALLBACKS,WARMUPS*CASES))
        for e in roster:
            calls=e['inner']*SAMPLES;rows=e['rows'];fold=int(e['fold'])
            v=max(5000,200_000_000//calls+1)
            if e['target'] and not mode:v*=2
            if underfloor and e['ordinal']==0:v=1
            plan=e['plan'][-1];pw=2 if plan==3 else 1
            raw+=struct.pack('<12I7Q',e['ordinal'],e['graph'],rows,e['width'],e['inner'],calls,WARMUPS,int(e['target']),e['workers'],plan,pw,int(e['bag']),
                             v*calls,v*calls+10,int(e['fnv']),int(e['fnv']),fold,(fold*calls)&MASK,rows*calls)
            raw+=struct.pack('<384I',*[v]*SAMPLES)
        return bytes(raw)+TRAILER
    off,on=packet(0),packet(1)
    need(pair([off,on,on,off],roster)['numeric_pair_gates_pass'],'exact synthetic positive')
    thin=pair([packet(0,True),packet(1,True),packet(1,True),packet(0,True)],roster)
    need(not thin['numeric_pair_gates_pass'] and all('ratios' not in p and p['status']=='UNDERFLOOR_HOLD' for p in thin['cases'][0]['pairs']),'coherent underfloor suppresses ratios')
    rejects=0
    def reject(fn):
        nonlocal rejects
        try:fn()
        except ValueError:rejects+=1
        else:raise AssertionError('malformed packet accepted')
    for offset in [0,8,12,16,20,24,28,32,40,48,56,*range(HEADER,HEADER+48,4),HEADER+64,HEADER+72,HEADER+80,HEADER+88,HEADER+96,SIZE-1]:
        m=bytearray(off);m[offset]^=0x80
        reject(lambda:parse(bytes(m),0,roster))
    for at in (HEADER+48,HEADER+56):
        m=bytearray(off);struct.pack_into('<Q',m,at,0)
        reject(lambda:parse(bytes(m),0,roster))
    m=bytearray(off);struct.pack_into('<I',m,HEADER+META,0)
    reject(lambda:parse(bytes(m),0,roster))
    reject(lambda:pair([off,on,off,on],roster))
    for b in (off[:-1],off+b'\0'):reject(lambda b=b:parse(b,0,roster))
    return {'packet_size':SIZE,'rejects':rejects,'coherent_underfloor':True,'modeled_only':True}
