# Changelog

## Unreleased

- Eager in-memory semijoin domain reduction uses exact subject/predicate and
  object/predicate degrees for existential checks when the opposite endpoint
  is unconstrained and does not already have a candidate domain. Repeated
  variables, fixed opposite endpoints, variable predicates and disk/WAL
  views retain the existing scan path for those checks. In one controlled
  synthetic single-reader ABBA, eligible SO/OS queries gained 57–69% timed
  throughput and reduced P95 by 35–39%; all four adverse/control shapes
  stayed within the predeclared 5% P95/throughput regression threshold in
  both order pairs. See the [long interleaved qualification](docs/benchmarks/domain-degree-long-abba.md)
  for exact scope, raw metrics, P99 observations and limitations. This is not
  a claim about HTTP, persistence, writes, concurrency or production traffic.

- Eager semijoin reduction also coalesces eligible candidate keys within
  compressed predicate chunks when a distinct opposite endpoint already has
  a nonempty domain. It checks exact witnesses and uses the original point
  scan for unresolved/rejected clusters and unsupported shapes. Standalone
  buffered synthetic read testing showed clustered QPS 2.01–2.08× and
  split-boundary QPS gains of 16.6–18.4%, with sparse/broad controls within
  the 5% P95/throughput regression threshold. A broad-control P99 tail
  regression remains disclosed in the [buffered qualification](docs/benchmarks/domain-chunk-buffered-abba.md).
  The standalone measurements are not additive with the exact-degree result.

## 0.15.0 (Preview)

**Preview milestone.** The Linux-only volatile memory session is experimental;
it is not a durable database or public multi-writer server. The internal
immutable generation owner is an internal source preview: pinned readers
may continue while a single writer stages a new graph version, subject to
reader and generation bounds. The packaged Linux memory-session CLI still
runs a serial frame loop; the separate resident-preview archive adds a
read-only memory worker, not a concurrent M1 API.
DATA-only memory writes avoid cloning derived endpoint postings and statistics
before rebuilding them. Authoritative graph structures are still copied and
the derived postings are still rebuilt on a change.

Controlled synthetic evidence (not a production guarantee): the internal
eight-reader comparison showed 2.05–2.17 times read-only throughput vs the
serialized control, with long-query P95 reduced by about 54–60% in those two
matched runs. Single-reader overhead increased. In the separate same-source
macro-off/on 65,536-triple volatile wire tests, the median write latency for
distributed endpoints decreased 46.5% for existing IDs and 51.3% for new
lexical terms; dense endpoints decreased 3.7% with mixed blocks. The four
workloads used eight measured requests per arm (1,064 exact protocol
verifications); these small samples are not P95 or concurrent-write results.

中文：v0.15.0 是易失内存引擎预览版，内部不可变图版本让读者持有旧快照，
单写者可同时准备新版本。S3 的 DATA 写入路径省去即将重建的派生索引复制，
目前仍会复制权威图数据并重建索引。上述数据是同机合成负载对照，
并非 HTTP、持久化、多写者或生产性能承诺。其余实验方案暂未纳入。

- Optional read-only [doctor](docs/doctor.md) included in matching Linux/macOS
  source packages, with exact manifest and executable pins; the separate
  [d01f18f Linux CI artifact](docs/benchmarks/p3-linux-package-d01f18f-qualification.md)
  passed independently verified installation and bounded synthetic checks.
  Existing v0.14.0 release assets do not change. The current Mac package is
  not independently qualified.

- SPARQL `IRI()` and its `URI()` synonym reject incomplete or non-hex
  percent escapes when constructing an IRI from a string. They preserve
  valid escape spelling, existing IRI arguments and BASE resolution.
  This is an expression-error fix, not a change to RDF parsing or IRI
  normalization.

- **AVG compatibility change:** ordinary and DISTINCT AVG now preserve
  expression errors (including missing OPTIONAL/UNDEF values) as an
  unbound aggregate result, matching the SPARQL 1.1 aggregate-error
  interpretation rather than the previous bound-only policy. A truly
  empty implicit group still returns integer zero; COUNT, valid numeric
  promotion, lexical DISTINCT keys and other aggregate policies are
  unchanged. For deliberate bound-only variable averages, filter
  `BOUND(?v)` (affects all input aggregates); to count missing inputs as
  zero, use `AVG(COALESCE(?v,0))`. No claim about a final SPARQL 1.2 policy.

- Graph Store URI selectors reject malformed percent escapes, invalid
  UTF-8, raw fragments and unescaped non-ASCII targets before native
  graph dispatch, preventing unintended aliases to a different existing
  graph while retaining valid percent-encoded Unicode and IRI escapes.
  See the [lossless selector qualification](docs/benchmarks/lossless-graph-selector-qualification.md).

