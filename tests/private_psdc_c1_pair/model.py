"""Exact C1 synthetic pair receipts, static model only."""
import hashlib,json,re,sys
SHAPES={'small':(8,32),'single':(1,8192)}
OPS=('write','point1','point8','scan1','scan8')
EDITS=128
MARKER='SG_WORKLOAD_READY_V1'
def need(x,msg):
    if not x:raise ValueError(msg)
def sha(data):return hashlib.sha256(data).hexdigest()
def canon(x):return json.dumps(x,sort_keys=True,separators=(',',':')).encode()
def valid(shape,op):return shape in SHAPES and op in OPS and (shape=='single' or op=='write')
def seed(shape):
    p,n=SHAPES[shape];s={(i,j,j) for i in range(p) for j in range(n)}
    s.remove((p-1,n-1,n-1));s.add((p-1,n-1,0));return tuple(sorted(s))
def final_write(shape):
    s=set(seed(shape))
    for i in range(EDITS):
        p,j=(i//16,i%16) if shape=='small' else (0,i)
        a,b=(p,j,j),(p,j,j+1)
        need(a in s and b not in s,'edit');s.remove(a);s.add(b)
    return tuple(sorted(s))
def rowtext(rows):return ''.join(f'{p} {s} {o}\n' for p,s,o in rows).encode()
def bits(n):return (b'\xff'*(n//8)+(bytes([(1<<(n%8))-1]) if n%8 else b'')).hex() or '-'
def readcount(op):return 8192 if op.startswith('point') else 256
def read(shape,op,i,lookup):
    need(shape=='single' and 0<=i<readcount(op),'read scope')
    n=8192;j=(i*7)%n
    if op.startswith('point'):
        if i<4096:return 'ask',int((0,j,(j+2)%n if i%2 else j) in lookup),'-'
        if i<6144:kind='subject';count=1
        else:kind='object';count=2 if j==0 else (0 if j==n-1 else 1)
    else:kind='predicate' if i<128 else 'full';count=n
    return kind,count,bits(count)
def u64(s):
    need(bool(re.fullmatch(r'0|[1-9][0-9]{0,19}',s)),'integer token');v=int(s);need(v<2**64,'integer range');return v
def parse(data,shape,op,mode):
    need(valid(shape,op) and mode in ('off','on'),'fixed case')
    need(len(data)<=1024*1024 and data.endswith(b'\n'),'bounded exact output')
    lines=data.decode('ascii').splitlines();need(lines[0]==MARKER,'marker')
    p,n=SHAPES[shape];old=seed(shape);base=(len(old)+63)//64;warm=base+1
    h=lines[1].split(' ');need(len(h)==12 and h[:8]==['C1_V1',mode,shape,op,str(p),str(n),str(base),str(warm)],'header')
    epoch=[u64(x) for x in h[8:]];need(all(x<2**32 for x in epoch),'epoch')
    lat=[];groups={}
    if op=='write':
        count=EDITS
        for i,line in enumerate(lines[2:2+count]):
            w=line.split(' ');need(len(w)==8 and w[:3]==['W',str(i),'accepted'] and w[4:]==[str(warm+i),str(warm+i+1),'1','1'],'receipt')
            t=u64(w[3]);need(t>0,'latency');lat.append(t)
        want=[('OLD',old),('FINAL',final_write(shape))]
    else:
        count=readcount(op);lookup=set(old)
        for i,line in enumerate(lines[2:2+count]):
            w=line.split(' ');family,n_,mask=read(shape,op,i,lookup)
            need(len(w)==6 and w[:3]==['R',str(i),family] and w[4:]==[str(n_),mask],'read receipt')
            t=u64(w[3]);need(t>0,'latency');lat.append(t);groups.setdefault(family,[]).append(t)
        want=[('FINAL',old)]
    need(len(lat)==count,'all IDs')
    end=2+count
    for label,rows in want:
        for row in rows:
            need(lines[end]==label+' '+' '.join(map(str,row)),'exact actual bag')
            end+=1
    w=lines[end].split(' ');need(end+1==len(lines),'EOF')
    if op=='write':
        need(len(w)==4 and w[:2]==['PASS_WRITE',str(count)] and w[3]==str(warm+count),'write terminal')
        wall=u64(w[2]);need(sum(lat)<=wall,'write wall')
    else:
        workers=1 if op.endswith('1') else 8
        need(len(w)==4 and w[:3]==['PASS_READ',str(workers),str(count)],'read terminal')
        wall=u64(w[3]);need(max(lat)<=wall and sum(lat)<=workers*wall,'read wall')
    return dict(shape=shape,op=op,mode=mode,epoch=epoch,wall_ns=wall,latencies=lat,families=groups,ids=list(range(count)),old_sha256=sha(rowtext(old)),final_sha256=sha(rowtext(final_write(shape) if op=='write' else old)))
def mock(shape,op,mode):
    p,n=SHAPES[shape];old=seed(shape);base=(len(old)+63)//64;warm=base+1
    lines=[MARKER,f'C1_V1 {mode} {shape} {op} {p} {n} {base} {warm} 0 0 0 0']
    if op=='write':
        lines += [f'W {i} accepted 100 {warm+i} {warm+i+1} 1 1' for i in range(EDITS)]
        lines += [f'OLD {p} {s} {o}' for p,s,o in old]+[f'FINAL {p} {s} {o}' for p,s,o in final_write(shape)]
        lines += [f'PASS_WRITE {EDITS} {EDITS*100} {warm+EDITS}']
    else:
        count=readcount(op);lookup=set(old)
        for i in range(count):
            k,n_,mask=read(shape,op,i,lookup);lines.append(f'R {i} {k} 100 {n_} {mask}')
        lines += [f'FINAL {p} {s} {o}' for p,s,o in old]
        workers=1 if op.endswith('1') else 8
        lines += [f'PASS_READ {workers} {count} {count*100}']
    return ('\n'.join(lines)+'\n').encode()
def main():
    ok=bad=maxsize=maxbound=0;expected={}
    for shape in SHAPES:
        for op in OPS:
            if not valid(shape,op):continue
            for mode in ('off','on'):
                data=mock(shape,op,mode);result=parse(data,shape,op,mode);ok+=1
                maxsize=max(maxsize,len(data));maxbound=max(maxbound,len(data.replace(b' 100 ',b' 18446744073709551615 '))+100)
                for modified in (data+b'invalid\n',data.replace(MARKER.encode(),b'bad',1),data.replace(b' 100 ',b' 0 ',1),data.replace(b'FINAL 0 ',b'FINAL 99 ',1)):
                    try:parse(modified,shape,op,mode)
                    except (ValueError,IndexError):bad+=1
                    else:raise ValueError('mutation accepted')
                expected[f'{shape}:{op}']=dict(old_sha256=result['old_sha256'],final_sha256=result['final_sha256'],count=len(result['ids']),family_counts={k:len(v) for k,v in result['families'].items()})
    need(maxbound<1024*1024,'bounded uint64 output')
    print(json.dumps(dict(kind='static-model-only',valid=ok,invalid_rejected=bad,max_mock_bytes=maxsize,conservative_uint64_bound=maxbound,expected=expected),sort_keys=True,separators=(',',':')))
if __name__=='__main__':
    need(len(sys.argv)==1,'static only');main()
