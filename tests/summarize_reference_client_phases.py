"""Exact same-request client-clock analysis; no subtraction of unrelated medians."""
import json,statistics,math,sys
from collections import defaultdict,Counter
rows=[json.loads(x) for x in open(sys.argv[1])]
assert rows[-1]["kind"]=="final" and rows[-1]["exact_samples"]==800
cells=defaultdict(list)
for x in rows:
    if x["kind"]=="sample" and not x["warm"]:cells[x["shape"],x["order"],x["engine"]].append(x)
assert len(cells)==16 and all(len(v)==50 for v in cells.values())
def span(x,a,b):return x["clocks"][b]-x["clocks"][a]
def quantile(vals,p):return sorted(vals)[math.ceil(len(vals)*p)-1]
def stats(vals):return "/".join(f"{z/1e6:.3f}" for z in (statistics.median(vals),quantile(vals,.95)))
print("|Shape|Order|Engine|Wire p50/p95 (ms)|Total decode p50/p95|Connect median ms|Send→first recv|First→header parsed|Header parsed→body|Body→EOF|EOF→JSON decoded|")
print("|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|")
for key,v in sorted(cells.items()):
    med=lambda a,b:f"{statistics.median(span(x,a,b) for x in v)/1e6:.3f}"
    fields=[str(k) for k in key]+[stats([span(x,"start","body_complete") for x in v]),stats([span(x,"start","json_decoded") for x in v])]
    fields += [med(a,b) for a,b in [("connect_start","connect_end"),("send_end","first_recv_end"),("first_recv_end","header_parse_done"),("header_parse_done","body_complete"),("body_complete","eof"),("eof","json_decoded")]]
    print("|"+"|".join(fields)+"|")
print("\n|Shape|Order|Engine|Start→send end|Send→first recv|First→header parsed|Header→body|Body→EOF|EOF→JSON decoded|")
print("|---|---:|---|---:|---:|---:|---:|---:|---:|")
for key,v in sorted(cells.items()):
    edges=["start","send_end","first_recv_end","header_parse_done","body_complete","eof","json_decoded"]
    ratios=[f"{statistics.median(100*span(x,a,b)/span(x,'start','json_decoded') for x in v):.2f}%" for a,b in zip(edges,edges[1:])]
    print("|"+"|".join([*(str(k) for k in key),*ratios])+"|")
print("\n|Shape|Order|Engine|Framing (counts)|Body bytes (range)|Response wire bytes (range)|Recv calls incl EOF (range)|")
print("|---|---:|---|---|---:|---:|---:|")
for key,v in sorted(cells.items()):
    fields=[str(k) for k in key]+[str(dict(Counter(x["framing"] for x in v)))]
    fields += [f"{min(x[k] for x in v)}–{max(x[k] for x in v)}" for k in ("body_bytes","response_wire_bytes","recv_count")]
    print("|"+"|".join(fields)+"|")
