# Private native subphase diagnostics / 私有原生子阶段诊断

Two separate instrumented, fixed synthetic diagnostics extend the
[520-frame native attribution](p3-private-native-read-phase-attribution.md).
**Both proposed optimizations remain HOLD.** The two private compile-gated
diagnostic binaries are not public releases or defaults. Neither a
larger read-buffer optimization nor an ascending cold-replay optimization
has been implemented. This is not an A/B comparison, P95/P99, throughput,
causal speedup, deployment or production-SLA claim. Prior fixed-arrival
overlap HOLD is unchanged.

两轮独立的小型仪表化合成诊断，补充此前 520 次原生读归因。
**两项优化假设均为 HOLD。** 私有诊断编译未发布、未作为产品默认；
未实现更大的读取缓冲区或升序冷重放优化。本文不是 A/B 性能对比、
P95/P99、吞吐、因果提速或生产服务保证；此前固定速率重叠试验的
HOLD 不变。

## Fixed fixture and independent checks / 固定数据与独立校验

Each diagnostic was a separate actual run on a freshly owned copy of
the same pinned WAL-present synthetic catalog: active default base
8,540,421 bytes, one active WAL 13,200,090 bytes, with 200,000 inserted
rows in its 13,200,000-byte canonical batch. Four persistent native
Q-only workers each performed one barrier-released first query followed
by four predetermined queries (point positive/negative, three-hop
positive/negative), using the same fixed prior schedule slots. Each
run returned 20/20 exact typed responses; no warmup, dropped queries
or retries. Default scoped read/reuse was unchanged: 16 MiB graph/query
workspace, one query thread and 15-second native timeout. “Cold” means
an empty worker-local replay cache, not cold disk/OS cache.

Both runs independently verified native pinned catalog integrity and
exact full canonical RDF **before and after**: 1,203,002 rows,
75,394,153 bytes, SHA-256
`80df80e741651d041ef03885dc2ba677a4af7a202f8fd7739ad05c2d272c6d91`.
The pinned version and all ten physical catalog files including HEAD
were unchanged; retired files are not active input.

每次都独立复制同一份已知含 WAL 的合成目录，四个常驻原生只读进程
按相同的固定请求执行：每进程一次屏障首查询、随后四次点查/三跳
正负样本，各轮 20/20 精确返回。无隐式预热、丢弃或重试；
工作区、线程及超时等设置未改变。首请求指进程内重放缓存尚未建立，
不是磁盘或操作系统页缓存冷启动。两轮各自的前后完整原生校验及
独立 RDF 哈希均通过：1,203,002 条记录、75,394,153 字节；
目录版本及十个物理文件（含 HEAD）不变。

| Private diagnostic / 私有诊断 | Exact private source identity / 源码 | Instrumented binary SHA-256 / 二进制 |
| --- | --- | --- |
| Cold materialization / 冷重放物化 | `0caf847318d0c6daea88d8f04d31efc6df4a3dae` | `2ba9a28cda81f356c973fe0dab9fbd8fdfc5dc55e466aea4d876c5305296f8a3` |
| Fingerprint subphases / 指纹子阶段 | `d5d3f8bb55fbc267baadf11df6d2301df64bc5ba` | `852a7838097ad29b51734fe39aa231a2a7e2c55db5daf1dd4b944ce497e0718c` |

The cold diagnostic's macro-OFF build reproduced ordinary CLI SHA-256
`dbdf1bed3f8c2ab46fb4be3c3d87584a9673d707dedbd3fb35552c712cd52907`.
The fingerprint diagnostic's second-macro-OFF build reproduced the
prior private V1 binary
`1519d86eeaf3ca1a79749fc19796b7e8c182771ce81fc04eb03813006901b7ba`.
These exact byte reproductions are correctness controls, not comparative
timing arms. 前置的关闭编译开关字节级一致性仅为正确性控制，不是
未仪表化性能对照组。

