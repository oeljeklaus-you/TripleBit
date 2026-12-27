# String-to-IRI percent-escape qualification / 字符串转 IRI 百分号转义验证

## Scope / 范围

[SPARQL 1.1 §17.4.2.8](https://www.w3.org/TR/sparql11-query/#func-iri)
requires `IRI()` (also `URI()`) to construct a valid absolute IRI from a
string, resolving relative references against BASE, and to leave an existing
IRI argument unchanged. [RFC 3987 §2.2](https://www.rfc-editor.org/rfc/rfc3987#section-2.2)
defines a percent escape as `%` followed by two hexadecimal digits.
This change checks that grammar after string unescaping, before IRI
construction/resolution. It does **not** decode, normalize or validate
every IRI, change RDF ingestion or Graph Store selectors, or claim full
SPARQL/RFC conformance.

该修复针对 `IRI()` / `URI()` 从字符串构造 IRI 时的百分号转义：先还原
字符串转义，再确认每个 `%` 后有两个 ASCII 十六进制字符，非法或不完整
时返回表达式错误；已是 IRI 的参数原样返回。保留有效转义的大小写和
词法区别，不做百分号解码、普遍规范化、完整 IRI 校验，也不修改 RDF
导入或 Graph Store 筛选器。本报告不是完整标准兼容性认证。

## Independent baseline / 独立基线

The fixed 12-row VALUES query uses both constructors, `BOUND` and
`COALESCE` to observe the error as an unbound projection rather than a
dropped solution. Its SHA-256 is:

`b7f214ffcd692e9efa2cbad22d55a57dd2c2e933c8824433582e2f1e43994fec`

Apache Jena TDB2 5.4.0 returned all 12 exact typed ordered rows. The preceding
TripleBit runtime returned byte-identical JSON across native eager,
1 MiB disk and real managed HTTP disk reads, but only six of 12 matched the
reference on each path. The six malformed absolute/relative strings
containing `%ZZ`, `%` or `%2` were incorrectly bound to IRI values:
`BOUND` was true and `COALESCE` returned the malformed IRI. Jena instead
left both constructors unbound, returned false, and selected the fallback
IRI. All six valid controls matched, including `%2F` distinct from `/`,
BASE-relative `%2e/g`, Unicode, fragment and existing-IRI argument.

独立参考引擎 Jena 5.4.0 的 12 行类型、顺序与期望完全一致。旧版
TripleBit 三种查询路径结果字节完全一致，但各只匹配参考结果 6/12 行：
三个绝对及三个相对非法转义被错误绑定，导致 `BOUND` 和 `COALESCE`
同时错误；六个有效对照全部一致。该基线为合成只读查询，不涉及用户数据。

| Baseline identity / 基线标识 | Exact value / 精确值 |
| --- | --- |
| Public source / 公开源码 | `ea24dd45cf214f99d5b4bd9d602a4a084fb21dda` |
| Native build source / 原构建源码 (same runtime trees) | `cc02908de966f2510c28f85e6e0e9f210d494c45` |
| Native CLI SHA-256 | `39b46f593ec9290a147826c13faf35832971c7e84a6519ce0284c961440b0608` |
| Jena archive SHA-256 | `290a0128f01eb4a237c925afb119f9cabb5fe53e657568aa286ad10caf0eff84` |
| Jena result JSON SHA-256 | `da036be306e6c125bee82466505f76f29f73c06763a2823a95d7bd857a08fafc` |
| TripleBit baseline result JSON SHA-256 (all three paths) | `5db88a9cb9e9cbde387a99db432d1db1a24527a6990c2b175b058edb1d99262e` |

The initial reference setup was held before SELECT: an erroneous harness
1 MiB file limit caused the TDB loader to refuse its 8 MiB mapped segment.
The successor restored the already specified 16 MiB fixture-file limit and
independent 1 MiB output capture; all three reference commands completed.
The initial native harness was separately held before any workload because
it compared raw compiler `../` include spellings instead of normalized tracked
paths. Its reviewed checker-only successor required the exact dependency
bytes and normalized, contained paths. Both initial adverse outcomes remain
recorded; neither was a query result. The complete reference/native attempts
passed their original limits and reaped all three/five owned children.
The old standalone snapshot and managed four-file catalog including HEAD were
unchanged by reads.

初始参考试验在 SELECT 之前因错误的 1 MiB 文件限制停止（TDB 需映射
8 MiB 文件）；后续仅恢复原定 16 MiB 文件限制及独立 1 MiB 输出限制。
初始原生试验因依赖路径中 `../` 的校验器问题，在执行查询前停止；
后续仅修正依赖路径校验并保持原始字节校验。保留这两次失败记录，
不将其解释为查询失败或丢弃的性能样本。完整试验均未触发资源保护，
三个及五个子进程全部回收，独立快照与四文件托管目录（含 HEAD）未改动。

## Candidate correctness / 修复后的实际验证

The candidate was rebuilt with GCC 14.2.0: all 23 original object/dependency
pairs and 68 normalized source dependencies were verified, 22 immutable
objects copied byte-for-byte, only `algebra.cpp` recompiled, and both CLI
and engine binaries linked. The new dependency file matched the original
except its output target. The compile had two existing warnings; both links
exited zero. Build guards passed (peak child-tree RSS 535,859,200 bytes;
logical files 19,874,415 bytes; minimum workspace free 8,346,103,808 bytes and
temporary free 5,213,630,464 bytes; 365 samples, two missed sampling slots;
three owned children reaped, no leftovers).

候选版本只重编译一个代数执行单元，其他 22 个对象文件保持字节一致，
分别链接 CLI 与引擎测试程序，源文件、依赖和产物校验通过。编译存在两条
既有警告，链接成功。构建资源保护未触发，全部三个子进程回收。

| Candidate identity / 候选标识 | Exact value / 精确值 |
| --- | --- |
| Source / 源码 | `4e3ced34d6b47dab40cab46ae7dc4c3d2a8bb54e` |
| Source tree / 源码树 | `ca2a9d396cd7776d47a1e6d5edddd232c1f8eca0` |
| CLI SHA-256 | `e8ed9989a9676f8d74a9a9aee5d3c70f8cc2c1400bea7b5d35d235325ecfc398` |
| Engine test binary SHA-256 | `02ff87fafaabb2ed74c3133596acf687bc3f907c811be4eee08069da380a14f8` |
| Build manifest SHA-256 (52 files) | `97431c8406ffbe02cefd5d8445e2cb9529242e3a04aa761ac4d2fedc91d43008` |
| Correctness evidence manifest SHA-256 (8 files) | `9c173eda4edf46849c3478a62538e2dcbbae0c4e1b980ddd1bce9e1d53813584` |

The new regression uses the same reference query plus eight further typed
rows: adjacent escapes, mixed hex case, overlapping percent signs, non-hex
and non-ASCII hex lookalikes, and percent signs introduced by SPARQL string
Unicode escapes. All 20 typed rows matched the exact expected results on
each path, and reads did not change the direct snapshot or the managed
catalog inventory. The existing real managed HTTP helper reported a
pre-existing Python syntax warning and two HTTP 200 responses; the test
completed normally.

新增回归复用原 12 行查询，并补充八行相邻转义、大小写、重叠百分号、
非十六进制字符、非 ASCII 近似字符以及 Unicode 字符串转义场景。
三种路径各 20 行全部匹配预期，查询前后独立快照和托管目录一致。

| Actual stage / 实际验证阶段 | Exact result / 精确结果 |
| --- | --- |
| IRI eager + disk + managed HTTP | 60/60 typed rows (20 × 3), exit 0 |
| Full native engine suite (incl. BASE and aggregate execution) | Passed, exit 0 |
| Existing AVG eager/disk | 50 exact query-path cases (25 × 2), exit 0 |
| Existing AVG managed HTTP JSON + Python SDK TSV | 100 exact query-path/format cases (25 × 2 × 2), exit 0 |
| Existing SUM eager/disk | 62 exact query-path cases (31 × 2), exit 0 |
| Existing SUM managed HTTP JSON | 62 exact query-path cases (31 × 2), exit 0 |

Six sequential stages completed under the 900 s total ceiling, 4 GiB
per-process address-space, 1 GiB sampled child-tree RSS, 512 MiB logical,
16 MiB file/log and separate 5 GiB workspace/2 GiB temporary free floors.
Actual peak RSS 72,617,984 bytes; logical 5,467,328 bytes; minimum workspace
free 7,769,964,544 bytes and temporary free 5,212,286,976 bytes. There were
986 samples, 10 missed sample slots (maximum gap 1.130 s); all six owned
children reaped without leftovers. No guard tripped.

六个阶段均在原定资源限制内完成：峰值子进程内存 72,617,984 字节，
逻辑文件 5,467,328 字节，工作区及临时空间最低可用量分别为
7,769,964,544 和 5,212,286,976 字节；986 次采样有 10 个错过的
采样间隔（最大间隔约 1.130 秒），全部六个子进程回收，无保护触发。

**Limits / 限制:** This was a bounded, synthetic correctness qualification,
not a performance experiment, production acceptance, or a full IRI
validation/normalization claim. Jena was executed only for the original
12-row reference before the repair, not rerun against the current
candidate or the eight additional cases. The candidate is a native local
build at the stated source, not a release or cross-platform certification.

本报告仅说明上述合成正确性验证，不是性能实验、生产验收或全量标准
兼容性认证。Jena 仅在修复前执行原 12 行参考查询，未对候选版本或额外八行
重新运行；候选产物不是正式发布版本，也不代表跨平台认证。
