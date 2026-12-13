# Opt-in default-graph disk reads over HTTP

For a simple SELECT or ASK on the default graph, the scoped disk worker
opens only that graph, under one committed catalog pin. It does not cache
a view or reuse a previous version. The HTTP regression checks newer
writes, scopes selected by the protocol, nested EXISTS and other fallback
queries, as well as readiness and missing payloads.

## Paired loopback sample

One x86-64 Linux cloud worker used the same compiled binary, HTTP server,
one engine worker, 1 MiB per-graph disk workspace and committed catalog
for both modes. Each synthetic default graph had four triples. The other
graphs had one triple each. The two read-only modes were warmed and their
request order alternated for each pair, with 250 measured requests per
mode and query shape. Every TSV body was checked byte for byte, and each
run confirmed that HEAD stayed unchanged.

| Named graphs | Query | Standard p50 / p95 / p99 (ms) | Scoped p50 / p95 / p99 (ms) |
| ---: | --- | ---: | ---: |
| 0 | Point lookup | 2.54 / 10.12 / 15.07 | 2.34 / 7.23 / 11.41 |
| 0 | Three-hop join | 2.37 / 8.47 / 12.60 | 2.55 / 9.04 / 14.42 |
| 128 | Point lookup | 7.39 / 19.28 / 26.18 | 5.20 / 14.97 / 23.19 |
| 128 | Three-hop join | 7.93 / 19.34 / 33.18 | 5.34 / 15.21 / 27.42 |

The 128-graph paired sample showed lower p95s for both shapes. An earlier
measurement grouped requests by mode rather than alternating each pair:
p95s were 23.97 vs. 24.27 ms for point and 22.80 vs. 21.52 ms for three
hops on the same synthetic layout. The zero-graph control also varies.
These are small, single-host samples, not evidence of a general tail
latency gain, a production workload, or a competitor comparison.

```sh
make -j4
PYTHONPATH=python python3 tests/benchmark_default_disk_scope.py build/triplebit --named-graphs 0 --iterations 250 2>benchmark-0.log
PYTHONPATH=python python3 tests/benchmark_default_disk_scope.py build/triplebit --named-graphs 128 --iterations 250 2>benchmark-128.log
```
