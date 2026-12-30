"""Pure canonical raw Explain receipt oracle. No native execution or benchmark authorization."""
import json, pathlib, hashlib, math, re, sys
NAMES=('chain32','dense32','wide33','no-stats32')
SAMPLES=32768
WARM=16
FRAMES=512
MAX_NS=180_000_000_000
MAX_BYTES=856064
SCOPE=b'SCOPE SEPE-GENUINE-RESIDENT-EXPLAIN-U64-ULEB128-V1\n'
READY=b'B1_WORKLOAD_READY_V1\n'
def require(x,why):
    if not x:raise ValueError(why)
def sha(b):return hashlib.sha256(b).hexdigest()
def fnv(b,h=14695981039346656037):
    for c in b:h=(h^c)*1099511628211%(2**64)
    return h
def iri(s):return '<urn:sepe-resident:'+s+'>'
def fixture(cls):
    n=33 if cls==2 else 32;ana=cls!=3;star=cls==1
    patterns=[('root' if star else f'v{i}',f'p{i}',f'v{i if star else i+1}') for i in range(n)]
    data=sorted((iri(a),iri(p),iri(b)) for a,p,b in patterns)
    cols=sorted({v for a,p,b in patterns for v in (a,b)})
    nt=''.join(' '.join(t)+' .\n' for t in data)
    sql='SELECT '+''.join('?'+c+' ' for c in cols)+'WHERE { '+''.join('?'+a+' '+iri(p)+' ?'+b+' . ' for a,p,b in patterns)+'}'
    # Independent lexical exact row for deterministic one edge per predicate.
    row=[iri(c) for c in cols]
    bag=' ROW '+' '.join(row)
    bh=fnv(b''.join(c.encode()+b'\0' for c in row)+b'\xff')
    plan=('6,1,-,0:1:1' if cls==1 else '5,1,0,0:1:1' if cls==0 else '5,1,0,-')+(';'+'1,1,0,1:1,1:1' if ana else ';1,1,0,-,-')*n
    return {'label':NAMES[cls],'n':n,'analyzed':ana,'width':len(row),'data_sha256':sha(nt.encode()),'query_sha256':sha(sql.encode()),'data_hash':fnv(nt.encode()),'query_hash':fnv(sql.encode()),'bag_hash':bh,'bag':bag,'plan':plan}
def header(cls,f):
    return f"CLASS {cls} {f['label']} {SAMPLES} {WARM} {f['n']} {int(f['analyzed'])} {f['width']} {f['data_hash']} {f['query_hash']} {f['bag_hash']}\n".encode()
def canonical_uleb(n):
    require(type(n) is int and 0<n<MAX_NS,'positive duration bound')
    out=bytearray()
    while True:
        b=n&127;n>>=7;out.append(b|(128 if n else 0))
        if not n:return bytes(out)
def decode_exact(raw,n):
    require(0<len(raw)<=n*6,'bounded binary payload');p=0;out=[]
    for _ in range(n):
        start=p;x=0;shift=0
        while True:
            require(p<len(raw) and p-start<6,'truncated or oversized ULEB128')
            b=raw[p];p+=1;x|=(b&127)<<shift;shift+=7
            if not b&128:break
        require(0<x<MAX_NS and raw[start:p]==canonical_uleb(x),'positive canonical duration')
        out.append(x)
    require(p==len(raw),'no extra duration bytes');return out
def line(raw,p):
    n=raw.find(b'\n',p);require(n>=0 and n-p<=4096,'exact bounded ASCII header')
    s=raw[p:n+1];require(s.isascii(),'ASCII header');return s,n+1
