# Bounded packed intermediate WAL overlay

2026-12-24 UTC+08, baseline `e17c920` (product code `67dc180`).
A private medium tier stores 65–480 exact ordered triple tags in a
packed array instead of eagerly creating an anonymous scratch tree.
The already charged 64 inline entries (8 KiB) cover this representation
with bounded allocation slack; temporary conversion overlap is bounded
by the existing fixed disk scratch reserve. At 481 distinct tags the
existing scratch tree is constructed separately and receives the exact
tags. The public object/cursor layout, write budget accounting,
publication, persistent WAL format and durability remain unchanged.
Copy-on-write preserves prior medium views across mutation and spill.

## Native paired write pipeline

Same immutable [write pipeline seeds](p3-recorded-write-pipeline.md)
with 65,536 or 1,000,000 static triples and 16 changing edges. ABBA,
128 real fenced 16-delete/16-insert commits per scale per arm, checkpoint
every 32 outside timing. All 1,024 fresh receipts and exact reopened RDF
verified. Ranges of pre-staged (127/arm) p50/p95 (ms):

| Scale/phase | Baseline | Candidate |
|---|---:|---:|
| 65,536 open/replay | 2.691–2.842 / 5.877–6.130 | 2.223–2.262 / 4.734–6.894 |
| 65,536 entire write | 11.597–13.124 / 17.205–18.079 | 10.725–11.429 / 19.035–20.917 |
| 1,000,000 open/replay | 2.850–3.074 / 6.135–6.437 | 2.461–2.597 / 6.338–6.389 |
| 1,000,000 entire write | 11.654–13.178 / 18.336–18.885 | 12.945–13.206 / 19.560–21.637 |

Open/replay median improved in both orders (approximately 9–22%),
but whole-write and tail changes are mixed, and the million-point
entire write median is higher in one pair. Do not infer an unconditional
native write latency improvement.

## Fixed offered mixed HTTP observation

Same installed service, same 65,536 initial named-graph points and eight
rotating witnesses, 4,096 active receipt slots, automatic WAL maintenance
threshold 32, 20 offered recorded writes/s (eight deletes, nine inserts),
16 offered reads/s, 60 seconds per arm, nonexclusive CPU affinity 4–7,
two opposite orders. Same idempotent recorded acknowledgement contract
for both TripleBit builds.

| Order | Version | Reads / 960 | Writes / 1,200 | Missed writes | Write due p50/p95/p99 ms | Read due p50/p95 ms |
|---|---|---:|---:|---:|---:|---:|
| 0 first | Baseline | 960 | 1,046 | 154 | 37.207/117.037/132.856 | 40.319/90.997 |
| 0 second | Candidate | 960 | 1,110 | 90 | 38.360/105.891/120.351 | 39.856/82.036 |
| 1 first | Candidate | 960 | 1,081 | 119 | 32.033/117.001/135.634 | 36.123/93.997 |
| 1 second | Baseline | 953 | 1,036 | 164 | 46.507/122.604/169.263 | 48.723/138.795 |

All 4,273 acknowledged writes and receipts and the respective exact
reopened RDF were verified. No attempted busy, conflict, transport
loss, maintenance failure, or timeout. Candidate completed 64 and 45
more writes in the two offered windows (6.1% and 4.3% higher observed
completion count) and missed no read slots. Maintenance success counts
also differed (11/12 and 15/7), so these observations do not isolate a
general end-to-end effect. Both pairs are **not matched** for complete
offered work and final RDF; do not calculate a matched latency speedup.
This supports retaining the bounded replay improvement without an
observed offered-load completion regression in this case; neither
maximum TPS nor general latency, SLA, or physical power loss is proven.

The engine regression verifies medium and spilled exact tags, lower
bounds, copy-on-write, pinned concurrent reader and cross-tier promotion.
Engine, 70 CLI commands and HTTP regression passed. Reproduce the native
ABBA using the existing pipeline script. HTTP:
```sh
taskset -c 4-7 python -I tests/benchmark_recorded_wal_mix.py CANDIDATE SERVE \
  --baseline-binary BASELINE --items 65536 --seconds 60 \
  --read-rate 8 --write-rate 20 --threshold 32 --receipt-limit 4096
```
[Native raw observations](p3-wal-packed-medium.json) ·
[HTTP raw observations](p3-wal-packed-medium-http.jsonl).
