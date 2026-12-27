# Linux package 4df89fb qualification / 4df89fb Linux 制品验收

The independent installed-artifact gate passed for the **unreleased**
Linux x86-64 CI candidate `4df89fbef7ac689de9de2afce3d9224aa4b9f6a8`,
tree `cc035a902e9f4d5e96a06bcb668766704d7d1b79`. The qualification host was
Debian 13 x86-64, glibc 2.41, Python 3.12.16. The artifact manifests report
Ubuntu GCC 13.3.0, glibc 2.39, GNU ld 2.42, OpenSSL 3.0.13 and PCRE2 10.42.
This extends the [6f2ab9a installed evidence](p3-linux-package-6f2ab9a-qualification.md)
with focused public-CLI active-WAL verification and cross-version CRC
compatibility, not certification of a later artifact.

本次验收对象为 **未正式发布** 的 `4df89fb` Linux x86-64 托管 CI 制品，
在 Debian 13 / glibc 2.41 / Python 3.12.16 单台主机上实际安装。
构建工具链由制品清单报告。新增活动 WAL 语义、备份和跨版本 CRC 核验，
不将本次结论自动延伸到后续 CI 制品。

## Exact artifacts / 精确制品

The successful [release-artifacts job 160987733117 of CI run 52065399294](https://github.com/oeljeklaus-you/TripleBit/actions/runs/52065399294/job/160987733117)
produced artifact **17958211827**, ZIP size **1,817,467 bytes**, SHA-256
`2833c57ee0669fb029e7fa57ffcc9166dbce3b45f7be267d2bd75f5e36fa07b4`.
The original formal v0.14.0 input A, checksum list and package bytes were
reverified, rather than rebuilt or relabelled.

上述为成功的制品 Job/运行/制品 ID 及外层 ZIP 大小与摘要。A 为正式
v0.14.0 原始制品，核对原始校验清单及字节，不重新构建或更改正式资产。

| Identity / 标识 | A: official v0.14.0 / 正式版本 | B: unreleased CI / 候选制品 |
| --- | --- | --- |
| Source / 源码 | `4b7f88dbe75af122e3491b1eb15a2daa6ca31e60` | `4df89fbef7ac689de9de2afce3d9224aa4b9f6a8` |
| Archive SHA-256 | `e7b902677b38a0cb06711cdc09e6327645deb92da2499f536e2dde9e019e6721` | `131c4bd65ece2a44191e10d173be10d312083697e9f80910327a247c3af95a5d` |
| Wheel SHA-256 | `80ef6e073418741de9b217165c38e7658cd4fa104190a90efe46d1524f7d6b74` | `f33efa6fd89fdd3991493d48a58428ffbd5f1f7b29977116e4832f729673ffc8` |
| CLI SHA-256 | `3385d91868304db7db69b663298bdef9849870f282ad86cc849e56988db77b1e` | `c760ff1fa7463d8b2e9c6c8f037e9ab1a7b97ed2b4af917ddbc178eb417c0214` |
| Archive / wheel members / 成员数 | 7 / 42 | 9 / 47 |

## Ten actual installed stages / 十个实际安装阶段

All ten stages exited zero, including preparation. Both A/B wheels were
installed offline in separate fresh virtual environments without
dependencies. Absolute artifact-path, size and digest preflight succeeded
from an alternate directory before installation; the historical earlier
package setup failures remain documented with their original evidence.

十项实际阶段均退出 0，包括准备阶段。两套独立虚拟环境离线安装，
未安装额外依赖；制品绝对路径、大小和 SHA-256 已从独立工作目录先行核对，
历史制品准备失败的记录仍保留。

| Stage / 阶段 | Verified result / 实际核对 |
| --- | --- |
| Prepare / 安装 | ZIP/archive member allowlists, manifest/source/docs/notices, wheel RECORD and installed source bytes, resolved dynamic dependencies; twice-generated identical distribution SBOMs and pinned SPDX 2.3 schema validation. |
| Live WAL / 活动 WAL | Exact writer-generated two-segment WAL, valid-CRC duplicate/absent edits, independently modeled 900-key spilled overlay, exact version-pinned count (including 128 MiB address-space control); 20 counted semantic/corruption refusals, separate stale/unpinned controls, unaffected other graph, four exact backup/restore arms and eight no-clobber checks. Oversized valid-CRC WAL compatibility path and corrupted checksum refusal also passed; source/archive/restore invariants retained. |
| Cross-version CRC / 跨版本 CRC | Original A and exact B public CLI round-trip Unicode and cross-version WAL/checkpoint writes, four exact final RDF rows, active base and WAL checksum corruption rejected on both. This is not evidence that the installed binaries use different CRC algorithms despite the fixture's historical scalar/sliced label. |
| Headers / 请求头 | Actual local HTTP and certificate-verified HTTPS; 22 malformed/ambiguous mutation IDs absent, exact HEAD/receipt inventory and pinned bulk controls. |
| Membership / 执行租约 | Terminal/admission controls, real concurrent inspection refusal, peer disconnect and fresh exact native read; role/pin/HEAD/receipts unchanged and native inspection children reaped. |
| Upgrade/rollback / 升级回滚 | Exact original A backup cut (3 RDF triples, 1 receipt) restored into B; B later cut (4 triples, 2 receipts) restored exactly; original A restored its own earlier cut and remained writable on a new write. Source/backup invariants retained; not in-place downgrade. |
| Operator / 运维 | Scope, graph, SHACL, audit, append/replay and backup/restore controls; exact startup capacity serves and lower capacity refuses unchanged. Restored receipt count 1,070/4,096, first write 1,071/4,096, replay unchanged. |
| Fenced receipts / 版本栅栏 | Ordinary and bounded modes each verify four restart receipts, retained replay and omitted rejects; exact unchanged HEAD/RDF. |
| Busy / 拒绝语义 | Authenticated drain/immediate fallback both typed 503, exact body/version/retry/framing and `Cache-Control: no-store`; no handler/native dispatch, unchanged HEAD/receipt usage, both IDs absent. |
| Bulk / 批量导出 | Real installed Python verified bulk 48,000 exact rows, 37,008,007 bytes, SHA-256 `c3a3db05031fafbe736d55ed0b9286c9e2294d85d5b82b31859ac208f37024ed`; ordinary 413 and pinned HEAD unchanged. |

Exact installed identity SHA-256
`906b7743a94eddaa50c994cf9b781d8a758fd961eca15814c9f71a3d4844669c`.
Distribution inventory SHA-256
`5e83cc5ff3434162266554866220f3b0e0d28759c7cd786027dcbccf1862d732`
and SPDX SHA-256
`585d3407be82ca0db45d0d868295e6ad58f1dea3584ba993507938e34bdf5736`
matched across the two generations; this is distribution inventory, not
independent build attestation or legal clearance. Final evidence checksum
manifest SHA-256 `ce2d33403c787d509ecb2f92bc9157c308534ed6d981c65049b5de48766a4ed8`
contains 26 independently reverified entries.

上述标识及摘要固定两次独立分发清单、实际安装标识和 26 项已复核证据。
安装测试未调用私有注入钩子；仅依据现有公开 CLI 执行 WAL 语义、CRC、
精确备份/还原和拒绝验证，不主张该安装测试重现验证中途基文件替换的
确定性竞争场景。过往 IRI 和 AVG 专项用例本次未重复执行，
其旧制品证据不计入本次通过项。

## Separate hosted checks / 独立托管检查

For the same exact run, hosted release-artifacts step 15 (installed release
wheel with and without the RDF extra) and step 20 (artifact upload) completed
successfully. The exact workflow selects the distribution wheel with
isolated Python and pins RDFLib 7.1.4/pyparsing 3.2.3 for the optional
profile. These are hosted checks, not a local optional-profile rerun.
The exact Ubuntu and macOS CTest steps and sanitizer make-test step also
reported success when checked; this is separate native source-test evidence,
including the engine's deterministic replacement-hook regression, not a
hook run in this installed package. Both platform build jobs were still
in progress at that observation.

同一托管运行的第 15 步（有/无 RDF extra 安装验证）及第 20 步（制品上传）
成功；可选配置使用固定 RDFLib 7.1.4 与 pyparsing 3.2.3，本地没有重新运行
该配置。检查时 Ubuntu/macOS 的 CTest 步骤及 sanitizer make-test 步骤
已成功，属于独立源码测试证据（包括引擎确定性替换钩子回归），而非
本次安装 CLI 测试使用钩子；该时两平台整体构建 Job 尚在运行。

## Guards and limits / 资源保护及限制

Ordinary stages: 300 s, 512 MiB sampled private logical bytes and per-file
limit; bulk: 900 s, 3 GiB logical/per-file limit. All stages used 4 GiB
per-process address-space, 1 GiB sampled child-tree RSS, and opening AND
continuing workspace free ≥5 GiB and temporary free ≥2 GiB.
Actual peak sampled RSS **130,023,424 bytes**, logical **135,684,746 bytes**,
minimum workspace free **6,482,317,312 bytes**, minimum temporary free
**5,218,799,616 bytes**. All guards null, no owned group remaining reported.
These sampled measurements do not establish instantaneous peaks or latency.

普通阶段每项 300 秒，逻辑文件及单文件限制 512 MiB，批量阶段
900 秒/3 GiB；全部为每进程地址空间 4 GiB、采样子进程 RSS 1 GiB，
启动和继续时工作区≥5 GiB、临时空间≥2 GiB（含批量）。实际采样峰值
和最低可用空间如上；未触发保护或报告遗留进程组，不代表瞬时硬上限、
延迟或吞吐量指标。

The exact installed artifact is not a formal release, nor is this production,
SLA, real customer workload, distributed/HA, other Linux distributions or
cross-platform certification. Earlier installed IRI/AVG checks remain
separate evidence on their exact prior artifact. A later tools/tests/docs
revision sharing the runtime is not the same installed-package identity.

本制品未正式发布，本报告不是生产验收、真实客户负载、SLA、分布式/
高可用能力、其他 Linux 发行版或跨平台认证。之前 IRI/AVG 安装用例只
属于原精确制品证据；即使后续仅工具/测试/文档修改且运行时一致，也
不能将该结论视为后续制品的精确安装验收。
