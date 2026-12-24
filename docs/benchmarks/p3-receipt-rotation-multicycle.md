# Four successive cold receipt rotations on a million-quad catalog

2026-12-24 UTC+08, Linux; candidate native binary SHA-256
`4bb5514236baf671e3d4ad2a2332cadac6def31b3b368cef2266ac8f7eaef972`.
After the verification-only dictionary read-ahead changes, one disposable
catalog of 1,000,016 quads across two named graphs completed four successive
1,024-slot quota cycles. Each of the 4,097 fresh fenced HTTP writes deleted
16 and inserted 16 quads; 64 WAL-only checkpoints compacted successfully.
Every full cycle verified exact pinned active enumeration, new-ID 507 with
lookup absent and unchanged HEAD and RDF, verified backup/stage/candidate
and rotation, stale pagination 409, and old receipt replay without consuming
active capacity.

| Cycle | Cold segments after rotation | Archived receipts | Confirmed writes/wall second | Response p95 (ms) | Refusal to next confirmed write + lookup (s) |
|---|---:|---:|---:|---:|---:|
| 1 | 1 | 1,024 | 79.95 | 12.82 | 29.095 |
| 2 | 2 | 2,048 | 73.34 | 14.42 | 26.818 |
| 3 | 3 | 3,072 | 74.14 | 15.18 | 28.554 |
| 4 | 4 | 4,096 | 68.98 | 15.66 | 26.440 |

Fill rates include receipt reads and checkpoint maintenance. The final
column includes the refusal, full evidence reads, backup, verification,
stage, candidate verification, rotation, status/old replay checks and the
first fresh confirmed write and receipt lookup. These observations are
one sequential synthetic run, not a controlled segment-count comparison,
concurrent throughput estimate, downtime SLA or physical power-loss proof.

After the fourth rotation, a fresh write used one active slot. Reopen
verified all 4,097 receipt objects and exact RDF. Explicit compaction
merged four segments (4,096 archived receipts) into one in 0.097 s.
Reopen again verified all 4,097 receipt objects and exact RDF. A verified
portable backup and restore into a separate catalog repeated all 4,097
receipt lookups, sampled exact replay, unchanged HEAD during replay, and
the same final RDF SHA-256. The restored catalog passed native verification.

Reproduce with:
```sh
PYTHONPATH=python python tests/active_receipt_rotation_multicycle.py /path/to/triplebit --output /tmp/multicycle.json
```
[Raw timing and checkpoint samples](p3-receipt-rotation-multicycle-1m.json).
