# TripleBit 路线图

[English](roadmap.md)

TripleBit 是嵌入式 C++20 RDF 数据库。Apache Jena TDB2 用于对照 RDF、SPARQL 和事务语义，MonetDB 用于参考单机列式执行和并行资源控制，Neo4j 用于参考图查询执行诊断。

## 单机版补全：优先于 S4

先补齐原生单机 RDF 数据库的日常操作，再继续 S4 的检索索引和基准工作。
执行顺序：**L0 → L1 → L2 → L3 → S5 → S6 → L4 → S4**。保留 S1–S3、
v0.2 和 P0–P5 已有验收。S5、S6 保持原标准并前移，S4 保留已有成果及原验收要求。
下文所列的拟新增能力不代表已可使用。

依据：[CLI 源码](../src/cli/main.cpp)、[查询与事务](query-language.md)、
[HTTP 协议](http.md)、[运维](operations.md)和[一致性清单](sparql-conformance.md)。
对照 [Jena TDB2/Fuseki 工具](https://jena.apache.org/documentation/tdb2/tdb2_cmds.html)、
[Jena SHACL](https://jena.apache.org/documentation/shacl/) 和
[Oxigraph Store](https://oxigraph.org/pyoxigraph/stable/index.html) 的 RDF 功能；
参考 Neo4j 的[最短路径](https://neo4j.com/docs/cypher-manual/current/patterns/shortest-paths/)
和[事务管理](https://neo4j.com/docs/operations-manual/current/database-internals/show-and-terminate-transactions/)操作，不要求兼容其语法。

| 关卡 | 缺口与交付 | 验收证据 |
| --- | --- | --- |
| L0 · 命令清单 | CLI、C++、HTTP 和 Python SDK 的能力不完全一致。发布中英文能力矩阵，区分已支持、部分支持、计划补齐和不在范围。覆盖图管理和增删改查（SPARQL SELECT/ASK/CONSTRUCT/DESCRIBE、INSERT/DELETE/MODIFY、CREATE/CLEAR/DROP/ADD/COPY/MOVE/LOAD）、事务恢复、导入导出、诊断、约束和遍历。提供可复制的调用、退出码/错误和快照/数据集适用范围。 | 编译后对照 CLI 帮助、分发与清单；CI 跑每条核心工作流，并验证不支持的模式或格式返回稳定错误。 |
| L1 · 托管数据集命令补齐 | 单快照已有事务脚本、`info`、`verify`、`analyze`、`explain`、`profile`；托管数据集已有查询更新、备份恢复、检查点及清理。补齐托管图枚举、状态、完整性检查、统计与计划诊断，以及可跨默认图和命名图执行暂存查询、显式提交和回滚的托管事务脚本。HTTP 补齐在途读查询查看与取消，不承诺撤销已经提交的写入。 | CLI/SDK 用默认图加两个命名图测试读己之写、老读者隔离、后续语句错误导致整笔回滚、超时、并行写冲突及重开；核对完整四元组与图名（包括空图）；验证 EXPLAIN 不执行查询。 |
| L2 · RDF 互操作与协议 | 托管 CLI 已有 Turtle/N-Quads/TriG，HTTP 已有 Graph Store 和部分结果格式。补统一的图/数据集格式契约：N-Triples/Turtle、N-Quads/TriG，解析器允许时补图级 RDF/XML 与 JSON-LD；按查询类型支持标准 JSON/XML/CSV/TSV 结果。补 CLI/HTTP 内容协商、机器可读错误，以及超过交互响应上限的限内存导出。 | 往返核对数据类型、语言标签、跨图空白节点和可表达的空图；测试 Accept 权重、错误媒体类型、超限或失败输入不发布任何修改、限内存大结果导出。对照 Jena/Oxigraph 的绑定、图、ASK 和适用错误，并接入固定版本的 W3C 结果格式、协议和 Graph Store 适用清单，列出排除项。 |
| L3 · 恢复与维护 | 已有备份恢复和检查点。补恢复前校验、托管目录健康/状态、检查点和清理进度，以及可复现的维护影响说明。沿用 S3 发现的 WAL 检查点读阻塞问题，区分排队和执行耗时，验证可安全缓解的方案。 | Linux/macOS 按发布方式演练安装、导入、更新、备份、验证、恢复和重开，比较完整四元组与图名。覆盖坏备份、磁盘满或中断、检查点期间读请求和重启恢复。在相同固定负载上公布调整前后的读 p95/p99 并说明剩余阻塞。 |
| L4 · 单机版验收门槛 | S5/S6 完成后，把 SHACL 校验及失败回滚、带 RDF 边的最短路径/有界邻域、工作台流程，与 CLI/C++ 核心及本地 HTTP/SDK 串起来。 | 干净环境运行一套脚本和 CI：导入、列图、查询/看计划、提交/回滚、校验、找路径/展开节点、导出、备份恢复。单机验收汇总附测试提交、实际结果与限制，不能只改文档就标完成。 |

范围：先完善原生 RDF/SPARQL，不在此关卡追求完整 Cypher/openCypher
兼容、集群或通用图算法。[SPARQL 规范总览](https://www.w3.org/TR/sparql11-overview/)
把查询/更新、联邦、推理和服务描述分开。明确记录各自的实测范围；通过本关卡不代表支持远端
`SERVICE`、任意网络 `LOAD`、完整 SHACL Core 或通用 RDFS/OWL 推理。
保留本地 `LOAD` 显式来源映射，以及当前仅供受信任本地部署的 HTTP 边界。

## v0.1.0 之后的路线图

下方 P0–P5 是 [v0.1.0](https://github.com/oeljeklaus-you/TripleBit/releases/tag/v0.1.0)（提交 `7318cd2f`）的验收记录。后续按上方单机补全顺序推进，每项在 main 上具备实现、测试和验收证据后关闭。基准报告记录硬件、软件版本、数据来源和复现命令。

| 里程碑 | 交付内容 | 验收条件 |
| --- | --- | --- |
| S1 · v0.2 | 常驻 HTTP 引擎、并发快照读、写入排队、有界请求队列和查询取消。 | 16 个 HTTP 读客户端与 1 个持续写入客户端并行运行。验证长读保持同一快照，提交后的新请求可见新数据。验证过载、取消、工作线程复用、正常关闭和 v1 SDK 兼容性。报告端到端 p95/p99 和写吞吐。 |
| S2 · v0.2 | Turtle、N-Quads、TriG 导入导出，命名图 HTTP 接口、Graph Store Protocol 和 SELECT 标准 JSON。 | 核对往返后的 RDF 术语和图名，格式允许时保留空命名图。测试标准媒体类型、图替换及失败行为。使用原版 Java RDF4J 客户端写入两个命名图、跨图 JOIN、替换其中一图并确认另一图内容完整。 |
| S3 · v0.2 | 与 Oxigraph 和 Jena TDB2/Fuseki 的公开单机同机基准。 | 在 100 万和 1,000 万条三元组上先核对结果多重集，再测导入时间、磁盘、峰值 RSS、点查、星形及三跳查询 p50/p95。分别报告引擎和 HTTP 耗时、冷热缓存。持续增删时测写吞吐、检查点期间读 p99、重启耗时及恢复后内容。两个规模均发布原始结果和命令。 |
| S4 · v0.3 | 按提交代次持久化全文和向量索引，增量处理插入和删除，改善选择性过滤后的召回。 | 验证重启、索引发布中断、增删和旧读者隔离。在 10 万篇真实文本、768 维向量和有相关性标注的查询上对比纯全文、纯向量与混合检索。报告 Recall@10、过滤后召回与返回条数、p95、索引大小、更新可见延迟。包含至少有十个合格答案的严格过滤用例。 |
| S5 · 后续 | 支持 SHACL 的 minCount、maxCount、datatype、class，提供离线校验和事务提交校验。 | 同时测试合规图和违规图，核对 RDF 报告中的焦点节点和适用的结果路径，验证校验失败时整笔事务回滚，公布支持的子集。 |
| S6 · 后续 | 最短路径、按谓词、方向和深度限制的邻域探索，以及轻量图工作台。 | 在等长路径、环和不连通图上核对路径长度与 RDF 证据。通过工作台运行 SPARQL、查看 EXPLAIN、点击展开节点并检查返回路径的原始语句。 |

S1 已在 [ac3bb5dc](https://github.com/oeljeklaus-you/TripleBit/actions/runs/46759873056) 通过验收。已实现有界 HTTP 并发接入、服务内写入串行、过载计数及 SDK 回归测试。工作线程复用常驻引擎，发布新代次后刷新 v5 视图；回归覆盖外部提交、超时取消、工作进程替换及关闭。[16 读 1 写 HTTP 混合负载](benchmarks.md#http-readers-during-continuous-commits)已核对完整结果和提交后可见性。v1 客户端也可在查询槽位用尽时主动取消排队和执行中的读请求。CI 运行上述回归和混合负载。

S2 已在 [fd4c135e](https://github.com/oeljeklaus-you/TripleBit/actions/runs/46770529956) 通过验收。HTTP SELECT 按 Accept 协商标准 JSON，覆盖未绑定、带类型、带语言标签和空白节点的绑定。托管数据集 CLI 支持 Turtle、N-Quads、TriG 导入导出，往返测试核对术语词形、跨图共享空白节点、TriG 空命名图和导入失败的原子性。托管 HTTP 在同一目录快照上执行跨图 SPARQL 查询和原子更新。Graph Store Protocol 可读取、替换、追加和删除默认图或命名图，协商 Turtle/N-Triples，接受文档列明的 RDF 上传格式，并验证错误替换后旧图保持完整。CI 还运行原版 RDF4J 5.3.2 `SPARQLRepository`，写入两个命名图、跨图 JOIN、替换一图并确认另一图内容不变。

S3 已在 [83cadd91](https://github.com/oeljeklaus-you/TripleBit/actions/runs/46787132690) 验收。100 万与 1,000 万条真实专利引用上，三个引擎均通过多重集、持续增删和重启全量内容核验，并完成原定同机测量。[v0.2 验收汇总](v0.2-acceptance.md) 给出测试提交、原始记录、复现命令和各引擎维护方式；[基准说明](s3-patents.md) 另保留相同输入上的历次实测。

S4 进行中。[0d4d31a5](https://github.com/oeljeklaus-you/TripleBit/commit/0d4d31a56c145c3a38c2ab29ba141883f37d5a5f) 在全文和向量候选截断前应用 SPARQL 过滤。引擎回归把 12 个合格资源放在 48 个干扰项之后，分别验证全文、向量和混合检索的十个不同命中，并覆盖精确打分与候选预算。按提交代次持久化索引、增量维护、中断及旧读者测试，以及 10 万篇真实文本、768 维向量和相关性标注的正式对照仍待完成。[已核验的 Touché 语料](benchmarks/s4/5d0bcc23-corpus.zip) 固定了 10 万篇文本和 49 个有标注的查询，严格过滤用例的 38 篇合格文档中有 13 篇被标注为相关。

v0.2、v0.3 分别在对应测试提交上发布验收汇总。根据实测容量和可用性需求再评估只读副本、按时间点恢复和分片。

## 优先级

| 优先级 | 工作内容 | 目标 |
| --- | --- | --- |
| P0 | 存储、事务、恢复和查询正确性 | 成为可靠数据库 |
| P1 | SPARQL 1.1 和查询优化器 | 成为完整 RDF 引擎 |
| P2 | 列式执行、压缩和 JOIN 算法 | 建立可衡量的性能优势 |
| P3 | 向量化执行和并行执行 | 提升分析吞吐 |
| P4 | 向量索引、全文检索和 GraphRAG | 为 AI 应用提供检索基础设施 |
| P5 | SDK、生态、可观测性和运维 | 形成可用产品 |

## 当前进度与验收标准

| 优先级 | 工作项 | 当前基础 | 后续验收标准 |
| --- | --- | --- | --- |
| P0 | 存储与内存 | v5 支持限内存批量建库和检查点。磁盘写事务将有效 WAL 文本暂存到文件，回放时分块读取。新增术语文本、超出小表容量的 ID 记录及哈希索引均可落盘。写入与回放时，大量三元组增删记录可转入临时 B+ 树。检查点可外部排序新增术语、两种谓词内三元组顺序和两种端点倒排索引。磁盘查询支持排序、投影去重、分组和组内聚合去重的溢写。 | [磁盘基准](benchmarks.md#wal-batches-larger-than-the-write-budget)在 1 MiB 工作预算下提交 5 万条不同三元组，重开、逐行核对并完成检查点，记录热缓存和 Linux 建议驱逐缓存后的峰值 RSS。混合增删回归逐字节对比不同预算生成的快照。WAL 段目录和批次描述仍占用预算。 |
| P0 | 事务、恢复与备份 | 独立快照支持 WAL、写冲突检测、读隔离和校验备份。数据集支持跨图原子增删、检查点和校验备份恢复。可显式回收旧文件，跨进程保护读取旧版本的事务和备份。 | 引擎 CI 用例在发布前后强制终止写进程并验证缺失已提交文件会报错。备份期间并发提交和执行检查点后，逐行比较恢复结果与备份时的默认图三元组、命名图四元组和完整图名列表（含空图）。 |
| P0 | 查询正确性 | 导入、查询和更新共用 RDF 术语身份规则。已有 RDF 语义和 LUBM 用例，Linux CI 配置了 Jena TDB2 对照。 | CI 在内存与限内存路径上比较重复行、未绑定值及表达式错误，并用预期结果和 Jena 对照。两条路径均运行固定版本的 [W3C 一致性用例](https://github.com/w3c/rdf-tests/tree/c68f23406f98e880073304552177a43836735e63/sparql/sparql11/syntax-query)，覆盖 BIND 作用域、EXISTS、NOT EXISTS、MINUS 和 VALUES 行宽的 17 个正反例。 |
| P1 | SPARQL 1.1 | SELECT、ASK、CONSTRUCT、出边 DESCRIBE、子查询、聚合、属性路径和数据集子句均有回归测试。托管数据集支持固定图和变量图写入、图转移及图的创建和删除，并通过[同一次数据集提交](architecture.md#cross-graph-transactions)发布。 | 按 [W3C 验收清单](sparql-conformance.md)对照查询绑定和重新打开的数据集。查询语法 97 项、更新语法 55 项的解析结果均与预期一致。CI 覆盖 SPARQL Update 要求的全部 13 份清单，含 94 项重开数据集对照和另外 8 项应拒绝的语法用例。查询语言要求的 13 份清单共 353 项，已全部接入测试。独立互操作规范另列在验收清单中。 |
| P1 | 查询优化器 | ANALYZE 将每个谓词的行数、两端的不同值数及最高度数持久化，内存和限内存读取均可使用。基础图模式支持自适应索引 JOIN 和可选半连接。EXPLAIN 和 PROFILE 可查看计划与运行数据。 | [优化器用例](benchmarks.md#join-estimates-on-analyzed-snapshots)在均匀与倾斜的星形、链形和环形图上，核对起始 JOIN 对、索引探测与归并选择、子连接估算与实际行数以及结果多重集。必选三元组端点上的 sameTerm 过滤会按代价选择是否提前索引探测。用例对比过滤实际执行次数，并覆盖 OPTIONAL、未绑定和 UNION。 |
| P2 | 列式处理与压缩 | 内存及磁盘读取器均以每列最多 64 个术语 ID 执行单模式串行扫描，通过选择掩码过滤并投影。 | [v5 列式基准](benchmarks.md#column-scans-and-compression) 核对结果摘要，记录每条三元组占用的字节数、解码字节数、建议驱逐缓存和热缓存下的扫描吞吐及点查延迟。 |
| P2 | JOIN 算法 | 归并 JOIN 流式处理超出缓冲上限的分组，并复用其他已缓冲的输入。 | [JOIN 对照基准](benchmarks.md#comparing-join-algorithms) 在均匀、倾斜、高扇出及环形固定负载上核对索引探测、归并和候选集缩减的结果多重集，并记录中间绑定数、溢写量、峰值 RSS 与延迟。 |
| P3 | 向量化执行 | 全局及显式分组的非 DISTINCT COUNT 按 64 行有效位掩码聚合变量及表达式结果。[标量与批执行对照](benchmarks.md#global-count-batches) 覆盖两种读取器。两种读取器均按分组归并计数。COUNT、SUM 与 AVG 混合聚合也能按列归并有符号整数，并保留精确小数及浮点类型提升语义。 | 测试覆盖类型化算术列、分组掩码、RDF 术语聚合、未绑定值、错误及 DISTINCT 有序回放。两种读取器都有[标量与批执行的吞吐和 RSS 对照](benchmarks.md#integer-sum-and-avg-batches)。通用表达式及可溢写的 DISTINCT 收集器保留标量路径。 |
| P3 | 并行执行与调度 | 共享线程池支持符合条件的扫描和索引 JOIN。JOIN 批次有上限，CLI 支持超时取消。 | [并发聚合基准](benchmarks.md#concurrent-aggregate-queries) 在均匀及倾斜输入上比较 1、2、4、8 个线程。测试逐组核对结果，同时验证内存配额、线程池饱和、异常和取消。 |
| P4 | 向量索引与全文检索 | C++ 和 CLI 已支持视图内的精确余弦检索与有候选预算的 k-d 树[向量检索](retrieval.md)，并支持多语言 BM25 字面量检索。 | 提供向量近邻检索，以精确检索为基准评估近似索引。支持 RDF 字面量分词检索，验证召回率、相关性、延迟、语言处理及更新、删除、恢复后的索引可见性。 |
| P4 | 混合检索与 GraphRAG | [混合检索](retrieval.md#hybrid-search-and-graph-evidence)按资源融合 BM25 和余弦排名，执行 SPARQL 过滤和有限图扩展。CI 验证多语言排序和两跳证据。 | 将向量和全文候选与 SPARQL 过滤、有限图扩展结合，返回排序后的证据、RDF 资源标识和来源。用可复现用例评估检索质量和端到端延迟。 |
| P5 | SDK 与生态 | 除 C++ 和 CLI 外，已提供[可选 HTTP 端点和版本化 Python SDK](http.md)。CI 通过回环地址验证查询、更新、错误和重开。 | 提供可选 SPARQL HTTP 端点和版本化 SDK，给出查询、更新和错误处理示例，发布可复现的制品并定义客户端兼容范围。 |
| P5 | 可观测性与运维 | 服务已提供[延迟、吞吐、错误、内存、溢写及 WAL 指标](http.md#service-metrics)，测试覆盖 1 MiB 预算下的排序和检查点前后的 WAL。[发布演练](operations.md)重复构建并从制品验证部署、SDK、旧快照升级和在线备份恢复。 | 暴露服务级延迟、吞吐、错误、内存、溢写和 WAL 指标。提供部署、备份恢复和升级文档，并用发布制品验证操作流程。 |

复制和分片单独评估，以实测的单机容量和可用性需求为启动依据。

[架构](architecture.md) · [查询语言](query-language.md) · [快照兼容性](snapshot-format.md)
