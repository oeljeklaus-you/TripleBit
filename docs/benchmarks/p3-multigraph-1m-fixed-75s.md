# Fixed-arrival multi-graph workload on one million triples

One candidate-only Linux cloud run, applying the
[75-second fixed-arrival workload](p3-long-multigraph-stress.md) to
1,000,016 synthetic quads: two registered graphs each holding 500,000
unchanged points and eight mutable triples. One writer offers 20 durable
recorded transactions/s (16 inserted and 16 deleted triples per
transaction); two snapshot readers each offer 8 queries/s. Explicit
receipt capacity is 4,096, with 30 evenly spaced WAL-only maintenance
passes and a 1,000 ms bounded publication retry.

```sh
/path/to/venv/bin/python tests/benchmark_bounded_multigraph_http.py \
  NATIVE NATIVE /path/to/venv/bin/triplebit-serve --candidate-only \
  --items 500000 --batch 8 --writes 1500 --write-interval .05 --read-rate 8 \
  --publication-retry-ms 1000 --receipt-limit 4096 --maintenance-passes 30
```

| Confirmed operations / offered | Due latency p50 / p95 / p99 (ms) |
|---|---:|
| Writes 1,498 / 1,500 | 14.280 / 31.597 / 60.700 |
| Reads 1,200 / 1,200 | 10.426 / 26.023 / 47.562 |

19.973 confirmed writes/s over the offered window, with two missed write
slots; no missed reads, busy, conflict or transport-loss responses.
All 30 maintenance passes compacted successfully, none deferred.
The receipt ledger contained 1,498 committed IDs, leaving 2,598 slots.
Latency percentiles refer only to confirmed operations; each p99 has
more than 1,000 confirmed samples.

All confirmed receipts had exact insert/delete counts; both unconfirmed
IDs were absent. All observed epochs and the complete catalog version
chain were verified. Reopening and replaying all original confirmed
requests preserved receipt usage and the exact final sorted RDF SHA-256
`4b23bc2907b93aa589bbbfd4a939f0d2ebd30e1e1d12b4e685523d047cc34bf2`.
The seed was unchanged. The run passed every assertion.

Final reported process peak RSS was 591,704,064 bytes (~564.3 MiB);
child peak RSS 25,686,016 bytes (~24.5 MiB). These are service-reported
gauges, not host-wide peak or a claim of 64 MiB total process memory.
Final catalog size 240,555,458 logical bytes / 253,448,192 allocated bytes.
The benchmark used bounded graph operations. A follow-up Linux fork/exec
experiment showed that the legacy getrusage service gauge can retain
the benchmark launcher's pre-exec RSS high water mark (the driver itself
retains the full synthetic seed). Thus the 564.3 MiB gauge is an upper
observation from the old reporting path, not established service-image RSS.
The original recorded value remains unchanged.

This extends scale evidence beyond the prior 131,088-quad fixed-arrival
samples. It is a single candidate run, not a controlled cross-scale or
cross-engine comparison, maximum throughput, guaranteed 20-write/s SLA,
or physical power-loss durability test. [Raw summary](p3-multigraph-1m-fixed-75s.json)
includes per-slot exceptions, 15-second slices and maintenance receipts.
