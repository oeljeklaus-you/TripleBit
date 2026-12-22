# Preserve verified graph read cache across successful receipt polling

Both versions use the same bounded, coordinated, recorded-write native
protocol worker and existing opt-in graph read caches. The candidate
keeps its existing one-slot cache across successful read-only receipt
lookup and quota inspection. The next query still pins the live catalog,
validates the selected graph and its components, and returns the current
version. Mutation, incompatible query selection and all error paths keep
their invalidation. No authorization, write, receipt or fsync behavior is
changed.

```sh
taskset -c 4 python3 tests/benchmark_receipt_cache_reads.py \
  /path/to/baseline/triplebit /path/to/candidate/triplebit
```

Shared Linux/ext4 host, GCC 14.2 -O2, logical CPU4 affinity. Both versions
read the same 32,784 quads (16,384 points plus eight witnesses in both
default and named graphs), 64 WAL segments per graph, one durable no-op
receipt. Each trial uses a fresh persistent worker per variant and scope,
eight warmups and 120 measured cycles, alternating variant order and
receipt lookup/quota polling. Each cycle checks exact first, post-poll,
and repeat query rows and the exact receipt or quota JSON. 960 measured
cycles (2,880 exact graph queries and 960 receipt queries); seed files and
final exported RDF digest unchanged. The HTTP regression also covers
missing WAL despite cached reads, external and in-worker mutations,
missing receipt and successful polling across both scopes.

| Round | Scope | Post-poll p50 baseline→candidate ms | Post-poll p95 baseline→candidate ms | Repeat p50 baseline→candidate ms | CPU baseline→candidate s |
|---:|---|---:|---:|---:|---:|
| 0 | default | 21.325→9.420 | 63.531→31.939 | 8.346→9.559 | 6.900→5.000 |
| 0 | named | 22.177→9.008 | 59.946→25.231 | 9.372→9.280 | 6.190→4.110 |
| 1 | default | 16.680→7.204 | 27.414→11.949 | 7.342→7.049 | 4.100→2.770 |
| 1 | named | 18.279→7.950 | 27.577→14.101 | 7.700→8.062 | 4.610→3.120 |

Post-poll query median fell by 55–59% in these two reversed rounds.
Ordinary repeated reads were similar. This is a serialized scoped-read
workload with one worker; no claim of general read or write throughput,
unscoped performance, production SLA or concurrency speedup. Complete
results, binary and fixture identifiers: [JSON](p2-receipt-cache-reads.json).
