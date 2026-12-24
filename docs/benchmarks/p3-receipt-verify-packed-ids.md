# Exact packed ID uniqueness verification for full cold history

2026-12-24 UTC+08, Linux -O2. Same sealed synthetic archive as the
[manifest parser benchmark](p3-cold-manifest-views.md), 64 full segments,
4,096 receipts per segment, 262,144 total. The synthetic receipt records
are staged directly, not committed graph transactions. Baseline
`87a2540`; four fresh processes per binary, alternating
baseline/candidate/candidate/baseline twice. Every run fully verified
all manifest and leaf objects and the exact globally unique receipt IDs.

| Metric | Baseline | Candidate |
|---|---:|---:|
| Executable-image peak VmHWM | 37,228–37,232 KiB | **8,580 KiB** |
| Full disjointness check median | 325.522 ms | 261.877 ms |
| Full disjointness check range | 277.991–333.554 ms | 253.164–484.510 ms |

The full check stores the exact decoded 128-bit canonical request IDs
in a bounded local vector, with no hash collisions or probabilistic
membership. Sort and adjacent duplicate detection happen only after the
full manifest/leaf scans, with cancellation checks. The managed full
verification path and standalone archive disjointness proof use the
same structure. Catalog metadata, point lookup, rotation, durable
publication and corruption checks are not weakened.

Observed peak memory fell by about 77% in this isolated native
component test; one candidate timing was slower than all baseline
timings, so the small sample does not establish a tail-latency
improvement. The reported peak is a fresh Linux executable's VmHWM,
not aggregate backup/HTTP/host memory or a production SLA. Real
managed catalog checks and recovery are covered by separate regression
tests. The ID proof includes all 128 bits, extrema, malformed IDs,
duplicate detection, global capacity bound and cancellation.

Reproduce: build `tests/benchmark_cold_manifest_scan.cpp` to create
one disposable fixture (`setup`), then build
`tests/benchmark_receipt_verify_ids.cpp` against each revision's
header and core digest object (C++20, -O2, OpenSSL). Invoke each
binary as a fresh process against the same fixture in ABBA order
twice, without other timed work.
[Raw results](p3-receipt-verify-packed-ids.json).
