# Linux package 6f2ab9a qualification / 6f2ab9a Linux 制品验收

The independent installed-artifact gate passed for **unreleased** CI
candidate `6f2ab9a7483de2f749cf4e730df4cfab0060d9d7`, tree
`b222849986811444a6d794254a61d0aeb4abf7e2`. It extends the
[ea24dd4 installed qualification](p3-linux-package-ea24dd4-qualification.md)
with a targeted IRI/URI percent-escape regression. The host was Debian 13
Linux x86-64, glibc 2.41, Python 3.12.16. Both artifact manifests report
Ubuntu GCC 13.3.0, glibc 2.39, GNU ld 2.42, OpenSSL 3.0.13 and PCRE2 10.42.
Installation and tests ran on this one host, not on all Linux platforms.

本次验收对象为 **未正式发布** 的 `6f2ab9a` 托管 CI Linux x86-64 制品，
在 Debian 13 / glibc 2.41 / Python 3.12.16 的单台主机上实际安装并验证，
新增 IRI/URI 百分号转义回归；构建工具链由制品清单报告，非跨发行版认证。

## Exact artifacts / 精确制品

The successful [release-artifacts job 160966692655 of CI run 52058779047](https://github.com/oeljeklaus-you/TripleBit/actions/runs/52058779047/job/160966692655)
produced Linux artifact **17955941422**, ZIP size **1,816,607 bytes**,
SHA-256 `2962156d65356e95ffda97f03dcdd1bc724213167485cc334ea27f8ecbadd54c`.
The historical A input was the exact official v0.14.0 archive from
`4b7f88d`, with its original checksum list and package bytes reverified;
it was not rebuilt or relabelled.

Linux CI 制品 ID、运行 ID、大小和外层 SHA-256 如上。A 为正式 v0.14.0
原始制品，仅作为升级和回滚基准，再次核对原始校验文件及字节；B 为候选，
无重新构建或替换现有正式发布资产。

| Identity / 标识 | A: official v0.14.0 / 正式版本 | B: unreleased CI / 候选制品 |
| --- | --- | --- |
| Source / 源码 | `4b7f88dbe75af122e3491b1eb15a2daa6ca31e60` | `6f2ab9a7483de2f749cf4e730df4cfab0060d9d7` |
| Archive SHA-256 | `e7b902677b38a0cb06711cdc09e6327645deb92da2499f536e2dde9e019e6721` | `57f687d96683e9e1c4aaa42f86a11ef7763780cd5b29a2f85374054a07563904` |
| Wheel SHA-256 | `80ef6e073418741de9b217165c38e7658cd4fa104190a90efe46d1524f7d6b74` | `fc3c43200224084d9273f0c339c343c07bf71082878a7749a1cb487a69fd40d0` |
| CLI SHA-256 | `3385d91868304db7db69b663298bdef9849870f282ad86cc849e56988db77b1e` | `b0c0132e6a121435d5924bec2388b9bd5e7973a9e2f9f3968924b55e9b2c2e46` |
| Archive / wheel members / 成员数 | 7 / 42 | 9 / 47 |

## Eleven actual stages / 十一个实际阶段

All eleven installed qualification stages exited zero. Both A/B wheels
were installed offline into new isolated virtual environments without
dependencies. The original native artifacts and installed wheel imports
were exercised; repository Python implementation imports were not used
for the focused installed tests.

十一项阶段均实际完成且退出码为零。A/B 使用独立虚拟环境离线安装，
不安装额外依赖；验证使用实际制品的原生程序和已安装 wheel，
针对性测试不从源码仓库导入 Python 实现。

| Stage / 阶段 | Verified result / 实际核对结果 |
| --- | --- |
| Prepare / 安装 | ZIP/archive member allowlists, manifest, source/docs/notices, wheel RECORD and installed package bytes; dynamic dependencies resolved; two byte-identical distribution SBOM pairs, pinned official SPDX 2.3 schema validation. |
| Headers / 请求头 | Actual local HTTP and certificate-verified HTTPS reject 22 malformed/ambiguous Host/Origin mutation requests, all 22 mutation IDs absent, HEAD and receipts unchanged; valid and anonymous/pinned-bulk controls passed. |
| Membership / 执行租约 | Terminal success/error followed by fresh successful read; real overlapping inspection refusal, peer disconnect cleanup, exact fresh native read; role/pin/HEAD/receipt inventory unchanged and native inspection children reaped. |
| IRI/URI | 20 typed rows × eager/disk/real managed HTTP = **60 exact**; snapshot and catalog unchanged; isolated installed wheel imports confirmed. See [string-to-IRI qualification](p1-iri-percent-lexical-qualification.md). |
| Native AVG | 25 independent strict cases × eager/disk = 50 exact results. |
| Managed AVG | 25 JSON + 25 Python SDK TSV queries, with reuse disabled/enabled = 100 exact results; HEAD unchanged. |
| A → B → A | Original A backup cut (3 RDF triples, 1 receipt) restored exactly into B. B later cut (4 triples, 2 receipts) verified/restored. A independently restored original A backup (3 triples) and remained writable (4 after its new write). Source/backup inventories unchanged. |
| Operator / 运维 | Exact bound append, permissions, graph/SHACL operations, audit, write/replay/backup/restore controls; startup headroom exact capacity serves, lower capacity refuses unchanged; receipt restore 1,070/4,096 → first write 1,071/4,096, replay unchanged. |
| Fenced writes / 版本栅栏 | Both bounded and ordinary modes, four restart receipts each; retained replay and omitted rejects, HEAD and RDF unchanged. |
| Busy refusal / 拒绝语义 | Authenticated drain and immediate fallback both exact 503, typed body/API version/retry/length/close, `Cache-Control: no-store`; no handler/native dispatch, byte-identical HEAD, unchanged receipt usage and both IDs absent. |
| Bulk / 批量导出 | Real installed Python verified bulk **48,000 exact rows**, **37,008,007 bytes**, SHA-256 `c3a3db05031fafbe736d55ed0b9286c9e2294d85d5b82b31859ac208f37024ed`; ordinary 413 and unchanged pinned HEAD. |

Two independently generated distribution sidecars matched byte-for-byte:
inventory SHA-256 `034434a84d00bcf2721487ce883cf208923b63cc94af0842d23b73d906446482`
and SPDX SHA-256 `a4bc29f6acc76ad88a8a6b11e10941c6c0dd533d7d6ff881ae30ba2aba3f50a0`.
They describe distributed files, not independent build attestation, all host
dependencies, or legal clearance. Exact installed identities SHA-256
`18959c98c9257594446b86dab715d929c7fbfee99f03d6f6a14e58c9e4fca1e7`.
The final evidence checksum list (28 entries) SHA-256 is
`718fd14deb58d2366d630362b3bb642fb7adfd49689928073e859ae62e5143a9`;
all entries were reverified.

两次分发清单生成结果完全一致，并通过指定 SPDX 2.3 Schema 核对；上列
SHA-256 分别固定清单、安装标识和 28 项最终证据。清单不代表独立构建证明、
所有宿主系统依赖或法律审查结论。升级/回滚是原备份还原测试，不是原地降级，
批量导出统计为内容核对而非吞吐量测试。

## Guards and adverse setup / 资源保护与初始准备失败

The first package preparation attempt exited 1 before installation: the
artifact argument was relative while the stage launched from its private
scratch directory. The archive had already passed static verification;
no package was installed and no test workload ran during that failed
attempt. The fresh successor used the same exact artifact with absolute-path,
size and SHA-256 preflight, and kept the original failure record. No resource
limit was relaxed. This is a setup failure, not an installed correctness
failure.

Each ordinary stage: 300 s, 512 MiB sampled private logical files and
per-file limit, 4 GiB per-process address-space limit, 1 GiB sampled
aggregate RSS. Bulk: 900 s, 3 GiB logical/per-file limit, same address-space
and RSS limits. Opening **and continuing** workspace free ≥5 GiB and
temporary free ≥2 GiB for every stage including bulk. Across all 11
successful stage guards, sampled peak RSS **120,147,968 bytes**, sampled
private logical bytes **150,628,007**, minimum workspace free
**6,977,605,632**, minimum temporary free **5,218,824,192**. All guard
outcomes were null, with no owned descendant/group remaining reported.
These sampled measurements are not hard instantaneous peaks.

首次准备因工作目录改变而导致相对路径指向错误，在安装前退出 1；
制品本身已通过静态校验，首次未执行安装或测试。后续新隔离环境增加
绝对路径、大小和 SHA-256 前置校验，沿用同一份制品及资源限制，
保留首次失败；并非安装后功能错误。普通阶段每项 300 秒、逻辑文件及
单文件限制 512 MiB，批量阶段 900 秒、3 GiB；均为每进程地址空间
4 GiB、采样子进程 RSS 1 GiB。全部阶段（包含批量）启动和继续时均保持
工作区至少 5 GiB、临时空间至少 2 GiB。实际峰值/最低可用空间如上，
无资源保护触发、未报告遗留子进程或进程组；采样峰值不是瞬时硬上限。

## Separate hosted installed RDF profile / 独立托管 RDF 安装验证

For this exact source/run, the release-artifacts job 160966692655 step 15
(**Verify installed release wheel with and without the RDF extra**) succeeded;
artifact upload step 20 also succeeded. The pinned workflow selects the
distribution wheel, uses isolated Python `-I` execution with both bare and
RDF-extra profiles, and pins RDFLib 7.1.4 and pyparsing 3.2.3 for the latter.
That workflow also runs the installed operator workflow, normal and bounded
64-receipt HTTP crash checks, mixed crash smoke checks (single/multigraph),
and fenced recovery. This is the hosted verification of the same distribution
wheel; it is not a local rerun or an assertion that other parser versions or
every RDF behavior were tested.

同一源码及运行的托管制品 Job 第 15 步（有/无 RDF extra 的安装验证）及
第 20 步（制品上传）均成功。该工作流选择分发 wheel，以 Python `-I`
执行默认及 RDF extra 配置；后者固定 RDFLib 7.1.4 / pyparsing 3.2.3，
另包含已安装运维、普通/有界各 64 回执的 HTTP 崩溃测试、单图/多图混合崩溃
冒烟及栅栏恢复。此为独立托管验证，不是本次本地重复，也不代表其他解析器版本
或所有 RDF 功能均已验收。

## Limits / 限制

Only this exact Linux CI package and the historical formal A input were
qualified. The candidate is **not a formal release**. The optional installed
RDF dependency profile was not rerun locally; the separate hosted success is
identified above. No marketing SLA, throughput, real
customer workload, distributed/HA behavior, legal clearance, or macOS/Windows
qualification is established by this test.

仅验证上述确切 Linux CI 制品及历史正式 A 端；候选 **未正式发布**。
本次未在本地重新执行可选 RDF 依赖配置，独立托管验证结果见上。不能据此推定生产 SLA、吞吐量、真实客户负载、分布式/高可用能力、
法律审查通过或 macOS/Windows 等其他平台验收。
