# Basic VALUES queries with constant named-graph disk scoping

Extend the opt-in named graph scope slice to simple SELECT/ASK with
inline outer and graph-local VALUES and trailing VALUES. The same
original evaluator preserves duplicate bindings and UNDEF; every GRAPH
clause still needs a plain triple. Expressions, graph variables and
aggregation combined with VALUES remain outside this slice.

```sh
TMPDIR=/path/to/ext4 taskset -c 4-7 python tests/benchmark_named_disk_scope.py \
  /path/to/triplebit --values --unrelated 128 --iterations 120
# Reverse the first service and alternating invocation order.
TMPDIR=/path/to/ext4 taskset -c 4-7 python tests/benchmark_named_disk_scope.py \
  /path/to/triplebit --values --unrelated 128 --iterations 120 --reverse
```

Both services use the identical native build and catalog each round,
with the named-scope flag off/on. The synthetic catalog has 130 named
graphs (two target graphs and 128 irrelevant graphs containing 2,048
triples). Every query is compared byte-for-byte with the exact expected
TSV bag; the pinned HEAD is unchanged by the reads. The 20 warmup
requests per shape and mode are excluded.

| Shape | Round 0 unscoped p50/p95 ms | Round 0 scoped p50/p95 ms | Round 1 unscoped p50/p95 ms | Round 1 scoped p50/p95 ms |
|---|---:|---:|---:|---:|
| Outer VALUES | 11.724 / 29.779 | 8.448 / 24.733 | 10.239 / 30.660 | 6.408 / 20.955 |
| Inner VALUES | 10.929 / 23.769 | 7.282 / 19.910 | 10.758 / 29.135 | 6.043 / 19.910 |
| Trailing VALUES | 11.794 / 34.397 | 7.395 / 22.093 | 10.296 / 28.398 | 6.403 / 23.235 |
| Two named graphs joined to VALUES | 11.084 / 31.345 | 7.820 / 29.625 | 10.305 / 28.901 | 6.175 / 21.574 |

All 1,920 timed results matched (four shapes, 120 samples per
mode, two rounds). Median service latency was 28–44% lower in these
synthetic shapes and p95 also lower in both rounds, compared with
unscoped reads of this same build. This is not a broad query throughput
or production tail claim. Exact behavior with missing, empty, corrupt,
unrelated payloads and fixed-version staleness is separately tested.
The scope feature remains opt-in; no change in persistence or write
semantics.
[Raw results and exact native binary SHA-256](p2-named-values-scope.json).
