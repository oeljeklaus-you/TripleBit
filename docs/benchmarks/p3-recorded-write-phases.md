# Fenced native write: receipt lookup and publication phase breakdown

2026-12-24 UTC+08, Linux -O2, source `8690aa9` plus an internal
successful-lookup completion hook. No validation, locking or sync is
removed. The hook does not read a clock or log from the engine; the
in-process benchmark supplies a callback. The existing write-phase
probe reports acquisition and durable publication.

Each fresh copy of the [real-history fixture](p3-cold-manifest-real-history.md)
contains 4,096 genuinely recorded native writes archived in one or 64
segments (the first inserts one triple, the rest of the historical writes
are RDF no-ops). Four trials in 1/64/64/1 order, 128 fresh fenced bounded
writes per trial, each deleting one prior value and inserting one new
value (first write inserts only). Maintenance runs each 64 writes outside
the sampled interval. Each version is obtained before timing. Each trial
verifies all 128 new receipt fields on reopen, all 4,096 archived IDs
remain present, the unchanged segment IDs, and exactly two RDF triples.
Total 512 changed writes; no concurrent clients and no HTTP overhead.

Ranges of per-trial p50/p95 (milliseconds):

| Phase | 1 segment p50 | 1 segment p95 | 64 segments p50 | 64 segments p95 |
|---|---:|---:|---:|---:|
| Entire write | 8.00–9.27 | 13.04–20.44 | 9.66–11.28 | 14.02–27.16 |
| Preflight receipt lookup | 0.082–0.089 | 0.179–0.198 | 0.456–0.481 | 0.784–1.751 |
| Pinned receipt lookup | 0.074–0.077 | 0.142–0.168 | 0.387–0.395 | 0.616–0.979 |
| Authoritative locked lookup | 0.082–0.089 | 0.139–0.274 | 0.456–0.494 | 0.781–0.965 |
| Publication lock acquisition | 0.007–0.010 | 0.012–0.031 | 0.009–0.012 | 0.015–0.032 |
| Lock acquired to durable HEAD publication | 2.14–2.60 | 3.69–6.77 | 2.73–3.24 | 4.08–7.05 |

The median of the *per-write* ratio of total lookup time to total write
time is 3.07–3.37% for one segment and 13.56–14.63% for 64 segments;
the p95 is 5.17–6.07% and 18.82–19.18% respectively. The locked lookup
accounts for median 3.58–4.03% / 15.51–16.95% of its own acquired-to-publish
interval. These are ratios calculated for each observation, not quotients
of latency percentiles. The locked lookup is included in the latter
interval; don't add them. The single-writer lock wait is not evidence
about competing writers. The remainder includes parsing, staging, sync,
publication, and other work; it is not all disk I/O. This identifies a
bounded optimization target in long receipt history, **not a TPS gain**
or a database performance claim.

Reproduce by compiling `tests/benchmark_recorded_write_phases.cpp` against
the instrumented core, making the actual-history fixture using
`tests/benchmark_cold_receipts.cpp setup-large`, and invoking the new
binary with SOURCE NEW_ROOT SEGMENTS 128 in the stated order. Use a new
target for each trial. Engine, 70-command CLI and source HTTP regressions
passed with the hook. [Raw observations](p3-recorded-write-phases.json).
