# Mandatory variable-to-variable comparison scope

The opt-in disk read scope supports six value comparison operators over
two plain mandatory triple-bound variables, including quantities and dates.
Each inner GRAPH must bind its variables locally; outer variables may be
bound across mandatory selected graphs. The original evaluator still resolves
numeric promotion, type errors, duplicates, values and aggregation. Expressions,
unbound or VALUES-only variables, OPTIONAL and correlated inner filters remain
outside this slice. At most eight leaves and sixteen variable occurrences are
tracked. The regression checks exact values, hidden unrelated/required payloads,
catalog fencing, and worker-cache reuse. Complete CLI and HTTP/SDK suites pass.

Same binary, 128 irrelevant graphs of 16 triples each, 130 named graphs total
plus default, 120 timed requests per shape and mode after 20 warmups. Reverse
the mode order for the second run. Exact typed TSV is checked on each request.

```sh
PYTHONPATH=python python3 tests/benchmark_named_disk_scope.py build/triplebit --bound-comparisons --unrelated 128 --noise-size 16 --iterations 120
PYTHONPATH=python python3 tests/benchmark_named_disk_scope.py build/triplebit --bound-comparisons --unrelated 128 --noise-size 16 --iterations 120 --reverse
```

| Shape | Standard first: p50 / p95 ms | Scoped first: p50 / p95 ms |
|---|---|---|
| default short qty | 4.218 / 8.452 → 2.553 / 4.800 | 4.023 / 11.403 → 2.670 / 8.342 |
| named short qty | 4.224 / 8.368 → 2.451 / 5.790 | 4.362 / 11.632 → 2.506 / 7.329 |
| cross short qty | 4.222 / 8.050 → 2.536 / 4.320 | 4.285 / 8.497 → 2.520 / 7.286 |
| named late date | 4.225 / 8.949 → 2.464 / 4.875 | 4.350 / 9.119 → 2.496 / 6.193 |

All 1,920 timed requests matched the expected typed results. Median and p95
both improved in all eight pairs (median 34–43%, p95 14–46%).
This measures serial loopback latency on a synthetic scope-selective fixture,
not general throughput, production workload latency or other engines.

[Raw observations](p2-bound-comparison-scope.json).
