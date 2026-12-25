# Exact low-memory verification before managed vacuum

December 25, 2026. Baseline local `31ebf9ca1798b094b9ca13c3c1c715509a19ac92`,
Linux x86-64, GCC 14.2, same host. The only product change is replacing
an eagerly materialized, subsequently discarded graph in the vacuum
prepare path with the previously qualified exact count-only verifier.
All locks, version guards, receipt and cold object checks, file identity
comparisons, owner/reclamation policies, observer events and durability
steps are unchanged. The following measurements are **full vacuum
dry-run wall time**, not unlink throughput or lock-hold duration.

Fixtures use the actual managed create/update/checkpoint/update workflow.
Each graph has a large predicate and two small predicates, followed by
two genuine live WAL segments. The in-use checkpoint and WALs are
verified; retired obsolete components are counted without reclaiming
them during measurement. All preview receipts are byte-equivalent
in meaning (version, count, logical bytes and owner flag) and full file
manifests unchanged. ABBA in each fixture, no parallel regressions.
Median of two wall-time samples and executable's sampled post-exec Linux
VmHWM. The 128 MiB limit is an inherited process RLIMIT_AS applied by
the benchmark runner, not a vacuum CLI option nor an RSS cap.

| Fixture | Exact live triples | Baseline s | Candidate s | Speedup | Baseline MiB | Candidate MiB | RSS reduction | 128 MiB baseline / candidate |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| wide-250000 | 250,003 | 1.9029 | 0.9144 | 2.08× | 192.30 | 13.36 | 93.1% | failed / success |
| dense-1000000 | 1,000,003 | 0.1937 | 0.1329 | 1.46× | 32.55 | 5.67 | 82.6% | success / success |
| wide-1000000 | 1,000,003 | 8.9745 | 3.4800 | 2.58× | 755.46 | 13.52 | 98.2% | failed / success |

Baseline binary SHA-256:
`b85424f77873ff893593a2ee371e8227fff368578b8849b722f1cecb27d39d89`.
Candidate binary SHA-256:
`ece4ed96358b1cab5dca457fc8771db2c44031ce01f2f202d4b1535a46f7ed2f`.
Raw samples and exact preview receipts are in the adjacent JSON.

## Reclamation safety

- Both policy modes (exclusive and verify-before-exclusive), both
  dry-run and actual vacuum, and both executables refused an active WAL
  CRC error and a re-signed SO/OS disagreement on the two 70k shapes:
  32 corruption refusals total, none returning a successful receipt or
  changing any file. A stale version is independently refused.
- In fresh synthetic copies actual reclamation removed exactly the
  previewed number of files, preserving every live base/WAL, catalog,
  lock file and unrelated foreign note. Remaining file manifests and
  exact eager RDF exports agree across both policy modes and both
  implementations. The verified catalog token is unchanged, and a
  second reclamation removes zero files.
- Existing native vacuum race/defer, ordinary recovery and concurrency
  checks passed. The separately compiled cold-receipt vacuum test
  passed: preview count/bytes match actual, unverified objects and a
  shared leaf are retained, protected old backup is restorable;
  rotation/compaction/backup refuse GC, first-stage and unlink
  SIGKILL recovery, stale token, directory/manifest replacement and
  corrupt live component are safely handled, portable 65-receipt
  restore still succeeds.
- All 71 CLI surface checks, dataset CLI, full source HTTP/SDK and
  fresh isolated installed operator workflow passed. Optional RDF
  parser unavailable locally; no remote CI or release claim.
- Full exact v5 base and active-WAL proof is unchanged from its
  qualified path; supported cases are bounded-workspace, larger
  lexical terms and unsupported legacy formats retain eager fallback.
  Vacuum is not a hard process cap; time and memory may differ
  significantly for fallback or for actual reclamation. No user
  dataset or remote branch was changed.

## Reproduction

```sh
python3 tests/vacuum_verify.py /path/to/candidate/triplebit --baseline /path/to/31ebf9c/triplebit
python3 tests/vacuum_verify.py /path/to/candidate/triplebit --baseline /path/to/31ebf9c/triplebit \
    --scale wide 250000 --scale dense 1000000 --scale wide 1000000 --output vacuum-scale.json
```
