"""Exact clean helper untimed qualification packet receiver, no native action."""
import hashlib,struct
CAP=65536
HEADER=20
RECORD=184
TRAILER=b'MCS_QUALIFY_CLOSED'
COUNT=19
SIZE=HEADER+COUNT*RECORD+len(TRAILER)
def need(ok,msg):
    if not ok:raise ValueError(msg)
def parse(raw,mode,roster):
    need(type(raw) is bytes and len(raw)==SIZE<=CAP and type(mode) is int and mode in (0,1),'exact qualification bytes')
    need(type(roster) is list and len(roster)==10 and roster[-1]['id']=='filter_fallback','exact original roster/last filter')
    need(raw[:8]==b'MCSQ0001' and struct.unpack_from('<3I',raw,8)==(mode,COUNT,57) and raw[-len(TRAILER):]==TRAILER,'exact role and callback closure')
    out=[]
    for i,(ordinal,direct) in enumerate([(j,0) for j in range(10)]+[(j,1) for j in range(9)]):
        e=roster[ordinal];off=e['off_route'];on=e['on_route'];route=on if mode else off
        at=HEADER+i*RECORD
        need(struct.unpack_from('<7I',raw,at)==(ordinal,direct,e['graph'],e['scalar'],e['bag'],route,3),'exact fixture direct role/route and callbacks')
        sub,bgp,rows,groups,batches,opens,physical_rows,chunks,decoded=struct.unpack_from('<9Q',raw,at+28)
        need(rows==e['bag'] and groups==1,'exact full aggregate input and group')
        if route==1:need(sub==bgp==batches==0,'exact factorized route')
        elif route==2:need(sub==1 and bgp==e['bag'] and batches==0,'exact sink route')
        elif on==2:need(sub==1 and bgp==e['bag'] and batches==(e['bag']+63)//64,'old generic count batch rule')
        lex=('"'+str(e['scalar'])+'"^^<http://www.w3.org/2001/XMLSchema#integer>').encode()
        need(struct.unpack_from('<I',raw,at+100)[0]==len(lex) and raw[at+104:at+184]==lex.ljust(80,b'\0'),'exact scalar lexical bytes')
        out.append({'id':e['id'],'direct':direct,'callbacks':3,'route':route,'logical':[sub,bgp,rows,groups,batches],'physical':[opens,physical_rows,chunks,decoded]})
    return {'mode':mode,'records':out,'callbacks':57,'sha256':hashlib.sha256(raw).hexdigest(),'untimed':True}
def paired(off,on,roster):
    a,b=parse(off,0,roster),parse(on,1,roster)
    for x,y in zip(a['records'],b['records']):
        need((x['id'],x['direct'],x['callbacks'])==(y['id'],y['direct'],y['callbacks']),'matched exact scope')
        need(x['physical']==y['physical'],'exact matched physical scan work')
        if x['route']==y['route']:need(x['logical']==y['logical'],'exact generic/factorized logical work')
    return {'cases_per_role':COUNT,'callbacks_per_role':57,'role_sha256':[a['sha256'],b['sha256']],'qualification_only':True,'performance_claim':False}
def selftest(roster):
    def packet(mode):
        p=bytearray(b'MCSQ0001'+struct.pack('<3I',mode,COUNT,57))
        for ordinal,direct in [(j,0) for j in range(10)]+[(j,1) for j in range(9)]:
            e=roster[ordinal];route=e['on_route'] if mode else e['off_route']
            sub=0 if route==1 else 1;bgp=0 if route==1 else e['bag']
            batches=(e['bag']+63)//64 if route==0 else 0
            p+=struct.pack('<7I9Q',ordinal,direct,e['graph'],e['scalar'],e['bag'],route,3,sub,bgp,e['bag'],1,batches,1,2,3,4)
            lex=('"'+str(e['scalar'])+'"^^<http://www.w3.org/2001/XMLSchema#integer>').encode()
            p+=struct.pack('<I',len(lex))+lex.ljust(80,b'\0')
        return bytes(p)+TRAILER
    a,b=packet(0),packet(1);need(paired(a,b,roster)['cases_per_role']==COUNT,'pure role pair')
    rejected=0
    def reject(fn):
        nonlocal rejected
        try:fn()
        except ValueError:rejected+=1
        else:raise AssertionError('mutation accepted')
    for offset in (0,8,12,16,20,24,28,32,36,40,44,64,72,100+HEADER,104+HEADER,SIZE-1):
        m=bytearray(a);m[offset]^=1
        reject(lambda:parse(bytes(m),0,roster))
    for raw in (a[:-1],a+b'\0'):reject(lambda:parse(raw,0,roster))
    m=bytearray(b);m[HEADER+68]^=1;reject(lambda:paired(a,bytes(m),roster))
    reject(lambda:paired(b,a,roster))
    need(rejected==20,'exact malformed qualification rejects')
    return {'packet_bytes':len(a),'rejected':rejected,'modeled_only':True}
