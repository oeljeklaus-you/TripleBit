# Million-quad 180-second fixed-arrival mixed workload

2026-12-24 UTC+08, Linux cloud; candidate `63bd8aa`, native binary
SHA-256 `5c7ab18c90cabe1f17c97b7d982d22754096827e4ebeea8f3dd342e1ef18af29`.
Extend the [75-second protocol](p3-multigraph-1m-rss-75s.md) to
180 seconds on 1,000,016 synthetic quads, two named graphs,
20 offered recorded 16-delete/16-insert transactions/s,
two readers offering 8 queries/s each, 64 scheduled WAL-only
maintenance passes, 4,096 active receipt quota, and 1,000 ms bounded
publication retry. The installed HTTP service's source server and
metrics bytes matched the candidate checkout.

| Confirmed / offered | Due latency p50 / p95 / p99 (ms) | Service latency p50 / p95 / p99 (ms) |
|---|---:|---:|
| Writes 3,600 / 3,600 | 9.072 / 15.202 / 21.829 | 8.930 / 15.003 / 20.552 |
| Reads 2,880 / 2,880 | 6.678 / 11.487 / 16.627 | 6.534 / 11.305 / 16.294 |

20 confirmed writes/s and 16 confirmed reads/s over the offered window,
zero missed slots, busy, conflict or transport-loss outcomes. All
64 maintenance passes compacted, none deferred. Usage 3,600/4,096
(496 remaining). All exact receipt change counts, observed epochs,
complete catalog version chain, exact full RDF, reopen and replay,
and unchanged source fixture passed the built-in assertions.

Initial sorted RDF SHA-256:
`4801e0060aed094f556da678dc4dcaccde49038b40dbc851611d485ca8559893`.
Final:
`05575829cf5172be3a261739fb6beb732f7015c528527ff59a82cae2be78df34`.
Final catalog 249,669,304 logical bytes / 280,219,648 allocated bytes.
Service executable-image peak VmHWM 26,165,248 bytes (~25.0 MiB);
largest-child gauge 25,661,440 bytes (~24.5 MiB), with the existing
getrusage fallback/inheritance caveat. These are individual process
high-water marks, not simultaneous aggregate service memory.

This is a single candidate-only synthetic fixed offered-rate test,
not an A/B measurement, maximum throughput, SLA or power-loss test.
No comparative speedup is inferred from earlier shorter runs.

Reproduce with:
```sh
PYTHONPATH=python /path/to/venv/bin/python tests/benchmark_bounded_multigraph_http.py \
  NATIVE NATIVE /path/to/venv/bin/triplebit-serve --candidate-only \
  --items 500000 --batch 8 --writes 3600 --write-interval .05 --read-rate 8 \
  --publication-retry-ms 1000 --receipt-limit 4096 --maintenance-passes 64
```

[Summary](p3-multigraph-1m-rss-180s-tail-summary.json) and losslessly
compressed [raw JSONL](p3-multigraph-1m-rss-180s-tail.jsonl.gz), including
all per-slot results and maintenance observations.
