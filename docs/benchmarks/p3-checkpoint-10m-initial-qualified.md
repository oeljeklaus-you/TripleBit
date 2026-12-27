# 10M initial checkpoint qualification / 千万级初始检查点验收

## Scope / 验收范围

One guarded run (2026-12-27) on public main
[`5639a88`](https://github.com/oeljeklaus-you/TripleBit/commit/5639a8817ee1f27de4ae09c422d02ecce090b8f4)
passed the original fixed 10M initial checkpoint and exact full-export
qualification. This is unreleased main evidence, not evidence for the
published v0.14.0 assets or a new release. The earlier
[120.215 s typed prepublication timeout](p3-checkpoint-10m-initial-retest.md),
with byte-identical catalog on refusal, remains valid at its own source and
host. This new run is **not** a matched cross-host speed comparison or a
reattribution of the earlier failure. The separate
[2.2M same-host checkpoint comparisons](p3-checkpoint-spill-order-qualification.md)
support the narrower tested sort optimization (both single-predicate pairs
faster, mixed-predicate timing inconclusive); they are not the 10M test.

2026-12-27 在公开 main `5639a88` 上按原定保护条件仅运行一次，固定千万级初始检查点及全量精确导出验收通过。
这属于尚未发行的 main 源码证据，不代表正式 v0.14.0 下载资产通过该项验收，也不是新版本发布。
此前[120.215 秒发布前类型化超时拒绝](p3-checkpoint-10m-initial-retest.md)及拒绝前后目录字节完全一致的记录，仍适用于当时的源码及主机。
本次不是跨主机匹配提速对照，不据此推断此前超时的具体原因。
独立[220 万同机检查点对照](p3-checkpoint-spill-order-qualification.md)仅支持所测狭窄排序优化：两个单谓词配对均更快，混合谓词计时无确定结论，并非本千万级测试。

## Exact product and fixture / 精确产品与用例

- Public Git tree / 公开 Git tree: `60a071c38c6d3c8239b625f4329a487be03e4a39`.
- Fresh native Make build / 重新执行原生 Make 构建: Debian x86-64,
  AMD EPYC 7763, G++ 14.2.0, glibc 2.41, `-O2 -std=c++20`.
  CLI SHA-256: `aefd4e04eeeb9736da8081bad6c8fcf70e611858d253c8f9dff5072fefbb5a29`.
  All 22 native object files and their 22 dependency files matched the
  independently qualified checkpoint candidate byte-for-byte.
  22 个原生目标文件及 22 个依赖文件均与已独立验收的检查点候选源码构建产物字节一致。
- Original synthetic grid / 原固定合成数据：10,000 subjects × 1,000 objects,
  one compact local LOAD, one default/named mirror marker transaction.
  Input / 输入 10,000,000 rows / 630,000,000 bytes;
  SHA-256 `ca33cebfc4ee5e7b01cdb6e7d0a5ec9af964365f77e2b7e95f8d40cbb534098e`.
  The [published historical fixture and initialization](p3-checkpoint-10m-initial-retest.md)
  were unchanged. No supplied or real customer data.
  原用例及初始化不变，没有使用实际客户数据。

## Actual completed run / 实际完成结果

| Phase / 阶段 | Observed seconds / 实测秒数 |
| --- | ---: |
| Compact LOAD / 紧凑载入 | 60.905846 |
| Default/named mirror update / 默认及命名图镜像更新 | 23.647188 |
| **Native initial checkpoint / 原生初始检查点** | **74.158865** |
| Native CLI checkpoint command / 原生 CLI 检查点命令 | 74.178961 |
| Graph open and WAL replay (within native checkpoint) / 图打开及 WAL 重放（检查点内） | 46.918639 |
| Bounded snapshot encode (within native checkpoint) / 有界快照编码（检查点内） | 27.069060 |
| Snapshot sync (within native checkpoint) / 快照同步（检查点内） | 0.103733 |
| Catalog publish (within native checkpoint) / 目录发布（检查点内） | 0.008992 |
| Version-pinned full N-Quads export / 固定版本全量 N-Quads 导出 | 33.430932 |
| External sort of full N-Quads / 全量 N-Quads 外部排序 | 8.528673 |
| Full pinned dataset verifier / 固定版本完整目录验证 | 0.754225 |

All 12 bounded command invocations exited 0 (including the external sort).
Native checkpoint staged and compacted one graph, published a new committed
catalog version and completed within the original 120 s native deadline.
Enabling the original fenced receipt policy also succeeded. The full export
was pinned to the reviewed version after that policy change. Its
10,000,002 RDF statements (the 10M original grid + two mirror statements)
matched the independent ordered model exactly; actual and expected SHA-256:
`e3c452657bb9f6b6b61479971380d47b0563f5fc9a5867f595e2f889c946b2c4`.
The full pinned verifier returned `status=verified`, `scope=dataset`,
`graphs=2` for the same reviewed version. No further checkpoint was attempted.

全部 12 次有界命令调用（含外部排序）退出码均为 0。原生初始检查点实际完成一张图的暂存及压缩，发布新的已提交目录，并满足原定 120 秒原生截止期限。
原有的带版本约束回执策略启用成功；随后以核对后的同一版本导出和完整验证。
10,000,002 条 RDF 记录（原始千万条网格 + 两条镜像记录）与独立有序模型完全一致，实际与预期 SHA-256 如上。
完整固定版本目录验证返回 `status=verified`、`scope=dataset`、`graphs=2`。
没有执行第二次检查点。

## Absolute guards and observations / 绝对保护条件与实测资源

Same 64 MiB checkpoint graph workspace, 120,000 ms native deadline,
140 s outer checkpoint timeout, 900 s overall guard, client CPU affinity
0–3 and native 4–8, `MALLOC_ARENA_MAX=2`; unchanged 4 GiB setup
address-space and sampled child-tree RSS guard, 1 GiB ordinary CLI
address-space cap, 3 GiB private logical disk cap, at least 5 GiB workspace
free on launch and at least 2 GiB free in each separate workspace and
native temporary backing store throughout the test. No increase or relocation
of the temporary allowance. / 固定 64 MiB 图工作区、原生 120,000 毫秒期限、外层检查点超时 140 秒、全程 900 秒保护；客户端 CPU 0–3、原生 4–8，`MALLOC_ARENA_MAX=2`。setup 地址空间及采样子进程树 RSS 上限 4 GiB，普通 CLI 地址空间上限 1 GiB；私有逻辑磁盘上限 3 GiB，启动前工作区至少 5 GiB 空闲，运行期间工作区与独立原生临时文件介质各至少 2 GiB 空闲。未扩大或迁移临时介质许可空间。

| Measure / 指标 | Observed bytes / 实测字节数 |
| --- | ---: |
| Initial workspace free / 初始工作区空闲 | 18,669,977,600 |
| Initial temporary-store free / 初始临时介质空闲 | 5,225,668,608 |
| Peak sampled aggregate child-tree RSS / 采样子进程树 RSS 峰值 | 1,918,615,552 |
| Peak sampled private logical disk / 采样私有逻辑磁盘峰值 | 3,187,947,393 |
| Minimum workspace free / 工作区最少空闲 | 15,481,802,752 |
| Minimum temporary-store free / 临时介质最少空闲 | 3,804,655,616 |

1,128 resource samples, no guard triggered, final postcheck passed, disposable
fixture removed and temporary-store free space returned to its initial
observed value. **The sampled private logical disk peak was only 33,278,079
bytes (~31.7 MiB) below the 3 GiB cap.** This thin measured margin does not
prove capacity headroom for broader graphs or production storage. RSS and
logical disk figures are sampled observations for the entire qualification,
not an allocated quota, graph-only memory peak, hard deadline or SLA.
No guard was relaxed to obtain the pass.

全程 1,128 次资源采样，未触发保护，结束后检查通过；可丢弃测试数据已移除，临时介质空闲空间恢复至初始观察值。
**私有逻辑磁盘采样峰值仅低于 3 GiB 上限 33,278,079 字节（约 31.7 MiB）。** 不得据此推断更一般图结构或生产磁盘存在充分余量。
RSS 与逻辑磁盘均为完整验收过程的采样观测，不是已分配硬配额、纯图引擎内存峰值、硬截止期限或 SLA。
本次未放宽任何保护条件。

## Remaining separate gates / 仍须单独完成的验收

This closes only the tracked **fixed 10M initial checkpoint plus exact full
RDF export and verification** gate on this host and exact source. It did not
run a sustained mixed read/write workload, measured checkpoint-overlap HTTP
latency, 10M backup/restore, a recorded write at 10M, application RPO/RTO, or
measure query P50/P95/P99. Fenced receipt-policy enablement is not recorded
write replay/recovery at this scale. A representative authorized workload,
resource and recovery targets, and exact target-host package install,
upgrade and rollback remain separate. The [exact Linux package acceptance](p3-linux-package-upgrade-qualification.md) passed independently on one Debian x86-64 host; it is not part of the 10M run. No production certification,
competitive throughput, universal speedup or full-commercial-readiness claim.

本次仅关闭所跟踪的固定主机、精确源码上的**千万级初始检查点、精确全量 RDF 导出及验证**条件。
未运行持续混合读写、检查点重叠 HTTP 延迟、千万级备份恢复、千万级记录写入或真实应用 RPO/RTO，也未测量查询 P50/P95/P99。
启用回执策略并不代表千万级记录写入重放/恢复已验收。
代表性授权负载、资源与恢复指标、目标机器精确软件包安装、升级和回滚仍须分别验收。[精确 Linux 软件包验收](p3-linux-package-upgrade-qualification.md)已在一台 Debian x86-64 主机独立通过，不属于本次千万级用例。
不宣称生产认证、竞争吞吐优势、普遍提速或完整商用验收完成。
