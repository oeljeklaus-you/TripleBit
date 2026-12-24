# Native recorded write pipeline on two disk graph sizes

2026-12-24 UTC+08, Linux -O2, product code `67dc180`. Generate one
immutable checkpointed seed for each of 65,536 and 1,000,000 static
triples plus 16 epoch edges. Run two fresh copied catalogs per scale,
128 sequential fenced recorded writes per run, each with 16 deletes
and 16 inserts. Checkpoint every 32 commits outside the timed interval.
All 512 receipts are re-opened and checked, every distinct static point
and all 16 current epoch edges are verified, and each final RDF count
is exactly 65,552 or 1,000,016 as appropriate. No HTTP or concurrent
clients; no archived segments. Existing internal probe and recovery
hooks supply timings, with no product changes.

The first write in each trial is deliberately on the inline-to-paged
receipt path; exclude only that write from the phase summaries below,
not from raw data or correctness proof. Later writes pre-stage WAL,
receipt and candidate HEAD before acquiring the exclusive publication
lock. Intervals include intervening work, so they are not isolated
syscall measurements. Durability has not changed.

Ranges of per-trial p50/p95 for 127 pre-staged commits per trial (ms):

| Stage | 65,536 points p50/p95 | 1,000,000 points p50/p95 |
|---|---:|---:|
| Entire recorded write | 11.19–11.54 / 17.08–23.40 | 14.00–15.60 / 25.77–30.06 |
| Admission and parse until graph open | 0.18–0.21 / 0.38–0.40 | 0.19–0.24 / 0.41–0.81 |
| Disk graph open and committed WAL replay | 2.61–2.73 / 5.55–5.94 | 3.45–3.47 / 7.63–8.49 |
| Graph opened to WAL staging | 1.10–1.17 / 2.07–2.52 | 1.56–1.68 / 3.40–5.02 |
| WAL staging | 1.62–1.79 / 2.73–4.48 | 2.03–2.07 / 4.49–5.10 |
| WAL staged to publication lock request | 3.23–3.38 / 5.29–7.11 | 3.94–4.06 / 7.59–8.14 |
| WAL staged to receipt staged | 1.66–1.75 / 3.37–4.79 | 2.03–2.18 / 4.20–4.24 |
| Receipt staged to HEAD staged | 1.49–1.61 / 2.47–2.91 | 1.80–1.84 / 3.29–3.80 |
| Publication lock wait | 0.009 / 0.012–0.013 | 0.010 / 0.026–0.039 |
| Locked catalog validation | 0.035–0.036 / 0.083–0.096 | 0.035–0.036 / 0.098–0.134 |
| Validated to components synced | 0.83–0.98 / 2.63–2.66 | 1.18–1.20 / 3.19–3.47 |
| Components synced to published HEAD | 0.88–1.00 / 1.71–2.30 | 1.24–1.26 / 2.73–3.39 |

The median per-write time share for opening/replaying the graph is
22–23% and WAL-staged-to-lock is 28–29% on the million-point graph.
The latter includes receipt and HEAD staging; do not add overlapping
intervals. The first 0–7 WAL segments have median open/replay
0.99–1.08 ms, versus 5.69–5.96 ms at depths 24–31. This gives a
concrete target for improving verified WAL replay before considering
more invasive publication changes. Active lookup here is essentially
zero because monotonically fresh IDs fall after the current pages and
there is no cold history; don't generalize from that to the separate
[cold receipt timing](p3-recorded-write-phases.md). One-writer lock
wait is not concurrent contention. These are measured baseline phases,
not a speedup or TPS claim.

Reproduce with the private C++ driver `tests/benchmark_recorded_write_pipeline.cpp`,
compiled against the core (-O2). Run `setup SEED POINTS` then
`run SEED NEW_COPY POINTS 128 32` twice on fresh copies for each size.
[Raw timing samples](p3-recorded-write-pipeline.json).
