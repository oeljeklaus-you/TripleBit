import collections,json,math,statistics,sys
from pathlib import Path
obs=[json.loads(l) for l in Path(sys.argv[1]).open()]
g=collections.defaultdict(list)
for x in obs:
    if x["kind"]=="timing":g[x["items"],x["round"],x["shape"]].append(x)
def p95(v):return sorted(v)[math.ceil(len(v)*.95)-1]
def both(v):return statistics.median(v),p95(v)
def fmt(m):return f"{m[0]:.3f}/{m[1]:.3f}"
def ratio(a,b):return "/".join(f"{100*(1-x/y):+.1f}%" for x,y in zip(a,b))
print("|Triples|Order|Control|Old HTTP p50/p95 ms|Same candidate Q HTTP p50/p95|Candidate J HTTP p50/p95|J vs old median/p95 change|J vs same Q change|Direct Q p50/p95|Direct J p50/p95|Paired J−Q median HTTP / direct ms|Raw TSV bytes|")
print("|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
for (n,r,q),xs in g.items():
    values={key:[x["wire_ns"][key]/1e6 for x in xs] for key in
            ("old_http","new_q_http","new_j_http","direct_q","direct_j")}
    m={k:both(v) for k,v in values.items()}
    diffs=[statistics.median([x["wire_ns"][j]/1e6-x["wire_ns"][i]/1e6 for x in xs])
           for i,j in (("new_q_http","new_j_http"),("direct_q","direct_j"))]
    print(f"|{n*9//2:,}|{r}|{q}|{fmt(m['old_http'])}|{fmt(m['new_q_http'])}|{fmt(m['new_j_http'])}|"
          f"{ratio(m['new_j_http'],m['old_http'])}|{ratio(m['new_j_http'],m['new_q_http'])}|"
          f"{fmt(m['direct_q'])}|{fmt(m['direct_j'])}|{diffs[0]:+.3f}/{diffs[1]:+.3f}|{xs[0]['raw_bytes']:,}|")
print(f"Measured total calls: {sum(len(v)*5 for v in g.values())}; verified including warmups: {sum(x['calls'] for x in obs if x['kind']=='fixture')}",file=sys.stderr)
