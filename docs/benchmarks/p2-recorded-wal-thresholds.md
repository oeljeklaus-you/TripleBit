# Recorded mixed HTTP: WAL maintenance threshold 32 versus 8

Measured 2026-12-22 UTC on the same Linux x86-64 cloud host, CPU affinity 4–7 (not exclusive CPUs). The exact native binary and installed Python wheel are recorded in [raw observations](p2-recorded-wal-thresholds.json). Source commit `45d13e7799a526eb9cc90e1205da71bee9e3a926`; only the benchmark interface was changed. Durability, receipt semantics, and service defaults were not changed.

A four-arm, two-order trial used independent copies of the same checkpointed catalog (65,536 base points plus eight witness quads; WAL depth zero; identical catalog version and RDF digest). Each arm offered 720 reads and 120 recorded writes at fixed rates for 60 seconds (two readers at 6/s each and one writer at 2/s). Each committed receipt and the exact reopened RDF were independently verified. The command was:

```sh
taskset -c 4-7 python -I tests/benchmark_recorded_wal_mix.py /path/to/triplebit /path/to/triplebit-serve --items 65536 --seconds 60 --read-rate 6 --write-rate 2 --threshold 8 --baseline-threshold 32
```

| Trial, order | Threshold | Reads completed | Writes completed | Read/write misses | Read p95 ms | Write p95 ms | Compacted/deferred | Reopened WAL depth | Total maintenance sec | Overlap read/write |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0, first | 32 | 720 | 120 | 0/0 | 37.654 | 44.686 | 3/0 | 27 | 1.092 | 22/4 |
| 0, second | 8 | 720 | 120 | 0/0 | 51.470 | 62.023 | 14/1 | 4 | 1.275 | 26/5 |
| 1, first | 8 | 654 | 116 | 66/4 | 228.057 | 379.304 | 13/1 | 9 | 5.833 | 50/13 |
| 1, second | 32 | 720 | 120 | 0/0 | 28.998 | 37.332 | 3/0 | 26 | 0.680 | 15/1 |

Latency here is dispatch-to-completion, not schedule-to-completion. All p95 estimates have at least 100 successful samples; p99 is deliberately omitted (fewer than 1,000 samples per operation per arm). Every arm had zero HTTP busy responses, conflicts, transport losses, maintenance failures and timeouts. Each arm reopened with the exact expected RDF and receipts (120/120/116/120); the three fully completed arms had identical 65,664-quads digests. The partially offered arm reopened with 65,660 quads precisely corresponding to its 116 recorded writes.

The first pair matched offered and completed load, starting catalog and ending RDF. Threshold 32 reduced read and write p95 by 26.8% and 28.0% respectively there, with three instead of fourteen compactions; it retained a larger WAL. The reverse-order pair did **not** match completions or end RDF; 1-minute host load increased from 0.06 to 1.49 during the threshold-8 arm. Its latency cannot be used as a controlled comparison. Both threshold-32 arms did complete every offer, but this is only one matched pair with nonexclusive host resources, not proof of a universal optimum or a production SLA. WAL replay/restart cost for the greater retained depth also merits evaluation. Do not change the default from these data alone.

Next: independently compare single-node workload coverage and performance on equivalent durable storage and acknowledgement semantics against Jena/Oxigraph, rather than infer competitiveness from a tuning run. Where durability or acknowledgement cannot be matched, label results non-equivalent.
