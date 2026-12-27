# Guarded recorded-write terminal lease qualification — HOLD

**Scope:** bounded synthetic Linux local correctness only. Baseline source
`6f2ab9a7483de2f749cf4e730df4cfab0060d9d7`, candidate
`cccee11a3b9f1ca704ab81abc7e46994b7ea8792` (tree
`b8449c2b879e426ef751c6f1a324c9a9c15f384d`), both using native CLI SHA-256
`e8ed9989a9676f8d74a9a9aee5d3c70f8cc2c1400bea7b5d35d235325ecfc398`.
The later docs-only public source `7ec991a` has the same baseline runtime.
The candidate has **not** been merged or released. No latency or production claim.

## Actual scoped results

- Baseline deterministic reproduction, exit 0: a real native guarded commit
  completed, its child exited and the client received exact HTTP 200. While
  only the response handler was paused after the complete terminal body write,
  both execution locks remained held. A serial identical ID/version/body replay
  returned actual typed 503 before native dispatch. After cleanup, replay
  returned the same durable receipt and left all catalog bytes unchanged.
  A genuinely active native guarded write still correctly refused an overlapping
  attempt with 503. Two logical writes produced exactly two durable receipts
  and six RDF rows; no duplicate publication or data loss was observed.
- Candidate focused gate, exit 0: the narrow handler adjustment releases its
  four execution resources before sending a completed, validated terminal
  response. Actual completed 200 allowed byte-identical replay 200 and a
  fresh correctly fenced write 200 while the first response handler was
  paused. Validated SHACL rejection 200 and stale-version 409 each allowed a
  separate exact replay without creating erroneous receipts or changing RDF.
  Genuinely active native execution continued to return 503 before dispatch;
  an actual deliberate peer reset after headers was followed by exact durable
  replay and complete cleanup. Four durable receipts and eight exact RDF rows,
  rejected IDs absent, authorization unchanged, all owned children reaped.
  Preview admission was unchanged; terminal socket sends remain connection-limited.
- Standalone TLS suite, exit 0: all 22 malformed Host/Origin mutation IDs absent,
  exact pinned HEAD and receipts unchanged, verified TLS controls, startup
  refusals, overload/admission/shutdown, graph confinement and staged native
  atomic commit/original-fence restart replay passed.

## Full HTTP remains unqualified

The first exact full-suite run exited 1 at the existing owner-only authentication
startup negative. The subprocess exceeded its original five-second deadline;
its captured stdout/stderr and actual file mode at failure were unavailable
in that traceback. Neither acceptance nor the cause of timeout was established.
A separate deliberate paired diagnostic (baseline and candidate) then verified
actual mode 0644 using matching lstat/fstat owner and file identity. Both
launchers exited 2 within the same five-second deadline, empty stdout, no
listener marker, and the exact same expected owner-only refusal. This result
confirms the isolated case, not a retrospective full-suite pass or proof of the
earlier timeout's cause.

One distinct successor replayed the unchanged full HTTP suite with the same
candidate, native binary, order, deadlines and resource limits. It passed the
prior authentication point, TLS and membership terminal controls, staged
multi-graph atomicity, lost ACK/restart exact restage and real HTTP/verified
HTTPS SDK checks, and recorded receipt/capacity/lookup/reopen tests. It then
exited 1 at the existing staged `recorded_write_execution_timeout.py:171`
second explicit `handle.commit()` after a successful normal staged attempt.
The dedicated recorded execution timeout in that fixture was 900 ms. The
actual exception was `StagedTransactionOutcomeUnknown`; the response status
and cause fields were not recorded by the traceback. No conclusion about
cause, timing or publication is warranted. This is not the guarded endpoint
under repair. The later guarded/preview portions and optional ordinary RDF
parser check were not reached. No additional full-suite retry is planned.

Both full-suite failures remain adverse evidence. None is overwritten or
reclassified as a pass. The narrow focused and standalone TLS gates passed,
but the full HTTP acceptance and product publication remain **HOLD**.

## Uncertainty and bounded evidence

A busy refusal before dispatch proves only the current attempt was refused.
An earlier ambiguous submission may already have published. A caller should
retain the original owner, ID, version and exact bytes/manifest. For ordinary
recorded writes, inspect the original durable receipt. For staged writes,
volatile session status is not a receipt lookup: restage the same exact plan
in reconciliation mode if necessary, then repeat the original commit. A
subsequent busy response or missing receipt does not prove earlier rollback. Existing staged SDK tests cover sticky uncertainty,
actual lost acknowledgement and exact original-fence restart replay. The
current repair does not change the error categories, automatic retry policy,
receipt protocol, or data durability semantics.

