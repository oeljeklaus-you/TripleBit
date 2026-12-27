# AVG expression-error compatibility qualification / AVG 表达式错误兼容性验收

This is a deliberate, scoped SPARQL 1.1 aggregate compatibility change,
not a performance result, full SPARQL conformance claim or an assertion
about the eventual SPARQL 1.2 specification. Tested source:
`cc02908de966f2510c28f85e6e0e9f210d494c45` (tree
`f7c7f0948b31f283662e7096832da03a988392ed`, parent
`d696360aafd904760797f0031d5df37b7a4a435e`).

本次为有意实施的有限 SPARQL 1.1 聚合兼容性改动，不宣称性能提升、
完整 SPARQL 标准兼容或最终 SPARQL 1.2 行为。实测源码见上述精确版本。

## Reference-first evidence / 参考引擎先行证据

The [SPARQL 1.1 algebra](https://www.w3.org/TR/sparql11-query/#aggregateAlgebra)
(§18.5.1 ListEval and set functions) preserves expression errors; COUNT
drops them, and AVG is derived from SUM and cardinality except for a
truly empty input. The earlier [SUM correction](p1-sum-expression-errors.md)
intentionally retained the former bound-only AVG policy. This is
therefore an explicit change to that documented policy, not an
undocumented regression in the previous release.

An independent actual reference-first diagnosis on public
`7476d01dfd56112311c5f63441055d6fc837775a` (native executable
`dbdf1bed3f8c2ab46fb4be3c3d87584a9673d707dedbd3fb35552c712cd52907`)
compared fixed explicit typed expectations for the prior policy and
strict 1.1 interpretation, native eager/disk and Apache Jena TDB2
5.4.0. The predeclared 25-case study is **HOLD**, not a complete pass:
23 cases completed (16 discrepancies, 7 controls), then the 24th
reference command exceeded its unchanged 15-second command deadline,
was terminated, and the last case was unstarted. The incomplete case's
native raw output was not retained; no result or cause is reconstructed.
An independently declared two-case follow-up of only the remaining
lane-boundary queries, with the same source, reference, queries,
expectations and guards, completed both. The first study remains
interrupted; the two runs are not represented as one completed run.

Across the completed observations, 18 error cases had the prior native
bound-only result and Jena's strict 1.1 result; all seven controls
matched both expectations. Representative actual results:

| Input / 输入 | Prior native AVG / 旧原生 | Jena 5.4.0 AVG |
| --- | --- | --- |
| Only UNDEF / 仅 UNDEF | integer 0 | unbound |
| 2, 4, 6, UNDEF | decimal 4.0 | unbound |
| DISTINCT 2, 2, 4, UNDEF | decimal 3.0 | unbound |
| OPTIONAL absent / OPTIONAL 缺值 | decimal 2.0 | unbound |
| Division by zero mixed with valid inputs / 有效输入和除零混合 | decimal 2.0 | unbound |
| Term lane 69 / 末分批列 | decimal 2.0 | unbound |
| Binary-expression lane 69 / 末分批表达式 | decimal 6.0 | unbound |

Companion counts matched. The controls include truly empty group
behavior, valid DISTINCT/numeric promotion, explicit COALESCE and
nonnumeric input errors. The reference agrees with the selected 1.1
interpretation here; its observations are not themselves a normative
specification. An evolving 1.2 draft is not used to redefine 1.1.

原版本明确保留仅对已绑定值取平均的 AVG 行为。根据 SPARQL 1.1 聚合代数
解释，表达式错误应参与错误传播，COUNT 例外。先在旧源码上预定25个查询
对照原生 eager/disk 与 Jena 5.4.0；完成23个，16个实际差异、7个共同
控制；第24个 Jena 命令达到原定15秒期限而终止，第25个未开始，旧实验仍
HOLD。不补写缺失原始结果，不推断超时原因。随后仅针对原定最后两个
分批边界查询另作独立、有界对照，两者均重现相同差异。两次完成的观测中
共18个错误场景原生符合既有政策、Jena 符合选定1.1解释，7个控制共同吻合，
不将两个独立实验表述为一次完整25例对照或把参考实现视为标准本身。

## Narrow change and actual qualification / 窄改动与实际验收

The shared accumulator now marks AVG failed on an erroneous/unbound
expression input, alongside SUM. The existing scalar, typed batched and
DISTINCT handling share that decision. Other aggregate policies,
COUNT, a truly empty implicit AVG (integer zero), valid numeric
promotion, RDF lexical DISTINCT identity and all existing workspace and
spill limits remain unchanged. An explicitly grouped empty result
still has no rows.

A fresh GNU C++ 14.2.0 Linux build using standard Make, one compiler
job, `-O2 -std=c++20 -Wall -Wextra -Wpedantic`, linked the native and
engine test binaries with the existing pthread, crypto and PCRE2
libraries. All 23 object/dependency pairs were captured. Executable
SHA-256 values:

- Native: `39b46f593ec9290a147826c13faf35832971c7e84a6519ce0284c961440b0608`
- Engine tests: `db308c0b8bc5e16970cb4ecd845c905a72eb5ed269df9c6c33777fa6c93a16fc`

Five separately bounded, sequential correctness stages all exited zero:

| Actual gate / 实际验收 | Result / 结果 |
| --- | ---: |
| Full native engine tests / 完整原生引擎测试 | pass |
| 25 AVG cases, eager and disk / AVG 双执行器 | 50 exact |
| Managed HTTP JSON and Python SDK TSV, reuse off/on / HTTP 与 Python SDK | 100 exact |
| Existing 31 SUM cases, eager and disk / 原 SUM 双执行器 | 62 exact |
| Existing SUM managed HTTP, reuse off/on / 原 SUM HTTP | 62 exact |

The full engine suite asserts valid bound-only FILTER expression,
lexical DISTINCT identity, numeric promotion, error isolation across
groups and unaffected COUNT; actual 64 KiB scalar fallback (no numeric
batch), 128 KiB grouped group/DISTINCT/replay spills and 64 KiB late
DISTINCT/replay spill all pass the explicit assertions. The 25-case
strict typed oracle retains the independent fixed query and expected
rows from the reference-first investigation. The candidate's tests
did not rerun Jena. Both managed AVG JSON/SDK and SUM HTTP fixtures
verify exact results with byte-identical HEAD after each query.

Build scope: CPU0–2, one job, 900 s bound, 4 GiB per-process AS,
3 GiB sampled child-tree RSS and owned logical limit. Correctness
scope: same CPUs, 600 s aggregate, 240 s engine / 120 s per Python
stage, 4 GiB per-process AS, 1 GiB sampled child-tree RSS and 512 MiB
owned logical limit. Both required continuing workspace free >=5 GiB
and independent scratch free >=2 GiB. Neither guard triggered; all
owned children reaped, no leftovers. Build sampled peak RSS
1,217,617,920 B, logical files 29,538,988 B, 3,497 samples and 13 missed
slots, maximum gap 1.167 s. Correctness sampled RSS 73,252,864 B,
logical files 6,285,306 B, minimum workspace/scratch free
8,978,190,336 / 5,218,893,824 B, 831 samples / 5 missed slots, maximum
gap 0.970 s. Sampled values do not prove continuous maxima or hard
global quotas; no benchmark timing is claimed.

修复仅在共享累加器错误处理时对 AVG 与 SUM 一并传播错误，不变更其他聚合、
COUNT、真实空隐式组的整数0、合法数值提升、RDF词法 DISTINCT 或已有资源
边界。原生全量引擎测试通过，明确验证64 KiB标量非分批、128 KiB分组及
DISTINCT/回放溢写、64 KiB末尾错误溢写，保留其他分组与 COUNT。
25个 AVG 查询在 eager/disk 得到50个精确结果；管理 HTTP JSON/Python SDK TSV
在复用关闭及开启时共100个精确结果；既有 SUM 原生和 HTTP 分别62个精确结果，
读请求逐个保持 HEAD 字节不变。新修复未重跑 Jena。标准 GNU C++14.2.0
单作业新构建通过，五阶段均退出0，构建及测试资源保护未触发、
所属进程全部回收无残留。构建采样RSS峰值1,217,617,920 B，私有文件
29,538,988 B，3,497次采样/13漏采/最大间隔1.167秒；正确性测试RSS
73,252,864 B，私有文件6,285,306 B，工作空间/scratch最低可用
8,978,190,336 / 5,218,893,824 B，831次采样/5漏采/最大间隔0.970秒。
这些是采样，非连续峰值或硬总量证明。

## Migration / 迁移

For deliberate bound-only variable averages, add `FILTER(BOUND(?v))`;
this changes the input solutions of **all** companion aggregates, so
use a separate grouping query/subquery if their input domains must
differ. `AVG(COALESCE(?v,0))` explicitly includes missing inputs as
zero instead. The earlier release's behavior and evidence remain
unchanged. No new syntax, broad interoperability or production SLA
follows from this qualification.

若需旧的仅绑定变量求平均，请显式 `FILTER(BOUND(?v))`：过滤会作用于
所有伴随聚合的输入，若输入域不同，应使用单独分组查询或子查询。
若缺值需计入为零，显式使用 `AVG(COALESCE(?v,0))`。
旧发行版原行为与证据保持，不宣称新语法、全面兼容或生产 SLA。
