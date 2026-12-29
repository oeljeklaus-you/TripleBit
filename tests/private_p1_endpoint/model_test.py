from collections import Counter
from bisect import bisect_left
N=8192;CAP=1024;BLOCK=1024
base={(i,i) for i in range(N)}
rows=set(base)
root=Counter(o for _,o in rows);overlay={}
def effective(o):return overlay.get(o,root.get(o,0))
def swapped(s,o,new):
 global root,overlay
 assert (s,o) in rows and (s,new) not in rows and o!=new
 a,b=effective(o),effective(new);assert a>0
 updates=dict(overlay)
 for k,value in ((o,a-1),(new,b+1)):
  if value==root.get(k,0):updates.pop(k,None)
  else:updates[k]=value
 rows.remove((s,o));rows.add((s,new))
 if len(updates)>CAP:
  root=Counter(o for _,o in rows);overlay={};return False
 overlay=updates;return True
for j in range(512):
 s=2*((31*j)%4096)
 assert swapped(s,s,s+1)
assert len(overlay)==1024
s=2*((31*512)%4096);assert not swapped(s,s,s+1)
assert not overlay
assert all(root.get(k,0)==v for k,v in Counter(o for _,o in rows).items())
assert Counter(s for s,_ in rows)==Counter(s for s,_ in base)
s=2*((31*513)%4096);assert swapped(s,s,s+1)
assert len(overlay)==2 and effective(s)==0 and effective(s+1)==2
assert swapped(s,s+1,s);assert not overlay
truth=Counter(o for _,o in rows);assert all(effective(o)==truth[o] for o in range(N))
def rewrite(sorted_pairs,old,new):
 if old==new or old not in sorted_pairs or new in sorted_pairs:return None
 i=bisect_left(sorted_pairs,old);j=i//BLOCK;l=j*BLOCK;h=min(len(sorted_pairs),(j+1)*BLOCK)
 local=sorted(sorted_pairs[l:i]+sorted_pairs[i+1:h]+[new])
 if len(local)!=h-l or len(set(local))!=len(local):return None
 if (l and not sorted_pairs[l-1]<local[0]) or (h<len(sorted_pairs) and not local[-1]<sorted_pairs[h]):return None
 out=sorted_pairs[:l]+local+sorted_pairs[h:]
 assert out==sorted(set(sorted_pairs)-{old}|{new})
 return out
so=sorted(base);os=sorted((o,s) for s,o in base)
for j in range(272):
 t=2*((31*j)%4096);a=rewrite(so,(t,t),(t,t+1));b=rewrite(os,(t,t),(t+1,t))
 assert a is not None and b is not None
 so,os=a,b
assert set(so)=={(s,o) for o,s in os}
assert rewrite(sorted(base),(1023,1023),(2048,1023)) is None
assert rewrite(sorted(base),(0,0),(0,0)) is None
print("PASS model only: 1024 override boundary, 513th swap fallback, inverse cleanup, 272 conceptual same-cardinality two-direction block swaps, cross-block/noop rejection; not C++ admission or timing")
