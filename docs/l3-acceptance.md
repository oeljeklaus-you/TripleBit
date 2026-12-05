# L3 single-node operations and concurrency acceptance

[简体中文](#验收结论)

L3 is accepted for the single-node snapshot and managed-catalog model
documented here. Durable publication remains serialized. This is not
acceptance of distributed operation, unbounded write parallelism,
fine-grained per-triple MVCC, or a read/write latency SLA.

The tested storage engine is [`5e5c303`](https://github.com/oeljeklaus-you/TripleBit/commit/5e5c303b4292e8bd18077f3c232a0376a9111f64)
and the HTTP admission baseline is [`21c8b5a`](https://github.com/oeljeklaus-you/TripleBit/commit/21c8b5afe5ea7cf99ffc00a4ec13db50ea8c64ac).
The latter does not change the C++ engine. The
[raw six-run archive](benchmarks/l3/single-node-acceptance.json.gz) contains
fixture and binary digests, exact invocation flags, per-request timings,
durable write counts, maintenance phases and independent reopen hashes.

| Gate | Accepted evidence |
| --- | --- |
| Health, durability and reclamation | [Metadata/readiness, verified backup and restore, vacuum, and the Linux full-volume drill](operations.md). Interrupted publication and real kernel ENOSPC preserve the previously acknowledged state and allow a verified retry. |
| Version visibility and competing edits | Engine regressions keep earlier readers on their committed snapshot. Disjoint graph-scoped edits can prepare and commit against one original catalog; a stale overlapping write rejects the entire multi-graph transaction. General transactions still check the original catalog. |
| Bounded admission | [HTTP admission](http.md) reserves a writer and leaves read capacity in both writable modes with two or more workers. Full writer queues refuse before execution with 503 `busy` and a retry hint. The fixture checks both raw and form updates, successful reads during the hold, and exact reopened rows. This does not bypass filesystem locks. |
| Standalone mixed workload | Original S3 1M and 10M citation fixtures, real maintenance, and reopened sorted content. Optional pinned checkpoint, handoff and read replay are measured separately in the [fixed-window comparison](benchmarks/l3-standalone-read-suffix.md) and the [handoff/fault comparison](benchmarks/l3-standalone-checkpoint-handoff.md). |
| Managed mixed workload | 32 committed atomic replacements spanning the default and a named graph, two readers validating that values match and never regress, live full checkpoint, and independent sorted N-Quads after reopening at both scales. |

## Original standalone workload

The writer submits 64 new triples per transaction while the checkpoint runs.
The modes below run on the same 1M/10M fixtures with the same binary. The
variable duration deliberately lets faster modes complete different numbers
of writes; it is not an equal-write workload. All acknowledged writes
and the seed deletions matched the expected reopened data.

| Fixture / checkpoint | Read p95 / p99 / max (ms) | Overlap reads (>100 ms) | ACK transactions | Triples/s | Max write (ms) | Checkpoint (s) |
|---|---:|---:|---:|---:|---:|---:|
| 1M default | 2.78 / 5.05 / 270.02 | 3,313 (2) | 14 | 158.18 | 2,596.81 | 5.65 |
| 1M pinned | 1.92 / 7.16 / 30.39 | 1,526 (0) | 14 | 382.43 | 375.90 | 2.29 |
| 10M default | 3.35 / 5.80 / 1,610.92 | 18,872 (4) | 31 | 60.34 | 15,653.19 | 32.87 |
| 10M pinned | 2.65 / 6.41 / 387.87 | 8,714 (4) | 67 | 280.64 | 744.37 | 15.15 |

The pinned mode is explicit (`checkpoint --pin-inputs`). It improved the
worst observed read and write delays and checkpoint duration in these runs;
the checkpoint-overlap read p99 is slightly higher than the default here.
The legacy default can still wait through guarded rebuilds. Long WAL chains,
unavailable pins, or an incompatible tail can also use the conservative
path. Neither mode relaxes syncs, discards writes, nor claims a universal
latency bound.

## Managed catalog mixed workload

| Fixture | Overlap reads | Read p95 / p99 (ms) | Write p95 / p99 (ms) | Logical edits/s |
|---|---:|---:|---:|---:|
| 1M | 20 | 17.18 / 24.20 | 27.66 / 35.49 | 290.92 |
| 10M | 116 | 21.94 / 153.70 | 14.06 / 14.97 | 438.73 |

Each transaction performs four logical triple edits across two graphs. The
32 acknowledgements in each run are durable and reopen as expected.
The small sample counts and the 10M tail remain visible; this is an
atomicity and progress test and not a generic ceiling on managed read p99.
The raw archive retains preparation, lock, replay, sync and publication
phase timings. Related operational limits remain in [Operations](operations.md).

## 验收结论

L3 按单机范围验收：健康检查、备份恢复、故障重开、空间不足与清理，
以及稳定快照、写入冲突检测、HTTP 限流和真实检查点并发均有证据。
它不等于逐三元组 MVCC、任意并行写入或生产延迟承诺。后续 S5 需要单独验证
SHACL 和整笔回滚。

原 S3 百万及千万引文数据的单机复测全部核对了重开内容；托管库也在两个规模上
完成各 32 笔跨默认图和命名图的原子提交。千万条时，显式启用
`--pin-inputs` 后观察到的最长写入等待从 15.65 秒降至 0.74 秒，读 p99
从 5.80 ms 到 6.41 ms；默认策略未改。托管库的千万条测试仍观察到
153.70 ms 的读 p99，共 116 个重叠样本，不宜外推。
[原始结果](benchmarks/l3/single-node-acceptance.json.gz)含各请求与恢复校验数据。
