# Full backup index verification: bounded sequential read-ahead

The [million-quad rotation qualification](p3-receipt-rotation-1m.md)
identified repeated complete backup checks as a substantial part of the
recovery window. This change reads contiguous index records in a fixed
4 KiB buffer and uses the existing bounded term descriptor cache during
full snapshot verification. Each consulted record is still decoded and
CRC-checked individually; term payloads are still materialized and
checksum-checked, lexical sort order and every posting/disk block are
still compared to the reconstructed graph, and cancellation checks remain.
No verification results are retained across calls, and there is no
catalog, backup format or rotation authorization change.

2026-12-24 UTC+08, Linux, same archived 1,000,016-quad fixture, alternating
baseline/candidate order (four timed observations per binary, after
one successful observation each). Before source `7f109ae` (native binary
unchanged from `21f2387`); candidate native differs only in the verification
read-ahead implementation. Both return the exact same archive ID and
graph count. Every input archive file has the same SHA-256 before and
after the timed run.

| Binary | Verification wall time, seconds | Median seconds |
|---|---|---:|
| Baseline | 5.2724, 5.4077, 5.4684, 5.2359 | 5.3400 |
| Candidate | 4.3254, 4.0294, 4.2678, 4.4186 | 4.2966 |

Median wall time decreased **19.54%** for this complete backup verification,
not for the entire end-to-end rotation. All 24 negative checks on a smaller
archive (first, middle and final records in term, lexical, incoming and
outgoing tables for both binaries) refused corrupted record CRCs with no
successful result; the restored fixture verified again. Native engine,
70-command inventory and full HTTP/SDK source regression all passed,
including existing index cancellation and receipt rotation tests.

```sh
PYTHONPATH=python python tests/benchmark_backup_index_verify.py \
  BASELINE_NATIVE CANDIDATE_NATIVE --output /tmp/backup-verify.json
```

[Paired raw summary](p3-backup-index-verify-buffer.json). This is synthetic,
single-host paired evidence, not a cross-engine or production SLA.
