# Multi-segment receipt lookup: anchored manifest reads

2026-12-24 UTC+08, Linux -O2, baseline `b8ff758`. Same actual-history
fixture and [instrumented phase benchmark](p3-recorded-write-phases.md):
4,096 real historical receipts in one or 64 cold segments. Independently
copy the source for each trial; 128 changed fenced native transactions
per copy, every 64 followed by maintenance outside the measured period.
Baseline/candidate/candidate/baseline, both layouts each round. All 1,024
writes verified the exact fresh receipts and final two triples; every
archived ID remained present, segment identities unchanged.

The multi-segment lookup holds a local directory descriptor and opens
each manifest with `openat`, uses a bounded fixed-size filename and
sorts a fixed array of digest views to detect duplicates. It opens and
checks every manifest, including after a hit, on every lookup; there is
no cross-call trust cache, and relevant leaf verification and duplicate
binding checks stay intact. Zero/single-segment lookup remains unchanged.

Ranges of per-trial p50/p95 (ms):

| 64-segment phase | Baseline p50 | Candidate p50 | Baseline p95 | Candidate p95 |
|---|---:|---:|---:|---:|
| Entire write | 10.80–11.37 | 8.41–9.53 | 15.55–16.76 | 12.50–12.52 |
| Preflight lookup | 0.413–0.451 | 0.288–0.294 | 0.700–0.870 | 0.462–0.588 |
| Pinned lookup | 0.376–0.387 | 0.263–0.263 | 0.609–0.743 | 0.464–0.470 |
| Locked lookup | 0.409–0.437 | 0.298–0.300 | 0.663–1.105 | 0.516–0.540 |
| Lock acquired to durable publication | 3.11–3.55 | 2.28–2.48 | 5.80–6.08 | 4.32–4.42 |

One-segment control: preflight p50 0.082–0.089 vs 0.081–0.086 ms;
pinned 0.075–0.076 vs 0.075–0.077 ms; locked 0.082–0.088 vs
0.082–0.084 ms. Entire write p50 8.77–9.59 vs 8.25–8.80 ms.
The 64-segment point lookup median fell roughly 27–35% consistently;
entire write medians also fell in these trials, but the uncontrolled
host/storage noise visible in the one-segment control means the full
write difference must not be attributed solely to this change. This is a
sequential real-history native write, not maximum TPS, concurrent HTTP
performance, a full-sized cold-history benchmark or a power-loss test.

The archive regression retains forged/missing/duplicate validation and
adds rejection of a missing later manifest and a later symlink after an
earlier hit. Archive, engine, 70 public CLI commands, and HTTP passed.
Reproduce using the same command as the phase benchmark and separate
targets for each version/layout. [Raw observations](p3-cold-manifest-dirfd.json).
