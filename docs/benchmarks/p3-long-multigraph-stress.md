# Repeated fixed-arrival 20-write/s multi-graph workload

Two sequential, candidate-only 75-second synthetic windows on the same
Linux cloud host and native binary as the [8-write/s window](p3-long-multigraph-fixed.md).
Each starts from an identical 131,088-quad seed. One writer offers 20 durable
recorded transactions/s (16 inserted and 16 deleted triples each); two
concurrent snapshot readers offer 8 queries/s each. The explicit receipt
capacity is 4,096, with 30 evenly spaced WAL-only compactions per window
and native publication retry bounded at 1,000 ms.

```sh
/path/to/venv/bin/python tests/benchmark_bounded_multigraph_http.py \
  NATIVE NATIVE /path/to/venv/bin/triplebit-serve --candidate-only \
  --items 65536 --writes 1500 --write-interval .05 --read-rate 8 \
  --publication-retry-ms 1000 --receipt-limit 4096 --maintenance-passes 30
```

| Window | Confirmed writes / offered | Confirmed reads / offered | Write p95 / p99 due ms | Read p95 / p99 due ms |
|---|---:|---:|---:|---:|
| 1 | 1,500 / 1,500 | 1,200 / 1,200 | 22.367 / 36.607 | 17.309 / 30.267 |
| 2 | 1,480 / 1,500 | 1,199 / 1,200 | 33.094 / 89.790 | 29.439 / 126.557 |

The first window completed all offered slots; the second missed 20 write
slots and one read slot, equivalent to 19.73 confirmed writes/s over its
75-second offered window. No busy, conflict or transport-loss response in
either. All 60 scheduled maintenance passes compacted successfully.
The paired samples show substantial tail variation; they do not establish
a guaranteed sustained 20-write/s SLA. The p99 values refer only to confirmed
operations, meeting the documented threshold of at least 1,000 samples.

For each window, every confirmed receipt's exact insert/delete counts,
all unconfirmed IDs (absent), the complete catalog version chain, and every
confirmed original ID/body replay after ordinary service reopen were
verified. The two final RDF exports matched the expected last epoch and
the identical sorted RDF SHA-256
`3dadeb621a0046ba2c3bf0a9adac195494ea28c20a007950f3823f0c4ce9d17a`.
The receipt ledgers differed, correctly recording 1,500 and 1,480 committed
IDs respectively. This is not a comparison against another engine, maximum
throughput, or evidence of physical power-loss durability.

[Measured summaries, maintenance receipts and per-window slices](p3-long-multigraph-stress.json).
