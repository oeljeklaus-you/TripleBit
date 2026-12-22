# Numeric range-guard cache: matched read-only A/B

Synthetic Linux/ext4 experiment (2026-12-22), baseline
`ef4ab425890cf18ea848b74c5af90f70fc01cb28`, candidate
`ae144437a1d348c95f45bde81b4d77a1afe65d2c`. Both native binaries
served the **same** standalone disk snapshot, single HTTP worker, 64 MiB
query workspace, same host (not exclusive), serial client and fresh
servers in reversed orders. Jena TDB2 5.4.0 was the untimed oracle:
each warmup and measured SELECT matched exact RDF result bags and
imported triple counts. Snapshot and input digests unchanged. No writes
or WAL workloads involved.

Each 65,536-item fixture has 294,912 triples; reference distributed-997
retains the original value generator, repeated-16 instead assigns 16
reused integer values in each category. Both run the same numeric JOIN
and strict window. There are 100 timed observations per binary/order/
fixture, 800 timed queries total; p99 omitted. [Raw samples and hashes](p2-range-guard-cache.json).

| Fixture | Results | Order | Baseline median / p95 ms | Candidate median / p95 ms | Median reduction |
|---|---:|---|---:|---:|---:|
| repeated-16 | 63 | A/B | 42.147 / 87.981 | 36.087 / 87.199 | 14.4% |
| repeated-16 | 63 | B/A | 39.177 / 61.067 | 35.140 / 56.847 | 10.3% |
| distributed-997 | 146 | A/B | 44.569 / 183.333 | 34.468 / 60.865 | 22.7% |
| distributed-997 | 146 | B/A | 44.220 / 75.813 | 34.842 / 50.353 | 21.2% |

All four matched pairs show lower median. Tail differences are sensitive
to host variability; the largest baseline p95 is not a stable SLA.
This is evidence for the particular numeric JOIN, not general database
speed or write throughput. The engine test separately shows actual
cache hits and collision fallback, with exact results for numeric,
out-of-profile and different-center inputs.

Reproduce with the two exact binaries and Jena:

```sh
TMPDIR=/path/to/ext4 python3 tests/benchmark_range_guard_cache.py \
  /path/to/baseline/triplebit /path/to/candidate/triplebit \
  /path/to/apache-jena-5.4.0/bin --items 65536 --samples 100
```
