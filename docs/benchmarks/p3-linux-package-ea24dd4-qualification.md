# Linux package ea24dd4 qualification / ea24dd4 Linux 制品验收

This independent installed-artifact gate passed for the **unreleased** CI candidate
`ea24dd45cf214f99d5b4bd9d602a4a084fb21dda`, tree `deb420e8a6aed9f758817ee75175db5e621db55b`,
on Debian 13 x86-64 (host glibc 2.41). It extends, but does not replace, the
[7476d01 package evidence](p3-linux-package-7476d01-qualification.md), adding installed
strict AVG expression-error checks. The build manifest reports Ubuntu GCC 13.3,
glibc 2.39, GNU ld 2.42, OpenSSL 3.0.13 and PCRE2 10.42.

## Exact artifacts

The release-artifacts job of [CI run 52056038281](https://github.com/oeljeklaus-you/TripleBit/actions/runs/52056038281)
produced Linux artifact 17954521451, ZIP size 1,816,651 bytes, SHA-256
`2f45470875ba78e05d39633d03f3f8a17bdcf759bf7b5c245453f3ac355587a3`.
The rollback input A was the previously verified official v0.14.0 archive, not a rebuild;
its original checksum list and package bytes were rechecked.

| Identity | A: official v0.14.0 | B: unreleased CI candidate |
| --- | --- | --- |
| Source | `4b7f88dbe75af122e3491b1eb15a2daa6ca31e60` | `ea24dd45cf214f99d5b4bd9d602a4a084fb21dda` |
| Native archive SHA-256 | `e7b902677b38a0cb06711cdc09e6327645deb92da2499f536e2dde9e019e6721` | `012e17a0d310b50dc2e52dc7e9a8e6a507dc95721134fea15797be3afea9fafc` |
| Wheel SHA-256 | `80ef6e073418741de9b217165c38e7658cd4fa104190a90efe46d1524f7d6b74` | `214cc672b7185b4ac588a926d534d7b4467c3dcbc933ed22c0c0355d3eac59b1` |
| CLI SHA-256 | `3385d91868304db7db69b663298bdef9849870f282ad86cc849e56988db77b1e` | `1cd4ba66c1c66b0c92eeb2cc0aac7db9176637ea0bce7f74fc657e8630ebaae2` |
| Archive / wheel member count | 7 / 42 | 9 / 47 |

## Ten actual stages

All ten stages exited zero in the successful isolated qualification. Both A/B
wheels were installed offline in fresh virtual environments without dependency
installation. These checks use the exact installed packages, not rebuilt
candidate binaries or source-package imports.

1. **Prepare:** strict archive member allowlists, exact source manifest and docs,
   LICENSE/NOTICE/Unicode notice, wheel RECORD and installed source bytes; native
   dynamic dependencies resolved. The independent historical A notice layout was
   preserved. Twice-generated [distribution SBOM](../linux-distribution-sbom.md)
   sidecar pairs were byte-identical. SPDX validated against the pinned official
   SPDX 2.3 schema. Inventory SHA-256
   `c051e5c1847feeba57ad34582599bdaf4f648f742b04a0abb053835143878284`;
   SPDX SHA-256 `5efcee95da0d09182b619220091f6a4b2e183c8c39fba1d2c962b2701e6b0f08`.
   These are distribution inventory checks, not independent build attestation or legal clearance.
2. **Request headers:** raw local HTTP and certificate-verified HTTPS returned
   typed 403 for 22 malformed/ambiguous Host/Origin mutation requests before
   instrumented dispatch. Valid singleton requests, anonymous 401 and pinned
   bulk replies also passed; duplicate bulk headers were rejected. All 22 mutation
   IDs were absent; HEAD and receipts unchanged.
3. **Membership:** terminal success 200 followed by 200, terminal typed error 500
   followed by 200; execution lease released before the complete terminal reply.
   Actual concurrent inspection still returned busy. Deliberate peer disconnect
   produced the expected socket-reset trace, then cleanup and exact fresh read
   passed. Role, pin, HEAD and receipts unchanged; inspection children reaped.
4. **Native AVG:** 25 independent strict typed cases in eager and disk modes,
   giving 50 exact checks, including true empty, errors and numeric controls.
5. **Managed HTTP AVG:** the same 25 exact JSON and 25 public Python SDK TSV
   queries with read reuse disabled and enabled, 100 checks total; HEAD unchanged.
   See [AVG semantic qualification](p1-avg-expression-error-qualification.md) for
   the deliberate behavior change from the earlier bound-only policy.
6. **Upgrade/rollback:** exact original A backup cut (three RDF triples, one
   receipt) restored into B; B's later backup cut (four triples, two receipts)
   restored exactly and verified. A independently restored the original backup,
   recovered three triples and remained writable (four triples after its new
   write). Exact RDF and receipt comparisons passed; original source and backup
   were unmodified. Not an in-place downgrade or general recovery-time claim.
7. **Operator:** bound append, native receipt replay/lost response/restart,
   reserve and lock timeout, scoped credentials, SHACL, exact graph operations,
   backup/restore and audit. Restored receipt count 1,070/4,096, first write
   1,071/4,096, replay unchanged. Actual package version and module were verified.
8. **Fenced recovery:** both ordinary and bounded paths recovered four exact
   restart receipt cases each; two retained replays and two omitted rejects per
   path; exact RDF and HEAD unchanged by replays/rejects.
9. **Busy response:** both authenticated connection-level drain and immediate
   fallback returned exact typed 503 body, API version, Retry-After, length,
   close and no-store; no handler/native dispatch, no receipt or HEAD change.
10. **Bulk TSV:** seven transport/parser controls passed, plus actual managed
    export of **48,000 exact rows**, **37,008,007 bytes**, SHA-256
    `c3a3db05031fafbe736d55ed0b9286c9e2294d85d5b82b31859ac208f37024ed`.
    Ordinary oversized request returned 413, stale pin 409 and forbidden access
    403; verified pinned export left HEAD unchanged.

## Bounds and retained adverse evidence

The original prepare invocation stopped with exit 1 before reading the ZIP
because its relative path was resolved under the stage working directory. No
archive installation or native operation occurred. A new isolated successor
kept the exact scripts and pins, used the verified absolute ZIP path and passed.
The first bulk pre-admission check also stopped without a workload: available
workspace 8,570,822,656 bytes was 19,111,936 bytes below the conservative 8 GiB
reservation for simultaneous work. The actual bulk gate then ran once using a
**stricter 5 GiB continuing workspace floor**, rather than the previous 2 GiB,
with all other caps unchanged. Neither stopped attempt is counted as a pass;
no prior logs or installed candidates were overwritten.

Ordinary stages used 300 s per stage, 512 MiB private logical cap, 4 GiB address
space limit and 1 GiB sampled process-group RSS cap. Bulk used 900 s and 3 GiB
private logical cap with the same address space/RSS limits. All successful
stages had 5 GiB opening/continuing workspace and 2 GiB separate temporary-space
floors. Prepare sampled RSS 119,377,920 bytes and private logical use 40,255,267
bytes; the eight other nonbulk stages peaked at 79,294,464 and 43,907,275 bytes.
Bulk sampled peak RSS 47,579,136 bytes and private logical use 149,432,338 bytes.
Across the ten stages, minimum workspace free was 8,401,907,712 bytes and
minimum separate temporary free was 5,218,766,848 bytes; no guard triggered or
owned process group remained. Sampling does not constitute a hard instantaneous
memory/disk measurement. No throughput or latency measurements are claimed.

## Separate hosted installed RDF profile

The exact same wheel SHA-256 above passed the hosted
[release-artifacts job](https://github.com/oeljeklaus-you/TripleBit/actions/runs/52056038281/job/160957962324),
step 15, **Verify installed release wheel with and without the RDF extra**.
This is separate from the ten local bare-wheel stages. The actual bare-profile
log showed multipart Graph Store POST 415 and refusal to import RDF without
touching the target. The optional RDF environment installed RDFLib 7.1.4 and
pyparsing 3.2.3; actual multipart POST 201 and GET 200, pinned serializer export
with stale-catalog rejection, multipart graph merge, and reviewed RDF import
with stale-destination replay rejection passed. Both profile markers reported
identical wheel SHA-256 `214cc672b7185b4ac588a926d534d7b4467c3dcbc933ed22c0c0355d3eac59b1`.
The hosted step completed successfully; this does not extend to arbitrary
parser versions or full RDF conformance.

The tested candidate is not a formal release, and its results neither apply
implicitly to a later runtime nor qualify other Linux distributions, macOS,
Windows, every SDK, production security or a real customer workload. Optional
RDF dependency profiles and platform builds have separate evidence.

## 中文摘要

本次验收对象为 **未正式发布** 的 `ea24dd4` Linux x86-64 托管 CI 制品，实际安装主机为
Debian 13 / glibc 2.41；正式 v0.14.0 原始制品仅作为 A 端升级与回滚基准。上表给出精确
源码、归档、wheel、原生 CLI 的 SHA-256，未以本地源码构建替代制品。两套独立环境离线安装，
归档成员、RECORD、源码字节、许可证/NOTICE、动态依赖及两次确定性 SPDX 清单均核对，
但清单不是独立构建证明或法律审核。

实际成功十阶段：准备安装；22 项非法 Host/Origin 写入均在分派前拒绝且回执不存在；
成员查询终态成功或类型化错误后串行读取正常，实际并发仍返回繁忙，断连清理通过；
25 个 AVG 用例分别 eager/disk 共 50 次精确验证；JSON 与 Python SDK TSV 在复用开启/关闭
共 100 次精确验证；A/B 原始备份升级及独立回滚（原切点 3 条 RDF/1 回执、候选切点 4 条/2 回执，
A 回滚后仍可写）；运维、范围权限、SHACL、审计和回执恢复（1,070/4,096→1,071，重放不变）；
普通及有界写入各四项重启回执核对；两条实际连接级 503 拒绝含精确 no-store 等契约且无分派；
七项传输测试及 48,000 行、37,008,007 字节真实批量 TSV 精确匹配上述哈希，普通 413、
过期 409 和禁止 403 正常。固定版本读出及相关 HEAD、RDF、回执不变的断言通过。

保留两项不利记录：首次准备因相对路径错误在读 ZIP 前退出，无安装或原生运行；隔离的新目录
使用绝对路径且不改脚本或制品后通过。首次批量测试准入因共享磁盘低于保守 8 GiB 预留而停止，
未启动负载；实际运行仅一次，并将持续磁盘底线由 2 GiB 收紧至 5 GiB。十阶段原有时限、私有
空间与 RSS/AS 上限未放宽，全部退出 0、资源保护未触发；采样峰值与最小剩余空间见上文。
同一精确 wheel 的独立托管安装检查（CI 52056038281、制品任务 160957962324 的第 15 步）也实际通过：
裸环境 multipart 返回 415，拒绝 RDF 导入且目标不变；RDFLib 7.1.4 + pyparsing 3.2.3 环境 multipart
POST 201 / GET 200，并通过固定版本序列化、过期目录拒绝、单图合并以及审核后导入与过期目标拒绝。
两种环境日志报告相同 wheel SHA-256。此结果独立于本机十阶段，不代表其他解析器版本或完整 RDF 规范认证。
本次不构成吞吐、延迟、生产 SLA、其他操作系统、后续源码或全 SDK 制品认证；非正式发布。