- An [opt-in local managed disk bulk TSV export](docs/http.md#opt-in-managed-disk-bulk-tsv-export)
  returns a complete version-pinned single-graph SELECT spool with an
  independent 1–64 MiB cap, exact length and SHA-256, and bounded shared
  admission and deadlines. Existing interactive 16 MiB responses and
  graph-scoped credentials are unchanged. See the
  [functional qualification](docs/benchmarks/bulk-tsv-functional-qualification.md).

- Ordinary local `dataset-transaction` SPARQL scripts accept optional
  `--expect-version TOKEN` to guard both BEGIN and COMMIT against the
  reviewed catalog, including no-op and SHACL-validated commits.
  Graph-edits-only receipt behavior and staged-query output are unchanged.
  See [transaction script fence qualification](docs/benchmarks/p3-transaction-script-version-fence-qualification.md).

- An optional `dataset-write-receipt-limit --expect-version TOKEN` local
  operator fence rejects stale quota changes and same-limit no-ops before
  publication, without changing receipt retention or restore defaults.
  See [receipt quota fence qualification](docs/benchmarks/p3-receipt-quota-fence-qualification.md).

- [Interrupted managed backup/restore private-stage qualification](docs/benchmarks/p3-interrupted-copy-residue-qualification.md)
  adds process SIGKILL recovery controls before and after publication,
  without changing runtime, cleanup policy or power-loss guarantees.

- [Restricted GROUP BY EXISTS/NOT EXISTS keys](docs/benchmarks/p1-group-key-exists-qualification.md)
  evaluate one direct fresh aliased witness per pre-group WHERE row,
  with nonempty plain triples, fixed IRI GRAPH and optional variable keys.
  Typed results, duplicate solutions, spill and graph scopes retain the
  preceding BIND rewrite semantics.

- [Bounded SHACL node conformance](docs/shacl.md#bounded-one-level-node-conformance)
  handles reusable targetless node shapes with at most four leaf
  direct/inverse property constraints, typed single outer findings,
  shared work limits and guarded rollback.

- [Bounded SHACL qualified sibling exclusion](docs/shacl.md#bounded-qualified-sibling-exclusion)
  handles disjoint qualified cardinality over at most eight distinct
  other targetless leaf resources across all shapes-graph parents,
  using the existing typed report and guarded rollback contract.

- [Bounded SHACL qualified cardinality](docs/shacl.md#bounded-qualified-cardinality-of-leaf-node-shapes)
  counts distinct values conforming to a supported targetless leaf shape
  on direct or inverse property paths, with strict matching-count reports
  and guarded rollback; sibling exclusion is bounded as described above.

- [Bounded SHACL leaf negation](docs/shacl.md#bounded-negation-of-a-leaf-node-shape)
  checks one targetless datatype/nodeKind/class leaf shape, preserving
  actual processing errors, typed outer reports and guarded rollback.

- [Bounded SHACL leaf conjunction and exclusive choice](docs/shacl.md#bounded-conjunction-and-exclusive-choice-of-leaf-node-shapes)
  extend the existing OR profile with AND (all members) and XONE
  (exactly one), shared processing limits and typed atomic guarded reports.

- [Bounded SHACL leaf disjunction](docs/shacl.md#bounded-disjunction-of-leaf-node-shapes)
  supports one 2–4-member list of targetless datatype/nodeKind/class
  leaf shapes, with exact outer findings and matched SDK report decoders.

- [SHACL bounded dateTimeStamp datatype validation](docs/shacl.md#timezone-required-timestamp-datatype)
  requires an explicit timezone in the existing 0001–9999 calendar
  profile, without widening range parameters or temporal arithmetic.

- [SHACL floating datatype lexical validation](docs/shacl.md#floating-point-datatype-checks)
  accepts RDF 1.1 / XSD 1.1 float and double terms without changing numeric
  comparisons, with bounded checked commits and read-only reports.

- Verified numeric-loopback HTTPS for Node.js generated graph creation; no
  automatic retry or idempotency key for that operation.
- Correlated EXISTS/NOT EXISTS group conditions in grouped/aggregate SELECT
  HAVING; other grouped expressions retain their documented limits.
- [Restricted grouped SELECT EXISTS/NOT EXISTS projection](docs/benchmarks/p1-grouped-select-exists-qualification.md)
  supports plain triple/GRAPH witnesses with constants, grouping keys and
  preceding SELECT aliases; general grouped witnesses remain unsupported.
- [Restricted grouped SELECT ORDER BY EXISTS/NOT EXISTS](docs/benchmarks/p1-grouped-order-exists-qualification.md)
  uses group keys and SELECT aliases in plain triple/GRAPH witnesses.
  General grouped ordering witnesses and general graph-bearing GROUP BY
  expressions remain unsupported; the limited aliased key is listed above.
- [Conditional aggregate EXISTS/NOT EXISTS](docs/benchmarks/p1-conditional-aggregate-exists-qualification.md)
  supports COUNT/SUM of IF(witness, term, term), with plain triple/GRAPH
  witnesses evaluated on original input rows. The
  [conditional DISTINCT successor](docs/benchmarks/p1-conditional-distinct-aggregate-qualification.md)
  extends the same narrow shape to optional DISTINCT using exact RDF-term
  keys. General aggregate argument witnesses remain unsupported.
- Opt-in recorded-write execution deadline for direct/fenced/staged SPARQL
  writes, with dedicated child cleanup and unknown-outcome reconciliation.
- [Checked immutable disk cursor interior probes](docs/benchmarks/p3-checked-cursor-interior.md) reduce repeated descriptor searches in a bounded path; measured hot-query gains, mixed HTTP tails and cold-range regressions are retained.

中文：以上为正式 v0.14.0 标签之后的源码功能：Node.js 本机 HTTPS 新建图、
分组 HAVING EXISTS、受限分组 SELECT 投影及排序、受限条件 COUNT/SUM 聚合（可选 DISTINCT）、单个带别名的直接 GROUP BY EXISTS/NOT EXISTS 分组键、SHACL 浮点数据类型词法校验、限定带时区时间戳校验及受限叶子形状析取、合取、互斥选择、否定、限定基数及受限兄弟形状互斥计数、单层可复用节点形状校验、可选记录写入执行超时，限定磁盘游标优化、可选批量 TSV、无损 Graph Store 选择器、配额及普通事务脚本版本约束，均不包含在 v0.14.0 下载包中；中断备份/恢复为后续测试证据。

## 0.14.0

**Published.** [v0.14.0](https://github.com/oeljeklaus-you/TripleBit/releases/tag/v0.14.0) is pinned to
source `4b7f88d`. The selected product capabilities below were summarized
at `5a093f1`; the public tag includes subsequent packaging/documentation
changes. The eight assets were independently downloaded and verified,
including the separately attached macOS arm64 archive and checksum.
See the [dated single-node readiness checklist](docs/single-node-readiness.md)
for exact revisions, prior candidate evidence and platform boundaries.
Distribution is not production acceptance.

### Storage, integrity and recovery

- Bounded exact verification now covers eligible managed checkpoint snapshots,
  committed live WAL replay, portable archives and pre-vacuum checks. The
  selected-graph full integrity proof can include a version-pinned triple
  count over HTTP and the Python, Java and source Node.js SDKs. Existing
  requests keep their previous wire shape. Invalid or incomplete proofs
  fail without returning success; exceptionally large terms and other
  unsupported cases retain the documented limits or compatibility path.
- Live catalog and archive identity parsing rejects structurally invalid IDs
  even when their CRC is correct. Inline, paged and archived durable receipts
  also reject impossible catalog IDs or self-loop versions while preserving
  legitimate unknown IDs, no-op commits and exact replay. Bounded Linux verification uses a small
  deadline-watcher stack and classifies typed allocation refusals without
  treating corruption or I/O errors as resource refusals.
- Operators can inspect receipt headroom, WAL inventory, readiness and
  version-pinned maintenance information. Expanded receipt capacity and
  archived receipt recovery have explicit compatibility boundaries.
- Opt-in recorded and guarded writes can retain a durable outcome receipt;
  read-only update previews do not publish changes. The authenticated
  graph-bound recorded append route and Python, Node.js and Java clients
  distinguish confirmed
  rejection from an unknown outcome and allow recovery of the original
  receipt. Use the original request identity when recovering an ambiguous
  write; do not automatically replay an ordinary unrecorded update.

### Queries and knowledge graphs

- Eligible disk queries avoid some unnecessary scans, repeated term
  resolution and explanation-only plan construction. In the paired
  one-million-row, three-pattern native experiment, p95 latency changed
  from 1.922 to 1.445 ms and from 1.926 to 1.642 ms, with 40.3% fewer
  measured read calls. These are exact-result, same-host measurements for
  a specific query shape. End-to-end HTTP tails were mixed; no general
  throughput improvement or competitor-wide ranking is claimed.
- Resident compressed-index seeks use restart anchors and bounded within-block
  decoding. In paired exact-result million-triple resident experiments,
  multi-pattern p95 fell 18.1% and 35.7%; exact bound-pair p95 fell 12.4%
  and 20.0%. All 128,000 timed results matched. Disk and p99 tails were
  mixed, so these are workload-specific native resident improvements.
- The managed SHACL 1.0 subset adds explicit messages, severities,
  deactivation, bounded direct class targets and nested property shapes.
  Validation and guarded rollback remain scoped, not complete SHACL,
  RDFS or OWL coverage. Calendar constraints now check exact supported
  `xsd:dateTime` values and all four bounds, with a documented `xsd:date`
  extension and the existing comparison/byte-budget limits. Mixed zoned and
  unzoned values are not coerced.
- Narrow indexed disk [named GRAPH OPTIONAL](docs/benchmarks/p3-named-optional-seed.md)
  and [canonical integer-window](docs/benchmarks/p3-business-constant-range-candidate.md)
  optimizations preserve original bags, fallback and touched-term validation.
  The later [synthetic concurrent workload](docs/benchmarks/p3-business-mixed-constant-range.md)
  verified 4,800 reads and 480 fenced transactions, including the adverse
  first candidate arm; no reproducible mixed-workload speedup was found.
- Correlated [BIND EXISTS and NOT EXISTS](docs/query-language.md#minus-and-assignments)
  in group assignments preserve input multiplicity, expose typed booleans
  without leaking inner variables, and retain active-graph scope and update
  restrictions. Non-grouped, non-aggregate SELECT projections now support
  the same correlation, including nested subqueries. Direct ORDER BY expressions
  in non-grouped, non-aggregate SELECT now support correlated EXISTS/NOT EXISTS
  using the same active graph, cursor budget and sorting. Grouped/aggregate
  projections and ordering, aggregate arguments and GROUP/HAVING expressions
  with EXISTS remain unsupported. The [ORDER qualification](docs/benchmarks/p1-order-exists-qualification.md)
  compares 18 exact native ordered bags and 16 exact Jena cases; two named-active
  subquery ORDER/LIMIT reference differences are recorded separately. In the [local qualification](docs/benchmarks/p1-select-exists-qualification.md),
  eager and disk readers each matched all 27 RDF semantics cases against
  explicit expected results; Jena 5.4.0 matched 26, with one documented
  trailing-VALUES divergence. This is not full SPARQL conformance.
- Bounded personalized PageRank reads one pinned graph over explicit predicates;
  capped results never return partial scores. The local HTTP route is opt-in
  and requires a broad read or operator credential.

### Integration and deployment

- The Java 17+ client adds typed operator, graph creation, preview,
  guarded write and receipt operations. Python adds recorded graph-bound
  append and the new verification count; Node.js also adds the fixed-credential
  Turtle exporter and scoped CONSTRUCT/DESCRIBE graph results with bounded,
  strict response handling and cancellable query identifiers. Python and Node.js
  also expose the estimated EXPLAIN plan (no query execution), matching Java.
  The Node.js/TypeScript SDK remains
  source-only; it is not part of the binary downloads or an npm publication.
- Opt-in [staged SPARQL Update sessions](docs/http.md#staged-sparql-update-sessions-opt-in-loopback)
  stage bounded volatile fragments for one explicit fenced native recorded
  commit. Python, Node.js and Java expose immutable plans and explicit actions;
  no read-your-writes, automatic commit, retry or durable staged session.
- Explicit verified numeric-loopback HTTPS is available on individually qualified
  local HTTP/SDK paths, including version-3 credential-bound graph export and
  version-4 credential-bound graph query in Python, Node.js and Java; not an
  expansion to remote serving or broader credential authority. The Python,
  Node.js and Java clients expose bounded [personalized rank](docs/http.md#optional-authenticated-personalized-rank)
  over the authenticated numeric-loopback HTTP or explicitly verified HTTPS
  route, with the same opt-in, roles, version and bounds.
- After readiness, [POSIX SIGTERM](docs/http.md#graceful-service-stop-posix)
  closes the listener and drains admitted work; it does not promise a hard
  stop deadline or rollback of an unacknowledged write. Opt-in
  [bounded audit rollover](docs/http.md#optional-bounded-rollover) preserves
  closed owner-only segments and fails closed at capacity or I/O errors.
- Published distribution: the native **Linux x86-64** CLI archive, optional separate
  Linux resident-preview archive (off by default), Python wheel, Java
  JAR/POM and `SHA256SUMS`. The native build targets an Ubuntu 24.04-compatible
  runtime. A separately qualified **macOS arm64** archive and matching
  checksum were attached to the existing release (actual macOS 26.7.3,
  linker minimum 26.7, not Developer ID signed or notarized). No Intel Mac, older macOS
  or Windows binary package support is claimed.
- Keep a verified pre-upgrade backup, the original release and a tested
  restore path before cutover. v0.13.0 does not understand all newly
  supported receipt-bearing archives and expanded receipt configurations.
  Do not use it to open a candidate-written live catalog; the upgrade drills
  are not a general post-cutover downgrade guarantee. HTTP API major v1
  and single-node, trusted-loopback deployment boundaries remain.

中文：**v0.14.0 已发布（标签 `4b7f88d`），以下保留截至 `5a093f1` 的主要功能概述。** 新增托管库、WAL、备份与清理前的有界精确校验，可通过 HTTP 和 SDK 获取固定版本的
图三元组数；拒绝损坏的目录标识并修复内存预算错误分类；Python、Node.js 与 Java
均支持可靠绑定图追加，Node.js 新增固定凭证图导出和 CONSTRUCT/DESCRIBE 图查询，
Python 与 Node.js 新增 EXPLAIN 估算计划。优化部分磁盘及驻留内存查询，扩展
写入预览及 SHACL 1.0 子集，支持日期时间范围（`xsd:date` 为限定扩展）。Python、Node.js 与
Java 新增显式暂存事务计划，不支持暂存查询或自动重试；本机认证 HTTP 支持有界个性化
PageRank（Python、Node.js、Java 均支持数字回环 HTTP 或显式验证的 HTTPS），超限不返回部分分数。
关联 EXISTS/NOT EXISTS 支持 BIND 组内布尔赋值及非分组、非聚合 SELECT 投影和直接 ORDER BY 表达式（含嵌套子查询）；
分组/聚合投影及排序、聚合参数和 GROUP/HAVING 表达式中的 EXISTS 仍不支持。
[投影验收](docs/benchmarks/p1-select-exists-qualification.md)中内存、磁盘读取器各有 27 个 RDF 语义用例与明确预期完全一致；
Jena 5.4.0 有 26 个一致，另 1 个尾部 VALUES 差异单独记录。[排序验收](docs/benchmarks/p1-order-exists-qualification.md)
中两个原生读取器各有 18 个有序结果用例一致，Jena 有 16 个一致，另 2 个命名活动图子查询 ORDER/LIMIT 差异单独记录。
这些均不代表完整 SPARQL 一致性。
新增经单独验证的数字回环 HTTPS 路径（Python、Node.js、Java 均支持 v3 固定凭证图导出和 v4 固定凭证图查询，不扩大权限）、
POSIX SIGTERM 有序
关闭及可选有界审计分段。4,800 次合成混合读取和 480 笔固定版本事务全部通过精确校验，
但未发现可复现的混合负载提速，保留不利实验结果。实测增益仅适用于指定工作负载。
正式发行包含 Linux x86-64 预编译 CLI、独立可选驻留内存预览、
Python wheel、Java JAR/POM 及 SHA256 校验文件；另经独立验收附加 macOS arm64 归档及校验文件
（实测 26.7.3，链接最低 26.7，未经 Developer ID 签名或公证）。不宣称 Intel、旧版 macOS 或 Windows 二进制支持。
升级前保留经核验的原始备份，不保证新版本写入后的就地降级；仍面向单机可信本机部署。
[单机验收清单](docs/single-node-readiness.md)记录分日期的精确源码 CI、候选及正式资产验收证据；正式发行不等于生产验收。

## 0.13.0

- The Python and Java 17 SDKs expose version-pinned shortest-path results
  through the existing read API. They return the original RDF edges and
  provenance and distinguish a stale catalog, a reached search bound and
  the absence of a path. No write permission or HTTP endpoint is added.
- Managed SHACL validates flat sequences and alternatives with up to four
  branches or steps, including simple inverse predicates. Guarded writes
  still roll back on a violation. These are bounded path shapes, not full
  SHACL conformance.
- Managed disk reads can bind a provably exact object early and reuse
  resolved RDF terms while replaying WAL records. These optimizations
  target particular queries and replay workloads; they do not change
  durability, storage formats or the default execution settings.
- The release workflow checks a backup made with the published v0.12.0
  standard CLI against the new package, preserving the original catalog
  and its backup. Native archives, source installs and the container carry
  the Unicode data notice. The Linux resident helper remains opt-in.
  The Node.js reader remains source-only; this is a single-node release.

中文：Python 和 Java 17 SDK 可查询带目录版本的最短路径，返回原始 RDF 边；
托管校验扩展了有限的 SHACL 路径。发布流程验证从 v0.12.0 恢复备份，保留旧库和备份。
不改变存储格式、默认设置或授权范围，仍是单节点版本。

## 0.12.0

- Managed-dataset SHACL validates two-predicate sequences and alternatives,
  and one-predicate one-or-more, zero-or-one and zero-or-more outgoing paths.
  Checks retain the original report path, respect the selected data graph
  and preserve guarded rollback on violations or resource limits. Five
  pinned W3C cases agree with Apache Jena; nested or longer constructors and
  full SHACL conformance are not claimed.
- The read-only Node.js 24 source SDK adds strict TypeScript ESM declarations,
  keyword and ranked vector/hybrid evidence, pinned graph catalog pages and
  versioned neighborhood/shortest-path witnesses. It retains original RDF and
  provenance, stays on numeric loopback and is not published to npm or
  bundled in the native/Python assets.
- Managed disk joins can prebind a provably exact mandatory predicate and
  avoid scans when a supported integer range cannot match. The improvements
  apply to specific shapes; exact term identity, bag results and the fallback
  semantics are unchanged for the tested queries.
- CI checks the bounded paths in Linux and macOS CLI tests and compares
  pinned SHACL and named-graph fixtures with real Java tools on Linux.
  No service defaults, storage formats or credential capabilities change.

## 0.11.0

- The Java 17 SDK can now retrieve keyword, vector, and hybrid evidence with
  the existing opt-in endpoint. Typed results retain catalog version, graph
  scope, original RDF witnesses, and provenance with Unicode code-point
  offsets. Stale indexes and incomplete provenance stay explicit. The
  retrieval client uses unauthenticated numeric loopback with no proxy or
  redirects; it does not widen existing credentials or enable the server.
- Managed HTTP disk reads can optionally open just the default graph for
  simple SELECT/ASK. Complex and explicitly scoped requests retain their
  existing execution paths; the option is off by default.
- Managed eager query profiles now show candidate-row upper bounds for
  single-triple indexed scans. The disk evaluator reduces duplicated work
  for narrowly eligible OPTIONAL lookups and an already-bound language
  filter. These are measured query shapes, not a general speed claim.
- Add or extend reproducible asserted LUBM, BSBM Explore and concurrent
  checkpoint probes. The graph-scoped subclass query and checked offline
  recovery remain source experiments, not a general entailment regime or HA.
- The existing HTTP API v1, backup formats, local credentials, and default-off
  resident worker retain their compatibility boundaries.

中文：Java SDK 支持关键词、向量和混合证据检索，保留原始 RDF、目录版本和出处。
本版增加可选的默认图磁盘直读、候选行诊断和特定查询形状的优化，不改默认设置、
备份格式或本机权限。类层级与离线恢复仍是源码实验，不代表完整推理或高可用。

## 0.10.0

- Optionally serve local managed SPARQL SELECT/ASK at one explicitly
  verified catalog version. Startup and each disk read check that version.
  After the catalog advances, valid queries return HTTP 409
  `stale_dataset`, not newer data. Ordinary reads remain unchanged.
- Extend the bounded source-only offline recovery experiment with capture
  of effective ordered commits, checked continuation, and independent
  verification of a retained read cut. Recovered reads show only the
  changes transferred to the selected cut. These tools are not installed.
- This is local, manual, read-only recovery. It does not provide continuous
  replication, remote operation, automatic failover, or writable promotion.
  HTTP API v1, backup formats, credentials and the default-off resident
  preview retain their existing behavior.

中文：可显式固定本地恢复库版本，提供只读 SELECT／ASK。版本推进后返回 HTTP 409，
不会把新版数据当成旧结果。离线逐笔捕获、受校验的续传和恢复截点核验仍是源码实验，
不随安装包分发，不提供跨机复制、自动故障切换或写端接管。

## 0.9.0

- Optionally require the exact local starting catalog version for a raw
  graph-edit transaction. A stale version rejects the whole batch, including
  a no-op, before it can publish changes.
- Optionally print a successful guarded commit's previous and committed
  versions and edit counts. A failed or rolled-back transaction has no
  success receipt. If output is lost after publication, inspect the catalog
  instead of blindly resubmitting.
- Preview an offline source-only workflow: build a bounded first net-change
  batch from two small verified backups, verify it, and apply it to a separate
  restored catalog with an application-owned marker. It is not installed,
  does not preserve individual commits, and does not add continuous
  replication, automatic failover, or sharding.
- The existing HTTP API v1, write permissions, and default-off Linux resident
  preview are unchanged.

中文：本机按图写事务可拒绝过期版本并返回本次成功提交的回执。离线批次为源码实验，
可从两份小型备份生成、校验并接收首批净变更，不随安装包分发，不提供持续复制或自动切换。

## 0.8.0

- Pair a backup receipt with its archive ID and optionally require it
  during verification or restore. A wrong archive fails even when its
  files are intact; a matching ID still requires full verification.
- Return an opt-in restore receipt naming the exact archive and newly
  published dataset version. Verify that version before starting the
  read-only service. The backup format and legacy CLI output are unchanged.
- Rehearse a stopped local service recovering two distinct backup versions.
  An acknowledged write after the selected backup is not in the restored
  view. This does not add replication, automatic failover or an RPO/RTO.
- Add a dependency-free Node.js 24 read client as a source preview.
  Supports local ASK/SELECT, including the existing single-graph query
  credentials. Nothing is shipped to npm and no server permission changes.
  HTTP API v1 and the opt-in Linux resident preview remain unchanged.

中文：本版支持用归档编号防止恢复错包，用恢复回执核对新目录版本，并提供 Node.js 24 本机只读源码预览。
备份格式和旧命令输出不变；没有集群、自动切换或 npm 包。

## 0.7.0

- Provide a separate Linux x86-64 resident preview archive with a matching
  CLI, Python wheel and private shortest-path helper. The helper remains
  off by default, covers one configured graph and an exact set of up to
  eight predicates, and does not replace the durable store.
- Accept bounded multipart Graph Store POST for one explicit graph, with
  Turtle and N-Triples through the optional RDF profile. Validate every
  part before a single atomic merge. Existing write credentials do not
  gain new scope, and server-generated graph IDs remain unsupported.
- Rehearse restoring a published v0.6.0 backup into an independent preview
  installation and restarting on disk without losing new writes. The old
  catalog and backup stay unchanged. This is not an in-place downgrade.
- Check the exact release archive, preview archive, Python wheel and Java
  JAR/POM against one checksum manifest. HTTP API v1 is unchanged. The
  preview is local and does not add shared-service authorization or clustering.

## 0.6.0

Add narrowly scoped local credentials for a named graph. Download, ASK/SELECT,
and append are separate opt-in profiles, not new permissions for existing
credentials. Loopback operation and HTTP API v1 are unchanged. This release
does not add shared-service authorization, a packaged memory worker, or
clustering. The release workflow now also rehearses a backup-based upgrade
from the published v0.5.0 Linux and Python artifacts.

- Add a separate opt-in loopback append credential with a mandatory decision
  audit. It writes only ground N-Triples to one configured registered graph;
  loss of a write acknowledgement reports an unknown outcome, not rollback.

- Add a bounded local CLI append for ground N-Triples in one registered
  named graph. It rejects blanks and invalid batches before writing, and a
  repeated identical batch returns zero inserted triples.

- Add a separate opt-in ASK/SELECT-only loopback credential profile for one
  bound named graph, with a closed native read view and no caller dataset
  selectors. Existing credentials do not gain the route.

- Offer an opt-in local graph-export-only credential profile. Each token can
  download one configured named graph and cannot run queries, list other graphs,
  or write. Existing credential and journal formats keep their previous scope.

## 0.5.0

This single-node milestone adds opt-in local credentials and decision audit,
a source-built container preview, and version-pinned graph exploration across
the CLI, workbench and SDKs. The HTTP API stays at v1. The release ships the
Linux x86-64 CLI, Python wheel and Java 17+ SDK; there is no published Docker
image or bundled memory helper. This is not a shared or clustered service.

- Attribute optional owner-only authorization decisions to distinct named
  credentials, even when they share a role. Existing version 1 configuration
  and audit records stay unchanged. A decision is not a transaction record.
- Build an isolated single-node Docker preview from source. The default
  process is non-root, loopback-only and read-only. The recovery guide opens
  the restored directory explicitly rather than reopening the live store.
- Verify migration from the published v0.4.0 CLI and wheel into a separate
  target, and rehearse restoring a v0.4.0 backup in a fresh container volume.
  Keep the original store and verified backup intact.
- Add opt-in prepared vacuum: verify outside the exclusive phase and defer
  without deleting files if the store is busy or the plan is stale.
- Exercise all 34 pinned SPARQL Protocol request sequences (62 requests);
  this does not imply full SPARQL or Graph Store conformance.
- Offer loopback-only credentials in the Java 17+ SDK without following
  redirects or the JVM proxy selector.

中文：本版新增本机凭据、授权决策审计、单机 Docker 源码预览、独立目录升级恢复和多跳探索。
Docker 镜像不公开分发，发行包不含常驻内存辅助进程；不提供共享权限或集群。

- Let Python SDK callers explicitly supply a credential for one numeric
  loopback origin. Authenticated requests never follow redirects or use
  system proxies.

- Offer opt-in credentials for the loopback HTTP API, with separate
  read, write and operator roles. Keep the listener and write defaults.

- Validate equal or disjoint RDF value sets with SHACL `sh:equals` and
  `sh:disjoint` in scoped reports and opt-in guarded commits.

- Scope managed SPARQL update WHERE clauses with local USING selectors;
  preserve write targets and reject conflicting textual clauses atomically.

- Allow an explicit SPARQL service base for local relative-IRI resolution
  without deriving it from request headers or accessing that address.

- Accept URL-only graph selection for SPARQL form queries on managed
  endpoints without mixing scope sources or permitting update selectors.

- Scope SHACL reads to their data and shapes graphs. Record or require
  one committed catalog version without opening unrelated graph payloads.

- Enforce SHACL `sh:minLength` and `sh:maxLength` on lexical forms in
  scoped checks and opt-in guarded commits, counting Unicode characters.

- Probe committed metadata for one managed graph with
  `dataset-health --graph`, optionally requiring an exact catalog version.

- Add typed multi-hop neighborhood discovery to the Java SDK, preserving
  the read version and original RDF witness edges.

- Add Python SDK `Client.neighborhood()` with typed RDF witnesses and
  same-version continuation.

- Explore multiple hops in the local workbench or the read-only
  `GET /v1/neighborhood` endpoint, with hop counts and scan-budget feedback.

- Discover a bounded multi-hop neighborhood with original RDF witness edges
  and a committed version using `dataset-neighbors --max-hops`.

- Report missing required RDF terms (`sh:hasValue`) in scoped SHACL
  validation and opt-in guarded commits.

- Inspect one managed graph's committed triple and WAL counts with
  `dataset-info --graph`, optionally requiring a catalog version.

- Pin a named or explicitly selected default graph for RDF/XML and JSON-LD
  exports. Preserve the native stale-version exit status without emitting RDF.

- Require a catalog version when exporting one graph to native Turtle,
  and explicitly scope the default graph with `--graph DEFAULT`.

- Check explicitly allowed RDF values with `sh:in` in read-only checks and
  opt-in guarded transactions. Reject invalid lists before validating data.

- Validate all six SHACL node kinds on a focus node or property values,
  in read-only checks and opt-in guarded transactions.

- Select SHACL focus nodes by a relationship's subject or object in the
  selected data graph. The selectors also work in opt-in guarded transactions.

- Refresh one managed graph's planner statistics with `dataset-analyze --graph`,
  optionally pinning the catalog version. This replaces only an advisory
  statistics sidecar and does not publish a new catalog.

- Verify one managed graph's committed snapshot, index and WAL with
  `dataset-verify --graph`. Scoped checks can require a catalog version and
  do not open unrelated graph payloads. The whole-dataset command is unchanged.

- Page through the managed graph catalog from the Java SDK using
  `TripleBitClient.listGraphs()`. Immutable pages keep the version and offset
  together and bound response bodies to 1 MiB.

- Page through the managed graph catalog in the Python SDK with
  `Client.list_graphs()`. Its cursor carries the catalog version across pages,
  and returned names can be used directly as scoped query selectors.

- Open only the registered sources explicitly selected by a managed SPARQL
  Protocol read. Query dataset semantics and ordinary unscoped requests are
  unchanged in both eager and disk modes.

- Open only the selected graph's indexes and WAL for versioned neighbor and
  shortest-path requests. The catalog version still covers the whole dataset;
  all-graph traversal and unversioned CLI exploration are unchanged.

- Browse registered named graphs in the local workbench instead of typing
  their IRIs. The picker pages through one catalog version and leaves
  exploration and manual input unchanged.

- List registered graphs through managed `GET /v1/graphs` or
  `dataset-list --json`. Pages bind to one catalog version and include empty
  named graphs without opening RDF data. Legacy text listing is unchanged.

- Add Java SDK `ReadDataset` overloads for SELECT, ASK, CONSTRUCT and DESCRIBE in
  managed reads. Explicit empty scopes fail before the request rather than falling
  back to an unscoped read. Existing methods are unchanged.

- Add Python SDK options for selecting locally registered default sources and
  named graphs in a managed read without building a URL by hand.

- Verify six more pinned SPARQL Protocol sequences with local fixtures and
  ensure HTTP default-graph merging keeps independently loaded blank nodes distinct.

- Let managed SPARQL HTTP reads select locally registered default and named
  graphs using protocol URI parameters over GET, direct POST or form POST.
  The endpoint still never fetches RDF from those IRIs.

- Exercise the actual source-only C++ write admission wrapper in the matched
  contention benchmark. Report end-to-end write latency, admission wait and
  native commit duration separately. The wrapper remains opt-in.

- Add an experimental source-only C++ wrapper for bounded, cancellable
  graph-edit admission before taking a snapshot. Default transactions,
  installation and HTTP behavior are unchanged.

- Compare optimistic retries with pre-snapshot FIFO admission in the
  contention benchmark at matching initial WAL depths and paced reads.
  The benchmark accounts for queue wait; no engine or service policy changes.

- Profile managed graph edits in the opt-in contention benchmark, separating
  replay, WAL staging, lock acquisition, validation and publication for
  committed and conflicting attempts. No change to transaction policy.

- Add a managed read/write contention baseline for single, same-graph and
  disjoint-graph writers. Verify committed RDF and old-reader isolation while
  measuring conflicts, retries, durable commit throughput and read tails.
  No change to transaction semantics or service defaults.

- Export one existing named graph from a local managed dataset with
  `dataset-export … turtle --graph IRI` or `triplebit-rdf-export … --graph IRI`
  for optional RDF/XML or JSON-LD. No service is required; existing
  default-graph and whole-dataset exports are unchanged.

- Add optional disk-indexed reads to managed Turtle, N-Quads and TriG
  export. The disk reader uses one captured catalog and a per-graph
  workspace. The eager default and HTTP response limits are unchanged.

- Add a Linux probe for RSS and additional file allocation during managed
  WAL-only and full checkpoints, with exact RDF and graph-inventory checks
  before and after vacuum. No storage or command defaults changed.

- Exercise repeated managed crash recovery on the same dataset, verifying all
  decoded RDF terms, shared blank identity, explicit empty graphs and indexes
  across write publication and checkpoint interruptions.

- Add a reproducible local assembly demo combining the resident workbench,
  versioned evidence in the Python client and a disk-only restart. It uses
  fictional data and does not change the protocol or production defaults.

- Count resident helper retirement when the catalog version changes or the
  active helper exits. Report draining leases separately and document how to
  read the counters without changing the catalog.

- Add a v0.4.0 backup-and-restore rehearsal for the optional resident install,
  including named paths, WAL refresh, disk-only restart and pre-cutover
  rollback to the untouched original catalog.

- Add an explicit CMake switch to install the resident helper under libexec.
  Starting the local service still requires explicit flags; disabling it
  does not touch the catalog. Default release artifacts remain unchanged.

- Expose resident explorer state, per-helper index budget, build outcomes and
  shortest-path routing decisions in loopback Prometheus metrics. Preserve the
  existing disk fallback and deadline behavior.

- Added a reproducible Linux loopback benchmark for mixed-predicate paths,
  unreachable targets and edge caps on binary-tree and high-degree graphs.
  Reports startup, readiness, per-route p50/p95/p99 and helper RSS separately.
  See the [M3 measurements](docs/benchmarks/m3-resident-shapes.md).

- Managed neighbors and shortest paths accept up to eight explicit predicates
  through repeated CLI flags or HTTP parameters. One path can traverse edges
  with different selected predicates. The experimental resident worker can
  accelerate the exact configured subset within one total index budget.

- The opt-in resident path worker can index one named graph instead of the
  default graph. Unconfigured graph scopes and predicates continue to use
  disk. Named graph output and version-scoped blank nodes are preserved.

## 0.4.0

- Added a source-built, opt-in in-memory index for shortest-path queries over
  one configured predicate in the default graph of a managed dataset. It
  rebuilds after managed WAL commits without a restart or checkpoint. Reads
  fall back to disk while it warms; admitted old reads finish on their original
  version. No change to on-disk data or HTTP API v1.
- Bind the loopback HTTP endpoint without waiting for reverse DNS.
- The Linux CLI, Python wheel and Java SDK don't bundle the experimental worker.
  See the [activation instructions](experiments/memory/README.md#resident-http-traversal-and-version-changes).
  Named graphs and multiple predicates are not yet accelerated by the worker.

中文：新增可选的常驻内存最短路径索引。普通提交后自动预热新版本，期间继续用磁盘查询；
已开始的查询保留原版本。默认不开启，需从同版本源码构建，仅加速默认图中的一个谓词。
磁盘格式和 HTTP API v1 不变。

## 0.3.0

### Release highlights

- Added a durable managed RDF dataset with named graphs, multi-graph updates,
  verified backup and restore, checkpoint and vacuum. Graph-scoped edits can
  prepare and sync WAL files concurrently while catalog publication is serialized.
- Added the optional loopback SPARQL service with query cancellation, metrics,
  managed graph exploration and the local workbench. The API remains v1.
- Published the Python wheel and Java 17+ SDK with the Linux x86-64 CLI.
  Java supports typed SELECT results, ASK, graph queries, updates and EXPLAIN.
- Added scoped SHACL validation and persistent lexical and vector indexes with
  versioned evidence retrieval. See the [single-node acceptance record](docs/v0.3-acceptance.md)
  for the tested scope.

## Earlier development history

### Database behavior

- Unified RDF term identity across import, query and update. Added v5
  database identities, committed WAL heads, verified backup and restore.
- Reused the basic-pattern optimizer inside eager queries with advanced operators.

- Added FILTER, OPTIONAL, ORDER BY, GROUP BY and typed aggregates.
  Added named snapshot queries, property paths and transactional SPARQL Update.

- Added incremental WAL commits, explicit transactions with rollback, and
  crash recovery. Added checkpoints and a bounded WAL overlay for disk reads.

- Added v4 indexed snapshots and a bounded disk query mode for SELECT, ASK,
  EXPLAIN and PROFILE. Added `pack` to upgrade older snapshots.

- Renamed the database, CLI, C++ API and build targets to TripleBit.
  The reader opens existing snapshots. Newly written snapshots use the
  `TRIPLEBIT` signature.

- Added `explain` and `profile` for SELECT and ASK, with initial pattern
  estimates and actual per-phase row and chunk counts.
- Added optional parallel SO chunk decoding for eligible SELECT scans via
  `--threads` and `Store::select_parallel`. Query callbacks and global result
  semantics stay on the calling thread.

- Added batched insert, delete and atomic delete-then-insert operations for
  snapshot files.
- Added piecewise fitted ID–Chunk lookup and propagation of selective
  bindings during the semi-join prepass.
- Added v3 dictionary prefix compression. The reader continues to accept
  v1 and v2 snapshots.

### Internal design

- Moved physical graph state behind the public Store interface.
- Split lexical triple parsing, indexed scanning and query execution into
  independent components.
- Kept mutable edits private to snapshot publication. Query-only predicate
  postings are built for readers and skipped on the edit path.

### Documentation

- Reorganized the product roadmap around database correctness, RDF
  interoperability, measured performance, production workflows, advanced
  knowledge graphs and enterprise readiness. Historical acceptance records
  are preserved; no implementation or compatibility change is implied.

- Added architecture, query reference, reproducible benchmarks, contribution
  guidance and the roadmap. Expanded the snapshot compatibility documentation.
