# Fixed-length HTTP request qualification / 定长 HTTP 请求验收

**Local qualification, validation-branch CI and exact main CI passed.**
Exact validation commit [`48c2bd3`](https://github.com/oeljeklaus-you/TripleBit/commit/48c2bd3d7459d48a8b2aa512b0190e60e92135f8),
tree `f3f85b2b35b5b4735ca03246f9b0e94e9714d452`, parent
`7ddb7dbbccb892e850acfcddfaa2986f0545e27b`. The exact [validation branch
CI 52087241311](https://github.com/oeljeklaus-you/TripleBit/actions/runs/52087241311)
passed all four ordinary jobs (Ubuntu, macOS, container, sanitizer), and the
exact [Java SDK validation 52087241314](https://github.com/oeljeklaus-you/TripleBit/actions/runs/52087241314)
passed. `main` was then fast-forwarded to exactly `48c2bd3`.
The separate exact [main CI 52091598555](https://github.com/oeljeklaus-you/TripleBit/actions/runs/52091598555)
subsequently passed all five ordinary jobs (including release-artifacts), and
[main Java SDK 52091598599](https://github.com/oeljeklaus-you/TripleBit/actions/runs/52091598599) passed.
The publish-release job was skipped. The [macOS selector 52091598691](https://github.com/oeljeklaus-you/TripleBit/actions/runs/52091598691)
was successful, but ref selection alone is not installed-package qualification.
No independent qualification of a newly built standalone archive, formal release,
production security certification or performance claim.

## Scope and exact offline checks / 范围及离线核验

The narrow defensive change makes fixed-length request-body framing validation
consistent across the existing body-reading entry points. Ordinary valid
fixed-length requests and existing typed refusal semantics remain unchanged.
Only the request validator and its regression test are changed; no native
storage or query-engine change. Patch SHA-256
`499ccaab6e2fead6568390dd92476ee183612abb0e56f0c3c5f571a9bdf9976f`.

A deterministic, non-network offline discriminator used the real standard
HTTP header parser and request-body validation on isolated old and candidate
source packages. Of eight malformed-framing controls, the old validation
accepted five and refused three under parser-only simulation; the candidate
refused all eight before body read or simulated dispatch. Valid fixed-length
body and zero-length controls passed, and missing or duplicate length controls
remained refused. The old source was not subjected to a native-backed malformed
mutation test. No service or native worker ran during the offline discriminator.

## Candidate-only native-backed end-to-end checks / 候选端到端验收

The candidate Python source ran the actual authenticated numeric-loopback HTTP
service with the independently qualified existing native binary from `4950d16`,
SHA-256 `c760ff1fa7463d8b2e9c6c8f037e9ab1a7b97ed2b4af917ddbc178eb417c0214`.
The native source/build inputs were verified unchanged between the relevant
pinned sources. This is a source-plus-existing-binary test, not a newly built
or independently installed candidate package. The disposable default/named
graph catalog contained two initial synthetic statements; no external hosts,
customer data, product queue adjustments or retries were involved.

| Observed result / 实测结果 | Exact check / 精确核对 |
| --- | --- |
| 24 malformed-framing refusals | All HTTP 411 `length_required`, expected bounded response contract; complete catalog inventory and version unchanged after each request. |
| 13 ordinary HTTP controls | Eleven HTTP 200 and two HTTP 204, including valid queries, Graph Store and receipt verification. |
| Refused recorded writes | Eight exact request IDs absent, receipt usage stayed zero, initial two statements and catalog unchanged. |
| Valid positive operations | One fresh recorded write and one valid Graph Store append produced four exact final statements and one receipt; recorded change counts inserted 1/deleted 0. |
| Recovery | Version-pinned backup and independently verified restore returned all four statements and the original exact committed receipt; all eight refused IDs still absent; source/archive bytes unchanged. |

The pre-refusal and post-refusal full file inventories were independently
byte-identical (SHA-256
`894a5329d89aae236683ea562e9159c276d0a9f49d2a68a7daffbdeb084f0623`).
The complete end-to-end result SHA-256 is
`1d13152cca5bbf7ca121a5fd73c260cc7a5b9508891b36e8b547a6e2f8f81e23`.

Both guarded stages exited 0 with no resource-guard event. The offline gate
sampled peak process-tree RSS 78,581,760 B, private logical bytes 0, minimum
workspace/temp free 6,121,721,856/5,224,284,160 B. Native-backed stage sampled
RSS 49,983,488 B, private logical 37,808 B, minimum workspace/temp free
6,121,553,920/5,224,280,064 B. Resource limits remained at least as strict as
the original guard, including tightened 50,000,000 B logical/file caps for
native-backed execution. These are sampled resource observations only.
Offline evidence manifest (3 entries) SHA-256
`caba444a589169dd1f7b2a29a96d042e0dc5f49b0d98db0deadee071895ac7c1`;
end-to-end evidence manifest (29 entries) SHA-256
`ae55fcd07843ec062db0a2f1afd3153e7eed22f35931e9a445c702043f10ea71`.

## 中文摘要

仅验证定长 HTTP 请求边界的防御性一致性修改，正常请求及原有拒绝协议不变。离线使用
真实标准 HTTP 解析器与旧/候选源码对照，8 个异常边界用例旧版模拟接受 5 个、拒绝
3 个；候选全部在读请求体和模拟分派前拒绝。不是旧版原生写入实测，也不代表已发现
实际攻击、生产数据错误或远程安全认证。

候选 Python 源码结合已独立验收的现有原生二进制，在本机隔离合成目录实际通过 24 次
异常请求拒绝及 13 次正常 HTTP 操作（11 次 200、2 次 204）。拒绝后目录文件、版本、
两条 RDF 与回执使用量不变，8 个拒绝写入标识均不存在。独立合法操作后准确达到四条
RDF 和一个回执，备份恢复后完整核验，原目录及归档字节不变。两阶段资源保护均未触发。
精确验证分支 `48c2bd3` 的四项 CI 及 Java SDK 验证均已通过，main 已快进至同一提交。
另行主分支 CI 52091598555 五项及 Java SDK 52091598599 均通过；发布任务跳过。Mac 选择器工作流通过仅
代表源码引用选择，不代表 Mac 安装包验收。不宣称新安装包、正式版本、实盘安全或性能验收。
