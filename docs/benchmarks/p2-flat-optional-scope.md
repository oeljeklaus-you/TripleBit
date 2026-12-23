# Flat OPTIONAL disk scoping

The opt-in managed disk scope classifier now admits filter-free SELECT/ASK over ordinary mandatory triples and flat OPTIONAL branches, including constant named graph references on the optional side. The scope includes both sides of every left join, including registered optional graphs that do not match. A missing registered component is still an error. The original evaluator keeps multiplicity and unbound bindings; no change to default mode, permission, persistence or write behavior.

```sh
TMPDIR=/path/to/ext4 taskset -c 4-7 python tests/benchmark_named_disk_scope.py \
  /path/to/triplebit --optional --unrelated 128 --iterations 120
# Reverse first service and alternating request order.
TMPDIR=/path/to/ext4 taskset -c 4-7 python tests/benchmark_named_disk_scope.py \
  /path/to/triplebit --optional --unrelated 128 --iterations 120 --reverse
```

Both services use the same native binary and immutable synthetic catalog per round, with named and default disk scoping both enabled only in the scoped arm. The catalog contains two target named graphs, 128 irrelevant graphs containing 2,048 triples, and a small default graph. Every response is checked against exact TSV column names and row multisets, including the unmatched optional row. HEAD is unchanged. Twenty warmups per shape and mode are excluded. CPU affinity 4–7 on a shared Linux host.

| Shape | Round 0 unscoped p50/p95 ms | Round 0 scoped p50/p95 ms | Round 1 unscoped p50/p95 ms | Round 1 scoped p50/p95 ms |
|---|---:|---:|---:|---:|
| Default graph OPTIONAL | 10.871 / 27.220 | 6.441 / 19.435 | 11.708 / 31.831 | 7.061 / 23.274 |
| Graph-local OPTIONAL | 9.922 / 26.041 | 6.873 / 15.852 | 11.249 / 36.496 | 7.160 / 18.106 |
| Named-to-named OPTIONAL | 11.220 / 24.270 | 6.424 / 15.494 | 11.468 / 37.506 | 6.904 / 40.081 |
| Default-to-named OPTIONAL | 10.347 / 22.874 | 7.335 / 19.699 | 11.402 / 31.177 | 7.448 / 21.553 |

All 1,920 timed responses matched. Median service latency was 29–43% lower in these synthetic shapes in both reversed rounds, while one cross-named p95 worsened in round one. This is not a broad OPTIONAL latency or concurrent throughput claim. Separate focused tests cover default/named flags independently, reuse on/off, duplicate and unbound cells, empty or absent graphs, required and unrelated component failures, unsupported nested/filter/VALUES/aggregate shapes and stale catalog pins.

[Raw results and exact native binary SHA-256](p2-flat-optional-scope.json).
