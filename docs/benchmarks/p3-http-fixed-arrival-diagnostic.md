# Fixed-arrival HTTP / checkpoint-overlap diagnostic（固定到达率诊断）

Tested runtime: public source 5639a8817ee1f27de4ae09c422d02ecce090b8f4. This is one current-runtime synthetic quiet/overlap/overlap/quiet execution, **not** an optimization A/B, production SLA or competitive benchmark. No real business inputs or HTTP writes. Four fresh catalogs, each 1,203,002 logical triples in two graphs, one fixed 120-second schedule per arm (4,800 requests at 40/s): authenticated fixed point ASK and three-hop SELECT, positive/negative result strata, separate unauthenticated controls. Exact response criterion is within two seconds from intended arrival, independent of worker start. 15-second observation bound; a late exact result, generator miss or typed capacity refusal is not a deadline success.

| Arm | Offered | Started | Query offers | Exact ≤2s | Late exact | 503 busy | Generator misses | Expected 401 ≤2s | Whole-window offered P95 / P99 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Quiet 1 | 4,800 | 4,753 | 4,680 | 4,617 | 3 | 15 | 47 | 118 | 64.527 / not estimable |
| Overlap 1 | 4,800 | 4,771 | 4,680 | 4,641 | 3 | 7 | 29 | 120 | 42.219 / 124.686 |
| Overlap 2 | 4,800 | 4,735 | 4,680 | 4,607 | 3 | 6 | 65 | 119 | 61.583 / not estimable |
| Quiet 2 | 4,800 | 4,780 | 4,680 | 4,654 | 3 | 4 | 20 | 119 | 59.534 / 112.511 |
| Total | 19,200 | 19,039 | 18,720 | 18,519 | 12 | 32 | 161 | 476 | — |

All 161 generator misses were lateness (157 queries, 4 auth controls); zero generator-capacity misses, unexpected rejects, incorrect query results, transport timeouts/errors or resource refusals. Exact-by-deadline share = 18,519/18,720 = 98.926%. All 192 warmup checks succeeded, 62 native commands exited zero, all eight full version-pinned export and both-graph integrity checks matched the independent 1,203,002-row RDF oracle (75,394,153 bytes; SHA256 80df80e741651d041ef03885dc2ba677a4af7a202f8fd7739ad05c2d272c6d91). Both quiet HEADs remained unchanged; both checkpoint arms compacted the intended graph and published one new version. All four services exited cleanly, owned descendants reaped. Sampled peak child-tree RSS194,691,072 B (setup),75,026,432 B (live); logical private disk peak365,510,972 B; 3,332 resource samples; nine missed sampling slots and maximum observed gap 929.8 ms; no resource guard trip. These are sampled observations, not quotas or guarantees.

Whole-window P95 uses the rank over **all authenticated offered queries** in each arm, not just successful requests. P99 is unestimable when that rank exceeds exact results obtained by the deadline. These whole-window values include the many queries that occur outside the checkpoint span and must not be interpreted as checkpoint effect.

## Held matched-overlap qualification / 重叠诊断未通过样本门槛
Measured checkpoint command spans 6.543 / 9.183 s (native6.517 /9.165 s); both exact publication observed. Within measured span, intended-arrival matched quiet slots and separately counted actual started intervals were analyzed. Predeclared minimum40 offers and20 actual starts intersecting per point/hop positive/negative stratum, minimum100 offers for descriptive P99. First overlap arm had only29 offers for each negative stratum, so the diagnostic **completed but returned HOLD**; no retry or duration/rate adjustment to obtain more samples.

| Matched pair | Stratum | Intended offers | Actual started intervals intersect | Quiet → overlap offered P95 ms |
| --- | --- | --- | --- | --- |
| 1 | Point+ | 98 | 99 | 51.521 → 42.774 |
| 1 | Point− | 29 | 29 | held: insufficient evidence |
| 1 | Three-hop+ | 99 | 98 | 49.591 → 38.254 |
| 1 | Three-hop− | 29 | 29 | held: insufficient evidence |
| 2 | Point+ | 137 | 138 | 42.923 → 60.387 |
| 2 | Point− | 41 | 41 | 46.996 → 99.277 |
| 2 | Three-hop+ | 138 | 138 | 48.980 → 73.205 |
| 2 | Three-hop− | 42 | 42 | 49.099 → 59.116 |

Descriptive positive-stratum P99 only estimable in matched pair2: point64.317→85.950 ms, three-hop73.327→96.505 ms. One generator miss in first overlap pair's three-hop+ stratum, all other listed matched groups exact by D. The actual publication digest transition brackets were about200 ms, with only6 and1 authenticated started intervals intersecting those respective brackets. No inference about the publication instant or stable tail-latency effect. The first pair's positive P95 values improved and the second pair regressed; do not claim repeatable speedup or production tail guarantees.

中文摘要：本次同一运行版本在固定40请求/秒下完成四组共19,200次预定请求，18,720次为业务查询，其中18,519次在2秒内获得精确结果（98.926%）；12次精确但超时限，32次明确503繁忙，157次查询因生成调度过晚未发出。480次鉴权对照中476次正确401、4次调度遗漏。四组全窗口P95为64.527/42.219/61.583/59.534毫秒，按所有已安排查询分母计算，不是只统计成功请求。两次真实检查点均完成、全量RDF验证一致；首组负查询重叠样本仅29，低于预先规定40，故整体保留HOLD。匹配重叠结果一组改善另一组退化；这不是版本优化收益、生产P99、写入压力测试或实际业务验收，不能据此认定单机生产就绪。
