"""Private independent rank/encoding oracle and source-shape checks. No C++ execution."""
from bisect import bisect_left,bisect_right
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json,random

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
BLOCK=1024;RESTART=8
MACRO='TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION'
source=ROOT/'src/storage/snapshot.cpp'
plan=json.loads((HERE/'inputs.json').read_text())
assert sha256(source.read_bytes()).hexdigest()==plan['product_files']['src/storage/snapshot.cpp']['sha256']
# Remove only the new opt-in conditionals, preserving all other directives and
# bytes. One multiline callback signature contains identical non-macro tokens.
lines=[];depth=0
for line in source.read_text().splitlines(keepends=True):
    if depth:
        if line.startswith(('#if ','#ifdef ','#ifndef ')):depth+=1
        elif line.startswith('#endif'):depth-=1
        continue
    if line.strip()==f'#ifdef {MACRO}':depth=1;continue
    lines.append(line)
assert depth==0
off=''.join(lines).replace('        [&](const std::string&\n            , std::istream& triples, Store::Edit action) {\n','        [&](const std::string&, std::istream& triples, Store::Edit action) {\n')
assert sha256(off.encode()).hexdigest()=='4713c5dce0cd589e91f0a1a921dd8d3a7ca1c20d9068376ac01a7c90b9136082','B1 OFF exact frozen source restored'
assert source.read_text().count('next->buckets_ = base.buckets_;')==1
assert source.read_text().count('next->rebuild_postings();')==1
assert source.read_text().count('return next->apply_changes(triples, action);')==1

def blocks(rows):return [rows[i:i+BLOCK] for i in range(0,len(rows),BLOCK)]
def headers(bs,key):
    return bisect_left([b[-1][0] for b in bs],key),bisect_right([b[0][0] for b in bs],key)
def encode_row(pair,object_first):
    # Independent integer role/zigzag encoder; fixed restarts every 8 rows.
    key,value=pair;delta=value-key
    result=bytearray()
    for n,role in [(key,0x80 if object_first else 0),(2*delta if delta>=0 else -2*delta-1,0 if object_first else 0x80)]:
        while True:
            result.append((n&0x7f)|role);n>>=7
            if n==0:break
    return bytes(result)
def encode_row_block(rows,object_first):
    payload=bytearray();restarts=[]
    for i,row in enumerate(rows):
        if i%RESTART==0:restarts.append(len(payload))
        payload.extend(encode_row(row,object_first))
    return (rows[0][0],rows[-1][0],len(rows),object_first,tuple(restarts),bytes(payload))
def proposal(rows,old,new):
    if old==new or not 4096<=len(rows)<=65536:return None,'shape'
    bs=blocks(rows);lo,hi=headers(bs,old[0]);x,y=headers(bs,new[0])
    if hi-lo!=1 or y-x>1:return None,'span/absent'
    b=bs[lo];i=bisect_left(b,old);j=bisect_left(b,new)
    if i==len(b) or b[i]!=old or (j<len(b) and b[j]==new):return None,'membership'
    local=b[:i]+b[i+1:];local.insert(bisect_left(local,new),new)
    if (lo>0 and not bs[lo-1][-1]<local[0]) or (lo+1<len(bs) and not local[-1]<bs[lo+1][0]):return None,'cross rank'
    assert len(local)==len(b) and len(set(local))==len(b)
    return (lo,local),'admitted'
