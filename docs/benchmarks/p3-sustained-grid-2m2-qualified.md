# 2.2M paced sustained compact-grid qualification / 220 万级持续混合正确性验收

One bounded synthetic correctness run passed on source
`b0a93749f6b622032ae45693315e403ceab57fbf`
(native binary SHA-256
`aefd4e04eeeb9736da8081bad6c8fcf70e611858d253c8f9dff5072fefbb5a29`).
This is a tested predecessor, not a qualification of every subsequent
source revision or a formal release artifact. The fixed grid follows the
[original sustained pilot](p3-sustained-grid-pilot.md), scaled to 2,200
subjects × 1,000 objects, one predicate, and two mutable graph witnesses.
It is distinct from the [2.2M initial checkpoint comparisons](p3-checkpoint-spill-order-qualification.md)
and the [10M initial checkpoint/full-RDF qualification](p3-checkpoint-10m-initial-qualified.md).

The initial source has exactly 2,200,000 N-Triples, 138,600,000 bytes,
SHA-256 `0df7fdc4ed51d600f96042a3b51bf2eb63fa77ebd2223fad1bc6656e9e9db27e`.
The managed native LOAD, initial full checkpoint, receipt-policy enable,
and full sorted RDF export and version-pinned integrity verification
completed. During the mixed phase one serial writer issued 120 recorded
ground DELETE/INSERT transactions at 1-second target intervals, changing a
witness in both graphs (2 inserted and 2 deleted per write). Four
response-dependent readers checked positive/negative points, exact
1,000-object adjacency, atomically equal default/named witnesses, catalog
metadata and a version-pinned named graph GET. Expected stale 409s were
explicitly counted; no silent retry. The serial writer paused for full
two-graph checkpoints after writes 30, 60, 90 and 120 while readers continued.

| Correctness evidence | Observed result |
| --- | --- |
| Recorded writes and distinct committed receipts | 120 / 120; every receipt read back and exact, usage 120 |
| Mixed phase elapsed | 119.504518 s (paced correctness, not maximum throughput) |
| Reader cycles | 928 / 928 / 928 / 928 |
| Measured read HTTP requests | 4,640, including metadata and 7 expected stale 409s |
| Successful version-pinned named GETs | 921 |
| Distinct observed atomic witness epochs | 120 |
| First original-ID replay / stale different-ID attempt | exact replay, HEAD unchanged / explicit refusal, absent receipt, HEAD unchanged |
| Initial and final full RDF / native integrity verification | 2,200,002 statements each, exact independent model; both graphs at each pinned version |
| Native commands / owned process cleanup | 148 exit zero; 149 direct children reaped, no leftovers |
| Unexpected result mismatch, transport error, guard stop | none observed |

| Checkpoint after write | Native elapsed (ms) | Measured command span (ms) | Intersecting reader requests |
| ---: | ---: | ---: | ---: |
| 30 | 417.327 | 441.683 | 16 |
| 60 | 366.756 | 389.045 | 17 |
| 90 | 425.510 | 450.165 | 18 |
| 120 | 444.393 | 463.147 | 20 |

Each checkpoint compacted both written graphs and published a new version.
The intersection counts include point, adjacency, witness, metadata and
successful pinned GET requests; they do not establish a causal latency effect.
The initial RDF digest was
`2434165a5367472946558ea4aa8152cab2fe24fd93fc4b083c6c960900c2825c`;
the terminal digest was
`8683d0104c02d2738e81392df1e357d02e0fa9a67c8bc3006f0edfba2c55bf39`.
A final independent lexical model incorporated the known fixed grid and
terminal witness in each graph. The service stopped gracefully.

## Resource safeguards and limits

Linux x86-64, glibc 2.41; client CPU affinity 0–3, service/native 4–8.
Original checkpoint memory parameter 64 MiB, initial native deadline
120 seconds, mixed native deadline 45 seconds, outer limits 140 and 50
seconds respectively; total wall guard 900 seconds. Per-process setup
address-space and sampled setup child-tree RSS guards 4 GiB; live
child-tree RSS 1 GiB, ordinary CLI address space 1 GiB, service/worker
address space 512 MiB. Logical private-file guard 3 GiB, opening
workspace free-space floor 5 GiB, both workspace and separate temporary
backing floor 2 GiB during the run.

Observed sampled peak child-tree RSS 464,359,424 bytes (setup) and
72,916,992 bytes (live); sampled private logical disk peak 679,395,851
bytes, minimum free workspace 17,321,107,456 bytes and separate temporary
backing 4,916,006,912 bytes. 862 resource samples, three missed sampling slots,
maximum observed sampling gap 852.55 ms. No resource guard stopped the run;
these are sampled observations, not exact instantaneous peaks or hard
resource quotas.

This is a paced response-dependent reliability qualification, not an
open-loop fixed-arrival latency benchmark or production SLA. It establishes
neither maximum throughput nor a causal P95/P99 effect of maintenance.
The separate [fixed-arrival overlap diagnostic](p3-http-fixed-arrival-diagnostic.md)
remains held for inadequate negative-query overlap samples and mixed
matched directions. No backup/restore or unread-response recovery was
performed during this 2.2M sustained run. Separate earlier scoped recovery
evidence does not turn this into a recovery test. The later [10M staged named-append recovery qualification](p3-checkpoint-10m-staged-recovery-qualified.md) separately passed the compact-grid backup-cut/restore flow; it is not evidence for this sustained run. A distinct later [10M paced sustained finite-membership variant](p3-sustained-grid-10m-finite-qualified.md) passed the defined synthetic workload on the same predecessor. Broader recovery profiles, current candidate installed-platform acceptance and representative real application qualification remain separate gates.

## 中文摘要

在明确固定的源码 `b0a9374` 上完成一次 220 万级单机合成持续正确性验收。
原始同类型网格包含 2,200,000 条 RDF、138,600,000 字节；加入两个图内可变
见证后，开始与结束均精确核对 2,200,002 条记录及固定版本两个图的完整性。
120 笔逐笔记录回执的写入均成功，每笔删除 2 条、插入 2 条；120 个回执全部
逐一核对一致，原请求 ID 重放不改变 HEAD，过期版本的不同 ID 被拒绝且无回执。

四个响应驱动读取循环各完成 928 轮，混合阶段 119.504518 秒，共 4,640 次计时
读取 HTTP 请求（含元数据以及 7 次预期过期版本 409 拒绝），921 次固定版本命名图
读取成功，观测到 120 个原子见证版本。第 30/60/90/120 笔写入后的两图检查点
均发布新版本，原生耗时分别为 417.327/366.756/425.510/444.393 毫秒，
各有 16/17/18/20 次读取请求与命令时间区间相交。148 个原生命令均返回 0，
服务正常停止，无遗留进程、意外结果错误或资源保护触发。

检查点保持原 64 MiB 参数，初始/混合原生期限 120/45 秒，整体 900 秒保护。
私有文件逻辑空间采样峰值 679,395,851 字节；子进程树 RSS 采样峰值
464,359,424 字节（准备）和 72,916,992 字节（混合）；采样不是硬上限保证。
这是固定节奏、响应驱动的合成正确性验收，不代表最大吞吐、检查点导致的
P95/P99 变化、生产承诺、该测试中的备份恢复或后续源码与制品的完整验收。
千万级初始检查点与[独立分阶段恢复](p3-checkpoint-10m-staged-recovery-qualified.md)已分别通过固定合成条件；[独立千万级有限网格持续正确性验收](p3-sustained-grid-10m-finite-qualified.md)也在同一先前源码上通过固定合成条件；其他恢复条件及真实应用验收仍待完成。
