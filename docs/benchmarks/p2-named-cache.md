# Opt-in verified replay reuse for one constant named graph

A [matched replay-cost diagnostic](p2-named-cache-opportunity.md) showed
that the fresh scoped named graph read repeatedly replays the selected
WAL and that default graph replay reuse can amortize that work at depth.
The new optional single constant named graph reuse path shares the
bounded cache machinery. It preserves fresh catalog pins, native CRC
validation, raw-component fingerprints, same graph identity and immutable
old views; all other query shapes follow their existing route.

```sh
taskset -c 4 python3 tests/benchmark_named_cache_opportunity.py /path/to/triplebit --named-cache
```

The same native binary ran all four profiles, default scoped/cached and
named scoped/cached, reversing order across two repetitions, with 120
measured reads and 12 warmups on every arm. For each of four WAL depths,
two identical logical graphs each contain 16,384 static points and 32
toggle triples. Every fixture exported exact 32,832 quads and all 3,840
measured TSV queries returned exact witnesses; byte manifests remained
unchanged. Linux x86-64 shared cloud, one logical CPU, December 22 UTC.
[Raw per-arm observations, artifact and source-patch hashes](p2-named-cache.json).
These are medians of the two per-arm quantiles, not concurrent throughput.

| WAL depth per graph | Scoped named p50 / p95 ms | Cached named p50 / p95 ms | Worker CPU sec, off → on |
|---:|---:|---:|---:|
| 0 | 0.215 / 0.669 | 0.238 / 2.074 | 0.030 → 0.050 |
| 8 | 6.126 / 11.421 | 6.636 / 12.697 | 0.810 → 0.890 |
| 32 | 23.953 / 69.607 | 10.105 / 29.357 | 3.730 → 1.510 |
| 64 | 63.952 / 117.807 | 16.234 / 28.000 | 8.350 → 2.055 |

At depth 64 the measured median p50 declined 74.6%, and p95 by 76.2%;
at depth 32 the p50 declined 57.8%. Shallow depths did not improve and
show timing overhead/noise. Leave the flag off for general workload
assumptions; this is targeted repeated single-graph read evidence, not
a general speedup, p99 or production SLA. No synchronous write path or
durability behavior is changed.

Full native engine, managed public CLI, and installed RDF-capable HTTP
regressions passed, including unchanged legacy scope behavior, warm
missing/corrupt WAL refusal and repair, checked incremental suffix,
switching graph names, immutable retained views, stale/cancelled
requests and drop/recreate. The benchmark followed those tests and ran
without those regression processes competing for its CPU.
