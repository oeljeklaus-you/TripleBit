# Full active receipt quota: explicit rotation qualification

2026-12-24 (UTC+08), Linux, candidate native/HTTP source `4f7a4b8`.
This is an opt-in disposable qualification, not a production SLA or an automatic rotation policy.

```sh
PYTHONPATH=python python tests/active_receipt_rotation_qualification.py build/triplebit --capacity 1024
PYTHONPATH=python python tests/active_receipt_rotation_qualification.py build/triplebit --capacity 4096
```

Both runs used authenticated HTTP, fenced writes, bounded data writes, exact version-pinned active pagination, a verified backup and staged/verified candidate, and explicit atomic rotation. Every active receipt was enumerated before rotation and retrieved by point lookup after reopening. A new ID at full capacity received HTTP 507 `write_receipt_capacity` without changing HEAD or RDF. A pre-rotation cursor was rejected after rotation with HTTP 409 `stale_dataset`; a fresh active page was empty. A new write succeeded after rotation. Four selected old IDs were replayed without changing receipt or active capacity; the final RDF contained exactly four statements, including three blank-node inserts before rotation and one after. The service was reopened and every archived receipt matched its original value.

| Active limit | Confirmed before rotation | Fill and enumerate (s) | Backup/stage/verify (s) | Rotation command (s) | Before first refusal to fresh write confirmed (s) | Archived receipt lookup after reopening |
|---:|---:|---:|---:|---:|---:|---:|
| 1,024 | 1,024 | 3.669 | 0.063 | 0.025 | 0.112 | 1,024/1,024 |
| 4,096 | 4,096 | 19.395 | 0.166 | 0.076 | 0.267 | 4,096/4,096 |

The measured interval includes the rejection, pinned backup, explicit candidate stage/verify, rotation, and successful new write. This single-writer rehearsal deliberately uses mostly no-op recorded requests against a tiny synthetic dataset; it does not establish a pause bound for million-quad databases, concurrent operators, slower disks, or power loss. WAL compaction does not free active receipt slots. Operators must choose a rotation window and maintain adequate cold-segment and backup capacity; a stale candidate must be reviewed again rather than silently published.
