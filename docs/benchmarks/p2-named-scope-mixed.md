# Named-graph scope without replay reuse under concurrent recorded writes

The prior mixed-load experiment compared unscoped reads to scope plus
replay reuse. This run isolates graph scoping without reuse, on the same
Linux ext4 cloud host and the same new native binary for both arms. The
offered traffic, seed RDF, query verification, WAL threshold and write
receipts are unchanged from the previous experimental design.

```sh
TMPDIR=/path/to/ext4 taskset -c 4-7 python -I tests/benchmark_recorded_wal_mix.py \
  /path/to/triplebit /path/to/triplebit-serve --items 65536 --seconds 60 \
  --read-rate 6 --write-rate 2 --threshold 32 --compare-named-scope
```

Two reversed trials; two readers offer six requests per second each
(720 reads per arm), and one writer offers 120 recorded transactions.
Every arm independently reopens and verifies the full RDF and each
acknowledged write receipt.

| Trial/order | Configuration | Reads / 720 | Writes / 120 | Read p50 / p95 ms | Write p50 / p95 ms |
|---|---|---:|---:|---:|---:|
| 0 first | Unscoped | 718 | 120 | 23.145 / 78.425 | 69.935 / 228.848 |
| 0 second | Named scope only | 718 | 120 | 15.902 / 56.697 | 52.455 / 133.950 |
| 1 first | Named scope only | 718 | 120 | 15.141 / 116.371 | 49.748 / 270.619 |
| 1 second | Unscoped | 719 | 120 | 21.509 / 101.579 | 69.023 / 235.441 |

The named scope arms had lower medians in both orders, but their tails
were mixed and they did not improve completed read counts. Neither pair
completed all offered traffic, so these are not matched latency
comparisons. All 480 writes and receipts were verified, with the identical
65,664-quad RDF in every arm. No scope or reuse option is enabled by
default. This comparison shows a useful candidate workload to evaluate,
not a production SLA or proof that enabling scope improves all workloads.
[Raw run evidence and binary hashes](p2-named-scope-mixed.json).
