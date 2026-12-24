# Live snapshot reads through a planned cold receipt rotation

2026-12-24 UTC+08, Linux, candidate `536ea9a`, native SHA-256
`a9171caead995ddb460801a7a59808b4d1bf002453c8b913fc8fa37ba4853c73`.
One disposable 1,000,016-quad catalog, installed HTTP service with
authenticated fenced writes, 4,096 active slots, and two fixed-arrival
readers at 8 queries/s each. Prefill 3,072 actual recorded writes, then
offer 20 writes/s until 3,456 are confirmed; stop the sole writer
immediately at the configured warning of 640 remaining slots.
Readers continue through verified backup, stage, candidate verification,
rotation, binding/RDF confirmation and the first fresh confirmed write.
Resume with 384 further offered write slots.

| Read phase (classified by due time) | Confirmed / offered | Missed | Busy / timeout / transport loss | Empirical due-time p50 / p95 / p99 (ms) |
|---|---:|---:|---:|---:|
| Before writer pause | 308/308 | 0 | 0 / 0 / 0 | 6.427 / 13.748 / 19.614 |
| Writer pause | 639/640 | 1 | 0 / 0 / 0 | 5.759 / 35.853 / 97.447 |
| After resumption | 308/308 | 0 | 0 / 0 / 0 | 9.283 / 56.317 / 127.553 |

All 639 successful reads wholly inside the pause saw the exact frozen
epoch. All successful reads saw valid monotonically progressing,
consistent cross-graph snapshots. Percentiles are empirical order
statistics from 308–639 confirmed samples per phase; especially p99
is not a robust population-tail estimate. One missed read slot and
higher pause/post tail latency remain visible, even though no attempted
read returned busy, timeout or transport failure.

| Writer and maintenance phase | Outcome |
|---|---|
| Before pause, measured mixed window | 384/385 offered writes confirmed (one missed) |
| Paused | No fresh writes attempted; 3,456 archived receipts |
| Resumption including first confirmed write | 371/385 offered confirmed (14 missed) |
| Entire catalog including prefill | 3,827 confirmed, 371 active after rotation |
| WAL maintenance | 59/59 completed |

Elapsed coordinated pause to **first fresh write plus receipt readback**:
40.041 seconds; warning observation to that receipt: 40.035 seconds.
Measured components include pinned active enumeration/full RDF evidence
7.436s, backup 7.340s, backup verification 4.185s, staging 4.113s,
candidate verification 4.124s, rotation 4.850s, plus 7.993s
post-rotation RDF/receipt verification and other coordination/readback.
The pause is not an isolated lock duration or a customer downtime SLA;
read traffic remained offered throughout it. The warning threshold in
this deliberately immediate-pause test is not a recommended reserve
for continued admission: at 20 fresh IDs/s, 40.041 seconds corresponds
to about 801 incoming IDs, before alert/drain/safety margin.

Full verification passed. Reopening the installed service checked all
3,827 archived and active receipt objects and sampled exact original
replays; HEAD and exact final sorted RDF remained unchanged. The final
RDF SHA-256 was `b8f6dd33330e75dfe1aabdd60f37a1559055f32fa88bd4c3742cc411894b962b`.
The frozen RDF SHA-256 was `8a0fdabd0c41140b92dee539cf7d1be0803faa3d051806e41fef17e3497dcf6f`.

This test is distinct from the [180-second mixed load](p3-multigraph-1m-rss-180s-tail.md),
which did not rotate, and the [four-cycle qualification](p3-receipt-rotation-multicycle.md),
which was sequential. It is one synthetic test with comparable pre/pause/post
windows, not a controlled A/B experiment or capacity guarantee.

Reproduce using the installed wheel:
```sh
/path/to/venv/bin/python tests/active_receipt_rotation_live_reads.py \
  /path/to/triplebit /path/to/venv/bin/triplebit-serve --output /tmp/live-rotation.json
```
[Summary](p3-live-rotation-read-continuity-summary.json) and losslessly compressed
[raw events](p3-live-rotation-read-continuity.json.gz).
