# Post-fix replicated fixed-arrival overlap diagnostic (HOLD) / 修复后固定到达率重复配对重叠诊断（HOLD）

## Scope / 范围

A **new, separately predeclared** same-runtime diagnostic completed all 12
arms (six alternating AB/BA quiet/checkpoint pairs) on exact source
`bafd411f33a682962ae1f2dd77d325d227c63911` (source tree
`96030bc119c5c39038058cb70e6881d4f4649b25`, Python tree
`3a6f890a85afe36bb50f2575ba2fdacbd031f412`, native executable SHA-256
`dbdf1bed3f8c2ab46fb4be3c3d87584a9673d707dedbd3fb35552c712cd52907`).
The native build dependencies matched the previously qualified binary.
The [earlier stopped study and deterministic refusal-header fix](p3-replicated-overlap-refusal-hold.md)
remain distinct historical evidence; neither those observations nor the
earlier [four-arm diagnostic](p3-http-fixed-arrival-diagnostic.md) were
reclassified or pooled into this result.

Each fresh synthetic catalog contained 1,203,002 statements (dense
1,000 × 1,000 default-graph edges, selective three-hop routes, 200,000
pending edges, and default/named markers). The fixed schedule was 2,400
offers at 40/s over 60 seconds per arm: 570 each positive/negative point
and three-hop query, 60 unauthenticated and 60 version-pinned graph
controls. Every slot used the same two-second exact-result deadline and
15-second observation bound. No replacement requests, adaptive rate,
retry, or success-only percentile; read-only loopback HTTP and one
default-graph checkpoint per overlap arm, with 64 MiB workspace, 45 s
native / 50 s outer checkpoint bounds (initial checkpoint 120 s native /
140 s outer). Same host, client CPU0–3, native CPU4–8, glibc 2.41.
Result: **completed, exit 2 HOLD**, due to control coverage, insufficient
pooled P99 samples and mixed paired directions, not an execution/resource
abort. No new schema/cache-control mismatch, wrong result, timeout or
transport error was observed.

本次是在上述精确源码和原生二进制上独立预定的新诊断；旧的中止记录、独立
拒绝响应头修复和此前四组固定到达率诊断均保留，不合并其数据、不更改其结论。
每组独立合成库 1,203,002 条 RDF，固定每秒 40 个、60 秒、2,400 个请求时隙，
四类查询各 570 个，两类控制各 60 个，2 秒精确响应期限、15 秒观察窗口。六组
交替 AB/BA 配对，重叠组仅一次默认图原生检查点。检查点工作区 64 MiB，维护
原生/外部期限 45/50 秒，初次检查点 120/140 秒；只读本机 HTTP，不补发、不
调整速率、不挑选成功样本。实际 12 组全部完成，退出 2（HOLD），并非执行或
资源保护中止；此次未观察到新的响应格式/缓存头错误、错误查询结果、超时或传输错误。

## Full offered ledger / 完整请求账本

| Category / 类别 | Count / 数量 |
| --- | ---: |
| All offered / started / 全部计划已提供 / 实际开始 | 28,800 / 28,176 |
| Authenticated query offers / 查询请求 | 27,360 |
| Exact by 2 s / 2 秒内精确结果 | 26,496 (96.84%) |
| Late exact / 迟到但精确 | 32 |
| Typed query 503 busy / 查询类型化容量拒绝 | 237 |
| Query generator late misses / 生成器迟到未开始 | 595 |
| Authentication controls / 认证控制 | 720 |
| Expected 401 / generator late misses / 预期401 / 未开始 | 705 / 15 |
| Version-pin controls / 版本控制 | 720 |
| Exact pinned 200 / valid stale 409 / 精确200 / 合法过期409 | 450 / 248 |
| Typed pinned 503 busy / generator late misses / 类型化容量拒绝 / 未开始 | 8 / 14 |
| All typed busy / all generator late misses / 全部容量拒绝 / 全部未开始 | 245 / 624 |
| Wrong result, unexpected schema, resource/transport rejection, timeout / 错误结果、异常格式、资源/传输错误、超时 | 0 |

