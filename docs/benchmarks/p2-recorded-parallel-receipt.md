# Independent WAL and receipt-page preparation (rejected optimization)

Follow-up to the [phase diagnostic](p2-recorded-write-phases.md).
The trial candidate prepares the next receipt page in one temporary
worker while the caller stages the WAL, then joins both before
staging and publishing HEAD. It keeps the same catalog/receipt
validation, writer admission and every fsync. A new crash test
checks the WAL boundary with an existing receipt page; exact
reopened old data/receipt and reclaimable unpublished components passed.
Both smoke tests and the full native engine suite passed on the
candidate. It was not installed as production code.

The same probe source was linked to both native versions, on a shared
Linux/ext4 host with affinity 4,5. For each arm, 100 writes from independent
copies of an identical seed at depth 0 or 64, with 32 pre-existing
zero-change receipts. Each changes eight deleted and eight inserted
triples, then checks exact reopened graph and new/old receipt. Two
reversed orders at each depth. All 800 samples passed; no missing
completions. Each cell shows p50 / p95 total milliseconds.

| Round | WAL depth | Serial | Parallel |
|---:|---:|---:|---:|
| 0 | 0 | 17.200 / 46.924 | 18.028 / 28.166 |
| 0 | 64 | 28.251 / 54.419 | 30.075 / 51.953 |
| 1 | 0 | 18.879 / 35.621 | 17.479 / 32.801 |
| 1 | 64 | 29.160 / 47.987 | 29.051 / 60.948 |

At depth zero, the median improves in one order and worsens in the
other; p95 improves in both, by different magnitudes. At depth 64
the median is essentially flat in the second order and worse in
the first; p95 improves slightly in the first but worsens in the
second. These are serial, shared-host diagnostic observations, not a
sustained-concurrency or power-failure test. The overlapping phase
intervals cannot be interpreted as independent I/O durations. Adding
a thread per write is not justified by this result: **retain serial
production staging**, publish the negative result and retain the
targeted benchmark option for future investigations.
Binary and patch hashes, full observations and exact arm order:
[JSON](p2-recorded-parallel-receipt.json).
