# Filter-free variable aggregates with VALUES in scoped reads

The existing opt-in managed disk-read scope now admits inline or trailing
VALUES with filter-free COUNT or supported plain-variable SUM, AVG, MIN
and MAX. The original evaluator still determines bag multiplicities,
UNDEF, DISTINCT, numeric result types, grouping and trailing VALUES
placement. A mandatory triple in each required graph is still needed.
Aggregates combining VALUES and FILTER, other expressions, graph variables
and nested groups retain the existing path.

Same-host loopback measurements use the same binary for standard and
scoped modes, 128 irrelevant graphs with 16 triples each, two selected
named graphs plus default; 120 timed requests per shape and mode, after
20 warmups. The mode order is reversed on the second run. Every request
matches its exact TSV expectation and the catalog HEAD remains unchanged.

```sh
python3 tests/benchmark_named_disk_scope.py build/triplebit --values-aggregates --unrelated 128 --noise-size 16 --iterations 120
python3 tests/benchmark_named_disk_scope.py build/triplebit --values-aggregates --unrelated 128 --noise-size 16 --iterations 120 --reverse
```

| Shape | Standard first: p50 / p95 ms | Scoped first: p50 / p95 ms |
|---|---|---|
| Default inline SUM | 3.855 / 7.089 → 2.299 / 4.792 | 3.702 / 7.947 → 2.236 / 4.802 |
| Named inline COUNT | 3.972 / 7.494 → 2.588 / 6.115 | 3.925 / 7.734 → 2.202 / 6.892 |
| Cross-graph VALUES SUM | 4.432 / 12.047 → 2.504 / 6.494 | 3.999 / 7.040 → 2.295 / 5.620 |
| Default DISTINCT COUNT | 4.065 / 9.164 → 2.540 / 4.655 | 3.741 / 9.812 → 2.267 / 4.787 |

All 1,920 timed queries returned exact typed results. Median latency
fell in all eight paired comparisons and p95 also fell in all eight.
These are small synthetic, scope-selective serial query measurements,
not general SPARQL performance or production throughput.

[Raw paired measurements](p2-values-aggregate-scope.json).
