"""Exact prospective MCS same-ON-ELF selector diagnostic packet. No native action."""
import hashlib,struct,math
from fractions import Fraction
CAP=32768
TAIL=b'MCS_DIAGNOSTIC_CLOSED'
COUNTERS=((0,0,4096,1,0,2,8192,8,28547),(1,16384,16384,1,0,2,256,2,704),(1,127,127,1,2,2,255,2,766),(1,128,128,1,2,129,256,129,13081),(1,4096,4096,1,64,2,8192,8,24450),(1,4096,4096,1,64,2,8192,8,28547))
SCHEDULE=(0,1,1,0,1,0,0,1,0,0,1,1)
IDS=('factorized_star','dense_distinct','below_count_threshold','ratio_threshold','same_predicate','filter_fallback')
# Cross-route pairs separately for ABBA and BAAB; final four form same-route A/A and B/B.
PAIRS=((0,1),(3,2),(5,4),(6,7),(8,9),(10,11))
SIZE=40+6*(24+12*(28+128)+288+84)+len(TAIL)
def need(ok,msg):
    if not ok:raise ValueError(msg)
def percentile(xs,p):
    return sorted(xs)[math.ceil(len(xs)*p/100)-1]
def ratio(a,b):
    v=Fraction(a,b);return [v.numerator,v.denominator]
def parse(raw,group,roster):
    need(type(raw) is bytes and len(raw)==SIZE<=CAP and type(group) is int and 0<=group<=3,'exact bounded diagnostic packet')
    need(raw[:8]==b'MCSD0001' and raw[-len(TAIL):]==TAIL,'exact diagnostic begin/end')
    need(type(roster) is list and len(roster)==10 and tuple(c['id'] for c in roster[4:])==IDS,'fixed six original declines')
    need(struct.unpack_from('<5I',raw,8)==(group,6,12,32,32),'exact group/segment/sample/warmup scope')
    a,b,c=struct.unpack_from('<3I',raw,28);need(0<a<=b<=c,'positive ordered clock')
    threshold=max(1000,20*b);at=40;records=[]
    for ordinal,e in enumerate(roster[4:],4):
        need(e['on_route']==e['off_route'] and e['on_route'] in (0,1),'decline-only route')
        want=(ordinal,e['graph'],e['scalar'],e['bag'],e['inner'],e['on_route'])
        need(struct.unpack_from('<6I',raw,at)==want,'exact class/graph/lexical/route');at+=24
        arms=[];s=tuple(x^((group+ordinal)%2) for x in SCHEDULE)
        for j,r in enumerate(s):
            segment,route,calls,api,wall=struct.unpack_from('<3I2Q',raw,at);at+=28
            samples=struct.unpack_from('<32I',raw,at);at+=128
            need((segment,route,calls)==(j,r,32*e['inner']) and 0<sum(samples)<=api<=wall<=175000000000 and min(samples)>0,'exact segment/mode/calls and raw timing closure')
            p50,p95,p99=[percentile(samples,p) for p in (50,95,99)]
            adequate=min(api,wall)>=100000000 and p50>=threshold
            arms.append({'segment':segment,'route':route,'calls':calls,'api':api,'wall':wall,'p50':p50,'p95':p95,'p99':p99,'adequate':adequate})
        for _ in range(4):
            need(struct.unpack_from('<9Q',raw,at)==COUNTERS[ordinal-4],'exact prior route logical/physical proof');at+=72
        lex=('"'+str(e['scalar'])+'"^^<http://www.w3.org/2001/XMLSchema#integer>').encode()
        need(struct.unpack_from('<I',raw,at)[0]==len(lex) and raw[at+4:at+84]==lex.ljust(80,b'\0'),'exact lexical scalar');at+=84
        pairs=[]
        for idx,(i,j) in enumerate(PAIRS):
            x,y=arms[i],arms[j]
            kind='AB' if idx<4 else ('AA' if x['route']==0 else 'BB')
            if idx<4 and x['route']==1:x,y=y,x
            need((x['route'],y['route'])==(0,1) if kind=='AB' else x['route']==y['route'],'exact pair direction')
            valid=x['adequate'] and y['adequate']
            rr={k:ratio(y[k],x[k]) for k in ('api','wall','p50','p95','p99')} if valid else None
            pairs.append({'kind':kind,'segments':[x['segment'],y['segment']],'duration_ratio':rr,'adequate':valid})
        records.append({'id':e['id'],'arms':arms,'pairs':pairs})
    need(at==len(raw)-len(TAIL) and sum(x['calls'] for c in records for x in c['arms'])==43776,'exact accepted call denominator')
    return {'group':group,'clock_p50':b,'classes':records,'sha256':hashlib.sha256(raw).hexdigest(),'diagnostic_only':True,'promotion':False}
