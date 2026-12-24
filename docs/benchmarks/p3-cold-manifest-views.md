# Sparse cold receipt manifest verification

2026-12-24 UTC+08, Linux -O2. Same sealed 64-segment fixture for both
binaries. Each segment contains 4,096 synthetic receipt records (262,144
total). These records are constructed directly through the archive
component's native staging path; they are **not** committed graph writes.
Both binaries independently validate the complete disjoint history before
timing point reads. The baseline is source commit `35ab2a8`.

A point lookup still opens and checks every referenced manifest, validates
its digest, length, version, counts, boundaries, ordering and every leaf
reference, then validates the selected leaf. A shared parser now passes
views into the checked buffer rather than allocating each unrelated
reference. No checked buffer or parsed data is cached across lookups; no
dataset locking, authoritative recheck or full archive validation changes.

Two alternating baseline/candidate/candidate/baseline runs, each with
100 observations per operation and reference-count combination. Table
shows ranges of per-run statistics in milliseconds, not pooled quantiles.

| Segments | Operation | Baseline p50 | Candidate p50 | Baseline p95 | Candidate p95 |
|---:|---|---:|---:|---:|---:|
| 1 | Outside absent | 0.081–0.081 | 0.071–0.071 | 0.102–0.125 | 0.092–0.101 |
| 1 | Interior gap | 0.101–0.102 | 0.090–0.090 | 0.143–0.161 | 0.125–0.136 |
| 1 | Spread hit | 0.101–0.102 | 0.090–0.090 | 0.148–0.163 | 0.114–0.134 |
| 8 | Outside absent | 0.672–0.680 | 0.585–0.586 | 0.761–0.944 | 0.675–0.691 |
| 8 | Interior gap | 0.701–0.720 | 0.606–0.606 | 0.870–1.047 | 0.705–0.707 |
| 8 | Spread hit | 0.698–0.729 | 0.606–0.607 | 0.848–1.039 | 0.655–0.685 |
| 64 | Outside absent | 5.636–5.946 | 4.760–4.852 | 6.105–6.782 | 5.400–5.563 |
| 64 | Interior gap | 5.597–5.842 | 4.810–4.893 | 6.430–6.466 | 5.325–5.474 |
| 64 | Spread hit | 5.591–5.831 | 4.935–4.946 | 6.060–7.790 | 5.545–6.262 |

This isolates archive point scanning of warm files in one process. It
does not establish a whole-transaction throughput improvement, cold disk
latency, HTTP SLA or a power-loss result. The selected leaf is opened only
after the entire manifest is checked. The regression also rehashes a
malformed final reference and requires both an early hit and absent lookup
to reject it, as well as a lookup with an earlier successful segment.

Reproduce using each revision's header and digest implementation to build
the same `tests/benchmark_cold_manifest_scan.cpp` (C++20, include paths
`include`, `src`, linked with the core digest object and OpenSSL).
Run `baseline /tmp/new-fixture setup`, then
`baseline /tmp/new-fixture run 100`, candidate, candidate, baseline.
Use a new disposable path, the same host, and no overlapping workload.
[Raw observations](p3-cold-manifest-views.json).
