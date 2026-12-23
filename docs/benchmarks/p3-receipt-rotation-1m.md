# Million-quad active receipt exhaustion and rotation

2026-12-24 (UTC+08), Linux, native source `21f2387` (unchanged at
`8e851fa`); candidate native SHA-256
`5537e04786e15182f69152444f613dad416c9b710c0b91dd65591a6d3e27fa6c`.
This extends the [tiny-catalog rotation qualification](active-receipt-rotation-qualification.md)
to two 500,008-quad named graphs and actual fenced bounded recorded HTTP
writes, each deleting and inserting 16 statements across the two graphs.

```sh
PYTHONPATH=python python tests/active_receipt_rotation_million.py build/triplebit \
  --capacity 1024 --output /tmp/rotation-1024.json
PYTHONPATH=python python tests/active_receipt_rotation_million.py build/triplebit \
  --capacity 4096 --output /tmp/rotation-4096.json
```

The catalog retains 1,000,016 quads throughout. Both runs checked the
receipt of each confirmed write and performed a WAL-only checkpoint after
every 64 writes. At full active capacity a fresh fenced ID was rejected
with HTTP 507 and remained absent; exact HEAD bytes and RDF were unchanged.
All active receipts were enumerated at the reviewed version. A verified
backup, staged candidate and explicit atomic rotation freed active capacity.
The old cursor returned 409, a new write succeeded, and reopening verified
every archived receipt, the new active receipt and the exact final RDF.
Three old IDs per run were replayed before and after reopening without
additional effects or changes to HEAD after reopen.

| Active limit | Confirmed writes | Checkpoints | Fill wall seconds | Writes/s, including reads/checkpoints | Write response p50/p95/p99 (ms) | Archived after reopen |
|---:|---:|---:|---:|---:|---:|---:|
| 1,024 | 1,024 | 16/16 | 12.074 | 84.81 | 7.84 / 11.99 / 17.32 | 1,024/1,024 |
| 4,096 | 4,096 | 64/64 | 62.604 | 65.43 | 9.72 / 17.94 / 35.14 | 4,096/4,096 |

| Interval (seconds) | 1,024 | 4,096 |
|---|---:|---:|
| Capacity refusal | 0.003 | 0.004 |
| Additional exact refusal evidence (including full RDF export) | 4.791 | 4.868 |
| Backup | 8.293 | 8.754 |
| Backup verification | 6.232 | 5.555 |
| Candidate staging | 6.120 | 5.613 |
| Candidate verification | 7.136 | 6.471 |
| Rotation command | 6.435 | 6.733 |
| Rotation completion to new write confirmed | 0.023 | 0.024 |
| Before first refusal to new write confirmed | **39.032** | **38.023** |

The timing makes the real maintenance constraint visible: the verified
backup and candidate workflow, not the immediate 507 refusal or first new
write, dominates this rehearsal. Do not plan a production window from the
tiny-catalog subsecond result. The measured total includes explicit test
evidence reads, not a measured downtime bound under concurrent service
traffic. The two runs overlapped for part of their execution on one cloud
host, so they are not isolated A/B comparisons; the sequential single-writer
rate is not the earlier fixed-arrival mixed-load rate. This is synthetic
candidate-only evidence, not a production SLA, maximum throughput claim,
backup guarantee on other disks, or power-loss proof. Pre-emptively budget
a reviewed rotation window and cold/backup capacity; do not bypass checks
or rotate a stale catalog to avoid a full active ledger.

Raw samples and exact RDF hashes:
[1024](p3-receipt-rotation-1m-1024.json) and [4096](p3-receipt-rotation-1m-4096.json).
