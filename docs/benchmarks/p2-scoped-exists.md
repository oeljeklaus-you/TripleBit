# Scoped correlated existence filters

For an eligible outer conjunction, the optional disk scope now opens all
graphs syntactically referenced by flat FILTER EXISTS / FILTER NOT EXISTS
patterns. Correlated bindings, graph identity, missing-graph behavior and
CONSTRUCT template evaluation are unchanged. A required damaged or missing
payload fails even when a negative condition or another missing graph
might make a match impossible. The optimization does not admit graph
variables, nested filters, expression modifiers, paths, subqueries, or
aggregation in this slice; default flags and write behavior remain unchanged.

```sh
PYTHONPATH=python python tests/benchmark_scoped_construct.py NATIVE --exists --iterations 100
```

Same candidate binary and Linux cloud host, same disk catalog with 128
unrelated named graphs containing 2,048 unrelated triples. Two alternating
request orders, four CONSTRUCT query shapes, 100 measured samples per
mode per query shape per round (ten warmups). All 1,600 measured RDF
responses exactly match the expected one-triple set; catalog HEAD unchanged.

| Query | Round 1 standard → scoped p50 / p95 (ms) | Round 2 standard → scoped p50 / p95 (ms) |
|---|---|---|
| Default EXISTS | 5.898 → 3.564 / 11.731 → 7.968 | 3.369 → 2.071 / 4.658 → 3.934 |
| Default NOT EXISTS | 6.223 → 3.869 / 13.251 → 9.714 | 3.451 → 2.078 / 6.126 → 4.131 |
| Named EXISTS | 6.531 → 3.963 / 12.928 → 8.571 | 3.542 → 2.012 / 5.146 → 3.717 |
| Cross-graph NOT EXISTS | 6.355 → 3.659 / 13.972 → 11.205 | 3.336 → 2.055 / 6.666 → 4.024 |

All eight p50 and p95 pairs improved. Absolute latency across the two
rounds varies substantially. This is a bounded synthetic workload, not
an SLA, matched-engine comparison, maximum throughput or general p99
claim. [Raw summary](p2-scoped-exists-data.json) includes the binary digest.

Separate regression fixtures cover SELECT, ASK and CONSTRUCT, exact
positive and negative correlation, default and constant named graph
bindings, shared source blank-node identity, missing named graphs,
required vs unrelated missing payloads, cache off/on and stale
fixed-catalog SELECT/ASK reads.
