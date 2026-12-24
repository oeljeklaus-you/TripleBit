# TripleBit 中文文档

[English](README.md) · [最新发布下载](https://github.com/oeljeklaus-you/TripleBit/releases/latest) · [使用手册](docs/wiki.md) · [Wiki](https://github.com/oeljeklaus-you/TripleBit/wiki)

**面向本地知识图谱的持久化 RDF 数据库，下一阶段优先做内存图探索。**

TripleBit 是单机 C++20 数据库。用 RDF 存关系、用 SPARQL 查询，也能探索路径和检索带来源、版本的证据。压缩存储、写前日志（WAL）和快照仍是权威数据。内存优先针对反复访问的图查询，不把 TripleBit 改成易失缓存或 KV 库，也不要求整库装进内存。

**五分钟业务示例：** [供应链出运溯源](examples/supply-chain/README.md)，使用合成数据从延误集装箱追溯订单、工厂和发货凭证，验证错误写入整体回滚及备份恢复。完整示例基于当前源码；另提供已实测的 v0.13.0 Linux 免编译只读查询步骤。

- **数据库核心：** 嵌入式 C++、CLI、RDF 命名图、已记录范围的 SPARQL Query/Update、WAL 恢复，以及经过校验的备份与恢复。可信本机 HTTP 工作台、Python/Java SDK、部分 SHACL 和持久化全文/向量/混合检索各有[已验收范围与限制](docs/capability-evidence.md)。
- **v0.6.0 本机单图权限：** [下载](docs/http.md#graph-export-only-credentials)、[ASK／SELECT 查询](docs/http.md#graph-query-only-credentials)和[追加无空白节点的 N-Triples](docs/http.md#graph-append-only-credentials)分别使用独立凭据，均需主动开启。不支持共享服务或集群。
- **自 v0.5.0 起提供的单机运维：** 可选本机凭据、私有授权决策审计、[Docker 源码预览](docs/container.md)及[独立目录备份恢复](docs/operations.md#managed-dataset-upgrade)。GitHub 提供 Linux CLI、Python wheel 和 Java SDK，不发布镜像。
- **v0.7.0 可选内存预览：** 独立 Linux x86-64 下载包含同版本 CLI、Python wheel 和实验性辅助进程，默认关闭。支持一个指定图内、最多 8 个指定谓词的最短路径查询；预热或查询范围不匹配时走磁盘。见[安装和开启说明](docs/operations.md#install-the-separate-linux-resident-preview)及[端到端实测](docs/benchmarks/m1-resident-http.md)。
- **v0.7.0 批量 RDF 导入：** 安装可选 RDF 扩展后，可用 [Graph Store POST](docs/http.md#bounded-multipart-graph-store-post)向一个明确指定的图上传有大小上限的多个文件。全部验证通过后才一次合并，原写权限不变。
- **v0.8.0 可核对的备份恢复：** 恢复前用[归档编号核对备份](docs/operations.md#pair-a-receipt-with-its-backup-archive)，完成后可用[回执](docs/operations.md#verify-the-restored-catalog-from-its-receipt)核验新目录版本。只验证从备份恢复读取，不是复制或自动故障切换。
- **v0.8.0 JavaScript 源码预览：** [Node.js 24 只读客户端](sdk/javascript/README.md)可在本机运行 ASK／SELECT，也可接入已有的单图查询凭据。不支持写入、远程连接或 npm 安装。
- **v0.9.0 本机写入保护：** [按图批量增删](docs/operations.md#concurrent-managed-graph-edits)可要求本地目录版本一致，避免用过期数据写入，并返回本次成功提交的版本回执。HTTP 写入权限不变。
- **v0.9.0 离线批次源码预览：** [从两份小型已校验备份生成、核对并接收一批净变更](experiments/offline_batch/README.md)，目标为独立恢复库。实验不随安装包分发，不提供持续复制或故障切换。
- **v0.10.0 固定版本读取：** [本机只读模式](docs/http.md#fixed-version-managed-reads)让 SELECT／ASK 只读已核验的恢复库版本；版本推进后拒绝查询，不返回新版本的数据。[离线逐笔恢复与截点核验](experiments/offline_batch/README.md)仍是有明确大小限制的源码实验，不随包安装，不是持续复制或自动切换。
- **v0.11.0 Java 证据检索：** [Java 17 SDK](sdk/java/README.md#read-ranked-evidence)支持关键词、向量和混合检索，返回 RDF、版本和引用。沿用现有的可选本机接口，不改变服务默认或凭据。
- **v0.12.0 SHACL 路径与 Node.js 读取：** [有边界的 SHACL 路径](docs/shacl.md)支持指定图校验和验证失败回滚。[Node.js 只读源码 SDK](sdk/javascript/README.md)新增 TypeScript 类型、证据检索、图目录及带版本的邻域和最短路径。不发布 npm 包，不新增远程模式，不代表完整 SHACL 支持。
- **v0.13.0 已发布：** Python 和 Java 支持指定目录版本的最短路径；托管 SHACL 扩展受限路径，部分磁盘查询与 WAL 回放优化。[发布记录](CHANGELOG.md#0130)说明发布范围；main 后续开发尚不属于此版本。
- **早期引擎基准：** 在 1,000 万条专利引用边上，2–4 跳热查询相较现有内存加载方式，p95 从 **0.288 ms 降到 0.105 ms（2.7 倍）**。这是引擎内的结果，不是 HTTP 提速。见[负载与实测结果](docs/benchmarks/memory-traversal.md)。

项目沿用 [2013 年 TripleBit 论文](https://www.vldb.org/pvldb/vol6/p517-yuan.pdf)的 Triple Matrix 思想。文件格式、执行方式和性能数据以本实现为准。

![TripleBit 架构图，展示 RDF 导入、查询执行和快照持久化](docs/architecture.svg)

[HTTP 服务与 Python SDK](docs/http.md) · [Java SDK 接入示例](sdk/java/README.md) · [向量、全文与混合检索](docs/retrieval.md)

## 构建与快速开始

兼容的 Linux x86-64 系统可[直接安装预构建 CLI](docs/operations.md#install-and-start)，将下方示例的 `build/triplebit` 换成 `bin/triplebit` 即可；仅运行 CLI 示例不需要 Python。macOS 请从源码构建。

支持 macOS 和 Linux，需要支持 C++20 的编译器和 GNU Make。Linux 上的 SPARQL 摘要函数使用 OpenSSL 的 libcrypto 头文件和库，macOS 使用 SDK 自带的 CommonCrypto。两个平台都需要 PCRE2 的 8 位开发库以支持 Unicode 正则表达式。也可使用 CMake 3.20 或以上版本。[CMake 构建与测试](CONTRIBUTING.md#build-and-test)

在仓库根目录运行以下命令。它们会编译程序、运行引擎测试，在临时目录建库，然后查询 Alice 通过两条 `knows` 边可达的人。

```sh
make -j4 all test
demo_dir=$(mktemp -d)
graph="$demo_dir/graph.tb"

cat <<'NT' | build/triplebit build - "$graph"
<urn:alice> <urn:knows> <urn:bob> .
<urn:bob> <urn:knows> <urn:carol> .
NT

cat <<'SPARQL' | build/triplebit query "$graph" -
PREFIX ex: <urn:>
SELECT ?person WHERE {
  ex:alice ex:knows ?friend .
  ?friend ex:knows ?person .
}
SPARQL
```

查询输出 `<urn:carol>`。接着用一笔事务将 Bob 的关系从 Carol 改为 Dana。

```sh
printf '%s\n' '<urn:bob> <urn:knows> <urn:carol> .' > "$demo_dir/old.nt"
printf '%s\n' '<urn:bob> <urn:knows> <urn:dana> .' > "$demo_dir/new.nt"
build/triplebit update "$graph" "$demo_dir/old.nt" "$demo_dir/new.nt" --memory-mib 8

printf '%s\n' 'ASK { <urn:alice> <urn:knows>/<urn:knows> <urn:dana> }' |
  build/triplebit query "$graph" -
build/triplebit info "$graph"
```

`ASK` 输出 `true`，`info` 显示 2 条三元组。输入文件参数中的 `-` 表示标准输入，`update` 的两个输入最多有一个使用标准输入。建库和批量修改都使用 N-Triples 风格的文本，每条三元组以点号结束。

大数据集可用 `build/triplebit build graph.nt graph.tb --memory-mib 8` 限制构建工作区。构建仅读取一遍输入，使用临时文件排序和去重，写完词典和双向索引后原子发布 v5 快照。临时磁盘用量随输入增长，超长词项需要提高预算。此模式以完整拼写存储词项，重复 IRI 前缀较多时快照可能更大。

## 查询能力

| 功能 | 当前支持范围 |
| --- | --- |
| 查询与投影 | `SELECT`、`SELECT *`、`SELECT (表达式 AS ?变量)`、`DISTINCT`、`ASK`、`CONSTRUCT`、`DESCRIBE`、`PREFIX`、三元组模式及星形、链式、环形 JOIN |
| 图模式与绑定 | `FILTER`（含 `EXISTS` 和 `NOT EXISTS`）、`OPTIONAL`、`UNION`、`MINUS`、`BIND`、组内和查询末尾的 `VALUES`，包括元组和 `UNDEF` |
| 排序与分页 | 多列 `ORDER BY`、`ASC`、`DESC`、聚合排序键、`LIMIT`、`OFFSET` |
| 分组与聚合 | `GROUP BY` 变量、表达式和别名，`HAVING`、`COUNT`、`SUM`、`AVG`、`MIN`、`MAX`、`SAMPLE`、`GROUP_CONCAT`、聚合内的 `DISTINCT` |
| 类型、比较与算术 | RDF 词项匹配、`sameTerm`、数值比较、`IN` / `NOT IN`，以及加、减、乘、除和一元正负号 |
| 图与路径 | `GRAPH` 指定或枚举命名图，序列 `/`、分支 `\|`、逆向 `^`、括号分组、`*`、`+`、`?` 和带方向的否定属性集 |

CLI 用制表符分隔 `SELECT` 结果列，输出无表头。未绑定列为空，绑定的空字符串显示为 `""`。排序和投影去重先于分页。没有 `ORDER BY` 时，输出顺序未定义。

`CONSTRUCT { ?s <urn:copy> ?o } WHERE { ?s <urn:p> ?o }` 将查询结果映射成 RDF 图，CLI 以 N-Triples 输出。分页先选取匹配结果，再生成和去重三元组。模板中的标记空白节点对每个匹配结果单独分配。磁盘模式支持将去重缓冲区溢写到临时文件。

`DESCRIBE <urn:alice>` 输出以该资源为主语的直接三元组，也可用 `DESCRIBE ?s WHERE { … }` 或 `DESCRIBE *` 从匹配结果选资源。默认图和已配置的命名图参与查询，空白节点保留各自的图作用域。磁盘模式支持溢写目标资源和结果三元组的去重数据。

`HAVING` 在聚合后筛选分组，条件里可直接写 `COUNT(*)` 等聚合表达式。此时 `SELECT` 里的聚合别名尚未绑定。查询末尾的 `VALUES` 在 `HAVING` 之后联接结果，然后再排序和分页。表中的重复行会影响最终结果的行数。

`BIND (STR(?value) AS ?text)` 可把表达式的结果绑定给新变量。表达式出错时保留当前行，目标变量在该位置保持未绑定。`IN` 和 `NOT IN` 按 RDF 值比较，例如整数 `2` 可以匹配小数 `2.0`。

`FILTER EXISTS { ?s <urn:tag> ?tag }` 使用外层解中的 `?s` 在当前图中检查匹配，找到第一条就停止。只在内层使用的 `?tag` 不会出现在外层结果中。`NOT EXISTS` 保留内层无匹配的外层行。

算术可用于 `BIND`、`FILTER`、聚合参数、`HAVING` 和排序键。整数和十进制小数的加、减、乘按精确数字运算。整数除法返回十进制小数，非终止结果保留小数点后的前导零及之后最多 64 位，剩余位截断。

`SELECT (SUM(?score) + COUNT(*) AS ?adjusted)` 可直接返回计算结果，`ORDER BY DESC(SUM(?score))` 可按聚合值排序。投影表达式在 `HAVING` 和尾部 `VALUES` 之后求值，计算出错的结果列保持未绑定。

`GROUP BY (STR(?label) AS ?key)` 可按计算结果分组，并在聚合参数、`HAVING`、投影或排序中引用 `?key`。分组表达式出错时，该键按未绑定值归组。

`IF` 只求值被选中的分支，`COALESCE` 返回第一个成功求值的结果。字符串函数包括 `CONCAT`、`STRLEN`、`CONTAINS`、`STRSTARTS`、`STRENDS`、`STRBEFORE` 和 `STRAFTER`。`STRLEN` 按 Unicode 码点计数，字符串查找遵守语言标签的兼容规则。

命名图各自对应一个快照，空白节点的作用域限于所属图。可在 C++ 中调用 `Dataset::add_graph`，也可在 CLI 中重复使用 `--named-graph`。

查询可用 `FROM <urn:people>` 选择已注册快照作为默认图，并用多个 `FROM NAMED <iri>` 指定可见的命名图。只写 `FROM NAMED` 时，默认图为空。图 IRI 只匹配本地注册的快照。多个 `FROM` 会合并成一个默认图，重复三元组去重，各来源的空白节点互相独立。磁盘模式使用按查询创建的临时快照，至少需要 160 KiB 工作区。

查询和 SPARQL Update 支持 `BASE <https://example.org/>`。相对词项、数据类型及数据集 IRI 以当前声明的基准解析。相对 `PREFIX` 用声明当时的基准展开。

```sh
build/triplebit query default.tb query.rq --named-graph '<urn:people>' people.tb
```

[完整语法、类型与结果行为（英文）](docs/query-language.md)

## 查询执行、内存预算与诊断

| 模式 | 用法与行为 |
| --- | --- |
| 内存模式 | 默认打开方式。使用 `--threads N` 为符合条件的基本模式扫描和 JOIN 请求 1 到 64 个线程。小查询或工作线程池繁忙时可能走串行路径。 |
| 磁盘模式 | 对 v5 和兼容的 v4 快照，可用 `--memory-mib N` 按需读取词典、索引和候选数据块。磁盘查询串行执行。 |
| 排序、去重与分组溢写 | 磁盘查询可通过临时文件和外部归并执行排序、投影 `DISTINCT`、显式 `GROUP BY` 和聚合内的去重。带有限结果窗口的排序可用 Top-K。 |
| 执行诊断 | `explain` 显示计划和估算。`profile` 执行查询并记录实际行数、数据块访问和复用、算子计数、溢写情况和各阶段耗时。 |

```sh
build/triplebit explain graph.tb query.rq --threads 4
build/triplebit profile graph.tb query.rq --memory-mib 8
build/triplebit query graph.tb query.rq --timeout-ms 500
```

`profile` 按纳秒报告计划、扫描、JOIN、过滤、分组、聚合、排序和结果回调等阶段的耗时。嵌套算子的耗时只计入当前阶段。并行阶段按协调线程经过的时间统计，包含等待工作线程的时间。

内存预算约束数据库工作区。进程峰值 RSS 还受到运行时、调用方保留的结果等因素影响。磁盘模式先按分组键排序，再逐组聚合。组内去重保留每个值的首次出现顺序，去重和恢复顺序都能溢写。WAL 段目录、归并所需的当前记录、`GROUP_CONCAT` 的结果字符串和属性路径的访问集合仍须放进预算。

`query` 和 `profile` 支持 `--timeout-ms N`。数据库打开和查询解析完成后开始计时，到期时请求取消执行。超时命令返回非零退出码，流式 `SELECT` 可能已输出部分结果。

[单机容器预览](docs/container.md)：从当前源码构建，数据放在持久卷，HTTP 默认只读，不对外发布端口。

## 写入、事务与恢复

| 命令 | 用途 |
| --- | --- |
| `insert graph.tb additions.nt`、`delete graph.tb removals.nt` | 提交单类批量修改 |
| `update graph.tb old.nt new.nt` | 在同一笔事务内先删除再插入 |
| `transaction graph.tb changes.txn` | 用 `BEGIN` 开启事务，执行 `INSERT`、`DELETE` 或 `SPARQL <文件>`，再用 `COMMIT` 或 `ROLLBACK` 结束 |
| `dataset-update dataset request.ru` | 在一次提交中依次更新托管数据集的默认图和已有命名图 |
| `sparql-update graph.tb request.ru` | 执行默认图上的数据插入、删除、带 `WHERE` 的修改，以及 `CLEAR DEFAULT` 和 `DROP DEFAULT` |
| `checkpoint graph.tb` | 将已提交 WAL 合并进新快照。重跑可清理同一数据库的旧代 WAL，以及没有提交记录的当前代 WAL。只有待清理文件时，校验后保留原快照。 |
| `verify graph.tb` | 校验快照、索引和已提交 WAL |
| `backup graph.tb backup.tb`、`restore backup.tb restored.tb` | 导出经过校验的已提交状态，从可移植备份恢复到新文件 |
| `pack old.tb new.tb` | 将旧版快照迁移到 v5 |

普通增量提交写入 WAL，已打开的读者继续读取原有版本。显式事务能读取自身未提交的修改，提交时会检查快照版本和 WAL 位置。发生写冲突时，调用方可开启新事务重试。

内存事务脚本可以用 `SPARQL changes.ru` 加载更新请求。它与脚本中的其他修改共用一次提交，后续语句可读取这些修改。默认图始终存在，`CLEAR DEFAULT` 和 `DROP DEFAULT` 都会清空其中的三元组。

`insert`、`delete`、`update`、`sparql-update`、`transaction` 和 `checkpoint` 在 v5 上支持 `--memory-mib`。限内存 SPARQL Update 可以单独执行，也可以作为显式事务中的 `SPARQL` 语句。模板结果先写入临时文件，再按先删后插的顺序应用。待提交增量和回放的三元组增删记录均可溢写。请求解析、单条记录及 WAL 段目录仍须放进预算。限内存检查点逐块构建替换快照，需要额外的临时磁盘空间。

`USING` 和 `USING NAMED` 可从 `--named-graph '<iri>' source.tb` 注册的快照中选择更新的读取来源。由 `WHERE` 匹配生成的写入提交到目标快照。导入的空白节点使用独立身份。

`--write-graph '<iri>'` 将事务目标快照绑定为一个可写命名图。该模式支持 `WITH <iri>` 和固定 IRI 的 `GRAPH <iri> { ... }` 写入块。所有写入目标必须与绑定图名一致。带匹配 `WITH` 的 `WHERE` 或命名图 `DELETE WHERE` 能读取同一事务先前暂存的写入。`CLEAR [SILENT] GRAPH <iri>` 可清空绑定图中的三元组，包括同一事务先前插入的数据。

嵌入式 C++ 可通过 `DatasetStore::create` 创建包含默认图和命名图的数据集，
并用 `DatasetStore::begin` 在同一事务内对多个图执行 N-Triples 增删。
以空字符串表示默认图。事务提交只写入有效增量，各图通过同一个 `HEAD`
同时发布。`DatasetStore::open` 返回一个一致的查询视图。
数据集事务目前提供 C++ API，使用内存工作区。

`build/triplebit dataset-checkpoint <数据集目录> --memory-mib 8` 逐图合并已提交的增量，
最后一次性更新 HEAD，并报告合并了几个图。内存预算按图计算，图目录另占内存。
旧事务仍可能读取先前的文件，检查点会保留这些文件。需要释放磁盘空间时运行：

```sh
build/triplebit dataset-vacuum dataset
```

命令逐图在内存中校验当前快照、索引和 WAL，再删除过期快照、增量和中断写入遗留的文件，
输出删除的文件数。有事务或备份正在读取时会返回忙状态，结束后可重试。
新建和恢复的数据集均支持回收。旧版 v1 数据集可以继续读写。要启用回收，请用下方命令备份并恢复到新目录。

以下命令将同一次提交中的默认图和所有命名图备份到新目录，再恢复到独立的新数据集。

```sh
build/triplebit dataset-backup dataset backup-dir
build/triplebit dataset-backup-verify backup-dir
build/triplebit dataset-restore backup-dir restored-dataset
```

两个命令逐图在内存中校验数据及索引，再一次性发布目标目录。复制备份时需要复制整个目录。

可在快速开始使用的同一终端继续运行以下命令。

```sh
build/triplebit checkpoint "$graph" --memory-mib 8
build/triplebit verify "$graph"
build/triplebit backup "$graph" "$demo_dir/backup.tb"
build/triplebit restore "$demo_dir/backup.tb" "$demo_dir/restored.tb"
build/triplebit verify "$demo_dir/restored.tb"
```

当前写出 v5 快照，内存读取支持 v1–v5。 [快照格式、崩溃恢复和备份规则（英文）](docs/snapshot-format.md)

## C++ 接口与架构

嵌入时使用 `#include <triplebit.hpp>`。链接 CMake 的 `triplebit_core` 目标时会自动获得公开头文件路径，手动编译时加上 `-Iinclude`。使用 `Store::open` 或 `Store::open_disk` 打开数据库，用 `parse_query` 解析查询，再调用 `select` 或 `ask`。查询回调复用行容器，需要跨回调保存字段时应复制字符串。显式事务通过 `Store::begin` 或 `Store::begin_disk` 创建。

| 模块 | 职责 |
| --- | --- |
| [公开头文件](include/triplebit.hpp) | C++ 嵌入式接口和查询语法树 |
| [CLI](src/cli) | 命令参数、输入输出和退出状态 |
| [RDF 值](src/rdf) | 词项规范化、类型比较和数值计算 |
| [SPARQL](src/sparql) | 三元组与查询解析、SPARQL Update |
| [查询执行](src/query) | JOIN 计划、属性路径、过滤、聚合、排序、去重与结果投影 |
| [并行执行](src/query/parallel) | 并行扫描和共享工作线程池 |
| [存储](src/storage) | RDF 词典、SO/OS 索引、扫描、快照、WAL 和检查点 |
| [测试](tests) | 引擎测试、结果校验和基准驱动 |

[架构及论文设计对应关系（英文）](docs/architecture.md)

## 验证、基准与路线图

```sh
make -j4 all test
python3 tests/lubm.py build/triplebit
python3 tests/rdf_semantics.py build/triplebit
python3 tests/benchmark_disk.py build/triplebit --rows 240000 --memory-mib 8
```

LUBM 用例验证基础图模式和结果的重复次数，可选用 Apache Jena TDB2 对照结果。磁盘基准会对照内存与磁盘执行的结果摘要，并记录耗时、峰值 RSS 和数据块读取次数。

| 优先级 | 后续方向 |
| --- | --- |
| P0 | 存储、事务、崩溃恢复与查询正确性 |
| P1 | SPARQL 1.1 与查询优化器 |
| P2 | 列式执行、压缩与 JOIN 算法优化 |
| P3 | 向量化执行、并行执行与资源调度 |
| P4 | 向量索引、全文检索与 GraphRAG |
| P5 | SDK、生态、可观测性与运维 |

目前公开入口是 CLI 和 C++ 嵌入式接口。SPARQL 的语法、算子和类型支持范围见查询使用手册。

[基准（英文）](docs/benchmarks.md) · [路线图](docs/roadmap.zh-CN.md) · [Roadmap](docs/roadmap.md) · [贡献指南（英文）](CONTRIBUTING.md) · [变更日志（英文）](CHANGELOG.md)

## 参考论文

Pingpeng Yuan、Pu Liu、Buwen Wu、Hai Jin、Wenya Zhang、Ling Liu，*TripleBit: a Fast and Compact System for Large Scale RDF Data*，PVLDB 6(7)，517–528 页，2013 年。 [论文](https://www.vldb.org/pvldb/vol6/p517-yuan.pdf)
