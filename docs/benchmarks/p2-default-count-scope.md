# Default graph COUNT disk scoping

The opt-in default graph read scope now admits simple filter-free COUNT queries over mandatory ordinary triple patterns, with variable-only group/projection/sort terms. The evaluator still executes the original query. The named COUNT slice uses the same modifier check without expanding its scope. No VALUES, nested graph access, non-COUNT aggregates, arbitrary expressions, or HAVING enter this count slice.

```sh
TMPDIR=/path/to/ext4 taskset -c 4-7 python tests/benchmark_default_disk_scope.py \
  /path/to/triplebit --counts --named-graphs 128 --iterations 120
# Reverse first service and alternating request order.
TMPDIR=/path/to/ext4 taskset -c 4-7 python tests/benchmark_default_disk_scope.py \
  /path/to/triplebit --counts --named-graphs 128 --iterations 120 --reverse
```

Both services use the same candidate binary and frozen catalog per round. The default graph contains ten synthetic triples; 128 unrelated named graphs contain one triple each. Each request checks the full TSV against exact expected results, including counts, grouping and order, and HEAD is unchanged. Twenty warmup requests per shape and mode are excluded. Shared Linux host, CPU affinity 4–7, not exclusive CPUs.

| Shape | Round 0 unscoped p50/p95 ms | Round 0 scoped p50/p95 ms | Round 1 unscoped p50/p95 ms | Round 1 scoped p50/p95 ms |
|---|---:|---:|---:|---:|
| COUNT(*) | 8.265 / 25.090 | 5.188 / 16.486 | 9.060 / 32.112 | 6.495 / 19.359 |
| COUNT(DISTINCT variable) | 8.136 / 20.195 | 5.036 / 22.036 | 9.729 / 32.158 | 6.868 / 20.255 |
| Grouped join COUNT(DISTINCT variable) | 8.394 / 26.144 | 5.499 / 17.081 | 10.022 / 28.006 | 6.349 / 24.616 |

All 1,440 timed responses matched. Median service latency was 28–38% lower for these synthetic shapes across the two rounds. Five of six p95 values improved; DISTINCT COUNT p95 was worse in round zero. This is not a general aggregation or sustained throughput claim. The focused regressions cover duplicate/distinct and unbound count, empty match, explicit selectors, stale pins, required and unrelated component failures, and non-eligible shapes. Readiness still checks the whole catalog; no permission, persistence or default-mode change.

[Raw measurements and exact native binary SHA-256](p2-default-count-scope.json).