Evidence identities (SHA-256, not public reproduction assets): cold
result `d943bec5cee032210e83082cbe3741e8adf07b8cc34a836de3cacde3ccee3a10`,
independent physical oracle
`8eb4fc30fb6880f59fd2660bb674bd7b79e4ed60f4f0612425a21aaf6f836ee5`;
fingerprint result
`c04faa4951c6ad87620ad0a879a3cf251d50618244837ac977cf179a5c51bd2a`.
这些仅为证据哈希标识；私有原始诊断材料未发布。

## Cold materialization / 冷重放物化

The corrected prior small correctness gate returned 10 exact frames
and one expected checksum refusal; the earlier stopped smoke is
preserved. In this separate 20-frame run, exactly four cold
materialization summaries were produced (one per worker; no extra
summary on its four subsequent hits). All four agree with exact
physical-ID oracle counters. An independently derived physical oracle,
using checked base lexical term records and canonical WAL row order,
identified a strictly ascending and eligible physical-ID prefix of
200,000/200,000 rows for this one fixture. This is not inferred from
lexical ordering alone, and is not general eligibility evidence.

前置小型正确性试验经修正后 10 次精确响应、一次预期校验错误；
此前停止记录仍保留。本轮四个首请求分别生成一个物化汇总，
后续命中不生成额外汇总。独立物理 ID 预期在本数据中确认
200,000/200,000 行满足严格升序及候选前缀条件，但并非根据字符串
顺序推断，也不代表其他负载满足该条件。

| Per cold worker / 每个冷重放进程 | Exact observation / 精确计数 |
| --- | ---: |
| Canonical buffered segment/batch / 规范化缓冲批次 | 1 / 1 |
| Insert rows and overlay calls / 插入及覆盖调用 | 200,000 / 200,000 |
| Strict and eligible physical-ID prefix / 升序及候选前缀 | 200,000 / 200,000 |
| Buffer refills and bytes / 缓冲补充 | 3,223 / 13,200,000 B |
| Term-cache hits/misses / 术语缓存命中、未命中 | 397,839 / 202,161 |
| Local dictionary hits/misses; base probes / 局部字典命中、未命中；基础探测 | 580 / 201,581; 201,581 |
| New physical terms; direct lookups / 新术语；直接查找 | 1; 0 |
| Sampled rows (every 127th) / 每 127 行采样 | 1,574 |
| Sample normalize/cache calls / 采样规范化及缓存调用 | 4,722 / 4,722 |
| Sample local/base/overlay calls / 采样局部、基础、覆盖调用 | 1,588 / 1,585 / 1,574 |

The observed complete materialization, journal and refill CPU clocks
are separate from the sampled row-apply and subphase clocks below.
They have different denominators; **do not multiply sampled clocks**
to impute exact whole-phase costs or sum nested phases. Milliseconds
are accumulated CPU observations in this instrumented run only.

以下完整物化、日志重放和缓冲补充 CPU 计时，与采样行应用的计时分母
不同；不得按采样率外推成完整阶段成本，也不可相加嵌套计时。

| Worker / 进程 | Materialize CPU ms | Journal CPU ms | Refill CPU ms | Sample apply CPU ms | Sample base-probe CPU ms (% of apply) | Sample overlay CPU ms (% of apply) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 2,299.682 | 2,299.633 | 14.909 | 27.315 | 11.713 (42.88%) | 5.492 (20.10%) |
| 1 | 2,340.757 | 2,340.702 | 14.690 | 29.443 | 13.299 (45.17%) | 5.952 (20.21%) |
| 2 | 2,307.627 | 2,307.564 | 14.140 | 28.236 | 11.342 (40.17%) | 5.799 (20.54%) |
| 3 | 2,310.073 | 2,310.059 | 14.930 | 29.134 | 13.214 (45.36%) | 5.633 (19.33%) |

Although this fixture's full physical prefix is eligible, overlay is
only about 19–21% of sampled apply CPU, while sampled base probes
account for about 40–45%. The prespecified requirement that the overlay
phase materially dominate sampled CPU is not met. **HOLD ascending
physical-hint extension into ordinary cold reads.** Base-probe data is
a clue for further diagnosis, not proof of a general, safe optimization.

