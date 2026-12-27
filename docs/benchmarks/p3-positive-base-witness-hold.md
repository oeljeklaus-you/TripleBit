# Positive base-index witness cache: correctness qualified, performance gate held / 基础词典正向见证缓存：正确性通过，性能门禁未通过

**Decision / 结论:** Do not merge this experimental runtime change. Its mechanism reduces full binary traversals in one repetitive synthetic WAL, but the predeclared matched cold-latency gate failed. No default, release, throughput, P95/P99, production or competitor improvement is claimed.

不合并该实验性运行时代码。重复访问较多的合成 WAL 中，完整二分查找次数明显下降，但预设冷查询延迟门禁未通过。不声称默认配置、发布版本、吞吐量、P95/P99、生产环境或竞品性能改善。

## Exact scope / 精确范围

The stock source is `1be9b11d07dd320be95ffee2ddb327db96522273` (native source tree `29d0bb136c119d2f85b4c36be004234393e3c8b6`). The isolated experimental source is `cc76e130b316944377adb97b84986288e98cebbc`, tree `7937a9e9b752e34517e9f2b4e1617e4cc76e8f51`; it is **not merged**. Native execution was on one Linux x86-64 development host, not a newer public source revision or a released package. All inputs were synthetic.

基线和实验源码精确版本如上。实验仅在同一 Linux x86-64 开发环境运行，数据均为合成数据；不代表较新的主线源码或正式发行包。

| Build / 构建 | SHA-256 |
|---|---|
| Stock / 原版 | `dbdf1bed3f8c2ab46fb4be3c3d87584a9673d707dedbd3fb35552c712cd52907` |
| Uninstrumented candidate / 无诊断候选版 | `e15a27468e03b4b1ef1505d6def17f1c58fa7de76681dfcdd5164230f4404f8a` |
| Count-only diagnostic / 仅计数诊断版 | `aefc4a56d1b432c190c5284537c2fa859a5928690225aa62771d5515186a825d` |
| Forced equal-hash control / 强制同哈希控制版 | `b35fcf1a6311e928ec2da24dcebba2ba6004744ad8437818db396abdba99722c` |

The experiment replaced the replay-local midpoint cache only for eligible full managed cached reads replaying a canonical insert batch of at least 8 MiB. The 256-entry witness table stored prior positive lookup metadata, not a hash-only ID mapping. Each proposed hit re-read the lexical index record, checked its descriptor and complete term payload/CRC, and compared the exact spelling. Nonmatching candidates fell back to checked binary search; no negative cache, cross-replay state or new persistent format. A long base term (>96 bytes) falls back to the ordinary midpoint path for the rest of that batch. Actual compiler assertions included the optional/variant and diagnostic count storage within the existing 8 KiB scratch allowance. The macro-off build reproduced all three affected objects, dependency files and final stock binary byte-for-byte.

该实验仅在符合条件的完整托管缓存读取、且回放不少于 8 MiB 的规范化插入批次时替换原有中点缓存。256 项见证缓存只记录已验证的正向查找元数据；每次候选命中仍重新检查索引记录、词条描述及完整内容和 CRC，精确比较词条，不依赖哈希相等即返回。未匹配时回退到原有二分查找；不缓存不存在的词条、不跨回放保存状态、不改变持久化格式。超过 96 字节的基础词典词条在该批次剩余部分回退到原中点缓存。实际编译断言通过，诊断计数等也未突破既有 8 KiB 空间；关闭宏后，三个受影响对象、依赖文件及最终基线二进制逐字节一致。

## Correctness and work counts / 正确性与工作量

| Synthetic condition / 合成条件 | Verified result / 实际验证 |
|---|---|
| Repetitive eligible WAL / 可启用、重复访问 WAL | One 13,200,000 B canonical batch, 200,000 WAL rows; 1,203,002 full RDF rows, 75,394,153 B, canonical SHA-256 `80df80e741651d041ef03885dc2ba677a4af7a202f8fd7739ad05c2d272c6d91`. Five independent profiles × five exact typed responses (25 total); exactly one diagnostic summary on the enabled first cold read, silent otherwise. |
| Large forced equal-hash adverse control / 大规模强制同哈希不利结果 | Same 13.2 MB fixture: first response deadline expired at the unchanged 15 s limit. Pre-proof exact, but no response or summary was observed and no post-proof was completed. Held with no retry or larger cap. Not a correctness pass, not proof of an incorrect RDF answer. |
| Distinct near-threshold forced equal-hash control / 独立近阈值同哈希控制 | 30,000 unique WAL rows, 8,700,000 B, 95-byte terms, 64 rotating existing objects, 65 seed rows. Independent base/active full verification; 30,065 full rows, 8,710,466 B, canonical SHA-256 `8a701daa3df1b17e52f2464eb1ca7d5f6ae9aa8fd88055028294887df00d2b9e`. Stock/forced profiles: ten exact typed responses. |
| Independent held-out working set / 独立保留控制 | 70,004 WAL rows, 8,610,479 B, 36,001 distinct short base terms before a >96-byte existing term, 35,000 new terms before it, and subsequent short/literal controls. Three profiles × seven exact typed responses (21 total); 106,008 full rows, 12,066,883 B, canonical SHA-256 `81066ad3182c841331317e72eeb6457fb8ab7f181bee91aff5b85c5269dcf1c0`. Exact retained inventory, pinned verification and empty receipt set. |

The full proof and typed results were exact in each completed condition, with pre/post inventory unchanged. The small forced-hash condition is a different fixture, not a retry or a reversal of the larger timeout. The held-out test proves the physical input ordering and exact long/short results; the aggregate counters do not separately observe the long-term transition. It includes simple string/integer literal controls, not a general claim covering blank-node remapping or escaped lexical variants.

