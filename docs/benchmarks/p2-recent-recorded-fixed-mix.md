# Matched fixed-load recorded write and read comparison

This is a diagnostic comparison of the native source before the batch
positive-ID cache and compacted lexical probe reuse against the current
native source. It does **not** establish a speedup for small recorded
transactions, even though targeted large-batch benchmarks improved.

Both arms use the same installed bare HTTP wheel, identical initial
checkpointed synthetic catalog, durable recorded receipts, coordinated
bounded writes, automatic WAL maintenance (threshold eight, one-second
interval and five-second native timeout), four logical CPUs (4–7), one
writer and two readers. Run date 2026-12-22 UTC on shared Linux x86-64
cloud. CPU affinity was not exclusive CPU allocation.

```sh
taskset -c 4-7 /path/to/venv/bin/python -I tests/benchmark_recorded_wal_mix.py \
  /path/to/new/bin/triplebit /path/to/venv/bin/triplebit-serve \
  --baseline-binary /path/to/old/bin/triplebit --threshold 8 \
  --items 65536 --seconds 60 --read-rate 4 --write-rate 2
```

Baseline native commit `77557bc2b54b0ca382d3ce40f8065f3caa94b817`;
candidate `1bef85a658ab0fd9d4da6f1a2a3ba983c9bf414c`. The HTTP
wheel was built from `1c8c49a98139222356963cbb7ef7980cd6325d61`.
The [raw JSON](p2-recent-recorded-fixed-mix.json) records exact
artifact digests, both reversed orders, counts, histograms and host load.

| Trial | Native | Reads | Writes | Read p50 / p95 (ms) | Write p50 / p95 (ms) | Final WAL depth |
|---:|---|---:|---:|---:|---:|---:|
| 0 | baseline | 480 | 120 | 18.416 / 96.838 | 64.244 / 163.061 | 2 |
| 0 | candidate | 480 | 120 | 33.227 / 191.407 | 105.524 / 384.145 | 5 |
| 1 | candidate | 480 | 120 | 19.794 / 107.573 | 68.182 / 185.801 | 6 |
| 1 | baseline | 480 | 120 | 15.801 / 60.554 | 52.851 / 119.138 | 9 |

Latency is scheduled-to-completion, not just native execution. Both pairs
completed all offered operations; every arm reopened and verified its
120 receipts, the same exact 65,664 quads and identical sorted RDF digest
`2bb671db85be21bcb41586db4bdf9d6ceddff62d8a2289d11a2b3077b5163e4e`.
Zero busy, conflict, lost-response, skipped-offer, failed-maintenance or
maintenance-timeout counters were seen. P99 is omitted where samples do
not meet the threshold.

The candidate had higher p50 and p95 on both reversed pairs. Both completed
the offered eight reads/s and two writes/s, so this is a latency warning,
not a demonstrated throughput loss. The two candidate arms also differed
substantially: write p95 384 and 186 ms. The host load averages varied,
and maintenance overlap and final WAL segment counts were different.
This is not an isolated attribution of the regression to a particular
source change. Do not extrapolate the large-batch dictionary benchmarks
to small recorded writes. Investigate small-batch replay and native CPU
time under identical copied datasets, with maintenance excluded initially,
before changing default write/recovery behavior. Preserve receipt and
durability verification.
