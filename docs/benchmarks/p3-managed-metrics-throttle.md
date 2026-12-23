# Limit repeated managed-catalog metadata scrapes

The [previous scrape benchmark](p3-managed-metrics-scrape.md) measured
the CPU and wall-time cost of repeatedly spawning a bounded metadata
probe. Limit only metrics-triggered probes to one attempt per second.
A quicker scrape returns ordinary service metrics, marks its managed
metadata as throttled and unobserved, and omits the counts. There is
no stale count replay or bypass of the shared readiness probe. Explicit
readiness and selected-graph diagnostics retain their original behavior.

Repeat the same 64 named-graph, 65 WAL fixture, installed-wheel/native
configuration and read-only authenticated workload. Here the baseline
already has managed metadata probes; the candidate adds rate limiting.

```sh
TMPDIR=/path/to/ext4 taskset -c 4-7 python tests/benchmark_managed_metrics_scrape.py \
  /path/to/triplebit /path/to/unthrottled-installed-package \
  /path/to/throttled-installed-package --graphs 64 --samples 400 --repeats 2 \
  --throttle-comparison
```

| Trial | Service | Serial scrape p50 / p95 ms | Burst scrape p50 / p95 ms | Concurrent ASK p50 / p95 ms | Observed serial/burst scrapes (400 each) |
|---|---|---:|---:|---:|---:|
| 0 | Unthrottled | 18.170 / 33.851 | 11.349 / 37.932 | 19.546 / 48.588 | 400 / 100 |
| 0 | Throttled | 2.017 / 7.216 | 7.717 / 17.861 | 14.979 / 28.590 | 2 / 3 |
| 1 | Throttled | 1.484 / 5.853 | 12.816 / 42.481 | 25.877 / 67.789 | 2 / 5 |
| 1 | Unthrottled | 17.920 / 37.172 | 23.742 / 74.709 | 39.657 / 74.470 | 400 / 101 |

All 3,200 scrapes returned HTTP 200 and all 400 independent ASK results
were correct. Every observed count matched native metadata; the exact
catalog file inventory remained unchanged. During each high-frequency
serial candidate arm, 398 of 400 requests explicitly indicated
throttling instead of re-probing. The concurrent candidate arms
indicated throttling on 397 and 395 of 400 requests. Thus this is
a reduction in probe work at high scrape rates, **not** lower latency
for an equivalent number of fresh metadata observations. Normal monitoring
intervals longer than one second can still acquire fresh counts when
the metadata probe slot is available. Focused real HTTP tests check
expiry, explicit readiness, missing WAL, failure and busy probes.
[Raw results and wheel/native hashes](p3-managed-metrics-throttle.json).
