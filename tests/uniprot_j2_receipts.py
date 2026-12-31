"""Pure exact J2 binary receipt receiver; no data/native invocation."""
import struct,hashlib
import uniprot_fixed_db_receipts as on
import uniprot_fixed_db_off_receipts as off
CAP=1<<20;MAX_NS=180_000_000_000;MISSING=(1<<64)-1;TAIL=b'TB_DB_J2_TIMING_COMPLETE_V1\n';HEADER=b'TBJ2TIME';CLASSES=((4,6990,3),(5,23811,2))
def need(x,m):
    if not x:raise ValueError(m)
def parse_plan(raw,mode,n):
    need(type(raw) is bytes and 0<len(raw)<=4096,'bound plan')
    cursor=0
    def u():
        nonlocal cursor
        need(cursor+8<=len(raw),'truncated u64')
        v=struct.unpack_from('<Q',raw,cursor)[0];cursor+=8;return v
    strategy,workers,first=u(),u(),u();pair=[u(),u(),u()]
    pair_expected=mode==1 and n==2
    need(workers==1 and (strategy==6 or (pair_expected and strategy==4)),'exact natural nonempty source strategy/worker')
    need(first==(1 if strategy==4 else MISSING),'exact indexed seed or no merge seed')
    need((pair[:2]==[1,0] and pair[2]<=28980*16488) if pair_expected else pair==[MISSING]*3,'exact source pair eligibility/order and bounded estimate, zero allowed')
    need(u()==n,'exact pattern count')
    estimates=(6990,6990,6990) if n==3 else (28980,16488)
    bucket_rows=(6991,6990,6990) if n==3 else (28980,16488)
    patterns=[]
    for k in range(n):
        rows,so,os=u(),u(),u()
        expected=estimates[k];minimum=(expected+1023)//1024;maximum=(bucket_rows[k]+1023)//1024
        object_order=(n==3 and k==0) or (n==2 and k==0 and strategy==6)
        need(rows==expected and ((so==0 and minimum<=os<=maximum) if object_order else (os==0 and minimum<=so<=maximum)),'exact independent positive row estimate and single source scan orientation/chunk bound')
        stats=[]
        for _ in range(2):
            d,p=u(),u();need((d==p==MISSING) if mode==0 else (1<=d<=91174 and 1<=p<=91174-d+1),'exact mode-specific endpoint presence and positive bounds')
            stats.append(None if d==MISSING else [d,p])
        patterns.append([rows,so,os,*stats])
    count=u();need(count==0,'exact source unwindowed natural join no operator labels')
    ops=[]
    for _ in range(count):
        nbytes=u();need(1<=nbytes<=128 and nbytes<=len(raw)-cursor,'bounded operator')
        b=raw[cursor:cursor+nbytes];cursor+=nbytes;need(all(32<=x<127 for x in b),'strict printable ASCII');ops.append(b.decode('ascii'))
    need(cursor==len(raw),'no trailing plan bytes')
    return {'strategy':strategy,'workers':workers,'first_pattern':None if first==MISSING else first,'estimated_join':None if pair[:2]==[MISSING,MISSING] else pair,'patterns':patterns,'operators':ops,'sha256':hashlib.sha256(raw).hexdigest()}
def verify(stdout,stderr,mode):
    need(type(mode) is int and mode in (0,1) and type(stdout) is bytes and type(stderr) is bytes and stderr==b'' and len(stdout)<=CAP,'exact raw mode/cap')
    base=on if mode else off
    native=base.verify(stdout[:base.STDOUT_BYTES],stderr);raw=stdout[base.STDOUT_BYTES:]
    need(0<len(raw)<=16384+len(TAIL) and raw.startswith(HEADER) and raw.endswith(TAIL),'exact J2 timing framing')
    buf=raw[:-len(TAIL)];cursor=len(HEADER)
    def u():
        nonlocal cursor
        need(cursor+8<=len(buf),'truncated timing u64')
        v=struct.unpack_from('<Q',buf,cursor)[0];cursor+=8;return v
    need(u()==1 and u()==mode,'exact revision/mode')
    build=u();need(0<build<MAX_NS and u()==2,'build point and exact classes')
    out=[]
    for expected_id,expected_count,patterns in CLASSES:
        cid,rows,warmup,n,total,wall=u(),u(),u(),u(),u(),u()
        need((cid,rows,warmup,n)==(expected_id,expected_count,16,64) and 0<total<=wall<MAX_NS,'exact fixed class and wall/API bound')
        size=u();need(0<size<=4096 and cursor+size+8*n<=len(buf),'bounded plan and samples')
        plan=parse_plan(buf[cursor:cursor+size],mode,patterns);cursor+=size
        samples=[u() for _ in range(n)]
        need(all(0<x<MAX_NS for x in samples) and sum(samples)==total,'all raw nonzero ns and exact sum')
        out.append({'id':cid,'rows':rows,'warmups':warmup,'accepted':n,'api_sum_ns':total,'direct_wall_ns':wall,'adequate':total>=100_000_000 and wall>=100_000_000,'plan':plan,'samples_ns':samples})
    need(cursor==len(buf),'exact no trailing timing payload')
    return {'mode':mode,'build_ns':build,'classes':out,'actual_count':128,'full_ordinal_correctness':native}
def model(mode):
    base=on if mode else off
    pack=lambda *a:struct.pack('<'+'Q'*len(a),*a)
    x=bytearray(base.model()+HEADER+pack(1,mode,1_000_000,2))
    for cid,rows,n in CLASSES:
        indexed=mode==1 and n==2
        pair=[1,0,0] if indexed else [MISSING]*3
        p=pack(4 if indexed else 6,1,1 if indexed else MISSING,*pair,n)
        estimates=(6990,6990,6990) if n==3 else (28980,16488)
        for k,est in enumerate(estimates):
            chunks=(est+1023)//1024;obj=(n==3 and k==0) or (n==2 and k==0 and not indexed)
            p+=pack(est,0 if obj else chunks,chunks if obj else 0,*([1,1,1,1] if mode else [MISSING]*4))
        p+=pack(0)
        x+=pack(cid,rows,16,64,128_000_000,160_000_000,len(p))+p+pack(*([2_000_000]*64))
    return bytes(x+TAIL)
def selftest():
    for mode in (0,1):
        raw=model(mode);assert verify(raw,b'',mode)['actual_count']==128
        first=(on if mode else off).STDOUT_BYTES+8+4*8
        def mutate(i,n):return raw[:i]+struct.pack('<Q',n)+raw[i+8:]
        bad=[raw[:-1],raw+b'X',mutate(first,5),mutate(first+8,1),mutate(first+16,15),mutate(first+24,63),mutate(first+32,1),mutate(first+40,1),mutate(first+48,2**64-1),mutate(first+56,9),mutate(first+64,2),mutate(first+72,100),mutate(first+56+6*8,4),mutate(first+56,0),mutate(first+56+7*8,0),mutate(first+56+9*8,0),mutate(first+56+8*8,8),mutate(first+56+2*8,0),mutate(first+56+3*8,0)]
        for v in bad:
            try:verify(v,b'',mode)
            except ValueError:pass
            else:raise AssertionError('mutation accepted')
        try:verify(raw,b'',1-mode)
        except ValueError:pass
        else:raise AssertionError('foreign mode accepted')
    print('synthetic J2 complete binary receiver 2 pass /40 reject; no native or data')
if __name__=='__main__':selftest()
