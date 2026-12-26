# 中文文档

**TripleBit · 紧凑、持久化的单机 RDF 图数据库**

[English Home](Home) · [下载最新发布版](https://github.com/oeljeklaus-you/TripleBit/releases/latest)

## 快速入门

| 任务 | 入口 |
| --- | --- |
| 安装、建库、运行第一个查询 | [Getting started](Getting-Started) · [中文命令清单](https://github.com/oeljeklaus-you/TripleBit/blob/v0.14.0/docs/command-surface.zh-CN.md) |
| 体验供应链溯源（虚构数据） | [五分钟示例](https://github.com/oeljeklaus-you/TripleBit/tree/main/examples/supply-chain) |
| 对接 HTTP、Python、Java、Node.js | [API & SDK](Integrations) |
| 数据校验、备份、恢复 | [Operations](Operations) |
| 了解核心引擎与性能 | [Architecture](Architecture) · [Performance](Performance) |
| 了解当前范围及规划 | [中文 README](https://github.com/oeljeklaus-you/TripleBit/blob/main/README.zh-CN.md) · [路线图](https://github.com/oeljeklaus-you/TripleBit/blob/main/docs/roadmap.zh-CN.md) |

安装示例固定在正式发行且已核验的 v0.14.0。使用更新发布版时，各制品、校验文件及
安装目录需使用同一版本；源码开发可能包含更新功能。
Linux x86-64 需核对 Ubuntu 24.04 构建版的运行依赖及制品校验；
macOS arm64 使用独立公开归档和校验文件（实测 26.7.3，链接最低 26.7，未经 Developer ID 签名或公证），不宣称 Intel 或旧版 macOS 支持。HTTP 默认本机只读，驻留内存探索是独立可选预览。

TripleBit 当前不宣称生产多用户共享权限、分布式高可用或完整推理标准支持。
当前开发源码的项目自有材料采用 [Apache License 2.0](https://github.com/oeljeklaus-you/TripleBit/blob/main/LICENSE)，第三方条款参见 [NOTICE](https://github.com/oeljeklaus-you/TripleBit/blob/main/NOTICE)。此前 v0.14.0 标签和制品不变。
