# Pure correctness receiver: no filesystem, timing, process or native action.
import hashlib, json, re
from fractions import Fraction
CERT_BYTES=22348
CERT_SHA="77d50bea9ae4f7902c46299108d3e4deccd04d2f00fdbedcaae3eeb2ea9d8e44"
CAP=65536
class RowCountMismatch(ValueError):
    pass
def need(ok,why):
    if not ok:raise ValueError(why)
def uint(s):
    need(type(s) is str and re.fullmatch(r'0|[1-9][0-9]{0,19}',s) is not None,'canonical unsigned integer')
    value=int(s)
    need(value<=(1<<64)-1,'exact uint64 bound')
    return value
def wire(rows):
    return ''.join('['+','.join(x.encode('ascii').hex() for x in row)+']' for row in rows)
def certificate(cert):
    need(type(cert) is bytes and len(cert)==CERT_BYTES and hashlib.sha256(cert).hexdigest()==CERT_SHA,'exact fixture certificate')
    v=json.loads(cert)
    need(type(v) is list and len(v)==49 and len({x['name'] for x in v})==49,'exact fixture roster')
    return v
def number(s):
    # GCC13 Linux x86-64 emits lowercase hexfloat for native long double.
    # Parse exactly as an integer times a power of two, never via binary64.
    m=re.fullmatch(r'0x([0-9a-f])(?:\.([0-9a-f]{0,14}[1-9a-f]))?p([+-])(0|[1-9][0-9]{0,4})',s) if type(s) is str else None
    need(m is not None,'canonical finite nonnegative long-double hex')
    whole,frac,sign,exp=m.groups()
    frac=frac or ''
    exponent=int(exp)
    need(not (sign=='-' and exponent==0),'canonical exponent sign')
    if sign=='-':exponent=-exponent
    need(-16445<=exponent<=16383,'bounded native long-double exponent')
    n=int(whole+frac,16)
    if n==0:
        need(s=='0x0p+0','canonical zero')
        return Fraction(0)
    power=exponent-4*len(frac)
    # x87 extended precision: nonzero minimum 2^-16445, finite maximum
    # (2^64-1)*2^16320. Reject unrepresentable subnormal increments.
    need(power>=-16445 or n%(1<<(-16445-power))==0,'representable native significand')
    value=Fraction(n<<power,1) if power>=0 else Fraction(n,1<<(-power))
    need(Fraction(1,1<<16445)<=value<=Fraction(((1<<64)-1)<<16320,1),'finite native long-double bounds')
    return value
def events(s):
    if not s:return []
    need(s.endswith(';'),'closed event sequence')
    out=[]
    for e in s[:-1].split(';'):
        p=e.split(',')
        if p[0]=='R':
            need(len(p)==2,'root shape');uint(p[1])
        else:
            need(p[0]=='P' and len(p)==14,'planner event shape')
            k,strategy,workers=map(uint,p[1:4]);need(strategy<=8 and workers<=64,'known plan strategy and workers')
            if p[4]=='-':need(p[4:10]==['-']*6,'complete absent pair')
            else:
                i,j,slot=map(uint,p[4:7]);need(2<=k<=32 and i<k and j<k and i!=j and slot<2*k,'pair bounds')
                rows,cost=number(p[7]),number(p[8]);need(cost>=rows,'exact nonnegative score bounds')
                need(p[9] in ('-','0','1') if k==2 else p[9]=='-','route witness only on K2 hub')
            seed=uint(p[10]);need(seed<=k,'seed bound')
            if p[4]!='-':need(seed==i,'exact selected pair seed')
            for x in p[11:14]:uint(x)
        out.append(p)
    return out
