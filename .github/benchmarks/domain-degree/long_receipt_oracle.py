"""Exact synthetic longer interleaved receipt parser; no DB or native runtime."""
import hashlib,json,re,math
from base_oracle import expected
ROUNDS=256
BLOCK=(32,32,16,128,16,16)
TOTAL=ROUNDS*sum(BLOCK)
WARM=64
PATS=(3,3,3,3,3,4)
# Class5, known opposite B2 and A128, is now coalesced by the paired
# DCC path: the p SO block has 136 rows with key bounds 1..133.
# OFF: B's two OS probes cost 35+39 decoded bytes; A's 128 SO probes
# cost 6504. ON: B needs no cursor; 126 interior A keys share one
# range open (52 seek + 332 sequential bytes) and two boundary probes
# cost 16+65 bytes. Exact component counts derived from the fixture's
# lexical dictionary insertion order, zigzag ID encoding, restart 8,
# source-pinned block_rows=1024 and actual seek/range counter rules.
OPENS={'off':(128,128,1,128,128,130),'on':(0,0,1,128,128,3)}
CLASS5_TARGET_BYTES={'off':6578,'on':465}
assert TOTAL==61440

def uint(s,max_):
    if re.fullmatch(r'0|[1-9][0-9]*',s) is None or len(s)>20:raise ValueError("canonical numeric field")
    n=int(s)
    if n>max_:raise ValueError("bounded numeric")
    return n

def quantile(a,k):return sorted(a)[math.ceil(k*len(a))-1]
def parse(raw,mode):
    if mode not in OPENS:raise ValueError("mode")
    if len(raw)>1048576 or not raw.endswith(b'\n') or any(c<32 and c!=10 or c>126 for c in raw):raise ValueError("raw byte cap")
    lines=raw.decode('ascii').split('\n')[:-1]
    if len(lines)!=2+6+sum(PATS)+ROUNDS*6+1 or lines[:2]!=['B1_WORKLOAD_READY_V1','DEGREE LONG V1']:raise ValueError("exact receipt inventory")
    i=2;_,want=expected();profiles=[];samples=[[] for _ in range(6)];blocks=[[] for _ in range(6)]
    for c,(n,h,bag_hash) in enumerate(want):
        if lines[i]!=f'CLASS {c} {n} {h} {WARM} {ROUNDS*BLOCK[c]} {PATS[c]}':raise ValueError("exact class identity")
        i+=1;prof=[]
        for p in range(PATS[c]):
            x=lines[i].split(' ');i+=1
            if len(x)!=5 or x[:3]!=['P',str(c),str(p)]:raise ValueError("canonical complete per-pattern profile")
            prof.append({'opens':uint(x[3],2**64-1),'decoded_bytes':uint(x[4],2**64-1)})
        if prof[2]['opens']!=OPENS[mode][c]:raise ValueError("exact paired expected target opens")
        if c==5 and prof[2]['decoded_bytes']!=CLASS5_TARGET_BYTES[mode]:raise ValueError("exact source-derived class5 target bytes")
        profiles.append(prof)
    for r in range(ROUNDS):
        for step in range(6):
            c=(r+step)%6;k=BLOCK[c];n,h,_=want[c]
            row=lines[i].split(' ');i+=1
            if len(row)!=7+k or row[:7]!=['B',str(r),str(c),str(r*k),str(k),str(n),str(h)]:raise ValueError("exact rotated block, count, frame identity")
            if len(samples[c])!=r*k:raise ValueError("exact per-class sequence")
            ns=[uint(x,999999999) for x in row[7:]]
            if min(ns)==0:raise ValueError("positive sample duration")
            samples[c].extend(ns)
            blocks[c].append({'round':r,'p50_ns':quantile(ns,.5),'p95_ns':quantile(ns,.95),'sum_ns':sum(ns)})
    out=[]
    for c,a in enumerate(samples):
        n,h,b=want[c]
        if len(a)!=ROUNDS*BLOCK[c]:raise ValueError("exact per-class samples")
        out.append({'class':c,'rows_per_query':n,'fnv64':h,'bag_sha256':b,'profile':profiles[c],
                    'samples':len(a),'warmups':WARM,'p50_ns':quantile(a,.5),'p95_ns':quantile(a,.95),'p99_ns':quantile(a,.99),
                    'min_ns':min(a),'max_ns':max(a),'sum_timed_ns':sum(a),'timed_qps':len(a)*1e9/sum(a),'blocks':blocks[c]})
    last=lines[i].split(' ')
    if len(last)!=4 or last[:3]!=['DONE','6',str(TOTAL)]:raise ValueError("done receipt")
    wall=uint(last[3],180_000_000_000-1);total=sum(x['sum_timed_ns'] for x in out)
    if not total<=wall:raise ValueError("wall covers all exact sample time")
    return {'mode':mode,'raw_sha256':hashlib.sha256(raw).hexdigest(),'body_wall_ns':wall,'classes':out,'timed_qps':TOTAL*1e9/total}