All guarded executions used the original safety floors (5 GiB continuing
workspace and 2 GiB separate temporary space) and 4 GiB address-space limit;
focused baseline 300 s/1 GiB sampled group RSS/1.5 GiB private logical limit,
candidate focused 300 s and suites 600 s each, 1 GiB sampled RSS and 512 MiB
private logical limit. All observed guard records show no guard trip and zero
remaining owned children. Both full failures are test failures despite clear
guard records. Successor sampled peak RSS 227,090,432 bytes, private logical
14,992,272 bytes; 58 missed sample slots and maximum sample gap 3.474 s.
These sampled observations are not a hard instantaneous bound and cannot
establish a causal explanation for the failed replay.

| Actual evidence | SHA-256 of evidence manifest |
| --- | --- |
| Baseline | `31da676ae672b73d7f7f66cef995c6f8e7347475ff61b92330f02a8084605bf0` |
| Candidate focused | `caee6caec8623bce860db82b86b13a464296c5058c66ce33ccf250cd32c878b7` |
| Candidate TLS | `12fd42976def6b71ca7fac34e95e110656e0fa6ff05cdd2f927de3fe38314061` |
| First full HTTP HOLD | `b399b32ae7988e0efcd83b062300e877be59e2855c6fff021e28d751c78eab68` |
| Owner-only paired diagnostic | `8a77e5fa41f881c9eb89de6f6e11096085fa0cd1b00563555f44303f2068cfaf` |
| Successor full HTTP HOLD | `b3467368ee7300955e33087240841e7d7335bb1c043553a6e066d7ca1abbfdcd` |

## 中文摘要：定向通过，整体验收 HOLD

源码基线 `6f2ab9a`、候选 `cccee11`，使用上文所列同一精确原生制品；后续仅文档
更新 `7ec991a` 与基线运行时一致。旧版在真实受保护写入已经返回 HTTP 200、原生子进程
退出后，终态发送后的处理线程仍持有写入/检查锁，紧接着相同 ID、版本、字节的请求真实
返回类型化 503，未分派新原生任务。释放后精确重放返回同一持久回执。两个逻辑写入仅
产生两个回执、六条 RDF，无重复提交或观察到的数据丢失。真正执行中的并发拒绝仍合理。

候选仅收窄该处理函数的资源释放时机。定向验收实际通过：终态 200 后相同重放及新原版本
约束写入均为 200；SHACL 拒绝 200 和过期 409 后已有回执重放准确；真正执行中仍 503；
真实客户端断连后精确回执重放并清理完成。四个持久回执、八条 RDF、被拒绝 ID 无回执、
权限及全量状态核对准确，无重复提交、遗留子进程。预览并发规则未改，发送连接仍受限制。
独立 TLS 整套也实际退出 0，包括 22 个非法请求未产生回执、权限/启动保护、并发与停止、
图范围及分阶段事务重启重放。

完整 HTTP 首次在原有认证配置权限反例因五秒启动超时退出 1，无法确认原因或是否实际接受。
独立配对反例核实真实 0644 权限后，基线与候选均在同样五秒内正确退出 2，标准输出为空、
无监听就绪标记，错误诊断字节相同。这不追溯消除首次失败。唯一独立后继完整测试通过原
认证点及 TLS、成员查询、分阶段事务和 SDK 丢失确认/重启重放、回执等较早测试，但在既有
分阶段写入执行超时用例第二次显式 `commit()` 抛出 `StagedTransactionOutcomeUnknown` 后
退出 1；用例原有专用执行期限 900ms，实际错误状态及原因字段未被异常堆栈记录，不能推断
故障原因。该用例非当前修复的受保护写入路由。后续受保护写入、预览及可选普通 RDF 解析器
测试未到达，不能计为通过或跳过。两次完整失败保留，不再重试。

对调用方：后续繁忙拒绝仅证明本次尝试未分派，先前不确定提交可能已发生。保留原所有者、
ID、版本及精确字节/清单。普通带回执写入应核对原持久回执；分阶段写入的临时会话状态不是
回执查询，必要时以恢复模式重新提交同一精确计划，再重放原提交。不能因后续 503 或回执未
观察到就认定之前回滚。
现有错误语义与不自动重试策略未改。资源采样与精确证据摘要见上文。定向及独立 TLS 通过，
但完整 HTTP 和候选合入/发布仍为 **HOLD**；不声明生产就绪、因果归因或性能改善。
