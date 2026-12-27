# Private native read-phase attribution / 私有原生读阶段归因

**Diagnostic evidence only.** This is one prespecified, instrumented,
direct-native synthetic run, not a public optimization, service performance
benchmark, or P95/P99 qualification. The instrumentation is private and
compile-gated; it is not published or enabled in the product. No runtime
or default change is proposed here. The previous
[fixed-arrival post-checkpoint diagnosis](p3-post-checkpoint-read-diagnostic.md)
and its original overlap **HOLD** remain separate and unchanged.

**仅为诊断证据。** 本次为一轮预先固定方案的合成数据原生直连诊断，
不是公开性能优化，也不是服务端吞吐、P95/P99 认证。计数器仅存在于
私有编译版本，未发布、未在产品启用；没有修改产品运行行为或默认配置。
此前固定速率的检查点重叠试验仍为 **HOLD**，不能用本文结论替代。

## Identity and qualification / 构建身份与前置验证

- Public runtime source: `bafd411f33a682962ae1f2dd77d325d227c63911`;
  private instrumented candidate source `ce8c6addc9232dc2df498decd7e3cfaf80fb80bc`
  (not a public release or product commit). GCC Debian 14.2.0-19, Linux.
- Ordinary CLI rebuild with instrumentation compiled out reproduced the
  original verified native SHA-256
  `dbdf1bed3f8c2ab46fb4be3c3d87584a9673d707dedbd3fb35552c712cd52907`
  byte-for-byte. Private instrumented CLI SHA-256
  `1519d86eeaf3ca1a79749fc19796b7e8c182771ce81fc04eb03813006901b7ba`.
  The only replaced native objects were the CLI and snapshot translation
  units; unchanged objects and dependencies were pinned.
- Prior correctness-only gate: 69/69 exact protocol frames across ordinary
  binary with environment switch set, instrumented binary with switch absent,
  and instrumented binary with switch set. 51 expected successes and 18
  exact expected errors (missing/corrupted components, stale version,
  deadline/cancellation); both existing managed-default-cache HTTP
  regressions passed with opt-in absent. Only enabled workers emitted
  diagnostic summaries: nine graceful logs reconciled 22 frames including
  six expected errors. A deliberately killed enabled worker had completed
  one known query but emitted **no** graceful summary; its missing summary
  was correctly rejected as incomplete. A fresh post-kill worker returned
  the exact result. No summary was synthesized.

普通构建关闭编译开关后，CLI 字节级复现原有二进制。先独立通过
69/69 次正确性校验（51 成功、18 预期错误），并验证两组既有 HTTP
回归。仅开启诊断的工作进程输出汇总：9 个正常退出汇总共 22 次请求、
含 6 次预期错误；被强制终止的进程即使已成功返回一条查询，也没有
正常退出汇总，按不完整处理，不补造计数。

## Fixed scope and integrity / 固定范围与完整性

Two fresh, owned copies of the first paired retained synthetic catalogs
from the earlier fixed-arrival run were used, WAL-present first and
checkpointed second. Both represent the same RDF data; retired unreferenced
WAL/base files are not active inputs. The default graph active base was
8,540,421 bytes plus one active 13,200,090-byte WAL segment, versus an active
10,070,775-byte checkpointed base and zero active WAL segments.

Per condition, four persistent native workers (Q opcode only) used the
same scoped-default/replay-reuse options, 16 MiB graph and query workspace,
one query thread and 15-second native timeout. Each had one first request
released by a four-worker barrier, then 64 fixed queries (16 each of point
positive, point negative, three-hop positive, three-hop negative). The
same 260 distinct prior-schedule slots were used in both conditions; no
pre-queries, hidden warm-up, retries, dropped results, or new queries.
Filesystem copying and full verification can warm OS pages. “First/cold”
here means the first request on an empty *worker replay cache*, not cold
disk or filesystem cache.

同一合成 RDF 数据的两份独立目录副本，先含 WAL、后已检查点，均为
四个常驻只读进程、16 MiB 工作区、单查询线程、15 秒超时。
每个进程先执行一次屏障释放的首请求，随后 64 次固定查询：
点查命中/不命中、三跳命中/不命中各 16 次。两种状态均使用相同
260 个既定请求，不重试、不丢弃、不另加预热。复制和完整校验可能使
操作系统页缓存变热；本文“冷”只指进程内重放缓存尚未建立。

| Validation / 校验 | WAL present / 有 WAL | Checkpointed / 已检查点 |
| --- | ---: | ---: |
| Exact typed responses / RDF 类型及内容精确响应 | 260/260 | 260/260 |
| Graceful complete worker summaries / 完整进程汇总 | 4 × 65 | 4 × 65 |
| Expected/actual error count / 错误 | 0 | 0 |
| Exact full pre- and post-read independently pinned RDF / 前后完整 RDF | 2/2 | 2/2 |
| Active WAL segments pre/post / 活跃 WAL | 1 / 1 | 0 / 0 |
| Physical catalog inventory unchanged / 目录物理文件不变 | 10/10 | 11/11 |