通过条件均完成精确的全量 RDF 校验及类型化查询结果核对，查询前后目录文件一致。小规模强制碰撞是另一个独立用例，不是对大规模超时的重试或翻案。保留控制独立验证了实际 WAL 顺序以及长短词条的结果；聚合计数并未直接记录长词条回退事件。该控制包含简单字符串和整数类型，不代表空白节点映射或转义词法的全面覆盖。

| Diagnostic work count / 诊断工作量 | Base lookups / 基础查找 | Checked hash candidates / 哈希候选 | Exact revalidated hits / 精确命中 | Full binary fallback / 完整二分回退 |
|---|---:|---:|---:|---:|
| Repetitive eligible / 重复访问 | 201,581 | 139,920 | 139,920 | 61,661 (30.59%) |
| Small forced equal hash / 小规模同哈希 | 60,037 | 240,131 | 0 | 60,037 |
| High-cardinality held-out / 高基数控制 | 71,478 | 438 | 438 | 71,040 (99.39%) |

The repetitive fixture avoids 69.41% of full binary traversals, **not** 69.41% of native latency; hits still perform actual CRC and full term comparisons. The small forced-hash case checks and rejects 240,131 matching-hash candidates with zero wrong hits and exact results. The independent high-cardinality witness hit rate is only 0.61%; eligible misses lose the stock midpoint reuse and may be more expensive. The large forced-hash timeout remains adverse.

重复访问条件减少了 **69.41% 的完整二分查找次数，而不是 69.41% 的延迟**。命中仍需进行实际 CRC 和完整词条比较。小规模同哈希控制实际检查并拒绝 240,131 次匹配哈希的候选，零错误命中且查询结果精确。高基数保留控制命中率仅 0.61%；候选在适用条件下未命中时失去原有中点复用，可能增加成本。大规模同哈希超时的不利证据仍保留。

## Exclusive uninstrumented ABBA / 独占无诊断 ABBA

On the same immutable repetitive fixture above, stock A1 → candidate B1 → candidate B2 → stock A2, one fresh persistent native worker on CPU4 per arm, one query thread, 16 MiB graph and query workspaces, 512 MiB worker address-space limit and 15 s frame/native deadline. Each worker executes the same first query and four fixed subsequent typed query controls. Exact 20 responses, no errors, all inventory/HEAD unchanged before and after each arm, full pinned RDF pre/post exact. All guard stages succeeded with a 300 s overall bound, 4 GiB parent address-space limit, 2 GiB sampled RSS and 1.5 GiB private logical space caps, and at least 5 GiB workspace and 2 GiB temporary-space free floors.

同一不可变重复访问数据集，原版 A1 → 候选 B1 → 候选 B2 → 原版 A2；每轮在 CPU4 启动一个独立原生进程，单查询线程、16 MiB 图和查询工作空间、512 MiB 进程地址空间上限、原生和帧超时均 15 秒。每轮执行完全相同的首次查询及四个后续控制查询。20 次结果全部精确且目录与 HEAD 不变；前后均独立全量验证，资源与时间门禁均通过。

| Arm / 轮次 | Cold wall / 首次墙钟时间, s | Process CPU ticks / 进程 CPU 计数 (100 Hz) | Four subsequent query wall times / 后续四次墙钟时间, ms |
|---|---:|---:|---|
| A1 stock / 原版 | 2.852079 | 273 | 24.484, 31.215, 34.191, 31.516 |
| B1 candidate / 候选 | 2.782454 | 257 | 51.854, 45.017, 26.144, 42.202 |
| B2 candidate / 候选 | 2.821144 | 271 | 35.944, 27.680, 27.473, 34.003 |
| A2 stock / 原版 | 3.296721 | 306 | 131.134, 86.984, 160.652, 188.345 |

| Matched pair / 配对 | Candidate cold wall change / 候选首次墙钟变化 |
|---|---:|
| A1 → B1 | −2.44% |
| A2 → B2 | −14.43% |

**Predeclared eligible gate: both matched cold wall times must fall by at least 10%. Actual gate: failed.** Both observed directions improved, but the first did not reach the threshold. The first pair's subsequent controls include regressions, while reverse-order stock controls are substantially slower. Four first requests and four subsequent controls per arm cannot establish a percentile or isolate host drift. The elapsed measurement includes native protocol framing/validation and may include remaining process initialization. Only the worker replay cache begins cold, not the filesystem page cache. Process CPU ticks are coarse descriptive observations. The count-only and forced-hash builds were not used for timing.

**预设门禁：两组配对的首次墙钟时间均至少降低 10%；实际未通过。** 两组均出现下降，但第一组未达门槛。第一组后续控制有延迟上升，反向配对中的原版后续控制则明显变慢，存在显著环境波动。每轮只有一次首次请求和四次后续控制，不能据此建立百分位或分离主机波动。计时包含原生协议处理和结果校验，可能包含剩余进程启动开销；仅工作进程的回放缓存为冷态，非系统文件缓存冷态。CPU 计数仅用于粗粒度描述，诊断及强制同哈希版本未参与计时。

Further held-out timing would characterize cost, but it cannot reverse this already failed acceptance threshold; it is not justified as an acceptance retry. Retain the correctness and mechanism evidence, including the adverse large forced-hash deadline and low held-out hit rate. Do not retune or merge this candidate on these results. Any future genuinely different change requires a new predeclared, matched workload, full regression and exact current-source qualification.

进一步的保留控制计时可以帮助分析成本，但不能推翻已失败的预设验收门禁，不应将其作为验收重试。保留正确性、工作量以及不利证据，不依据这些结果继续调参或合并本候选。未来若提出不同优化，需重新预先定义配对负载，并完成完整回归及最新源码的独立验收。
