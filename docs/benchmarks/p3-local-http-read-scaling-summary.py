import collections,json,math,statistics,sys
from pathlib import Path
obs=[json.loads(l) for l in Path(sys.argv[1]).open()]
groups=collections.defaultdict(list); runs=[]
for x in obs:
 if x["kind"]=="sample":groups[x["round"],x["workers"],x["clients"],x["queue"]].append(x)
 if x["kind"]=="run":runs.append(x)
def pct(xs):return sorted(xs)[math.ceil(len(xs)*.95)-1]
def both(xs):
 return f"{statistics.median(xs):.2f}/{pct(xs):.2f}" if xs else "—"
def parse_metrics(text):
 return {k:float(v) for line in text.splitlines() if line and not line.startswith("#") for k,v in [line.rsplit(" ",1)]}
def metric_delta(x,stage):
 a,b=(parse_metrics(x[f"metrics_{k}"]) for k in ("before","after"))
 prefix=f"triplebit_protocol_worker_{stage}_seconds"
 key=lambda suffix:f'{prefix}_{suffix}{{operation="read"}}'
 count=int(b[key("count")]-a[key("count")])
 mean=1000*(b[key("sum")]-a[key("sum")])/count if count else 0
 bound="—"
 if count:
  for limit in ("0.001","0.005","0.025","0.1","0.5","1","5","30","+Inf"):
   bucket=f'{prefix}_bucket{{operation="read",le="{limit}"}}'
   if b[bucket]-a[bucket]>=math.ceil(.95*count):
    bound=f"≤{1000*float(limit):g}" if limit!="+Inf" else ">30000"
    break
 return count,mean,bound
def mib(x):return x/1024**2
print("|Round|Workers|Clients|Queue|OK/attempts|Busy/other|Completed QPS|Mix p50/p95 ms|Mean queue / p95 bucket bound ms|Mean worker duration ms|Sampled sum RSS MiB|Observed children|")
print("|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
for r in runs:
 key=r["round"],r["workers"],r["clients"],r["queue"]
 xs=groups[key]
 ok=[x for x in xs if x["status"]==200];busy=sum((x["status"],x["code"])==(503,"busy") for x in xs)
 other=len(xs)-len(ok)-busy
 count,queue,bound=metric_delta(r,"queue"); _,duration,_=metric_delta(r,"duration")
 rss=r["rss"]
 print(f"|{key[0]}|{key[1]}|{key[2]}|{key[3]}|{len(ok)}/{len(xs)}|{busy}/{other}|{len(ok)/(r['wall_ns']/1e9):.1f}|"
       f"{both([x['wire_ns']/1e6 for x in ok])}|{queue:.2f}/{bound}|{duration:.2f}|"
       f"{mib(rss.get('peak_total_rss_sum',0)):.1f}|{rss.get('peak_native_children','—')}|")
print("\nPer-shape successful HTTP wire p50/p95 (ms), fixed mix:")
print("|Round|Workers|Clients|Queue|Point|Properties|Three-hop|Numeric42|Category pair|Group count|")
print("|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
shapes=("point","properties","three_hop","numeric_42","category_pair","group_count")
for r in runs:
 key=r["round"],r["workers"],r["clients"],r["queue"]
 xs=groups[key]; vs=[both([x["wire_ns"]/1e6 for x in xs if x["shape"]==shape and x["status"]==200]) for shape in shapes]
 print("|"+"|".join([*(str(x) for x in key),*vs])+"|")
print("\nRaw verification counts:")
print('measured attempts',sum(len(v) for v in groups.values()),'success',sum(r['success'] for r in runs),
      'busy',sum((x['status'],x['code'])==(503,'busy') for xs in groups.values() for x in xs),
      'other',sum(x['status']!=200 and (x['status'],x['code'])!=(503,'busy') for xs in groups.values() for x in xs),
      'warm/count',sum(r['warm_count'] for r in runs), 'byte equal',
      sum(x.get('bytes_equal',False) for xs in groups.values() for x in xs))