All four full proofs matched the independent canonical RDF oracle:
1,203,002 triples, 75,394,153 bytes, SHA-256
`80df80e741651d041ef03885dc2ba677a4af7a202f8fd7739ad05c2d272c6d91`.
Native pinned dataset integrity and two-graph metadata checks passed
before and after both conditions. Original retained evidence and both
owned copy inventories, including HEAD, were byte-identical before/after.

四次完整校验均与独立 RDF 预期一致，且原始保留证据及两份复制目录所有
物理文件（含 HEAD）字节哈希不变。

## Observed replay paths and exact fingerprint work / 路径与指纹工作量

| Diagnostic counter / 诊断计数 | WAL present / 有 WAL | Checkpointed / 已检查点 |
| --- | ---: | ---: |
| Cold checked replay / 首次校验重放 | 4 | 0 |
| Verified replay hit / 校验后重用 | 256 | 0 |
| Fresh zero-WAL view / 无 WAL 普通新视图 | 0 | 260 |
| Other paths and errors / 其他路径及错误 | 0 | 0 |
| Base bytes passed to fingerprint / 基础文件哈希字节 | 2,254,671,144 | 0 |
| WAL bytes passed to fingerprint / WAL 哈希字节 | 3,484,823,760 | 0 |
| Base fingerprint pread attempts / 基础文件读取尝试 | 275,352 | 0 |
| WAL fingerprint pread attempts / WAL 读取尝试 | 425,568 | 0 |

An eligible verified hit consumes one complete base and active-WAL
fingerprint pass, while each initial admission consumes two passes
(including recheck). The 256 hits and four admissions therefore reconcile
264 passes exactly against file lengths and 8 KiB chunks. These are
logical bytes hashed and actual fingerprint pread attempts, not physical
disk reads. A zero-WAL view does not use this fingerprint path; zero
counters do **not** mean zero reads, zero checksum/CRC verification, or
zero work.

256 次重用和 4 次首次重放，恰好对应 264 次完整指纹扫描
（首次重放需再次校验）。计数为实际送入哈希的逻辑字节及指纹路径
pread 调用尝试，不是物理磁盘读取量。无活跃 WAL 路径不执行该重放缓存
指纹步骤，零计数也不代表没有读取、CRC 校验或其他工作。

## First-worker phases / 首次请求阶段

Actual instrumented measurements in milliseconds. Worker process CPU
includes concurrent threads within that worker. Wall and CPU are
distinct; do not subtract or sum overlapping phase durations.

单位毫秒，为实际仪表化阶段记录。进程 CPU 包含该工作进程内其他线程，
并不等于墙钟时间。阶段存在包含关系，不可简单叠加。

| State / 状态 | Worker / 进程 | First frame wall / 首请求墙钟 | Process CPU / 进程 CPU | Fingerprint wall / 指纹 | Replay/fresh-open wall / 重放或打开 | Algebra/encode wall / 查询编码 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| WAL | 0 | 4,074.635 | 4,065.536 | 115.743 | 3,954.675 | 2.696 |
| WAL | 1 | 3,902.293 | 3,901.817 | 67.319 | 3,832.586 | 1.301 |
| WAL | 2 | 5,094.817 | 5,064.100 | 126.141 | 4,967.336 | 0.254 |
| WAL | 3 | 3,079.284 | 3,067.967 | 88.129 | 2,990.107 | 0.345 |
| Checkpointed | 0 | 2.157 | 2.135 | 0 | 0.126 | 0.310 |
| Checkpointed | 1 | 3.822 | 3.793 | 0 | 0.794 | 0.062 |
| Checkpointed | 2 | 1.538 | 1.538 | 0 | 0.032 | 0.351 |
| Checkpointed | 3 | 1.025 | 1.725 | 0 | 0.028 | 0.166 |

First dispatch spread across four workers was 1.331 ms (WAL) and
1.336 ms (checkpoint); measured first frame start spread was 12.722 ms
and 8.733 ms. These are actual observations, not a guarantee that the
processes started computing simultaneously; process startup was not
included in the first request phase.

首请求实际派发时间跨度为 1.331、1.336 毫秒；首帧开始跨度为
12.722、8.733 毫秒。并不能证明四进程同时开始计算；首次请求阶段
不包含进程启动耗时。

## Repeated-worker phases / 常驻进程后续请求阶段

Each column is a sum over **256** steady frames (64 per worker), not a
service elapsed interval or latency average/percentile. Times from the
same worker and phase are added across four workers. Inclusive WAL-pin
and recheck phases overlap the fingerprint phase, so the rows cannot
be added to obtain total work. Checkpointed first/steady samples share
the fresh path; the first sample stores only three phase-wall fields.
For that condition the unavailable split is marked rather than inferred.

