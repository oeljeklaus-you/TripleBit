# Spilled checkpoint order qualification / 磁盘检查点顺序优化验收

**Scope:** same-host synthetic initial-checkpoint comparisons, not a production benchmark or release qualification. The implementation only skips a spilled sort when the complete file-backed effective-change stream proves the exact strict numeric permutation. Equality or inversion disables that proof; a reverse stream can serve incoming postings only with an independent proof and the same effective-change count. The vector path and all checked merges, CRC/index validation, cancellation and publication rules are unchanged. This is a reconstructed implementation, not the historical held binary in the [earlier correctness report](p3-checkpoint-spill-order-proof.md).

**范围：** 同机合成数据初次检查点对照，不是生产基准或发行验收。只有完整磁盘有效变更流证明目标数值键严格有序时才跳过外部排序；相等或逆序会使证明失效。入边 posting 复用反向矩阵流还要求独立顺序证明及有效变更数一致。内存 vector、原校验合并、CRC/索引验证、取消及原子发布规则不变。本次为重新构建的实现，不是[此前正确性报告](p3-checkpoint-spill-order-proof.md)暂存的二进制。

## Versions and method / 版本与方法

- A (baseline): `f1e349512b9d5c2d742296c3d5a217455f2c48b3`; CLI SHA-256 `73da88c946a0fa49417775e71fe1fecd842afb2fb2f46cc20d4258f910261e2e`.
- B (candidate): `9f0c917cc46faf2cb1d9a2af5fa608840f76be7f`, tree `ed31f5da4755b5c14d7c0f0f74e3474fc018eb2e`; CLI SHA-256 `aefd4e04eeeb9736da8081bad6c8fcf70e611858d253c8f9dff5072fefbb5a29`.
- Same Make compiler flags, separately linked native diagnostic helpers, Linux guest reporting AMD EPYC 7763, glibc 2.41, client CPU affinity 0–3, native 4–8, `MALLOC_ARENA_MAX=2`, graph workspace 64 MiB, native deadline 120 s. Each shape ran a separate A/B/B/A sequence on one host. The generated grid contains 2,200 subjects × 1,000 objects (2,200,000 triples); the first shape uses one predicate and the mixed-order control uses two parity-selected predicates with descending subject/object input. Each arm processed one actual spilled graph and 2,200,001 effective changes in one successful native checkpoint attempt. No import, later checkpoint or backup/restore time is included in these checkpoint wall measurements.

同机、相同 Make 编译参数和各自链接的诊断程序，Linux 虚拟机报告 AMD EPYC 7763、glibc 2.41；客户端与原生执行使用互不重叠的 CPU 集合 0–3、4–8，allocator 设置一致，64 MiB 图工作空间，120 秒原生截止期限。分别对两种输入执行独立 A/B/B/A 序列：2,200 个主语 × 1,000 个宾语的 220 万条合成矩阵，第一组单谓词，第二组使用两种交替谓词、主语及宾语倒序输入。每次均实际 spill 一张图、处理 2,200,001 条有效变更、一次成功初始检查点。此耗时不含导入、后续检查点或备份恢复。

## Native checkpoint results / 原生检查点结果

Seconds, measured native total and phase observations. Replay and encode are attempt-level wall measurements; collect and sort phases are within encoding, not additional additive timings. / 单位秒。回放与编码为单次尝试阶段耗时，收集和排序处于编码阶段内，不能重复相加。

| Shape / 数据 | Run / 顺序 | Native total / 总耗时 | Replay / 回放 | Encode / 编码 | Collect / 收集 | Sort sum / 排序合计 |
|---|---|---:|---:|---:|---:|---:|
| Single / 单谓词 | A1 | 21.346659198 | 8.828654395 | 12.472549100 | 1.889631626 | 10.062281135 |
| Single / 单谓词 | B1 | 16.385452709 | 10.861919102 | 5.477001125 | 2.051950984 | 3.030508279 |
| Single / 单谓词 | B2 | 11.956208810 | 8.457712230 | 3.440321190 | 1.144516064 | 1.955060727 |
| Single / 单谓词 | A2 | 13.757746210 | 6.432421213 | 7.286217367 | 0.933766575 | 5.993132010 |
| Mixed / 混合谓词 | A1 | 18.261957759 | 8.353655996 | 9.834081587 | 1.491764601 | 7.892776678 |
| Mixed / 混合谓词 | B1 | 20.139203105 | 10.370230901 | 9.688351417 | 1.475515270 | 7.775599400 |
| Mixed / 混合谓词 | B2 | 17.194252866 | 9.033217383 | 8.129067309 | 1.126254699 | 6.633453602 |
| Mixed / 混合谓词 | A2 | 20.483173373 | 10.803658218 | 9.611990270 | 1.630810364 | 7.573760593 |

Four sort phases separately, seconds / 四个排序阶段分别观察（秒）：

