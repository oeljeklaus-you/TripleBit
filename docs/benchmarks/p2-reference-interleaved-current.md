# Interleaved single-node reference reads (2026-12-24)

Measured TripleBit source `b93011949aaa1bf29f1367c4898da4739f38fd8b`,
native CLI SHA-256 `f8fb8773f51f272724a242c6a6ee043f9b2178946bd8573406377cb683751be8`,
against Oxigraph 0.5.4 (the driver checks its pinned binary hash). Jena TDB2
5.4.0 is an untimed exact solution-bag oracle. Synthetic data and fixed query
anchors; not an official benchmark score or a general graph database ranking.

Both read-only HTTP servers remain live within each run, with strictly serial
requests, alternating request order per repetition and reversed startup order
in the second run. One checked warmup per query per server per run; 50 timed
samples per shape per engine per run. The same client, source N-Triples and
query text are used; both stores and Jena are loaded separately. CPU affinity
4–7, shared Linux host, temporary stores in /tmp (tmpfs); results include
local HTTP/client overhead. No simultaneous requests, writes, physical-disk
durability or cold-start measurements. Input and TripleBit snapshot hashes
were unchanged after both runs. All 2,000 timed results matched Jena exactly.
Host scheduling can affect tails; no causal comparison to the older
sequential-only experiments.

## Results (milliseconds)

### 999,999 triples

Input SHA-256: `567656dd02ec2379b465b3595049e004a86e46269a9a06ae0031284d6641eef0`. [Raw samples](p2-reference-interleaved-million.jsonl).

| Startup order | Query | Rows | TripleBit p50 / p95 | Oxigraph p50 / p95 |
|---|---|---:|---:|---:|
| TB first | point | 1 | 5.33 / 17.41 | 2.46 / 11.95 |
| TB first | properties | 1 | 4.89 / 18.97 | 2.43 / 8.53 |
| TB first | three_hop | 1 | 4.82 / 20.82 | 2.01 / 10.07 |
| TB first | numeric_join | 494 | 149.09 / 309.09 | 86.44 / 217.86 |
| TB first | group_count | 64 | 31.92 / 63.61 | 199.17 / 379.96 |
| Ox first | point | 1 | 6.56 / 20.87 | 2.54 / 9.54 |
| Ox first | properties | 1 | 5.90 / 44.19 | 2.80 / 10.63 |
| Ox first | three_hop | 1 | 7.42 / 22.12 | 2.61 / 6.47 |
| Ox first | numeric_join | 494 | 171.00 / 292.69 | 104.22 / 221.13 |
| Ox first | group_count | 64 | 30.36 / 67.21 | 221.19 / 316.48 |

### 294,912 triples

Input SHA-256: `de416501ed92596efed2b2668d46e467bb377f447af0e189ad32a7710d2b33df`. [Raw samples](p2-reference-interleaved-small.jsonl).

| Startup order | Query | Rows | TripleBit p50 / p95 | Oxigraph p50 / p95 |
|---|---|---:|---:|---:|
| TB first | point | 1 | 5.00 / 16.35 | 1.99 / 10.28 |
| TB first | properties | 1 | 5.70 / 23.98 | 2.88 / 13.70 |
| TB first | three_hop | 1 | 6.08 / 17.62 | 2.29 / 7.85 |
| TB first | numeric_join | 146 | 45.40 / 113.03 | 26.66 / 82.89 |
| TB first | group_count | 64 | 16.76 / 49.58 | 65.35 / 146.96 |
| Ox first | point | 1 | 5.61 / 25.38 | 2.24 / 9.29 |
| Ox first | properties | 1 | 5.93 / 24.99 | 2.02 / 16.24 |
| Ox first | three_hop | 1 | 4.72 / 23.42 | 2.29 / 10.53 |
| Ox first | numeric_join | 146 | 51.35 / 111.47 | 27.33 / 60.21 |
| Ox first | group_count | 64 | 15.99 / 51.23 | 66.82 / 122.12 |

## Interpretation

The specific 64-group COUNT is consistently faster on TripleBit: roughly
6.2–7.3x median at 999,999 triples and 3.9–4.2x at 294,912 triples. The
other four shapes favor Oxigraph in both orders and scales, including p95.
The fixed correlated numeric join is a remaining performance gap. These
observations do not establish general query throughput or write performance.

Reproduce with the pinned Oxigraph and Jena executables:

```sh
PYTHONPATH=python taskset -c 4-7 python tests/benchmark_reference_reads.py \
  /path/to/triplebit /path/to/oxigraph /path/to/jena/bin \
  --items 222222 65536 --samples 50 --interleaved
```

Without `--interleaved` the original sequential server mode remains the default.