每列是四个进程共 256 次后续请求的阶段累计时间（不是服务整体耗时，
也不是 P95/平均响应时间）。WAL pin/recheck 阶段包含部分指纹时间，
不得重复相加。无 WAL 路径的首/后续请求共用同一计数类别，首样本只
保存三项阶段墙钟；无法独立拆分的阶段不作推断。

| Steady phase total (ms) / 后续阶段累计（毫秒） | WAL wall | WAL CPU | Checkpointed wall | Checkpointed CPU |
| --- | ---: | ---: | ---: | ---: |
| Entire frame / 整帧 | 15,757.107 | 15,712.273 | 482.618 | 490.232 |
| Parse / 解析 | 64.992 | 65.114 | — | — |
| Catalog pin / 目录固定 | 69.991 | 71.289 | — | — |
| Fingerprint / 指纹 | 14,978.642 | 14,945.665 | 0 | — |
| Layout / 布局 | 43.591 | 43.832 | — | — |
| WAL pin (inclusive) / WAL 固定（含嵌套） | 9,555.846 | 9,518.474 | — | — |
| Replay/fresh open / 重放或打开 | 0 | 0 | 29.647 | — |
| Recheck (inclusive) / 再验证（含嵌套） | 0 | 0 | — | — |
| Algebra/encode / 查询及编码 | 130.222 | 130.888 | 179.277 | — |
| Response write / 写响应 | 176.002 | 178.700 | — | — |

For this private WAL-present profile, the repeated fingerprint scope
accumulated 14,945.665 ms of process CPU out of 15,712.273 ms of frame CPU
(95.12%, ratio from unrounded sums). This localizes a measured cost in the
combined byte-read/SHA fingerprint scope; the instrumentation does not
separately identify CPU costs of system calls vs SHA compression. On the
first worker request, checked replay dominates the observed phase time.
These findings are workload-specific and do not imply causal checkpoint
speedup, a measured production bottleneck, a change in SLA, or comparative
database performance. **No P95/P99, speedup, or throughput estimate is
reported from this run.** The instrumentation itself changes measurement
conditions; there is no matched uninstrumented performance arm.

在这个私有合成 WAL 场景中，后续请求的指纹阶段累计进程 CPU 为
14,945.665 毫秒，整帧累计为 15,712.273 毫秒，占 95.12%。
实际定位的是“读取字节并计算 SHA”的组合阶段，尚不能单独分辨系统调用
与 SHA 压缩计算的成本。首次请求则以校验重放阶段为主。
该结果不证明检查点带来因果提速，也不能外推为生产瓶颈、
SLA 或与其他图数据库的性能对比。本轮不报告 P95/P99、加速倍数或吞吐。
仪表化本身影响运行条件，没有配对的未仪表化性能组。

## Resource guard and disposition / 资源边界与结论

The original guard was retained: 4 native workers, 512 MiB address space
per worker, 1 GiB live aggregate child RSS, 3 GiB private logical files,
5 GiB workspace free at opening / 2 GiB continuing and 2 GiB tmp free;
CPU 0–3 client and 4–8 native, 900-second overall deadline with bounded
proof and frame phases. Actual sampled peaks: 67,977,216 B child-tree
RSS in proof/setup; 27,250,688 B live WAL and 23,003,136 B live
checkpointed; 821,560,822 B private logical files. Minimum workspace free
10,235,953,152 B and tmp free 5,181,054,976 B. There were 520 monitor
samples, three missed sampling slots, maximum observed gap 571.435 ms:
these are sampled, not continuous RSS measurements. All 24 owned direct
children were reaped, zero leftovers, zero cleanup timeouts, and no
guard fired. One completed run; no substitution for the earlier overlap
HOLD, no further rerun to improve outcomes.

资源约束未放宽。实际峰值内存、逻辑文件及最小剩余空间均在原约束内，
监控为采样值（3 个采样时隙错过、最大间隔 571.435 毫秒），不能当作
连续内存监控值。24 个直接子进程全部回收，无遗留、无回收超时、
无资源保护触发。仅完成这一轮诊断，不替换此前 HOLD，不存在为改善
结果而重复执行。

Maintain full component SHA validation, CRC checks, pin/version identity,
recheck, cancellation, bounded resource limits, and admission behavior.
A possible next engineering step is to distinguish system-call/input
read cost from SHA processing within the observed fingerprint scope,
and to investigate checked replay internals separately; any candidate
must preserve the same integrity contract and pass an independent
correctness and matched performance qualification. An operator may
separately validate an existing bounded checkpoint before a quiet
read-only window, subject to verified operational conditions; there is
no automatic checkpoint/worker warm-up policy change.

后续仅可在完整 SHA、CRC、版本固定、二次校验、取消、资源和准入约束
不变的前提下，进一步拆分指纹阶段读入与 SHA 处理的成本，以及重放内部
成本，再独立验证任何候选修改。可按已有运维指引在满足条件的安静只读
窗口前验证检查点；不新增自动检查点或隐式预热策略。