虽然本特定数据完全满足升序候选条件，采样行中覆盖操作约占 19–21%，
基础探测约占 40–45%，未达到预定“覆盖操作是主要瓶颈”的条件。
**普通冷读的升序物理提示扩展仍 HOLD。** 基础探测仅为进一步诊断
线索，不是已证明可安全提速。

## Fingerprint subphases / 指纹子阶段

Prior V2 correctness returned 31/31 exact Q frames, including four
expected errors. Seven graceful paired summaries contained 21 frames
and 20 sampled frames; the eight-frame cap worked. Killed worker
missing-summary and truncated-input abnormal-EOF cases were rejected,
with no fabricated frames. The separate 20-Q attribution returned four
complete paired V1/V2 summaries, with four cold replays and 16 verified
hits. V1 accounts all 24 full passes (two cold + four hit per worker);
V2 samples only component chunk indices 0,64,128,..., within the
original 8 KiB read/check sequence. All exact denominator checks passed.

前置 V2 正确性 31/31，含四个预期错误。七个正常成对汇总共 21 次请求、
20 次采样，八帧上限生效。强制终止缺失汇总、截断输入异常 EOF 均被拒绝，
未补造记录。20 次实际小型归因取得四组成对汇总，4 次首次重放、16 次
校验后重用。V1 完整计量 24 次指纹扫描；V2 只采样原有 8 KiB
块序号 0、64、128……，所有分母精确一致。

| Exact work / 精确工作量 | Base / 基础文件 | WAL |
| --- | ---: | ---: |
| Full V1 hashed bytes / 全量哈希字节 | 204,970,104 | 316,802,160 |
| Full V1 fingerprint pread attempts / 全量指纹读取尝试 | 25,032 | 38,688 |
| Selected V2 blocks / 采样块 | 408 | 624 |
| Selected V2 bytes / 采样字节 | 3,342,336 | 5,111,808 |
| Selected V2 pread attempts; top stops / 采样读取尝试；起始取消检查 | 408; 408 | 624; 624 |

Total sample: 1,032 blocks / 8,454,144 bytes (1.62% of the 63,720
chunk reads), zero EINTR. Read-loop-inclusive clock includes pread,
loop, original and sampled attempt accounting and any nested EINTR
stop check; it is not pure kernel syscall time. SHA-update clock
excludes setup/finalization, and top-stop clock is separate. Do not
add nested EINTR clock to the loop clock, or extrapolate sample totals
to the remaining fingerprint work.

总共采样 1,032 块、8,454,144 字节（约占 63,720 次读取的 1.62%），
无 EINTR。读循环计时包含读取、循环和原有/新仪表化计数，亦可包含
EINTR 取消检查；不是纯系统调用 CPU。SHA update 不含初始化及结束。
不能重复相加嵌套检查，不能将采样时间外推覆盖全部指纹工作。

| Later verified-hit samples / 后续命中采样 | Base read-loop CPU share | Base CPU µs/read block | WAL read-loop CPU share | WAL CPU µs/read block |
| ---: | ---: | ---: | ---: | ---: |
| Worker 0 | 21.80% | 1.791 | 21.80% | 1.786 |
| Worker 1 | 18.49% | 1.621 | 23.35% | 1.944 |
| Worker 2 | 17.80% | 1.300 | 12.30% | 1.527 |
| Worker 3 | 19.59% | 1.535 | 17.89% | 1.630 |
| Aggregate / 汇总 | 19.44% | 1.562 | 18.11% | 1.722 |

Shares divide read-loop CPU by sampled disjoint read-loop + SHA-update
+ top-stop CPU, not the full fingerprint clock. The raw sampled hit CPU
sums (read/update/top-stop) are 424,782/1,589,181/170,653 ns for base
and 716,251/2,867,076/372,806 ns for WAL. A cold base sample outlier
(worker 0, 76.07% read-loop share and 23.256 µs/block) was retained;
other cold base workers' shares were 20.19%, 20.35%, 20.49%, and cold
WAL shares were 18.88%, 18.97%, 12.81%, 19.80%. Do not treat the
outlier as a repeatable hit-path characteristic.

