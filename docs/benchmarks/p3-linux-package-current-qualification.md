# Current Linux package qualification / 当前 Linux 制品验收

This is an additional local integration gate for an **unreleased** CI
candidate. It does not replace the earlier
[Linux package upgrade qualification](p3-linux-package-upgrade-qualification.md)
or alter the published v0.14.0 release. The host was Debian 13, x86-64,
glibc 2.41; the candidate was built by the Ubuntu 24.04 CI release-artifacts
job using the existing pinned package build tools. The native build
manifest recorded GCC 13.3, glibc 2.39, OpenSSL 3.0.13, PCRE2 10.42.
This is neither a broader Linux compatibility guarantee nor production
certification.

## Exact artifact identities

| Item | A: official v0.14.0 | B: unreleased CI candidate |
| --- | --- | --- |
| Source commit | `4b7f88dbe75af122e3491b1eb15a2daa6ca31e60` | `bafd411f33a682962ae1f2dd77d325d227c63911` |
| Native archive SHA-256 | `e7b902677b38a0cb06711cdc09e6327645deb92da2499f536e2dde9e019e6721` | `c6e8d83f662bf78eca04678862d186ac89b9a027f503cc7020d906ac77e445ee` |
| Python wheel SHA-256 | `80ef6e073418741de9b217165c38e7658cd4fa104190a90efe46d1524f7d6b74` | `94ef77474c4354fb785b9e077c00b9f22bb26330315f902565cda11d7eba6414` |
| Native CLI SHA-256 | `3385d91868304db7db69b663298bdef9849870f282ad86cc849e56988db77b1e` | `ab5744e335fe75a04a26f899ccb5108af124e44ac32c9ba76a3cf60baeda3298` |
| Exact member count (native archive / wheel) | 7 / 42 | 9 / 47 |

