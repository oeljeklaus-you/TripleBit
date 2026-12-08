"""Recreate the first ten million distinct SNAP patent citations in source order."""
from gzip import open as gzopen
import hashlib
import sys
from pathlib import Path
from collections import defaultdict, deque
from random import Random
root=Path(sys.argv[1]).resolve()
limit=10_000_000
edges=set()
sha=hashlib.sha256()
sample=[]
with gzopen(root/'cit-Patents.txt.gz','rb') as f,(root/'graph.nt').open('xb') as out:
 for row in f:
  if not row.strip() or row.startswith(b'#'):continue
  s,o=map(int,row.split())
  packed=(s<<32)|o
  if packed in edges:continue
  edges.add(packed)
  line=f'<urn:snap:patent:{s}> <urn:snap:patent:cites> <urn:snap:patent:{o}> .\n'.encode()
  out.write(line);sha.update(line)
  if len(edges)%211==0:sample.append((s,o))
  if len(edges)==limit:break
assert len(edges)==limit
print('edges=',len(edges),'nt_sha256=',sha.hexdigest(),flush=True)
assert sha.hexdigest()=='b76201d588c97cfb66c648171845aedd3d7feaf335571d0f505aac4cdb7aefef'
# Build outgoing lists only for sampled frontiers, via repeated bounded streaming passes.
rng=Random(412598)
rng.shuffle(sample)
seeds={s for s,_ in sample[:360]}
adj={}
frontier=seeds
for depth in range(4):
 nxt=defaultdict(list)
 for edge in edges:
  s=edge>>32
  if s in frontier:nxt[s].append(edge&0xffffffff)
 for item,neighbors in nxt.items():adj[item]=sorted(neighbors)
 frontier={n for neighbors in nxt.values() for n in neighbors if n not in adj}
 if len(frontier)>20000:frontier=set(sorted(frontier)[:20000])
# Select targets with exact shortest distance on the known forward frontier; native tests recheck distances and equality.
by_depth={d:[] for d in (2,3,4)}
for seed,_ in sample[:360]:
 if seed not in adj:continue
 levels={seed:0}; queue=deque([seed])
 while queue and len(levels)<1500:
  u=queue.popleft()
  if levels[u]==4:continue
  for v in adj.get(u,[]):
   if v not in levels:levels[v]=levels[u]+1;queue.append(v)
 for depth in by_depth:
  opts=sorted(k for k,d in levels.items() if d==depth)
  if opts and len(by_depth[depth])<36:by_depth[depth].append((seed,rng.choice(opts),depth))
with (root/'cases.tsv').open('w') as out:
 for depth,group in by_depth.items():
  for a,b,_ in group:print('found',a,b,depth,sep='\t',file=out)
 for i,(a,b) in enumerate(sample[:36]):
  print('miss',a,sample[-(i+1)][0],4,sep='\t',file=out)
print({d:len(g) for d,g in by_depth.items()},flush=True)
