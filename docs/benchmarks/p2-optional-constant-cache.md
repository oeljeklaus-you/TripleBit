# OPTIONAL fixed-term cache: matched read-only A/B

Synthetic Linux/ext4 experiment (2026-12-22 UTC), baseline
`9d5501e548b72b29da1e635a08e5e2325a936a0f`, candidate
`ab2fc52c910e81b39db2c7ad88a4560a8e0b29be`. Both native binaries
used the same standalone disk snapshot, single HTTP worker, 64 MiB query
workspace, same nonexclusive host, serial client and fresh servers in
reversed orders. Jena TDB2 5.4.0 was the untimed oracle: imported counts
and all warmup and measured RDF result bags matched. The input and snapshot
digests remained unchanged. No writes, WAL workloads, or concurrency
throughput were measured.

The distributed-997 fixture has 65,536 items and 294,912 triples.
The SELECT binds two categories, joins their item IRIs, and optionally
looks up a tag per item; 2,048 rows include both bound and unbound tags.
There are 100 timed observations per binary/order, 400 total.
[Raw samples and binary, input, and snapshot hashes](p2-optional-constant-cache.json).

| Order | Baseline median / p95 ms | Candidate median / p95 ms | Median reduction |
|---|---:|---:|---:|
| A/B | 295.520 / 489.383 | 242.150 / 1351.987 | 18.1% |
| B/A | 311.946 / 492.694 | 244.466 / 579.290 | 21.6% |

**The median improved in both orders, but p95 worsened in both.** The
large first-order candidate tail is not explained by this experiment.
This shared-host sample does not establish a lower tail or a general
latency/throughput gain, and is not an SLA. The engine regression separately
proves fixed predicate reuse, negative lookup reuse, graph isolation,
duplicates, and left-join fallback. A separately controlled repeat and
profiling are required before claiming tail improvement.

Reproduce using the two exact binaries, the same service wheel and Jena:

```sh
TMPDIR=/path/to/ext4 python3 tests/benchmark_range_guard_cache.py \
  /path/to/baseline/triplebit /path/to/candidate/triplebit \
  /path/to/apache-jena-5.4.0/bin --items 65536 --samples 100 \
  --fixture distributed-997 --case optional_bound
```

## Independent repeat

The same two native binary digests, 294,912 input triples, 2,048 output
rows, and Jena 5.4.0 oracle were used for another 400 timed reads.
The HTTP harness used the same current repository source for both arms,
not an installed wheel; the synthetic snapshot was rebuilt, so its
digest is not the first run's digest. Within the repeat, both binaries
used the exact same snapshot and all result bags matched. See [repeat
raw samples](p2-optional-constant-cache-repeat.json).

| Order | Baseline median / p95 ms | Candidate median / p95 ms | Median reduction |
|---|---:|---:|---:|
| A/B | 432.172 / 906.440 | 308.704 / 641.346 | 28.6% |
| B/A | 328.789 / 698.678 | 325.787 / 712.712 | 0.9% |

The candidate median was lower in every arm across the two sessions,
but the magnitude is not stable. The repeat p95 improved in A/B and
worsened in B/A; three of four arms overall had worse p95. Linux
load average was sampled during the repeat; CPU/I/O pressure counters
were unavailable, and neither the load average nor elapsed timings
identify the cause of the tails. There is no repeatable p95 reduction.
