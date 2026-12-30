"""Independent deterministic receipt verifier, no workload execution."""
import math, struct
READY=b'B1_WORKLOAD_READY_V1\n'
REPEATS=3072
WARMUPS=16
MASK=(1<<64)-1
def need(ok,msg):
    if not ok: raise ValueError(msg)
def expected_shape(cls):
    need(type(cls) is int and 0<=cls<12,'exact class')
    shape=cls%4 if cls<8 else (1 if cls in (8,10) else 3)
    # Construct projection independently from B candidate ID arithmetic,
    # not the C++ graph input/orientation/edge iteration code.
    if shape==0: keys=[j*1024+k for j in range(16) for k in range(128,256)]
    elif shape==1: keys=[j*1024+100+64*k for j in range(8) for k in range(8)]
    elif shape==2: keys=[j*1024+16+63*k for j in range(4) for k in range(16)]
    elif shape==3:keys=[0,*range(20,83)]
    else:raise ValueError("shape")
    if cls in (8,10): keys=[k for k in keys if k%1024!=100]
    elif cls in (9,11): keys.remove(0)
    rows=sorted(f'<urn:a{(j//2)%8}>'.encode() for j in keys if j%2==0)
    v=14695981039346656037
    for row in rows:
        for b in row+b'\0':v=((v^b)*1099511628211)&MASK
    return len(rows),v
HEADER=struct.Struct('<BHQHHQ')
SAMPLE=struct.Struct('<BHQHQ')
def parse(stdout,mode):
    need(mode in ('OFF','ON'),'mode')
    prefix=READY+f'MODE {mode} DCC_RWC_LONG_V1\n'.encode()
    done=f'DONE 12 {12*REPEATS}\n'.encode()
    exact_size=len(prefix)+12*(HEADER.size+REPEATS*SAMPLE.size)+len(done)
    need(HEADER.size==23 and SAMPLE.size==21 and type(stdout) is bytes and len(stdout)==exact_size<=1048576 and stdout.startswith(prefix) and stdout.endswith(done),'exact bounded fixed framing, prework and normal completion')
    pos=len(prefix);out=[]
    for cls in range(12):
        rows,h=expected_shape(cls)
        c,n,digest,warm,repeats,wall=HEADER.unpack_from(stdout,pos);pos+=HEADER.size
        need((c,n,digest,warm,repeats)==(cls,rows,h,WARMUPS,REPEATS) and 0<wall<180000000000,'exact independently modeled class bag, sample count and bounded wall')
        times=[]
        for seq in range(REPEATS):
            c,s,ns,n,digest=SAMPLE.unpack_from(stdout,pos);pos+=SAMPLE.size
            need((c,s,n,digest)==(cls,seq,rows,h) and 0<ns<10000000000,'exact class/order/bag, bounded sample')
            times.append(ns)
        ordered=sorted(times);total=sum(times)
        need(total<=wall,'sum of serial nonoverlapping measured API intervals bounded by class wall')
        out.append(dict(cls=cls,rows=rows,hash=h,count=REPEATS,total_ns=total,class_wall_ns=wall,
                        p50_ns=ordered[math.ceil(REPEATS*.5)-1],p95_ns=ordered[math.ceil(REPEATS*.95)-1],
                        p99_ns=ordered[math.ceil(REPEATS*.99)-1],qps=REPEATS*1e9/total,
                        enough_sampled_time=total>=100000000 and wall>=100000000))
    need(pos==len(stdout)-len(done),'exact trailing completion frame, no extra bytes')
    return out
def summarize(arms):
    need(len(arms)==4 and [a['mode'] for a in arms]==['OFF','ON','ON','OFF'],'exact ABBA')
    need(all(a['guard_pass'] is True and len(a['classes'])==12 for a in arms),'independent verified guard required')
    groups=[]
    for c in range(12):
        m=[a['classes'][c] for a in arms]
        need(all(x['cls']==c and x['count']==REPEATS and (x['rows'],x['hash'])==expected_shape(c) for x in m),'equal completed work')
        enough=all(x['enough_sampled_time'] is True for x in m)
        p=[]
        for a,b in [(m[0],m[1]),(m[3],m[2])]:
            p.append({k:100*(b[k]/a[k]-1) for k in ('p50_ns','p95_ns','p99_ns','qps')})
        groups.append({'cls':c,'adequate_duration':enough,'pairs_percent':p if enough else None,
                        'observed_per_arm':m})
    return groups
if __name__=='__main__':
    for i in range(12):print(i,expected_shape(i))
