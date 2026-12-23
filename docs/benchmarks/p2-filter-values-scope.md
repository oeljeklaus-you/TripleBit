# Graph scope for combined VALUES, scalar filters and aggregates

The opt-in managed disk-read scope now admits inline/trailing VALUES with
bounded scalar filters and supported variable aggregates over mandatory
default or constant named graph triples. The existing evaluator still applies
all bindings, comparisons, boolean logic, type errors, aggregation and slicing.
Filter variables must be bound by mandatory triples in their own group;
VALUES-only, graph-variable, nested and other unsupported forms are not
newly eligible. Tests compare the original evaluator, cover UNDEF and duplicate
rows, withhold irrelevant/required payloads and verify stale-catalog refusal.

Same binary, 128 unrelated graphs of 16 triples each and two named target
graphs plus default; 120 timed queries per shape and mode after 20 warmups.
Second run reverses mode order. Exact typed TSV checked on every request and
HEAD unchanged within each run. Local CLI and complete HTTP/SDK suite pass.

```sh
PYTHONPATH=python python3 tests/benchmark_named_disk_scope.py build/triplebit --filter-values --unrelated 128 --noise-size 16 --iterations 120
PYTHONPATH=python python3 tests/benchmark_named_disk_scope.py build/triplebit --filter-values --unrelated 128 --noise-size 16 --iterations 120 --reverse
```

| Shape | Standard first: p50 / p95 ms | Scoped first: p50 / p95 ms |
|---|---|---|
| default filtered values sum | 5.433 / 12.003 → 3.627 / 11.841 | 4.969 / 10.998 → 3.226 / 7.424 |
| named filtered values count | 5.841 / 16.481 → 3.565 / 9.961 | 5.475 / 10.370 → 2.931 / 8.343 |
| cross filtered values sum | 6.170 / 14.319 → 3.477 / 8.632 | 4.977 / 14.005 → 3.073 / 8.094 |
| default filtered values distinct | 5.825 / 11.970 → 3.886 / 12.114 | 5.090 / 10.855 → 2.996 / 9.671 |

All 1,920 timed queries returned the expected typed results. Median decreased
in every pair (33–46%); p95 improved in seven of eight pairs, with
default DISTINCT p95 worsening from 11.970 to 12.114 ms in the first run.
This is a synthetic, scope-selective serial loopback comparison, not general
SPARQL throughput, production latency, or a comparison with other engines.

[Raw measurements](p2-filter-values-scope.json).