def parse(raw,stderr=b''):
    require(type(raw) is bytes and 0<len(raw)<=MAX_BYTES and stderr==b'','raw exact cap and empty stderr')
    require(raw.startswith(READY+SCOPE),'same fixed actual prework marker and scope')
    p=len(READY+SCOPE);classes=[];frames=0
    for cls in range(4):
        f=fixture(cls);s,p=line(raw,p);require(s==header(cls,f),'exact fixture header')
        s,p=line(raw,p);require(s==f"PLAN {cls} {f['plan']}\n".encode(),'exact actual focused canonical public plan')
        s,p=line(raw,p);require(s==f"BAG {cls}{f['bag']}\n".encode(),'exact before lexical bag')
        s,p=line(raw,p);m=re.fullmatch(rb'WALL ([0-3]) ([1-9][0-9]*) ([1-9][0-9]*)\n',s);require(m and int(m[1])==cls,'exact wall frame')
        wall,claimed=int(m[2]),int(m[3]);require(0<claimed<=wall<MAX_NS,'actual direct wall encloses API')
        ns=[]
        for offset in range(0,SAMPLES,256):
            s,p=line(raw,p);m=re.fullmatch(rb'TIMES ([0-3]) (0|[1-9][0-9]*) 256 ([1-9][0-9]*)\n',s)
            require(m and int(m[1])==cls and int(m[2])==offset,'exact frame order, offset and count')
            size=int(m[3]);require(256<=size<=1536 and p+size<len(raw) and raw[p+size:p+size+1]==b'\n','bounded raw sample payload')
            ns.extend(decode_exact(raw[p:p+size],256));p+=size+1;frames+=1
        s,p=line(raw,p);require(s==f"POST {cls} {f['plan']}\n".encode(),'exact postclock public plan')
        total=sum(ns);require(len(ns)==SAMPLES and total==claimed and total<=wall,'exact recomputed API sum and direct wall')
        sorted_ns=sorted(ns)
        quant=lambda q:sorted_ns[(SAMPLES*q+99)//100-1]
        classes.append({'label':f['label'],'class':cls,'samples':SAMPLES,'total_api_ns':total,'class_wall_ns':wall,'p50_ns':quant(50),'p95_ns':quant(95),'p99_ns':quant(99),'api_qps':SAMPLES*1e9/total,'class_wall_qps':SAMPLES*1e9/wall,'sufficient':total>=100_000_000 and wall>=100_000_000,'plan_sha256':sha(f['plan'].encode()),'data_sha256':f['data_sha256'],'query_sha256':f['query_sha256'],'bag_hash':f['bag_hash']})
    require(raw[p:]==b'DONE 4 131072\n' and frames==FRAMES,'complete exact terminal EOF inventory')
    return {'kind':'sepe-genuine-resident-explain-wire-v1','verified':True,'samples':4*SAMPLES,'frames':frames,'classes':classes,'stdout_sha256':sha(raw)}
def wire(dt):
    # Constructed pure receiver test input, never actual performance.
    out=bytearray(READY+SCOPE)
    for cls in range(4):
        f=fixture(cls)
        total=SAMPLES*dt
        require(total+1000<MAX_NS,'model wall bound')
        out+=header(cls,f)+f"PLAN {cls} {f['plan']}\nBAG {cls}{f['bag']}\nWALL {cls} {total+1000} {total}\n".encode()
        payload=canonical_uleb(dt)*256
        for off in range(0,SAMPLES,256):
            out+=f'TIMES {cls} {off} 256 {len(payload)}\n'.encode()+payload+b'\n'
        out+=f"POST {cls} {f['plan']}\n".encode()
    out+=b'DONE 4 131072\n';return bytes(out)
def model():
    for dt in (1,3100,100_000):
        raw=wire(dt);r=parse(raw);require(r['samples']==131072 and r['frames']==512,'constructed sample inventory')
        require(all(x['sufficient']==(SAMPLES*dt>=100_000_000) for x in r['classes']),'constructed floor behavior')
    raw=wire(3100)
    mutations=[raw[:-1],raw+b'x',raw.replace(b'CLASS 0',b'CLASS 1',1),raw.replace(b'PLAN 0 5,1,0',b'PLAN 0 6,1,0',1),raw.replace(b'BAG 0 ROW',b'BAG 0 fake',1),raw.replace(b'POST 0 5,1,0',b'POST 0 5,1,1',1),raw.replace(b'TIMES 0 0 256 ',b'TIMES 0 256 256 ',1),raw.replace(b'DONE 4 131072',b'DONE 4 131071')]
    for x in mutations:
        require(x!=raw,'distinct mutation')
        try:parse(x)
        except ValueError:pass
        else:raise AssertionError('accepted malformed wire')
    for data,n in [(b'\0',1),(b'\x81\0',1),(b'\x80'*6,1),(canonical_uleb(1)+b'\1',1)]:
        try:decode_exact(data,n)
        except ValueError:pass
        else:raise AssertionError('accepted malformed duration')
    # Absolute protocol bound: per header ≤96/frame, class metadata (all tokens incl PLAN/POST/BAG/WALL) ≤4096.
    for cls in range(4):
        f=fixture(cls)
        metadata=header(cls,f)+f"PLAN {cls} {f['plan']}\nBAG {cls}{f['bag']}\nWALL {cls} {MAX_NS-1} {MAX_NS-1}\nPOST {cls} {f['plan']}\n".encode()
        require(len(metadata)<=4096,'fixed class metadata bound')
        require(len(f'TIMES {cls} {SAMPLES-256} 256 1536\n'.encode())+1<=96,'fixed frame header bound')
    require(6*4*SAMPLES+96*FRAMES+4096*5==MAX_BYTES,'predeclared full wire bound')
    print('PURE_WIRE_MODEL_PASS 3 valid 12 invalid, no actual latency')
if __name__=='__main__':model()
