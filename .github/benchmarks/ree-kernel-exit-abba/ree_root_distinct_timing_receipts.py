"""Pure fixed REE read timing receipt schema/model. No native execution here."""
import math,re,hashlib
READY=b'B1_WORKLOAD_READY_V1\n'
WARM=16
REPEATS=[8192,8192,65536,4096,128,32768,8192,32768]
COUNTS=[128,128,16,64,4097,16,16,16]
SOLUTIONS=[8192,8192,16,1024,65552,64,64,64]
NAMES=['dense-star','six-edge-tree','sparse','wide-posting','support-cap','root-leaf','cycle','repeated-edge']
def need(x,m):
    if not x:raise ValueError(m)
def fnv(rows):
    h=14695981039346656037
    for v in sorted(rows):
        for b in v.encode()+b'\0':h=((h^b)*1099511628211)&((1<<64)-1)
    return h
BAGS=[fnv([f'<urn:ree:h{i}>' for i in range(n)]) for n in COUNTS]
def number(x,maxv=2**64-1):
    need(re.fullmatch(r'0|[1-9][0-9]*',x) is not None and len(x)<=20,'canonical number')
    v=int(x);need(v<=maxv,'bounded number');return v
GROUP=256
MAX_OUTPUT=1024**2
MAX_NS=10_000_000_000
def encode_one(n):
    need(type(n) is int and 0<n<MAX_NS,'positive bounded ns')
    out=bytearray()
    while n:
        b=n&127;n>>=7;out.append(b|(128 if n else 0))
    return bytes(out)
def decode_group(raw,count):
    need(0<count<=GROUP and count<=len(raw)<=5*count,'bounded group bytes')
    out=[];pos=0
    for _ in range(count):
        start=pos;v=0
        for j in range(5):
            need(pos<len(raw),'truncated LEB128');b=raw[pos];pos+=1
            v|=(b&127)<<(7*j)
            if not b&128:break
        else:raise ValueError('nonterminating or >5 byte LEB128')
        need(0<v<MAX_NS and raw[start:pos]==encode_one(v),'canonical positive bounded LEB128')
        out.append(v)
    need(pos==len(raw),'no trailing bytes in exact group')
    return out
