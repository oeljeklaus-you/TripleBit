"""Independent legacy v5 snapshot parser, CRC-32 and fixed cross-build exact byte gate."""
import hashlib,json,pathlib,struct,sys,zlib
WIDTHS=(5,1,4,6,3,3)
FOOTER=(2+2*len(WIDTHS))*8+4+8
LIMIT=16*1024*1024
def need(x,reason):
    if not x:raise ValueError(reason)
def sha(x):return hashlib.sha256(x).hexdigest()
def crc(x):return zlib.crc32(x)&0xffffffff
def u32(b,i):return struct.unpack_from('<I',b,i)[0]
def row(b,offset,width):
    n=width*8;data=b[offset:offset+n];need(len(data)==n and offset+n+4<=len(b),'record bounds')
    need(crc(data)==u32(b,offset+n),'record CRC-32')
    return struct.unpack('<'+'Q'*width,data)
def role_id(raw,i,role):
    n=0;s=0;start=i;last=0
    while i<len(raw) and raw[i]&128==role:
        need(i-start<5,'ID width');last=raw[i]&127;n|=last<<s;s+=7;i+=1
    need(i>start and (i-start==1 or last!=0),'canonical role ID')
    return n,i
def block(raw,count,rev,lo,hi):
    pairs=[];i=0;role=128 if rev else 0;restarts=[]
    for j in range(count):
        if j%8==0:restarts.append(i)
        k,i=role_id(raw,i,role);z,i=role_id(raw,i,role^128)
        v=k-(z//2)-1 if z&1 else k+z//2
        need(0<k<=0xffffffff and 0<v<=0xffffffff and z<=2*0xffffffff,'legacy absolute key and delta range')
        pairs.append((k,v))
    need(i==len(raw) and pairs[0][0]==lo and pairs[-1][0]==hi and all(a<b for a,b in zip(pairs,pairs[1:])),'exact block rows, bounds, EOF')
    return pairs,restarts
def parse(path):
    need(path.is_file() and not path.is_symlink() and 0<path.stat().st_size<=LIMIT,'bounded snapshot file')
    b=path.read_bytes();need(b[:10]==b'TRIPLEBIT\x05' and b[-8:]==b'TBDISK04','legacy v5 format, no new persisted mode')
    ident=row(b,10,3);off=len(b)-FOOTER;f=row(b,off,14);base=f[0]
    need(f[1]==10024 and 38<base<=off and crc(b[:base-4])==u32(b,base-4),'exact whole legacy base CRC-32')
    allrows=[];cur=base
    for j,w in enumerate(WIDTHS):
        start,n=f[2+2*j:4+2*j];step=w*8+4
        need(start==cur and start+n*step<=off,'exact section offsets/counts')
        allrows.append([row(b,start+i*step,w) for i in range(n)]);cur=start+n*step
    need(cur==off and len(allrows[2])==2,'exact footer and two predicates')
    buckets,chunks=allrows[2],allrows[3]
    seen=[];target=[];target_pointer=None
    for j,(p,n,so,os) in enumerate(buckets):
        end=buckets[j+1][2] if j+1<len(buckets) else len(chunks)
        need(n in (9000,1024) and so<os<end and so==(seen[-1] if seen else 0),'exact bucket chunk ranges')
        both=[]
        for rev,left,right in ((False,so,os),(True,os,end)):
            pairs=[]
            for lo,hi,pos,ln,cs,count in chunks[left:right]:
                need(42<=pos and 0<ln<=10240 and pos+ln<=base-4 and u32(b,pos-4)==ln and 0<count<=1024,'chunk bounds and raw length')
                raw=b[pos:pos+ln];need(crc(raw)==cs,'exact chunk CRC-32')
                blockpairs,restarts=block(raw,count,rev,lo,hi);pairs.extend(blockpairs)
                if n==1024:
                    need(count==1024 and lo>=16384 and len(restarts)==128 and any(v<k for k,v in blockpairs),'high absolute target key, both-role negative delta, restart-edge rows')
                    need(blockpairs[0][0]!=0 and all(restarts[i]<restarts[i+1] for i in range(len(restarts)-1)),'no illicit zero-relative key or malformed restart')
                    target.append(dict(role='OS' if rev else 'SO',rows=count,key_min=lo,key_max=hi,bytes=ln,crc=cs,sha256=sha(raw),negative_delta=sum(v<k for k,v in blockpairs),restart_edges={str(i):blockpairs[i] for i in (0,7,8,15,16,1023)}))
                    if target_pointer is None:target_pointer=pos
            need(len(pairs)==n and all(a<b for a,b in zip(pairs,pairs[1:])),'exact sorted whole direction')
            both.append(pairs)
        need(both[0]==sorted((v,k) for k,v in both[1]),'exact SO/OS semantic equality')
        seen.append(end)
    need(len(target)==2 and target_pointer is not None,'both high target blocks present')
    # Every original byte is compared except the identity triple+its CRC
    # and the base CRC which necessarily incorporates identity; all four
    # checksums above are independently verified before exclusion.
    norm=b[:10]+b[38:base-4]+b[base:]
    return b,norm,dict(bytes=len(b),base_end=base,identity=ident,normalized_sha256=sha(norm),raw_sha256=sha(b),target=target),target_pointer
def main():
    need(len(sys.argv)==5,'OFF file, ON file, new corruption files')
    a,an,ar,ap=parse(pathlib.Path(sys.argv[1]));b,bn,br,bp=parse(pathlib.Path(sys.argv[2]))
    need(an==bn and ar['target']==br['target'] and len(a)==len(b),'all nonidentity raw payload/index/footer bytes exact between build modes')
    for name,index in ((sys.argv[3],bp),(sys.argv[4],br['base_end']-4)):
        p=pathlib.Path(name);need(not p.exists(),'fresh corrupted control');bad=bytearray(b);bad[index]^=1;p.write_bytes(bad)
        try:parse(p)
        except ValueError:pass
        else:raise ValueError('corrupt legacy snapshot accepted')
    print(json.dumps(dict(kind='bkr-cross-build-exact-legacy-raw',off=ar,on=br,normalized_equal=True,corruptions_rejected=2,scope='correctness only, not timing'),sort_keys=True))
if __name__=='__main__':main()
