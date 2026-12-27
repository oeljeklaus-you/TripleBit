# 10M paced sustained finite-grid qualification / 千万级有限网格持续正确性验收

A distinct, bounded synthetic sustained correctness variant passed once on
tested predecessor `b0a93749f6b622032ae45693315e403ceab57fbf`, native
binary SHA-256
`aefd4e04eeeb9736da8081bad6c8fcf70e611858d253c8f9dff5072fefbb5a29`.
It retained the original compact grid and mixed workload from the
[historical sustained pilot](p3-sustained-grid-pilot.md), but used exact
finite-grid membership instead of external sorting for verification, and
released the verified owned input and raw export before mixed execution.
The earlier original sorted-export 10M sustained profile was held under
unchanged resource limits after a historical initial checkpoint timeout
and subsequent thin sampled disk margin assessment. That historical
outcome is preserved; this is a separately specified variant's actual
pass, not a retry or revision of that result.

The input contained 10,000,000 N-Triples (630,000,000 B), SHA-256
`ca33cebfc4ee5e7b01cdb6e7d0a5ec9af964365f77e2b7e95f8d40cbb534098e`.
Managed native LOAD, initial checkpoint, receipt policy and full pinned
initial RDF verification passed. The original paced writer issued 120
version-fenced recorded ground DELETE/INSERT transactions at one-second
target intervals, each replacing the atomic witness in both graphs
(two inserted and two deleted). Four response-dependent reader loops
checked positive/negative fixed endpoints, exact 1,000-object adjacency,
atomic default/named witnesses, catalog metadata and pinned named graph
GET. Expected stale 409 responses were counted separately, not retried.
The serial writer paused for full two-graph checkpoints after writes
30, 60, 90 and 120 as readers continued. No vacuum, deletion of immutable
graph or WAL generations, or extra recovery phase occurred.

| Correctness evidence | Observed result |
| --- | --- |
| Recorded writes / distinct committed receipts | 120 / 120, all individually exact on readback; usage 120 |
| Mixed phase elapsed | 122.906037 s (paced correctness, not maximum throughput) |
| Four reader cycle counts | 1,051 / 1,052 / 1,048 / 1,048 |
| Measured read HTTP requests | 5,248, including metadata and 14 expected stale 409s |
| Successful version-pinned named GETs | 1,035 |
| Distinct observed atomic witness epochs | 119 |
| Original-ID replay / stale different-ID attempt | exact replay, HEAD unchanged / explicit refusal, absent receipt, HEAD unchanged |
| Initial and final complete RDF | 10,000,002 statements / 630,000,153 B each; both graphs fully verified at each pinned version |
| Native commands / owned cleanup | 148 exit zero; 149 owned children reaped, no leftovers |
| Unexpected result mismatch, transport error or guard stop | none observed |

| Checkpoint after write | Native elapsed (s) | Measured command span (s) | Intersecting read intervals |
| ---: | ---: | ---: | ---: |
| 30 | 2.116602 | 2.140682 | 95 |
| 60 | 2.886228 | 2.992129 | 124 |
| 90 | 2.442979 | 2.560907 | 112 |
| 120 | 3.713185 | 3.788930 | 157 |

All four checkpoints compacted both graphs and published a new version.
Measured intersections include point, adjacency, atomic witness, catalog,
successful pinned GET and expected stale pin requests; intersection is
not a causal estimate of maintenance latency. The separate initial
default-graph checkpoint's native duration was 52.480087 s.

## Exact full RDF and retained storage

Actual full pinned raw N-Quads digests were:

- Initial: `e3c452657bb9f6b6b61479971380d47b0563f5fc9a5867f595e2f889c946b2c4`
- Terminal epoch 120: `fffdd031198181cbf530fdc3b6b716554a00b19dcb4778a6121b52f091dc0f50`

Each actual export was checked by an independent exact multiset oracle:
all ten million distinct default-graph pairs in the 10,000-subject ×
1,000-object grid (1,250,000-byte presence bitset rejecting duplicate,
missing, or unexpected pairs), and precisely the two expected singleton
marker rows in their respective graphs with the required epoch. Both
graphs also passed full native integrity verification at each pinned
version. An independent canonical expected RDF digest used the known
verified input and explicit witness rows; actual raw export digests
matched it in this run, but raw digest and expected canonical digest
are distinct evidence and exact membership does not assume export
ordering. This avoided duplicate external-sort files. The harness
released only its own proven input and two raw export payloads after
verification, retaining all database components, receipts and evidence.

