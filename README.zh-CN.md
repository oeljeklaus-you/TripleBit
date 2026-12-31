<div align="center">

<img src="docs/assets/triplebit-mark.svg" width="92" height="92" alt="TripleBit graph mark">

# TripleBit

**面向实时关系查询的轻量级、高内存效率 RDF 图数据库**

TripleBit 专注于在单机上高效存储和查询关联关系。C++20 内核采用压缩三元组索引与
SPARQL，提供持久化磁盘存储，以及独立的实验性内存预览模式。
可直接使用稳定版预编译 CLI，也可通过 Python 或 Java SDK 接入本地应用。

[下载正式版 v0.14.0](https://github.com/oeljeklaus-you/TripleBit/releases/tag/v0.14.0) · [快速上手](#快速上手) · [产品文档](docs/wiki.md#中文快速开始) · [性能基准](docs/benchmarks.md) · [English](README.md)

</div>

## 先选择可以实际运行的版本

| 版本 | 当前可用能力 |
| --- | --- |
| [稳定版 v0.14.0](https://github.com/oeljeklaus-you/TripleBit/releases/tag/v0.14.0) | 单机持久化 RDF/SPARQL CLI 及对应集成，适合固定版本复现。 |
| [实验预览版 v0.15.0](https://github.com/oeljeklaus-you/TripleBit/releases/tag/v0.15.0) | Linux 串行、易失的内存会话 CLI，用于有界实验，不是持久化或对外并发服务。 |
| 当前 main 源码 | 后续源码变更及内部不可变快照代际，每张图目前一个写者，不等于上述发行包已包含。参见[能力验收](docs/capability-evidence.md)。 |

[运行下面的两跳查询](#快速上手) · [体验虚构订单的延迟出运溯源](examples/supply-chain/README.md) · [性能复现与当前比较状态](docs/benchmarks/current-scorecard.md)

## 快速上手

### Linux 正式版 CLI：无需编译，无需 Python

在兼容 Ubuntu 24.04 的 x86-64 系统上满足[原生运行依赖](docs/operations.md#linux-release-operations)后，
直接下载正式版 [v0.14.0](https://github.com/oeljeklaus-you/TripleBit/releases/tag/v0.14.0)，
核验固定 SHA-256，再创建全新的演示库并查询：

```sh
work=$(mktemp -d) &&
archive=TripleBit-0.14.0-linux-x86_64.tar.gz &&
curl -fL --silent --show-error --proto '=https' --proto-redir '=https' --connect-timeout 30 --max-time 90 --max-filesize 4194304 \
  "https://github.com/oeljeklaus-you/TripleBit/releases/download/v0.14.0/$archive" \
  -o "$work/$archive" &&
(cd "$work" && printf '%s  %s\n' \
  'e7b902677b38a0cb06711cdc09e6327645deb92da2499f536e2dde9e019e6721' \
  "$archive" | sha256sum --strict -c -) &&
mkdir "$work/install" &&
tar -xzf "$work/$archive" -C "$work/install" &&
cd "$work/install" &&
db="$work/db" &&
bin/triplebit dataset-create "$db" &&
printf '%s\n' 'INSERT DATA {
  <urn:alice> <urn:knows> <urn:bob> .
  <urn:bob> <urn:knows> <urn:carol> .
}' | bin/triplebit dataset-update "$db" - &&
printf '%s\n' 'SELECT ?person WHERE {
  <urn:alice> <urn:knows> ?friend .
  ?friend <urn:knows> ?person .
}' | bin/triplebit dataset-query "$db" -
```

预期结果：`<urn:carol>`。该完整示例已使用[正式发行资产实际核验](docs/benchmarks/p3-linux-package-d01f18f-qualification.md#published-v0140-quickstart)，
不是源码编译。连接及下载耗时取决于网络。

### 选择安装方式或应用接入

| 平台 | 安装方式 |
| --- | --- |
| Linux x86-64 | [原生 CLI 与可选 Python wheel](docs/operations.md#install-and-start)，独立可选驻留预览、Java JAR/POM |
| macOS arm64 | [正式原生归档及内嵌 wheel](docs/macos-package.md#install-the-published-v0140-macos-arm64-package)，实测 26.7.3，链接最低 26.7，未经 Developer ID 签名或公证 |
| 其他环境 | [构建同一标签源码](CONTRIBUTING.md#build-and-test)，需要 C++20 及文档依赖；不宣称 Intel Mac、旧版 macOS 或 Windows 二进制支持 |

应用可按[托管库、HTTP 及 Python/Java SDK 示例](docs/wiki.md#quickstart)接入，
默认只读本机服务。源码构建使用 `make -j4 all test` 和 `build/triplebit`，
不必在正式预编译版安装时编译。
[只读 doctor](docs/doctor.md) 是后续 CI 打包功能，**不包含在正式 v0.14.0 下载包中**。

## 为什么选择 TripleBit？

关联关系往往是数据中最有价值的部分。TripleBit 专注于节省资源的 RDF 存储与
响应及时、结果精确的关系查询，面向知识图谱、本地 AI 和业务关系分析等应用。

只读驻留遍历助手是另一项独立可选实验，不是通用全内存 SPARQL 引擎。

| 紧凑存储 | 数据可靠 | 证据可追溯 |
| --- | --- | --- |
| 压缩词典、三元组索引，符合条件的查询支持有界磁盘执行。 | 托管原子事务、WAL 恢复、快照校验及备份恢复。 | 命名图、有界多跳路径、限定范围的 SHACL、带来源与版本的文本/向量/混合检索。 |

## 适用场景

- **供应链溯源**：关联客户订单、发货批次、集装箱、供应商和发票证据。[体验五分钟合成数据示例](examples/supply-chain/README.md)。
- **知识图谱**：整合多个来源的 RDF 数据，跨命名图查询，并使用限定范围的规则检查数据质量。
- **本地 AI 与研究应用**：检索经过版本校验的文档证据及原始 RDF 边，为下游应用探索关联事实，无需内置大模型服务。

正式 v0.14.0 Linux 预编译 CLI 与同一源码版本的只读示例，无需编译即可追踪 **两张客户订单中的 140 件已装载货物**。
当前源码扩展版还演示带约束的写入和恢复。全部演示数据均为虚构，不涉及真实客户资料。

## 产品能力

| 功能 | 已支持范围 |
| --- | --- |
| 数据模型与查询 | RDF 词项、默认图/命名图、已支持的 SPARQL Query/Update 算子、索引、有界磁盘读取和符合条件的并行扫描/JOIN |
| 数据交换 | 文档列明的 RDF 格式、SPARQL HTTP 和 Graph Store 协议，部分格式需启用可选适配器 |
| 事务与恢复 | 托管库跨图原子事务、WAL、检查点、完整性校验、备份恢复和版本固定操作 |
| 图探索 | 有界邻居及无权最短路径，保留原始边身份；可选驻留内存探索预览 |
| 知识质量与检索 | 限定范围的 SHACL 校验与守护回滚；持久化文本/向量/混合检索及来源和版本证据 |
| 集成接口 | C++20 库、CLI、可信本机 SPARQL HTTP 工作台、Python/Java SDK；Node.js/TypeScript 源码 SDK 预览 |

正式发行 v0.14.0 的部分功能（限文档所述范围）：[显式暂存写入](docs/http.md#staged-sparql-update-sessions-opt-in-loopback)
不支持读取暂存数据；[有界个性化 PageRank](docs/http.md#optional-authenticated-personalized-rank)
经认证的数字回环 HTTP 或显式验证的 HTTPS 提供 Python、Node.js、Java 接入；
[日期时间 SHACL 约束](docs/shacl.md#numeric-and-calendar-ranges)，以及
[关联 EXISTS/NOT EXISTS](docs/query-language.md#minus-and-assignments)支持 BIND 组内赋值、非分组非聚合 SELECT 投影和直接 ORDER BY 表达式（v0.14.0 不支持分组或聚合投影及排序、聚合参数和 GROUP BY 表达式中的 EXISTS）。
经验证的本机 TLS 路径、有序关闭和有界审计分段仍属限定运维能力，不扩展至远程租户。

**main 未发布功能示例：** 分组/聚合 SELECT 的 [HAVING EXISTS](docs/query-language.md#minus-and-assignments)、[受限分组投影](docs/benchmarks/p1-grouped-select-exists-qualification.md)及[受限分组排序](docs/benchmarks/p1-grouped-order-exists-qualification.md)（仅含常量、分组键、可见 SELECT 别名的简单三元组/GRAPH 见证）、
[受限条件聚合](docs/query-language.md#minus-and-assignments)（可选 DISTINCT 的 COUNT/SUM IF(EXISTS/NOT EXISTS, term, term)）、[单个带别名的直接 GROUP BY EXISTS/NOT EXISTS 分组键](docs/benchmarks/p1-group-key-exists-qualification.md)（非空普通三元组、固定 IRI GRAPH，可附加简单变量键）、[单层可复用 SHACL 节点形状](docs/shacl.md#bounded-one-level-node-conformance)、Node.js 经验证的 HTTPS 新建图、可选记录写入执行超时，以及[限定磁盘游标优化](docs/benchmarks/p3-checked-cursor-interior.md)。这些功能晚于 v0.14.0 发布标签，不包含在该下载包中。通用分组投影及排序见证、其他聚合参数见证和通用含图模式的 GROUP BY 表达式仍不支持。

[能力验收及边界](docs/capability-evidence.md) · [单机验收清单](docs/single-node-readiness.md) · [版本变更日志](CHANGELOG.md)。

**部署范围：** 当前面向单机、可信本机应用。Linux 驻留内存助手是独立的可选遍历预览，
不是通用全内存 SPARQL 引擎。易失内存会话预览与稳定持久化内核相互独立。
不宣称已实现生产共享权限、分布式查询、自动故障切换或
完整 SPARQL/SHACL/RDFS/OWL 标准覆盖。

## 实测性能

以下为历史同机、特定数据与负载下的可复现实验，不代表任何查询或任何竞争产品的通用排名。[当前对照复现清单](docs/benchmarks/current-scorecard.md)明确区分待实测的新源码与历史结果。

| 场景 | 结果 | 验证报告 |
| --- | --- | --- |
| 1,000 万条独立专利引用边 | TripleBit 逻辑存储 468 MiB；Jena TDB2 1,480 MiB；Oxigraph 1,058 MiB | [对照及方法](docs/v0.2-acceptance.md#s3--single-node-comparisons) |
| 1,000 万条边的预热 2–4 跳遍历 | 原生原型 P95 0.288 → 0.105 ms（约 2.7 倍降低） | [遍历实验](docs/benchmarks/memory-traversal.md) |
| 百万条主谓词记录，三模式磁盘 JOIN | 两轮原生 P95 1.922 → 1.445、1.926 → 1.642 ms；实际读取调用减少 40.3% | [源码优化](docs/benchmarks/p2-runtime-multibgp.md) |

后两项比较 TripleBit 自身不同路径或版本，不是跨数据库比较。早期同机实验中，
Oxigraph 部分预热 HTTP 查询更快，TripleBit 持续写入及检查点长尾仍有短板。
最新原生 JOIN 改善也不等于端到端 HTTP 全面提速。
后续[合成混合负载](docs/benchmarks/p3-business-mixed-constant-range.md)精确核验 4,800 次读取和 480 笔固定版本事务，
但未发现可复现的并发提速，保留不利实验结果。[全部基准、数据集及复现方法](docs/benchmarks.md)。

## 文档中心

| 入门 | 深入使用 |
| --- | --- |
| [产品指南、安装及快速开始](docs/wiki.md#中文快速开始) | [中文 CLI 参考](docs/command-surface.zh-CN.md) · [SPARQL](docs/query-language.md) |
| [HTTP/Python](docs/http.md) · [Java SDK](sdk/java/README.md) · [Node.js SDK](sdk/javascript/README.md) | [图探索](docs/graph-exploration.md) · [SHACL](docs/shacl.md) · [检索](docs/retrieval.md) |
| [部署与恢复](docs/operations.md) | [容器源码预览](docs/container.md) · [安全说明](SECURITY.md) |
| [架构](docs/architecture.md) | [存储](docs/storage.md) · [查询引擎](docs/query-engine.md) · [快照格式](docs/snapshot-format.md) |
| [发布记录](CHANGELOG.md) | [中文路线图](docs/roadmap.zh-CN.md) · [贡献指南](CONTRIBUTING.md) |

## 项目状态

[v0.14.0](https://github.com/oeljeklaus-you/TripleBit/releases/tag/v0.14.0) 已正式发布，源码标签为 `4b7f88d`。
八个发布资产（含独立附加的两个 macOS arm64 文件）均已实际下载并核验校验值。
固定 v0.13.0 的演示仍是经过核验的历史示例；各平台验收边界详见[单机验收报告](docs/single-node-readiness.md)。可复现部署应固定发布标签并校验
实际制品，不只看 wheel 的文件名。源码独有或实验能力均在对应文档中标明。

后续源码 `d01f18f` 的[独立 Linux CI 制品验收](docs/benchmarks/p3-linux-package-d01f18f-qualification.md)
已核验实际原生归档、wheel、对应源码许可声明及已安装 doctor。
该制品是 Actions 开发产物，**并非新的正式发行版**；新版含 doctor 的 Mac 制品仍未完成独立验收。

当前源码版本的项目自有材料采用 [Apache License 2.0](LICENSE)，
第三方材料仍按各自许可，详见 [NOTICE](NOTICE) 和[第三方来源审查](docs/third-party-provenance.md)。本次变更不修改已发布的 v0.14.0 标签或制品。欢迎参考
[贡献指南](CONTRIBUTING.md)提交可复现问题，安全漏洞请按[安全说明](SECURITY.md)私下报告。

实现参考 Pingpeng Yuan, Pu Liu, Buwen Wu, Hai Jin, Wenya Zhang, and Ling Liu 的论文
[TripleBit: a Fast and Compact System for Large Scale RDF Data](https://www.vldb.org/pvldb/vol6/p517-yuan.pdf)
（PVLDB 6(7):517–528, 2013）中的 Triple Matrix 思路，存储、执行和测量为此实现自身的成果。