def parse(raw,cert,mode):
    cases=certificate(cert)
    need(mode in ('off','on') and type(mode) is str and type(raw) is bytes and 0<len(raw)<=CAP and raw.endswith(b'\n'),'exact raw scope/cap')
    need(all(x in (9,10) or 32<=x<=126 for x in raw),'closed ASCII framing')
    lines=raw.decode('ascii').split('\n')
    need(len(lines)==52 and lines[0]=='SS_START '+mode and lines[-2]=='SS_TERMINAL 49' and lines[-1]=='','exact role and terminal')
    observed=[]
    for line,c in zip(lines[1:-2],cases):
        fields=line.split('\t')
        need(len(fields)==6 and fields[:3]==['SS_CASE',c['name'],c['status']],'fixed class identity/status/order')
        counts,sep,ev=fields[3].partition('|');need(sep=='|' and '|' not in ev,'closed counter framing')
        cnt=[uint(x) for x in counts.split(',')];need(len(cnt)==9,'closed counters')
        calls,validation,topology,joined,route,score,hub,stats,scope=cnt
        need(joined<=topology and route+score==joined and score==(c['removed'] if mode=='on' else 0) and scope==(c['scope'] if mode=='on' else 0),'exact removed route and dispatch counters')
        if c['no_stats']:need(calls==(0 if mode=='on' else 1) and (validation,topology,joined,hub,stats)==(0,0,0,1,1),'one original stats test then ordinary hub, no retry')
        evs=events(ev)
        if c['name']=='pre_cancel':need(cnt==[0]*9 and not evs,'pre-cancel no planning or root execution')
        if c['no_stats']:need(evs==[['P','16','5','1','-','-','-','-','-','-','16','0','0','0'],['R','0']],'exact original no-stat plan and root fallback')
        if c['exact']:
            values=dict(zip(('calls','validation','topology','joined','route','score','hub','stats','scope'),cnt))
            for name,value in c['exact'].items():
                if name not in ('strategy','absent'):need(values[name]==value,'exact focused planner counter')
            plans=[p for p in evs if p[0]=='P'];need(len(plans)==1 and uint(plans[0][1])==c['k'] and uint(plans[0][2])==c['exact']['strategy'],'exact natural SemiJoin route')
            p=plans[0]
            if joined:need(p[4]!='-','nonempty ranked pair retained')
            if c['name']=='chain2':need(p[9]=='0','exact K2 hub route false')
            if c['exact'].get('absent'):need(p[4:10]==['-']*6,'absent pair retained')
            if c['pair']:
                a=c['pair'];need([uint(x) for x in p[4:7]]==[a['first'],a['second'],a['slot']] and number(p[7])==a['rows'] and number(p[8])==a['cost'] and uint(p[10])==a['first'],'exact strict winner, orientation, native score and seed')
                roots=[e for e in evs if e[0]=='R'];need(roots==[['R',str(a['first'])]],'actual root selected')
        n=uint(fields[4])
        if n!=len(c['rows']):
            raise RowCountMismatch(f"exact row count | mode={mode} case={c['name']} expected={len(c['rows'])} observed={n} raw_bytes={len(raw)} raw_sha256={hashlib.sha256(raw).hexdigest()}")
        data=fields[5];matches=re.findall(r'\[[0-9a-f,]*\]',data)
        need(''.join(matches)==data and len(matches)==n,'exact row framing')
        need(sorted(matches)==sorted(re.findall(r'\[[0-9a-f,]*\]',wire(c['rows']))),'independently derived row multiset')
        # Preserve exact emitted order and native long-double text for cross-role comparison.
        observed.append({'name':c['name'],'status':c['status'],'counts':cnt,'events':ev,'rows_wire':data})
    return {'cases':49,'mode':mode,'raw_sha256':hashlib.sha256(raw).hexdigest(),'performance_claim':False,'observed':observed}
def paired(off,on):
    need(off['mode']=='off' and on['mode']=='on' and off['cases']==on['cases']==49,'exact two roles')
    for a,b in zip(off['observed'],on['observed']):
        need(a['name']==b['name'] and a['status']==b['status'] and a['events']==b['events'] and a['rows_wire']==b['rows_wire'],'exact pair, score, strategy, seed, root and callback order')
        x,y=a['counts'],b['counts']
        need(x[1:4]==y[1:4] and x[6:8]==y[6:8] and x[4]-y[4]==y[5] and x[5]==x[8]==0,'exact preserved work and removed route only')
        if a['name']!='no_stats16':need(x[0]==y[0],'exact single pair call')
    return {'off':{k:v for k,v in off.items() if k!='observed'},'on':{k:v for k,v in on.items() if k!='observed'},'focused_only':True,'performance_claim':False}
