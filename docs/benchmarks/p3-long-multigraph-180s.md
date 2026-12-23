# 180-second fixed-arrival multi-graph workload

One candidate-only Linux cloud run, extending the
[75-second fixed-arrival workload](p3-long-multigraph-stress.md).
The 131,088-quad synthetic seed is identical. One writer offers 20 durable
recorded transactions/s (16 inserted and 16 deleted triples per
transaction); two concurrent snapshot readers each offer 8 queries/s.
Explicit receipt capacity is 4,096, and 64 evenly spaced WAL-only
maintenance slots use a 1,000 ms bounded publication retry.

```sh
/path/to/venv/bin/python tests/benchmark_bounded_multigraph_http.py \
  NATIVE NATIVE /path/to/venv/bin/triplebit-serve --candidate-only \
  --items 65536 --writes 3600 --write-interval .05 --read-rate 8 \
  --publication-retry-ms 1000 --receipt-limit 4096 --maintenance-passes 64
```

| Confirmed operations / offered | Due latency p50 / p95 / p99 (ms) |
|---|---:|
| Writes 3,598 / 3,600 | 12.905 / 25.309 / 38.918 |
| Reads 2,879 / 2,880 | 9.857 / 20.852 / 32.750 |

The offered 180-second window completed 19.989 confirmed writes/s.
Two write slots and one read slot were missed; no busy, conflict or
transport-loss response occurred. All 64 maintenance slots compacted,
with no deferred pass. Receipt occupancy was 3,598 / 4,096 (498 remaining).
P99 uses only the confirmed samples, not missed slots.

The harness verified all 3,598 exact insert/delete receipts, both absent
write IDs, every observed snapshot epoch, the complete catalog version
chain, exact final RDF on both sides of ordinary reopen/replay, and all
original confirmed IDs replayed without changing receipt usage or final
RDF. All assertions passed; seed was unchanged. Final sorted RDF SHA-256:
`a2a9ed69bf5f05b2ff5ca79f349fafe6d6ec1fd510186a6a81b9464b000d25c2`.

The final observed process peak RSS was 103,178,240 bytes (98.4 MiB),
with child peak RSS 26,025,984 bytes; catalog size was 56,140,910 logical
bytes / 86,913,024 allocated bytes. These are reported gauges and catalog
sizes, not host-wide memory or disk consumption.

This single longer qualification window is not a guaranteed 20-write/s
SLA, maximum throughput, a paired engine comparison, or proof of
physical power-loss durability. The two earlier 75-second samples also
showed meaningful tail variation. [Measured summaries and maintenance
receipts](p3-long-multigraph-180s.json) retain 15-second slices, missed
slot IDs, binary and raw-record digests.
