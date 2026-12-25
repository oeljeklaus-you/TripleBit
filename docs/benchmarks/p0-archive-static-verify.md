# Exact portable archive verification without eager graph materialization

December 25, 2026. Baseline local `6882d838678e97b20373e86bc1425ae5e42638de`
already has the streaming live checkpoint-only verifier; its archive verifier
still materializes an eager graph. Linux x86-64, GCC 14.2, same host and same
archive within each group. This experiment concerns read-only **verification**
of an existing portable archive, not archive creation, restore, materialized
archive queries, ordinary query performance, or WAL recovery.

Fixtures use the real managed dataset create/update/checkpoint/backup path.
Default graph has the selected large predicate plus two small predicates;
a second, named graph contains one triple. Whole-archive verification checks
every selected snapshot and all receipt references and returns exact graph
counts plus receipt usage. Scoped verification checks DEFAULT and returns the
exact pinned archive identity, graph and triple count. Each measured command
must match the baseline JSON and preserve the entire archive file manifest.
ABBA sequence for each scope (baseline, candidate, candidate, baseline); no
simultaneous regression or install jobs while measuring. Two samples per
implementation, wall-clock median; short timings can be noisy. Peak RSS is
the median sampled post-exec Linux VmHWM. The cap is actual CLI
`RLIMIT_AS` of 128 MiB, not RSS or algorithm workspace.

| Main predicate rows | Scope | Baseline s | Candidate s | Speedup | Baseline MiB | Candidate MiB | RSS reduction | 128 MiB baseline / candidate |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| wide-250000 | whole | 1.7473 | 1.1601 | 1.51× | 192.24 | 13.35 | 93.1% | failed / success |
| wide-250000 | scoped | 1.6098 | 1.0097 | 1.59× | 192.23 | 13.48 | 93.0% | failed / success |
| dense-1000000 | whole | 0.2852 | 0.0863 | 3.31× | 32.74 | 5.82 | 82.2% | success / success |
| dense-1000000 | scoped | 0.2055 | 0.0905 | 2.27× | 32.56 | 5.82 | 82.1% | success / success |
| wide-1000000 | whole | 12.4066 | 6.4174 | 1.93× | 755.53 | 13.41 | 98.2% | failed / success |
| wide-1000000 | scoped | 11.2805 | 6.2606 | 1.80× | 755.46 | 13.47 | 98.2% | failed / success |

Baseline binary SHA-256:
`fdf20923984c51ef0f6fccb5e4697b05c3bc521155070760196e2ce97c682f8c`.
Candidate binary SHA-256:
`cb2fa850bf22b935f1d80fe3bb80b1d4f2789e9159754aa837598083c0dd8026`.
Raw samples, scopes and exact archive receipts are in the adjacent JSON.

## Correctness and limits

- Reuse the exact v5 static verifier for non-materializing archive validation,
  whole archive inventory and receipt archive preflight. A new scoped API
  returns the count from that same checked archive identity, so the CLI
  `--with-triple-count` no longer opens an eager query store merely to count.
  Legacy/oversized lexical input retains exact eager compatibility.
- Both implementations reject 56 re-signed semantic corruption cases across
  the dense and wide 70k fixtures (seven mutations times whole/scoped times
  both executables). The unrelated selected graph remains independently
  verifiable; after restoring exact bytes, receipts and file manifests match.
  Scope failures never produce a partial success. The earlier archive
  index/payload-region regression also passed all 24 CRC-record and six
  re-signed term-checksum refusals. Raw small-fixture data accompanies this
  document; previous benchmark timing was run as a correctness check, not
  used as performance evidence.
- Native engine tests verify cancellation inside both scoped count and whole
  archive proof, and exact recovery afterward. The Linux 40 MiB fixture now
  verifies exactly, even for full graph counts and receipt usage; an impossible
  1 MiB cap still fails without output. The inherited-limit failure check in
  the active-WAL live verification path remains intact. Stale IDs and damaged
  files fail closed.
- Native/recovery/contention, dataset CLI, 71-command CLI surface, full
  source HTTP SDK and offline fresh-installed-wheel operator/receipt restore
  regressions passed. The archive creator, restore path, materialized archive
  query, and live active-WAL verifier retain existing behavior. No remote
  branch, database, or running service was changed.

## Reproduction

```sh
python3 tests/static_backup_verify.py /path/to/candidate/triplebit --baseline /path/to/6882d83/triplebit
python3 tests/static_backup_verify.py /path/to/candidate/triplebit --baseline /path/to/6882d83/triplebit \
    --scale wide 250000 --scale dense 1000000 --scale wide 1000000 --output archive-scale.json
```
