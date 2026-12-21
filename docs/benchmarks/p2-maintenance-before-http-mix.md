# Managed HTTP load after selective maintenance

This is an equal-offer, single-host **synthetic** comparison of three
starting storage layouts: no maintenance, WAL-only compaction, and a
full checkpoint. The latter two use a 64-segment floor to target only
the hot graph. Neither maintenance operation runs during the measured
read/write window.

The fixture has 16,384 static hot points, 12 shallow named graphs with
4,096 points each, a registered empty graph and the empty default
graph. The hot graph starts with 96 segments; the shallow graphs have
one each. The WAL-only profile reduces the hot chain to one segment
without rewriting any base. The full checkpoint folds the hot WAL into
a new base; the shallow chains are unchanged in both cases.
All profiles use clones of the same committed fixture and the same
binary, HTTP workers, write encoding and request schedule.

```sh
mkdir -p ./mixed-scratch
PYTHONPATH=python taskset -c 0,1 python3 tests/benchmark_threshold_maintenance_mix.py \
  build/triplebit --scratch ./mixed-scratch --seconds 30 --arm-journal ./arms.jsonl
```

Use CPUs available to the test. The journal path must not exist.
For a correctness smoke test use `--seconds 2`, not for latency claims.
HTTP timings run from the scheduled due time through the successful
response. Maintenance wall time is separate. No failed write is retried.
Only compare the profiles when `matched=true`; an incomplete arm or a
difference in reopened data invalidates an equal-completion claim.

## Observed candidate run

Candidate `7df095f` (the CLI SHA-256 was
`04000483646bbb68244b804b680f861398352c0506cfa084411e00dc43688910`).
Two opposite orders, 30 seconds each. Every arm completed all 360
point reads and 60 durable writes. A fresh native process verified 15
registered graphs and the same 65,617 quads, including all 60 write
witnesses, with identical sorted RDF SHA-256
`4ceeca42339ff1f39759753aafb26a050c21bb5c3bdff201bd2518fafdc6f924`.

| Order | Profile | Read p95 (ms) | Write p50 (ms) | Maintenance CLI wall (ms) |
|---|---|---:|---:|---:|
| None → WAL → full | None | 15.662 | 43.385 | — |
| None → WAL → full | WAL only | 13.189 | 18.226 | 35.213 |
| None → WAL → full | Full | 16.286 | 20.734 | 116.057 |
| Full → WAL → none | Full | 17.462 | 19.946 | 78.154 |
| Full → WAL → none | WAL only | 15.342 | 19.262 | 41.960 |
| Full → WAL → none | None | 21.428 | 45.285 | — |

WAL-only had a lower point-read p95 than no maintenance in both orders.
Full checkpoint read p95 went in opposite directions; it did not show a
repeatable improvement here. Write p50 was lower after both maintenance
modes. There are only 60 write samples per arm; no write tail percentile,
production target, concurrency during maintenance, or capacity limit is
claimed.