At checkpoint boundaries and the terminal inventory, observed immutable
snapshot/WAL component counts were 5 → 67 → 129 → 191 → 253 → 253. All
observed component identities and sizes were retained, and the initial
immutable component hashes matched the final inventory. The initial
catalog regular-file inventory was 715,630,836 B (9 files), terminal
1,058,629,188 B (378 files), including 1,058,254,764 B across the 253
observed immutable graph/WAL components. These are logical regular-file
sizes at recorded boundaries, not physical allocation or disk reclamation.

## Resource safeguards and limits

Linux x86-64, glibc 2.41; client CPU affinity 0–3, native/service 4–8.
The original checkpoint memory parameter remained 64 MiB, initial native
deadline 120 seconds/outer 140 seconds, each mixed native deadline 45
seconds/outer 50 seconds, writer wait bound 240 seconds and overall wall
guard 900 seconds. Per-process setup AS and sampled setup child-tree RSS
4 GiB; ordinary CLI AS 1 GiB, live sampled aggregate RSS 1 GiB and
service/worker AS 512 MiB. Original private logical disk guard 3 GiB,
opening workspace free floor 5 GiB and independent workspace and temporary
backing free floors 2 GiB. A fixed extra 768 MiB per-file hard limit and
128 MiB reservation safety allowance were applied; all 11 stage admissions
passed.

Observed sampled private logical disk peak 1,975,662,311 B; child-tree RSS
peak 1,893,990,400 B (setup) and 105,218,048 B (live), minimum free
workspace 14,476,320,768 B and separate temporary backing 3,810,099,200 B.
No resource guard stopped the run. **1,922 resource samples, 196 missed
scheduled sampling slots, maximum actual gap 3.090388274 seconds**:
these are sampled observations, not hard aggregate quotas or continuous
peak guarantees.

This establishes the defined 10M paced synthetic single-node sustained
correctness scope on a predecessor. The [10M staged backup-cut recovery
qualification](p3-checkpoint-10m-staged-recovery-qualified.md) is separate;
no backup, restore, unread-response recovery or fault injection occurred
during this sustained run. The [fixed-arrival HTTP overlap
diagnostic](p3-http-fixed-arrival-diagnostic.md) remains held for
insufficient negative-query overlap sample counts and mixed matched
directions. Closed-loop paced results do not establish maximum throughput,
causal P95/P99 effect, or production SLA. Representative authorized
business load, latest runtime/artifact and supported target-platform
installation/upgrade/rollback, SDK integration, security and provenance
review remain separate gates.

## 中文摘要

在先前源码 `b0a9374` 上，独立千万级有限网格持续正确性验收一次通过。
历史原始排序导出方案的超时及资源余量限制记录保持不变；新方案采用逐条有限
网格精确核验，在初始证明成立后只释放本次已核验的自有输入与原始导出，
不进行回收/vacuum，不删除任何数据库快照、WAL 或回执。

原始固定 10,000,000 条输入、120 笔按一秒目标节奏记录的双图删除/插入、
四个响应驱动读取循环均保持原语义。120 个独立回执逐一读取一致，原 ID 重放
不改变 HEAD，过期不同 ID 被拒绝且无回执。混合阶段 122.906037 秒，
四个读取循环各为 1,051 / 1,052 / 1,048 / 1,048 轮；5,248 次计时读取
HTTP 请求含元数据与 14 次预期过期 409，1,035 次固定版本命名图读取成功，
观测到 119 个原子见证 epoch。第 30/60/90/120 笔写入后检查点均完整压实两图
并发布新版本，原生耗时分别为 2.116602/2.886228/2.442979/3.713185 秒，
与命令区间实际相交读取次数 95/124/112/157，不能由相交次数推导因果延迟。

初始和最终均核对 10,000,002 条 RDF、630,000,153 字节，两图固定版本
完整验证；位图逐对验证千万个键值及两个正确 epoch 的单例见证，原始导出
SHA 与独立字典序模型 SHA 本次一致，但不依赖导出顺序。5→67→129→191→253→253
个快照/WAL 组件全部保留，末期目录 1,058,629,188 字节/378 个文件，
初始不可变组件字节哈希不变。148 次原生命令返回 0，149 个自有子进程全部回收。

保留 3 GiB 私有磁盘、5 GiB 开始可用、工作区及独立临时空间各2 GiB 保留，
64 MiB 检查点参数，初始/混合原生120/45秒、整体900秒保护。
磁盘采样峰值 1,975,662,311 字节，准备/混合 RSS 峰值
1,893,990,400/105,218,048 字节；未触发资源保护，但1,922次采样错过196个
时隙、最大间隔3.090388274秒，不代表硬资源上限保证。该条件与独立千万级
分阶段备份恢复分别通过；本次未执行备份恢复、未知响应或崩溃注入。
代表性真实业务、最新源码及跨平台安装制品、固定到达率重叠长尾、安全及来源审核
仍需单独验收，不宣称最大吞吐、因果延迟改进或生产 SLA。
