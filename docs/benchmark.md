# Benchmark guide

The [full benchmark catalog](benchmarks.md) contains commands, fixtures and
measurements for planning, column execution, bounded queries and parallel
execution. Start with [S3 real-data reproduction](s3-patents.md) and the
[pinned acceptance report](v0.2-acceptance.md) for the measured 1M/10M
single-node workload. [Competitor comparison rules](competitors.md#comparison-protocol)
define comparable boundaries.

Every new report needs the tested SHA, workload/data hashes, compiler and
runtime, hardware, RAM, workspace, transport, durability and cache state.
Verify result multisets and reopened data before speed. Record import
time, on-disk bytes per triple, process peak RSS, throughput, p50/p95/p99,
sample counts and raw measurements. Distinguish result materialization,
engine time and HTTP time. LUBM fixture correctness today is not a
published cross-engine LUBM/BSBM performance campaign. The latter is
planned; the 2013 paper's numbers are not this project's baseline.
