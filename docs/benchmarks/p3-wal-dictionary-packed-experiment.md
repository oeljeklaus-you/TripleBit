# Packed medium WAL dictionary metadata experiment (not retained)

The candidate retained 65–224 term index metadata entries and a
512-slot hash table in the already charged 8 KiB allowance before
spilling to the original file-backed hash index. Term bytes remained
in the same append-only file; copy-on-write, exact ID/spelling
checks, public layout, persistent WAL, sync and validation were
unchanged. **The candidate was reverted**, as the end-to-end
improvement was not repeatable.

Same fresh copies of a checkpointed 65,536-point named graph and eight
witnesses, ABBA, 128 recorded writes and 128 exact reads per arm,
eight deletions and nine insertions per write, including a fresh
ledger subject and evolving epoch term. In the control a full
checkpoint at every 16 writes is outside request timing; the
accumulating arms reach 128 WAL segments without checkpoint.
All 1,024 acknowledged writes/receipts, 1,024 exact reads and final
65,672 RDF rows per arm verified, same final digest, full verification.
Native protocol round-trip (no HTTP), shared host affinity 4–7.
Median/p95 milliseconds:

| Mode | Arm | All write | All read | Accumulating epochs 33–112 write | Accumulating epochs 33–112 read |
|---|---|---:|---:|---:|---:|
| checkpoint16 | Base 1 | 2.932/6.316 | 1.670/4.662 | – | – |
| checkpoint16 | Candidate 1 | 2.158/4.400 | 1.391/3.300 | – | – |
| checkpoint16 | Candidate 2 | 2.131/6.464 | 1.263/6.261 | – | – |
| checkpoint16 | Base 2 | 2.145/6.495 | 1.355/2.647 | – | – |
| accumulating | Base 1 | 9.732/21.958 | 8.033/17.655 | 11.012/20.421 | 8.921/16.117 |
| accumulating | Candidate 1 | 9.620/24.133 | 7.144/19.731 | 10.741/24.133 | 8.521/19.731 |
| accumulating | Candidate 2 | 9.485/22.858 | 7.430/17.639 | 11.186/22.858 | 8.508/15.976 |
| accumulating | Base 2 | 9.122/19.432 | 7.164/18.316 | 10.019/17.961 | 8.642/14.420 |

The accumulating write median worsened in one pair, and p95
worsened in both; medium-depth read medians fell slightly but tails
rose in both orders. Even the unchanged shallow control varied.
No HTTP performance gain is claimed. Retain the regression covering
224-entry boundary, divergent local IDs, concurrent pinned immutable
reads during growth, spill and lexical ordering. Candidate engine,
70 CLI commands and HTTP passed; original engine also verified with
the retained test.

[Raw observations](p3-wal-dictionary-packed-experiment.jsonl).
