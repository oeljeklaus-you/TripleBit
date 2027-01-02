"""RMWG clean timing packet candidate. Pure receiver; no product invocation."""
import hashlib,struct,math
CAP=65536
CASES=37
SAMPLES=384
WARMUPS=32
HEADER=64
META=56
FLOOR_NS=100_000_000
MEASURED=1413120
ALL_CALLS=1414304
RECORD=META+4*SAMPLES
TRAILER=32
SIZE=HEADER+CASES*RECORD+TRAILER
assert SIZE==59000
def need(ok,msg):
    if not ok:raise ValueError(msg)
def parse(raw,mode,roster):
    need(type(raw) is bytes and len(raw)==SIZE<=CAP and type(mode) is int and mode in (0,1),'exact packet/role')
    need(type(roster) is list and len(roster)==CASES,'exact roster')
    need(raw[:8]==b'RMWGP002' and struct.unpack_from('<7H',raw,8)==(2,mode,CASES,SAMPLES,WARMUPS,6,RECORD),'fixed header')
    need(raw[22:24]==b'\0\0' and raw[38:40]==b'\0\0' and raw[56:64]==b'\0'*8,'zero reserved header')
    clock_min,clock_p50,clock_p99=struct.unpack_from('<3I',raw,24)
    need(0<=clock_min<=clock_p50<=clock_p99 and clock_p50>0,'bounded clock witness')
    need(struct.unpack_from('<H',raw,36)[0]==12 and struct.unpack_from('<2Q',raw,40)==(ALL_CALLS,MEASURED),'exact before/after callback sentinels and query count')
    need(raw[-TRAILER:]==b'RMWG_TIMING_CLOSED_V2'.ljust(TRAILER,b'\0'),'exact complete receipt')
    cases=[]
    seen_calls=0
    for i,e in enumerate(roster):
        at=HEADER+i*RECORD
        ordinal,api,bag,width,rows,graph,plan,warm,count,reserved,fnv,total=struct.unpack_from('<4H2I4H2Q',raw,at)
        need(e['ordinal']==i and (ordinal,api,bag,width,rows,graph,plan,warm,count,reserved,fnv)==(i,e['api'],int(e['bag']),e['width'],e['rows'],e['graph'],e['plan']&65535,WARMUPS,SAMPLES,0,int(e['fnv'])),'exact immutable case metadata')
        wall,inner,calls=struct.unpack_from('<Q2I',raw,at+40)
        need(type(e['inner']) is int and e['inner'] in (32,64,256) and inner==e['inner'] and calls==SAMPLES*inner,'fixed actual query count')
        durations=struct.unpack_from('<384I',raw,at+META)
        # Every API call has positive uint32 duration; selected subset is exact;
        # aggregate includes all calls, and serial class wall encloses them all.
        unsampled=calls-SAMPLES
        need(all(x>0 for x in durations) and sum(durations)+unsampled<=total<=sum(durations)+unsampled*(2**32-1) and wall>=total,'positive exact API/wall bounds')
        rank=lambda q:sorted(durations)[math.ceil(q*SAMPLES)-1]
        floor=rank(.5)>=max(1000,20*clock_p50) and total>=FLOOR_NS and wall>=FLOOR_NS
        cases.append({'id':e['id'],'durations_ns':durations,'sum_ns':total,'wall_ns':wall,'calls':calls,'floor':floor})
        seen_calls+=calls
    need(seen_calls==MEASURED and sum(x['wall_ns'] for x in cases)<=175_000_000_000,'exact cumulative calls and bounded measured wall')
    return {'mode':mode,'clock_min':clock_min,'clock_p50':clock_p50,'clock_p99':clock_p99,'cases':cases,'raw_sha256':hashlib.sha256(raw).hexdigest()}
