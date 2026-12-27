# TripleBit roadmap

[简体中文](roadmap.zh-CN.md)

Build a durable, single-node RDF database for local knowledge graphs and
source-backed agent retrieval. Use **memory first for repeated graph reads,
disk first for durability**. Memory-first means a bounded, derived index for
selected workloads, not an in-memory-only database. RDF triples, named
graphs and SPARQL remain the interoperability contract. TripleBit is
[inspired by the 2013 paper](architecture.md#relationship-to-the-paper), not a
file-format-compatible port or a reproduction of its performance claims.

**Serial, single-node correctness is the release baseline.** Eligible scans,
joins and aggregates already have some multicore paths; treat them as optional
and validate results against serial execution. Improve parallel coverage only
when measured workloads warrant it. Multi-node execution, Cypher/Bolt, and a
second property-graph model are not current release requirements.

## Memory-first delivery track

The next delivery sequence is **M0 → M1 → M2 → M3 → M4**. It builds on
v0.3.0; it does not reopen the accepted L/S/A milestones below.

| Milestone | State | Scope and acceptance |
| --- | --- | --- |
| M0 · Pin and measure the prototype | Measured, not released | One explicit predicate in the default graph of a clean committed snapshot. On 10M patent edges, 2–4-hop native p95 was 0.288 → 0.105 ms and ordered paths, statuses and examined-edge counts matched on 144 queries. See the [benchmark](benchmarks/memory-traversal.md). |
| M1 · Resident read-only worker | Source preview in v0.4.0 | Let repeated loopback HTTP/workbench requests reuse one bounded index. Pin the catalog version for every request. Compare old versus new end-to-end p50/p95/p99 separately from startup, and preserve cancellation, admission and disk fallback. [Loopback and browser verification](benchmarks/m1-resident-http.md) covers a pinned default-graph predicate. No production claim. |
| M2 · Version-safe updates and rebuilds | Source preview in v0.4.0, opt-in | Rebuild from committed WAL-backed views without restart or checkpoint; fall back to disk while warming. Drain admitted reads, retire old helpers on idle and keep at most two helpers. [Version switch, recovery and RSS evidence](../experiments/memory/README.md#resident-http-traversal-and-version-changes). |
| M3 · Expand RDF scope and workloads | Opt-in preview in v0.5.0 source | One configured graph and an exact set of up to eight predicates preserve RDF terms, tie order, direction and traversal bounds; other queries use disk. [Binary-tree and hub measurements](benchmarks/m3-resident-shapes.md) cover mixed paths, unreachable and capped searches, first query, warmed p50/p95/p99 and ready helper RSS. The worker is built separately. |
| M4 · Release and pilot | Separate opt-in Linux x86-64 archive in v0.7.0; external pilot and production acceptance remain open | Ship as an opt-in mode with memory and fallback controls, observable build/eviction state, and documented compatibility. The [source install and disk-only restart](operations.md#optional-resident-helper-from-source) have a Linux/macOS CI check; the [fallback runbook](operations.md#diagnose-resident-fallback-without-touching-the-catalog) separates launch, budget and retired leases. The [v0.4.0 restore rehearsal](operations.md#rehearse-v040-with-the-optional-resident-helper) is intentionally limited to a separate target and pre-cutover rollback. The [synthetic local pilot](resident-local-pilot.md) exercises the browser and source-backed Agent API; it is not an external trial or production acceptance. |

The [separate v0.7.0 Linux preview archive](operations.md#install-the-separate-linux-resident-preview) is independently built and tested. The regular package stays disk-only by default; the preview requires an explicit start flag.

There is no replacement for the durable store on this track. The adjacency
index is disposable, may cover only a portion of a dataset, and is never
used for recovery. SPARQL conformance, write throughput and checkpoint tails
remain independent workstreams.

## Product phases

Phase labels classify work, not automatic completion claims. See [capability
status and acceptance evidence](capability-evidence.md) and the
[competitor study](competitors.md). Major architecture changes need a design
note covering alternatives, compatibility, recovery, rollout and a test plan
before implementation.

| Phase | Deliver and improve | Evidence required |
| --- | --- | --- |
| P0 · Database foundations and correctness | Compact triple storage, dictionaries, ordered compressed indexes, bounded import and workspaces, WAL, checkpoint, transaction isolation, durability, crash recovery and validation. Improve incremental maintenance and measure memory under load. | Serial correctness and ASan/UBSan; crash before/after publication, disk-full or interrupted maintenance, rollback, repeated recovery and checkpoint/reopen. Verify whole RDF dataset contents, graph names and index integrity. |
| P1 · Complete RDF database workflow | RDF 1.1 term and named-graph semantics, N-Triples/Turtle/N-Quads/TriG interchange, graph RDF/XML and JSON-LD where feasible, SPARQL 1.1 Query/Update/Protocol and Graph Store. Complete applicable result formats and document unsupported cases. Keep LOAD explicitly mapped to local sources; unrestricted network LOAD and SERVICE are not implied. | Pinned W3C manifests plus Jena/Oxigraph comparisons on bags, datasets, result media types, errors, typed/language terms, shared blanks and graph lifecycle; document exclusions. Large exports must respect a measured workspace. |
| P2 · Query optimization and measured performance | Cardinality and join order, statistics, access paths, JOIN algorithms, streamed/column-batched execution, spill and memory accounting. Measure packed layout and decode cost; validate the M0–M4 memory traversal path separately from SPARQL and JOIN improvements. | Reproducible LUBM and BSBM with serial results verified first. Publish p50/p95/p99, throughput, peak RSS, bytes per triple and import time by scale and cache state. Add skewed joins and bound/unbound-predicate tests. Measure optional multicore gains separately. |
| P3 · Production database product | Embedded C++ and CLI, optional service mode, SPARQL HTTP/API, Python SDK, Java integration and a documented SDK path. Finish health, logs, metrics, verified backup/restore and upgrades. Managed vacuum offers an opt-in verify-before-exclusive mode; contended reclamation defers without deleting files. A [digest-pinned single-node container preview](container.md) is available from source; release distribution is a separate gate. Loopback authorization decisions can use an opt-in, owner-only audit log; named local credentials can distinguish same-role entries without recording commits. Authentication, authorization, audit and secure defaults precede shared production access. | On a clean Linux/macOS install, a new developer loads, queries, diagnoses, commits/rolls back, exports, backs up and restores using only docs. Test released artifacts, standard clients and a representative deployment; test access denial and audit before claiming a multi-user server. |
| P4 · Advanced knowledge graphs | Scoped SHACL with atomic enforcement, bounded traversal and workbench; persisted lexical/vector/hybrid indexes and read-only evidence retrieval. Evaluate RDFS, OWL profiles, RDF-star and incremental materialization/query only with clear semantics and demand. | Pin supported constraint/inference profiles and conformance tests; prove atomic rejection and exact path/evidence. Compare 100K real texts with 768-dimensional embeddings and judgments against exact baselines. Report filtered Recall@10, p95, size and update visibility; verify same-generation scope before Top-K, source provenance and crash/reopen correctness. |
| P5 · Commercialization and enterprise ecosystem | Target **Open Source Core + Enterprise Edition + Commercial Support**. Validate self-managed pilots and paid support first. Consider advanced access control, tenancy, migrations, enterprise observability/console, SLA, HA, advanced multicore and later distribution or Kubernetes only after evidenced demand and measured need. | Explicit license/provenance review, a real paid commitment and repeatable deployment, upgrades and support costs before product expansion. HA/cluster claims require reproducible failure, recovery and capacity tests. No hosted service or enterprise version is promised today. |

Current P0 evidence: the [repeated managed recovery drill](../tests/managed_recovery_rounds.cpp)
checks complete RDF terms and graph names after three consecutive write and checkpoint
failures on the same dataset. This is process-crash evidence, not a power-loss or
storage-device guarantee. An additional fixture interrupts managed checkpoint publication on
either side of the catalog swap with multiple receipt pages present. Recovery
must retain the original per-write receipts and shared blank-node data, reclaim
retired indexes safely, and resume with one fresh receipt after exact replay.

The [managed maintenance resource probe](benchmarks/p0-managed-maintenance-resources.md)
compares WAL-only compaction and a full checkpoint under the same per-graph
workspace. It reports process RSS and sampled extra file allocation on two
synthetic dataset sizes, then verifies exact reopened RDF. Larger edit sets and
concurrent storage pressure need separate evidence.

P1 now has [bounded managed RDF export](sparql-conformance.md#bounded-managed-rdf-export):
the optional disk reader streams one captured dataset to Turtle, N-Quads or
TriG. Local [single named-graph export](query-language.md#query-a-managed-dataset)
also covers Turtle and optional RDF/XML or JSON-LD. These formats can require
the selected catalog version for one named graph or the explicit default
graph. The legacy default and HTTP limits are unchanged.

Managed [SPARQL HTTP queries](http.md#protocol-v1) can now select registered
default and named graphs through protocol parameters. The local read path
does not fetch IRIs; standalone mode remains excluded. The managed
update path uses [typed local USING selectors](http.md#protocol-v1) for
WHERE only, without granting server write access.
Eleven [pinned W3C examples](sparql-conformance.md#sparql-http-protocol-l2)
exercise graph selection with eager and disk readers. A form query also
accepts compatibility selectors entirely in the URL, but never merges
them with body selectors. Two additional [protocol cases](sparql-conformance.md#sparql-http-protocol-l2)
check an explicitly configured HTTP(S) base for relative IRIs in query and
update operations, not derived from request headers. The same pinned
suite now exercises local update selectors and the required textual
clause conflict. External dataset loading remains unsupported. The HTTP regression also checks that merging
separate source documents does not conflate their blank nodes.
The [Python SDK](http.md#protocol-v1) and [Java SDK](../sdk/java/README.md#query-with-an-explicit-graph-scope)
accept scoped read options without requiring callers to construct an HTTP URL.
Java's explicit `ReadDataset` rejects an empty scope before making a request.
The [managed graph catalog](http.md#managed-graph-catalog) supplies the graph names
for those selectors, including registered empty graphs. The HTTP, CLI, Python SDK and Java SDK
page through one catalog version and reject stale pages. Managed reads with explicit protocol
selectors open just the selected sources in both eager and disk modes. The [local workbench](http.md#local-graph-workbench)
can also fill the named-graph IRI from that paginated directory.

P3 [version-pinned backups](operations.md#back-up-an-inspected-catalog-version)
accept the same source version that passed full integrity verification,
and report the captured version instead of a later catalog.
The archive and restore format is unchanged.

For P3 diagnosis, [scoped metadata readiness](operations.md#managed-datasets)
checks one graph without opening other graph files. [Single-graph verification](operations.md#managed-datasets)
checks a selected snapshot, index and WAL without opening unrelated graph
payloads. It can require a specific catalog version; restore still requires
whole-dataset verification. [Scoped planner statistics refresh](operations.md#managed-datasets)
updates just one graph's estimates without changing the catalog version. The same
scoping and optional version check can isolate a graph's triple and WAL counts.

P2 [opt-in default-graph disk reads](http.md#scope-eligible-disk-reads-to-the-default-graph)
avoid opening unrelated named-graph payloads for simple SELECT/ASK in the
managed HTTP worker. Other queries and the default service configuration
are unchanged; this is not a cache or a single-graph speedup claim.

P2 [managed eager query profiling](query-language.md#query-a-managed-dataset)
now compares actual outputs with per-binding index candidate bounds at
reached single-triple scans. It does not estimate joins or change HTTP
execution, planning or default storage modes.

P2's [versioned single-graph exploration](graph-exploration.md#continue-exploration-on-one-committed-dataset)
avoids opening other graphs' indexes and WAL without relaxing the
catalog-version check. A [paired loopback sample](benchmarks/p2-single-graph-exploration.md)
verifies result parity and measures the effect for one synthetic dataset.

P4 [multi-hop neighborhood discovery](graph-exploration.md#multi-hop-neighborhood-discovery)
returns first-witness RDF edges with their hop distances and one shared
scan budget on a committed graph version in the CLI, C++ API, local HTTP, browser workbench and Python/Java SDKs.

The [serial multi-predicate benchmark](benchmarks.md#serial-multi-predicate-reads-at-two-scales)
extends small LUBM-shaped correctness to scalable skewed data, checking exact
bags before comparing eager and disk reads within a workload. It does not
replace a full benchmark or cross-engine timing. The [official UBA run](benchmarks.md#official-uba-data-asserted-lubm-queries)
adds two generated scales for four asserted LUBM queries, verified against
published answers and Jena TDB2. The [BSBM Explore slice](benchmarks.md#bsbm-explore-read-only-slice-on-loopback)
adds one paired loopback comparison with Oxigraph on identical generated
data. Full reasoning and the standard BSBM mixed workload remain open.

P2 now has a [managed contention baseline](benchmarks/p2-managed-contention.md)
for one writer, a shared hot graph and disjoint graphs under point reads.
It measures rather than changes the existing durable publication path. HTTP
queues, checkpoint pressure and large steady-state workloads need separate tests.
An [opt-in phase breakdown](benchmarks/p2-managed-write-phases.md) compares
committed and conflicted graph edits with overlapping WAL-depth ranges.
A [matched admission experiment](benchmarks/p2-managed-admission.md) compares
optimistic retries with the actual [source-only C++ wrapper](../experiments/write_admission/README.md).
It counts queue wait in end-to-end logical write latency at matching WAL
depth and offered read rate. The bounded, cancellable queue remains opt-in
for cooperating embedded callers; default storage and HTTP policy are unchanged.
A [managed HTTP mixed-workload probe](benchmarks/p2-managed-http-mix.md) now compares
standard and optional bounded writes on matched durable, disk-read profiles. It
checks point reads during sustained updates and verifies every quad after reopening.
An [opt-in checkpoint run](benchmarks/p2-managed-http-mix.md#one-timed-checkpoint-amidst-fixed-http-traffic)
measures confirmed overlap with one native checkpoint under fixed offered
HTTP load. It does not establish production throughput, multi-writer scaling
or a checkpoint cadence.

P4 [SHACL relationship targets](shacl.md#relationship-targets) now choose
focus nodes by predicate from the selected data graph for read-only checks
and opt-in guarded writes. [Node-kind constraints](shacl.md#node-kinds)
validate RDF term kinds, [allowed values](shacl.md#allowed-values) and
[required values](shacl.md#required-values) compare RDF term identity,
and [string lengths](shacl.md#string-lengths) check Unicode code points in
both read-only validation and guarded commits. [Language tags](shacl.md#language-tags)
can be restricted to allowed ranges and checked for duplicates per property.
[Bounded string patterns](shacl.md#string-patterns) validate the format of
codes, labels and IRIs without turning a matcher error into acceptance.
[Closed node shapes](shacl.md#closed-node-shapes) report undeclared outgoing
properties and can reject guarded writes without imposing a default schema.
[Numeric and calendar ranges](shacl.md#numeric-and-calendar-ranges) check
inclusive and exclusive limits for quantities and supported `xsd:dateTime`
values (`xsd:date` is a scoped extension), with exact integer/decimal and
fractional-second comparisons. Mixed zoned/unzoned values are not coerced.
[Property-pair checks](shacl.md#property-pairs) report differing or shared RDF
values on the same focus in the same data graph.
[Property ordering](shacl.md#property-ordering) checks each pair and
reports both RDF values for inconsistent dates or quantities.
[Single inverse paths](shacl.md#single-inverse-paths) allow a property shape
to validate incoming subjects in the selected RDF graph with bounded work.
[Explicit literal targets](shacl.md#explicit-node-targets) retain the RDF
term even when it is absent from the selected data graph.
[Bounded flat sequences](shacl.md#bounded-flat-sequences) apply property
rules to distinct terminal RDF values within the selected graph.
[Versioned read-only reports](shacl.md#verify-a-specific-catalog-version)
tie data and rules to the same committed catalog without opening unrelated
graph payloads. This does not enable general SHACL or inference.

### Published v0.14.0 and current source progress

[v0.14.0](https://github.com/oeljeklaus-you/TripleBit/releases/tag/v0.14.0) is published at `4b7f88d`,
with verified Linux x86-64 and separate Mac arm64 assets.
At earlier source `d88db11`, bounded staged writes with explicit Python/Node/Java
plans, scoped verified loopback HTTPS, local authenticated rank over HTTP
or verified HTTPS in all three SDKs, graceful SIGTERM stop and bounded
audit rollover are implemented in documented profiles. Correlated
[BIND EXISTS/NOT EXISTS](query-language.md#minus-and-assignments) supports
group assignments at that revision. The [later SELECT projection qualification](benchmarks/p1-select-exists-qualification.md)
adds non-grouped, non-aggregate SELECT projections: 27 native cases exact
in each reader, 26 Jena comparisons exact and one documented trailing-VALUES
divergence. [Direct ORDER BY qualification](benchmarks/p1-order-exists-qualification.md)
adds correlated sort expressions in non-grouped, non-aggregate SELECT:
18 exact ordered native cases, 16 Jena matches and two documented named-active
subquery ORDER/LIMIT differences. [Post-release main HAVING qualification](benchmarks/p1-having-exists-qualification.md)
adds correlated EXISTS/NOT EXISTS for grouped/aggregate SELECT conditions.
[Post-release grouped projection qualification](benchmarks/p1-grouped-select-exists-qualification.md)
adds a deliberately limited projection profile using plain triple/GRAPH
witnesses with constants, grouping keys or preceding SELECT aliases.
[Post-release grouped ORDER qualification](benchmarks/p1-grouped-order-exists-qualification.md)
extends that limited witness scope to grouped SELECT sort keys, using all
visible SELECT aliases. General grouped projection and ordering witnesses,
other aggregate-argument witnesses and general graph-bearing GROUP BY
expressions remain unsupported. [Post-release aliased GROUP BY witness qualification](benchmarks/p1-group-key-exists-qualification.md)
adds one direct EXISTS/NOT EXISTS key before grouping, with nonempty plain
triples/fixed IRI GRAPH and optional simple variable keys. The [independent multi-axis successor](benchmarks/p1-multiple-group-key-qualification.md) extends the direct profile to 1–4 fresh independent aliases evaluated against the original WHERE row; 14 exact native/Jena typed cases, 28 HTTP requests and actual 256 KiB grouping/DISTINCT/replay spill passed. [Post-release conditional aggregate qualification](benchmarks/p1-conditional-aggregate-exists-qualification.md)
adds the original non-DISTINCT COUNT/SUM IF witnesses with term-only branches
on original input rows; [conditional DISTINCT successor qualification](benchmarks/p1-conditional-distinct-aggregate-qualification.md)
extends the same narrow shape to optional DISTINCT, with exact RDF-term keys.
These are individual
source qualification results, not universal conformance. These grouped
features, Node.js HTTPS graph creation and the opt-in recorded-write
execution deadline follow the v0.14.0 release tag.
See the [current operations checklist](operations.md#qualify-a-single-node-deployment).
The [synthetic mixed workload](benchmarks/p3-business-mixed-constant-range.md)
has exact read/write results but does not establish a reproducible mixed-load
speedup. The [fixed 10M initial checkpoint and exact RDF gate](benchmarks/p3-checkpoint-10m-initial-qualified.md)
passed once on post-release main `5639a88` in 74.158865 s under the original
64 MiB / 120 s bounds, with 10,000,002 exact statements and full two-graph
verification. Preserve the earlier timeout and the narrow sampled disk
margin; that initial run is not 10M sustained or backup/restore capacity. The separate [10M staged recovery qualification](benchmarks/p3-checkpoint-10m-staged-recovery-qualified.md) passed on `b0a9374` for compact default snapshot and named-only recorded appends, exact backup-cut RDF/receipt and restored integrity. This does not establish crash/unknown-response recovery at that scale or full RTO. The [2.2M paced sustained correctness gate](benchmarks/p3-sustained-grid-2m2-qualified.md) passed on predecessor `b0a9374`, with 120 exact receipts and four checkpoints with reader overlap; that run neither certifies open-loop tail latency nor recovery at that scale. Independent [200K/2.2M explicit managed retention qualification](benchmarks/p3-managed-retention-qualification.md) on `3124323` verified quiescent version-pinned vacuum and original backup-cut restoration; no automatic deletion or concurrent recovery/performance claim. The separate [10M paced sustained finite-membership correctness variant](benchmarks/p3-sustained-grid-10m-finite-qualified.md) passed on `b0a9374` with all 120 receipts, exact initial/final 10,000,002-row RDF, four two-graph checkpoints and reader overlap, retaining all generations without vacuum. The original sorted-run historical hold remains recorded. The [separate post-fix replicated fixed-arrival diagnostic](benchmarks/p3-replicated-overlap-postfix-hold.md) on `bafd411` completed all 12 arms and all 24 overlap floors; finite pooled P95 is descriptive, while strict pin controls, mixed paired directions and insufficient pooled P99 leave the tail gate held. Remaining
separate gates include fixed-arrival HTTP tail under checkpoint overlap,
latest runtime and other target-host installed upgrade/rollback, security/provenance review, and a
representative sanitized application pilot with agreed resource and recovery targets.
The [exact Linux package qualification](benchmarks/p3-linux-package-upgrade-qualification.md)
passed one Debian 13 x86-64 target with the official v0.14.0 release and an
unreleased `5639a88` CI candidate. A [fresh exact package gate](benchmarks/p3-linux-package-current-qualification.md) passed all six guarded stages on the hosted `bafd411` Linux native/Python candidate, including original-backup rollback, installed recovery and bulk TSV. The [exact `7476d01` candidate](benchmarks/p3-linux-package-7476d01-qualification.md) subsequently passed eight stages including installed header and membership-lease regressions; [optional RDF profiles](benchmarks/p3-optional-rdf-offline-source-qualification.md) passed separately. The [supplementary post-checkpoint diagnosis](benchmarks/p3-post-checkpoint-read-diagnostic.md) is post-hoc descriptive and does not replace the tail HOLD.

### Product gaps to deliver in order

Each item needs a separate acceptance test and can ship only within its
tested scope. Development does not change the default loopback listener
or grant access to production systems.

1. **Single-node deployment and security (P0/P2/P3):** reproducible
   container installation, long mixed-load and recovery checks, and
   scoped credentials, permissions and auditing. The source-only
   [loopback API credential profile](http.md#local-api-credentials) is a
   first cut, with opt-in credentials in the current Python and Java SDK
   sources. An opt-in [bounded DATA write path](http.md) covers ground
   batches on up to eight registered graphs; default writes and broader SPARQL
   Update requests retain their existing path. [Named local credentials](http.md#named-local-credentials)
   are optional. The [graph-export-only profile](http.md#graph-export-only-credentials)
   can restrict one local credential to one named graph download. A separate
   [query-only profile](http.md#graph-query-only-credentials) can run ASK/SELECT
   on one fixed default view. The [local ground append](query-language.md#append-ground-data-to-one-named-graph)
   is the basis of a separate [append-only HTTP profile](http.md#graph-append-only-credentials).
   It requires a write credential and a decision audit, and accepts only ground
   N-Triples on one fixed named graph. General graph writes, permissions,
   shared auditing and shared deployment remain open.
2. **Interchange and integration (P1/P3):** the [bounded multipart merge](http.md#bounded-multipart-graph-store-post)
   covers the eighth pinned indirect Graph Store sequence; [server-generated
   graph IRIs](http.md) complete the ninth. An opt-in [canonical numeric-loopback
   direct graph route](http.md#opt-in-direct-graph-identification) supports the
   managed Graph Store methods; arbitrary direct graph names remain outside
   the current surface.
   Continue client interoperability and add safe opt-in federation only
   for explicitly configured targets, and document or add JS/WASM
   integration as separately tested deliverables. Never enable unrestricted
   network access by default.
3. **Knowledge graph features (P4):** test explicit RDFS and OWL profiles,
   ShEx validation, spatial queries and more SHACL coverage separately.
   Broader search and change-stream connectors need bounded, repeatable
   recovery. Existing local text and vector retrieval stay supported.
4. **High availability (P5):** establish replication and failover first and
   verify consistency and restore through node loss; partitioning and
   distributed query execution need their own capacity and failure tests.
   The [local backup-only read takeover drill](operations.md#rehearse-a-backup-only-read-takeover)
   establishes a recovery baseline, not replication or automatic failover.
   Operators can [match an archive to its receipt](operations.md#pair-a-receipt-with-its-backup-archive)
   before restoring, without assuming the original catalog version is stored in the backup.
   A [restore receipt](operations.md#verify-the-restored-catalog-from-its-receipt)
   identifies the exact new catalog for verification before serving it.
   [Managed WAL and restore identities](snapshot-format.md#managed-wal-is-not-a-replication-stream)
   are not a portable replay cursor. The [two-backup net edit drill](operations.md#rehearse-net-edits-between-two-backups)
   verifies one offline, ground-only case. An [application-owned marker drill](operations.md#rehearse-an-application-owned-receiving-marker)
   tests atomic receiving and a lost receipt locally. The [read-only batch verifier](../experiments/offline_batch/README.md)
   checks an experimental envelope. The separate source-only receiver applies one trusted batch to a
   prepared disposable catalog. A matching source-only builder generates the first net batch from
   two verified small backups, not a history of their individual commits. No engine-managed cursor,
   transport, or automatic failover is provided.

## Delivery order and historical continuity

Completed for the agreed standalone scope: **L0 → L1 → L2 → S6a → L3 → S5 → S6b → L4 → S4 → A1**.
See the [v0.3 milestone and standalone acceptance record](v0.3-acceptance.md).
S6a brings forward the read-only C++ and CLI graph exploration core;
S6b has [accepted HTTP/workbench integration and the original end-to-end workflow](graph-exploration.md#s6b-acceptance-evidence).
This does not remove any L3, S5 or S6 acceptance condition. L0 is accepted;
L1 is [accepted](capability-evidence.md), and L2 is [accepted within its documented scope](l2-acceptance.md). S5/S6 are the
narrow SHACL and traversal/workbench subsets needed for the standalone release;
this does not pull in all of P4. Production multi-user development and P5
do not block standalone completion. L4 is [accepted for the documented installation and upgrade paths](operations.md#l4-acceptance-evidence). Correctness and reliability take priority
over benchmark or product claims. Ship one tested, reviewable feature per commit.

| Existing ID | New phase | Continuity |
| --- | --- | --- |
| L0, L1 | P1 / P2 / P3 | Command inventory; managed graph inspection, transactions, plan/profile, statistics and running-read controls. Keep graph identity, timeout and rollback tests. |
| L2, S2 | P1 / P3 | S2 evidence stays accepted; see [verified L2 formats, negotiation and bounded export](l2-acceptance.md). |
| L3 | P0 / P2 / P3 | Verified backups and operational health, plus the actual S3 checkpoint read-tail and small-write problems. Preserve durability; publish comparable wait, execution, flush and publication timings. |
| S1 | P0 / P3 | Accepted HTTP isolation, bounded admission, worker reuse and cancellation evidence. |
| S3 | P2 | Accepted 1M/10M same-host experiment; extend to multi-predicate LUBM/BSBM, not a retest of old acceptance. |
| S6a | P4 | Read-only neighbors and unweighted shortest paths with direction, predicate, graph scope, hop and work bounds. Retain edge direction, lexical RDF terms and graph identity; prove cycles, high degree, disconnection and stable committed snapshots. |
| S5, S6b, L4 | P4 / P3 | Scoped SHACL and atomic rollback; HTTP/workbench integration with original RDF edges; clean-install release drill. |
| S4, A1 | P4 | Persist and incrementally maintain indexes with verified rebuild; keep the existing judged corpus and strict pre-filtering. Expose Python/HTTP evidence with original RDF edges and source/version/span, all from one committed generation. |
| C0, C1, C2 | P5 | Validate demand → pilot self-managed → verify willingness to pay. Discovery may run independently; no production trial before its security boundary, and no untested AI capability is promised. |

| Historical phase | New home for its work |
| --- | --- |
| v0.1 P0 | P0 storage, durability, recovery and correctness; P2 bounded execution and memory evidence. |
| v0.1 P1 | P1 SPARQL semantics and conformance; P2 plans, statistics and optimizer. |
| v0.1 P2 | P0 physical compression and index format; P2 column processing, decode cost and JOINs. |
| v0.1 P3 | P2 vectorized and measured multicore execution; P5 only for advanced capacity-driven parallel or distributed deployments. |
| v0.1 P4 | P4 full-text, vector indexes, hybrid evidence and GraphRAG. |
| v0.1 P5 | P3 SDKs, tooling, observability, packaging and recovery; P5 for enterprise extensions. |

The previous P0–P5 names are historical, not redefined release claims. The
[unchanged pre-reorganization roadmap](https://github.com/oeljeklaus-you/TripleBit/blob/90c5abf120e84bc4ec6c2841022c4f32bad2dc2d/docs/roadmap.md)
retains each original test condition, the Neo4j workflow refinements and the
v0.1.0 release record. [v0.2 evidence](v0.2-acceptance.md) remains valid. Publish
v0.3 and standalone acceptance only against tested commits with raw results
and remaining limitations. Use domain-neutral fixtures; no industry-specific
demo is a release requirement.

## Community and license

English is the default contributor and user entry point, with a maintained
Chinese README and roadmap. Keep build instructions reproducible, release
notes tied to tested behavior and [security reports private](../SECURITY.md).
The community core includes RDF storage/transactions, SPARQL, CLI, basic SDKs
and metrics. The project owner selected [Apache License 2.0](../LICENSE) for
the project’s own materials in this source revision; [NOTICE](../NOTICE)
identifies separate third-party terms and research attribution. Previously
published release tags and artifacts are unchanged. Continue maintaining
provenance, dependency and distribution inventories; this is not a
third-party clearance or legal compliance certification.

## Verified scope and future engineering

S6a one-hop neighbors and bounded unweighted shortest paths are
[accepted for CLI and C++](graph-exploration.md#s6a-acceptance-evidence).
L3 is [accepted for the documented single-node scope](l3-acceptance.md),
including verified backup/restore, bounded HTTP admission and pinned 1M/10M
checkpoint/reopen evidence. Default-mode waits and broader concurrency
limits are explicit. S5 is [accepted within the standalone SHACL profile](shacl.md#s5-acceptance-evidence).
Explicit class targets and four pinned W3C cases are covered. Other targets, datatype scope and cross-engine acceptance remain open.

The knowledge-graph baseline is RDF storage and SPARQL. Delivery adds
graph exploration, SHACL validation with whole-transaction rollback, and
same-generation provenance: original RDF edges and graph, source/document
ID, version and available source locations. Missing provenance is explicit.
A [source experiment](../experiments/rdfs_type/README.md) checks scoped subclass type membership
against Jena and refuses stale pinned reads. It uses ordinary SPARQL; engine-level RDFS/OWL
profiles remain a separate scope, not a feature of this experiment.

### Concurrent reads and writes

Validate the current snapshot and file-lock model under sustained concurrent
readers and writers. Check old-reader isolation, parallel preparation, stale
same-graph and cross-graph writers, bounded admission and backpressure,
checkpoint overlap, and reopen after interruption. Preserve atomic catalog
publication and fsync with repeated recovery. Publish p95/p99 and sustained
small-write throughput on the pinned workload. Ship scalable concurrency in
stages; do not claim fine-grained multi-writer commits until independently
verified, and do not trade durability for throughput.

[Graph-scoped raw edits](operations.md#concurrent-managed-graph-edits) allow
writers to prepare disjoint existing graphs concurrently and commit without an
unrelated-graph conflict. Overlapping graph versions still conflict; general
read/write transactions require the original catalog. Raw edits encode and sync the staged WAL before taking the writer lock.
The engine regression pauses one writer there while another graph commits,
and checks recovery and vacuum after interruption. Durable publication
remains serialized. Sustained throughput and admission remain separate gates.
