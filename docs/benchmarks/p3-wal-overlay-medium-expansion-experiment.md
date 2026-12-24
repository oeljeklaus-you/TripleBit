# Managed writer medium-overlay expansion: not retained

2026-12-24 UTC+08, baseline `3fefc53`. Candidate allows the managed
bounded writer replay's unique 480-entry packed WAL overlay to grow to
2,048 entries, charging the extra 32 KiB against the available workspace;
the existing low-budget, shared-view and reader paths keep the original
scratch-tree spill. No persisted format, receipt or fsync change.
The isolated exact-tag/COW/low-budget/spill test passed.

Reuse the [write pipeline probe](p3-recorded-write-pipeline.md), ABBA
order at each of 65,536 and 1,000,000 base triples. 128 recorded commits
per arm, 16 deletes and 16 inserts, checkpoint every 64 writes outside
timing. All 1,024 receipt field sets and exact reopened RDF verified.
Exclude the first non-prestaged commit only from summaries.
At depths 48–63, the candidate is exercising the expanded packed tier.

Per-arm p50/p95, ms:

| Scale | Arm | Open/replay, all depths | Total, all depths | Open/replay, depth 48–63 | Total, depth 48–63 |
|---|---|---:|---:|---:|---:|
| 65,536 | baseline A | 7.67/44.58 | 30.58/181.61 | 18.65/108.61 | 46.43/324.49 |
| 65,536 | candidate A | 7.84/23.44 | 27.14/74.06 | 11.29/29.39 | 30.22/194.92 |
| 65,536 | candidate B | 6.35/17.00 | 20.78/39.50 | 10.48/24.71 | 27.65/45.13 |
| 65,536 | baseline B | 7.60/15.90 | 22.58/38.44 | 10.74/16.92 | 24.28/36.88 |
| 1,000,000 | baseline A | 10.97/40.07 | 49.83/184.25 | 16.06/65.82 | 44.84/229.01 |
| 1,000,000 | candidate A | 9.98/27.69 | 49.07/133.74 | 19.27/38.59 | 61.89/144.51 |
| 1,000,000 | candidate B | 8.59/31.99 | 40.00/148.54 | 19.48/51.14 | 67.70/182.39 |
| 1,000,000 | baseline B | 10.51/38.75 | 43.84/160.71 | 17.92/91.78 | 49.79/112.05 |

The candidate improved some aggregate medians and tails, but both
million-point deep-WAL write medians regressed from 44.84/49.79 ms to
61.89/67.70 ms. The second 65k order also regressed at deep WAL.
Substantial shared-host drift is visible. No reliable benefit at
the target depth, and allocating otherwise unnecessary dynamic
workspace could reduce acceptance near a memory boundary. Retain the
original production implementation; no performance improvement is
claimed. [Full raw column-oriented timing samples and binary hashes](p3-wal-overlay-medium-expansion-experiment.json.gz).
