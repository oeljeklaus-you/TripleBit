# Cold manifest scan: actual recorded-write history requalification

2026-12-24 UTC+08, Linux -O2. Baseline source `35ab2a8`, candidate
`45216cd`. In addition to the
[full sealed synthetic segment parser benchmark](p3-cold-manifest-views.md),
run the existing [actual-history fixture](cold-receipt-compaction.md#full-size-history-qualification)
with the baseline and candidate binaries, on the identical stored files.
Each of two source layouts contains 4,096 genuine fenced native recorded
writes (one segment of 4,096 or 64 segments of 64); the first write inserts
one triple, subsequent writes are RDF no-ops. Fresh no-op writes use separate
scratch copies. Four alternating baseline/candidate/candidate/baseline
trials, 120 observations per operation and mode per trial.

Ranges of per-trial p50/p95 in milliseconds:

| Segments / worker / operation | Baseline p50 | Candidate p50 | Baseline p95 | Candidate p95 |
|---|---:|---:|---:|---:|
| 1 ordinary hit | 0.135–0.137 | 0.118–0.120 | 0.215–0.241 | 0.153–0.213 |
| 1 ordinary replay | 0.134–0.135 | 0.116–0.117 | 0.189–0.217 | 0.174–0.233 |
| 1 bounded hit | 0.136–0.153 | 0.117–0.120 | 0.242–0.312 | 0.157–0.301 |
| 1 bounded replay | 0.135–0.139 | 0.115–0.117 | 0.252–0.276 | 0.146–0.178 |
| 64 ordinary hit | 0.476–0.518 | 0.448–0.457 | 0.575–1.215 | 0.923–2.518 |
| 64 bounded hit | 0.466–0.535 | 0.425–0.444 | 0.970–1.706 | 0.603–0.725 |
| 64 ordinary fresh no-op write | 6.069–6.406 | 7.416–7.572 | 8.420–11.145 | 10.100–11.864 |
| 64 bounded fresh no-op write | 5.916–6.066 | 5.895–6.842 | 8.787–9.767 | 8.906–10.904 |

Known lookup medians improved in both layouts, while tails varied and
the ordinary fresh-write median increased; **no durable write throughput
improvement is established**. Full-size 64-segment byte parsing is a
different workload from 64 small real segments. Fresh-write intervals
include durable publication but exclude version acquisition. These are
warm, sequential one-triple catalog observations, not broad RDF workload
or HTTP performance estimates.

Both workers performed real point lookups/replays and checked fresh write
counts. The candidate also re-read all 4,096 receipts in both source layouts
with the existing field comparison command against the same source directory;
this is a same-source requalification, not a cross-binary record comparison.

Reproduce by building `tests/benchmark_cold_receipts.cpp` using the respective
revision's core. Create the fixture with baseline `setup-large`, then
`run-large 0 120` with baseline/candidate and `run-large 1 120` with
candidate/baseline, against the same fixture. [Raw results](p3-cold-manifest-real-history.json).
