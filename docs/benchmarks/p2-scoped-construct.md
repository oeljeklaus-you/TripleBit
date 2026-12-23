# Paired basic CONSTRUCT graph scope

Source `baec6f8964e21e741a847a99c0e9bd615bdf4973`, synthetic loopback test on one Linux host.
Same compiled binary and one unchanged committed catalog in each arm. 128 unrelated
named graphs containing 2,048 unrelated triples plus the default and two target
graphs. Each query returns exactly one known N-Triples statement checked for both
HTTP status/media and complete RDF set. Two rounds reverse initial arm order and
alternate it each iteration. 100 measured requests per query per arm per round,
10 warm-up requests, total 1,600 measured. No replay cache or concurrent writes;
this measures catalog-opening overhead, not general CONSTRUCT speed or network SLA.

Run from repository root:

```sh
PYTHONPATH="$PWD/python" python tests/benchmark_scoped_construct.py build/triplebit --iterations 100
```

| Round | Query | p50 ms standard → scoped | p95 ms | p99 ms |
| --- | --- | ---: | ---: | ---: |
| 1 (standard first) | default | 3.780 → 2.299 | 6.471 → 4.812 | 9.396 → 6.477 |
| 1 (standard first) | named | 3.594 → 2.164 | 6.795 → 4.834 | 9.943 → 8.560 |
| 1 (standard first) | cross | 3.660 → 2.346 | 7.262 → 5.228 | 10.286 → 6.616 |
| 1 (standard first) | duplicate_values | 3.643 → 2.394 | 6.190 → 6.986 | 8.087 → 10.551 |
| 2 (scoped first) | default | 5.276 → 3.258 | 10.284 → 6.308 | 11.711 → 8.613 |
| 2 (scoped first) | named | 5.066 → 3.241 | 10.688 → 7.417 | 12.894 → 11.325 |
| 2 (scoped first) | cross | 5.144 → 3.453 | 11.181 → 7.788 | 15.611 → 9.010 |
| 2 (scoped first) | duplicate_values | 4.745 → 3.224 | 10.533 → 6.859 | 14.017 → 8.799 |

Median improved 32.1–39.8% in all eight paired shapes.
p95 improved in 7/8; the first-round duplicate VALUES
tail regressed from 6.190 to 6.986 ms. Do not infer a guaranteed tail-latency
improvement, maximum throughput, or cross-engine comparison from these samples.
The underlying regression covers source blank identity, per-solution template
blanks, cache on/off, missing required payloads, fallback and later commits.

[Raw measurements](p2-scoped-construct-data.json).
