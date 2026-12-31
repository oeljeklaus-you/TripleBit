"""Fixed historical RiverBench timing wire verifier, pure only.
No corpus retrieval, generated native execution, clocks, or authority."""
import hashlib,struct
ROWS=(82424,9993,9993,9,2880,2722)
WARM=(4,16,16,256,16,16)
TIMED=(16,64,64,32768,128,128)
BAGS=("961e74bbe295047761a59df8a1fe5776dff04054f4295d18f67ec9f810187317","2eaf323db729ea8d4bfb28e2ba2976ada98095454e2d83588df0c3d8774c366a","b3d225a7c96e4d9b12ce1ec47b2ef9053f4aed56aab9875fa1afa6c4a805531c","f3093fb933c4d6c8258a319170a0111d4201bc6d380278716644eeeca3ca675a","c05d7ad85b8dbe15b9e816c73083d3bc40b74ed17776ca65391fbb00c8ba81d5","2bb53c7de3969c9c79603d969abc0cf63d140f24df02c1b2e6332ee2f952d1d2")
PREFIX=b'TB_DB_CORPUS_READY_V1\nTB_DB_CORPUS_DIGEST_COMPLETE_V1\nTB_DB_CORPUS_CLOSED_V1\n'
COUNT=b'TB_RIVERBENCH_COUNT_V1 "82424"^^<http://www.w3.org/2001/XMLSchema#integer>\n'
CORRECT=b'TB_RIVERBENCH_TYPED_CORRECTNESS_PASS_V1 count=82424\n'
TERMINAL=b'TB_RIVERBENCH_TYPED_TIMING_COMPLETE_V1\n'
PREFIX_BYTES=432526
TIMING_BYTES=265918
OUT_BYTES=698483
MIN_NS=100_000_000
CAP=1024*1024
def need(x,msg):
    if not x:raise ValueError(msg)
def canonical_digest(n,calls):
    row=b''.join(struct.pack('<I',i) for i in range(n));h=hashlib.sha256()
    for _ in range(calls):h.update(row)
    return h.digest()
def verify(raw,err):
    need(type(raw) is bytes and len(raw)==OUT_BYTES<=CAP and err==b'','exact bounded complete stdout and empty stderr')
    i=0
    def take(n):
        nonlocal i
        need(type(n) is int and 0<=n<=len(raw)-i,'bounded exact frame');b=raw[i:i+n];i+=n;return b
    def word(n):return int.from_bytes(take(n),'little')
    need(take(len(PREFIX))==PREFIX and take(8)==b'TBRVORD1' and word(2)==6,'exact granted native correctness frames')
    orders=[]
    for k,n in enumerate(ROWS):
        need(word(2)==k and word(4)==n and take(32).hex()==BAGS[k],'exact typed class and bag')
        stream=take(4*n);values=struct.unpack('<'+'I'*n,stream)
        need(sorted(values)==list(range(n)),'every native preflight occurrence ordinal exactly once')
        orders.append(hashlib.sha256(stream).hexdigest())
    need(take(len(COUNT))==COUNT and take(len(CORRECT))==CORRECT and i==PREFIX_BYTES,'exact typed integer scalar and full preflight')
    need(take(8)==b'TBRVTIM1' and word(2)==6,'exact fixed timing header')
    classes=[]
    for k,(n,w,t) in enumerate(zip(ROWS,WARM,TIMED)):
        need(word(2)==k and word(4)==n and word(4)==w and word(4)==t,'exact fixed class/counts')
        api,wall=word(8),word(8)
        need(take(32)==canonical_digest(n,w) and take(32)==canonical_digest(n,t),'exact warm and timed complete canonical per-call occurrence digests')
        samples=struct.unpack('<'+'Q'*t,take(t*8))
        need(all(v>0 for v in samples) and sum(samples)==api and api<=wall,'positive samples, exact API sum and whole-class clock nesting')
        classes.append({'id':k,'rows_per_call':n,'warmups':w,'timed':t,'api_ns':api,'wall_ns':wall,'adequate':api>=MIN_NS and wall>=MIN_NS,'api_samples_ns':list(samples),'preflight_ordinal_sha256':orders[k]})
    need(i==PREFIX_BYTES+TIMING_BYTES and take(len(TERMINAL))==TERMINAL and i==len(raw),'exact timing completion and actual EOF')
    need(sum(TIMED)==33168 and sum(WARM)==324 and sum(n*t for n,t in zip(ROWS,TIMED))==3609856 and sum(n*w for n,w in zip(ROWS,WARM))==741408,'fixed entire arm closure')
    return {'classes':classes,'preflight_typed_rows':108021,'scalar_count':82424,'all_classes_adequate':all(r['adequate'] for r in classes),'performance_claim':False}
def synthetic():
    # Pure fixture wire only. No actual DB, timings, or claimed performance.
    b=bytearray(PREFIX+b'TBRVORD1'+struct.pack('<H',6))
    for k,n in enumerate(ROWS):b+=struct.pack('<HI',k,n)+bytes.fromhex(BAGS[k])+b''.join(struct.pack('<I',i) for i in range(n))
    b+=COUNT+CORRECT
    need(len(b)==PREFIX_BYTES,'pure prefix closure')
    b+=b'TBRVTIM1'+struct.pack('<H',6)
    for k,(n,w,t) in enumerate(zip(ROWS,WARM,TIMED)):
        b+=struct.pack('<HIIIQQ',k,n,w,t,t,t)+canonical_digest(n,w)+canonical_digest(n,t)+struct.pack('<'+'Q'*t,*([1]*t))
    return bytes(b+TERMINAL)
def selftest():
    x=synthetic();r=verify(x,b'')
    need(not r['all_classes_adequate'] and not r['performance_claim'] and all(not k['adequate'] for k in r['classes']),'inadequate is retained, no ratio or retime')
    def changed(p,v):return x[:p]+bytes([v])+x[p+1:]
    samples_start=PREFIX_BYTES+10+94
    bad=[x[:-1],x+b'X',changed(len(PREFIX)+8,5),changed(len(PREFIX)+10+6,0),changed(PREFIX_BYTES+10+2,0),changed(PREFIX_BYTES+10+2+4+4,0),changed(samples_start,0)]
    # A repeated preflight ordinal, not just bad count.
    p=len(PREFIX)+10+38;bad.append(x[:p+4]+x[p:p+4]+x[p+8:])
    # Wrong typed warmup digest, otherwise complete frame.
    p=PREFIX_BYTES+10+30;bad.append(changed(p,x[p]^1))
    for b in bad:
        try:verify(b,b'')
        except ValueError:continue
        raise AssertionError('pure mutant accepted')
    try:verify(x,b'x')
    except ValueError:pass
    else:raise AssertionError('nonempty stderr accepted')
    print('pure fixed timing wire closure exact 698483 bytes; 10 rejects; all inadequate retained; no native/time')
if __name__=='__main__':selftest()
