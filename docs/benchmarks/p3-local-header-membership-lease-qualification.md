# Local HTTP header and membership terminal lease qualification / 本机 HTTP 请求头与成员关系检查终止租约验收

This is scoped trusted-local correctness, not public-network or tenant
security certification, and not a latency or throughput benchmark.
The exact qualified source is `ef9df6f27a6b3008ea2421c53002776b17d1f406`
(tree `180c655b100f88d9b70cb1c465fda5d84b75c23c`, native executable
SHA-256 `dbdf1bed3f8c2ab46fb4be3c3d87584a9673d707dedbd3fb35552c712cd52907`).
Native build dependency hashes matched the previously qualified binary;
only Python HTTP behavior changed. All tests used fresh synthetic local
catalogs and disposable local credentials/certificates.

本验收仅针对受信任本机环境的正确性，并非公网或多租户安全认证，也不属于延迟
或吞吐压测。上述精确源码及原生二进制通过核对，原生构建依赖未改变；产品改动仅
在 Python HTTP 层。全部测试使用独立合成目录和一次性本机凭据/证书。

## Host/Origin authorization boundary / 请求头授权边界

On the unchanged runtime `bafd411f33a682962ae1f2dd77d325d227c63911`,
a deterministic actual HTTP and verifying HTTPS fixture sent individually
framed duplicate headers in both orders. An initial old-source run
observed six accepted-to-dispatch HTTP cases but stopped at an unrelated
fixture assertion: the valid bulk-export control lacked its required
graph selector. Its partial outcome is preserved; it did not reach the
TLS or final catalog invariant assertions. A test-only correction
supplied the required default selector and logged bounded status/code;
it did not change expectations, the native fence or product behavior.

The corrected old-source run completed all checks and failed its final
expected assertion. Six cases in each transport reached an instrumented
mutation dispatch fence (test-only 418, not a real native mutation):
identical duplicate Host, local-first conflicting Host, two distinct
valid local Host fields, identical duplicate Origin, local-first
conflicting Origin, and explicitly empty Origin. The five other cases
per transport were rejected with their existing typed 403. This
establishes ambiguous-header acceptance with a valid synthetic writer
credential, **not** an authentication bypass or browser exploitation.

The narrow remedy in `553f95a3e58981729afc923059ee7c5a9e597e69`
requires exactly one existing accepted Host value and either no Origin
or exactly one Origin equal to the local scheme and Host. Present empty
Origin now fails. Existing 403 host/origin errors and generic messages
are retained. Existing numeric loopback binding, API authorization,
credential checks, request limits, TLS pre-handshake handling and
bulk-export defense-in-depth checks remain unchanged.

| Actual focused cases / 实测用例 | Before / 修复前 | After / 修复后 |
| --- | ---: | ---: |
| Ambiguous headers reaching test dispatch fence / 到达测试执行拦截 | 12 of 22 | 0 of 22 |
| Typed 403 before dispatch / 执行前类型化403 | 10 of 22 | 22 of 22 |
| Valid singleton ordinary reads / 合法单值普通读取 | 8 exact | 8 exact |
| Anonymous valid-header controls / 合法头匿名请求 | 2 × 401 | 2 × 401 |
| Exact pinned bulk exports / 固定版本完整导出 | 2 | 2 |
| Duplicate bulk refusals / 重复头导出拒绝 | 14 × 403 | 14 × 403 |
| Attempted mutation IDs absent / 尝试写入ID均不存在 | 22 | 22 |
| HEAD and receipt inventory / HEAD与回执清单 | unchanged / 不变 | unchanged / 不变 |

After the remedy, all 22 rejected requests were audited as the intended
authorization-denial reason rather than reaching dispatcher; synthetic
credential/query/identifier material was absent from audit/service
output. The accepted local-first duplicate Origin bulk cases were already
rejected by its defense-in-depth check; they now return the consistent
origin error before route dispatch, still 403. The exact pinned bulk
result/digest and valid ordinary clients retained their behavior.

修复前在确立有效合成写入凭据的情况下，分别通过原始本机 HTTP 与校验
证书的 HTTPS 重现六种模糊请求头到达测试执行拦截（共12次，测试418，
没有真正执行原生写入）。第一轮旧源码测试有一个独立的导出测试构造错误，
已保留该次部分结果；仅补齐必要的默认图选择器后重新独立验收，最终在
期望的旧源码断言处退出1。修复不改变鉴权、环回绑定或 TLS 接入条件，
只要求 Host 唯一合法、Origin 缺省或唯一且准确匹配方案和 Host，空 Origin
不再视为缺省。修复后两种传输共22种拒绝场景均为403且无执行，授权拒绝
审计原因正确；合法读取、匿名401、严格导出选择、14个重复导出头拒绝、
22个不存在的写入ID及 HEAD/回执清单不变。该结果不是鉴权绕过证明。

## Completed membership inspection lease / 已完成成员关系检查的执行租约

The independent full TLS regression after the header-only remedy exited
zero. The full HTTP regression stopped later at an existing
subclass-membership fixture: expected a typed native 500 after removing
the selected synthetic graph file, observed typed 503 busy instead.
Both actual suite outcomes are retained. Inspection of unchanged
membership code found that it released admission and the shared
inspection lock only after sending the terminal response, unlike the
existing graph-info route. This motivated a **separate deterministic
regression**, not a retroactive proof of the exact earlier failure's
causal ordering.

