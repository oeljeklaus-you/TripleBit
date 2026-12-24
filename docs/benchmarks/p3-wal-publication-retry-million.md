# WAL publication retry: million-point mixed-load follow-up

Same native binary and installed HTTP service as the
[65,536-point comparison](p3-wal-publication-retry-mix.md), existing
optional 1000 ms retry vs immediate deferral; no product default change.
1,000,000 static named-graph points plus eight rotating witnesses,
threshold 32, interval 1000 ms, timeout 5000 ms, four workers, 64 MiB
worker setting, 4096 receipt slots, ABBA, 60 seconds/arm, nonexclusive
CPU affinity 4–7, 20 offered recorded writes/s and 16 offered reads/s.
Each arm starts from the same exact checkpointed, vacuumed synthetic
fixture; both use identical recorded durable acknowledgement contracts.

| Order | Retry | Reads / 960 | Writes / 1200 | Compacted / deferred / skipped | End WAL | Write due p50/p95/p99 ms | Read due p50/p95 ms |
|---|---|---:|---:|---:|---:|---:|---:|
| 0 first | off | 959 | 1008 | 9/36/11 | 63 | 48.155/126.128/152.495 | 49.844/119.475 |
| 0 second | 1000 ms | 956 | 1111 | 27/0/30 | 34 | 40.251/104.416/122.467 | 41.537/81.585 |
| 1 first | 1000 ms | 960 | 1088 | 27/0/30 | 10 | 40.274/110.022/127.817 | 42.562/87.290 |
| 1 second | off | 960 | 1075 | 17/22/18 | 112 | 39.188/112.980/131.934 | 42.325/94.735 |

All 4,282 acknowledged writes/receipts and exact respective reopened
RDF verified; 3,835 completed reads. No attempted busy, conflict,
transport loss, maintenance failure or timeout. Retry completed 103
and 13 more write slots (+10.2% and +1.2%); all maintenance
deferrals vanished in these windows, with lower observed end depths
in both pairs. First pair retry completed three fewer read slots,
second pair equal. Whole-write service p50/p95/p99 ms:
43.830/91.009/128.229 and 37.844/79.554/101.892 (off);
39.275/73.488/94.204 and 38.668/78.479/100.775 (retry).
Observed write due median did not improve in the second pair.
Neither pair completed all offered work, and final RDF differs:
**not matched latency comparisons**, not maximum TPS, SLA or a
physical power-loss test. The opt-in retry has useful evidence under
these two synthetic scales, not enough to set a universal default.

The first attempt timed out in untimed full RDF export after the first
window (no verified arm or speed result). This run uses a bounded
300 s offline proof timeout for the larger fixture, the same exact
RDF comparison (not sampling) and complete receipt checks. Initial
seed is committed in 65,536-point chunks, checkpointed and vacuumed
before timing to bound historical fixture storage.

```sh
taskset -c 4-7 python -I tests/benchmark_recorded_wal_mix.py BINARY SERVE \
  --compare-publication-retry-ms 1000 --items 1000000 --seconds 60 \
  --read-rate 8 --write-rate 20 --threshold 32 --receipt-limit 4096
```

[Raw observations](p3-wal-publication-retry-million.jsonl).
