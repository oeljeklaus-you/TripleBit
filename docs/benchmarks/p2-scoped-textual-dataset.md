# Scoped textual FROM / FROM NAMED reads

The opt-in named disk scope now opens the declared named sources for a
textual dataset clause (up to 16 distinct absolute IRIs), rather than opening
the physical default and unrelated named payloads. The original evaluator
still forms the default RDF union and named dataset, resolves graph variables,
preserves shared source blank nodes, and rejects unregistered sources.
The separate protocol selector path, default mode, write behavior, readiness
checks, and fixed-catalog query-form restrictions are unchanged.

```sh
PYTHONPATH=python python tests/benchmark_scoped_construct.py NATIVE --dataset-clauses --iterations 100
```

Same candidate binary, same Linux host, same disk catalog with 128 unrelated
named graphs containing 2,048 unrelated triples. Two alternating order
rounds, four CONSTRUCT shapes, 100 measured responses per mode per shape per
round (ten warmups). All 1,600 RDF results exactly matched the expected
one-triple set; catalog HEAD unchanged.

| Query | Round 1 standard → scoped p50 / p95 (ms) | Round 2 standard → scoped p50 / p95 (ms) |
|---|---|---|
| FROM | 3.918 → 2.394 / 6.209 → 4.333 | 4.808 → 2.893 / 11.939 → 6.451 |
| FROM union | 4.351 → 2.763 / 7.219 → 5.723 | 5.290 → 3.201 / 12.284 → 8.650 |
| FROM NAMED, graph variable | 4.216 → 2.481 / 7.189 → 4.648 | 4.580 → 2.894 / 11.047 → 7.544 |
| FROM and FROM NAMED | 3.941 → 2.471 / 6.622 → 4.517 | 4.874 → 2.681 / 10.230 → 8.867 |

Both p50 and p95 improved in all eight paired samples. The second round
had higher standard tail latencies, so this is only small synthetic
evidence, not a guarantee, concurrent-throughput or cross-engine result.
No broad p99 claim is made from 100 measured samples per mode.
[Raw summary](p2-scoped-textual-dataset-data.json) preserves the binary
digest, exact-result flag and measurements.

Correctness fixtures additionally test exact SELECT bags, ASK, DESCRIBE,
CONSTRUCT, graph variables, default-source RDF deduplication, duplicate
source clauses, shared blank identity, empty/missing named graphs, the
17-source fallback, missing required vs unrelated payloads, optional
replay cache, fixed-catalog stale results, and fixed-catalog graph-producing
query rejection.
