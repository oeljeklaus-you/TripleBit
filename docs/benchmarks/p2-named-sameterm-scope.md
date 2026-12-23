# Named-graph RDF identity filters with opt-in disk scoping

Restricted scalar sameTerm filters on an IRI and a variable bound by a mandatory plain triple are admitted in the existing simple SELECT/ASK slice. Original evaluation and dataset-version checks remain unchanged.

```sh
TMPDIR=/path/to/ext4 taskset -c 4-7 python tests/benchmark_named_disk_scope.py \
  /path/to/triplebit --sameterm --unrelated 128 --iterations 120
# Reverse first service and alternating invocation order.
TMPDIR=/path/to/ext4 taskset -c 4-7 python tests/benchmark_named_disk_scope.py \
  /path/to/triplebit --sameterm --unrelated 128 --iterations 120 --reverse
```

Both services use the identical native binary and frozen synthetic catalog in each round: 130 named graphs, including 128 irrelevant graphs (2,048 triples). Exact expected TSV bags are checked for every response; HEAD remains unchanged. Twenty warmups per shape and mode are excluded.

| Shape | Round 0 unscoped p50/p95 ms | Round 0 scoped p50/p95 ms | Round 1 unscoped p50/p95 ms | Round 1 scoped p50/p95 ms |
|---|---:|---:|---:|---:|
| Outer sameTerm | 8.280 / 25.575 | 5.169 / 16.080 | 9.145 / 26.967 | 5.183 / 17.793 |
| Graph-local sameTerm | 8.413 / 25.879 | 4.752 / 13.770 | 9.316 / 27.235 | 5.709 / 17.278 |
| Two named graphs joined with sameTerm | 8.869 / 23.542 | 5.407 / 16.918 | 9.359 / 28.797 | 5.558 / 21.883 |
| VALUES and graph-local sameTerm | 8.314 / 27.733 | 5.608 / 15.282 | 9.550 / 28.020 | 5.888 / 15.654 |

All 1,920 timed results matched. Median service latency was 33–44% lower for these four synthetic shapes, and p95 was lower in both rounds. This is not a general production latency or concurrent throughput claim. Focused integration tests with cache reuse on/off cover excluded shapes, required/corrupt payloads, missing/empty graphs, and stale pins. Named scoping remains opt-in; no write or persistence change.

[Raw results and exact native binary SHA-256](p2-named-sameterm-scope.json).