占比的分母仅为采样的读循环、SHA update、起始取消检查 CPU 之和，
不是完整指纹计时。后续命中采样的原始累计 CPU（读循环/update/检查）
基础文件为 424,782/1,589,181/170,653 ns，WAL 为
716,251/2,867,076/372,806 ns。保留首次读取基础文件的异常高占比
（进程 0，76.07%、23.256 µs/块）；其他首次基础文件与 WAL
样本并不重现此现象。

Every stable sampled share is below the prespecified approximate 35%
read-loop criterion. Absolute read-loop clocks of roughly 1.3–1.9 µs
per block are comparable to the **unmeasured** observer overhead range:
three disjoint clock scopes per selected block imply 12,384 clock
calls total; an illustrative 0.2–1 µs clock pair would cost roughly
1.2–6 µs per sampled block. No overhead correction, no scaling to
unsampled work, no causal decomposition claim. There is no consistent
material read-loop signal above that observer floor. **HOLD 32 KiB read
scratch.** A materially larger read cannot be assumed to improve SHA
work or preserve the existing 8 KiB stop-observation boundary. Full
fingerprints, CRC, immutable pin/version, stamp/recheck, and resource/
cancellation contracts stay unchanged.

所有后续样本的读循环占比低于预定约 35% 的条件，单块计时约
1.3–1.9 µs，接近未经测量的仪表开销估计范围。每个采样块三个
不重叠时钟阶段，累计 12,384 次时钟调用；假设每对时钟耗时
0.2–1 µs，对单块的影响约为 1.2–6 µs，这只是估算。
不扣除或外推仪表开销，不作纯 CPU 瓶颈的因果结论。
**32 KiB 读缓冲假设 HOLD。** 不改变全量哈希、CRC、版本固定、
二次验证、8 KiB 取消检查及资源限制。

## Guard and disposition / 资源边界与结论

Both separate runs had a 300-second total bound, four workers, worker
512 MiB AS, parent/setup AS at most 4 GiB, aggregate sampled RSS ≤2 GiB,
owned logical bytes ≤1.5 GiB, workspace free ≥5 GiB and tmp free ≥2 GiB.
The fingerprint run additionally kept a stricter 1 GiB live aggregate
RSS and 1 GiB proof CLI AS. No guard fired; all owned child groups were
reaped. The observer is sampled, not a continuous RSS monitor.

| Actual guard observation / 实际资源观测 | Cold materialization | Fingerprint subphases |
| --- | ---: | ---: |
| Sampled RSS peak / 峰值内存 B | 105,017,344 | 67,977,216 |
| Private logical bytes peak / 峰值自有逻辑字节 | 414,350,737 | 429,176,766 |
| Minimum workspace free / 最小剩余工作区 B | 9,460,396,032 | 9,060,061,184 |
| Minimum tmp free / 最小剩余临时空间 B | 5,181,054,976 | 5,182,619,648 |

Fingerprint guard recorded 269 samples, four missed sampling slots,
maximum gap653.496 ms and 12 direct children reaped without leftovers/
timeouts. The two actual observations are from independent privately
instrumented binaries, not matched cross-run performance comparisons.
No higher throughput or lower latency, P95/P99, SLA, or product capacity
claim follows. No code path, default or published release was changed.

两轮均在既定 300 秒及内存/空间限制内，无保护触发、所有自有子进程
回收。指纹诊断监控 269 次、错过 4 个采样时隙、最大间隔 653.496 ms，
12 个直接子进程全部回收。两轮的二进制仪表化方式不同，不做跨轮
性能比较，不能据此承诺更高吞吐、低延迟、P95/P99、SLA 或生产容量。
未修改任何产品路径、默认配置或公开版本。
