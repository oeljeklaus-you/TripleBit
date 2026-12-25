import collections,json,math,statistics,sys
from pathlib import Path
obs=[json.loads(l) for l in Path(sys.argv[1]).open()]
g=collections.defaultdict(list)
for x in obs:
    if x["kind"]=="timing":g[x["items"],x["round"],x["shape"]].append(x)
def p95(v):return sorted(v)[math.ceil(len(v)*.95)-1]
print("|Triples|Order|Query|Baseline p50/p95 ms|Candidate p50/p95 ms|p50 / p95 decrease|Response bytes|")
print("|---:|---:|---|---:|---:|---:|---:|")
for (n,r,q),xs in g.items():
    a,b=([x["wire_ns"][k]/1e6 for x in xs] for k in ("old","new"))
    m0,m1=statistics.median(a),statistics.median(b)
    h0,h1=p95(a),p95(b)
    print(f"|{n*9//2:,}|{r}|{q}|{m0:.3f}/{h0:.3f}|{m1:.3f}/{h1:.3f}|{100*(1-m1/m0):+.1f}% / {100*(1-h1/h0):+.1f}%|{xs[0]['bytes']:,}|")
print(f"Measured HTTP calls: {sum(len(v)*2 for v in g.values())}; checked including warmups: {sum(x['calls'] for x in obs if x['kind']=='fixture')}",file=sys.stderr)
