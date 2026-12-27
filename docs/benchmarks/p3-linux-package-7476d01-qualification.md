# Linux package 7476d01 qualification / 7476d01 Linux 制品验收

This is a new, independent installed-package qualification of the
**unreleased** CI candidate at source
`7476d01dfd56112311c5f63441055d6fc837775a` (tree
`1bbbb98ff1c05a96a2c7b71a031fa835ffdce65a`). It extends the
[earlier bafd411 package qualification](p3-linux-package-current-qualification.md)
with the actual packaged request-header and inspection-lease remedy.
The previous evidence remains unchanged. The observed host was Debian 13,
Linux x86-64, glibc 2.41; the artifact build manifest specifies Ubuntu
24.04 toolchain GCC 13.3, glibc 2.39, GNU ld 2.42, OpenSSL 3.0.13 and
PCRE2 10.42. This is not a formal release or a broader Linux compatibility,
production, performance or cross-platform claim.

## Exact artifact identities

The source revision and ZIP came from the successful release-artifacts
job in [CI run 52048879839](https://github.com/oeljeklaus-you/TripleBit/actions/runs/52048879839).
The standard Linux CI artifact 17951831600 was 1,816,663 bytes,
SHA-256 `e4cb91d1be08eb44beb0db27fae6c87639214af6fdaa5ee56b55fa85b0952d77`.
The official v0.14.0 input was the previously verified published archive,
not a rebuild; its original SHA256SUMS and archive/wheel bytes were
rechecked and unchanged after the qualification.

| Identity | A: official v0.14.0 | B: unreleased CI candidate |
| --- | --- | --- |
| Source | `4b7f88dbe75af122e3491b1eb15a2daa6ca31e60` | `7476d01dfd56112311c5f63441055d6fc837775a` |
| Native archive SHA-256 | `e7b902677b38a0cb06711cdc09e6327645deb92da2499f536e2dde9e019e6721` | `fd74eda2206ce08536b53bc8057e50f02fc799f4acef824e637ccaa6bf71e2ab` |
| Wheel SHA-256 | `80ef6e073418741de9b217165c38e7658cd4fa104190a90efe46d1524f7d6b74` | `8ca4f14223f3d461f1de8516b97c5188e1550222e4b745396cbd5a6541cb7a1e` |
| CLI SHA-256 | `3385d91868304db7db69b663298bdef9849870f282ad86cc849e56988db77b1e` | `ab5744e335fe75a04a26f899ccb5108af124e44ac32c9ba76a3cf60baeda3298` |
| Native archive / wheel member count | 7 / 42 | 9 / 47 |

The native candidate binary bytes match the prior bafd411 artifact; the
current packaged Python wheel has a distinct digest and contains the
request-header and membership-lease fixes. We did not substitute the
older Python package or a locally built wheel.

## Eight actual local stages

All eight stages exited zero under their independent resource guards,
without a guard stop or a remaining owned process group. Package
installation used two fresh isolated virtual environments, offline,
without installing dependencies.

1. **Prepare:** strict outer and inner checksums, exact permitted ZIP/tar
   members, source manifest, wheel source files, RECORD hashes/sizes,
   notices and installed package bytes/paths were checked. The native
   dynamic dependencies resolved on this host. B's project LICENSE/NOTICE
   and Unicode notice were present; A's actual historical notice layout
   was preserved. The [distribution SBOM pilot](../linux-distribution-sbom.md)
   emitted two byte-identical sidecar pairs for B, and the SPDX JSON
   validated against the pinned official SPDX 2.3 schema. Inventory
   SHA-256: `2708d4bf1d623a51fc78cd537762ac091ae8d2b9b651c7b63fa8785dbddd63fe`;
   SPDX SHA-256:
   `6e1e196d6a24bd400f456b190a73cd1553c188c0af12c29b01ef41e3e8d1b2da`.
   This is a distribution inventory, not independent build attestation,
   complete host dependency resolution or legal clearance.

2. **Installed request-header contract:** the exact packaged runtime
   handled raw loopback HTTP and certificate-verified HTTPS. All 22
   malformed/ambiguous Host and Origin mutation requests returned
   the expected typed 403 before the test's instrumented mutation
   dispatch fence; zero dispatches. The test assertions also covered
   eight exact valid singleton reads, two anonymous 401s, two
   exact version-pinned bulk 200 responses and 14 duplicate-header
   bulk 403 responses. All 22 attempted mutation receipts remained
   absent; HEAD and receipt inventory unchanged. Synthetic credential,
   query and identifier material did not appear in audit or service
   output. The test ran with installed imports confirmed, not the
   source Python package.

3. **Installed terminal membership lease:** after completed native
   results, terminal success 200 and terminal typed native error 500
   each allowed the immediate next exact inspection to return 200.
   The shared lease was already released at both completed responses.
   A genuinely active native inspection still refused the concurrent
   request with 503, launched no extra native child, and the original
   inspection returned exact results. A deliberate abortive peer close
   during response transfer produced an actual connection-reset
   exception, retained as an adverse log observation; cleanup
   completed and the next exact inspection succeeded. This was not a
   failure of the gate. Roles, version pins, HEAD and receipt inventory
   stayed unchanged; all native inspection children were reaped.
   Installed module origins were confirmed.

4. **Upgrade and rollback:** A created a small synthetic catalog
   containing three graphs (one empty), recorded its first write, and
   made a backup cut. A then made a later write. B verified the original
   archive and restored it into its own catalog with only the first
   receipt and exact pre-cut RDF. The original request ID/version/body
   replay returned its original receipt, mismatched body and unknown
   stale request refused with 409, and the post-cut A receipt was absent.
   B accepted a new fenced write, checkpointed, backed up and restored
   its own two exact receipts and RDF. A independently restored the
   **original A archive** into a separate rollback catalog, containing
   only the original receipt and RDF, not later A or B writes; old A
   accepted a further write. All nine exact RDF assertions included
   graph counts, empty graph checks and cross-graph query results.
   The canonical three-triple cut SHA-256
   `849dc78ad47f5e1a4b411bda4bf3de6bcff2c0b6a771d2a3b451ee9ef82ad4de`
   matched the original, B restore and A rollback cut.
   The B four-triple digest
   `78e62d5726281a248f9d0c9dac26ec5d48e3c1fceec56fb6a39cdc9b5c03a098`
   matched B's post-write, checkpoint and restored backup.
   Component inventories of the original archive and A/B live and B
   backup/restored catalogs were preserved during the independent
   rollback. This is backup-based rollback, **not in-place downgrade**.

5. **Installed operator:** managed verification/backup/restore and
   startup headroom (exact capacity serves, lower capacity refuses
   without mutation) passed. The restored receipt usage was 1,070/4,096;
   first new write reached 1,071/4,096 and replay left the count unchanged.
   Recorded append scope, strict headers, native receipt replay,
   lost acknowledgement/restart, reservation, lock timeout, audit and
   exact RDF controls passed.

6. **Installed fenced recovery:** ordinary and bounded workers each
   began with 4,096 triples and reconciled four exact restart receipts.
   Both retained receipts replayed and both omitted requests were
   rejected; HEAD and RDF stayed unchanged.

7. **Installed busy refusal:** actual authenticated pre-handler drain
   and immediate fallback each returned exact HTTP 503, one
   `Cache-Control: no-store`, exact API/retry/length/close headers
   and busy body. No handler/native dispatch occurred. HEAD was
   byte-identical, receipt usage unchanged, both refused receipt IDs
   absent.

8. **Installed Python bulk TSV:** seven focused groups passed. A separate
   actual managed synthetic fixture matched independent generated TSV
   and native export at **48,000 rows / 37,008,007 bytes** / SHA-256
   `c3a3db05031fafbe736d55ed0b9286c9e2294d85d5b82b31859ac208f37024ed`.
   Ordinary interactive cap still produced 413; pinned bulk produced
   200, stale version 409 and write-only credential 403. Exact default
   and named graphs over HTTP and trusted TLS, wrong trust/identity,
   deadline and explicit cancellation, disconnect and reaping,
   private read-only descriptor and cleanup were tested. Catalog
   HEAD/version remained unchanged. The wheel was the actual hosted
   candidate, not the earlier local qualification wheel.

## Resource observations

One CPU per stage, not a timing benchmark. Prepare, header, membership,
upgrade, operator, fenced and busy each retained the 300 s total
deadline, 512 MiB private logical storage cap, 1 GiB sampled process-group
RSS cap, 5 GiB continuing workspace floor and 2 GiB temporary filesystem
floor. The independent bulk stage retained its 900 s deadline,
3 GiB private logical storage cap, 1 GiB sampled RSS cap, 5 GiB opening /
2 GiB continuing workspace floor, 2 GiB temporary floor. Address space
was capped at 4 GiB.

| Stage | Sampled peak group RSS (bytes) | Sampled peak private logical bytes | Minimum workspace free (bytes) | Minimum temporary free (bytes) |
| --- | ---: | ---: | ---: | ---: |
| Prepare | 119,730,176 | 40,281,879 | 11,117,174,784 | 5,224,275,968 |
| Header | 36,679,680 | 39,565,921 | 11,117,334,528 | 5,224,308,736 |
| Membership | 33,337,344 | 39,555,633 | 11,117,314,048 | 5,224,308,736 |
| Upgrade | 66,031,616 | 39,574,079 | 11,117,137,920 | 5,224,308,736 |
| Operator | 77,828,096 | 43,906,988 | 11,109,511,168 | 5,224,308,736 |
| Fenced | 55,091,200 | 41,044,283 | 11,115,393,024 | 5,223,706,624 |
| Busy | 28,676,096 | 39,574,079 | 11,116,896,256 | 5,224,308,736 |
| Bulk | 59,834,368 | 148,084,686 | 11,008,266,240 | 5,219,581,952 |

These are synthetic correctness observations, including a small upgrade
catalog, not evidence of arbitrary production scale, sustained service
latency, live downgrade, high availability or remote tenancy. Java and
Node distribution/runtime verification, macOS/Windows installation and
any additional platform qualification are separate. No release asset
was changed, published or relabeled.

## 中文摘要

本次验证精确的 **未正式发布** Linux CI 候选 `7476d01`（CI 52048879839、
制品 17951831600）；宿主环境为 Debian 13 x86-64（glibc 2.41），与此前
`bafd411` 制品验收分别记录。正式 v0.14.0 原始包和校验表保持不变。
候选原生可执行文件与前次一致，但 Python wheel 摘要不同，本次实际安装新版
CI wheel，而不是前次安装包或本机构建替代品。分离离线环境核验归档、源码、
RECORD、许可/通知和实际安装文件；SBOM 两次结果一致，固定版官方 SPDX
2.3 JSON Schema 校验通过。

八阶段全部实际退出 0，无资源保护触发。新版安装后，本机 HTTP/校验证书的
HTTPS 中 22 种异常 Host/Origin 请求均正确拒绝 403，未进入测试执行拦截，
所有尝试写入的回执均不存在；正常读和批量导出保留原有行为。成员关系检查
完成后立即释放租约：成功 200 或原生类型化 500 后的下一次查询均返回 200，
真正执行中的并发仍拒绝 503；真实断开连接产生的连接重置日志保留，清理后
下一查询成功，HEAD/回执及版本未变。旧版首次写入后的三图原始备份由新版
独立恢复，精确保留该回执和 RDF；后续旧版写入不被引入；新版写入、检查点、
备份恢复均通过。旧版从**原始旧版备份**恢复到另一目录，后续旧版及新版写入
均不存在，仍可正常写入。这不是直接降低线上数据库版本。安装运维与收据恢复
（1,070→1,071 / 4,096、重放不增长）、普通/受限内存恢复、两种繁忙拒绝路径
及 Python 7 组测试均通过；实际批量导出 48,000 行、37,008,007 字节，独立
预期和原生 TSV 摘要完全一致，普通查询仍拒绝超限 413，TLS、角色、版本、
取消与断开清理均符合预期。资源上限及实际观察见上表。

这是 Linux 单机有限合成数据正确性证据，不代表生产容量、持续时延、其他
操作系统、Java/Node 安装包或正式发行已验收；不替代此前任何历史证据。