def oracle(rows,old,new):
    # Entire sorted graph membership/rank independently; no local boundary
    # logic copied. Check result by full set rewrite and new global rank.
    if old not in rows or new in rows or old==new:return None
    full=sorted(set(rows)-{old}|{new});assert len(full)==len(rows)
    return (bisect_left(rows,old)//BLOCK,bisect_left(full,new)//BLOCK,full)
outcomes=Counter();directions=Counter();h=sha256()
def check(rows,old,new,why):
    allout=[];truth=set(rows)
    for reverse in (False,True):
        r=sorted((o,s) for s,o in truth) if reverse else sorted(truth)
        a=old[::-1] if reverse else old;b=new[::-1] if reverse else new
        candidate,status=proposal(r,a,b);exact=oracle(r,a,b)
        old_range=headers(blocks(r),a[0]);new_range=headers(blocks(r),b[0])
        eligible=bool(exact and 4096<=len(rows)<=65536 and exact[0]==exact[1] and old_range[1]-old_range[0]==1 and new_range[1]-new_range[0]<=1)
        assert (candidate is not None)==eligible,(why,reverse,status,exact and exact[:2])
        if candidate:
            index,replacement=candidate;assert index==exact[0]
            old_blocks=blocks(r);new_blocks=old_blocks.copy();new_blocks[index]=replacement
            flatten=[pair for block in new_blocks for pair in block]
            assert flatten==exact[2]
            # Full canonical re-encode must equal an isolated block change.
            patched=[encode_row_block(v,reverse) for v in new_blocks]
            ref=[encode_row_block(v,reverse) for v in blocks(exact[2])]
            assert patched==ref
            assert all(patched[q]==encode_row_block(old_blocks[q],reverse) for q in range(len(old_blocks)) if q!=index)
            allout.append(flatten)
        else:allout.append(None)
        directions[status]+=1
    if all(v is not None for v in allout):
        assert set(allout[0])=={(s,o) for o,s in allout[1]}==truth-{old}|{new}
        # Full posting oracle: exact logical outgoing/incoming degree maps.
        expected=truth-{old}|{new}
        assert Counter(s for s,o in allout[0])==Counter(s for s,o in expected)
        assert Counter(o for s,o in allout[0])==Counter(o for s,o in expected)
        outcome='admitted'
    else:outcome='fallback'
    outcomes[(why,outcome)]+=1
    h.update(json.dumps([len(rows),old,new,why,outcome],separators=(',',':')).encode()+b'\n')
    return outcome

# Numeric IDs deliberately leave gaps. Rank boundaries include partial final
# blocks, cap edges, both directions cross independently, duplicate and absent.
for n in (1023,1024,1025,2047,2048,4095,4096,4097,8191,8192,8193,65536,65537):
    rows=[(2*i+1,2*i+1) for i in range(n)]
    positions={0,min(n-1,1022),min(n-1,1023),min(n-1,1024),min(n-1,1025),min(n-1,2047),min(n-1,2048),n-1}
    if n>=65536:positions={0,n-1}  # only exact cap edges use large oracle, no repeated work
    for i in sorted(positions):
        a=rows[i]
        # For a unique diagonal, odd IDs fit rank gaps until crossing an actual boundary.
        for b in [(a[0],a[1]+1),(a[0]+1,a[1]),(a[0]+1,a[1]+1),(a[0],rows[(i+1024)%n][1]),(rows[(i+1024)%n][0],a[1]),a,rows[(i+1)%n]]:
            check(rows,a,b,'rank/cap')
    check(rows,(0,0),(2,2),'absent')

# Equal keys spanning exact adjacent block boundaries deliberately fall back.
equal=sorted({(1,i+2) for i in range(1025)}|{(i+2,i+5000) for i in range(4096)})
assert check(equal,(1,3),(1,5000),'equal-key span')=='fallback'
# Same-key within a single block, then cross due to complete pair value.
equal2=sorted({(1,i+2) for i in range(512)}|{(i+2,i+5000) for i in range(4096)})
check(equal2,(1,3),(1,4),'existing duplicate')
check(equal2,(1,3),(1,515),'same key single block')
check(equal2,(1,3),(1,8000),'same key full pair crossing')
# Prepare mixed dense keys and random exact present-to-absent cases.
rng=random.Random(0xB1002026);mixed=sorted({(i//3+1,(31*i)%10007+1) for i in range(4353)})
for i in range(80):
    a=rng.choice(mixed);b=(a[0],max(1,a[1]+rng.choice((-3072,-4,-1,1,3,4096))))
    check(mixed,a,b,'mixed bounded random')
assert sum(v for (k,o),v in outcomes.items() if o=='admitted')>100
assert sum(v for (k,o),v in outcomes.items() if o=='fallback')>100
print('PASS exact OFF source, independent full-rank/byte/degree oracle; cases',sum(outcomes.values()),'admitted',sum(v for (k,o),v in outcomes.items() if o=='admitted'),'fallback',sum(v for (k,o),v in outcomes.items() if o=='fallback'),'direction outcomes',dict(directions),'case_sha256',h.hexdigest())
