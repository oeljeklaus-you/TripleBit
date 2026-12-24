# Append to a complete immutable active receipt tail

2026-12-24 UTC+08, Linux -O2; baseline `9cea680`. Each fresh
disposable catalog runs 1,024 fenced native recorded writes that each
delete one triple and insert one triple. Every 64 writes, the catalog
is checkpointed (16 checkpoints per fill). Each of two ID orders
(monotonic ascending and a fixed permutation) is measured in
baseline/candidate/candidate/baseline order. All 8,192 committed receipt
objects were checked against their returned fields, all active pages
passed rotation preflight, and each final RDF graph was exactly one
expected triple.

A strictly greatest ID after a *full* 32-record tail can use a new
singleton page without rewriting the complete immutable page into two
half-full pages. The existing tail is still verified before staging.
Internal insertion/split, pinned and locked receipt lookups, catalog
publication, quota and integrity rules are unchanged.

| Metric at 1,024 recorded writes | Monotonic baseline | Monotonic candidate | Permuted baseline | Permuted candidate |
|---|---:|---:|---:|---:|
| Active pages | 63 | **32** | 48 | 49 |
| Receipt objects (before vacuum) | 1,085 | **1,024** | 1,071 | 1,071 |
| HEAD bytes | 8,348 | **4,347–4,351** | 6,413–6,415 | 6,542–6,546 |
| p50 write (ms) | 6.77–7.23 | 7.37–7.38 | 7.49–7.68 | 7.73–7.86 |
| p95 write (ms) | 10.28–11.11 | 11.01–11.56 | 11.75–11.98 | 11.54–12.85 |
| Every-32nd boundary p50 (ms) | 7.96–8.57 | 6.82–7.55 | 6.94–7.59 | 7.29–7.44 |
| Fill seconds including maintenance | 7.69–8.17 | 8.27–8.36 | 8.45–8.69 | 8.64–9.08 |

Monotonic active pages fell by 49.2%, HEAD by about 47.9%, and
immutable file creation by 5.6%. The fixed permuted trace grew by one
active page, with unchanged object count. This is a **layout/metadata
efficiency improvement, not an established durable write TPS gain**:
median writes and wall fill time did not improve in these two paired
trials. Boundary intervals are sampled at every 32nd insertion and
are not a measurement of all baseline splits. No fsync or validation
has been removed. The fixture is tiny, uses sequential native commits
and independently constructed catalogs; it is not a production SLA.
The engine regression exercises interior split independently and verifies
full tail preservation, missing tail refusal without publication,
repair, exact historical receipts, and process termination before HEAD
publication and immediately after publication. The pre-publication crash
exposes neither RDF nor receipt and vacuum reclaims only staged objects;
the post-publication crash preserves both and the original receipt replays.
This is a process-crash test, not physical power-loss proof.

Reproduce by compiling `tests/benchmark_receipt_tail_append.cpp` against
each revision's core and running each binary with a new disposable
directory and either `monotonic` or `permuted`. Do not reuse a mutated
catalog. [Raw results](p3-receipt-tail-append.json).