def synthetic(mode,max_fields=False):
    _,want=expected();lines=['B1_WORKLOAD_READY_V1','DEGREE LONG V1']
    for c,(n,h,_) in enumerate(want):
        lines.append(f'CLASS {c} {n} {h} {WARM} {ROUNDS*BLOCK[c]} {PATS[c]}')
        for p in range(PATS[c]):
            o=OPENS[mode][c] if p==2 else (2 if mode=='off' else 1)
            decoded=CLASS5_TARGET_BYTES[mode] if c==5 and p==2 else (2**64-1 if max_fields else o*12)
            lines.append(f'P {c} {p} {o} {decoded}')
    for r in range(ROUNDS):
        for step in range(6):
            c=(r+step)%6;k=BLOCK[c];n,h,_=want[c]
            ns=['999999999' if max_fields else str(27000+i+r) for i in range(k)]
            lines.append(f'B {r} {c} {r*k} {k} {n} {h} '+' '.join(ns))
    lines.append('DONE 6 61440 '+('179999999999' if max_fields else '2000000000'))
    return ('\n'.join(lines)+'\n').encode()

if __name__=='__main__':
    pos=[parse(synthetic(m),m) for m in ('off','on')]
    a=synthetic('off')
    bad=[a[:-1],a.replace(b'B 0 0 0 32 ',b'B 0 1 0 32 ',1),a.replace(b'B 0 0 0 32 ',b'B 0 0 1 32 ',1),a.replace(b'P 0 2 128 ',b'P 0 2 0 ',1),a.replace(b'P 5 2 130 6578',b'P 5 2 130 6579',1),a.replace(b'P 5 2 130 6578',b'P 5 2 129 6578',1),a.replace(b'DONE 6 61440',b'DONE 6 61439'),a.replace(b'27000 ',b'0 ',1),a.replace(b'27000 ',b'1000000000 ',1),a.replace(b'DONE 6 61440 2000000000',b'DONE 6 61440 1'),a+b'X\n',b'x'*1048577,a.replace(b'\n',b'\r\n',1)]
    for b in bad:
        try:parse(b,'off')
        except ValueError:continue
        raise AssertionError("bad receipt accepted")
    # Exact max-duration frame widths; profile opens 64-bit fields can be
    # 20 digits, at most (3+4)*20 extra compared to fixed opens proof.
    worst=max(len(synthetic('off',True)),len(synthetic('on',True)))+sum(PATS)*20
    assert worst<1048576
    print(json.dumps({'kind':'pure-long-receipt-model-not-native','rounds':ROUNDS,'exact_calls':TOTAL,'warmups':6*WARM,'per_class':[ROUNDS*x for x in BLOCK],
                      'raw_synthetic_bytes':len(a),'conservative_max_raw_bytes':worst,'positive_models':len(pos),'negative_rejections':len(bad)},sort_keys=True))
