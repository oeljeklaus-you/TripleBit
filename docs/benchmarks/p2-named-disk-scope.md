# Scoped constant named graph disk reads

Many independent named graphs can make ordinary managed disk reads acquire
and replay unnecessary graph views. The optional
`--dataset-scope-named-reads` flag opens only a constant named graph for an
eligible basic SELECT or ASK, without rewriting the original SPARQL
query. Other shapes fall back to the existing evaluator and view.

## Paired measurement

```sh
/path/to/venv/bin/python -I tests/benchmark_named_disk_scope.py \
  /path/to/bin/triplebit --unrelated 128 --iterations 120
/path/to/venv/bin/python -I tests/benchmark_named_disk_scope.py \
  /path/to/bin/triplebit --unrelated 512 --iterations 120 --reverse
```

Each scenario creates a target with four triples and 128 or 512 unrelated
named graphs with 16 triples each. Two local one-worker endpoints serve
the same frozen catalog through the same binary, one with the flag and
one without. Each shape warms up for 20 pairs and measures 120 pairs;
request order alternates, and the larger fixture starts with the opposite
profile. Every response is compared byte-for-byte with its expected TSV,
and the catalog HEAD is checked unchanged. There are 960 measured HTTP
responses across the two scenarios (plus warm-up requests).

The 2026-12-22 isolated Linux x86-64 run used the installed Python wheel
and native binary SHA-256
`18155668a2293c4ac5d828da44d968d7201a93e4daa9945deaf00b1b196d530a`.
See [the paired JSON results](p2-named-disk-scope.json) for the catalog
digests. Milliseconds are end-to-end loopback request latency.

| Total named graphs | Shape | Standard p50 | Scoped p50 | Standard p95 | Scoped p95 |
|---:|---|---:|---:|---:|---:|
| 129 | Point | 10.866 | 7.008 | 34.870 | 34.413 |
| 129 | Three-hop | 10.762 | 7.272 | 34.121 | 21.147 |
| 513 | Point | 24.448 | 9.426 | 60.660 | 35.567 |
| 513 | Three-hop | 26.030 | 8.217 | 109.017 | 33.623 |

At 513 named graphs, median latency declined 61% for the point query
and 68% for the three-hop query. The smaller catalog's point p95 is
essentially unchanged. Results are specific to this synthetic,
serial-client workload; they do not establish all-query improvement,
maximum throughput, or a production latency guarantee. Sample sizes are
not adequate for a strong p99 claim.

The separate engine and HTTP correctness tests verify duplicate bag
results, blank-node identity, missing and empty graphs, selected payload
failure, unrelated payload isolation, conservative fallback, fresh
commits, fixed-version staleness and unchanged whole-catalog readiness.
