#!/usr/bin/env python3
"""TLBC fixed correctness receipts only. No benchmark, no product invocation."""
import collections, pathlib, re, sys
CAP=65536
def req(x,why='invalid'):
    if not x: raise ValueError(why)
def d(before,after,n,roots=0): return (1,before,after,n,after*n,roots)
z=(0,)*6
a,b,c=('<urn:'+i+'>' for i in 'abc')
v=lambda x: '"'+x+'"^^<http://www.w3.org/2001/XMLSchema#integer>'
allrows=[(a,)]*4+[(b,)]*4+[(c,)]*4
spec=[
 ([(a,)]*4,d(4,4,12),d(4,2,12,1)),
 ([(a,)]*4+[(c,)]*4,d(4,4,12),d(4,2,12,1)),
 ([(a,)]*4,d(4,4,12),d(4,2,12,1)),
 ([(a,v('02'))]*4,d(4,4,12),d(4,2,12,1)),
 ([(a,a)]*4,d(4,4,12),d(4,2,12,1)),
 ([(a,'')]*4,d(4,4,12),d(4,4,12)),
 (allrows,d(4,4,12),d(4,4,12,1)),
 ([(a,'<urn:d>')]*2+[(a,'<urn:e>')]*2,d(4,4,12),d(4,4,12,1)),
 ([(a,)],d(4,4,12),d(4,4,12)),
 ([(a,)]*4,d(4,4,12),d(4,4,12)),
 ([(a,)]*4,d(4,4,12),d(4,4,12)),
 ([(a,)]*4,d(4,4,12),d(4,4,12)),
 ([],z,z),
 (None,d(4,4,1),d(4,1,1,1)),
 (None,d(4,4,1),d(4,1,1,1)),
 ([],d(3,3,0),d(3,1,0,1)),
 (allrows,d(4,4,12),d(4,1,12,1)),
 ([(a,)]*4,d(3,3,4),d(3,3,4,1)),
 ([(a,v('02'))]*4,d(3,3,4),d(3,1,4,1)),
 ([],z,z),
 ([],d(4,4,12),d(4,4,12)),
 (allrows,z,z),
 ([('_:shared',)],d(4,4,1),d(4,1,1,1)),
]
def num(s):
    req(re.fullmatch(r'0|[1-9][0-9]*',s) is not None,'noncanonical int')
    req(len(s)<=20 and int(s)<=2**64-1,'integer bounds')
    return int(s)
def accept(raw,on):
    req(len(raw)<=CAP and raw.endswith(b'\n'),'raw size/terminal LF')
    text=raw.decode('ascii')
    lines=text[:-1].split('\n');req(len(lines)==len(spec),'roster')
    results=[]
    for i,(line,(want,off,yes)) in enumerate(zip(lines,spec),1):
        fields=line.split(' |'); head=fields[0].split(' ')
        req(len(head)==8 and num(head[0])==i,'header')
        n=num(head[1]); req(n==len(fields)-1,'row count')
        req(tuple(map(num,head[2:]))==(yes if on else off),'actual route counters')
        rows=[]
        for f in fields[1:]:
            cells=f.split(':');w=num(cells[0]);req(len(cells)==1+2*w,'row width')
            row=[]
            for q,h in zip(cells[1::2],cells[2::2]):
                req(re.fullmatch(r'[0-9a-f]*',h) is not None and len(h)==2*num(q),'lexical hex')
                row.append(bytes.fromhex(h).decode('utf-8'))
            rows.append(tuple(row))
        if want is None: req(len(rows)==1 and rows[0] in allrows,'termination row')
        else: req(collections.Counter(rows)==collections.Counter(want),'exact lexical bag')
        results.append(rows)
    return results
def pair(off,on):
    req(accept(off,False)==accept(on,True),'exact ordered pair')
if __name__=='__main__':
    req(len(sys.argv)==3,'usage: receiver.py OFF ON')
    # stat before bounded read; guard separately pins regular non-link files.
    blobs=[]
    for fn in sys.argv[1:]:
        p=pathlib.Path(fn);req(p.is_file() and not p.is_symlink() and p.stat().st_size<=CAP,'input')
        with p.open('rb') as f: blobs.append(f.read(CAP+1))
    pair(*blobs)
    print('TLBC exact paired lexical/counter scope PASS: 23 cases x 2 roles')
