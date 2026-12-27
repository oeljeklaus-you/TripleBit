# 10M staged recovery qualification / 千万级分阶段恢复验收

One bounded synthetic recovery-only run passed on tested predecessor
`b0a93749f6b622032ae45693315e403ceab57fbf`, with native binary
SHA-256 `aefd4e04eeeb9736da8081bad6c8fcf70e611858d253c8f9dff5072fefbb5a29`.
It uses the same compact 10M grid as the distinct
[initial checkpoint qualification](p3-checkpoint-10m-initial-qualified.md).
This neither changes the adverse historical timeout nor qualifies the
[original sustained 10M workload](p3-sustained-grid-pilot.md), later runtime
or installed release artifact.

The exact generated input contained 10,000,000 N-Triples (630,000,000 B),
SHA-256 `ca33cebfc4ee5e7b01cdb6e7d0a5ec9af964365f77e2b7e95f8d40cbb534098e`.
Native LOAD, mirror creation, original 64 MiB initial checkpoint and
receipt-policy enable completed. The initial checkpoint compacted the large
default graph. A first version-fenced recorded append added one triple
**only to the small named graph**, exact same-ID replay preserved HEAD and
receipt, and a subsequent checkpoint compacted that named graph alone.
The pinned backup captured this cut with both graphs and receipt 1.
A second explicitly recorded named-graph append to the live catalog
occurred after backup. Original-ID replay again preserved HEAD; backup
verification confirmed the later receipt absent. Restore into a fresh
independent catalog returned the original backup cut (not the later live
state). Live source and backup byte manifests stayed exact across restore
and read-only verification. Archive receipt-set coverage was checked before
the post-cut write; the restored receipt set matched the cut exactly.

| Stage | Exact RDF rows / bytes | Actual raw N-Quads SHA-256 |
| --- | ---: | --- |
| Initial | 10,000,002 / 630,000,153 | `e3c452657bb9f6b6b61479971380d47b0563f5fc9a5867f595e2f889c946b2c4` |
| Backup cut | 10,000,003 / 630,000,247 | `ec29144a3f473a862cd7c7db8973214f368d80c13e011a3725df3c60230dc116` |
| Live after later append | 10,000,004 / 630,000,341 | `22b73f7c834f1e3015683a3dcae6d3c00143c6cd270d4c732850be1fc90d3de6` |
| Restored cut | 10,000,003 / 630,000,247 | `ec29144a3f473a862cd7c7db8973214f368d80c13e011a3725df3c60230dc116` |

Each check used an actual full version-pinned sequential N-Quads export,
a strict independent finite-model multiset oracle and a complete native
integrity verifier for both graphs. The independent oracle classified every
row into the specified 10,000-subject × 1,000-object default-graph grid
(using a 1,250,000-byte bitset to reject duplicates and require every pair)
or an exact expected singleton in its graph, rejecting any extra/missing/
wrong-graph row. The ordered expected canonical model digest was computed
independently from the verified input and explicit singleton rows. In
this run the actual raw export digests also equalled the canonical expected
digests; the exact membership proof did not assume native raw export
lexical ordering and raw and canonical hashes are separate concepts.
No duplicate external-sort output was required. Only the owned verified
input and four raw payloads were released after proof. Live, archive,
restored catalogs and their manifests were retained.

| Additional evidence | Observed result |
| --- | --- |
| Recorded receipts (live / archive / restored) | 2 / 1 / 1; later receipt explicitly absent from archived/restored cut |
| Native commands and process cleanup | 51 exit zero, 51 owned children reaped, no leftovers |
| Initial checkpoint native time | 53.078305 s |
| Named-only checkpoint native time | 8.823 ms |
| Backup command / restore command | 0.812289 / 0.819951 s |

Command durations do **not** include the four full export/model checks
and other verification or represent full recovery time, RPO/RTO, SLA or
a matched speed comparison. The four actual full export commands alone
took 39.601, 32.488, 27.725 and 28.824 seconds respectively. No concurrent
read/write load, crash fault, unknown write-response recovery, or second
full default-graph rewrite was exercised here.

