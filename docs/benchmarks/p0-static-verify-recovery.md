# Exact checkpoint-only managed verification (reconstructed from main)

December 25, 2026. Baseline `515ed085af5900810877ae6ad0cc65a1327fef5d`,
Linux x86-64, GCC 14.2, same host. This is new evidence from a separately
reconstructed candidate; it does not recover or establish the unpushed
older benchmark commits. It is integrity verification, **not SPARQL query,
write, import, backup creation, restore, or mixed-load performance**.

The fixture uses the real dataset-create, dataset-update and
dataset-checkpoint CLI paths, then checks the same pinned DEFAULT graph
with ABBA (baseline, candidate, candidate, baseline). Every result must
equal its exact expected versioned receipt. Each dataset also has two small
predicates around the large one and a UTF-8 literal. The manifest of all
dataset files is unchanged. Dense uses a compact dictionary and a unique
grid of subject/object pairs; wide uses distinct subject and object terms.
Times are wall-clock seconds, medians of two runs, without simultaneous
regressions. Peak memory is the median of the executable's sampled Linux
`VmHWM` after exec, not a Python-parent high-water mark. The 128 MiB column
is a real virtual address-space cap imposed by the CLI. Raw samples,
including wait4 peak and pinned receipts, are in the adjacent JSON.

| Fixture | Exact triples | Baseline s | Candidate s | Speedup | Baseline MiB | Candidate MiB | RSS reduction | 128 MiB baseline / candidate |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| wide-250000 | 250,002 | 1.9280 | 0.6739 | 2.86× | 192.24 | 13.43 | 93.0% | failed / success |
| dense-1000000 | 1,000,002 | 0.1165 | 0.0539 | 2.16× | 32.70 | 5.70 | 82.6% | success / success |
| wide-1000000 | 1,000,002 | 16.9816 | 5.9076 | 2.87× | 755.50 | 13.47 | 98.2% | failed / success |

Baseline binary SHA-256:
`e3f9a59331736304b143e9ea5a04654a33f5138afd589aab3fc47270e1500bcc`.
Candidate binary SHA-256:
`fdf20923984c51ef0f6fccb5e4697b05c3bc521155070760196e2ce97c682f8c`.

## Design and safeguards

- Only live managed, checkpoint-only v5 graphs with no active WAL use the
  new streaming verifier. Each sequential record is checked, all footer
  index entries are checked against exact decoded data and all checksums
  are verified. A strict full lexical index order proves distinct terms and
  complete dictionary coverage. Per-table pages are independent.
- Small reversed predicate pairs use a bounded swapped vector; compact
  dictionaries may use a dense bitmap; wider predicates use a bounded
  external sort with anonymous scratch files. Exact equality of both
  directions, all posting keys and degrees, and row count are required.
  A checksum cannot substitute for equality. Scope, reader pin, stop
  token, whole-catalog receipt coverage and no partial success remain.
- Legacy versions, exceptionally large lexical values, active WAL and
  backup/restore materialization retain the original exact path. There is
  no universal RSS promise for those paths. Anonymous scratch files require
  disk space; a refusal is never reported as successful verification.

## Reproduction

```sh
python3 tests/static_verify.py /path/to/candidate/triplebit --baseline /path/to/main/triplebit
python3 tests/static_verify.py /path/to/candidate/triplebit --baseline /path/to/main/triplebit \
    --scale wide 250000 --scale dense 1000000 --scale wide 1000000 --output results.json
```

Three smaller fixtures (small swapped pairs, 70,000 dense and 70,000 wide)
include seven re-signed semantic corruption variants each, including SO/OS
inequality with both the base and chunk CRC valid. Both executables refused
all 42 cases with no success receipt and passed again after exact original
bytes were restored. Native engine/recovery/contention, the 71-command
CLI surface, dataset CLI and source HTTP/SDK regressions passed. A fresh
offline wheel was installed in an isolated venv and its operator workflow,
receipt restore, recorded append and SDK checks passed. This result does
not imply throughput under concurrent writes or storage durability changes.

The final native test additionally creates a v5 snapshot with a real shared
6 KiB prefix and a 12.5 KiB literal, refuses a re-signed incorrect prefix
extent, and verifies a >1 MiB lexical value through the eager compatibility
path. The complete native suite and the final three synthetic corruption
fixtures were rerun after adding those tests. Raw small-fixture results are
in `p0-static-verify-recovery-smoke.json`.
