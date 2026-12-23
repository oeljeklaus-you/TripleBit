# One-million-quad fixed-arrival workload with corrected service RSS

Repetition of the [one-million-quad, 75-second workload](p3-multigraph-1m-fixed-75s.md)
after correcting the Linux service's process peak RSS reporting to use the
current executable image's VmHWM. The previous getrusage value can inherit
the large synthetic benchmark driver's pre-exec high water mark. This
change does not reduce actual memory usage or change native execution.

Same seed, native binary, and candidate-only load protocol: 1,000,016 quads,
20 offered durable multi-graph transactions/s (16 deletes + 16 inserts
each), 16 combined snapshot queries/s, and 30 evenly spaced WAL maintenance
passes in a 75-second window, receipt capacity 4,096.

```sh
PYTHONPATH=python:/path/to/tests /path/to/venv/bin/python \
  tests/benchmark_bounded_multigraph_http.py NATIVE NATIVE \
  /path/to/venv/bin/triplebit-serve --candidate-only --items 500000 --batch 8 \
  --writes 1500 --write-interval .05 --read-rate 8 \
  --publication-retry-ms 1000 --receipt-limit 4096 --maintenance-passes 30
```

| Confirmed operations / offered | Due latency p50 / p95 / p99 (ms) |
|---|---:|
| Writes 1,498 / 1,500 | 10.977 / 20.862 / 42.216 |
| Reads 1,200 / 1,200 | 7.833 / 16.051 / 33.533 |

19.973 confirmed writes/s; two missed write slots, zero missed reads,
busy, conflict or transport-loss responses. All 30 maintenance passes
compacted; no deferred pass. Receipt capacity used 1,498 / 4,096. All
confirmed exact receipts, unconfirmed ID absence, complete version
chain, observed snapshot epochs, full RDF export and reopen/replay of
every original confirmed request passed every assertion. Final sorted
RDF SHA-256 matched the preceding run:
`4b23bc2907b93aa589bbbfd4a939f0d2ebd30e1e1d12b4e685523d047cc34bf2`.

The final service executable-image peak **25,919,488 bytes (~24.7 MiB)**
was observed from Linux VmHWM (procfs observation flag 1 in every
maintenance sample and final metrics). The existing largest child
gauge was 25,673,728 bytes (~24.5 MiB). That child gauge still has a
platform getrusage fallback/inheritance caveat. These are individual
high-water gauges, not combined process tree RSS, host-wide peak,
or a memory budget that covers the whole service. Final catalog size
was 240,532,092 logical bytes / 253,366,272 allocated bytes.

The old service gauge (~564 MiB) is not comparable to this corrected
exec-local value. The lower latency in this repetition likewise is not
attributed to the reporting fix: neither run is a controlled A/B
performance experiment. These are synthetic workload measurements, not
a cross-engine comparison, guaranteed throughput or power-loss proof.

[Raw summary](p3-multigraph-1m-rss-75s.json) includes observed source
flags, per-slot exceptions, 15-second slices and maintenance receipts.
