<div align="center">

<img src="docs/assets/triplebit-mark.svg" width="92" height="92" alt="TripleBit graph mark">

# TripleBit

**紧凑、持久化的单机 RDF 图数据库**

用 SPARQL 查询关联数据、跨图追踪关系，并检索带来源和版本的证据。
采用 C++20 构建，面向内存优先的探索方向，同时保留可靠的磁盘持久化。

[快速上手](docs/wiki.md#quickstart) · [下载最新发布版](https://github.com/oeljeklaus-you/TripleBit/releases/latest) · [产品文档](docs/wiki.md#中文快速开始) · [性能基准](docs/benchmarks.md) · [English](README.md)

</div>

## 为什么选择 TripleBit？

关联关系往往是数据中最有价值的部分。TripleBit 让你在自己的机器上管理 RDF
数据、通过标准查询理解关系，并从经过核验的备份恢复数据。

| 紧凑存储 | 数据可靠 | 证据可追溯 |
| --- | --- | --- |
| 压缩词典、三元组索引，符合条件的查询支持有界磁盘执行。 | 托管原子事务、WAL 恢复、快照校验及备份恢复。 | 命名图、有界多跳路径、限定范围的 SHACL、带来源与版本的文本/向量/混合检索。 |

## 适用场景

- **供应链溯源**：关联客户订单、发货批次、集装箱、供应商和发票证据。[体验五分钟合成数据示例](examples/supply-chain/README.md)。
- **知识图谱**：整合多个来源的 RDF 数据，跨命名图查询，并使用限定范围的规则检查数据质量。
- **本地 AI 与研究应用**：检索经过版本校验的文档证据及原始 RDF 边，为下游应用探索关联事实，无需内置大模型服务。

正式 v0.14.0 Linux 预编译 CLI 与同一源码版本的只读示例，无需编译即可追踪 **两张客户订单中的 140 件已装载货物**。
当前源码扩展版还演示带约束的写入和恢复。全部演示数据均为虚构，不涉及真实客户资料。

## 快速上手

### 安装

下载[正式发行 v0.14.0](https://github.com/oeljeklaus-you/TripleBit/releases/tag/v0.14.0)：

| 平台 | 安装方式 |
| --- | --- |
| 与 Ubuntu 24.04 构建版兼容的 Linux x86-64 | [原生 CLI 与 Python wheel](docs/operations.md#install-and-start)，独立可选驻留内存预览、Java JAR/POM |
| macOS arm64 | [原生 CLI 与内嵌 wheel](docs/macos-package.md#install-the-published-v0140-macos-arm64-package)，实际验收 macOS 26.7.3，链接最低 26.7，未经 Developer ID 签名或公证 |
| 其他环境 | 从同一标签源码构建，使用 C++20 编译器、GNU Make 和文档依赖；不宣称 Intel Mac、旧版 macOS 或 Windows 二进制支持 |

安装前核对配套校验文件和清单。[可选只读 doctor](docs/doctor.md) 是尚未发布的打包功能，**不包含在 v0.14.0 下载包中**。源码构建：

```sh
make -j4 all test
```

### 创建数据库并查询

在源码目录执行；如使用已解压的发布包，请将 `build/triplebit` 换成 `bin/triplebit`。

```sh
demo_dir=$(mktemp -d)
db="$demo_dir/db"
build/triplebit dataset-create "$db"
printf '%s\n' 'INSERT DATA {
  <urn:alice> <urn:knows> <urn:bob> .
  <urn:bob> <urn:knows> <urn:carol> .
}' | build/triplebit dataset-update "$db" -
printf '%s\n' 'SELECT ?person WHERE {
  <urn:alice> <urn:knows> ?friend .
  ?friend <urn:knows> ?person .
}' | build/triplebit dataset-query "$db" -
```

预期结果：`<urn:carol>`。

接下来可体验[托管库、HTTP 和 SDK](docs/wiki.md#quickstart)，或运行
[免编译供应链溯源示例](examples/supply-chain/README.md#no-compiler-published-v0140-query-only-walkthrough)。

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

**部署范围：** 当前面向单机、可信本机应用。Linux 驻留内存助手是独立的可选预览，
不是通用全内存 SPARQL 引擎。不宣称已实现生产共享权限、分布式查询、自动故障切换或
完整 SPARQL/SHACL/RDFS/OWL 标准覆盖。

## 实测性能

以下为同机、特定数据与负载下的可复现实验，不代表任何查询或任何竞争产品的通用排名。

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

当前源码版本的项目自有材料采用 [Apache License 2.0](LICENSE)，
第三方材料仍按各自许可，详见 [NOTICE](NOTICE) 和[第三方来源审查](docs/third-party-provenance.md)。本次变更不修改已发布的 v0.14.0 标签或制品。欢迎参考
[贡献指南](CONTRIBUTING.md)提交可复现问题，安全漏洞请按[安全说明](SECURITY.md)私下报告。

实现参考 Pingpeng Yuan, Pu Liu, Buwen Wu, Hai Jin, Wenya Zhang, and Ling Liu 的论文
[TripleBit: a Fast and Compact System for Large Scale RDF Data](https://www.vldb.org/pvldb/vol6/p517-yuan.pdf)
（PVLDB 6(7):517–528, 2013）中的 Triple Matrix 思路，存储、执行和测量为此实现自身的成果。