All 28,800 slots were offered; 624 generator misses did not start (all
late, no capacity-permit/abort misses). All started controls that were
not exact were the eight correctly framed pin busy refusals, across five
arms; as originally declared, they fail strict started-control coverage.
They are not incorrect RDF results, nor are they counted as successful
pinned reads. No threshold was revised. 查询失败和迟到均保留在分母，
生成器迟到与实际连接分开；八个合法类型化版本控制容量拒绝分布于五组，
仍触发原定控制覆盖 HOLD，不属于错误 RDF 结果，也不计作成功读取。

## Matched overlap / 匹配重叠

All six checkpoints published within the declared native/outer caps.
Actual command spans in pair order: 7.038, 6.392, 8.171, 7.136,
9.488, 9.267 s. All 24 event/stratum floors passed (60–90 intended
arrivals and 60–90 actual started intersections per stratum, versus
minimum 40/20). Quiet matches use exactly the same slot indices.
Percentiles are empirical time from **scheduled arrival to exact
validated result**; rank = ceil(p × all eligible offered queries).
A finite rank requires at least that many exact-by-deadline responses;
misses, busy and late responses remain in the denominator.

六次检查点均实际发布，24 个事件/查询类别样本门槛全部通过（计划到达
60–90 个、实际开始且与检查点相交 60–90 个，门槛 40/20）。
静默组匹配相同时隙。百分位从计划到达时刻到精确验证完成，秩为
ceil(p × 全部符合条件的请求数)，未开始、容量拒绝、迟到均保留在分母；
只有期限内精确返回数量达到对应秩才能报告有限值。

### Pooled P95 (ms), quiet → overlap / 汇总 P95（毫秒），静默 → 重叠

| Stratum / 类别 | Offered per condition / 每条件请求 | Required rank / 所需秩 | Exact by D, quiet / overlap / 期限内精确数 | P95 quiet → overlap | Change / 变化 |
| --- | ---: | ---: | ---: | ---: | ---: |
| point positive | 452 | 430 | 449 / 449 | 53.467 → 67.641 | +26.5% |
| point negative | 452 | 430 | 446 / 449 | 61.247 → 63.462 | +3.6% |
| three hop positive | 450 | 428 | 445 / 446 | 60.313 → 68.830 | +14.1% |
| three hop negative | 447 | 425 | 442 / 442 | 57.252 → 65.397 | +14.2% |

Pooled P95 ranks are finite for all four strata: lower pooled median
latencies do not imply that tail latency improved. Every pooled P95 is
higher during overlap, but the paired directions are mixed, so the
predeclared direction gate fails for all four. No causal effect is
established. All pooled P99s are unavailable under the 1,000-offer
floor (447–452 offers per condition), regardless of numerical rank.

四类汇总 P95 均可计算且重叠时均较高；并非稳定的配对因果结果，四类
配对方向均不一致，触发原定方向条件 HOLD。汇总 P99 的 1,000 个样本
门槛均未达到，只有 447–452 个请求，不能报告该指标。

### Every paired P95 (ms), quiet → overlap / 每对 P95（毫秒），静默 → 重叠

| Pair / 配对 | Point + / 点正 | Point − / 点负 | Three-hop + / 三跳正 | Three-hop − / 三跳负 |
| --- | ---: | ---: | ---: | ---: |
| 1 | 42.748 → 42.626 | 48.465 → 39.028 | 46.606 → 37.349 | 48.705 → 41.452 |
| 2 | 68.141 → 41.143 | 67.183 → 36.451 | 67.403 → 42.129 | 60.217 → 39.481 |
| 3 | 59.103 → 51.467 | 63.527 → 48.651 | 53.667 → 62.343 | 54.587 → 44.997 |
| 4 | 43.139 → 44.614 | 48.848 → 38.245 | 57.350 → 42.206 | 49.869 → 54.530 |
| 5 | 51.943 → 76.110 | 64.772 → 85.579 | 78.022 → 101.995 | 73.121 → 115.012 |
| 6 | 53.491 → 112.438 | 62.521 → 110.748 | 49.573 → 105.445 | 58.248 → 117.495 |

## Whole-window offered rank (ms), context only / 全窗口百分位（毫秒），仅供上下文参考

