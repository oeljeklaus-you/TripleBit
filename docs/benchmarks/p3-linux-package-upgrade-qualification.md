# Linux package installation, upgrade and rollback qualification / Linux 安装、升级与回滚验证

**Result (2026-12-27): PASS for the exact Linux x86-64 packages and synthetic
workflows below.** The upgrade is backup-and-restore into a new catalog. A
rollback restores the original release's backup using the original package,
not a downgrade of the candidate's live database.

**结论（2026-12-27）：以下指定的 Linux x86-64 安装包及合成工作流通过。**
升级通过备份恢复至新的数据目录完成；回滚使用旧版安装包恢复原始旧版备份，
并非将新版正在使用的数据目录直接降级。

## Package identity / 安装包身份

| | A: published release / 正式发布版 | B: CI candidate / CI 候选包 |
|---|---|---|
| Source commit / 源代码提交 | `4b7f88dbe75af122e3491b1eb15a2daa6ca31e60` | `5639a8817ee1f27de4ae09c422d02ecce090b8f4` |
| Distribution / 来源 | [Release v0.14.0](https://github.com/oeljeklaus-you/TripleBit/releases/tag/v0.14.0) | [CI run 52028547692](https://github.com/oeljeklaus-you/TripleBit/actions/runs/52028547692), Linux artifact, not a release / 非正式发布版 |
| Native archive SHA-256 / 原生安装包 | `e7b902677b38a0cb06711cdc09e6327645deb92da2499f536e2dde9e019e6721` | `af1fa16608d0396de3f0fbb7753c67bcd385b8b09eb104c8c8d405a7fa882638` |
| Python wheel SHA-256 / Python 安装包 | `80ef6e073418741de9b217165c38e7658cd4fa104190a90efe46d1524f7d6b74` | `a8ee906da74d173c23851c5a2a5754a49f327c185a68c6d11ed6b85e0a4d0449` |
| SHA256SUMS file SHA-256 | `cde74a0c719e10042f004b33164a54f2a07c8ef63191595960a986bd4793420b` | `aa09e34a2367c54cac6cb584b36252a5e8499c8cb54af63e73ce4d4f8d1c0f53` |
| Installed native binary SHA-256 / 已安装二进制 | `3385d91868304db7db69b663298bdef9849870f282ad86cc849e56988db77b1e` | `3425be93bd2a168b60cfc0ec176f220d8e76d1c8d15816db89c214124458d292` |

B's Actions ZIP is 1,804,379 bytes, SHA-256
`f543284554824163c5801a3af5e8acb460c2329c1353cba31b052f81dde89336`.
Both package manifests declare Linux x86-64, version 0.14.0, API major 1,
Ubuntu GCC 13.3, glibc 2.39, GNU ld 2.42, OpenSSL 3.0.13 and PCRE2 10.42
at build time. The manifest source commit and artifact digests, not the
shared version string, distinguish these builds.

The first direct HTTPS download attempt for the released checksum, archive and
wheel timed out. All three files were subsequently downloaded from the
official public release page and matched its advertised digests. The CI ZIP
matched its Actions artifact digest. The archives were inspected for safe
relative paths, regular file members, exact member counts and bounded size
before extraction. The selected packages matched their checksum files and
the manifest source commits. Each installed archive's embedded wheel exactly
matched its corresponding separately acquired wheel.

The actual installation and execution environment was **Debian 13 (trixie),
Linux x86-64, glibc 2.41**, Python 3.12. Separate installation directories
and isolated Python environments were used; each wheel was installed offline
without dependencies and imported from its own environment with Python's
isolated mode. The native executables resolved their dynamic libraries
(including libcrypto.so.3 and libpcre2-8.so.0).

B 的 Actions ZIP 为 1,804,379 字节，其 SHA-256 如上。两个包声明的版本
均为 0.14.0、API 主版本 1，构建工具链为 Ubuntu GCC 13.3、glibc 2.39、
GNU ld 2.42、OpenSSL 3.0.13 和 PCRE2 10.42，但源代码提交和校验值不同。
首次直接 HTTPS 下载旧版校验清单、原生包及 wheel 连接超时，随后从正式
公开 Release 页面下载三项文件，均与页面公布的 SHA-256 匹配；
CI ZIP 与 Actions 公布的校验值匹配。解包前检查相对路径、成员类型、
成员数及大小上限；校验安装包及清单源代码标识，并确认内嵌 wheel 与独立
获取的 wheel 完全一致。实际安装及运行验证在 Debian 13、Linux x86-64、
glibc 2.41、Python 3.12 上完成；两套软件使用独立安装目录和离线 Python
虚拟环境，隔离模式下导入各自已安装的包，本机动态链接依赖均可解析。

## Installed candidate gates / 已安装候选包验证

- The [installed operator workflow](../../tests/installed_operator_workflow.py)
  exited successfully using B's packaged CLI and installed HTTP/Python client,
  including pinned catalog backup/restore, graph-scoped verification and reads,
  authentication and graph-bound credentials, SHACL validation, and recorded
  append through native and SDK surfaces. Restoring 1,070 receipts into a
  4,096-receipt limit preserved the count; the next recorded write brought it
  to 1,071, its replay left the count unchanged, and an insufficient startup
  headroom request was rejected without changes.
- The [installed fenced restart/recovery workflow](../../tests/installed_fenced_write_recovery.py)
  exited successfully with both ordinary and bounded data writes. Each mode
  started from 4,096 triples and recorded four writes. After service termination
  and restart, all four receipts were recovered exactly. Restoring the earlier
  backup retained the first two receipts and omitted the later two. Exact
  replays of the retained receipts and stale-version rejections for the omitted
  receipts left RDF and the catalog HEAD unchanged.

使用 B 的已安装 CLI 和 HTTP/Python SDK，独立运行上述两组测试均成功退出：

- 运维工作流涵盖指定目录版本的备份恢复、图范围校验和读取、鉴权及图绑定凭证、
  SHACL 校验、原生及 SDK 的带回执追加写入。恢复 1,070 条回执至容量为 4,096
  的目录后数量保持不变；新写入使回执数量增至 1,071，重放不重复增加；
  启动时容量余量不足会被拒绝且不修改数据。
- 带版本约束的重启及恢复验证：普通写入及有界写入模式各从 4,096 条三元组
  开始，完成四笔带回执写入。服务终止并重启后四条回执完全一致；恢复较早备份
  时仅保留前两条，后两条不存在。对保留回执重放，以及对未保留回执的旧版本
  写入请求拒绝，均不改变 RDF 或目录 HEAD。

## Cross-package upgrade and rollback / 跨版本升级与回滚

A separate synthetic fixture exercised a default graph, a named graph and
a registered empty graph. All selected RDF was compared against an independent
expected set; version-pinned whole-dataset verification, zero triples in the
empty graph and an exact typed SPARQL join result were also checked.

| Stage / 阶段 | Exact expected RDF rows / RDF 精确行数 | Retained recorded receipts / 保留写入回执 |
|---|---:|---:|
| A original backup cut / A 原始备份时点 | 3 | 1 |
| A later independent live branch / A 后续独立运行分支 | 4 | 2 |
| B restore of A original backup / B 恢复 A 原始备份 | 3 | 1 |
| B after a fresh write, checkpoint, backup and second restore / B 新写入、检查点、备份并再次恢复 | 4 | 2 |
| A rollback from the original A backup / A 从原始旧备份回滚 | 3 | 1 |
| A independent post-rollback write / A 回滚后独立写入 | 4 | 2 |

The original backup was verified by archive identity with A and B. B restored
it into a separate target with a new catalog version. Read and receipt results
matched the old backup cut, not A's later live branch. The identical recorded
write (same original request ID, payload and expected version) replayed the
original receipt. Changing the payload under that ID was rejected with
HTTP 409 / `write_request_mismatch`, and an unknown ID at a stale version
was rejected with HTTP 409 / `stale_write_catalog`. The catalog HEAD, RDF and
receipt count remained unchanged. A fresh B write used the current catalog
version. After checkpoint, backup and restore into another target, the B RDF
and both retained receipts were exact and A's post-cut receipt was absent.

Rollback used A's installed CLI and SDK to restore the **original A archive**
into another new target. The restored RDF and one old receipt matched the
pre-cut archive, both A's post-cut and B's new receipt were absent, and
replaying the old receipt did not change the catalog. A fresh write completed
on this rollback target. Five file inventories (the original old archive,
old live branch, candidate archive, candidate live branch and candidate
restore) remained byte-for-byte identical to their recorded checksums across
rollback. No old binary was pointed at a candidate live catalog.

独立合成数据包含默认图、一个命名图及一个已注册的空图。逐行对照独立预期
RDF 集合，同时验证固定目录版本下的完整性、空图三元组数为 0，以及带类型的
SPARQL 连接查询结果。

A 的原始备份先后由 A 和 B 根据归档标识验证。B 恢复至新的目录及版本后，
读数据、回执均与原始备份时点一致，不包含 A 后续运行分支的新记录。在相同
原始请求 ID、写入正文和预期版本下，重放返回原始回执；同 ID 变更正文返回
409 / `write_request_mismatch`，未知 ID 使用旧版本返回
409 / `stale_write_catalog`，HEAD、RDF 及回执数保持不变。B 随后使用当前
版本写入，执行检查点、备份、恢复至另一个目标，精确得到 4 行 RDF 及 2 条
回执，不包含 A 在旧备份时点之后追加的回执。

回滚由 A 的已安装 CLI 和 SDK 将**原始 A 备份**恢复至另一个新目录执行。
恢复数据及旧回执完全符合原始备份时点，既不包含 A 后续写入，也不包含 B
新增写入；旧回执重放不修改目录，回滚目标可继续写入。原旧备份、旧运行分支、
候选包备份、候选包运行及恢复目标五份文件清单在回滚前后的逐文件 SHA-256
保持一致。没有使用旧二进制直接打开新版运行中的数据目录。

For reproducibility, SHA-256 of lexically sorted synthetic N-Quads rows with
a final LF / 合成 N-Quads 按字典序排列并以 LF 结尾的 SHA-256：

| Expected set / 预期集合 | SHA-256 |
|---|---|
| Original cut / 原始备份 | `849dc78ad47f5e1a4b411bda4bf3de6bcff2c0b6a771d2a3b451ee9ef82ad4de` |
| A post-cut / A 后续分支 | `1f5363dd92773ddae75833b0a6e1a50b8213d66480742c6348457a14aa4eaaba` |
| B after new write / B 新写入后 | `78e62d5726281a248f9d0c9dac26ec5d48e3c1fceec56fb6a39cdc9b5c03a098` |
| A rollback after new write / A 回滚新写入后 | `60946eb0486e88e3702d238cfc666a8429f69e48146b34e82307c5dbd54e6cb8` |

The initial cross-package test failed an independent oracle assertion: it
incorrectly required the optional `write_outcome` field on the mismatch
response. The implemented mismatch response deliberately omits this field.
The failed observation was retained; the corrected test checked the precise
409/error code, exact receipt identity and unchanged HEAD/RDF/receipt count,
then passed from a fresh fixture without a product code change.

首次跨版本验证的独立测试断言错误，要求 mismatch 错误响应含可选的
`write_outcome` 字段，但当前实现对此错误不返回该字段。保留首次失败记录，
修正测试对错误响应的预期，不修改产品代码，不放宽对 409 错误码、回执标识、
HEAD、RDF 和回执数的精确校验；全新合成数据重测通过。

## Resources and limits / 资源及边界

The three successful gates ran serially with CPU affinity restricted to three
logical CPUs. The resource guard sampled owned-process RSS (1 GiB cap),
private test-workspace logical bytes (512 MiB cap), workspace free space
(5 GiB floor) and temporary-filesystem free space (2 GiB floor), with
bounded operation deadlines. No guard stopped a successful run; the largest
observed samples across the three gates were 76,611,584 bytes RSS and
39,442,120 private logical bytes. Minimum observed free workspace and temporary
space were 18,586,112,000 and 5,220,593,664 bytes respectively. These are
sampled test-resource observations, not sizing guidance or performance metrics.

三项成功验证依次运行，CPU 亲和性限制为三个逻辑处理器。资源保护采样检查
测试进程 RSS（上限 1 GiB）、私有测试目录逻辑大小（上限 512 MiB）、工作区
剩余空间（下限 5 GiB）及临时文件系统剩余空间（下限 2 GiB），并限制操作
执行时限。三项成功验证均未触发保护，最大采样 RSS 和私有目录逻辑大小分别为
76,611,584 和 39,442,120 字节，最小工作区及临时空间分别为 18,586,112,000
和 5,220,593,664 字节。此为测试资源采样观察，不代表容量配置建议或性能指标。

**Scope:** this establishes a verified installation and a backup-based
upgrade/rollback path for one official Linux x86-64 release and one exact
unreleased CI candidate on the specified host. It does not qualify direct
on-disk downgrade, upgrade from other historic releases, every Ubuntu or Linux
distribution, macOS, Windows, a candidate Java SDK package, high-volume
migration, customer workloads, production acceptance or any latency/throughput
SLA. The CI candidate remains unreleased.

**验证范围：**只证明指定宿主环境下，一份正式 Linux x86-64 发布包与一份
精确的未发布 CI 候选包的安装及基于备份的升级回滚路径。未验证直接原地降级、
其他历史版本迁移、全部 Ubuntu/Linux 发行版、macOS、Windows、候选 Java
SDK 安装包、大规模数据迁移、真实客户业务负载、生产验收或延迟与吞吐 SLA。
CI 候选包尚非正式发布版本。