def verify_receipts(stdout,stderr):
    need(type(stdout) is bytes and type(stderr) is bytes and not stderr and 0<len(stdout)<=MAX_OUTPUT and stdout.startswith(READY) and stdout.endswith(b'\n'),'exact bounded source-pinned binary prework+timing capture')
    pos=len(READY);frames=1
    def line():
        nonlocal pos,frames
        end=stdout.find(b'\n',pos,min(len(stdout),pos+257));need(end>=pos and end-pos<=256,'bounded exact ASCII header')
        data=stdout[pos:end];pos=end+1;frames+=1
        need(data.isascii() and b'\r' not in data and b'\0' not in data,'strict header bytes')
        return data.decode('ascii')
    need(line()=='SCOPE REE LEB128-V1','exact isolated read scope/wire')
    classes=[]
    for i,n in enumerate(REPEATS):
        row=line().split(' ')
        need(len(row)==7 and row[0]=='CLASS' and number(row[1])==i and number(row[2])==SOLUTIONS[i] and number(row[3])==COUNTS[i] and number(row[4])==BAGS[i] and number(row[5])==WARM and number(row[6])==n,'exact class independent bag cardinality/fingerprint and warmup/repeat count')
        vals=[]
        while len(vals)<n:
            row=line().split(' ');expect=min(GROUP,n-len(vals))
            need(len(row)==5 and row[0]=='TIMES' and number(row[1])==i and number(row[2])==len(vals) and number(row[3])==expect,'exact contiguous bounded group')
            used=number(row[4],5*GROUP)
            need(expect<=used<=5*expect and pos+used<len(stdout) and stdout[pos+used:pos+used+1]==b'\n','exact payload length and delimiter')
            vals+=decode_group(stdout[pos:pos+used],expect);pos+=used+1
        s=sorted(vals);total=sum(vals)
        classes.append({'class':i,'name':NAMES[i],'logical_bag_solutions':SOLUTIONS[i],'rows':COUNTS[i],'fingerprint':BAGS[i],'samples':n,'total_api_ns':total,'sufficient_time':total>=100_000_000,'qps':n*1e9/total,'p50_ns':s[math.ceil(n*.5)-1],'p95_ns':s[math.ceil(n*.95)-1],'p99_ns':s[math.ceil(n*.99)-1]})
    need(line()==f'DONE 8 {sum(REPEATS)}' and pos==len(stdout),'exact terminal receipt/no trailing bytes')
    need(frames==3+len(REPEATS)+sum((n+GROUP-1)//GROUP for n in REPEATS),'exact logical frame count')
    return {'verified':True,'classes':classes,'timed_queries':sum(REPEATS),'stdout_sha256':hashlib.sha256(stdout).hexdigest(),'one_worker':True,'wire':'canonical-uleb128-v1','logical_receipt_frames':frames,'native_workload':'immutable eager read Store::select exact DISTINCT projection materialization; duplicate rejection and independent lexical bag-to-set for every query, no diagnostic hooks'}
def model():
    # Fixed known wire, worst-case bytes, actual per-query values remain separate.
    import random
    randomizer=random.Random(0xdec302026)
    values=[1,127,128,16383,16384,2097151,2097152,268435455,268435456,MAX_NS-1]
    values += [randomizer.randrange(1,MAX_NS) for _ in range(10000)]
    for i in range(0,len(values),GROUP):
        group=values[i:i+GROUP];raw=b''.join(encode_one(v) for v in group);need(decode_group(raw,len(group))==group,'exact round trip')
    for bad,n in [(b'\x80\x00',1),(b'\x81\x00',1),(b'\x00',1),(b'\x80'*5,1),(b'\x81',1),(b'\x01\x02',1),(b'\x01',2),(b'\xff'*4+b'\x7f',1)]:
        try:decode_group(bad,n)
        except ValueError:pass
        else:raise AssertionError('invalid LEB128 accepted')
    wire=bytearray(READY+b'SCOPE REE LEB128-V1\n')
    for i,n in enumerate(REPEATS):
        wire.extend(f'CLASS {i} {SOLUTIONS[i]} {COUNTS[i]} {BAGS[i]} {WARM} {n}\n'.encode())
        for start in range(0,n,GROUP):
            m=min(GROUP,n-start);raw=encode_one(MAX_NS-1)*m
            wire.extend(f'TIMES {i} {start} {m} {len(raw)}\n'.encode()+raw+b'\n')
    wire.extend(f'DONE 8 {sum(REPEATS)}\n'.encode())
    need(len(wire)<=MAX_OUTPUT,'complete worst-case fixed wire within unchanged output cap')
    v=verify_receipts(bytes(wire),b'');need(v['timed_queries']==sum(REPEATS) and all(c['p99_ns']==MAX_NS-1 for c in v['classes']),'exact worst-case wire')
    for bad in [bytes(wire[:-1]),bytes(wire)+b'\n',bytes(wire).replace(b'SCOPE REE LEB128-V1',b'SCOPE REE LEB128-V2',1),bytes(wire).replace(b'TIMES 0 0 256 1280\n',b'TIMES 0 1 256 1280\n',1),bytes(wire).replace(b'TIMES 0 0 256 1280\n',b'TIMES 0 0 256 1279\n',1)]:
        try:verify_receipts(bad,b'')
        except ValueError:pass
        else:raise AssertionError('invalid frame accepted')
    print('Pure exact binary REE receipt PASS; samples',sum(REPEATS),'frames',v['logical_receipt_frames'],'worst bytes',len(wire),'random canonical cases',len(values))
if __name__=='__main__':model()
