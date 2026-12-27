# TripleBit 路线图

[English](roadmap.md)

用现代 C++ 做服务于本地知识图谱与 Agent 证据检索的单机持久化 RDF 数据库。
**热点图读优先用内存，持久性由磁盘保证。** 内存模式是有预算、可重建的读索引，
不是让整个库只存内存。RDF 三元组、命名图和 SPARQL 继续是互操作契约。
项目[沿用 2013 年论文的核心思想](architecture.md#relationship-to-the-paper)，
不承诺兼容原型文件格式，也不把论文性能当成本项目实测。

**单机、单线程正确性是发布基线。** 当前部分扫描、JOIN 和聚合已能使用多核，
但为可选路径，必须与串行结果对照。多核覆盖看实测收益再扩展，不把分布式执行、
Cypher/Bolt 或第二套属性图模型作为当前发布要求。

## 内存优先交付路线

接下来按 **M0 → M1 → M2 → M3 → M4** 交付。在 v0.3.0 上继续迭代，下面已验收的 L/S/A 阶段不重开。

| 里程碑 | 状态 | 范围与验收 |
| --- | --- | --- |
| M0 · 固定原型并建立基线 | 已实测，未发布 | 在无增量覆盖的已提交快照上，支持默认图中的一个指定谓词。1,000 万条专利引用边上，2–4 跳引擎 p95 为 0.288 → 0.105 ms，144 条查询的路径顺序、状态及检查边数一致。见[实测](benchmarks/memory-traversal.md)。 |
| M1 · 常驻只读查询进程 | v0.4.0 源码预览 | 让本机 HTTP 和工作台的多次请求复用一份受预算约束的索引，每次查询锁定目录版本。对照新旧端到端 p50/p95/p99，单独报告启动时间，保留取消、有界准入和磁盘回退。[本机实测和浏览器验收](benchmarks/m1-resident-http.md)覆盖同版默认图的单谓词路径，不视为生产发布。 |
| M2 · 版本安全的更新与重建 | v0.4.0 源码预览，按需启用 | 普通 WAL 提交后无需重启或检查点即可重建。重建期间查磁盘；已受理的读保留原版本，结束后回收旧进程，最多同时保留两个辅助进程。[版本切换、故障恢复和 RSS 验证](../experiments/memory/README.md#resident-http-traversal-and-version-changes)。 |
| M3 · 扩展 RDF 范围与负载 | v0.5.0 源码预览，按需启用 | 一个配置图内，最多 8 个指定谓词组成精确集合；保留 RDF 原词项、同长路径顺序、遍历方向和限制，其他请求走磁盘。[二叉树和高出度图实测](benchmarks/m3-resident-shapes.md)覆盖混合谓词路径、不可达和超边数上限，分别报告首查、热查 p50/p95/p99 与常驻进程 RSS。内存辅助进程须单独构建。 |
| M4 · 发布与试用 | v0.7.0 提供独立 Linux x86-64 预览包；外部试用和生产验收仍待完成 | 作为可选模式发布，提供内存预算、回退和索引状态监控。[源码安装与停用重启](operations.md#optional-resident-helper-from-source)有 Linux/macOS CI 检查；[故障手册](operations.md#diagnose-resident-fallback-without-touching-the-catalog)区分构建失败、预算超限与旧读排空；[v0.4.0 升级演练](operations.md#rehearse-v040-with-the-optional-resident-helper)限定为独立目录恢复和切换前回退，不覆盖切换后的写入。[本机合成样本](resident-local-pilot.md)覆盖浏览器探索和带原文出处的 Agent 查询，不是对外试用或生产验收。 |

[v0.7.0 独立 Linux 预览包](operations.md#install-the-separate-linux-resident-preview)单独构建和验收，默认不启用内存加速。

邻接索引可丢弃、可重建，只需覆盖选定图的读负载，不参与恢复。SPARQL 一致性、
写入吞吐和检查点长尾仍是独立工程任务。

## 产品阶段

阶段用于归类工作，不代表功能已经完成。见[功能状态与验收证据](capability-evidence.md)
和[竞品对标](competitors.md)。重大架构调整先写设计，说明备选方案、兼容性、恢复、
升级路径和验收计划，然后再动代码。

| 阶段 | 交付与优化 | 验收证据 |
| --- | --- | --- |
| P0 · 数据库基础设施与正确性 | 压缩三元组、字典、有序索引、有界导入和工作区、WAL、检查点、事务隔离、持久性、崩溃恢复与校验；改善增量维护并测真实内存。 | 单线程正确性、ASan/UBSan；覆盖发布前后崩溃、磁盘满或维护中断、回滚、重复恢复、检查点和重开，核对完整数据、图名和索引完整性。 |
| P1 · 完整 RDF 数据库能力 | RDF 1.1 术语和命名图语义；N-Triples/Turtle/N-Quads/TriG 导入导出，有条件支持 RDF/XML、JSON-LD；SPARQL 1.1 Query/Update/Protocol 与 Graph Store。补适用的结果格式并记录边界。LOAD 继续显式映射本地文件，暂不承诺不受限的网络 LOAD 或 SERVICE。 | 用固定版本 W3C 测试及 Jena/Oxigraph 对比结果多重集、数据集、媒体类型、错误、类型与语言标签、共享空白节点和图生命周期；记录排除项，大结果导出实测工作区。 |
| P2 · 查询优化与性能竞争力 | 基数与 JOIN 顺序、统计、访问路径、连接算法、流式/列批执行、外溢和内存记账。测压缩布局与解码成本；内存遍历按 M0–M4 单独验收。 | 先验证串行结果，再跑可复现的 LUBM、BSBM。公布不同规模和缓存状态的 p50/p95/p99、吞吐、峰值 RSS、每三元组字节数与导入耗时；补倾斜 JOIN 和可变谓词负载。多核收益另测。 |
| P3 · 生产级数据库产品 | 嵌入式 C++、CLI、可选服务模式、SPARQL HTTP/API、Python SDK、Java 标准接入及 SDK 路径。补健康状态、日志、监控、校验备份恢复、升级和运维流程。 托管库可显式选择先验证再获取独占锁，版本变更或锁忙时不删除文件。提供固定镜像摘要的[单机容器源码预览](container.md)，正式分发另行验收。本机可选在私有日志中记录授权决定，可区分同角色的命名凭据，不记录事务结果。共享生产接口前须补认证、权限、审计和安全默认值。 | Linux/macOS 干净安装，只用文档完成导入、查询、诊断、提交/回滚、导出、备份和恢复；验证发布物、标准客户端和代表性部署。未测越权拒绝和审计，不称生产多用户服务。 |
| P4 · 高级知识图谱能力 | 限定范围 SHACL 原子校验、有界遍历、工作台；持久化全文/向量/混合索引、只读证据检索。RDFS、OWL 配置子集、RDF-star、增量物化和增量查询根据语义成熟度及需求评估。 | 固定约束/推理范围和一致性测试，验证原子拒绝以及路径、证据准确性。在 10 万份真实文本、768 维嵌入及相关性标注上和精确基线对比，报告过滤 Recall@10、p95、索引大小、更新可见延迟；验证先过滤再取 Top-K、来源和提交代次一致、崩溃重开。 |
| P5 · 商业化与企业生态 | 目标为 **开源核心 + 企业版 + 商业支持**。先验证自托管试点与付费支持，再按真实需求及测量结果考虑高级权限、多租户、迁移、企业监控与控制台、SLA、高可用、更广的多核执行，最后评估分布式和 Kubernetes。 | 先做许可与来源审计，有真实付费承诺、可复用部署及升级路径、可量化的支持成本，再扩大投入。高可用和集群承诺须有可复现故障、恢复及容量测试。当前不承诺企业版或云服务。 |

P0 已增加[托管库多轮恢复演练](../tests/managed_recovery_rounds.cpp)：同一数据集连续三轮中断写入与检查点，逐项核对 RDF 内容、图名和索引。它验证进程崩溃恢复，不代表断电或存储设备损坏的保证。

[托管多图维护资源实验](benchmarks/p0-managed-maintenance-resources.md)使用同一每图工作区，比较 WAL 压实和完整检查点的进程 RSS、额外文件占用，并逐项核对重开的 RDF。该结论限定于两种合成数据规模；更大的净变更和并发存储压力仍需另测。

P1 的[托管 RDF 导出](sparql-conformance.md#bounded-managed-rdf-export)可选按图限制工作区，以同一代数据流式输出 Turtle、N-Quads 或 TriG；本地还可[指定一个已有命名图](query-language.md#query-a-managed-dataset)，导出 Turtle 或通过可选扩展导出 RDF/XML、JSON-LD。原默认读法和 HTTP 限制未改。

托管库的 [SPARQL HTTP 查询](http.md#protocol-v1)可通过协议参数指定已有的默认图来源和命名图范围，不会对图 IRI 发起网络请求。已授权的托管更新可用 USING 协议参数限定 WHERE 的本地来源，不改变写入目标；单快照仍不支持。
十一项 [W3C 固定用例](sparql-conformance.md#sparql-http-protocol-l2)覆盖两种读取模式。表单查询兼容把选图参数全放在 URL 中，拒绝混用两处来源。另两项用例验证服务可显式配置基准 IRI 供查询和已启用的更新解析相对名称，不读取请求头或远端内容。另验证默认图合并时，不会把不同文档中同名的空白节点误认成同一个节点。
[Python SDK](http.md#protocol-v1)和 [Java SDK](../sdk/java/README.md#query-with-an-explicit-graph-scope)可直接指定只读图范围，无需手动拼接 URL。显式创建 Java `ReadDataset` 时至少要选一张图，否则不会发起查询。
[托管库图目录](http.md#managed-graph-catalog)通过 HTTP、CLI、Python SDK 和 Java SDK 返回已登记的图名，也列出已登记的空图。翻页绑定同一目录版本，变更后提示从第一页重查。[本机工作台](http.md#local-graph-workbench)可直接从目录选择命名图，也可继续手输 IRI。显式按协议选图时，eager 和 disk 都只打开选中的图；不传选图参数时保持原读法。

P3 补了[单图完整性检查](operations.md#managed-datasets)：核验所选图的快照、索引和 WAL，不打开其他图的数据；可指定目录版本。恢复验收仍须查整库。也可[只刷新单图的优化器统计](operations.md#managed-datasets)，不更新目录或 RDF 数据。

P2 的[可选默认图磁盘直读](http.md#scope-eligible-disk-reads-to-the-default-graph)让托管 HTTP 的简单 SELECT／ASK 不打开无关命名图。每次读取重新获取提交版本，复杂查询维持原路径；默认关闭，不改变写入或授权。

P2 的[托管查询诊断](query-language.md#query-a-managed-dataset)现在对照内存模式下单三元组索引扫描的候选行上界和实际输出。仅统计真正执行的扫描，不估算 JOIN，不改计划、HTTP 或存储默认行为。

P2 的[单图探索](graph-exploration.md#continue-exploration-on-one-committed-dataset)仅打开所选图的索引和 WAL，仍校验整个提交版本。[回环对照样本](benchmarks/p2-single-graph-exploration.md)逐条比较了结果并测量了耗时。

P2 [多谓词串行读基准](benchmarks.md#serial-multi-predicate-reads-at-two-scales)
用可扩展的偏斜数据复现 LUBM 式查询，核对完整结果及重复行，再对照常驻内存和磁盘读。
它不替代完整基准或跨数据库计时。[官方 UBA 数据](benchmarks.md#official-uba-data-asserted-lubm-queries)
补了两档生成规模、四条显式 RDF 查询，并用官方答案及 Jena TDB2 对照；
[BSBM Explore 小范围对照](benchmarks.md#bsbm-explore-read-only-slice-on-loopback)
用同一份生成数据和本机 HTTP 比较 TripleBit 与 Oxigraph。
完整推理和 BSBM 标准混合负载仍未验收。

P2 新增[并发读写基线](benchmarks/p2-managed-contention.md)，对比单写者、多个写者同图和分图时的提交吞吐、冲突重试和点查长尾。这里只测嵌入式事务，未改持久发布；HTTP 排队、检查点压力和持续大负载另行验收。可选的[提交分阶段测量](benchmarks/p2-managed-write-phases.md)按 WAL 段数区间对照成功和冲突尝试的重放、同步、锁获取和发布开销。[同图准入对照](benchmarks/p2-managed-admission.md)直接测试实际的 [C++ 源码实验入口](../experiments/write_admission/README.md)，固定起始 WAL 段数和读到达率，把排队算入逻辑写延迟。队列支持同进程单图限额和等待取消，不默认安装，不改引擎和 HTTP 的默认行为。

[固定 HTTP 负载下的检查点探针](benchmarks/p2-managed-http-mix.md#one-timed-checkpoint-amidst-fixed-http-traffic)可在两种写入路径的测量窗内运行一次原生检查点，记录已成功读写与其重叠的次数，并重开逐条核对 RDF；不用于设定生产检查点频率或多写者容量。

P1 [按版本导出单图](query-language.md#query-a-managed-dataset)支持原生 Turtle 和可选 RDF/XML、JSON-LD 选择默认图或一个命名图；目录版本过期时先拒绝，不输出 RDF。整个数据集的导出和 HTTP 不变。

P3 [单图计数检查](operations.md#managed-datasets)可以只读取选中图的已提交三元组数和 WAL 段数，并拒绝过期目录版本。

P3 [单图元数据检查](operations.md#managed-datasets)可以固定目录版本，只检查指定图的快照元数据和 WAL 头；不代替完整性检查。

P3 [备份前核对目录版本](operations.md#back-up-an-inspected-catalog-version)可将全库完整性校验回执交给备份命令，拒绝版本已变化的源目录；不改变备份或恢复格式。

P4 [多跳邻域探索](graph-exploration.md#multi-hop-neighborhood-discovery)支持 CLI、C++、本地 HTTP、浏览器工作台及 Python／Java SDK 在同一提交版本逐层展开，保留到达每个结果的原始边，所有层共用扫描上限。

P4 [SHACL 关系目标](shacl.md#relationship-targets)支持选定数据图中关系的起点或终点作为校验对象，可用于只读检查和显式事务校验；[节点种类约束](shacl.md#node-kinds)、[允许值列表](shacl.md#allowed-values)、[必含值](shacl.md#required-values)和[字符长度约束](shacl.md#string-lengths)也可用于上述两种校验。[语言标签约束](shacl.md#language-tags)可限定允许的语言范围，并检测同一属性下重复使用的完整语言标签。[受限的正则校验](shacl.md#string-patterns)可检查编码、标签和 IRI 格式，遇到无效规则或超限不放行。[封闭节点形状](shacl.md#closed-node-shapes)能报告未声明的出向属性，可用于只读或显式提交校验，不默认限制写入。[数值与日期时间范围](shacl.md#numeric-and-calendar-ranges)支持金额、数量及限定的 `xsd:dateTime` 含边界与不含边界校验（`xsd:date` 为限定扩展），整数、十进制和小数秒精确比较，不强行转换混合有时区与无时区日期时间。[属性对校验](shacl.md#property-pairs)可比较同一节点的属性集合，报告不一致或相互重叠的 RDF 值。[属性顺序校验](shacl.md#property-ordering)逐对校验日期、数量等值，并在失败时保留两边的 RDF 值。[有界属性路径](shacl.md#bounded-flat-sequences)仅沿所选数据图中的两至四个出向谓词校验，重复到达同一 RDF 值只计一次。[按版本输出只读报告](shacl.md#verify-a-specific-catalog-version)只打开所选数据图和规则图，并将两者固定到同一提交；不扩展为通用 SHACL 或推理。

[显式字面量目标](shacl.md#explicit-node-targets)可直接检查指定文本或数值的 RDF 字面量，即使所选数据图中没有该值；不会把不同词法形式的数字合并。

### 正式发行 v0.14.0 与当前源码进展

[v0.14.0](https://github.com/oeljeklaus-you/TripleBit/releases/tag/v0.14.0) 已正式发布（标签 `4b7f88d`），Linux x86-64 与独立 macOS arm64 资产已核验。
较早源码 `d88db11` 已在文档限定范围内实现 Python/Node/Java 显式暂存计划、经验证的本机 HTTPS 路径、
三个 SDK 的认证本机 HTTP/显式验证 HTTPS 个性化 PageRank、SIGTERM 有序关闭和有界审计分段。
该版本的[关联 BIND EXISTS/NOT EXISTS](query-language.md#minus-and-assignments)支持组内赋值。
[后续 SELECT 投影验收](benchmarks/p1-select-exists-qualification.md)新增非分组、非聚合 SELECT 投影支持：
内存、磁盘读取器各 27 个用例完全符合预期，Jena 26 个一致，另 1 个尾部 VALUES 差异单独记录。
[直接 ORDER BY 验证](benchmarks/p1-order-exists-qualification.md)扩展到非分组、非聚合 SELECT 的关联排序表达式：两种原生读取模式均准确匹配 18 个有序结果，Jena 匹配 16 个，另有 2 个命名图活跃子查询 ORDER/LIMIT 差异已记录。[发布后 main HAVING 验证](benchmarks/p1-having-exists-qualification.md)扩展至分组/聚合 SELECT 的关联 EXISTS/NOT EXISTS 条件。[发布后受限分组投影验证](benchmarks/p1-grouped-select-exists-qualification.md)采用简单三元组/GRAPH 见证，只能引用常量、分组键和先前 SELECT 别名。[发布后受限分组排序验证](benchmarks/p1-grouped-order-exists-qualification.md)扩展同一见证范围至直接 ORDER BY 表达式，并可引用全部可见 SELECT 别名。[发布后条件聚合验证](benchmarks/p1-conditional-aggregate-exists-qualification.md)实现原受限非 DISTINCT COUNT/SUM 的 IF(EXISTS/NOT EXISTS, term, term)，在完整原始输入上计算；[DISTINCT 后续验收](benchmarks/p1-conditional-distinct-aggregate-qualification.md)扩展同一限制范围至可选 DISTINCT，按精确 RDF 词法键去重。[带别名 GROUP BY 见证](benchmarks/p1-group-key-exists-qualification.md)支持一个直接 EXISTS/NOT EXISTS 键（非空普通三元组、固定 IRI GRAPH，可选普通变量键）。[独立多轴后续验收](benchmarks/p1-multiple-group-key-qualification.md)扩展到 1–4 个独立新别名，每个见证基于原始 WHERE 行计算；14 个原生/Jena 类型化用例、28 个 HTTP 请求及实际 256 KiB 分组、去重、重放溢写均通过。仍不支持通用分组投影及排序见证、其他聚合参数见证和通用含图模式的 GROUP BY 表达式。
这些是各项源码功能的限定验证，不代表完整标准覆盖。上述分组功能、Node.js HTTPS 新建图及可选记录写入执行超时均晚于 v0.14.0 标签。参见[单机部署验收清单](operations.md#qualify-a-single-node-deployment)。
[合成混合负载](benchmarks/p3-business-mixed-constant-range.md)读写结果均经精确核对，但未发现可复现的并发提速。
[固定千万级初始检查点及精确 RDF 条件](benchmarks/p3-checkpoint-10m-initial-qualified.md)已在发布后 main `5639a88` 到达一次有界通过：原 64 MiB／120 秒保护条件下原生检查点耗时 74.158865 秒，10,000,002 条 RDF 精确一致且两张图完整验证。此前超时和狭窄的采样磁盘余量仍需保留；该初始测试不代表千万级持续负载或备份恢复容量。[独立千万级分阶段恢复验收](benchmarks/p3-checkpoint-10m-staged-recovery-qualified.md)在先前源码 `b0a9374` 上验证紧凑默认图和小命名图记录追加后恢复固定备份切点、完整 RDF 与精确回执；不代表该规模崩溃/未知响应恢复或完整 RTO。 [220 万级持续混合正确性验收](benchmarks/p3-sustained-grid-2m2-qualified.md)在先前源码 `b0a9374` 上通过，120 个回执精确一致、4 次检查点与读取重叠、前后全量 RDF 核验一致；该次持续测试不代表开环长尾或该规模备份恢复。[独立 20 万及 220 万显式回收验收](benchmarks/p3-managed-retention-qualification.md)在 `3124323` 上验证停止写入后的版本约束回收及原始备份恢复；不代表自动删除、并发恢复或性能保证。
[独立千万级有限网格持续正确性验收](benchmarks/p3-sustained-grid-10m-finite-qualified.md)在先前源码 `b0a9374` 上通过120个精确回执、4次双图检查点与读取重叠、前后千万级完整核验；保留全部组件、不回收。原始排序历史 HOLD 保留。[独立修复后固定到达率重复诊断](benchmarks/p3-replicated-overlap-postfix-hold.md)在 `bafd411` 上完成12组和全部24个重叠样本门槛，汇总P95仅为描述性结果；严格版本控制覆盖、配对方向不一及汇总P99样本不足，长尾仍 HOLD。尚须分别验收固定到达速率下检查点重叠 HTTP 长尾、最新源码与其他目标机器安装和升级回滚、安全及来源审核、有代表性的脱敏应用试点，并约定资源、延迟和恢复目标。[精确 Linux 安装包验收](benchmarks/p3-linux-package-upgrade-qualification.md)已在一台 Debian 13 x86-64 目标上通过正式 v0.14.0 与未发布 `5639a88` CI 候选制品。[最新精确制品验收](benchmarks/p3-linux-package-current-qualification.md)在同一目标平台对托管 `bafd411` Linux 原生及 Python 候选完成六阶段验证，包括原始备份独立回滚、回执恢复和批量 TSV；[精确 `7476d01` 制品](benchmarks/p3-linux-package-7476d01-qualification.md)随后通过八阶段验收，含两项安装后 HTTP 修复；[可选 RDF 源码与托管安装验收](benchmarks/p3-optional-rdf-offline-source-qualification.md)独立通过。[检查点后补充分析](benchmarks/p3-post-checkpoint-read-diagnostic.md)为事后描述，不替代长尾 HOLD。

### 对标缺口与实施顺序

每项单独实现、测试和验收，不改变现有默认本机监听，也不默认开放生产访问。

1. **单机交付与安全（P0／P2／P3）**：可复现的容器安装、持续混合负载及恢复，
   再补认证、权限和审计。[可选的本机 API 凭据](http.md#local-api-credentials)是第一步，
   当前 Python 和 Java SDK 源码均可显式启用。[可选的有界 DATA 写入](http.md)
   仅覆盖单个已登记图的常量批次，默认路径及更一般的 SPARQL 更新不变。
   可选的[本机命名凭据](http.md#named-local-credentials)用于区分凭据。
   [单图下载凭据](http.md#graph-export-only-credentials)仅允许在本机下载绑定的命名图。
   独立的[单图查询凭据](http.md#graph-query-only-credentials)只允许在一个固定图视图上执行 ASK／SELECT。
   [本机 CLI 定向追加](query-language.md#append-ground-data-to-one-named-graph)之上新增独立的
   [单图追加凭据](http.md#graph-append-only-credentials)，仅允许向一个已登记命名图追加无空白节点的
   N-Triples，必须启用授权决策审计。通用图级写入和权限、共享审计及共享部署仍待验证。
2. **互操作与接入（P1／P3）**：[有界批量合并](http.md#bounded-multipart-graph-store-post)
   覆盖了 Graph Store 固定间接定位套件中的第八个用例；[服务端分配图 IRI](http.md)补齐第九个用例。可选的[本机规范 URL 直接图定位](http.md#opt-in-direct-graph-identification)已覆盖托管 Graph Store 方法；任意直接图名仍不在当前范围内。
   联邦查询只支持明确配置的服务并显式启用，不默认出网。JavaScript／WASM 的接入独立验收。
3. **知识图谱能力（P4）**：分开验收 RDFS 与 OWL 的明确推理范围、ShEx、空间查询
   和 SHACL 的剩余约束；搜索和变更流连接器需验证异常后可恢复。
4. **高可用（P5）**：先做复制、故障切换和故障后恢复，再单独验证分片和分布式查询。
   未经真实故障测试，不承诺集群可用性或容量。
   [本机仅从备份接管读取的演练](operations.md#rehearse-a-backup-only-read-takeover)
   只验证恢复点边界，不代表已支持复制或自动切换。恢复前可用
   [归档编号核对回执](operations.md#pair-a-receipt-with-its-backup-archive)，不推断归档里没有记录的源版本；
   [恢复回执](operations.md#verify-the-restored-catalog-from-its-receipt)可用于开启读取服务前核对新目录版本。
   [托管 WAL 和目录版本的边界](snapshot-format.md#managed-wal-is-not-a-replication-stream)仅用于本地恢复，
   不能当作可移植的重放游标。[两代备份净变更演练](operations.md#rehearse-net-edits-between-two-backups)
   仅验证同一图名集合且无空白节点的离线样例。[应用自有位点演练](operations.md#rehearse-an-application-owned-receiving-marker)
   验证本机原子提交及丢回执。[只读批次校验实验](../experiments/offline_batch/README.md)只核对封装，
   本身不写库。源码实验也可从两份已验小型备份生成首批净变更，应用到预先准备的临时库；
   不保存逐笔事务，不提供引擎游标、传输或自动切换。

## 交付顺序与历史连续性

已按 **L0 → L1 → L2 → S6a → L3 → S5 → S6b → L4 → S4 → A1** 完成约定的单机范围。
S6a 提前交付 C++ 和 CLI 的只读图探索核心；S6b 已通过 [HTTP、工作台与原端到端验收](graph-exploration.md#s6b-acceptance-evidence)。
L3、S5 和 S6 的原验收条件不变。L0 已验收，
L1 已通过[诊断与完整流程验收](capability-evidence.md)，L2 已按[明确范围验收](l2-acceptance.md)。S5/S6 前置的是单机发布需要的
SHACL 和遍历/工作台子集，不提前拉入整个 P4。生产多用户和 P5 不阻塞单机发布。 L4 已按[有记录的安装和升级路径](operations.md#l4-acceptance-evidence)验收。
正确性和可靠性优先于跑分和宣传。每次提交一个通过测试、可独立审查的功能。

| 既有编号 | 新阶段 | 如何承接 |
| --- | --- | --- |
| L0、L1 | P1 / P2 / P3 | 命令矩阵；托管图检查、事务、计划诊断、统计和在途读控制。保留图身份、超时及回滚验收。 |
| L2、S2 | P1 / P3 | S2 既有验收保留。L2 的格式、协商及有界导出已按[明确范围验收](l2-acceptance.md)。 |
| L3 | P0 / P2 / P3 | 校验备份、健康与运维；解决 S3 检查点读长尾及小事务吞吐问题。不放宽持久性，发表同负载的等待、执行、落盘与发布时间。 |
| S1 | P0 / P3 | 保留 HTTP 隔离、有界准入、工作进程复用和取消的验收。 |
| S3 | P2 | 保留百万/千万边同机对照；新增多谓词 LUBM/BSBM，不重开历史验收。 |
| S6a | P4 | 只读邻居和无权最短路径，支持方向、谓词、命名图、跳数与访问上限。返回原始 RDF 边及图名，验收环、高度节点、不可达与稳定提交快照。 |
| S5、S6b、L4 | P4 / P3 | 有范围的 SHACL 和整笔回滚；HTTP 和工作台集成验收；干净安装发布演练。 |
| S4、A1 | P4 | 索引持久化、增量维护、可验证重建；保留实标数据和严过滤。Python/HTTP 返回同一提交代次的原始 RDF 边、来源、版本与片段位置。 |
| C0、C1、C2 | P5 | 验证需求 → 自托管试点 → 验证付费。需求验证可并行；试点先满足安全边界，不承诺未验收的 AI 能力。 |

| 历史阶段 | 旧任务在新路线图中的位置 |
| --- | --- |
| v0.1 P0 | P0 存储、持久性、恢复和正确性；P2 有界执行和内存实证。 |
| v0.1 P1 | P1 SPARQL 语义和一致性；P2 计划、统计和优化器。 |
| v0.1 P2 | P0 物理压缩和索引格式；P2 列批处理、解码成本和 JOIN。 |
| v0.1 P3 | P2 向量化执行和多核实测；只有高级容量驱动的并行或分布式部署进 P5。 |
| v0.1 P4 | P4 全文、向量索引、混合证据及 GraphRAG。 |
| v0.1 P5 | P3 SDK、工具、监控、打包与恢复；企业扩展进 P5。 |

旧 P0–P5 编号是历史记录，不重新解释旧发布。[重整前的完整中文路线图](https://github.com/oeljeklaus-you/TripleBit/blob/90c5abf120e84bc4ec6c2841022c4f32bad2dc2d/docs/roadmap.zh-CN.md)
保留各项原验收细则、Neo4j 工作流对标改进和 v0.1.0 记录；[v0.2 证据](v0.2-acceptance.md)
继续有效。[v0.3 与单机验收记录](v0.3-acceptance.md#验收结论)汇总已验证的 L0–L4、S1–S6 和 A1。[v0.3.0 发布页](https://github.com/oeljeklaus-you/TripleBit/releases/tag/v0.3.0)提供安装制品。
使用通用测试样例，不把行业专用 demo 当成发布要求。

## 社区与许可证

英文作为默认入口，维护中文 README 和路线图。构建可复现、发行说明对应已测行为，
[安全问题私下报告](../SECURITY.md)。社区核心拟保留 RDF 存储/事务、SPARQL、CLI、
基础 SDK 和监控。当前源码版本的项目自有材料由所有者选择 [Apache License 2.0](../LICENSE)，
研究来源及独立第三方条款见 [NOTICE](../NOTICE)。已发布的历史标签和制品不变。持续维护
来源、依赖和分发清单；不代表第三方权利已全面清理或获得合规认证。

## 已验收范围与其他工程任务

S6a 的[一跳邻居查询与有界最短路径](graph-exploration.md#s6a-acceptance-evidence)已通过 CLI 与 C++ 验收。
L3 已按[明确的单机范围验收](l3-acceptance.md#验收结论)，覆盖备份恢复、HTTP
并发限流及百万/千万规模的检查点和重开。默认模式的等待时间及并发限制已列明。
S5 已按[单机 SHACL 子集验收](shacl.md#s5-acceptance-evidence)：四个 W3C 用例与 Jena 一致，显式校验违规整笔回滚。
已支持显式类目标并通过四个固定 W3C 用例；其他目标类型及跨引擎对照仍待完成。

知识图谱以 RDF 存储和 SPARQL 为底座，补齐图探索、失败整笔回滚的 SHACL 校验，
以及同一提交代次的来源与版本：保留原始 RDF 边、图名、来源或文档标识、
版本和可用的位置，来源缺失须显式标记。[子类类型实验](../experiments/rdfs_type/README.md)用普通 SPARQL 验证指定图内的成员关系，并与 Jena 对照；引擎级 RDFS/OWL 仍待单独验收。

### 多线程读写

在持续并发负载中验证稳定快照、写事务并行准备、同图和跨图写入冲突、
有界队列与背压、检查点期间的读写，以及中断后重开恢复。保留目录的
原子发布与落盘顺序，公布同负载的 p95/p99 和小事务吞吐。分阶段提升
并发写入能力；细粒度多写者提交要单独验证，不靠放宽持久性换吞吐。

[按图直接写入](operations.md#concurrent-managed-graph-edits)允许不同已有图的
事务并行准备，并各自提交，不因无关图更新而冲突。同图版本变化仍会使
整笔提交失败；一般读写事务仍校验原目录。直接写入在拿写锁前编码并同步 WAL。引擎回归测试验证第二个图能在
第一个写者等待发布时提交，也验证了中断重开和临时文件回收。持久发布仍串行，
持续吞吐和有界准入须另行验收。
