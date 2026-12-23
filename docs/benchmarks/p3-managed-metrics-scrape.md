# Cost of bounded managed metadata observation in service metrics

The managed-catalog metadata gauges prevent physical standalone
WAL zeroes from being interpreted as a managed catalog's WAL count.
The new scrape path uses one bounded native metadata probe, sharing
a slot with readiness. Measure its cost before deciding how aggressively
to scrape. Both installed service builds use the identical native core
and synthetic read-only managed catalog with 64 named graphs, one default
graph and 65 actual WAL segments. Authenticated operator and read roles
are separate; no audit or writes are enabled.

```sh
TMPDIR=/path/to/ext4 taskset -c 4-7 python tests/benchmark_managed_metrics_scrape.py \
  /path/to/triplebit /path/to/pre-metrics-installed-package \
  /path/to/managed-metrics-installed-package --graphs 64 --samples 400 --repeats 2
```

Each arm measures 400 sequential metrics scrapes, then 100 bursts of
four concurrent scrapes plus one concurrent exact ASK. Reversed arm
order; fixture file hashes identical after each arm. Every scrape returned
HTTP 200 and every ASK proved the expected RDF. Candidate scrapes with a
busy probe omitted unknown managed counts; observed counts were exact.

| Trial | Service | Serial scrape p50 / p95 ms | Burst scrape p50 / p95 ms | Concurrent ASK p50 / p95 ms | Burst scrapes with observation / 400 |
|---|---|---:|---:|---:|---:|
| 0 | Before | 1.574 / 4.964 | 6.935 / 15.597 | 13.916 / 30.318 | n/a |
| 0 | Managed metadata | 17.841 / 31.595 | 13.461 / 44.435 | 23.627 / 54.437 | 101 |
| 1 | Managed metadata | 18.332 / 36.210 | 13.518 / 43.861 | 23.772 / 53.348 | 100 |
| 1 | Before | 2.508 / 9.114 | 9.100 / 19.644 | 16.192 / 28.512 | n/a |

All 800 sequential candidate scrapes observed valid counts; roughly one
of four overlapping requests observed counts in bursts. The other
scrapes returned service metrics without fabricated count values.
There is real cost: serial scrapes were roughly 18 ms rather than
1.6–2.5 ms; simultaneous heavy scraping also increased query latency in
this narrow synthetic workload. Normal monitoring intervals are not this
stress pattern. Rate-limit repeated metadata probes rather than returning
stale counts as fresh or removing metadata validation.
[Raw measurements and exact installed wheel/native hashes](p3-managed-metrics-scrape.json).
