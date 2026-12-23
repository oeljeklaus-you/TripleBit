# Scoped CONSTRUCT with OPTIONAL, UNION and property paths

The existing opt-in scoped disk reads now accept the same three restricted,
filter-free OPTIONAL, UNION and property-path groups for CONSTRUCT as for
SELECT/ASK. The original evaluator and template are unchanged. Duplicate
solutions retain fresh template blank nodes, unbound optional terms do not
produce RDF triples, and a registered but missing required graph is an error.
Fixed-catalog protocol remains SELECT/ASK only.

```sh
PYTHONPATH=python python tests/benchmark_scoped_construct.py NATIVE --extended --iterations 100
```

Same Linux host, same candidate binary, disk catalog with 128 unrelated
named graphs containing 2,048 unrelated triples, two alternating request
orders. Each of four shapes has 100 measured samples per mode per round,
with ten warmups: 1,600 measured responses, exact one-triple RDF set checked
every time; catalog HEAD unchanged. Both modes use the original evaluator;
only graph opening is scoped.

| Query | Round 1 standard → scoped p50 / p95 (ms) | Round 2 standard → scoped p50 / p95 (ms) |
|---|---|---|
| Local OPTIONAL | 3.853 → 2.337 / 8.033 → 3.746 | 3.886 → 2.357 / 7.738 → 4.274 |
| Cross-graph OPTIONAL | 3.794 → 2.331 / 6.324 → 4.607 | 3.879 → 2.221 / 6.330 → 4.406 |
| UNION | 3.897 → 2.379 / 6.802 → 4.679 | 3.850 → 2.445 / 7.112 → 4.289 |
| Two-hop path | 3.801 → 2.277 / 6.185 → 3.952 | 3.939 → 2.254 / 6.891 → 4.425 |

All eight p50 and p95 pairs improved. P50 declined by approximately
36–43%; this is evidence for these particular bounded query shapes, not
an SLA, maximum throughput, cross-engine comparison, or broad p99 claim.
The first-round two-hop path p99 increased from 6.789 to 7.775 ms;
100 samples per shape and mode do not establish tail-latency guarantees.
[Raw summary](p2-scoped-extended-construct-data.json) preserves per-shape
measurements and source binary digest. The benchmark uses small synthetic
graphs; default service mode, complex expressions and write behavior are
unchanged.
