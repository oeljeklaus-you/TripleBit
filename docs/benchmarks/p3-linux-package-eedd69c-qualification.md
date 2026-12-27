# Exact Linux package eedd69c qualification / Linux 精确制品 eedd69c 验收

**Local exact Linux installation/runtime qualification passed.** The reviewed
source [`eedd69c`](https://github.com/oeljeklaus-you/TripleBit/commit/eedd69ccec58272a181658563aa405e7375c19b7),
tree `f3a418f6ea9a0aa97bbc9fbf567045891d669b58`, is a documentation-only child
of `48c2bd3d7459d48a8b2aa512b0190e60e92135f8`. Its [CI run
52095352138](https://github.com/oeljeklaus-you/TripleBit/actions/runs/52095352138)
had four ordinary successes, including release-artifacts; the Mac build was
cancelled before executing its steps. The exact runtime predecessor separately
passed five main CI jobs and [Java SDK validation](https://github.com/oeljeklaus-you/TripleBit/actions/runs/52091598599).
No all-green `eedd69c` hosted matrix or Mac installation claim. This is an
unreleased CI artifact, not a new formal v0.14.0 release.

## Exact artifact and actual installation / 精确制品与实际安装

CI artifact **17970302884**, 1,817,475-byte ZIP. The source/version manifest,
member types and exact archive allowlists, embedded/external wheel equality,
source documentation and notice bytes, 47 wheel entries and wheel `RECORD`
were independently checked. The tar has nine regular members; the native
ELF64 x86-64 is byte-identical to the `4950d16` binary. Comparing archive
member contents to `4950d16`, only manifest/embedded wheel differ; inside the
wheel only the Python request-validator file and `RECORD` differ. This is a
member-byte comparison, not a claim of identical archive bytes.

| Exact object / 精确对象 | SHA-256 |
| --- | --- |
| CI ZIP | `6fb77e05cb53fecb6ad12a3b0a243da997b85c9c0f5f3049f95f78939d6ac8c5` |
| Native tar | `4d317c8946e620c909e5b9a9aca44bb2fe761f1560d364d8aa1073606c6d4bc4` |
| Wheel | `4021df0f634a9c96eb2234585c4289846bfc6725b56fc8454e9741d2d61c5595` |
| Native executable | `c760ff1fa7463d8b2e9c6c8f037e9ab1a7b97ed2b4af917ddbc178eb417c0214` |
| Native manifest | `c54f127070b0a692cb5f9e4575da611e4275c01e85a735903d7f00af1c6c10a6` |
| Static artifact identity record | `0b474b481ccfb104fadc84b8f4d6d0dff843860747c2f170dfa3ee8e9fe3c6ba` |
| Actual install identity record | `b8c1d9c1abb99a209aa4354cbff3445e7aeedd78ad16cf0dbf494e4c862ced7f` |

The first isolated local stage installed the exact wheel offline, using a
fresh Python virtual environment without external dependency downloads. It
verified native dependency presence, all **40 installed package members**,
package metadata/notices except the installation-rewritten `RECORD`,
installed entrypoint and import origin. No native runtime workload or
service started during this stage. The separate actual runtime stage used
that exact installation and rechecked its identity; no source Python package
was imported instead of the installed wheel.

## Actual runtime, upgrade and rollback / 实际运行、升级及回滚

The original official v0.14.0 artifact (`4b7f88dbe75af122e3491b1eb15a2daa6ca31e60`)
was a separate, already independently verified baseline: native SHA-256
`3385d91868304db7db69b663298bdef9849870f282ad86cc849e56988db77b1e`,
tar `e7b902677b38a0cb06711cdc09e6327645deb92da2499f536e2dde9e019e6721`,
42-member wheel `80ef6e073418741de9b217165c38e7658cd4fa104190a90efe46d1524f7d6b74`.
Archive/metadata/RECORD were rechecked without changing that historic package.

| Actual control / 实际对照 | Outcome / 结果 |
| --- | --- |
| Original official → exact installed candidate | A receipt-free original two-row/two-graph, version-pinned archive restored into a separate candidate catalog: exactly two rows, zero receipts. |
| 24 framing refusals | All HTTP 411, strict existing bounded refusal contract, catalog version and whole byte inventory unchanged; all eight refused recorded IDs absent. |
| 13 ordinary HTTP controls | 11×200, 2×204. Fresh valid recorded write and Graph Store write yield four exact RDF rows and one receipt (inserted 1/deleted 0). |
| Verified backup and independent restore | Four exact RDF rows and original receipt restored, all eight refused IDs absent; independent restored version; original source and archive unchanged. |
| Backup-based original rollback | Restore the original official archive with official CLI to an independent catalog: two exact rows; then successful write and three exact verified rows. Original official live/archive and candidate live/archive unchanged. |

All 37 actual HTTP requests and **51 native calls** completed their prescribed
checks (candidate 36, official 15, every native exit 0). Pre/post-refusal full
catalog inventories were byte-identical, SHA-256
`bc87dfe65f4b9512df57a3974f7d9d44ae488383ce6bfc05df85abdd8c0a92db`.
The original official runtime did **not** execute malformed requests. The
upgrade/rollback demonstrates a tiny receipt-free old cut; it does not prove
receipt-bearing old migration, opening candidate bytes with an old binary,
production in-place downgrade, or generic compatibility. Runtime result
SHA-256 `6ac0be3ba252bff7f7c0c9af651ffa32585b57d3e85d81ce21c518a8c7f8ecd5`.

## Actual guards / 实际保护阈值

Both stages exited 0 with no resource-guard event. The original 300 s wall,
CPU4, 4 GiB address-space, 1 GiB sampled RSS, ≥5 GiB workspace and ≥2 GiB temp
limits remained, with stricter per-file/private-logical limits 60,000,000 B
(install) and 20,000,000 B (runtime). Sampled peak RSS/private logical:
116,342,784/17,907,349 B install; 45,780,992/48,894 B runtime. Minimum
workspace/temp free: 6,095,872,000/5,224,284,160 B install;
6,096,035,840/5,224,284,160 B runtime. Not instantaneous peak guarantees.
Actual installation evidence manifest (1,069 entries) SHA-256
`abe9570fabdcc04d83b77b547e6e910fa5bc142dcd18e26faf40cf4e1ca7f496`; runtime
manifest (44 entries) SHA-256
`42e4db69c26b5facfbde7615167074c76a24a4ccafc1de4f66a5692ca7d4c75e`.

## 中文摘要

精确 `eedd69c` 为 `48c2bd3` 的纯文档后续提交，所验 CI 制品 17970302884，ZIP
1,817,475 B。独立静态核对 47 个 wheel 成员及原始 RECORD，实际离线安装核对 40 个
包文件、安装后元数据/许可（安装改写的 RECORD 除外）、原生二进制和入口。运行阶段
使用同一实际安装，不以源码替代。正式 v0.14.0 原制品另行固定校验，不改变历史资产。

原正式版无回执的独立 2 条 RDF 备份升级恢复后仍准确 2 条、0 回执。候选实测 24 次
异常 HTTP 拒绝及 13 次正常操作（11 次 200、2 次 204），拒绝时目录文件及版本不变、
8 个标识均不存在；合法增量操作后 4 条 RDF、1 个回执并准确备份恢复。原版独立归档
回滚恢复 2 条并成功写至 3 条，不是在旧版直接打开候选目录，也未重复旧版异常请求。
51 次原生调用（候选 36、正式版 15）均退出 0；两阶段资源保护未触发。

此为精确 Linux CI 制品的本机功能验收。`eedd69c` 托管矩阵为 4/5（Mac 尚未运行步骤
即取消），运行时前一提交 `48c2bd3` 独立通过 5 项主分支 CI 与 Java SDK 验证。此次不
宣称 Mac/全平台、新正式发行、带旧回执迁移、原地降级、生产安全或性能验收。