def synthetic(group,roster):
    raw=bytearray(b'MCSD0001'+struct.pack('<5I3I',group,6,12,32,32,20,21,25))
    for ordinal,e in enumerate(roster[4:],4):
        raw+=struct.pack('<6I',ordinal,e['graph'],e['scalar'],e['bag'],e['inner'],e['on_route'])
        for j,r in enumerate(SCHEDULE):
            raw+=struct.pack('<3I2Q32I',j,r^((group+ordinal)%2),32*e['inner'],110000000,111000000,*([50000]*32))
        raw+=struct.pack('<9Q',*COUNTERS[ordinal-4])*4
        lex=('"'+str(e['scalar'])+'"^^<http://www.w3.org/2001/XMLSchema#integer>').encode();raw+=struct.pack('<I',len(lex))+lex.ljust(80,b'\0')
    return bytes(raw)+TAIL

QTAIL=b'MCSD_QUALIFY_CLOSED'
QSIZE=20+6*(20+144+84)+len(QTAIL)
def qualify(raw,roster):
    need(type(raw) is bytes and len(raw)==QSIZE<=CAP and raw[:8]==b'MCSDQ001' and raw[-len(QTAIL):]==QTAIL and struct.unpack_from('<3I',raw,8)==(6,24,2),'exact untimed qualification closure')
    need(type(roster) is list and len(roster)==10 and tuple(c['id'] for c in roster[4:])==IDS,'fixed six declines')
    at=20
    for ordinal,e in enumerate(roster[4:],4):
        need(struct.unpack_from('<5I',raw,at)==(ordinal,e['graph'],e['scalar'],e['bag'],e['on_route']),'exact qualification class and route')
        at+=20
        for _ in range(2):
            need(struct.unpack_from('<9Q',raw,at)==COUNTERS[ordinal-4],'exact qualification historical logical/physical pins');at+=72
        lex=('"'+str(e['scalar'])+'"^^<http://www.w3.org/2001/XMLSchema#integer>').encode()
        need(struct.unpack_from('<I',raw,at)[0]==len(lex) and raw[at+4:at+84]==lex.ljust(80,b'\0'),'exact untimed scalar');at+=84
    need(at==len(raw)-len(QTAIL),'exact packet closure')
    return {'qualify':True,'callbacks':26,'six_declines':True,'zero_not_timed':True,'sha256':hashlib.sha256(raw).hexdigest()}
def synthetic_qualify(roster):
    raw=bytearray(b'MCSDQ001'+struct.pack('<3I',6,24,2))
    for ordinal,e in enumerate(roster[4:],4):
        raw+=struct.pack('<5I',ordinal,e['graph'],e['scalar'],e['bag'],e['on_route'])
        raw+=struct.pack('<9Q',*COUNTERS[ordinal-4])*2
        lex=('"'+str(e['scalar'])+'"^^<http://www.w3.org/2001/XMLSchema#integer>').encode()
        raw+=struct.pack('<I',len(lex))+lex.ljust(80,b'\0')
    return bytes(raw)+QTAIL
