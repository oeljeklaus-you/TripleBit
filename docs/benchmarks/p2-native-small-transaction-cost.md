# Serial native small transaction cost isolation

Follow-up to the [matched HTTP small-transaction latency warning](p2-recent-recorded-fixed-mix.md).
Remove HTTP, competing readers, automatic maintenance and network scheduling
from the measured path. Use one persistent native protocol worker,
coordinated bounded recorded writes, the same 65,536-point copied seed,
64 updates (eight deletes and nine inserts per update) and 64 exact TSV
queries per arm. Compare one explicitly WAL-compacted-every-eight case
(using the same old CLI for compaction outside the measured worker) and
one growing-WAL case. Four repetitions per binary and scope, alternated
in reversed orders. The process CPU counters come from Linux procfs at
coarse clock-tick resolution; they are not exclusive CPU accounting.

From the repository root:

```sh
taskset -c 4 python3 tests/benchmark_native_recorded_small.py \
  /path/to/old/bin/triplebit /path/to/new/bin/triplebit
```

Native baseline `77557bc`, candidate `1bef85a`; Linux x86-64 shared
cloud, logical CPU 4. [Raw evidence](p2-native-small-transaction-cost.json)
records exact SHAs, each measurement and the script hash. Exit 0.

| WAL case | Native | Median run read p50 (ms) | Median run write p50 (ms) | Median run total worker CPU (s) |
|---|---|---:|---:|---:|
| depth 8 | baseline | 4.463 | 25.474 | 1.235 |
| depth 8 | candidate | 4.315 | 26.409 | 1.025 |
| growing to 64 | baseline | 11.461 | 49.742 | 2.550 |
| growing to 64 | candidate | 11.218 | 48.810 | 2.440 |

All sixteen independent arms verified their 64 durable receipts, every
query's exact witness values, the same 65,608 quads on reopen and the
same sorted RDF digest `1ac2b3455172d7620d36d391c4c0cc45f91f6176ddad2b7ea306862abe004be6`.
The seed remained byte-identical. Total: 1,024 recorded commits and
1,024 confirmed queries. The raw per-run p95 values, based on just 64
observations, are exploratory and not used as a tail-latency claim.

The serial native path does not reproduce the twofold HTTP latency warning.
The candidate's median worker CPU was not higher in either scope. Within
each scope, however, individual run times varied substantially on the
shared host. This is not proof of a general speedup, an attribution of
the concurrent HTTP behavior, or a reason to change durability. The
next diagnostic should examine the concurrent worker and maintenance
overlap rather than reverting a proven large-batch improvement without
evidence.
