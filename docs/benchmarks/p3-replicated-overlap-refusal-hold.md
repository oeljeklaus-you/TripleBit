# Replicated overlap diagnostic hold and connection-refusal contract / 重叠诊断暂停与连接拒绝契约

A separate replicated fixed-arrival diagnostic on tested predecessor
`cd0964e04497e972aefc0c351a1822a42de96788` was predeclared as six matched
quiet/checkpoint pairs of fresh 1,203,002-statement synthetic catalogs.
Each planned arm had 2,400 fixed offers at 40/s for 60 seconds: 570 each
positive/negative point and three-hop query, 60 unauthenticated controls
and 60 initial-version pinned named graph controls. A two-second exact
response deadline and fixed 15-second observation bound applied.
No automatic reoffer, retry, or rate/shape adjustment was allowed.

The first quiet arm completed, then the second arm stopped on an unexpected
response-contract violation. Ten subsequent planned arms were never
started. This is retained adverse correctness evidence, not a completed
paired latency study or a performance comparison. The earlier independent
[fixed-arrival diagnostic](p3-http-fixed-arrival-diagnostic.md) also remains
held for insufficient negative overlap samples and mixed measured directions.

| Observed category | Quiet arm (complete) | Second arm (partial) |
| --- | ---: | ---: |
| Offered / actual starts | 2,400 / 2,377 | 503 / 480 |
| Authenticated query offers | 2,280 | 477 |
| Queries exact within 2 seconds | 2,217 | 407 |
| Late exact queries | 3 | 3 |
| Typed query capacity refusals | 39 | 38 |
| Query generator late misses | 21 | 21 |
| Expected authentication 401 / exact pinned 200 | 58 / 58 | 12 / 12 |
| Auth/pin generator misses | 2 / 0 | 1 / 1 |
| Typed pinned capacity refusals | 2 | 0 |
| Unexpected response contract | 0 | 1 |
| Transport errors after guard shutdown | 0 | 7 |
| Not offered after stopping | 0 | 1,897 |

The unexpected response was an actual 503 for a positive point request;
the strict validator stopped at the `Cache-Control: no-store` check.
The actual body/code and precise header value were not captured, so the
event is **not** retroactively classified as a verified busy response.
The checkpoint had started but had not staged or published a new graph
before owned process cancellation; all 96 recorded HEAD observations
and the retained final HEAD digest matched the initial HEAD. The first
quiet HEAD stayed unchanged across 338 observations and both complete
version-pinned RDF proofs. The partial second arm completed its initial
full RDF proof; no final full RDF or complete paired overlap proof was
attempted after the stop. All owned process cleanup completed; no
resource-cap failure triggered. The sampled global disk peak was
495,533,090 B, sampled peak setup/live child-tree RSS 194,088,960 /
68,100,096 B. There were 661/272 resource samples in the two arms,
2/4 missed sampling slots, maximum gaps 0.662/0.831 seconds respectively.
These are sampled observations rather than hard aggregate quotas.
All retained synthetic catalogs and evidence were preserved.

## Independent correctness regression and narrow remedy

Source inspection identified the connection-level refusal response:
the bounded refusal drain and its immediate-close fallback both use
the same predefined HTTP 503 busy wire response, with the existing JSON
body, API-version, retry-after, content length and connection-close
headers. That pre-handler response lacked `Cache-Control: no-store`,
whereas the ordinary authenticated handler supplies it. This explains
the observed mismatch as a plausible response path, not a proof of the
unrecorded body.

A separate deterministic regression on parent
`6fc0e2c605304f96728a3aa271c702638608d358` forced both actual
connection-admission refusal branches with valid synthetic authenticated
recorded-write request bytes and occupied the existing connection
permits. The fallback was forced by filling all existing bounded drain
slots, without enlarging capacity. It required the exact complete
framed response (not graceful EOF after complete response, as the
documented best-effort immediate-close path may reset). An independent
wire assertion checked both response bodies/status/API version/retry
header/content length/connection-close and a unique no-store header.
Before the remedy, both actual branches delivered exact original 503
busy responses but failed the no-store check. No handler/native worker
was dispatched; HEAD bytes and receipt usage were unchanged and both
request IDs remained absent. After adding only the unique
`Cache-Control: no-store` header to the shared pre-handler response,
the same regression passed both branches with the other wire fields,
no dispatch and identical HEAD/receipt invariants preserved. The
existing refusal-drain regression also passed, including bounded
socketpair behavior, capacity and shutdown, the real connection-admission
overload endpoint and fresh exact read. The separately bounded full existing HTTP/Python SDK regression also completed with exit zero, including typed receipt/outcome, graph catalog, local-only access and authentication checks; the optional multipart RDF parser was not installed, so that optional parser path is not qualified by this run.

This does not widen queues, change authentication or parse refused
requests, and it does not relax the diagnostic's strict validator.
TLS pre-handshake connection handling is unchanged. The replicated
diagnostic was not rerun; no matched P95/P99, maximum throughput,
causal latency effect or production SLA is asserted. The remaining full
fixed-arrival overlap qualification is a separate gate.

## 中文摘要

在先前源码 `cd0964e` 上预先固定六组安静/检查点配对、40请求/秒的复测。
实际仅完成第一组安静窗口，第二组发出503次预定请求后，在一个正向点查的真实
503响应中检测到缓存头契约不一致并停止。第二组剩余1,897次未发出，后续十组
未开始；七次传输错误发生于保护停止后的自有连接清理。由于校验在缓存头处终止，
实际失败响应的正文和类型化 code 未保留，不能事后将其重新计作已验证的繁忙拒绝。
检查点仅启动未观测到发布，第二组 HEAD 前后摘要一致；没有执行其最终全量
核验。所有合成目录与证据保留，原固定到达率长尾诊断仍 HOLD。

独立源码核查发现连接级繁忙的共享503响应缺少 Cache-Control: no-store，而
普通鉴权处理器会提供该头。随后在固定父源码上独立、确定性地实际触发拒绝 drain
与立即关闭回退两条路径：修复前双方正文、503状态、API版本、Retry-After、
长度及关闭头精确，但均缺少要求缓存头；拒绝请求没有分派处理器或原生引擎，
HEAD 与回执使用量不变且两个请求ID均无回执。只给共享响应补充一次
Cache-Control: no-store 后，两条路径同样测试通过，其他协议字段及上述不变性
保持；现有拒绝回收回归及完整既有 HTTP/Python SDK 回归均通过（未安装可选 multipart RDF 解析器，该可选路径不在本次验收范围）。未重跑性能诊断，不宣称匹配重叠长尾、最大吞吐、
生产延迟保证或因果提速。
