# Exact active-WAL managed verification without eager base materialization

December 25, 2026. Baseline local `97b320dff56ea22ddf5f2842893c6bf7ce01e890`
(the measured binary is the preceding archive-verification code, with the
97b320d change limited to Python tests). Linux x86-64, GCC 14.2, same host.
This experiment covers read-only integrity verification of a pinned live
v5 checkpoint and its two committed WAL segments, **not** ordinary queries,
write throughput, WAL recovery, checkpointing, backup creation or restoration.

Each fixture has a large predicate and two smaller predicates, then two
real mixed DELETE/INSERT transactions (24 base deletions, 32 additions,
eight of those additions deleted and four base rows reinserted). The final
expected count is checked with independent eager dataset-info. Baseline
returns the existing versioned scoped receipt; candidate also returns the
exact same-generation triple count via `--with-triple-count`. The whole
directory file manifest stays unchanged. ABBA sequence, no concurrent
regression or installation jobs during timing. Wall-clock seconds and
sampled post-exec Linux VmHWM are medians of two samples per implementation;
short timings are noisy. The 128 MiB cap is actual CLI RLIMIT_AS, not RSS
or internal workspace.

| Fixture | Exact triples | Baseline s | Candidate s | Speedup | Baseline MiB | Candidate MiB | RSS reduction | 128 MiB baseline / candidate |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| wide-250000 | 250,006 | 2.1019 | 0.6792 | 3.09× | 192.34 | 13.45 | 93.0% | failed / success |
| dense-1000000 | 1,000,006 | 0.5224 | 0.0760 | 6.88× | 32.74 | 5.79 | 82.3% | success / success |
| wide-1000000 | 1,000,006 | 7.7975 | 4.1777 | 1.87× | 755.92 | 13.49 | 98.2% | failed / success |

Baseline binary SHA-256:
`cb2fa850bf22b935f1d80fe3bb80b1d4f2789e9159754aa837598083c0dd8026`.
Candidate binary SHA-256:
`b85424f77873ff893593a2ee371e8227fff368578b8849b722f1cecb27d39d89`.
Raw samples and exact pinned success receipts are in the adjacent JSON.

## Exactness and compatibility

- Full static v5 validation establishes the pinned base and its counts,
  not merely the footer or checksums. Verification then streams the normal
  WAL lexer, generation/sequence/batch/CRC checks and applies exact RDF
  set effects. Missing DELETE, unknown terms and duplicate INSERT are
  no-ops, and repeated mixed updates are checked against pending state or
  exact bound base membership. This is verification-only behavior; normal
  query and writer replay retain their original paths.
- A finite 32 MiB charged replay workspace is used. Only the typed budget
  exhaustion condition may fall back to eager exact verification (legacy
  or exceptionally large base terms also retain eager compatibility).
  Corruption and cancellation never become successful partial checks.
  Linux process caps remain in force on fallback.
- The real two-segment fixture, re-signed redundant/absent/unknown/toggled
  edits and RDF aliases, independent expected Python set and exact eager
  RDF export, and over 600 distinct spilled dictionary/overlay keys matched.
  Across the semantic regression, both executables and candidate-specific
  scope/version paths refused 25 damaged cases. Unrelated selected graph
  remains independently verifiable; retry after exact restoration succeeds.
- Linux CLI exact active-WAL fixture succeeds at 40 MiB. Valid-CRC 12 MiB
  lexical WAL exercises the eager budget fallback, succeeds at 256 MiB,
  refuses inherited 40 MiB, and rejects corrupted fallback CRC. HTTP
  operator verifies the prior 64 MiB case, and a genuine lexical fallback
  case succeeds at 256 MiB, returns HTTP 422 at 32 MiB while unrelated
  default scope still succeeds, and preserves cancellable admission and
  timeout 504. Native stop during WAL payload refill refuses partial success;
  retry proves the expected 1,499 count.
- Full native/recovery/contention regressions, all 71 public CLI commands,
  dataset CLI, full source HTTP and SDK with no PYTHONPATH, and a fresh
  offline installed HTTP/SDK operator workflow passed. The optional RDF
  parser is unavailable locally; no cross-platform remote CI or release is
  implied. The new live scoped count is opt-in, and old receipt bytes and
  user data are unchanged. Materializing APIs and vacuum remain unchanged
  in this round. No remote branch was changed.

## Reproduction

```sh
python3 tests/live_wal_verify.py /path/to/candidate/triplebit --baseline /path/to/97b320d/triplebit
python3 tests/live_wal_verify.py /path/to/candidate/triplebit --baseline /path/to/97b320d/triplebit \
    --scale wide 250000 --scale dense 1000000 --scale wide 1000000 --output wal-scale.json
```