| Shape | Run | PSO | POS | SPO | OPS |
|---|---|---:|---:|---:|---:|
| Single | A1 | 2.981808046 | 2.775316584 | 2.155994439 | 2.149162066 |
| Single | B1 | 0.000001272 | 3.030506066 | 0.000000641 | 0.000000300 |
| Single | B2 | 0.000000941 | 1.955058764 | 0.000000741 | 0.000000281 |
| Single | A2 | 1.681347730 | 1.538012699 | 1.279730132 | 1.494041449 |
| Mixed | A1 | 2.163169265 | 1.994438521 | 1.686619554 | 2.048549338 |
| Mixed | B1 | 2.206006438 | 1.801498644 | 1.753780893 | 2.014313425 |
| Mixed | B2 | 1.851684461 | 1.766999143 | 1.235240878 | 1.779529120 |
| Mixed | A2 | 1.571591174 | 2.446964062 | 1.662267843 | 1.892937514 |

**Single-predicate result:** adjacent pair reductions were **23.24%** (A1→B1) and **13.09%** (A2→B2, reversed order). The three small sort-phase values are consistent with the independently verified strict-order skip/reuse path. Same-build variation was substantial: later A was about 35.55% lower and later B about 27.03% lower. B had adverse replay (+23.03%, +31.49%), collect (+8.59%, +22.57%) and POS sort (+9.19%, +27.12%) observations in the two pairs, but shorter total checkpoint wall time. These phase observations do not establish causal replay changes.

**Mixed-order adverse control:** A1→B1 was **10.28% slower**, while A2→B2 was **16.06% faster**. Descriptive change in mean duration was −3.64%, inconclusive with opposite pair directions. Both candidate arms directly observed **4 performed sorts, 0 skips, 0 reverse reuse**; the stock build has no direct proof counters. All four mixed sort phases took substantial time. Sort sums decreased 1.48% and 12.42%; collection and encoding were lower in both pairs, while replay was worse in the first and better in the second. These are observed phases on a noisy host, not evidence of a repeatable mixed-order speedup or penalty. The measured single-predicate improvement is scoped to the proved ordering opportunity.

**单谓词结果：** 两个相邻配对的总耗时分别下降 **23.24%** 和 **13.09%**，三个极短排序阶段与独立正确性检查证实的顺序跳过/复用路径一致。同版本波动仍显著（A 后测约低 35.55%、B 后测低 27.03%）。候选的回放分别慢 23.03%、31.49%，收集慢 8.59%、22.57%，POS 排序慢 9.19%、27.12%，仍在两个配对中取得初始检查点总耗时下降；不据此推断回放阶段因果关系。

**混合谓词不利对照：** 第一个配对 **慢 10.28%**，第二个配对 **快 16.06%**；两组方向相反，两版平均耗时的描述性变化 −3.64%，结论不确定。候选两次均直接观察到 **4 次实际排序、0 次跳过、0 次反向复用**；原版本没有对应证明计数器。四个排序阶段均有明显耗时，排序合计分别下降 1.48%、12.42%；两次收集及编码均较短，但第一次回放更慢、第二次更快。这不构成混合输入可重复加速或回退的证据，单谓词收益仅限所测可证明顺序场景。

## Exactness and capacity / 精确性与容量

Each of the eight arms completed exact version-pinned initial full export (2,200,002 triples), full verification of the two-graph catalog, and an unmeasured recorded append followed by checkpoint, receipt replay, backup and separate-target restore (2,200,003 triples). Expected and actual RDF digests matched in every case. All 136 CLI operations in the mixed-order control passed. No sustained mixed read/write workload ran in either ABBA.

八次均完成固定版本的全量初始导出（2,200,002 条三元组）、两图目录完整验证，以及未计时的带回执追加、检查点、回执重放、备份和独立目标恢复（2,200,003 条三元组）；每次实际与预期 RDF 摘要精确一致。混合顺序对照共 136 次 CLI 操作全部通过。两个 ABBA 均未执行持续混合读写负载。

Resource measurements cover each whole verification arm (sampled aggregate child-tree RSS and private logical disk, not graph-only memory or allocated disk quota). / 资源统计覆盖完整单次验收，为采样子进程树 RSS 和私有逻辑磁盘峰值，非图引擎独占内存或实际磁盘配额。

| Shape / 数据 | Run | Peak RSS / 采样峰值 B | Private disk / 逻辑峰值 B |
|---|---|---:|---:|
| Single | A1 | 432,787,456 | 636,348,150 |
| Single | B1 | 430,886,912 | 643,561,293 |
| Single | B2 | 435,511,296 | 625,710,928 |
| Single | A2 | 434,102,272 | 630,363,805 |
| Mixed | A1 | 462,290,944 | 736,393,251 |
| Mixed | B1 | 479,547,392 | 735,660,058 |
| Mixed | B2 | 488,820,736 | 721,397,793 |
| Mixed | A2 | 490,348,544 | 726,001,691 |

Prelaunch workspace free floor 5 GiB; per-arm workspace and separate tmpfs free floors 2 GiB each, 3 GiB private logical disk cap, 4 GiB setup address-space/RSS budget, 1 GiB CLI address-space cap, 120 s native deadline. Lowest observed workspace free bytes: single 18,301,313,024, mixed 18,054,062,080; lowest scratch free bytes: single 4,912,988,160, mixed 4,914,286,592. No guard was relaxed or reached. / 启动前工作区至少 5 GiB 空闲，运行时工作区与独立 tmpfs 各至少 2 GiB 空闲，私有逻辑磁盘上限 3 GiB，setup 地址空间/RSS 预算 4 GiB，CLI 地址空间上限 1 GiB，原生截止期限 120 秒。观察到的最低可用工作区字节数与 tmpfs 字节数如上；未放松或触及门槛。采样峰值不是硬性资源使用保证。

