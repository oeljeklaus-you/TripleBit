# L3 standalone checkpoint A/B evidence

One paired observation per scale and workload on the same Linux host:
INTEL(R) XEON(R) PLATINUM 8573C, nine logical CPUs exposed to the runner, 10206444 kB RAM,
ext4 storage. The binaries were built with the same compiler and flags.
Baseline: [`047a411`](https://github.com/oeljeklaus-you/TripleBit/commit/047a411864003044ece2f7985e309571eaf454cb),
before staging outside the exclusive lock. Revised:
[`1f3e73b`](https://github.com/oeljeklaus-you/TripleBit/commit/1f3e73bf6d95e64aebfc74d3f2cb42bf770fe6e7),
containing [`705b8ef`](https://github.com/oeljeklaus-you/TripleBit/commit/705b8eff281326e39566c840edd7e7f7e4f0eab2).
Each run used a fresh copy of the same baseline v5 snapshot. The exact 1M
and 10M input hashes, point-query bindings and three-engine correctness
records agree with the [original S3 archive](../v0.2-acceptance.md#s3--single-node-comparisons).
Each checkpoint began with 4,096 committed deletions outside the read
probe. The mixed variant adds one independent bounded CLI writer with
distinct 64-triple insert batches during the HTTP reader and checkpoint.

| Scale | Workload | Binary | Checkpoint interval (s) | Overlap reads | Read p95 (ms) | Read p99 (ms) | Max read (ms) | Reads >100 ms | Acknowledged commits | Writer triples/s | Optimistic retries |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1M | reader-only | before | 2.037 | 18 | 2010.951 | 2010.951 | 2010.951 | 1 | — | — | — |
| 1M | reader-only | after | 2.107 | 1,309 | 1.937 | 4.018 | 262.470 | 1 | — | — | 0 |
| 1M | mixed | before | 2.149 | 5 | 2121.320 | 2121.320 | 2121.320 | 1 | 4 | 117.8 | — |
| 1M | mixed | after | 4.750 | 649 | 2.327 | 7.111 | 2238.102 | 4 | 5 | 67.1 | 1 |
| 10M | reader-only | before | 12.353 | 754 | 1.794 | 4.299 | 11339.139 | 1 | — | — | — |
| 10M | reader-only | after | 15.928 | 10,911 | 2.139 | 3.603 | 775.158 | 1 | — | — | 0 |
| 10M | mixed | before | 11.991 | 25 | 97.730 | 10852.668 | 10852.668 | 1 | 24 | 127.0 | — |
| 10M | mixed | after | 26.290 | 3,861 | 2.188 | 3.989 | 13746.058 | 11 | 13 | 31.6 | 1 |

The mixed runs compared a full reopened data dump with an independent
sorted digest constructed from the pinned input, known deletions and all
acknowledged batches. Each digest and row count matched; per-run row counts
can differ because the number of acknowledged writes differs. Writer
throughput is for this writer's active interval including waits, not a
steady-state benchmark. A dash in the retry column means the baseline did not have
the optimistic path. Raw timing phases include any discarded staging.

Without a writer, the 10M worst observed read declined from 11.34 s to
0.78 s. With a writer, the revised checkpoint retried once on each scale.
At 10M the longest read instead rose from 10.85 s to 13.75 s, and observed
writer throughput fell from 127.0 to 31.6 triples/s. The retry still
rewrites under the exclusive lock. Percentiles alone do not describe
that risk: the number
of overlap samples changes substantially between runs, and the maximum,
long-read count and individual times are included. The experiments do
not characterize managed multi-graph checkpoints or complete the L3
concurrency and recovery gates.

[Raw archive](l3/standalone-v5-ab.zip) SHA-256:
`e1f221699b8715d5e5d7aece13adca019d3b78285a914a035812bacef10c233c`. It includes host and binary metadata, checkpoint phases, raw
read/write durations with start offsets, point-query bags, and full
recovery digests. Use the [reproduction guide](../s3-patents.md#l3-checkpoint-with-a-concurrent-writer)
to rerun it.
