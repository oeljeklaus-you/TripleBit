# Scoped constant-named-graph COUNT and GROUP BY

The opt-in named disk read scope admits SELECT COUNT(*) and COUNT of a
plain variable, including DISTINCT, over the previously eligible
constant graph basic conjunction. Plain-variable grouping and
plain-variable ordering, including count aliases, are permitted.
The original SPARQL evaluation still computes counts and ordering.
Other expressions, non-COUNT aggregates, HAVING, and other previously
unsupported shapes use the original whole-catalog path.

## Reproduce

```sh
/path/to/venv/bin/python -I tests/benchmark_named_disk_scope.py \
  /path/to/bin/triplebit --counts --unrelated 128 --iterations 120
/path/to/venv/bin/python -I tests/benchmark_named_disk_scope.py \
  /path/to/bin/triplebit --counts --unrelated 512 --iterations 120 --reverse
```

Two small named graphs join to three solutions. The count must be 3;
the grouped distinct count yields two ordered groups with counts 2 and
1. Each unrelated named graph contains 16 triples. On 2026-12-22, two
one-worker HTTP services used the same native binary and frozen catalog
with and without scoping on one Linux x86-64 host. After 20 warm-up
pairs, 120 measured pairs per shape alternated the order of the two
services. Every response matched its expected TSV byte for byte and the
catalog HEAD did not change. Binary SHA-256:
`58fe367244e9f7b995b1187bfcdd0cffdba2d5aba7c5bd072af11cd3304364df`.
See [raw paired JSON](p2-named-disk-counts.json).

| Named graphs | Shape | Standard p50 (ms) | Scoped p50 (ms) | Standard p95 (ms) | Scoped p95 (ms) |
|---:|---|---:|---:|---:|---:|
| 130 | Cross-graph COUNT | 14.942 | 10.681 | 51.611 | 70.186 |
| 130 | Grouped DISTINCT COUNT | 15.929 | 10.352 | 60.501 | 41.782 |
| 514 | Cross-graph COUNT | 40.309 | 15.599 | 132.500 | 52.975 |
| 514 | Grouped DISTINCT COUNT | 40.831 | 17.250 | 153.256 | 75.851 |

At 514 named graphs the medians decreased by 61% and 58%, respectively.
The small cross-graph COUNT p95 was worse, so the latency benefit is
not universal. All 960 measured HTTP responses matched. These are
synthetic serial-client measurements, not P99, throughput, production
SLA, or evidence of faster aggregation in unrelated query shapes.

HTTP regression cases check count and distinct multiplicities,
default-plus-named joins, zero counts for empty and missing graphs,
empty grouped results, unsupported-expression fallback, failure for
required damaged payloads even with a missing graph, irrelevant payload
and WAL withholding, and fixed-catalog staleness. Graph authorization,
whole-catalog readiness and write paths remain unchanged.