That old membership runtime (header remedy present, membership unchanged)
was tested using completed actual native inspections and a one-shot
test gate immediately after the real terminal body write. Once a client
had fully consumed the response, the native child was already reaped
and its registered query absent; the gate paused only continuation
of the existing handler after the body. The next serial request was
sent once, not retried. The second case used an actual selected-file
error and restored the synthetic file before requesting again.

| Actual local inspection / 实测本机检查 | Old membership / 原实现 | Fixed membership / 修复后 |
| --- | --- | --- |
| Completed success, second serial request / 首次成功，第二次串行请求 | 200 → 503 busy, lease held | 200 → exact 200, lease released |
| Completed typed error, second serial request / 首次类型化错误，第二次串行请求 | 500 → 503 busy, lease held | 500 → exact 200, lease released |
| Genuinely active native inspection / 实际尚在执行的原生检查 | concurrent 503; first exact | concurrent 503; first exact |
| Peer disconnect before terminal body / 对端正文前断开 | cleaned; fresh exact read | cleaned; fresh exact read |

The old reproduction exited 1 at its intended final assertion; the fixed
reproduction exited zero. A genuinely active native child was observed
while the fixture held its own reader lock, and the concurrent refusal
did not launch an extra native child. A real abortive peer close exercised
terminal write failure and cleanup; the next actual read was exact.
Role denial 403, stale pin 409, unchanged HEAD/receipt inventory and
owned native reaping all passed before and after.

Only the shared membership handler changed. It releases its execution
admission permit and inspection lock idempotently after native completion
and bounded result validation, or before a terminal typed error response.
The finally block still releases on all exceptional paths. No other
route is changed; worker/connection admission continues to bound sends,
and native execution, query cancellation, resource limits, role,
pin checks and metrics remain. No release while a native operation is
active and no automatic retry, larger queue or generalized speedup claim.

请求头修复后独立完整 TLS 回归退出0，但当时的完整 HTTP 回归在旧成员关系
测试中观察到预期500、实际503 busy，保留该次失败。随后在未修改成员关系
代码的版本上单独构造确定性测试：原生操作已完成、子进程已回收、查询已
注销，实际响应正文已完整写出并由客户端接收，仅在原处理函数正文写出后
暂停其后续清理，再发一次串行请求。原实现成功200及图文件错误500之后
均因检查租约尚未释放而返回第二次503，修复后第二次均精确200。
真正处于执行中的原生检查仍拒绝并发请求503且不启动额外原生进程。
实际对端断开、后续精确读取、角色拒绝403、过期版本409、HEAD/回执不变
及进程回收均通过。旧确定性测试在预期断言处退出1，新测试退出0；
不把此前完整回归中的单次503事后归因为已证明的同一执行时序。

修复仅将共享成员关系处理函数的执行许可与检查锁，在原生操作完成且有界
结果验证后或发送类型化错误前幂等释放，并保留 finally 的异常清理。
连接准入仍约束响应传输，活动检查不提前释放，资源限制、角色、版本条件、
取消与指标保持；不扩容队列、不自动重试、不宣称普遍性能提升。

## Combined full regressions / 合并完整回归

On the exact qualified source above, the full TLS suite and full existing
HTTP/Python SDK suite both exited zero, including the new header and
membership regressions (the optional multipart Graph Store RDF parser
was unavailable and is not qualified). TLS also checked key permissions,
incompatible configurations, verified local read/write/operator access,
bounded handshake/admission, scoped confinement, shutdown and staged
commit/restart reconciliation. The existing subclass membership suite
and subsequent HTTP checks completed. Both suites ran under 600 s each,
CPU4, 4 GiB per-process address-space bound, sampled 1 GiB child-tree
RSS, 512 MiB owned logical files, workspace free >=5 GiB and scratch
free >=2 GiB. No guards triggered, both directly owned suite processes
were reaped without leftovers.

| Resource observation / 资源采样 | TLS | HTTP |
| --- | ---: | ---: |
| Peak sampled child-tree RSS, bytes | 94,633,984 | 278,413,312 |
| Peak sampled owned logical bytes | 31,227 | 42,033,563 |
| Minimum workspace free, bytes | 11,434,991,616 | 11,326,902,272 |
| Minimum scratch free, bytes | 5,224,275,968 | 5,224,275,968 |
| Samples / missed slots | 72 / 0 | 1,087 / 18 |

The maximum sampling gap in the HTTP suite was 1.357 s; sampled values
are not continuous maxima or a hard aggregate quota proof.
完整 TLS 与完整 HTTP/Python SDK 回归在上述精确合并源码上均退出0；
可选 multipart Graph Store RDF 解析器未安装，不计入通过范围。
两套均未触发保护，所属进程均回收无残留；HTTP 最大采样间隔1.357秒，
采样不等于连续峰值或硬总量配额。仅属本机合成正确性验收，未证明真实业务
安全、长尾、吞吐、最新安装制品或生产 SLA。
