# Supplementary post-checkpoint read diagnosis / 检查点后读查询补充诊断

This is a **post-hoc descriptive analysis**, not a new benchmark, optimization
A/B, production throughput or tail-latency certification. It uses the same
replicated fixed-arrival synthetic observations on source
`bafd411f33a682962ae1f2dd77d325d227c63911` (aggregate summary SHA-256
`1142fa7bb321adc41713ba73f4451b153e93c046cc7c33365fb42c90bbe1f4f8`).
The prespecified checkpoint-overlap study remains **HOLD**; no new workload
ran, no pair was dropped, and no threshold or runtime setting changed.

## What was observed

Twelve independent 60-second arms offered 28,800 requests at 40/s, including
1,440 separate authentication/version-pin controls. Of 27,360 application
query offers, 26,496 returned exact RDF results within two seconds from
intended arrival, 32 returned exact results late, 237 received typed 503
busy, and 595 were not dispatched because the generator was late. The 595
query misses comprise 318 scheduler-wake, 232 executor-entry and 45
connection-start misses, not incorrect server results. Eight additional
version-pin controls received busy.

All 32 late-exact query starts were in the first approximately 1.202 seconds
of their respective offer windows, well before the overlap arms' checkpoints
began near ten seconds. The warm-up was sequential; each persistent engine
worker owns its native child and cache. This pattern is consistent with
initial cold worker replay, but the ledger does not identify individual
workers or cache hits and cannot prove that explanation.

