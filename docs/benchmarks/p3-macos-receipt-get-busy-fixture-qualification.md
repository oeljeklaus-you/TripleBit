# macOS receipt GET busy fixture qualification / macOS 回执 GET 繁忙测试修正验收

**Scope: test-only change.** The exact validation commit
[`7ddb7db`](https://github.com/oeljeklaus-you/TripleBit/commit/7ddb7dbbccb892e850acfcddfaa2986f0545e27b)
(tree `035f9e379222ad6ca541dc82eb7a3a4795a76a63`) changes only
`tests/installed_mixed_crash_soak.py` (216 insertions, 7 deletions), and
passed [validation CI run 52082742196](https://github.com/oeljeklaus-you/TripleBit/actions/runs/52082742196):
Ubuntu, macOS, container, and sanitizer, all four jobs successful. `main` was
fast-forwarded to the same commit; the separate exact [main CI run
52085995109](https://github.com/oeljeklaus-you/TripleBit/actions/runs/52085995109)
subsequently passed all five ordinary jobs, including release-artifacts.
The validation branch skipped release-artifacts and publish-release. These
are exact revision CI and source-install observations, not a new formal
release archive or certification of later revisions. No product runtime,
protocol, storage or historical release asset change.

## Retained prior failure and bounded response policy

On the original `9a9485a1c3c2dd91a0772db51f1d1b4c07c73f0e` main,
[macOS CI job 161032935517](https://github.com/oeljeklaus-you/TripleBit/actions/runs/52079594371/job/161032935517)
failed the installed mixed crash-soak's final restored receipt-usage check at
line 321, after both single-graph rounds reported nine acknowledged writes
and epochs 10/20, with 82/92 quads. The exact assertion was
`assert status == 200 and json.loads(raw)["used"] == n, raw`;
the recorded raw body was `{"code": "busy", "message": "service queue is full"}`.
The status and headers were not separately printed. Earlier checks reaching this
point do not establish a completed prior soak. Archived decoded failure-log
SHA-256: `fa1d404a6fc63bff4d27763c4fa2e978ffd12b1356ed889e93e4881036bef86e`.

The existing service emits a legitimate typed busy contract when admission
is unavailable before dispatch. Completed receipt responses may be visible
before admission or connection-slot cleanup. This is consistent with the
observed body, not a proven scheduling cause, leak or data-loss diagnosis.
The test now permits at most four attempts of the exact read-only usage or
32-lowercase-hex receipt-ID GET in its original 15-second allowance per logical
read, waiting one second only on a complete, unambiguous 503 response with
exact two-member JSON and individual contract headers (`Retry-After: 1`, API
1, `Cache-Control: no-store`, `application/json`, `Connection: close`, exact
single `Content-Length`). Any transfer coding/ambiguous 503 framing is refused;
other statuses and invalid bodies return to the existing assertions or fail,
transport errors propagate, and exhaustion is a test failure. No automatic
mutation retry or changed exact receipt/usage/RDF/backup assertions. The
candidate patch SHA-256 is
`e2cd75696ceae77a82b27c385867a8559b5cefeb9f8a7f6b21666b103b94155b`.

## Offline and hosted actual checks

The deterministic offline gate executed the old assertion against a controlled
200/used=20 (pass) and 503 carrying the archived body (refused). This was not
a Mac race reproduction. The new actual socketpair/HTTPResponse framing and
bounded-read tests exercised compatible compact/spaced busy bodies, four-attempt
exhaustion, malformed/duplicate/extra fields, other status/body, missing,
duplicate or changed headers, four ambiguous transfer-framing controls
(including matching TE+CL), transport/incomplete responses, invalid routes,
near-deadline and sleep-overrun controls. Ambiguous/invalid responses did not
trigger another request. No native engine/service started for the offline
gate; exit 0, no guard event, sampled peak RSS 21,815,296 B, sampled private
logical bytes 0, minimum workspace 6,124,748,800 B / temp 5,224,284,160 B.
Evidence manifest SHA-256
`428bb9a345d7c4391781e957f942512f6401fd40fca3821c272bc015a7aa417c`.

The exact [hosted Mac validation job 161043111050](https://github.com/oeljeklaus-you/TripleBit/actions/runs/52082742196/job/161043111050)
passed all 59 CTest tests and step 17, clean operator installation from source.
Both installed mixed crash-soak smoke profiles completed (64 items, two
5-second rounds at rate 2), including verified final restored usage/receipts:

| Profile / 配置 | Round quads / 每轮四元组 | Recorded batches / 回执批次 | Confirmed reads / 确认读取 | Restored sorted RDF SHA-256 / 恢复摘要 |
| --- | --- | ---: | ---: | --- |
| Single graph / 单图 | 82 → 92 | 20 | 118 | `903c682e660da03a10d47d529a0864f41ebda5adefb7735e5f1490c753066b19` |
| Multi graph / 多图 | 154 → 164 | 20 | 111 | `9daf6ec51e991c24b7374c7b75718af41dc303abeec4d6e2ff03701484789974` |

Both report installed binary SHA-256
`5d33d68dfbf401cbf0c984a8e5b8e27dc71c162995b0e61ce9850d9e109ad93e`.
The hosted decoded job log contained **zero** matching new strict receipt GET
busy-retry diagnostics. Successful hosted completion therefore does not
show the new policy taking a real retry on macOS; its deterministic controls
are separate evidence. Two other existing confirmed-replay checks reported
real pre-dispatch 503 and exact unchanged catalog/receipt/RDF; these are not
the new receipt GET retry.

The separate exact [main Mac job 161053461935](https://github.com/oeljeklaus-you/TripleBit/actions/runs/52085995109/job/161053461935)
also finished successfully. Its installed wheel SHA-256 was
`af76aacd868006c5abd3d53da5cfd37f07c18e72fa8f74fe65556c75c3c132a3`,
and the installed native binary SHA-256 matched the validation binary above.
Both smoke profiles again completed with 20 recorded batches each and the
same final restored quad counts and RDF digests as above. This separate main
run reported 111 confirmed reads for single graph and 114 for multi graph;
its log again had no matching new strict receipt GET busy-retry diagnostics,
while the two existing distinct confirmed-replay real pre-dispatch 503 checks
passed. This qualification does not establish performance, absence of a
slot leak in general, a production reliability guarantee or a new release archive.

## 中文摘要

原 `9a9485a` 主分支 Mac 安装混合崩溃测试在最终恢复后回执数量查询处失败，日志仅有
`busy / service queue is full` 响应体，未独立记录状态码与响应头。合法入队拒绝及回复
完成与资源释放间的时间差是相符解释，非已证明的具体因果。本次仅修改测试：原 15 秒
逻辑读取预算内，严格匹配完整 503 繁忙协议的相同回执 GET 最多 4 次，每次间隔 1 秒；
拒绝含传输编码的歧义帧、异常响应及传输错误；所有原有回执数、RDF、备份恢复和写入
断言保留，不增加写入自动重试。离线正反例和实际 HTTP 帧解析通过。

精确验证分支 `7ddb7db` 四项 CI 全通过；Mac 的 59 项 CTest 和源码干净安装步骤
通过，单图/多图两组最终恢复分别 92/164 条四元组、20/20 个回执批次及 118/111 次
确认读取，摘要见表。该托管日志未出现新增严格 GET 繁忙重试诊断，故不能认定真实
重试路径在 Mac 被触发；另有两次原有真实预分派 503 的确认重放测试，与新增 GET
策略不同。main 快进后同一提交的另行 CI（52085995109）五项均通过，其中 Mac 单/多图
再次精确恢复 92/164 条、各 20 批次，确认读取 111/114 次，恢复摘要及内核二进制与
验证分支一致。主分支实际安装 wheel 的 SHA-256 见上；日志仍无新增严格 GET 繁忙重试
诊断，有两项独立真实预分派 503 确认重放通过。这些是固定提交的源码安装与 CI 证据，
不涉及产品内核、性能、后续提交验收或正式发行资产变更。
