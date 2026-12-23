# Full snapshot verification: bounded dictionary payload read-ahead

Follow-up to the [index record read-ahead](p3-backup-index-verify-buffer.md).
Full verification reads the dictionary in ID order. The verification-only
path now uses one 4 KiB prefix payload page and one 4 KiB suffix payload
page, confined to the checked sequential snapshot byte range. A term that
crosses a page boundary is copied in bounded chunks. Every term descriptor
is still individually decoded and CRC-checked, all term location bounds
and per-term payload CRCs are checked, and every term is compared against
the reconstructed dictionary. The lexical, bucket, block and posting
checks and cancellation boundaries remain. The existing sparse/query
read path uses the original unbuffered payload reads; the optimization
does not cache a verification outcome, change the on-disk format, or
authorize rotation. It assumes the same immutable snapshot pin as the
previous implementation.

2026-12-24 UTC+08, same Linux host and same 1,000,016-quad archive, four
timed observations per arm after one successful observation each. The
baseline already includes index record read-ahead (`5864907`, source
unchanged at `40baa28`).

| Binary | Wall seconds | Median seconds |
|---|---|---:|
| Baseline | 4.2281, 4.5669, 4.6661, 4.3800 | 4.4734 |
| Candidate | 3.7592, 4.0602, 4.1832, 4.3959 | 4.1217 |

Median decreased **7.86%** on this paired verification workload. Each
success returned the identical archive ID and graph count, and file hashes
were unchanged. Both binaries rejected all 24 corrupted index record
checks and six additional term checksum corruptions with a recomputed
valid descriptor CRC. A separate fixture exercised a 6,000-byte common
IRI prefix and a 12,500-byte literal, with successful exact verification
before and after each corrupt-record test. The complete native engine,
70-command CLI and HTTP/SDK regressions passed, including existing
index verification cancellation checks. These are synthetic paired
measurements of full verification, not a guarantee of end-to-end rotation
time or production latency.

```sh
PYTHONPATH=python python tests/benchmark_backup_index_verify.py \
  BASELINE_NATIVE CANDIDATE_NATIVE --output /tmp/backup-payload-pages.json
```

[Raw paired summary](p3-backup-verify-payload-pages.json).