The exact known busy response bodies distinguish 235 handler-admission
refusals from 10 early connection-level refusals, including the eight pin
controls. The matching handler log has 235 status-503 records. The body
fingerprints are SHA-256 of the compact fixed refusal body in
[`refusal_drain.py:22–25`](../../python/triplebit_http/refusal_drain.py#L22-L25)
and the corresponding normal JSON problem body emitted by
[`server.py:2177–2184`](../../python/triplebit_http/server.py#L2177-L2184).
For 200 of those 235 handler refusals, six *other client request intervals*
were active at the refusing request's start; for nine of ten connection
refusals, eight were active. This is a client-interval proxy, not a server
queue-occupancy sample. The service had four native engine workers, six
work-admission slots, and eight connection slots
([`server.py:977–995`](../../python/triplebit_http/server.py#L977-L995),
[`process_request`](../../python/triplebit_http/server.py#L1026-L1058)).
Only two of the 57 busy refusals in overlap arms had intended arrivals
inside actual checkpoint command spans.

## Separate post-command and post-publication observations

To reproduce the post-hoc selection, use all terminal records from each
paired arm, excluding the authentication and version-pin control strata.
For each of the six independent pairs, use the overlap arm's observed
checkpoint command end relative to its intended offer-window start.
Select every query slot whose intended arrival is in that arm's half-open
interval `[command_end - t0, 60 seconds)`, including unstarted and
unsuccessful offers; mirror exactly those slot indices in its paired quiet
arm. Pool all six matched selections. As a stricter separate observation,
start at the upper bound of the observed HEAD publication bracket instead.
For an offered-denominator percentile p, take index
`ceil(p × all eligible query offers)` (one-based) in sorted
scheduled-to-validated-completion times of exact results within two
seconds; if that rank exceeds the number of exact-by-deadline results,
the percentile is unestimable. No imputed or success-only latency is used.

| Post-hoc matched selection | Quiet → checkpointed exact / offered | Quiet → checkpointed missed / busy | Offered P50 ms quiet → checkpointed | Offered P95 ms quiet → checkpointed |
| --- | --- | --- | --- | --- |
| After measured command end | 9,198/9,599 → 9,490/9,599 | 319/82 → 109/0 | 34.003 → 4.063 | 302.993 → 19.264 |
| After upper publication-bracket bound | 9,169/9,570 → 9,461/9,570 | 319/82 → 109/0 | 34.047 → 4.063 | 304.316 → 19.281 |

All six individual post-command matched slot pairs had lower descriptive
P50 in the checkpointed arm; two quiet-arm paired P95 ranks were
unestimable, even though the pooled P95 was finite. This selection was
*not* a prespecified performance endpoint: do not treat it as a causal
checkpoint speedup or general performance claim. It is also distinct
from the original actual-command-overlap window. For context only,
pooling the four query strata by intended slots **during** the actual
command spans gives 1,782/1,801 quiet and 1,786/1,801 overlap exact within
the deadline, and descriptive offered P95 57.949 and 66.621 ms respectively.
The original prespecified per-stratum paired directions were mixed and
P99 qualification remains held. These phase observations cannot be
substituted for those gates.

## Mechanism to investigate, not a change to integrity

A representative quiet catalog's current default graph referenced an
8,540,421-byte base and one active 13,200,090-byte WAL segment; its
checkpointed counterpart referenced a 10,070,775-byte base and no active
WAL. Retired files are not active input. The profile already enables
scoped default replay reuse with persistent native children, rather than
spawning a child for each SELECT/ASK
([`server.py:1775–1795`](../../python/triplebit_http/server.py#L1775-L1795),
[`main.cpp:3120,3285–3291`](../../src/cli/main.cpp#L3285-L3291)).

Even a verified replay-cache hit takes a fresh catalog pin and rechecks the
entire base and all active WAL bytes. On this eligible graph that implies
approximately 21.74 MB of logical input hashing per hit in bounded 8 KiB
chunks, or roughly 826 MB/s at 38 query offers/s **if every offer hits**;
this is source/size arithmetic, not measured CPU usage, disk reads or
actual cache-hit rate. Cache misses run checked replay and revalidate
components before retention. A zero-WAL graph uses the ordinary checked
fresh path, without the replay-cache fingerprint path
([`snapshot.cpp:5071–5127`](../../src/storage/snapshot.cpp#L5071-L5127),
[`snapshot.cpp:5211–5292`](../../src/storage/snapshot.cpp#L5211-L5292),
[`snapshot.cpp:5334–5341`](../../src/storage/snapshot.cpp#L5334-L5341)).
This is a plausible state-dependent cost and a reason to measure queue
time, worker start/replay and hashing separately. It does not establish a
measured native bottleneck. Retain the existing
[verified replay reuse integrity contract](../http.md#experimental-verified-default-graph-replay-reuse):
no skipping hashes, trusting timestamps alone, weakening CRC or cancellation,
or increasing the worker/queue/resource caps based on these observations.

An operator may separately validate a manually scheduled checkpoint before
a quiet, read-only window using the existing bounded native command, after
checking backup/restore readiness, resource headroom, writer coordination,
exact version and integrity before/after. This is an optional operational
trial, not a recommendation to automatically checkpoint during traffic or
a guarantee that a real workload benefits. The existing opt-in automatic
controller is WAL-only and requires at least two segments; it does not
turn this single-large-WAL observation into an automatic full-checkpoint
policy. No automatic tuning, retries, cold-cost hiding or throughput
certification is proposed.

## 中文摘要

同一版固定到达率实验的补充事后分析显示：32 次精确但超过 2 秒的查询均在请求
窗口开始约 1.202 秒内启动，而非检查点重叠期间；595 次生成器过晚未发送，另有
237 次业务查询明确繁忙。检查点完成后的配对槽位描述性延迟较低，但这不是原先
预设的重叠指标，更不能据此下结论说检查点造成稳定加速。原重叠方向混合、P99
门槛未通过，整体仍保留 HOLD。源码表明含活跃 WAL 的验证缓存每次请求仍读取
完整组件并校验摘要，零 WAL 时走普通校验读路径；这是待测机制，不是实测
CPU/磁盘瓶颈。只建议在确认版本、备份、资源和并发写入条件后，独立验证安静读
窗口前的人工检查点，不调整自动维护或资源上限。