def pair(raws,roster):
    # Physical runner independently proves same-job host, exact launch order,
    # binary hashes, guard/custody, and distinct role process receipts.
    need(type(raws) is list and len(raws)==4,'exact ABBA packet count')
    parsed=[parse(raw,mode,roster) for raw,mode in zip(raws,(0,1,1,0))]
    result=[]
    for i,e in enumerate(roster):
        entry={'id':e['id'],'floor':all(p['cases'][i]['floor'] for p in parsed)}
        metrics=[]
        for role in (0,1):
            d=sorted(v for p in parsed if p['mode']==role for v in p['cases'][i]['durations_ns'])
            need(len(d)==2*SAMPLES,'exact within-host role denominator')
            rp=[p['cases'][i] for p in parsed if p['mode']==role]
            metrics.append({'p50_ns':d[math.ceil(.5*len(d))-1],'p95_ns':d[math.ceil(.95*len(d))-1],
                            'p99_ns':d[math.ceil(.99*len(d))-1],'sum_ns':sum(x['sum_ns'] for x in rp),
                            'wall_ns':sum(x['wall_ns'] for x in rp),'calls':sum(x['calls'] for x in rp),'latency_samples':len(d)})
        entry['off'],entry['on']=metrics
        # Ratios expressed as integer pairs: OFF/ON speed, ON/OFF latency.
        need(metrics[0]['calls']==metrics[1]['calls'],'matched full API denominator')
        if entry['floor']:
            entry['qps_ratio']=[metrics[0]['sum_ns'],metrics[1]['sum_ns']]
            entry['p95_latency_ratio']=[metrics[1]['p95_ns'],metrics[0]['p95_ns']]
            entry['p99_latency_ratio']=[metrics[1]['p99_ns'],metrics[0]['p99_ns']]
        else:
            # Retain raw values and unequivocally prohibit ratios/qualification.
            entry['status']='UNDERFLOOR_HOLD'
        result.append(entry)
    return {'cases':result,'mode_order':[0,1,1,0],'semantic_only_if_guard_not_verified':True}

# Untimed same-binary qualification: the C++ sink independently verifies
# each exact ordered lexical row or canonical bag, three times per case.
QUAL_SIZE=HEADER+CASES*META+TRAILER
QUAL_CALLS=3*CASES
assert QUAL_SIZE==2168 and QUAL_CALLS==111
def qualify(raw,mode,roster):
    need(type(raw) is bytes and len(raw)==QUAL_SIZE<=CAP and type(mode) is int and mode in (0,1),'exact qualification packet/role')
    need(type(roster) is list and len(roster)==CASES,'exact qualifier roster')
    need(raw[:8]==b'RMWGQ001' and struct.unpack_from('<7H',raw,8)==(1,mode,CASES,0,0,6,META),'fixed untimed header')
    need(raw[22:36]==b'\0'*14 and raw[38:40]==b'\0'*2 and raw[56:64]==b'\0'*8,'zero qualification timing/reserved fields')
    need(struct.unpack_from('<H',raw,36)[0]==12 and struct.unpack_from('<2Q',raw,40)==(QUAL_CALLS,0),'exact closure controls and untimed query count')
    need(raw[-TRAILER:]==b'RMWG_QUAL_CLOSED_V1'.ljust(TRAILER,b'\0'),'complete untimed receipt')
    classes=[]
    for i,e in enumerate(roster):
        at=HEADER+i*META
        ordinal,api,bag,width,rows,graph,plan,warm,count,reserved,fnv,total=struct.unpack_from('<4H2I4H2Q',raw,at)
        need(e['ordinal']==i and (ordinal,api,bag,width,rows,graph,plan,warm,count,reserved,fnv,total)==(i,e['api'],int(e['bag']),e['width'],e['rows'],e['graph'],e['plan']&65535,0,0,0,int(e['fnv']),0),'exact untimed metadata and expected lexical fingerprint')
        wall,inner,calls=struct.unpack_from('<Q2I',raw,at+40)
        need(type(e['inner']) is int and e['inner'] in (32,64,256) and inner==e['inner'] and wall==0 and calls==3,'exact uniform ×4 denominator and three untimed public invocations')
        classes.append({'id':e['id'],'api':api,'bag':bool(bag),'rows':rows,'width':width,'graph':graph,'plan':plan,'fnv':fnv,'inner':inner,'calls':calls})
    return {'mode':mode,'classes':classes,'query_calls':QUAL_CALLS,'callback_controls':12,'raw_sha256':hashlib.sha256(raw).hexdigest()}
def pair_qual(raws,roster):
    need(type(raws) is list and len(raws)==2,'exact two untimed qualification roles')
    a,b=(qualify(raw,mode,roster) for raw,mode in zip(raws,(0,1)))
    need(a['classes']==b['classes'],'exact matched qualification metadata and lexical reference')
    return {'cases':74,'query_calls':222,'callback_controls':24,'lexical_rows_each_phase':sum(x['rows'] for x in a['classes']),'query_fingerprint_contract':'source exact Sink verification, no uncompressed lexical trace','role_sha256':[a['raw_sha256'],b['raw_sha256']],'performance_claim':False}
