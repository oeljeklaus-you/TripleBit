"""Exact frozen synthetic MCS packet receiver; no native action."""
import hashlib,struct,math
CAP=65536
CASES=10
SAMPLES=384
WARMUPS=32
HEADER=36
META=204
RECORD=META+4*SAMPLES
TRAILER=b'MCS_SYNTHETIC_CLOSED'
SIZE=HEADER+CASES*RECORD+len(TRAILER)
FLOOR_NS=100_000_000
MEASURED=49152
def need(ok,msg):
    if not ok:raise ValueError(msg)
def parse(raw,mode,roster):
    need(type(raw) is bytes and len(raw)==SIZE<=CAP and type(mode) is int and mode in (0,1),'exact synthetic packet')
    need(type(roster) is list and len(roster)==CASES,'exact roster')
    need(raw[:8]==b'MCSP0001' and struct.unpack_from('<4I',raw,8)==(mode,CASES,SAMPLES,WARMUPS),'fixed role/header')
    clock_min,clock_p50,clock_p99=struct.unpack_from('<3I',raw,24)
    need(0<=clock_min<=clock_p50<=clock_p99 and clock_p50>0,'clock witness')
    need(raw[-len(TRAILER):]==TRAILER,'closed packet')
    results=[]
    for i,e in enumerate(roster):
        at=HEADER+i*RECORD
        prefix=struct.unpack_from('<8I',raw,at)
        route=e['on_route'] if mode else e['off_route']
        need(prefix==(i,e['graph'],e['scalar'],e['bag'],e['inner'],e['inner']*SAMPLES,WARMUPS,route),'exact fixed fixture and route')
        total,wall,subplans,bgp_rows,input_rows,groups,batches,opens,rows,chunks,decoded=struct.unpack_from('<11Q',raw,at+32)
        n=struct.unpack_from('<I',raw,at+120)[0]
        lexical=('"'+str(e['scalar'])+'"^^<http://www.w3.org/2001/XMLSchema#integer>').encode()
        need(n==len(lexical) and raw[at+124:at+204]==lexical.ljust(80,b'\0'),'exact scalar lexical raw')
        d=struct.unpack_from('<384I',raw,at+META);calls=e['inner']*SAMPLES
        un=calls-SAMPLES
        need(all(x>0 for x in d) and sum(d)+un<=total<=sum(d)+un*(2**32-1) and wall>=total,'exact aggregate vs sampled calls')
        need(input_rows==e['bag'] and groups==1,'exact aggregate input cardinality')
        if route==1:
            need(subplans==bgp_rows==batches==0,'exact factorized route')
        elif route==2:
            need(subplans==1 and bgp_rows==e['bag'] and batches==0,'exact sink route')
        elif e['on_route']==2:
            need(subplans==1 and bgp_rows==e['bag'] and batches==(e['bag']+63)//64,'exact fallback bag/batches')
        # Broad fallback controls intentionally compare actual counters, not assumed batch behavior.
        rank=lambda q:sorted(d)[math.ceil(q*SAMPLES)-1]
        floor=rank(.5)>=max(1000,20*clock_p50) and total>=FLOOR_NS and wall>=FLOOR_NS
        results.append({'id':e['id'],'samples':d,'total':total,'wall_ns':wall,'calls':calls,'floor':floor,'route':route,'logical':[subplans,bgp_rows,input_rows,groups,batches],'physical':[opens,rows,chunks,decoded]})
    need(sum(x['calls'] for x in results)==MEASURED and sum(x['wall_ns'] for x in results)<=175_000_000_000,'exact measured calls and wall bound')
    return {'mode':mode,'cases':results,'clock_min':clock_min,'clock_p50':clock_p50,'clock_p99':clock_p99,'sha256':hashlib.sha256(raw).hexdigest()}
def pair(raws,roster):
    need(type(raws) is list and len(raws)==4,'ABBA packet count')
    parsed=[parse(raw,m,roster) for raw,m in zip(raws,(0,1,1,0))]
    entries=[];passed=True
    for i,e in enumerate(roster):
        x=[p['cases'][i] for p in parsed]
        need(all(z['physical']==x[0]['physical'] for z in x),'exact matched physical scan work')
        if e['on_route']==e['off_route']:
            need(all(z['logical']==x[0]['logical'] for z in x),'exact fallback logical work')
        entry={'id':e['id'],'target':e['target'],'all_four_adequate':all(z['floor'] for z in x),'pairs':[],'physical':x[0]['physical'],'logical':[z['logical'] for z in x]}
        for a,b in ((0,1),(3,2)):
            off,on=x[a],x[b]
            def metrics(z):
                d=sorted(z['samples']);return {'api_ns':z['total'],'wall_ns':z['wall_ns'],'calls':z['calls'],'p50_ns':d[191],'p95_ns':d[364],'p99_ns':d[380]}
            o,n=metrics(off),metrics(on)
            row={'off':o,'on':n}
            if entry['all_four_adequate']:
                floor=110 if e['target'] else 95
                row['pass']=all(100*o[k]>=floor*n[k] for k in ('api_ns','wall_ns')) and all(100*n[k]<=105*o[k] for k in ('p50_ns','p99_ns')) and 100*n['p95_ns']<=(90 if e['target'] else 105)*o['p95_ns']
                row['ratios']={'api_qps':[o['api_ns'],n['api_ns']],'wall_qps':[o['wall_ns'],n['wall_ns']],'p95':[n['p95_ns'],o['p95_ns']],'p99':[n['p99_ns'],o['p99_ns']]}
            else:row['pass']=False;row['status']='UNDERFLOOR_HOLD'
            entry['pairs'].append(row)
        entry['pass']=all(p['pass'] for p in entry['pairs']);passed &= entry['pass'];entries.append(entry)
    return {'cases':entries,'mode_order':[0,1,1,0],'numeric_pair_gates_pass':passed,'rss_and_physical_external_gate_required':True,'no_general_database_claim':True}

def selftest(roster):
    def packet(mode):
        raw=bytearray(b'MCSP0001'+struct.pack('<7I',mode,CASES,SAMPLES,WARMUPS,1,10,20))
        for e in roster:
            route=e['on_route'] if mode else e['off_route']
            calls=e['inner']*SAMPLES
            ns=500000 if e['target'] and mode else 1000000
            subplan=0 if route==1 else 1
            bgp=0 if route==1 else e['bag']
            batches=(e['bag']+63)//64 if route==0 else 0
            raw += struct.pack('<8I11Q',e['ordinal'],e['graph'],e['scalar'],e['bag'],e['inner'],calls,WARMUPS,route,ns*calls,ns*calls+100,subplan,bgp,e['bag'],1,batches,1,2,3,4)
            lexical=('"'+str(e['scalar'])+'"^^<http://www.w3.org/2001/XMLSchema#integer>').encode()
            raw += struct.pack('<I',len(lexical))+lexical.ljust(80,b'\0')+struct.pack('<384I',*[ns]*SAMPLES)
        return bytes(raw)+TRAILER
    a,b=packet(0),packet(1)
    good=pair([a,b,b,a],roster);need(good['numeric_pair_gates_pass'],'pure expected packet model')
    rejects=0
    for offset in (0,8,12,16,20,HEADER,HEADER+4,HEADER+8,HEADER+12,HEADER+16,HEADER+20,HEADER+24,HEADER+28,HEADER+120,HEADER+124,SIZE-1):
        m=bytearray(a);m[offset]^=1
        try:parse(bytes(m),0,roster)
        except ValueError:rejects+=1
        else:raise AssertionError('malformed packet accepted')
    m=bytearray(a);struct.pack_into('<I',m,HEADER+META,0)
    try:parse(bytes(m),0,roster)
    except ValueError:rejects+=1
    else:raise AssertionError('zero duration accepted')
    try:pair([a,b,a,b],roster)
    except ValueError:rejects+=1
    else:raise AssertionError('wrong role order accepted')
    for raw in (a[:-1],a+b'\0'):
        try:parse(raw,0,roster)
        except ValueError:rejects+=1
        else:raise AssertionError('wrong packet length accepted')
    need(rejects==20,'exact pure rejects')
    return {'packet_size':len(a),'rejects':rejects,'modeled_only':True}
