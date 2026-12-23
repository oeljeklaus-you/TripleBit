# Extended fixed-arrival multi-graph HTTP workload

This is a candidate-only disposable single-host test of installed authenticated
HTTP, durable recorded writes, snapshot reads, and explicit WAL-only
maintenance. It uses 65,536 static points in each of two named graphs and
eight replaced triples per graph per write, for 16 inserts and 16 deletes
per batch. The test explicitly increases the catalog receipt limit to
4,096 before taking the seed manifest; this does not change service defaults.

```sh
/path/to/venv/bin/python tests/benchmark_bounded_multigraph_http.py \
  NATIVE NATIVE /path/to/venv/bin/triplebit-serve --candidate-only \
  --items 65536 --writes 1200 --write-interval .125 --read-rate 8 \
  --publication-retry-ms 1000 --receipt-limit 4096 --maintenance-passes 30
```

Local Linux shared-cloud host, native revision
`8853c9a857a2786c4affb40f8f57ebd8f064a60f`, 150-second offered window,
one serial writer and two concurrent readers. Every scheduled operation
completed: 1,200 writes (8 offered/s) and 2,400 reads (16 offered/s total).
Zero missed slots, busy responses, conflicts or transport losses.

| Confirmed operation | p50 / p95 / p99 due-to-completion (ms) | p50 / p95 / p99 service (ms) |
|---|---|---|
| Write | 10.856 / 23.244 / 39.163 | 10.667 / 23.017 / 37.082 |
| Read | 8.446 / 18.905 / 34.750 | 8.230 / 18.219 / 32.003 |

All 30 scheduled maintenance passes completed with WAL compaction; final
WAL inventory was 86 segments. Every receipt was checked with its exact
insert/delete counts, the catalog publication chain included every write
and compaction, and every confirmed ID/body was replayed after ordinary
service reopen with no catalog change or extra receipt. Exact expected
RDF matched before and after reopen; sorted RDF SHA-256:
`0d747c9fb8409636181b56634796503198eca90a5fd3bb171ce46d590f7f0466`.
All confirmed reads saw consistent cross-graph epochs, never a torn
snapshot. A separate small smoke confirmed the expanded receipt capacity
and three maintenance passes (16 writes and 24 reads, all completed).

The extended test gates p95 on at least 100 successes and p99 on at least
1,000; service timing excludes dispatch delay. This is evidence of the
specified 8-write/s workload for 150 seconds, not a maximum sustainable
rate, physical power-loss recovery, cross-engine comparison, or SLA.
[Measured summary and maintenance receipts](p3-long-multigraph-fixed.json).
