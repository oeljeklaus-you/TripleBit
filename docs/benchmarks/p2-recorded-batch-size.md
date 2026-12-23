# Amortizing recorded write commits with bounded DATA batches

A workload-level experiment, not a code speedup or a change in durability
policy. A recorded request can already atomically replace multiple triples
and bind the whole request to a single receipt. This is not a group commit
of independent client requests or a receipt per individual replacement.

Run on a Linux filesystem with sufficient space using the same Release binary:

```sh
taskset -c 4 python3 tests/benchmark_recorded_batch_size.py ./build/triplebit \
  --scratch /path/to/ext4
```

Every arm starts by copying the same checkpointed 262,144 stable triples
and 1,024 replaceable triples. It deletes and reinserts all 1,024 replaceable
triples in disjoint batches of 8, 32 or 128 pairs. A native persistent worker
uses bounded coordinated DATA updates and recorded request IDs, each within
the 64 KiB request limit. All normal fsync and receipt publication operations
remain enabled. Every 16 transactions the driver requests WAL-only compaction;
this cost is included in wall time. The larger batches naturally cause fewer
commits and compactions. At 128 pairs there are just eight transactions, so
no compaction is triggered in this finite workload.

Two trials reverse the order. After timing, all 336 committed receipts per
filesystem are individually inspected, their exact original request IDs,
digests and bodies replayed on a fresh worker, and all files checked unchanged
by replay. Each reopened graph is compared against the same 263,168 complete
RDF quads and verified. The two filesystems are diagnostic runs, not a
controlled filesystem comparison (CPU affinity differed).

## Results on ext4 (logical CPU 4)

Each cell is the range across two runs; the complete samples are in
[JSON](p2-recorded-batch-size.json).

| Delete/insert pairs per transaction | Transactions | Transaction p50 (ms) | Transaction p95 (ms) | Replacements/s, including maintenance |
|---:|---:|---:|---:|---:|
| 8 | 128 | 41.1–69.1 | 106.6–183.1 | 80.7–146.7 |
| 32 | 32 | 48.4–58.6 | 101.1–149.6 | 452.7–487.2 |
| 128 | 8 | 52.2–55.2 | 101.9–104.4 | 1,892.4–1,951.1 |

In this small finite workload, grouping compatible modifications improves
logical throughput by amortizing per-transaction work, not by increasing
independent transaction throughput. One replacement is one deletion and one
insertion. The 128-pair p95 is effectively the maximum of only eight samples;
it is not a reliable tail-latency estimate. The tmpfs control likewise
improved replacement throughput, but is not evidence of durable disk
performance. Neither test is a continuous-write benchmark, power-loss proof,
multiwriter throughput measurement, or comparison with another database.

For callers able to group changes into a single atomic operation, start
with a bounded DATA batch within the byte limit. Give it one fresh receipt
ID, retain its original exact body and original fence if using fenced writes,
and resolve an unknown outcome using that receipt. Do not merge independent
transactions solely for throughput when their atomicity or separate receipt
semantics matter. Tune at the actual triple sizes and latency requirements;
do not infer an optimal general batch size from this fixture.
