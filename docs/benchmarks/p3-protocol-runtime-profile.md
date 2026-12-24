# Omit unused explanatory plans for streaming disk point reads

2026-12-24, base `714ac40` (product binary `a3eba71`). The
streaming protocol consumes rows and profile runtime resource metrics,
not the explanatory plan. Limit the change to a single basic disk
pattern with no complex algebra/sort/distinct; preserve full profiling
for other cases and all explicitly requested explain/profile commands.
Neither the query's execution cursor nor its record/term/chunk checks
are bypassed. No timeout or workspace admission change.

Two sequential ABBA runs: same frozen 65,536 and 1,000,000 point
datasets, 20 warmups then 1,000 exact rows per arm (16,000 measured
rows total). All immutable HEAD checks and 64 real locked-timeout /
same-worker successful-read sequences passed. p50/p95 ms:

| Scale | Pair | Baseline | Candidate |
|---:|---|---:|---:|
| 65,536 | first A | .7819 / 5.0389 | .5588 / 2.8118 |
| 65,536 | first B | .4112 / 2.5202 | .4282 / 2.1542 |
| 1,000,000 | first A | 3.7924 / 27.2817 | .5039 / 2.7488 |
| 1,000,000 | first B | .6409 / 2.9943 | .6107 / 3.3204 |
| 65,536 | repeat A | 1.0339 / 7.0243 | .5051 / 3.2984 |
| 65,536 | repeat B | 1.0206 / 7.6037 | .8224 / 11.4076 |
| 1,000,000 | repeat A | 1.7861 / 15.751 | .5250 / 2.5195 |
| 1,000,000 | repeat B | .6788 / 3.8020 | .9877 / 6.7380 |

The reversed million-point tails worsened in both sequential runs.
First-arm baseline drift is pronounced; neither the apparent multi-x
gains nor the sequential tail changes are a reliable universal result.

An additional two live workers, alternating which binary sees each
exact key first, with reversed launch order in round two, balances
warming independently for hot and rotating keys. 8,000 additional
exact rows, HEAD unchanged. p50/p95 ms:

| Scale | Round | Baseline | Candidate |
|---:|---|---:|---:|
| 65,536 | 0 | .6847 / 3.5458 | .6110 / 3.8175 |
| 65,536 | 1 | .5591 / 2.1920 | .4831 / 2.1397 |
| 1,000,000 | 0 | .5683 / 2.3215 | .5363 / 2.1600 |
| 1,000,000 | 1 | .6904 / 3.4417 | .7216 / 3.1492 |

Median improves in three of four and p95 in three of four interleaved
pairs; the reversed million-point p95 regression did not recur.
Record all adverse observations. Do not claim general latency gains.

Deterministic storage work (the diagnostic patch in the preceding
point-phase report, 4,000 additional exact checks, not latency evidence):
median read calls / records / lower bounds per query.

| Scale | Key population | Baseline | Candidate |
|---:|---|---:|---:|
| 65,536 | hot | 211 / 170 / 8 | 146 / 105 / 3 |
| 65,536 | rotating | 207 / 166 / 8 | 144 / 103 / 3 |
| 1,000,000 | hot | 267 / 218 / 8 | 181 / 132 / 3 |
| 1,000,000 | rotating | 262 / 214 / 8 | 179 / 130 / 3 |

Every group has 30–32% fewer read calls and 62.5% fewer lower bounds;
lexical lookups, block loads and returned-term loads unchanged.
Retained for deterministic elimination of redundant explanatory I/O,
with mixed wall-time evidence, not a competing-engine speed claim.

Native engine tests (including exact SELECT/ASK, repeated variables,
offset/limit/missing constants, complex queries and named graphs,
profile accounting, explicit plan and cancellation), 71 CLI checks,
guarded recorded HTTP, guarded SDK and full installed HTTP/SDK passed.
Optional multipart RDF parser was unavailable locally.

Reproduce sequential results with
`tests/benchmark_resident_worker_deadline.py`; the interleaved driver is
`python tests/benchmark_protocol_runtime_profile.py BASE CANDIDATE SEED_ROOT`.
For nested measurements, apply the [phase diagnostic patch](p3-protocol-point-phase-diagnostic.patch)
to separate baseline and candidate checkouts (adapt the CLI profile call
to the candidate). Run `tests/benchmark_protocol_point_phase.py`.
[Raw results and binary hashes](p3-protocol-runtime-profile.json.gz).