## Resource boundaries

Linux x86-64, glibc 2.41, client CPU affinity 0–3/native 4–8. Original
private logical disk cap 3 GiB, opening free workspace 5 GiB, separate
workspace/temporary free floors 2 GiB; initial setup per-process
address-space and sampled child-tree RSS caps 4 GiB, post-setup aggregate
RSS and ordinary CLI address-space caps 1 GiB. Original checkpoint
parameter 64 MiB, native deadline 120 seconds/outer 140 seconds, 900-second
overall deadline; backup and restore native/outer limits 120/140 seconds.
An additional 768 MiB per-file size cap and 128 MiB stage reserve margin
were fixed in advance. All 13 stage admissions passed.

Exact retained live / archive / restored regular-file inventories:
715,632,956 / 85,630,686 / 85,630,983 B respectively. Observed sampled private
logical disk peak 1,975,662,367 B; child-tree RSS peaks 1,654,140,928 B
(setup), 22,347,776 B (post-setup); minimum free workspace 15,535,136,768 B
and separate temporary backing 3,807,760,384 B. Resource sampling collected
1,861 samples, **275 missed scheduled slots, maximum actual gap
2.914160195 seconds**. No resource guard stopped this execution. The
observations are sampled and stage inventories describe actual check
points, not an instantaneous peak guarantee or hard aggregate quota.

Scoped 10M staged recovery is now demonstrated for this exact compact
default snapshot and named graph append/cut/restore flow. The separate [10M paced sustained finite-membership qualification](p3-sustained-grid-10m-finite-qualified.md) subsequently passed a distinct dual-graph synthetic mix on the same predecessor; it is not recovery evidence from this run. Open-loop checkpoint-overlap tail,
unknown-response/crash adversarial recovery at this scale, representative
authorized business load, installed-platform and latest-source acceptance
remain separate conditions. Do not generalize these command durations,
capacity or correctness results to untested workloads.

## 中文摘要

先前源码 `b0a9374` 上一次有界千万级分阶段恢复验收通过。使用固定
10,000,000 条图数据原始输入、大型默认图一次全检查点，随后仅向小型命名图
追加一条带版本约束的记录写入并完成命名图检查点；固定备份切点再向原库命名图
追加不同记录。两次原始 ID 重放均精确匹配、HEAD 不变。恢复到新库后，原库
包含 2 个回执、备份及恢复库均只包含切点 1 个回执，后续回执明确不存在；
恢复前后原库及归档字节清单一致。

四次完整固定版本 RDF 核验（初始、备份切点、后续追加原库、恢复切点）分别为
10,000,002 / 10,000,003 / 10,000,004 / 10,000,003 条，两图完整性均通过。
独立 1,250,000 字节位图逐条检查千万个默认图键值对，拒绝重复、遗漏、额外、
错误图数据；另精确检查命名图及默认图固定见证。原始导出 SHA 与独立字典序模型
SHA 在本次一致，但核验不依赖原始导出排序。仅在核验记录后释放本次生成的输入
及四个导出文件，原库、归档、恢复库均保留。51 次原生命令返回 0，51 个自有子进程
全部回收，未触发资源保护。

保持私有逻辑磁盘 3 GiB 上限、开始可用 5 GiB、工作区和独立临时空间各 2 GiB
保留、64 MiB 检查点参数、120 秒原生检查点期限、900 秒整体期限。
实际采样磁盘峰值 1,975,662,367 字节，准备及后续 RSS 峰值分别为
1,654,140,928 / 22,347,776 字节；1,861 次采样中错过 275 个采样时隙，最大
间隔 2.914160195 秒，不能视为硬资源峰值保证。初始原生检查点 53.078305 秒，
命名图检查点 8.823 毫秒，备份/恢复命令各 0.812289/0.819951 秒；后两者不含完整
导出核验，不是全部恢复耗时或生产 RTO。此为固定合成数据、紧凑默认图及小命名图
追加后的分阶段恢复条件通过，不代表千万级持续混合负载、崩溃/未知响应恢复、
生产 SLA、真实业务验收、后续源码或制品完整验收。
