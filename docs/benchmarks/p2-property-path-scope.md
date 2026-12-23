# Property-path disk scoping

The opt-in graph scope classifier admits filter-free SELECT/ASK conjunctions of basic triples and property paths over the default graph and/or constant named graphs. Paths are evaluated by the unchanged SPARQL path evaluator, with original graph identity and work limits. OPTIONAL, VALUES, filters, aggregation, variable GRAPH and arbitrary expressions remain outside this slice. The original OPTIONAL slice remains unchanged.

```sh
TMPDIR=/path/to/ext4 taskset -c 4-7 python tests/benchmark_named_disk_scope.py \
  /path/to/triplebit --paths --unrelated 128 --noise-size 1024 --iterations 120
# Reverse first service and alternating request order.
TMPDIR=/path/to/ext4 taskset -c 4-7 python tests/benchmark_named_disk_scope.py \
  /path/to/triplebit --paths --unrelated 128 --noise-size 1024 --iterations 120 --reverse
```

Both services use the same candidate binary and immutable catalog per round. The two selected named graphs and the default graph are small, while 128 unrelated graphs contain 131,072 synthetic triples (1,024 each). Both default and named scoping are enabled only in the scoped service. Exact TSV headers and row multisets are checked for every response, including duplicate join results; HEAD remains unchanged. Twenty warmups per shape and mode are excluded. CPU affinity 4–7 on a shared Linux host.

| Shape | Round 0 unscoped p50/p95 ms | Round 0 scoped p50/p95 ms | Round 1 unscoped p50/p95 ms | Round 1 scoped p50/p95 ms |
|---|---:|---:|---:|---:|
| Default three-step sequence | 10.023 / 24.927 | 5.841 / 16.556 | 13.285 / 32.258 | 7.983 / 20.570 |
| Named closure | 10.251 / 33.674 | 5.918 / 18.432 | 12.246 / 34.010 | 7.793 / 27.840 |
| Cross-named closure join | 9.701 / 45.703 | 5.980 / 12.236 | 11.950 / 38.486 | 7.240 / 16.785 |
| Default-to-named closure join | 10.431 / 23.231 | 5.773 / 19.325 | 13.274 / 33.409 | 8.142 / 29.454 |

All 1,920 timed responses matched. Median service latency was 36–45% lower and p95 was lower for each of the four queries in both rounds. This measures small traversals amid larger *unrelated* graphs, not traversal of a 131K-edge path, general concurrent throughput, or production tail latency. Focused tests with reuse on/off separately cover inverse, sequence, alternatives, negated sets, closure cycles, zero-length semantics, missing and empty graphs, required and unrelated components, fallback and fixed-catalog pins. No permissions, default mode, write or persistence changes.

[Raw results and exact native binary SHA-256](p2-property-path-scope.json).
