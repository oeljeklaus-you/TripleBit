# Cost of an opt-in recorded-write storage reserve

The native storage reserve samples service-available filesystem blocks
only before a fresh coordinated recorded update, after exact replay and
version checks. The disabled path does not perform the additional
capacity observation. Compare both settings in the same native binary,
with the same workspace, batch transaction size, WAL compaction cadence,
and persistence ordering:

```sh
taskset -c 4 python3 tests/benchmark_recorded_batch_size.py /path/to/triplebit \
  --items 65536 --edits 1024 --batches 8 --trials 2 --compact-every 16 \
  --compare-reserve 1 --scratch /path/to/ext4
```

The enabled threshold is one byte, so this measures passing the guard
without creating a storage shortage. Each arm updates 1,024 existing
triples through 128 separately acknowledged transactions (8 deletes and
8 inserts each), compacts WAL every 16 transactions, opens and verifies
the resulting RDF, looks up each durable receipt, and starts a new
worker to replay the exact original requests without file changes.

| Trial/order | Reserve | Transactions | Txn p50 / p95 ms | Wall s incl. maintenance | Logical replacements/s |
|---|---|---:|---:|---:|---:|
| 0 first | Off | 128 | 45.220 / 93.624 | 6.414 | 159.64 |
| 0 second | One byte | 128 | 50.042 / 125.549 | 8.601 | 119.06 |
| 1 first | One byte | 128 | 48.359 / 126.445 | 7.828 | 130.81 |
| 1 second | Off | 128 | 52.318 / 132.765 | 8.600 | 119.07 |

All 512 transactions, their confirmed receipts and all exact replays
passed on the same Linux ext4 host. Every arm reopened the same 66,560
quads (same RDF SHA-256), with one remaining WAL segment. The order reversal
gave opposite relative results in both median and tail latencies;
there is no reproducible end-to-end speedup or quantified reserve
overhead from these runs. The per-arm end-to-end rate measures logical
replacements across batched durable transactions, not independent
transactions per second. This experiment is not a power-loss or
low-space threshold test; those semantics have separate focused
rejection/recovery regressions. No default setting or durability
check is changed by the benchmark.
[Full raw results and native hash](p2-recorded-storage-reserve.json).
