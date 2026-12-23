# Boolean scalar filter scope

The existing opt-in managed disk-read scope now accepts bounded OR and NOT
trees over its previously supported scalar comparison leaves. The same
eight-leaf and depth bounds and mandatory-binding rules remain. The
original evaluator preserves SPARQL value and error semantics, including
an error on one side of a disjunction whose other side is true. Graph
accessing expressions, unbound/nonlocal variables, arbitrary functions
and oversized expressions stay on the existing path.

The single-host loopback benchmark uses the same binary for standard and
scoped modes, 128 irrelevant graphs with 16 triples each, two selected named
graphs plus default, 120 timed requests per shape and mode after 20 warmups.
Mode order is reversed in the second run. All TSV responses match the
expected exact results; HEAD is checked at the end of each run.

```sh
python3 tests/benchmark_named_disk_scope.py build/triplebit --boolean-filters --unrelated 128 --noise-size 16 --iterations 120
python3 tests/benchmark_named_disk_scope.py build/triplebit --boolean-filters --unrelated 128 --noise-size 16 --iterations 120 --reverse
```

| Shape | Standard first: p50 / p95 ms | Scoped first: p50 / p95 ms |
|---|---|---|
| Default OR | 2.959 / 5.059 → 1.800 / 3.398 | 3.005 / 5.346 → 1.852 / 3.122 |
| Named NOT | 2.964 / 5.279 → 1.819 / 3.953 | 3.010 / 5.592 → 1.875 / 3.320 |
| Cross-graph OR | 3.118 / 6.301 → 1.906 / 3.894 | 3.126 / 4.940 → 1.882 / 4.095 |
| Default boolean COUNT | 3.003 / 4.481 → 1.823 / 3.802 | 3.040 / 6.374 → 1.869 / 3.547 |

All 1,920 timed queries returned expected exact results. Median latency fell
in all eight paired comparisons; p95 also fell in each pair. This is a
small synthetic graph-scope workload, not general SPARQL throughput or
production latency.

[Raw measurements](p2-boolean-filter-scope.json).
