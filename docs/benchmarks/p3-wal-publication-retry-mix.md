# Automatic WAL publication retry under fixed offered mixed load

This compares the existing optional bounded publication retry (1000 ms)
against immediate deferral, on the **same** native binary and installed
service from 4ac9107. It does not change the shipping default.
65,536 static points plus eight rotating witnesses; threshold 32,
maintenance interval 1000 ms, timeout 5000 ms, four workers, 64 MiB
worker memory setting, 4096 receipt slots. Two opposite orders, 60 s
per arm, 20 offered recorded writes/s, 16 offered reads/s, nonexclusive
CPU affinity 4–7. Both configurations use identical recorded durable
acknowledgements and independently cloned exact initial RDF.

| Order | Retry | Reads / 960 | Writes / 1200 | Compacted / deferred / skipped | End WAL | Write due p50/p95/p99 ms | Read due p50/p95 ms |
|---|---|---:|---:|---:|---:|---:|---:|
| 0 first | off | 960 | 1074 | 12/31/13 | 98 | 49.549/111.719/123.228 | 49.551/80.291 |
| 0 second | 1000 ms | 960 | 1143 | 28/0/29 | 30 | 37.322/99.263/119.390 | 38.955/73.086 |
| 1 first | 1000 ms | 960 | 1139 | 28/0/29 | 30 | 31.959/101.196/119.686 | 32.738/73.532 |
| 1 second | off | 960 | 1028 | 11/33/12 | 21 | 42.461/122.637/148.790 | 45.606/102.426 |

All 4,384 acknowledged writes/receipts and each arm's exact reopened
RDF verified. All reads completed. No attempted busy/conflict/transport
loss or failed/timeout maintenance runs. Retry completed 69 and 111
more write slots (+6.4% and +10.8%); deferred passes fell from 31/33
to zero. Both arms with retry ended at 30 WAL segments, but the off
arms ended at 98 and 21; do not claim uniformly lower final depth.
Observed service write p50/p95/p99 ms:
45.359/75.507/85.562 and 40.141/91.893/113.319 (off);
36.496/68.383/80.649 and 31.597/68.715/84.825 (retry).
There are fewer than 1000 reads per arm, so read p99 is not reported.

Both pairs missed offered write slots and final RDF differs; these are
**not matched latency comparisons**. No maximum TPS, general SLA,
or physical power-loss guarantee is inferred. The result supports
evaluating the opt-in retry for this maintenance-constrained workload;
a larger graph and other write rates still require validation.

```sh
taskset -c 4-7 python -I tests/benchmark_recorded_wal_mix.py BINARY SERVE \
  --compare-publication-retry-ms 1000 --items 65536 --seconds 60 \
  --read-rate 8 --write-rate 20 --threshold 32 --receipt-limit 4096
```

[Raw observations](p3-wal-publication-retry-mix.jsonl).