The arm order and non-finite values are retained, not averaged into a
speedup. Each arm has 2,280 query offers and 2,166th / 2,258th ranks for
P95/P99. “—” means not estimable within the two-second exact-result
deadline. 各组 2,280 个查询请求，P95/P99 所需秩 2,166/2,258；
“—”表示两秒期限内不可估计，不用成功样本百分位替代。

| Arm / 组 | Exact by D / 期限内精确数 | P95 | P99 |
| --- | ---: | ---: | ---: |
| 01-quiet | 2278 | 41.662 | 56.424 |
| 02-overlap | 2262 | 39.963 | 87.923 |
| 03-overlap | 2266 | 30.194 | 57.047 |
| 04-quiet | 2216 | 102.752 | — |
| 05-quiet | 2105 | — | — |
| 06-overlap | 2230 | 70.137 | — |
| 07-overlap | 2214 | 116.082 | — |
| 08-quiet | 2234 | 72.701 | — |
| 09-quiet | 2053 | — | — |
| 10-overlap | 2212 | 88.074 | — |
| 11-overlap | 2247 | 54.277 | — |
| 12-quiet | 2179 | 345.487 | — |

## Exact data and resource outcome / 数据精确性与资源结果

All 24 full version-pinned initial/final RDF proofs matched the
independent expected sorted canonical output: 1,203,002 statements,
75,394,153 bytes, SHA-256
`80df80e741651d041ef03885dc2ba677a4af7a202f8fd7739ad05c2d272c6d91`,
two-graph integrity verified; all 186 recorded CLI commands exited
zero, all 198 direct owned children reaped, no leftovers. All catalogs
and input/evidence remained retained; only newly owned export temporaries
were released after exact proof. Overall elapsed 1,393.060 s (not
query service time). Original caps: 900 s/arm, 3,600 s/study, 3 GiB
global logical retained and active data, opening free 5 GiB, separate
workspace and scratch free floors 2 GiB. Completed arms <=200 MiB,
active reservation 512 MiB +128 MiB margin. No resource guard tripped.

Sampled peak global logical bytes 2,186,268,454, peak child-tree RSS
194,760,704 bytes, minimum workspace/scratch free
11,642,331,136 / 5,169,655,808 bytes. 6,711 resource samples, 251 missed
sampling slots, maximum gap 2.045 s. These are sampled observations,
not hard global quota proofs or continuous maxima.

24 次前后固定版本全量 RDF 核验均与独立标准排序输出精确一致：双图
1,203,002 条、75,394,153 字节、上述 SHA-256；186 个 CLI 命令全部
退出 0，198 个自有直接子进程全部回收，无残留。保留所有目录、输入和
证据，仅释放本次新建且已经完成精确验证的导出临时文件。
总用时 1,393.060 秒，不是查询服务时间。原始 900 秒/组、3,600 秒/全程、
全局 3 GiB 逻辑数据、开场可用 5 GiB、空间与独立 scratch 各 2 GiB
保护条件；每组留存不超过 200 MiB，活动预留 512 MiB 加 128 MiB 安全余量。
资源保护未触发。采样全局逻辑磁盘峰值 2,186,268,454 字节、子进程树
RSS 峰值 194,760,704 字节，工作空间/scratch 最低可用
11,642,331,136 / 5,169,655,808 字节；6,711 次资源采样，251 个漏采样时隙，
最大间隔 2.045 秒。采样并非硬总量或连续峰值证明。

**HOLD remains.** This is richer descriptive same-runtime evidence, not
a production workload, stable tail qualification, throughput ceiling,
cross-version improvement, causal maintenance effect, or SLA. The
previous stopped diagnostic and independent fix remain separate; no
cross-run comparison is made. The representative authorized application
workload and agreed latency/resource/recovery targets remain independent
readiness gates.

**结论仍为 HOLD。** 这次得到更完整的同源版本描述性证据，并非生产负载、
稳定长尾验收、最大吞吐、跨版本提速、维护因果影响或 SLA。旧中止记录
和独立修复单独保留，不进行跨实验效果对比。真实授权代表性业务试点及
约定的延迟、资源、恢复目标仍须分别验收。
