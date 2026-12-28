# 命令与能力清单

[English](command-surface.md)

区分单快照文件和托管数据集目录。仅列公开接口，不把内部协议工作进程当成命令。
**已支持**指在所列模式可用，**部分支持**指仅有表中入口或格式，**计划**指当前不可用。

## CLI 公开命令

示例假设已安装 `triplebit`，输入为对应的本地 RDF、SPARQL 或事务文件。
根据 `triplebit --help`，支持标准输入的参数可用 `-`。
[自动化示例](../tests/command_surface.py)构造完整测试数据并执行下列全部命令。

| 命令 | 示例 | 支持范围 |
| --- | --- | --- |
| `memory-session` | `triplebit memory-session --address-space-mib 256 --timeout-ms 5000` | 实验性 Linux 专属易失默认图，以帧协议读写标准输入输出；仅 SELECT/ASK 与 INSERT DATA/DELETE DATA，不持久化。见[预览协议](#易失内存会话预览)。 |
| `build` | `triplebit build graph.nt graph.tb --memory-mib 8` | 用 N-Triples 建单快照，可限制构建工作内存。 |
| `pack` | `triplebit pack graph.tb packed.tb` | 把单快照重写到另一文件，使用当前格式。 |
| `insert` | `triplebit insert graph.tb additions.nt` | 单快照原子插入 N-Triples。 |
| `delete` | `triplebit delete graph.tb removals.nt` | 单快照原子删除匹配的 N-Triples。 |
| `update` | `triplebit update graph.tb removals.nt additions.nt` | 原子提交增删；至多一个输入读标准输入。 |
| `sparql-update` | `triplebit sparql-update graph.tb edit.ru` | 单个可写快照原子执行 SPARQL Update。 |
| `transaction` | `triplebit transaction graph.tb changes.txn` | 单快照脚本支持 BEGIN、文件输入的 INSERT/DELETE/SPARQL、COMMIT/ROLLBACK，不支持脚本内 SELECT。 |
| `checkpoint` | `triplebit checkpoint graph.tb` | 将单快照 WAL 合入基础快照。可选 `--timing` 输出各阶段的 JSON 耗时；`--pin-inputs` 允许首次准备在固定最多 64 个 WAL 文件后释放共享锁。 |
| `dataset-create` | `triplebit dataset-create data` | 在新路径创建托管目录。 |
| `dataset-write-receipts` | `triplebit dataset-write-receipts data` | 只读查询已提交目录版本、回执已用量、上限和剩余量。 |
| `dataset-write-receipt-list` | `triplebit dataset-write-receipt-list data --limit 50` | 按请求ID分页列出活跃回执及影响数量；续页必须匹配原目录版本。 |
| `dataset-backup-write-receipt` | `triplebit dataset-backup-write-receipt backup REQUEST_ID --expect-archive-id ID` | 读取指定归档目录回执（缺失仅表示未观察到），不核验图组件。 |
| `dataset-write-receipt-segment-stage` | `triplebit dataset-write-receipt-segment-stage data backup candidate --expect-version TOKEN --expect-archive-id ID` | 在独立私有目录准备已验证但尚未绑定的冷段，不改变 HEAD 或配额。 |
| `dataset-write-receipt-segment-verify` | `triplebit dataset-write-receipt-segment-verify data backup candidate --expect-version TOKEN --expect-archive-id ID --expect-segment-id SHA256` | 对保护版指定目录、归档及候选段重新核验完整回执内容，不授权回收。 |
| `dataset-write-receipt-rotate` | `triplebit dataset-write-receipt-rotate data backup candidate --expect-version TOKEN --expect-archive-id ID --expect-segment-id SHA256` | 原子绑定已核验活跃回执为不可变冷段，释放活跃额度，不删除回执文件。 |
| `dataset-write-receipt-segment-status` | `triplebit dataset-write-receipt-segment-status data [--expect-version TOKEN]` | 完整校验固定目录版本，分别显示活跃额度、已绑定冷段、归档回执数和剩余冷段额度。 |
| `dataset-write-receipt-segments-compact` | `triplebit dataset-write-receipt-segments-compact data --expect-version TOKEN` | 原子合并容量允许的冷段，减少查找开销，保留所有回执及活跃额度。 |
| `dataset-write-receipt-archive-preflight` | `triplebit dataset-write-receipt-archive-preflight data backup --expect-version TOKEN --expect-archive-id ID` | 核验归档图组件与保护版回执集合完全一致；不证明 RDF 或原始源版本一致，不授权回收。 |
| `dataset-write-receipt-preflight` | `triplebit dataset-write-receipt-preflight data --expect-version TOKEN` | 核验指定目录版本下的回执；不授权也不执行回收。 |
| `dataset-write-receipt-policy` | `triplebit dataset-write-receipt-policy data` | 读取或明确开启持久化回执版本保护。 |
| `dataset-write-receipt-limit` | `triplebit dataset-write-receipt-limit data 4096 [--expect-version TOKEN]` | 将回执上限设为 1024 或 4096，不删除已有回执；可选版本校验拒绝过期请求，包括上限已经相同的情况。[扩容前请检查兼容性](receipt-index-experiment.md)。 |
| `dataset-write-receipt` | `triplebit dataset-write-receipt data 0123456789abcdef0123456789abcdef` | 按 ID 查询已提交回执。`not_observed` 不代表写入失败。 |
| `dataset-list` | `triplebit dataset-list data` | 只读图名清单；先输出 DEFAULT，再按顺序列出命名图（包括空图）。不读取图数据。末尾支持 `--timeout-ms N`。 |
| `dataset-shortest-path` | `triplebit dataset-shortest-path data '<urn:start>' '<urn:end>' --max-hops 4` | 返回无权最短路径及原始 RDF 边，区分搜索上限与不可达。 |
| `dataset-personalized-rank` | `triplebit dataset-personalized-rank data '<urn:start>' --predicate '<urn:linked>' --max-hops 3` | 对单个固定版本图与指定谓词的局部 IRI 子图进行有界个性化 PageRank，超限不返回部分分数。 |
| `dataset-neighbors` | `triplebit dataset-neighbors data '<urn:node>' --direction both` | 从同一托管快照返回有界的一跳 RDF 边，可按图与谓词筛选。 可用 `--max-hops` 按同一版本逐层展开。 |
| `dataset-health` | `triplebit dataset-health data` | 只读检查快照元数据及 WAL 头。可用 `--graph` 只检查指定图，并可固定目录版本。两种范围均支持末尾的 `--timeout-ms N`。全库 `--with-receipt-headroom` 输出同版本的活跃回执和冷段引用余量（并非冷归档完整性校验）。数据完整性用 dataset-verify。 |
| `dataset-info` | `triplebit dataset-info data` | TSV 输出各图的已提交三元组数和 WAL 段数；`--graph DEFAULT` 或 `--graph '<iri>'` 只打开单图、返回含目录版本的 JSON。可附 `--expect-version <版本>`。不选图时用 `--with-version` 或 `--expect-version <版本>` 输出全库 JSON。 |
| `dataset-analyze` | `triplebit dataset-analyze data` | 逐图刷新优化器统计并汇总谓词数；`--graph DEFAULT` 或 `--graph '<iri>'` 只刷新单图并返回 JSON，可用 `--expect-version <token>` 拒绝过期目录。不发布新目录代次；执行时等待并阻塞数据写入。 |
| `dataset-verify` | `triplebit dataset-verify data` | 逐图验证已提交快照、索引和 WAL；也可加 `--graph` [只验一张图并输出目录版本](operations.md#managed-datasets)。单图固定版本后可加 `--with-triple-count` 输出同次校验含已提交 WAL 的精确三元组数量。不修改目录，不检查已废弃文件。`--with-version` 或 `--expect-version TOKEN` 返回[全库校验回执](operations.md#back-up-an-inspected-catalog-version)。 |
| `dataset-validate` | `triplebit dataset-validate data DEFAULT '<urn:shapes>'` | 只读打开指定的数据图和规则图，输出 SHACL 子集校验结果。`--with-version` 记录版本，`--expect-version` 拒绝已变化的版本；不拦截写事务。 |
| `dataset-append-graph` | `triplebit dataset-append-graph data urn:inventory --graph-memory-mib 1 < batch.nt` | 本机命令，仅把不含空白节点的 N-Triples 添加到一个已登记命名图。不能新建图或执行通用更新。 可选 `--expect-version`，目录版本变化则拒绝追加。 指定版本后可用 `--dry-run` 预览计划新增和已存在的条数，不写入。 指定版本后可用 `--with-receipt` 获取本次提交前后的精确版本。 指定原始版本后可用 `--request-id` 持久记录精确批次回执并重放；与预览及临时回执互斥。 |
| `dataset-export` | `triplebit dataset-export data trig --graph-memory-mib 1` | 可选每图工作区的磁盘读取；Turtle 可用 `--graph DEFAULT` 或 `--graph <绝对 IRI>` 显式导出单图，并用 `--expect-version <版本>` 固定目录版本。整个数据集导出时，N-Quads 不表示空图，TriG 保留空图。 可用 `--output <file>` 在数据集目录外完整写入后再原子替换目标。 |
| `dataset-query` | `triplebit dataset-query data query.rq` | 默认在内存打开托管数据集；可用 `--graph-memory-mib <N>` 启用磁盘索引读取。SELECT 可用 `--format csv` 或 `tsv`；SELECT/ASK 可用 `json` 或 `xml`。 |
| `dataset-subclass-membership` | `triplebit dataset-subclass-membership data '<urn:data>' '<urn:schema>' --graph-memory-mib 8 --timeout-ms 5000` | 只读两个已注册的命名图，返回直接及子类派生的 IRI 类型关系、实际目录版本；支持 `--expect-version`，严格限制资源，不是通用 RDFS 推理。 |
| `dataset-domain-range-membership` | `triplebit dataset-domain-range-membership data '<urn:data>' '<urn:schema>' --graph-memory-mib 8 --timeout-ms 5000` | 显式属性域、值域类型推导与子类闭包；同样固定目录版本及资源上限，不推导子属性。 |
| `dataset-subproperty-membership` | `triplebit dataset-subproperty-membership data '<urn:data>' '<urn:schema>' --graph-memory-mib 8 --timeout-ms 5000` | 显式属性三元组通过传递子属性继承域/值域，再做子类闭包。独立 `subproperty_domain_range_subclass` 类型推导，不物化属性三元组、不推导 OWL。 |
| `dataset-equivalent-class-membership` | `triplebit dataset-equivalent-class-membership data '<urn:data>' '<urn:schema>' --graph-memory-mib 8 --timeout-ms 5000` | 独立具名 IRI 类型推导：双向 equivalentClass 和定向 subClassOf 闭包；只读，不支持匿名类表达式、域/值域、物化或通用 OWL 推理。 |
| `dataset-explain` | `triplebit dataset-explain data join.rq` | 在同一已提交代次上生成计划，不执行 SPARQL 查询；计划写 stdout。 |
| `dataset-profile` | `triplebit dataset-profile data join.rq --timeout-ms 5000` | 执行一次；结果写 stdout，实际执行指标写 stderr；内存模式已执行的单三元组索引扫描另报候选行上界。 |
| `dataset-update` | `triplebit dataset-update data edit.ru --load-source '<urn:source>' source.nt` | 跨图原子更新，LOAD 使用显式的本地 N-Triples 映射。 可用 `--validate` 对提交做 SHACL 子集校验。固定版本的 `--dry-run` 在 Linux 下可用 `--address-space-mib` 限制进程地址空间。`--request-id` 与固定版本及校验范围配合，返回持久化校验回执，并可使用 Linux 进程地址空间上限。 |
| `dataset-transaction` | `triplebit dataset-transaction data edits.txn [--expect-version TOKEN]` | 单脚本内显式 BEGIN、文件式 SPARQL 更新和暂存查询、COMMIT 或 ROLLBACK；提交前校验脚本结束。 可选版本校验在 BEGIN 和 COMMIT 检查已审核的目录版本（未发布源码）。 也支持[按图直接写入，可核对本地目录版本并输出提交回执](operations.md#concurrent-managed-graph-edits)。 |
| `dataset-checkpoint` | `triplebit dataset-checkpoint data --memory-mib 8` | 压实托管图，内存参数限制逐图工作区；可选 `--progress` 在标准错误输出逐行 JSON，`--timing` 在标准输出报告各阶段耗时。 `--no-locked-rebuild` 遇到必须持写锁重新构建的冲突时不发布，返回退出码 75，可稍后重试。正常发布仍可能等待写锁。 WAL-only 模式可在内存参数前加 `--yield-to-writes`；若有活跃写事务，推迟发布并返回退出码 75。 完整检查点可用 `--min-wal-segments <N>`，只压实固定目录版本中 WAL 段数达到阈值的图。 |
| `dataset-vacuum` | `triplebit dataset-vacuum data` | 回收旧文件，活跃读者或备份可能阻止操作；可选 `--progress` 显示验证和回收进度，`--expect-version TOKEN` 仅回收已核对目录版本的旧文件；`--dry-run` 预览可回收文件但不删除；明确指定 `--reclaim-cold` 与准确目录版本，可验证并回收废旧冷回执对象。 |
| `dataset-backup` | `triplebit dataset-backup data data.backup` | 备份已提交目录到新路径；`--with-version` 输出回执，`--expect-version TOKEN` 拒绝已变化的源目录。 [备份指定已核对的目录版本](operations.md#back-up-an-inspected-catalog-version) 可选 `--with-archive-id` 在回执中同时输出归档编号。 |
| `dataset-backup-list` | `triplebit dataset-backup-list data.backup` | 仅从备份目录读取图名与归档编号，支持固定编号分页，不校验图快照。 |
| `dataset-backup-export` | `triplebit dataset-backup-export data.backup --graph DEFAULT` | 只校验并读取备份中的一张图，直接导出 Turtle，无需还原。支持归档编号校验与原子文件输出。 |
| `dataset-backup-compare-counts` | `triplebit dataset-backup-compare-counts data.backup restored --expect-archive-id ID --expect-version TOKEN` | 对比已校验备份和指定目录版本的图名及三元组数量；不代表 RDF 内容一致。 |
| `dataset-backup-compare-graph` | `triplebit dataset-backup-compare-graph data.backup restored --expect-archive-id ID --expect-version TOKEN --graph DEFAULT` | 在大小限制内，精确比对单个无空白节点的图所包含的 RDF 三元组。 |
| `dataset-backup-query` | `triplebit dataset-backup-query data.backup check.rq --graph DEFAULT` | 查询备份中已校验的一张图，无需还原；该图作为本次查询的默认图。 |
| `dataset-backup-verify` | `triplebit dataset-backup-verify data.backup` | 恢复前只读校验备份目录、图快照和索引，成功时输出图数。 可读取或核对已保存的归档编号。 `--with-receipt-usage` 可在不实际还原的情况下查询回执用量和还原后的容量。 `--restore-receipt-limit` 可显式选择 1024 或 4096。 用 `--graph DEFAULT|'<iri>'`（可加 `--expect-archive-id`）仅校验指定图，不代表整个归档通过。 |
| `dataset-restore` | `triplebit dataset-restore data.backup restored-data` | 校验后恢复至新托管目录。 可用 `--expect-archive-id ID` 拒绝拿错备份；`--with-receipt` 返回已恢复的新目录版本。`--require-receipt-headroom N` 要求恢复后至少有 N 个可用回执名额。 `--restore-receipt-limit` 可显式选择 1024 或 4096。 |
| `analyze` | `triplebit analyze graph.tb` | 为单快照生成谓词统计。 |
| `hybrid-search` | `triplebit hybrid-search graph.tb '<urn:vec>' '[1,0]' alpha` | 在单图视图上融合全文和向量排名，可过滤并限制扩展。 |
| `dataset-hybrid-search` | `triplebit dataset-hybrid-search data labels.tbtext vectors.tbvec '[1,0]' alpha` | 用同一个托管版本和图的两个索引融合检索、过滤并返回原始证据。 |
| `text-search` | `triplebit text-search graph.tb alpha --predicate '<urn:label>'` | 在单图视图对字面量运行 BM25。 |
| `dataset-retrieve` | `triplebit dataset-retrieve data text.tbtext vec.tbvec - - "bearing"` | 只读返回有界原始证据、文档版本及引用片段。 |
| `dataset-index-status` | `triplebit dataset-index-status data text labels.tbtext` | 只读校验索引，查看图范围、条数和版本是否一致。 |
| `dataset-text-index` | `triplebit dataset-text-index data index.tbtext --graph '<urn:g>'` | 为单个已提交的托管图建立不可变的文本索引。 |
| `dataset-text-search` | `triplebit dataset-text-search data index.tbtext alpha` | 为当前提交版本使用已持久化的 BM25 索引。 |
| `dataset-text-refresh` | `triplebit dataset-text-refresh data old.tbtext new.tbtext` | 按已验证的 WAL 追加部分增量更新文本索引。 |
| `vector-search` | `triplebit vector-search graph.tb '<urn:vec>' '[1,0]'` | 在单图视图用精确余弦或候选预算检索。 |
| `dataset-vector-index` | `triplebit dataset-vector-index data vectors.tbvec '<urn:vec>'` | 为已提交的托管图持久化精确向量矩阵和近似搜索树。 |
| `dataset-vector-refresh` | `triplebit dataset-vector-refresh data vectors.tbvec next.tbvec` | 从已验证的 WAL 后缀更新变更向量，保留原索引文件。 |
| `dataset-vector-search` | `triplebit dataset-vector-search data vectors.tbvec '[1,0]'` | 用版本一致的持久化索引查询余弦相似度。 |
| `verify` | `triplebit verify graph.tb` | 校验单快照及已提交状态。 |
| `backup` | `triplebit backup graph.tb graph.backup.tb` | 备份已提交单快照。 |
| `restore` | `triplebit restore graph.backup.tb restored.tb` | 校验并恢复到新单快照路径。 |
| `query` | `triplebit query graph.tb query.rq` | 运行 SELECT、ASK、CONSTRUCT 或出边 DESCRIBE，可显式指定命名快照。；SELECT 可用 `--format csv` 或 `tsv`；SELECT/ASK 可用 `json` 或 `xml`。 |
| `explain` | `triplebit explain graph.tb query.rq` | 查看单快照计划，不执行查询。 |
| `profile` | `triplebit profile graph.tb query.rq` | 执行单快照查询并报告执行指标。 |
| `info` | `triplebit info graph.tb` | 显示已提交三元组数，不是托管目录状态命令。 |

退出码：成功为 0；缺少/未知命令或参数数量不匹配导致显示用法时为 2；操作或选项
报错为 1，stderr 以 `triplebit:` 开头。通用 CLI 错误文本不作为机器接口。
查询和导出结果写 stdout；写入摘要和 PROFILE 诊断可能写 stderr。

### 易失内存会话预览

此未发布的 Linux 专属本地串行 CLI 从空图启动，输出
`READY volatile-v1 <epoch> <实际地址空间字节上限>`。发送
`Q <字节数>\n` 后紧跟指定长度的 UTF-8 SPARQL 查询，或
`U <字节数>\n` 后紧跟一份完整的 SPARQL Update 请求，不需要额外分隔符。
读取 `OK <版本> <媒体类型> <字节数>` 或
`ERR <版本> <错误类型> <字节数>` 行，再按长度读取响应字节。
SELECT 返回 TSV，ASK 返回 JSON，成功更新返回增删数量 JSON。
有实际插入或删除的成功更新使会话版本增加一次；无变化的请求不增加版本，
被拒绝的请求不会发布部分更新。

仅支持默认图 SELECT/ASK 与默认图 INSERT DATA/DELETE DATA；
不支持命名图、数据集子句、子查询、其他更新形式或图查询。
地址空间设置至少为 64 MiB，不会提高继承的限制。每个输入最多 1 MiB，
生成的更新暂存最多 4 MiB，响应结果最多 16 MiB。1–30000 毫秒的超时是
请求处理的协作式限制，不是严格的实际耗时或管道 I/O 截止时间。
错误帧格式会终止会话；进程退出后图和会话版本丢失，新进程使用新 epoch。
响应丢失可能发生在更新发布之后，不能自动重放请求。这不是持久化数据库、
HTTP 接口、备份或回执流程，也不代表生产性能保证。

## 各入口差异及缺口

| 工作流 | 目前可用 | 部分支持、计划或不在范围 |
| --- | --- | --- |
| 图管理和增删改查 | CLI、C++ 和 HTTP/SDK 可执行 SELECT/ASK/CONSTRUCT/出边 DESCRIBE。托管图 CREATE/CLEAR/DROP/ADD/COPY/MOVE/LOAD 及 INSERT/DELETE/MODIFY 用 `dataset-update` 或 C++ `DatasetStore::Transaction::apply_sparql()`。用 `dataset-list` 列图，`dataset-info` 查看计数，`dataset-verify` 校验已提交图。v0.14.0 的[关联 EXISTS/NOT EXISTS](query-language.md#minus-and-assignments)支持 BIND 组内赋值、非分组非聚合 SELECT 投影和 ORDER BY。发布后 main 新增分组/聚合 SELECT 的 HAVING 和受限投影及排序（简单三元组/GRAPH 见证，引用常量、分组键及可见 SELECT 别名），和受限 COUNT/SUM 条件聚合（可选 DISTINCT）、一个带别名的直接 EXISTS/NOT EXISTS 分组键（非空普通三元组/固定 IRI GRAPH，可选普通变量键）。 | 不支持通用分组投影及排序见证、其他聚合参数见证及通用含图模式的 GROUP BY 表达式。LOAD 通过解析器映射，CLI 须显式绑定本地来源，不任意下载远端内容；已测范围见 [SPARQL 一致性](sparql-conformance.md)。 |
| 事务与运维 | C++ 的 `Store::begin()`、`DatasetStore::begin()` 可查看暂存数据并提交或回滚。普通 HTTP 更新请求对应一笔事务。当前源码新增可选[跨请求暂存 SPARQL Update](http.md#staged-sparql-update-sessions-opt-in-loopback)、Python/Node/Java 显式计划，以及限定运维就绪与完整性检查。 | 托管 CLI 事务脚本支持暂存查询；HTTP 暂存不支持读取暂存数据、持久会话、自动重试或隐式提交。备份恢复仍是运维 CLI 工作流。托管 CLI 的计划和剖析命令不能混用单快照参数。 |
| 导入导出 | 原生 N-Triples 建库；托管 CLI 导出 Turtle/N-Quads/TriG；安装 RDF 扩展后可导入本地 TriG/N-Quads 数据集或 N-Triples/Turtle/RDF/XML/JSON-LD 图。见[导入说明](query-language.md#import-rdf-documents)。托管 Graph Store 提供 HTTP 图读写。 | HTTP SELECT 默认 TSV，也可通过 Accept 请求标准 JSON、XML 或有损 CSV；ASK 支持 JSON/XML，图查询返回 N-Triples。Graph Store 上传支持 N-Triples 和若干扩展解析格式，不等同完整协议一致性或原生批量 RDF 导入。 |
| 查询控制 | 快照 CLI 有 `explain`/`profile`，托管 CLI 有 `dataset-explain`/`dataset-profile`，C++ 有 `Dataset::explain()`/`profile()`。本地 HTTP 可查看、取消在途 SPARQL 读及获取指标，Python 用 `client.list_queries()` 和 `client.cancel("my_query")`。 | 不支持撤销已提交的写。托管内存 PROFILE 为图模式节点提供访问路径、实际行数和耗时，并为已执行的单三元组索引扫描提供候选行上界；不估算 JOIN、投影或聚合。HTTP 提供状态和稳定编码，如 403 `read_only`、415 `content_type`、409 `query_cancelled`。 |
| 图质量与 AI | CLI 和 C++ 已有全文、向量、混合检索，以及限定的 [SHACL 与守护写入](shacl.md)、[有界最短路径](graph-exploration.md)、本机工作台与[版本化证据检索](http.md#read-only-evidence-retrieval)。当前源码新增可选[有界个性化 PageRank](http.md#optional-authenticated-personalized-rank)，支持 CLI 和认证数字回环 HTTP 或显式验证的 HTTPS、Python/Node/Java。 | 均为有界、限定范围能力，不宣称完整 SHACL、通用图算法或远程共享服务。此关卡不做 Cypher、集群和通用 OWL 推理。 |

运行 `python3 tests/command_surface.py build/triplebit`。有 Python 3 时 CTest
也会注册它。现有 CI 另外运行引擎、HTTP/SDK 和 RDF 格式往返回归。
参见[查询语言](query-language.md)、[HTTP/SDK](http.md)、[运维](operations.md)、
[检索](retrieval.md)。
