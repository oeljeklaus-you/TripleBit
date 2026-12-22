# Constant named graph replay-cache diagnostic

The existing optional disk default-graph replay cache and named-graph
scope have different capabilities. This native-worker diagnostic separates
WAL replay depth from graph size and HTTP scheduling before attempting a
named cache. The named profile is **not** cached.

```sh
taskset -c 4 python3 tests/benchmark_named_cache_opportunity.py /path/to/triplebit
```

The same checkpoint contains a default and a named graph, each with 16,384
static points and 32 toggle triples. Each subsequent transaction changes
both graphs, so even WAL depths 0, 8, 32 and 64 preserve the exact RDF
at both graph scopes. Two repetitions reverse depth and profile order.
Each profile warms 12 requests and measures 120 exact two-pattern TSV reads
per arm. Each fixture is independently verified by full RDF export and
the read-only byte manifest is unchanged after every arm. All 2,880
measured requests returned the expected value and epoch, with identical
32,832-quad sorted RDF digest. There are no simultaneous writers.

Native exact binary SHA-256 `9e13c690010d42b548f426f151df466cc2954b5ae720cbf00ef2a7316cf40393`.
Linux x86-64 shared cloud, one logical CPU affinity, December 22 UTC.
[Raw per-arm observations](p2-named-cache-opportunity.json).

| WAL depth per graph | Default scoped p50 / p95 ms | Default cache p50 / p95 ms | Named scoped p50 / p95 ms |
|---:|---:|---:|---:|
| 0 | 0.275 / 2.066 | 0.262 / 1.153 | 0.248 / 1.178 |
| 8 | 10.909 / 23.444 | 10.623 / 28.393 | 8.312 / 20.816 |
| 32 | 24.047 / 38.097 | 8.977 / 23.691 | 23.723 / 42.839 |
| 64 | 44.197 / 79.923 | 9.293 / 16.398 | 45.325 / 77.267 |

Values are medians of the two per-arm quantiles. At depth 64 the scoped
named profile has similar cost to uncached default and materially greater
worker CPU (5.855 versus 1.195 seconds for cached default). The existing
cache is not clearly beneficial at depth eight; it cannot yet show a
named-graph speedup. This justifies testing a narrowly opt-in single
constant named-graph replay cache with the same integrity and version
checks. No change to defaults, durability, production throughput or
tail-latency guarantee follows from this diagnostic.
