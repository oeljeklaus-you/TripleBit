# Scope compound scalar filters on managed disk graphs

The opt-in default and constant-named graph read scopes admit up to eight
recognized scalar filter leaves per group, expressed as separate FILTERs
or binary conjunctions. Every variable must be bound by a mandatory
ordinary triple in its own group; an inner GRAPH cannot rely on an
outer-only variable binding. The original RDF/boolean evaluator is
unchanged. OR, EXISTS, arbitrary arithmetic, unbound variables and
larger expressions retain the standard path.

Two synthetic runs on a shared Linux x86-64 host (CPU 4) compare standard
and scoped modes of the same executable. Each of 130 named graphs includes
the two relevant graphs or one of 128 unrelated graphs (131,072 unrelated
triples total). Each query and mode has 120 samples and 20 warmups per run.
All 1,920 measured and 320 warmup responses match exact ordered TSV,
including ordering and page offsets. Catalog HEAD remains unchanged
during each run. Executable SHA-256:
`ace8d41ecb7a1cd210846b8c2f2425ca34218745335002dd301081652b868ccd`.

| Query | Standard-first p50 (ms) | Scoped-first p50 (ms) | Standard-first p95 (ms) | Scoped-first p95 (ms) |
| --- | ---: | ---: | ---: | ---: |
| cross_named_filter | 8.241 → 3.823 | 9.938 → 5.350 | 39.855 → 20.580 | 30.786 → 20.715 |
| default_range | 7.110 → 3.267 | 10.603 → 4.842 | 38.151 → 26.138 | 35.838 → 22.915 |
| mixed_filter_page | 8.113 → 3.858 | 10.621 → 5.489 | 36.034 → 11.945 | 38.304 → 23.632 |
| named_quantity_date | 7.037 → 3.496 | 9.966 → 4.758 | 31.596 → 21.366 | 36.960 → 21.890 |

Median reductions range from 46.2% to 54.3%; p95
reductions range from 31.5% to 66.9%, all eight
pairs lower. This is a synthetic small-result workload with many
irrelevant graphs, not a general throughput or production latency claim.

Focused scope checks passed for both replay-cache modes, including
compound numeric/date/state comparisons, boundary and fallback cases,
unrelated/required graph failures and catalog version pinning. The full
dataset CLI and HTTP API/SDK test programs each completed with exit 0
on the same candidate executable.

```sh
taskset -c 4 python3 tests/benchmark_named_disk_scope.py build/triplebit --multi-filters --unrelated 128 --noise-size 1024 --iterations 120
taskset -c 4 python3 tests/benchmark_named_disk_scope.py build/triplebit --multi-filters --unrelated 128 --noise-size 1024 --iterations 120 --reverse
```

[Raw summaries and binary hash](p2-multi-filter-scope.json).
