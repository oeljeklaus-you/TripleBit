# Variable aggregate graph scope

The opt-in managed disk-read scope now admits SUM, AVG, MIN and MAX of a
plain variable in the same restricted mandatory basic groups used for COUNT.
Both default-only and constant named graph shapes (including cross-graph
joins) retain the original evaluator and RDF result semantics. Expressions,
HAVING, SAMPLE, GROUP_CONCAT and VALUES remain on their original path.

The single-host loopback benchmark uses the same binary for standard and
scoped modes, 128 irrelevant graphs with 16 triples each, two selected named
graphs plus default, 120 timed requests per shape and mode after 20 warmups.
Mode order is reversed in the second run. Every TSV response matches the
expected exact typed result. HEAD is checked at the end of each mode-order run.

```sh
python3 tests/benchmark_named_disk_scope.py build/triplebit --variable-aggregates --unrelated 128 --noise-size 16 --iterations 120
python3 tests/benchmark_named_disk_scope.py build/triplebit --variable-aggregates --unrelated 128 --noise-size 16 --iterations 120 --reverse
```

| Shape | Standard first: p50 / p95 ms | Scoped first: p50 / p95 ms |
|---|---|---|
| Default filtered SUM | 3.105 / 5.830 → 1.842 / 2.933 | 3.079 / 5.813 → 1.827 / 4.130 |
| Named filtered AVG | 2.992 / 5.572 → 1.855 / 3.941 | 3.051 / 5.464 → 1.785 / 3.733 |
| Named MIN and MAX | 3.101 / 5.708 → 1.829 / 3.239 | 3.152 / 8.445 → 1.882 / 3.431 |
| Cross-graph grouped SUM | 3.216 / 5.791 → 1.894 / 3.961 | 3.144 / 5.612 → 1.941 / 4.010 |

All 1,920 timed queries returned the expected typed result. The median
decreased in all eight pairs (38–42%) and p95 decreased in all eight
pairs (28–59%). This measures a small synthetic scope-selective query
workload, not general SPARQL throughput, production latency, or concurrent
reads. Absolute timings vary with shared-host load.

[Raw measurements](p2-variable-aggregate-scope.json).
