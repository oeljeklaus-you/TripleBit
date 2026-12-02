# Roadmap

[简体中文](roadmap.zh-CN.md)

TripleBit is an embedded C++20 RDF store. Apache Jena TDB2 is the closest
comparison for RDF storage, SPARQL and transaction behavior. MonetDB is a
column-oriented SQL analytics reference for single-node execution and query
parallelism. Neo4j is a property-graph reference for query diagnostics and
graph execution. Their data models and query languages differ.

- [Apache Jena TDB2](https://jena.apache.org/documentation/tdb2/) and [TDB transaction behavior](https://jena.apache.org/documentation/tdb/tdb_transactions.html)
- [MonetDB execution thread configuration](https://www.monetdb.org/documentation-Aug2024/admin-guide/manpages/monetdb/) and [transaction management](https://www.monetdb.org/documentation-Dec2025/user-guide/sql-manual/transactions/)
- [Neo4j runtime concepts](https://neo4j.com/docs/cypher-manual/25/planning-and-tuning/runtimes/concepts/)

## Standalone database completion (priority before S4)

Complete the native single-node RDF workflow before resuming S4 retrieval
index and benchmark work. Implementation order: **L0 → L1 → L2 → L3 → S5 →
S6 → L4 → S4 → A1**. Existing S1–S3, v0.2 and P0–P5 acceptance records remain
valid. S5 and S6 keep their original requirements and run earlier; S4
keeps its original requirements and existing work. Proposed command names
below are not yet supported interfaces.

This gap review uses the [bilingual command inventory](command-surface.md), [CLI implementation](../src/cli/main.cpp),
[query and transaction documentation](query-language.md),
[protocol guide](http.md), [operations guide](operations.md), and
[conformance inventory](sparql-conformance.md).
[Jena TDB2/Fuseki tooling](https://jena.apache.org/documentation/tdb2/tdb2_cmds.html),
[Jena SHACL](https://jena.apache.org/documentation/shacl/), and
[Oxigraph Store](https://oxigraph.org/pyoxigraph/stable/index.html) are direct
RDF references; [Neo4j shortest paths](https://neo4j.com/docs/cypher-manual/current/patterns/shortest-paths/)
and [transaction controls](https://neo4j.com/docs/operations-manual/current/database-internals/show-and-terminate-transactions/)
are workflow references, not syntax compatibility targets.

| Gate | Current gap and delivery | Required evidence |
| --- | --- | --- |
| L0 · Command inventory | CLI, C++ API, HTTP and Python SDK expose different subsets. Publish a bilingual matrix of available, partial, planned and out-of-scope capabilities. Cover graph lifecycle and CRUD (SPARQL SELECT/ASK/CONSTRUCT/DESCRIBE, INSERT/DELETE/MODIFY and CREATE/CLEAR/DROP/ADD/COPY/MOVE/LOAD), transaction and recovery commands, import/export and formats, diagnostics, SHACL and traversal. Include copyable invocations, exit/error semantics and supported snapshot/dataset modes. | Build the CLI and compare its public help/dispatch with the matrix; CI runs every documented core workflow and tests stable errors for unsupported mode/format combinations. |
| L1 · Managed-dataset command parity | Standalone files already expose transaction scripts, `info`, `verify`, `analyze`, `explain` and `profile`; managed catalogs already expose query/update, backup/restore, checkpoint and vacuum. Complete managed graph listing/inspection and integrity verification, statistics and plan/profile counterparts, plus a managed transaction runner with staged queries and explicit commit/rollback across default and named graphs. Provide inspect/cancel operations for active HTTP reads without claiming cancellation of committed writes. | CLI/SDK tests exercise two named graphs and default graph, read-your-writes, old-reader isolation, rollback after a later error, timeout, competing writes and reopen. Compare resulting quads and graph names, including an empty graph; verify managed plans do not execute on EXPLAIN. |
| L2 · RDF interchange and protocol | Managed CLI already supports Turtle/N-Quads/TriG and HTTP has Graph Store and selected result formats. Complete consistent, documented graph vs dataset formats: N-Triples/Turtle, N-Quads/TriG, graph RDF/XML and JSON-LD where the supported parser permits; SPARQL result JSON/XML/CSV/TSV as applicable to the query form. Add repeatable CLI/HTTP format negotiation, stable machine-readable errors and bounded result export beyond the interactive response cap. | Round-trip typed/language terms, shared blanks and empty named graphs where representable. Test Accept q-values, unsupported media types, oversized/failed input with zero published changes, and large export under a measured memory limit. Compare bindings, graphs and appropriate ASK/error behavior against Jena or Oxigraph; add applicable pinned W3C result/protocol/Graph Store manifests, recording exclusions. |
| L3 · Recovery and maintenance workflow | Backup/restore and checkpoint exist; round out verify-before-restore, managed catalog status/health, observable checkpoint/vacuum progress, and documented maintenance impact. Carry forward the S3 finding of long reads during WAL checkpoint; instrument wait vs execution and test a safe mitigation instead of hiding the stall. | Rehearse install → load → update → backup → verify → restore → reopen on released-style Linux/macOS builds; compare full quad contents and catalog names; test malformed backup, disk-full/interruption, concurrent reader during checkpoint and post-restart recovery. Publish baseline and revised checkpoint p95/p99 on the same pinned workload, explain residual stalls. |
| L4 · Standalone release gate | After S5 and S6, tie the full workflow to the existing CLI/C++ core and optional local HTTP/SDK: scoped SHACL validation and atomic rejection, shortest paths and bounded neighbors with RDF edges, and the workbench. | One scripted demo and CI job from a clean install: load, list graphs, query/plan, commit/rollback, validate, find a path and expand a node, export, backup and restore. Link test commit, results and remaining limitations in a single standalone acceptance summary. Do not mark the gate complete based only on documentation. |

Scope: RDF/SPARQL first; no wholesale Cypher/openCypher compatibility, clustered
deployment or generic graph analytics in this gate. The [SPARQL family overview](https://www.w3.org/TR/sparql11-overview/)
separates query/update from federation, entailment and service description.
Document their tested support explicitly; remote `SERVICE` and unrestricted
network `LOAD`, full SHACL Core, and broad RDFS/OWL reasoning are not implied by
passing the core gate. Preserve explicit source mapping for local `LOAD`; keep
the existing trusted-local HTTP deployment boundary.

### Neo4j workflow benchmark: acceptance refinements

Use [Neo4j query plans](https://neo4j.com/docs/cypher-manual/current/planning-and-tuning/execution-plans/), [transaction controls](https://neo4j.com/docs/operations-manual/current/database-internals/show-and-terminate-transactions/), [path queries](https://neo4j.com/docs/cypher-manual/current/patterns/shortest-paths/) and [index management](https://neo4j.com/docs/cypher-manual/current/indexes/) as workflow references. Use Jena or Oxigraph to verify RDF/SPARQL semantics. Keep the existing gate order and accepted milestones.

- **L1 · Plan, profile and control.** EXPLAIN must not run the query. For managed datasets, PROFILE should identify operators and access paths, estimated and actual rows, and measured elapsed time. Mark unavailable metrics explicitly. Verify graph inspection, staged cross-graph reads and rollback, and inspection/cancellation of active HTTP reads by ID.
- **L3 · Protect mixed-workload latency.** On the fixed 1M/10M workloads, separate reader queue and lock waits from execution, and measure WAL persistence and publication separately. Publish raw before/after samples, checkpoint read p95/p99 and sustained small-update throughput. Keep durability, snapshot isolation and crash recovery unchanged. Test multi-predicate JOINs and high-degree nodes before making broader performance claims.
- **S5/S6 · Validate and explore.** Scoped SHACL validation rejects an entire invalid transaction. Expose neighbor expansion and unweighted shortest paths with direction, graph and predicate filters, hop and visit budgets, and original RDF edges and graph names. Test cycles, disconnected nodes and high-degree nodes. The workbench uses the same bounded operations.
- **S4/A1 · Manage indexes and evidence.** Expose index status and a verifiable rebuild workflow. Test incremental changes, restart and old-reader consistency. Keep scope and filtering before Top-K and bind results, provenance and paths to the same committed generation.

## AI integration: grounded evidence retrieval (after S4)

**A1 · Local evidence retrieval for agents.** Expose one model-independent
read-only `retrieve()` contract through Python and local HTTP, building on
the validated standalone database and S4. Reuse the existing lexical,
vector and hybrid retrieval with bounded graph expansion. Accept an
optional caller-provided embedding; do not require an LLM or an external
embedding service. Keep the current trusted-local deployment boundary.

- **Scope before ranking:** Select an explicit dataset/graph scope and
  apply structured eligibility conditions using supported query templates
  before top-k truncation. Resolve index hits, edge evidence and source
  metadata from one committed dataset generation. Unsupported filters and
  scope mismatches return explicit errors, never an unfiltered fallback.
- **Stable evidence contract:** Return ranked resource IRIs, matched text
  or span when available, retrieval scores/ranks, graph identifiers,
  original RDF edges and bounded paths, and the read generation. Return
  persisted source identifiers/links, document version and passage
  location when provided at ingest; mark missing provenance explicitly
  and never invent citations. Return an empty result when no evidence
  qualifies. Bound result size, traversal depth and execution time.
- **Acceptance:** On a reproducible, domain-neutral fixture with labeled
  sources, two named graphs and a document replacement/deletion, verify
  Python/HTTP parity, scope before top-k, exact citation and path fidelity,
  explicit missing provenance, empty results, invalid-filter rejection,
  and generation consistency across updates and reopening. Publish the
  tested commit, runnable commands, and raw results for vector-only,
  lexical+vector, and lexical+vector+graph filtering/expansion on the same
  queries; report eligibility errors, Recall@10, citation correctness
  and end-to-end p95. Preserve S4's separate exact-scale acceptance.
  A thin read-only MCP adapter can be evaluated after the API is stable;
  arbitrary model-generated SPARQL writes and an agent framework are not
  part of A1.

## Commercialization exploration (outside the standalone release gate)

[Neo4j Community Edition and AuraDB](https://neo4j.com/product/community-edition/) illustrate how self-managed and hosted offerings can differ. Start narrower: a compact RDF knowledge graph deployed locally or on premises, with traceable evidence retrieval after S4/A1. Keep the open-source core; this roadmap does not change licensing, split editions or promise a cloud service.

| Stage | Decision gate |
| --- | --- |
| C0 · Validate demand | Aim for conversations with three independent prospective teams and two willing to test representative workflows. Record their alternatives, pain points, deployment constraints and budget ownership. Discovery does not block standalone delivery. |
| C1 · Pilot self-managed | After standalone acceptance, agree correctness, p95/p99, resource, upgrade and restore targets on representative data. Before production data or shared endpoints, agree the deployment boundary and meet applicable authentication, authorization, audit and security requirements. The trusted-local API is not a production multi-user service. |
| C2 · Test willingness to pay | Test a paid pilot, integration, deployment or support before building a hosted offering. Require an actual paid commitment, repeatable onboarding, measured support costs and a viable upgrade path before expanding. Revisit an enterprise edition or managed service only if repeat demand and operating costs justify it. |

Defer Cypher/Bolt compatibility, a broad graph algorithm suite, clustering and a hosted control plane until customer evidence warrants them. Keep repository examples domain-neutral.

## Roadmap after v0.1.0

The P0–P5 acceptance record below belongs to [v0.1.0](https://github.com/oeljeklaus-you/TripleBit/releases/tag/v0.1.0), commit `7318cd2f`. Follow the standalone-first implementation order above. Each row stays open until the implementation, tests and evidence are available on main. Benchmark reports must identify hardware, software revisions, data sources and measurement commands.

| Milestone | Deliverable | Acceptance |
| --- | --- | --- |
| S1 · v0.2 | Resident HTTP engine, concurrent snapshot readers, queued writes, bounded admission and query cancellation. | Exercise 16 HTTP readers and one continuous writer. Check that old readers keep one snapshot and a new request sees a completed commit. Verify overload, cancellation, worker reuse, clean shutdown and v1 SDK compatibility. Report end-to-end p95/p99 and write throughput. |
| S2 · v0.2 | Turtle, N-Quads and TriG ingestion/export, named graphs over HTTP, Graph Store Protocol and SPARQL SELECT JSON. | Round-trip terms and graph names, including empty named graphs in formats that express them. Test standard media types, graph replacement and failures. An unmodified Java RDF4J client loads two graphs, joins across them and replaces one graph without changing the other. |
| S3 · v0.2 | Public single-node comparison with Oxigraph and Jena TDB2/Fuseki. | At 1M and 10M triples, verify result multisets before measuring import time, file size, peak RSS and point, star and three-hop query p50/p95. Distinguish engine and HTTP timings and cold/warm reads. Measure sustained inserts/deletes, read p99 during checkpoint, restart time and recovered contents. Publish raw results and repeatable commands at both scales. |
| S4 · v0.3 | Persist text and vector indexes by committed generation, apply incremental inserts/deletes and improve selective filtered retrieval. | Test restart, interrupted index publication, updates, deletes and old-reader isolation. Compare lexical, vector and hybrid modes on 100K real texts with 768-dimensional embeddings and relevance judgments. Report Recall@10, filtered recall and result count, p95, index size and update visibility latency. Include a restrictive filter with at least ten eligible answers. |
| S5 · next | SHACL validation for minCount, maxCount, datatype and class, offline and at transaction commit. | Test conforming and violating graphs, validate RDF reports including focus node and result path where applicable, and prove a failed validation rolls back the entire transaction. Publish the supported subset. |
| S6 · next | Shortest paths, neighborhoods bounded by predicate, direction and depth, and a lightweight graph workbench. | Verify path lengths and RDF evidence on ties, cycles and disconnected graphs. In the workbench, run SPARQL, view EXPLAIN, click to expand a node, and inspect the returned path statements. |

S1 accepted at [ac3bb5dc](https://github.com/oeljeklaus-you/TripleBit/actions/runs/46759873056). Bounded concurrent HTTP admission, serialized service writes, an overload counter and SDK regressions are present. Workers reuse resident engines and refresh v5 views on publication; tests cover external commits, deadlines, replacement of a dead worker and shutdown. The [16-reader, one-writer HTTP workload](benchmarks.md#http-readers-during-continuous-commits) verifies complete reads and post-commit visibility. The v1 client can also cancel queued and active reads while all query slots are occupied. These tests and the mixed workload run in CI.

S2 accepted at [fd4c135e](https://github.com/oeljeklaus-you/TripleBit/actions/runs/46770529956). HTTP SELECT negotiates SPARQL Results JSON, including unbound, typed, language-tagged and blank-node bindings. The managed CLI imports and exports Turtle, N-Quads and TriG; round trips check lexical terms, shared blanks, empty named TriG blocks and atomic failure. Managed HTTP captures the complete IRI-named graph catalog for SPARQL queries and atomic updates. The Graph Store Protocol reads, replaces, appends and deletes default or named graphs, negotiates Turtle/N-Triples, accepts the documented RDF upload types and preserves the prior graph after malformed replacements. CI also runs the stock RDF4J 5.3.2 `SPARQLRepository`: it writes two named graphs, joins across them, replaces one and verifies the other remains intact.

S3 accepted at [83cadd91](https://github.com/oeljeklaus-you/TripleBit/actions/runs/46787132690). The 1M and 10M real patent citation workloads passed bag and full recovery checks for all three engines and produced every required same-host measurement. The [v0.2 acceptance summary](v0.2-acceptance.md) identifies the tested revision, reproduction commands, raw observations and maintenance operations. The [benchmark guide](s3-patents.md) includes earlier runs on the same fixed inputs.

S4 is in progress. At [0d4d31a5](https://github.com/oeljeklaus-you/TripleBit/commit/0d4d31a56c145c3a38c2ab29ba141883f37d5a5f) SPARQL eligibility is applied before either retrieval channel truncates its ranked candidates. The engine regression places 12 eligible embeddings behind 48 excluded distractors and checks ten distinct lexical, vector and hybrid hits with exact and budgeted scoring. Committed-generation text/vector persistence, incremental maintenance, crash/old-reader tests and the 100K-text 768-dimensional judged comparison remain open. The [verified Touché corpus](benchmarks/s4/5d0bcc23-corpus.zip) now fixes the 100K texts and 49 judged queries, including a filter with 13 judged positives among 38 eligible documents.

Publish the v0.2 and v0.3 acceptance summaries against their tested commits. Reassess read replicas, point-in-time recovery and partitioning when measured capacity or availability needs justify them.

## Priorities

| Priority | Work | Goal |
| --- | --- | --- |
| P0 | Storage, transactions, recovery and query correctness | Reliable database |
| P1 | SPARQL 1.1 and query optimization | Complete RDF engine |
| P2 | Columnar processing, compression and JOIN algorithms | Measurable performance advantage |
| P3 | Vectorized execution and parallelism | Higher analytical throughput |
| P4 | Vector indexing, full-text search and GraphRAG | Retrieval infrastructure for AI applications |
| P5 | SDKs, ecosystem, observability and operations | Usable product |

## Implementation and acceptance

| Priority | Workstream | Current baseline | Next acceptance criteria |
| --- | --- | --- | --- |
| P0 | Storage and memory | V5 indexes support bounded bulk build and checkpoint. Disk writers spool effective WAL text and readers stream individual batches. New term spellings, ID records and large hash lookup tables are disk-backed. Large write and replay overlays spill to a scratch B+ tree; checkpoints can spill lexical term ordering, both triple orders and both endpoint posting orders. Disk queries can spill sorting, projection DISTINCT, GROUP BY and aggregate DISTINCT keys. | The [disk benchmark](benchmarks.md#wal-batches-larger-than-the-write-budget) commits, reopens and checkpoints 50,000 distinct inserts with a 1 MiB workspace, checks every result row and records peak RSS with warm files and Linux cache-eviction advice. A mixed-edit regression compares checkpoint bytes across budgets. Segment and batch descriptors still count against the budget. |
| P0 | Transactions, recovery and backup | Standalone snapshots provide WAL commits, conflict detection, reader isolation and verified backup/restore. The C++ managed-dataset API atomically publishes N-Triples edits across existing graphs. Managed datasets support atomic checkpoints, verified backup/restore and explicit reclamation of obsolete files with cross-process reader protection. | The engine CI tests kill writers before and after publication, reject missing committed files, and compare every restored default triple, named quad and graph name (including empty graphs) against the captured generation after a concurrent commit and checkpoint. |
| P0 | Query correctness | Import, query and update share RDF term identity. RDF semantics fixtures and LUBM results are checked, with a Jena TDB2 comparison configured in Linux CI. | The CI suites compare bags, unbound bindings and expression errors on eager and bounded readers with explicit results and Jena. Both readers also run 17 positive and negative W3C syntax fixtures for BIND scope, EXISTS, NOT EXISTS, MINUS and VALUES arity from a pinned [conformance suite](https://github.com/w3c/rdf-tests/tree/c68f23406f98e880073304552177a43836735e63/sparql/sparql11/syntax-query). |
| P1 | SPARQL 1.1 | SELECT, ASK, CONSTRUCT, outgoing-triple DESCRIBE, subqueries, grouping, property paths and dataset clauses have executable coverage. Managed updates publish fixed and variable graph writes, graph transfers and graph lifecycle operations through one [dataset commit](architecture.md#cross-graph-transactions). | Run the [W3C conformance inventory](sparql-conformance.md) against expected bindings and reopened datasets. All 97 query syntax and 55 update syntax entries match their parser verdicts. All 13 required SPARQL Update manifests run in CI, including 94 reopened dataset comparisons and 8 additional syntax rejections. All 353 entries in the 13 required Query Language manifests are covered. The conformance inventory tracks the separate interoperability specifications. |
| P1 | Query optimizer | ANALYZE persists per-predicate row counts, distinct endpoints and peak degrees for eager and bounded readers. Basic patterns use adaptive indexed joins and eligible semi-join filtering. EXPLAIN and PROFILE expose estimates, observed rows and execution phases. | The [optimizer fixtures](benchmarks.md#join-estimates-on-analyzed-snapshots) check costed starting pairs, probe versus merge decisions, estimated and observed subjoin cardinality, and result bags for uniform and skewed stars, chains and cycles. Selective sameTerm filters on mandatory triple endpoints use a costed index probe. Tests compare evaluation counts and cover optional, unbound and union cases. |
| P2 | Columnar processing and compression | Serial single-pattern scans pass up to 64 term IDs per column and a selection mask to projection on eager and disk readers. | The [v5 column benchmark](benchmarks.md#column-scans-and-compression) compares result digests and measures bytes per triple, decoded bytes, cold-advised and warm scan throughput, and point latency. |
| P2 | JOIN algorithms | Oversized ordered merge groups stream seeds and reuse buffered peers. | The [JOIN comparison](benchmarks.md#comparing-join-algorithms) checks indexed, merge and candidate-reduction result bags on fixed uniform, skewed, high-fan-out and cyclic inputs. It reports partial bindings, spill, peak RSS and latency. |
| P3 | Vectorized execution | Global and grouped non-DISTINCT COUNT reduce 64-row validity masks for bound terms and expression results. [Scalar and batch measurements](benchmarks.md#global-count-batches) cover both readers. Grouped counts intersect validity and group membership on eager and bounded readers. Mixed COUNT, SUM and AVG can also fold signed integer columns while preserving exact decimal and floating promotion. | Tests cover typed arithmetic columns, grouped masks, RDF term aggregates, unbound/error lanes and ordered DISTINCT replay. [Scalar/batch throughput and RSS](benchmarks.md#integer-sum-and-avg-batches) are measured on both readers. General expressions and spill-aware DISTINCT collectors can fall back to scalar evaluation. |
| P3 | Parallel execution and resource control | A shared worker pool runs eligible scans and indexed joins. JOIN uses bounded batches and the CLI can cancel timed-out queries. | [Concurrent aggregate benchmarks](benchmarks.md#concurrent-aggregate-queries) compare 1, 2, 4 and 8 workers on uniform and skewed inputs. Tests check every group result, bounded workspaces, saturation, worker errors and cancellation. |
| P4 | Vector indexing and full-text search | Snapshot-local exact cosine and budgeted k-d tree [vector retrieval](retrieval.md) and multilingual BM25 literal search are available through C++ and the CLI. | Add nearest-neighbor retrieval with an exact baseline and an evaluated approximate index, plus tokenized full-text search over RDF literals. Test recall, relevance, latency, language handling and visibility after updates, deletes and recovery. |
| P4 | Hybrid retrieval and GraphRAG | [Hybrid retrieval](retrieval.md#hybrid-search-and-graph-evidence) fuses per-resource BM25 and cosine ranks, applies a SPARQL filter and returns bounded, attributed RDF evidence. CI evaluates multilingual ranking and two-hop evidence. | Combine text and vector candidates with SPARQL filtering and bounded graph expansion. Return ranked evidence with RDF resource identifiers and provenance. Evaluate retrieval quality and end-to-end latency on repeatable fixtures. |
| P5 | SDKs and ecosystem | The C++ API and CLI are joined by an [optional HTTP endpoint and versioned Python SDK](http.md). CI exercises query, update, error and reopen behavior over loopback. | Deliver an optional SPARQL HTTP endpoint and a versioned SDK with end-to-end examples for query, update and error handling. Publish reproducible release artifacts and define compatibility across client and server versions. |
| P5 | Observability and operations | The service exposes [latency, throughput, errors, memory, spill and WAL metrics](http.md#service-metrics). Tests exercise a spilling query and a WAL checkpoint. The [release drill](operations.md) rebuilds twice and validates deployment, SDK compatibility, legacy upgrades and live backup/restore from the packaged CLI and wheel. | Expose service-level latency, throughput, errors, memory, spill and WAL metrics. Document deployment, backup, restoration and upgrades. Validate operational procedures against release artifacts. |

Replication and partitioning remain a separate evaluation. Revisit them when
measured single-node capacity or availability requirements establish a need.

[Current architecture](architecture.md) · [Query language](query-language.md) · [Snapshot compatibility](snapshot-format.md)
