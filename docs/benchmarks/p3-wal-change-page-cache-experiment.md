# Scratch WAL overlay page cache: no reliable native write gain

2026-12-24 UTC+08, source `24aa3b9`. Experimental four-page
write-through cache for the unique mutable spilled overlay tree. Every
scratch write still reaches its anonymous file, shared readers use
the existing direct read path, and copied trees have independent cache
state. No change to WAL or HEAD persistence. Reuse the same immutable
[write pipeline seeds and test](p3-recorded-write-pipeline.md), two
scales in ABBA order, 128 genuine 16-delete/16-insert commits per arm.
All 1,024 fresh receipts and exact reopened RDF verified. First
non-prestaged write excluded only from timing summaries.

| Scale/metric | Baseline p50/p95 ms | Experimental p50/p95 ms |
|---|---:|---:|
| 65,536 open/replay | 2.58–3.33 / 5.49–7.30 | 2.94–2.98 / 6.08–7.93 |
| 65,536 entire write | 12.16–16.52 / 17.54–30.27 | 14.03–14.07 / 21.64–26.47 |
| 1,000,000 open/replay | 3.03–3.20 / 6.13–6.93 | 2.96–3.39 / 6.79–7.63 |
| 1,000,000 entire write | 12.57–13.85 / 17.87–20.74 | 13.81–14.74 / 21.12–25.32 |
| 1,000,000 open/replay at depth 24–31 | 4.90–5.15 / 6.92–8.87 | 4.76–4.98 / 7.07–10.40 |

Not a reliable median/tail benefit; shared-host drift is visible and
the million-point total write medians did not improve. Discard the
product change rather than increase complexity. Retain the new exact
ordered-tag, prior-value, split, copy-on-write and concurrent pinned
reader regression independently. [Raw timings](p3-wal-change-page-cache-experiment.json).