## Independent regression / 独立回归

- Actual 1 MiB spill fixtures: 40,000 examined/effective single-predicate changes produced 1 performed sort/3 skips/1 reverse reuse; mixed delete/reinsert control produced 40,002 examined/40,001 effective, 4/0/0. Full RDF, endpoint postings, old snapshots, cancellation during matrix output preserving prior catalog bytes, exact receipts, separate-target backup/restore, valid-CRC physical reordering and fail-closed CRC/duplicate-effective controls passed. Nine native Make-equivalent gate invocations passed; the first focused run had an incorrect graph-count test expectation, corrected to full structural verification plus exact pinned triple count without changing runtime.
- Seventeen independent CLI function groups passed, including managed checkpoint/recovery, exact exports, backup takeover, receipts, identity and bilingual command surface; full Python HTTP and Node SDK suites including RDF adapters passed with pinned rdflib 7.1.4/pyparsing 3.3.4 installed in a real isolated virtual environment (Python 3.12.16, Node 24.24.0). Initial optional-parser runs had dependencies only on `PYTHONPATH`, invisible to isolated workers; the unchanged suites passed after correcting environment setup.
- The bounded-result gate initially failed its `wait4` RSS threshold on both cold-parent arms despite exact 48,000-row output. An independent matched probe reproduced inherited parent high-water accounting under deliberately increased parent memory, while executable-confirmed sampled post-exec peak remained below 6 MiB and output matched. With ordinary cached bytecode from exact unchanged test source and a fresh low-memory parent, the unmodified paired test passed the original 32 MiB guard for both arms (reported 23.11 MiB each), plus HTTP 413 refusal and exact ASK. This is an accounting diagnosis, not a memory improvement claim. Initial adverse results remain retained. No local CMake build performed.

- 1 MiB 实际 spill 用例：单谓词检查及有效变更均 40,000 条，排序 1/跳过 3/反向复用 1；混合谓词删除重插入对照检查 40,002、有效 40,001，排序 4/跳过 0/复用 0。全量 RDF、方向 posting、旧快照、矩阵输出中取消后目录不变、回执及独立目标备份恢复通过。合法 CRC 的物理重排及两类损坏拒绝通过。9 项原生 Make 等价调用通过，首次新增定向用例误把图数当三元组数，修正为完整结构验证及精确固定版本三元组数后通过，未修改运行时逻辑。
- 17 项独立 CLI 功能组通过，含检查点恢复、精确导出、备份接管、回执、标识及中英文命令清单；固定 rdflib 7.1.4/pyparsing 3.3.4 安装至实际隔离虚拟环境（Python 3.12.16、Node 24.24.0），完整 Python HTTP 和 Node SDK 含 RDF 适配通过。首次可选解析环境仅设置 PYTHONPATH，隔离工作进程不可见；修正环境配置后原测试完整通过。
- 大结果用例首次两个冷启动版本输出 48,000 行均精确，但 `wait4` RSS 门槛失败。独立同父进程对照增加父进程内存后准确复现继承计量，核实实际可执行文件启动后采样峰值均低于 6 MiB、结果精确一致；正常缓存完全未修改的测试字节码，使新父进程占用较低后，原始成对测试均通过原有 32 MiB 门槛（报告各 23.11 MiB），HTTP 413 拒绝及精确 ASK 亦通过。不宣称内存性能提升，保留首次不利结果。未在本机执行 CMake 编译。

**Limitations / 局限:** This measured evidence concerns only these two 2.2M synthetic initial checkpoint shapes and the listed correctness/functional gates. It does not establish query-latency percentiles, online mixed workload performance, throughput, production SLA, general acceleration, target-platform installation or a new release. The [historical fixed 10M checkpoint](p3-checkpoint-10m-initial-retest.md) returned a typed prepublication timeout at 120.215 s with unchanged catalog; At the time of these 2.2M comparisons, 10M checkpoint/export and sustained workload remained unqualified. A later [independent current-main 10M initial checkpoint and exact export/verify](p3-checkpoint-10m-initial-qualified.md) passed under the original bounds; it does not establish the sustained 10M gate. / 仅支持两种 220 万合成初次检查点及列出的正确性/功能验收，不代表查询延迟分位数、在线混合负载性能、吞吐量、生产 SLA、普遍提速、目标平台安装或新发行。此前[固定 1,000 万检查点](p3-checkpoint-10m-initial-retest.md)在 120.215 秒发布前超时拒绝且目录不变；本 220 万对照当时千万级检查点、导出及持续负载仍未通过。后续[独立当前 main 千万级初始检查点及精确导出/验证](p3-checkpoint-10m-initial-qualified.md)在原保护条件下通过；尚未完成千万级持续负载验收。