A used the previously verified official release bytes, rechecked against
the original SHA256SUMS without changing the official archive, including
its historical notice layout. B was obtained from the exact GitHub Actions
[CI run 52043440805](https://github.com/oeljeklaus-you/TripleBit/actions/runs/52043440805),
whose release-artifacts job succeeded. Its standard Linux ZIP artifact
17948289678 was 1,816,433 bytes, SHA-256
`d4346387cf747424ee8b69c0c5d5488240c6e5ddd999361c6cfaca29163d6180`.
The release-artifacts job compared two builds; this gate used the actual
candidate artifact, not a locally substituted wheel or a new release.

## Six observed local qualification stages

Each stage completed with exit 0, no resource guard stop and no surviving
owned process group. The A/B packages were installed in independent
fresh virtual environments, offline, with no dependency installation.
Exact package source members, wheel RECORD sizes/checksums and installed
Python import paths and package bytes were verified. Native manifest,
archive members, native CLI SHA-256, notices and resolved host dynamic
libraries were checked. B carries the current project LICENSE/NOTICE
and Unicode notice, including corresponding Python wheel notices.
A retains its actual historical archive layout, not a retroactively
modified license package.

1. **Prepare:** validated original A bytes, candidate ZIP size/digest,
   inner archive and wheel identities, exact artifact source and package
   contents. The [strict distribution inventory pilot](../linux-distribution-sbom.md)
   ran twice on B, with byte-identical inventory and SPDX sidecars.
   Both SPDX outputs validated against the pinned official SPDX 2.3
   JSON schema. Inventory SHA-256:
   `c430f1f01cef1336d9f52673cdb20bbfd982abc2d7ef8817e528161ca16a05bc`;
   SPDX SHA-256:
   `27ee64a7a0cd72c7d6c5515576a45bf3b5ac815c43eab20316f3485112069218`.
   This is a distribution inventory, not a resolved host dependency
   graph, independent build attestation or legal clearance.

2. **Upgrade and rollback:** a small synthetic three-graph catalog
   (including an empty graph) was created with A, backed up after the first
   recorded write, and independently updated afterward. B verified that
   original archive and restored it into a separate catalog, retaining
   only its exact pre-cut RDF and first receipt. Exact original
   version/ID/body replay returned the original receipt, mismatched body
   and unknown stale write were refused (409), and no later A receipt was
   introduced. B accepted one new fenced write, checkpointed, backed up
   and restored its own catalog with two exact retained receipts.
   A then restored the **original A archive** into a different rollback
   catalog, not from the live B catalog. Its first receipt and exact
   pre-cut RDF survived; both later A and B writes were absent; A
   remained independently writable. Across nine exact RDF assertions,
   graph count, empty graph and cross-graph read were checked. The
   canonical pre-cut three-triple SHA-256
   `849dc78ad47f5e1a4b411bda4bf3de6bcff2c0b6a771d2a3b451ee9ef82ad4de`
   matched all expected A/B restore and rollback cut views. The new B
   four-triple result SHA-256
   `78e62d5726281a248f9d0c9dac26ec5d48e3c1fceec56fb6a39cdc9b5c03a098`
   matched its checkpoint and restored archive. Original A live/catalog
   backup and B live/backup/restored component inventories stayed
   unchanged across the subsequent independent rollback. This is
   **backup-based rollback, not in-place downgrade**.

3. **Installed operator:** managed catalog verification, backup,
   restore and startup headroom passed. Exact headroom served; insufficient
   headroom refused without mutation. The receipt gate restored
   1,070/4,096 receipts, accepted the first new write to 1,071/4,096
   and replayed without increasing the count. Bound recorded append
   scope, strict headers, lost response/restart, receipt replay,
   reservation, lock timeout, audit and exact RDF checks passed.

4. **Installed fenced recovery:** both ordinary and bounded managed
   workers began with 4,096 triples; each reconciled four exact restart
   receipts. The two retained receipts replayed, the two omitted
   requests were refused, and the recovered HEAD and RDF remained
   unchanged.

5. **Installed connection refusal:** the actual pre-handler drain and
   immediate fallback each returned exact HTTP 503, a single
   `Cache-Control: no-store`, expected API/retry/length/close headers
   and busy body. Neither dispatched a handler or native child.
   HEAD was byte-identical, receipt usage unchanged and both refusal
   IDs absent.

6. **Installed Python bulk TSV:** seven focused tests passed against
   B's actual installed CI wheel. A separate real managed synthetic
   fixture matched independent generated TSV and native export at
   exactly 48,000 rows / 37,008,007 bytes / SHA-256
   `c3a3db05031fafbe736d55ed0b9286c9e2294d85d5b82b31859ac208f37024ed`.
   Ordinary interactive result limit still returned HTTP 413;
   explicit pinned export returned 200. Stale version and write-only
   role returned 409 and 403. Default/named graph HTTP and trusted TLS
   succeeded; wrong trust and identity refused. Absolute timeout and
   cancellation cleaned up the held child and admission slot, the
   result was exposed only through a private read-only descriptor, and
   catalog HEAD/version stayed unchanged. See
   [the earlier source and locally built wheel qualification](p1-python-bulk-export-qualification.md)
   for the original SDK-only comparison; here the tested package
   is the exact hosted CI wheel.

## Bounded execution observations

One CPU was used; samples are guard observations, not throughput or
latency benchmarks. The prepare, upgrade, operator, fenced and busy
stages each had a 300 s total deadline, 512 MiB private logical storage
cap, 1 GiB sampled process-group RSS cap, at least 5 GiB workspace free
and 2 GiB OS temporary filesystem free. The separate bulk stage retained
its 900 s deadline, 3 GiB private logical storage cap, 1 GiB sampled RSS,
5 GiB opening / 2 GiB continuing workspace floor and 2 GiB temporary
floor. The address-space ceiling was 4 GiB.

| Stage | Sampled peak group RSS (bytes) | Sampled peak private logical bytes | Minimum workspace free (bytes) | Minimum temporary free (bytes) |
| --- | ---: | ---: | ---: | ---: |
| Prepare | 121,978,880 | 40,252,403 | 11,778,088,960 | 5,224,275,968 |
| Upgrade | 68,333,568 | 39,572,520 | 11,723,272,192 | 5,224,275,968 |
| Operator | 75,325,440 | 43,904,174 | 11,715,649,536 | 5,224,275,968 |
| Fenced | 51,310,592 | 41,042,729 | 11,721,535,488 | 5,223,706,624 |
| Busy | 29,605,888 | 39,573,043 | 11,723,030,528 | 5,224,308,736 |
| Bulk | 45,862,912 | 141,847,527 | 11,620,610,048 | 5,219,581,952 |

These are synthetic correctness observations on one Linux x86-64 host.
The small upgrade catalog does not qualify arbitrary production volume,
live downgrade, sustained service latency, high availability, multi-tenant
remote access, macOS/Windows install or Java/Node distribution packaging.
The candidate's Python wheel was tested; other SDK/platform evidence is
separate. Neither historical v0.14.0 archives nor public release assets
were changed.

## 中文摘要

本次是对最新 **未正式发布的** Linux CI 制品的补充验收，不替代历史 v0.14.0
发行包证据，也不改变原发行包。宿主机为 Debian 13 x86-64（glibc 2.41）。
正式 v0.14.0 原始安装包与精确候选 `bafd411`（CI 制品 17948289678）
分别在独立环境中离线安装，严格校验归档、源码文件、声明的许可与通知、
wheel RECORD、实际安装文件及 CLI 摘要。当前候选两次生成的 SBOM 完全一致，
且通过固定版本官方 SPDX 2.3 JSON Schema 校验。

六阶段实际退出均为 0，无资源保护触发：旧版合成三图数据在首次收据后备份，
新版独立恢复精确的数据与该收据；旧版备份后的写入不被错误带入；新版精确
重放、拒绝不匹配/过期请求，随后成功写入、检查点、备份和恢复；旧版从**原始
旧版备份**独立回滚，后续旧版及新版写入均不存在，回滚库仍可写入。此为基于
备份的回滚，不是直接降低线上数据库版本。新版安装后的运维检查恢复 1,070
条收据并正确新增至 1,071，重放不增长；普通/受限内存模式各四条重启收据
精确核对。两条繁忙拒绝路径正确返回单个 no-store，未派发任何实际处理或
写入。Python 安装包的七组测试及实际 48,000 行、37,008,007 字节的独立
TSV 摘要对照通过，普通查询仍返回 413，版本/权限/TLS/取消/超时控制有效。
执行资源上限与实际最小剩余空间见上表。

本记录仅为有限合成数据的 Linux 正确性证据，不代表生产容量、持续时延、
其他操作系统、Java/Node 发行包、法律合规或正式发行已验收。
