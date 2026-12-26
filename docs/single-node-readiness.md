# Single-node v0.14.0 release readiness / 单机发行版验收状态

This is a readiness checklist for trusted-local single-node deployment,
not production certification.

## Published release — 2026-12-26

[v0.14.0](https://github.com/oeljeklaus-you/TripleBit/releases/tag/v0.14.0)
is public at source
[`4b7f88d`](https://github.com/oeljeklaus-you/TripleBit/commit/4b7f88dbe75af122e3491b1eb15a2daa6ca31e60).
All eight release assets were independently downloaded and checksum-verified.

| Distribution | Exact scope |
| --- | --- |
| Linux x86-64 | Original six assets: native CLI, separate resident preview, Python wheel, Java JAR and POM, and `SHA256SUMS` (file SHA-256 `cde74a0c719e10042f004b33164a54f2a07c8ef63191595960a986bd4793420b`), unchanged by Mac attachment. Ubuntu 24.04-compatible build; verify runtime dependencies. |
| macOS arm64 | Two separate assets built from the same release source by packager `7c61c5d`: `TripleBit-0.14.0-macos-arm64.tar.gz` SHA-256 `5e2e49c614ad82f46ac294bd94bfb9a8cd0e6a3da5d992d961b231d278cfd15c`; `SHA256SUMS.macos-arm64` file SHA-256 `2bf7a63e3f0944f698c4a9d05cc46b806bfdaa41db69ea36bacd2b8f1f210e8c`. Hosted qualification on actual arm64 macOS 26.7.3, declared linker minimum 26.7. No older macOS, Intel, Developer ID signature, notarization or Windows support claim. |

Use the [installation guide](operations.md#install-and-start) and
[macOS instructions](macos-package.md#install-the-published-v0140-macos-arm64-package).
The separate earlier native Mac 26.3.1 candidate below is not the official
download. Post-release main features (Node HTTPS graph creation, grouped
HAVING EXISTS, [restricted grouped SELECT projection](benchmarks/p1-grouped-select-exists-qualification.md) and [ordering](benchmarks/p1-grouped-order-exists-qualification.md), [conditional aggregate witnesses](benchmarks/p1-conditional-aggregate-exists-qualification.md), [one direct aliased GROUP BY witness](benchmarks/p1-group-key-exists-qualification.md), recorded-write execution timeout, and [checked disk cursor interior probes](benchmarks/p3-checked-cursor-interior.md)) are not in this tag.

The next deployment gates are exact target-host installation and upgrade,
representative application pilot and license/provenance review. Publication
does not certify the application's latency, security or recovery objectives.

## Historical assessment before publication

At source [`0976c1b`](https://github.com/oeljeklaus-you/TripleBit/commit/0976c1b05ce0f1ea60aed2c31e12944be1f3642f),
product code was unchanged from `0b95865`; intervening commits recorded
measurements and synchronized a test fixture. At that time v0.13.0
(`81879f0`) was the latest published distribution and v0.14.0 was a
source candidate. This is retained as dated evidence, not current status.

## Historical pre-publication evidence update — 2026-12-26

At exact source [`652dab1`](https://github.com/oeljeklaus-you/TripleBit/commit/652dab171995acfd53bbebaea4b01ce77efbc12d):

- **Hosted source tests:** [CI run 51862089888](https://github.com/oeljeklaus-you/TripleBit/actions/runs/51862089888) finished all five jobs successfully, including Linux/macOS same-shipment witness tests. This supersedes the *pending hosted test* status below; it does not erase the earlier macOS HTTP 503 failure or establish an installed-platform support matrix.
- **Ubuntu candidate artifact:** the earlier [`6fd85ce` workflow artifact](https://github.com/oeljeklaus-you/TripleBit/actions/runs/51814465195/artifacts/17859664284) (Ubuntu 24.04 x86-64, GCC 13.3, glibc 2.39) was downloaded and independently verified, including the embedded wheel. Outer ZIP SHA-256 `b5c5c29357f7dd47816031e43bbb8b9c85a22693366cb4a898307e478025b834`; inner archive `1175c1a1d25ceda27a7039bff69d0bac9fb1cf81dc71c0425d0494ad13632dc3`; wheel `0e5079178feba8640a0c5c23f7b644120162354a259398525a6755086c6ddeae`. Native, HTTP service and SDK product source are unchanged since that revision; later commits add pilot tooling, tests and documentation. The newer release-artifacts CI job passed, but its exact newer artifact was not independently downloaded/verified. These are dated CI candidates, not published release assets or a wider OS support claim.
- **Synthetic recovery pilot:** [`fd818fd` fixed-fixture smoke](benchmarks/p3-private-pilot-smoke.md) executed one fenced recorded write and independently verified the 2→3→2 RDF states and before-state restore. The reviewed tiny run measured restore-to-verified-ready at 1.33542 s; this is not a representative application or production RPO/RTO/SLA. A real owner-approved pilot and target-host acceptance remain missing.
- **Distribution gates at that revision:** [macOS package workflow 51862089875](https://github.com/oeljeklaus-you/TripleBit/actions/runs/51862089875) only selected a ref; there is no actual arm64 qualification artifact from that run, no Intel/older-OS support qualification, and no signed/notarized macOS package claim. Windows remains deferred. At that revision v0.13.0 was still the latest public release; v0.14.0 publication and exact asset verification were pending. The publication above supersedes this status.

The historical assessment and failures below remain evidence. Hosted source
tests were green in the stated matrix; installed-platform qualification
and publication were still separate gates at that revision. A representative
pilot and license/provenance review remain separate from publication. This update does not certify production readiness.

### Independent local macOS arm64 package — 2026-12-26

A separate [native macOS package qualification](macos-package.md) completed
on actual arm64 macOS 26.3.1, with requested linker minimum OS 26.3, Clang 21,
SDK 26.5, Python 3.13.9 and static PCRE2 10.50. Exact package source:
[`5a093f1`](https://github.com/oeljeklaus-you/TripleBit/commit/5a093f1fc09e0f0b78e31930608329e0aedb9522),
tree `70183a3ac3cc77ad84be8215c8c4263cfbd8015e`. The 1,504,921-byte
`TripleBit-0.14.0-macos-arm64.tar.gz` SHA-256 is
`ea5b63e9df59648ac054602ed242608c5137123857621c5cc016ca6c5c43af9d`;
the separate `SHA256SUMS.macos-arm64` file SHA-256 is
`bbd46f52e63af69d848e8bf72b04196d730dfaf28834988a53a9e2df19cf6159`.

- Extracted archive, independent checksum/manifest verification, offline
  wheel install, native suite and [installed operator workflow](../tests/installed_operator_workflow.py)
  passed. Receipt restore verified 1,070/4,096, first write 1,071/4,096
  and an unchanged exact replay. [Installed crash recovery](../tests/installed_http_crash_receipts.py)
  passed three actual crash rounds each in bounded and unbounded modes
  (36 acknowledged batches per mode and exact final RDF).
- Supplemental installed smoke also passed current BIND, projection,
  trailing VALUES and direct ORDER EXISTS semantics, native/HTTP rank
  parity, staged exact replay, SIGTERM service exit 0, and exact four-triple
  backup/restore. The packager's final qualification marker was observed;
  its outer shell exited 1 *after* completion due to a reserved zsh variable.
  Independent archive verification and supplemental smoke exited 0. This is
  not a claim that every shell command exited 0.

The exact package was provided as a **private candidate preview**, not
a release or Actions asset from the select-only workflow above. The later
[`aad6abc`](https://github.com/oeljeklaus-you/TripleBit/commit/aad6abcb8c8b9e4e4a8f5088587a0c6ea3034931)
changes only the changelog; no artifact is claimed for that later exact
revision. The requested 26.3 linker floor is not a test on every 26.3 patch
version; actual qualification is limited to the stated native host. No Intel
or earlier macOS support is claimed. This package is not Developer ID signed
or notarized. This candidate predates the official publication above and
its hashes remain distinct. It does not widen the official archive's OS scope.

## Verified within the stated scope

| Area | Evidence and boundary |
| --- | --- |
| Native database and CLI | Default/named RDF graphs, supported SPARQL Query/Update, managed atomic multi-graph transactions, WAL recovery, checkpoint and version-pinned backup/restore. See [capabilities](capability-evidence.md) and [operations](operations.md#qualify-a-single-node-deployment). |
| Query semantics | Correlated EXISTS/NOT EXISTS in BIND and non-grouped, non-aggregate SELECT projections and direct ORDER BY. The [projection qualification](benchmarks/p1-select-exists-qualification.md) matched 27 explicit RDF cases in each native reader; Jena matched 26, with one documented trailing-VALUES divergence. [Ordering qualification](benchmarks/p1-order-exists-qualification.md) matched 18 ordered cases in each native reader; Jena matched 16 with two documented named-active subquery ORDER/LIMIT differences. [Post-release source HAVING qualification](benchmarks/p1-having-exists-qualification.md) adds correlated group conditions for grouped/aggregate SELECT. [Post-release restricted grouped projection qualification](benchmarks/p1-grouped-select-exists-qualification.md) adds plain triple/GRAPH witnesses with constants, group keys and preceding SELECT aliases. [Post-release restricted grouped ORDER qualification](benchmarks/p1-grouped-order-exists-qualification.md) extends the same profile to direct sort keys with all SELECT aliases visible. [Post-release conditional aggregate qualification](benchmarks/p1-conditional-aggregate-exists-qualification.md) adds non-DISTINCT COUNT/SUM IF witnesses with term-only branches. [Post-release aliased GROUP BY witness qualification](benchmarks/p1-group-key-exists-qualification.md) adds one direct EXISTS/NOT EXISTS key, nonempty plain triple/fixed IRI GRAPH and optional variable keys. General grouped projection/ordering witnesses, other aggregate-argument witnesses and general graph-bearing GROUP BY expressions remain unsupported. SHACL includes a bounded calendar profile; no full SPARQL/SHACL/RDFS/OWL conformance claim. |
| Interfaces, authorization and recovery | C++/CLI, Python and Java SDKs, Node.js source preview, opt-in authenticated numeric-loopback HTTP/verified HTTPS, scoped graph credentials, bounded personalized rank, explicit staged recorded writes and recovery. Staging is volatile, with no read-your-writes or automatic replay; retain the original ID/version/body for explicit reconciliation. POSIX graceful stop, fixed-label metrics and bounded audit rollover are scoped operational features, not remote tenancy, arbitrary graph ACLs, automatic audit retention or a hard stop deadline. See [HTTP](http.md) and [operations](operations.md#qualify-a-single-node-deployment). |
| Performance | The [fictional business comparison](benchmarks/p2-current-reference-business-0b95865.md) validated 3,200 timed +64 warm results at 158,625 triples. Oxigraph had lower p50/p95 for all eight queries in both orders; the million-triple comparison stopped before timing at a chosen RSS guard, not an OOM. The [phase diagnostic](benchmarks/p3-managed-read-phases.md) validated 6,480 timed +432 warm results and rejected speculative graph-view caching. The earlier [mixed test](benchmarks/p3-business-mixed-constant-range.md) matched 4,800 reads and 480 fenced transactions but established no reproducible concurrent speedup. These are synthetic results, not an SLA. |

## Exact local package and upgrade evidence

A clean standard Linux candidate was built from `0b95865c0cde05df898c6035ef038b4acf13bc33` with the existing `tools/release.py --jobs 2`. Its native binary matched the source-qualified SHA-256 `bd8935ef2ef6497bb25b76026a5511f37d0a906a37300c839dfa7b723a10ab75`. The archive SHA-256 was `2e1aaf846142a27679dfe89651db0cde0780b9fe08f780ab35124c1fff97f4ea`; wheel SHA-256 `061b8f5b0ca31c3cbcbf58e36b78fa1027ac797cd3a98d37a5f1f9b2a1e6ec29`. These are local qualification identifiers, not download links or public-release checksums.

On Debian x86-64 (GCC 14.2, glibc 2.41, PCRE2 10.46, OpenSSL 3.5.10, Python 3.12.16), manifest and archive inventory verified, fresh offline wheel install passed, and native/HTTP typed boolean bags, rank, recorded staged replay, SIGTERM, backup/restore, standard [installed operator workflow](../tests/installed_operator_workflow.py) and bare RDF profile passed. A [synthetic upgrade/rollback rehearsal](../tests/candidate_upgrade_rollback.py) using the exact previously published v0.13.0 artifacts verified independent recovery, previous Python/Java clients, receipt-bearing archive refusal by the old binary, exact candidate replay and receipt-free rollback. The upgrade helper uses the candidate source HTTP service and the installed candidate native binary; the separate installed workflow tests the packaged wheel. This does not qualify Ubuntu, native macOS, Windows, optional RDF adapters, a newer manifest revision, or a real application.

## Earlier gates and current next steps

The first two items describe the pre-publication assessment. The exact public
distribution above has since been verified; target-host acceptance,
representative pilot and provenance review remain applicable.

1. **Hosted and installed-platform qualification.** [The earlier macOS CI](https://github.com/oeljeklaus-you/TripleBit/actions/runs/51804909094/job/160156393772) passed 50 CTest cases but failed a queue-admission fixture with HTTP 503. The [test-only synchronization](benchmarks/p1-sparql-observability-fixture-sync.md) at `0976c1b` passed six fixed-order native-backed targeted runs and the full local HTTP regression. It preserves explicit busy rejection rather than retrying it. [Hosted CI for this revision](https://github.com/oeljeklaus-you/TripleBit/actions/runs/51809400166) was not green at this assessment; the [macOS package workflow](https://github.com/oeljeklaus-you/TripleBit/actions/runs/51809400070) only selected a ref, skipping actual arm64 qualification. Recheck the exact candidate on supported Linux and native macOS, verify installed artifacts and the SDKs actually deployed. Windows qualification is deferred.
2. **Release publication (completed).** The earlier gate required an authorized owner-controlled release workflow and verification of the published tag, manifests and asset checksums. The v0.14.0 public distribution above now meets this publication gate. No local archive or green source test is a substitute for future releases' independent verification.
3. **Representative pilot.** Use the [private pilot input manifest and offline preflight](private-pilot-input.md) to prepare the inputs; it does not execute the workload or qualify the application. Obtain a sanitized dataset or schema/cardinality distribution, predicate/degree skew, representative parameterized query/write mix, result-size distribution, peak concurrency, target host RAM/disk/OS and agreed p95/error-rate/resource targets. Test an isolated disposable catalog with exact result oracles, real maintenance overlap, budget exhaustion, disk-pressure refusal, unknown-reply reconciliation and verified backup/restore. Agree and measure recovery point/time objectives (RPO/RTO: acceptable data loss and restoration time). Retain exact inputs, configurations and failures; do not exercise fault injection against a live dataset.
4. **License and provenance.** This source revision adopts [Apache License 2.0](../LICENSE) for the project’s own materials, with [NOTICE](../NOTICE) and separate third-party terms. Earlier release tags and artifacts are unchanged. Continue reviewing source/fixture provenance and distribution inventories; no third-party legal clearance or compliance certification is implied.

This gate sequence concerns single-node use. Public service security, distributed transactions, replication, automatic failover and production SLA require separately defined acceptance.

---

## 中文：单机发行版验收清单

**正式发行（2026-12-26）：** [v0.14.0](https://github.com/oeljeklaus-you/TripleBit/releases/tag/v0.14.0)
源码标签 `4b7f88d`，八个资产已实际下载并核验。Linux x86-64 原六个资产保持不变；
正式 macOS arm64 两个独立附件由打包器 `7c61c5d` 构建同一标签源码，实际验收 macOS 26.7.3，
链接最低 26.7。精确 SHA-256 见本文顶部，不宣称旧版 macOS、Intel、Developer ID 签名、公证或 Windows 支持。
[Linux 安装](operations.md#install-and-start) · [macOS 安装](macos-package.md#install-the-published-v0140-macos-arm64-package)。
下方 26.3.1 本机候选包并非公开下载。main 中后续的 Node.js HTTPS 新建图、分组 HAVING EXISTS、[受限分组 SELECT 投影](benchmarks/p1-grouped-select-exists-qualification.md)及[排序](benchmarks/p1-grouped-order-exists-qualification.md)、[受限条件聚合](benchmarks/p1-conditional-aggregate-exists-qualification.md)、记录写入执行超时及[限定磁盘游标优化](benchmarks/p3-checked-cursor-interior.md)均不包含在该发布标签中。
目标机器安装、升级、代表性试点和许可证/来源审查仍须单独验收，发布不代表生产认证。

以下早期验收基于源码 [`0976c1b`](https://github.com/oeljeklaus-you/TripleBit/commit/0976c1b05ce0f1ea60aed2c31e12944be1f3642f)，产品代码与 `0b95865` 相同，期间仅新增实测证据和测试同步修复。当时正式发布版本为 v0.13.0（`81879f0`），v0.14.0 尚为源码候选版。以下保留历史证据，不作为当前发布状态。

**2026-12-26 发布前历史更新（精确源码 [`652dab1`](https://github.com/oeljeklaus-you/TripleBit/commit/652dab171995acfd53bbebaea4b01ce77efbc12d)）：**

- **托管源码测试：** [CI 51862089888](https://github.com/oeljeklaus-you/TripleBit/actions/runs/51862089888) 的五项任务全部成功，包括 Linux/macOS 同一出运批次关联用例。下方早期 macOS HTTP 503 失败证据保留；最新源码测试全绿不等于实际安装平台矩阵已验收。
- **Ubuntu 候选包：** 早先 [`6fd85ce` CI 候选资产](https://github.com/oeljeklaus-you/TripleBit/actions/runs/51814465195/artifacts/17859664284)（Ubuntu 24.04 x86-64、GCC 13.3、glibc 2.39）已实际下载并独立核对，含内嵌 wheel；精确外层 ZIP、内层归档及 wheel SHA-256 见上文。此后原生、HTTP 服务和 SDK 产品源码不变，仅增加试点工具、测试及文档。最新 release-artifacts 任务成功，但尚未独立下载核对该次精确资产；两者均非正式发行资产，不据此扩大 OS 支持范围。
- **合成恢复试点：** [`fd818fd` 固定小数据试点](benchmarks/p3-private-pilot-smoke.md)执行一笔带原始版本约束的记录写入，独立核对 2→3→2 RDF 状态及恢复前态。复核后的微型用例测得从恢复开始到验证就绪 1.33542 秒，不代表真实业务、生产 RPO/RTO 或 SLA。仍缺经所有者批准的代表性试点及目标机器验收。
- **当时分发仍有待完成：** [macOS 包流程 51862089875](https://github.com/oeljeklaus-you/TripleBit/actions/runs/51862089875)仅选择源码引用，未产出该次 arm64 实际验收资产；不宣称 Intel、旧版系统支持或已签名/公证 macOS 包。Windows 暂缓。当时公开版本仍为 v0.13.0，v0.14.0 待正式发布和资产核对；该状态已由上方正式发行记录更新。

以下早期核查与失败记录仍保留。当时源码 CI 已全绿，平台安装及正式发布需另行验收；代表性试点、许可证及来源审查仍为独立条件，不代表生产认证。

**2026-12-26 独立本机 macOS arm64 实际候选包验收：**

在真实 arm64 macOS 26.3.1 上完成[原生 macOS 独立打包验收](macos-package.md)，
指定链接最低系统版本 26.3，Clang 21、SDK 26.5、Python 3.13.9、静态 PCRE2 10.50。
包内精确源码为 [`5a093f1`](https://github.com/oeljeklaus-you/TripleBit/commit/5a093f1fc09e0f0b78e31930608329e0aedb9522)，
Git tree `70183a3ac3cc77ad84be8215c8c4263cfbd8015e`。归档
`TripleBit-0.14.0-macos-arm64.tar.gz`（1,504,921 字节）的 SHA-256 为
`ea5b63e9df59648ac054602ed242608c5137123857621c5cc016ca6c5c43af9d`，
独立校验文件 `SHA256SUMS.macos-arm64` 的 SHA-256 为
`bbd46f52e63af69d848e8bf72b04196d730dfaf28834988a53a9e2df19cf6159`。

- 实际解包、独立核验归档与清单、离线安装 wheel、原生测试及[安装操作员工作流](../tests/installed_operator_workflow.py)通过；
  恢复回执 1,070/4,096，首次写入 1,071/4,096，精确重放不重复计数。
  [安装后故障恢复](../tests/installed_http_crash_receipts.py)在有界与非有界模式各三轮真实崩溃测试通过
  （每种模式累计 36 笔已确认批次，最终 RDF 精确一致）。
- 补充安装测试覆盖当前 BIND、投影、尾部 VALUES、直接 ORDER EXISTS、原生/HTTP PageRank
  一致性、暂存写入精确重放、SIGTERM 服务退出码 0、四条三元组备份与恢复，均通过。
  打包器已打印最终验收完成标记；外层 shell 在完成后因 zsh 保留变量退出码为 1。
  独立归档核验和补充测试均退出码 0，不宣称所有 shell 命令均退出码 0。

该精确包仅为已提供的**私有候选预览**，非公开发行资产，也并非前述仅选取源码引用的托管流程产物。
后续 [`aad6abc`](https://github.com/oeljeklaus-you/TripleBit/commit/aad6abcb8c8b9e4e4a8f5088587a0c6ea3034931)
只修改 CHANGELOG，不宣称该精确新版本已打包。26.3 是指定链接最低版本，不代表每个 26.3 小版本均已实测；
实际验收仅限所述原生机器。不宣称 Intel、旧版 macOS 支持，未做 Developer ID 签名或公证。
该独立候选包早于上方正式发行，其哈希和验收边界不得与公开包混同。

**已有功能及限定验证：**

- 原生数据库、CLI：RDF 默认图/命名图、已支持的 SPARQL 查询和更新、有管理的跨图原子事务、WAL 恢复、检查点、固定版本备份和恢复。见[能力证据](capability-evidence.md)和[运维验收](operations.md#qualify-a-single-node-deployment)。
- 查询：BIND 及非分组、非聚合 SELECT 投影支持关联 EXISTS/NOT EXISTS；[原生两个读取器各 27 个用例](benchmarks/p1-select-exists-qualification.md)与明确预期一致，Jena 26 个一致，另 1 个尾部 VALUES 差异单独记录。非分组非聚合直接 ORDER BY 也已有限验收；正式发布后 main 新增分组 HAVING EXISTS 和受限分组投影及排序（仅常量、分组键和可见 SELECT 别名的简单三元组/GRAPH 见证）；受限条件聚合支持非 DISTINCT COUNT/SUM 的 IF(EXISTS/NOT EXISTS, term, term)；[单个带别名的直接 GROUP BY EXISTS/NOT EXISTS 键](benchmarks/p1-group-key-exists-qualification.md)支持非空普通三元组、固定 IRI GRAPH 与可选普通变量键；通用分组投影及排序见证、其他聚合参数见证及通用含图模式的 GROUP BY 表达式仍不支持；SHACL 日期时间规则为限定子集，不宣称完整 SPARQL/SHACL/RDFS/OWL 一致性。
- 接口与运维：Python、Java SDK、Node.js 源码预览，认证本机 HTTP/显式验证 HTTPS、限定图权限、有界个性化 PageRank、显式暂存事务和记录写入恢复。暂存数据非持久化，不支持读己之写或自动重试；保留原始请求 ID、版本和内容供显式恢复。POSIX 有序关闭、固定标签指标、有界审计分段不代表远程租户权限、任意图 ACL、自动审计清理或硬停止期限。见 [HTTP 文档](http.md)。
- 性能：[15.86 万三元组虚构业务数据](benchmarks/p2-current-reference-business-0b95865.md)的 3,200 次计时和 64 次预热结果均准确，Oxigraph 在八个查询的两轮 P50/P95 中均更低；百万规模比较因预设 RSS 保护阈值在计时前停止，不是内存溢出。[阶段诊断](benchmarks/p3-managed-read-phases.md)的 6,480 次计时和 432 次预热均精确匹配，并否决缺乏收益证据的图视图缓存方案。此前[混合测试](benchmarks/p3-business-mixed-constant-range.md)4,800 次读取、480 笔事务准确，但无可复现的并发提速。均为合成实验，不代表生产 SLA。

**实际安装和升级证据：** 源码 `0b95865` 的标准 Linux 候选包在 Debian x86-64（glibc 2.41、GCC 14.2、Python 3.12.16）上干净构建，原生二进制、包内清单和 SHA-256 已核对（精确哈希见上文）；新建环境离线安装，通过原生/HTTP 布尔查询、PageRank、暂存事务重复提交、有序关闭、备份恢复、[安装操作员测试](../tests/installed_operator_workflow.py)和基础 RDF 测试。[与正式 v0.13.0 的合成升级/回滚](../tests/candidate_upgrade_rollback.py)验证旧版 Python/Java 接入、旧版拒绝新写入回执格式、新版精确重放、无回执备份恢复与独立写入。升级辅助脚本使用候选源码服务和已安装原生二进制，另有实际安装 wheel 的独立验证。不代表 Ubuntu、macOS、Windows、可选 RDF 适配器或真实应用通过验收；本地包未发布。

**早期验收条件及当前下一步（前两项保留历史要求，以顶部正式发行记录为准）：**

1. **托管 CI 与平台安装。** 先前 [macOS CI](https://github.com/oeljeklaus-you/TripleBit/actions/runs/51804909094/job/160156393772)通过 50 个 CTest 用例，后因 HTTP 503 队列测试失败；[测试同步修复](benchmarks/p1-sparql-observability-fixture-sync.md)在本机六次定向运行及完整 HTTP 回归通过，不取消忙碌拒绝或重试。当前[托管 CI](https://github.com/oeljeklaus-you/TripleBit/actions/runs/51809400166)在核查时尚未全绿，arm64 包实际验收跳过。完成精确版本的受支持 Linux 和原生 macOS 安装、升级及实际 SDK 验收，Windows 暂缓。
2. **正式发布（已完成）。** 早期要求精确验收并通过授权发布流程，回读 tag、资产清单及 SHA-256；顶部 v0.14.0 已完成该发布验收。未来源码推送、本机候选包及测试通过仍不等于正式发布。
3. **代表性真实业务试点。** 需要脱敏图结构/规模、按图和谓词的基数及度数偏斜、常用参数化查询/写入及返回行数分布、峰值并发、目标机器内存/磁盘/OS、可接受的 P95、错误率和资源上限。在独立可丢弃数据库中核对精确结果，验证维护并行、资源耗尽、磁盘保护拒绝、未知回执恢复和备份恢复。约定并实测 RPO/RTO（可接受的数据损失和恢复时间），保留输入、配置与失败证据；不对生产数据做故障注入。
4. **许可证及代码来源。** 当前源码版本的项目自有材料采用 [Apache License 2.0](../LICENSE)，第三方条款参见 [NOTICE](../NOTICE)。此前发布的标签和制品不变；持续维护代码、测试数据来源及分发清单，不代表第三方权利已全面清理或获得合规认证。

上述是单机验收范围，不宣称生产级公网安全、分布式事务、复制、自动故障切换或 SLA。它们需独立验收。
