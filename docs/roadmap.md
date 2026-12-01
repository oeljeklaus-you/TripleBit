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

## Roadmap after v0.1.0

The P0–P5 acceptance record below belongs to [v0.1.0](https://github.com/oeljeklaus-you/TripleBit/releases/tag/v0.1.0), commit `7318cd2f`. Work through the following milestones in order. Each row stays open until the implementation, tests and evidence are available on main. Benchmark reports must identify hardware, software revisions, data sources and measurement commands.

| Milestone | Deliverable | Acceptance |
| --- | --- | --- |
| S1 · v0.2 | Resident HTTP engine, concurrent snapshot readers, queued writes, bounded admission and query cancellation. | Exercise 16 HTTP readers and one continuous writer. Check that old readers keep one snapshot and a new request sees a completed commit. Verify overload, cancellation, worker reuse, clean shutdown and v1 SDK compatibility. Report end-to-end p95/p99 and write throughput. |
| S2 · v0.2 | Turtle, N-Quads and TriG ingestion/export, named graphs over HTTP, Graph Store Protocol and SPARQL SELECT JSON. | Round-trip terms and graph names, including empty named graphs in formats that express them. Test standard media types, graph replacement and failures. An unmodified Java RDF4J client loads two graphs, joins across them and replaces one graph without changing the other. |
| S3 · v0.2 | Public single-node comparison with Oxigraph and Jena TDB2/Fuseki. | At 1M and 10M triples, verify result multisets before measuring import time, file size, peak RSS and point, star and three-hop query p50/p95. Distinguish engine and HTTP timings and cold/warm reads. Measure sustained inserts/deletes, read p99 during checkpoint, restart time and recovered contents. Publish raw results and repeatable commands at both scales. |
| S4 · v0.3 | Persist text and vector indexes by committed generation, apply incremental inserts/deletes and improve selective filtered retrieval. | Test restart, interrupted index publication, updates, deletes and old-reader isolation. Compare lexical, vector and hybrid modes on 100K real texts with 768-dimensional embeddings and relevance judgments. Report Recall@10, filtered recall and result count, p95, index size and update visibility latency. Include a restrictive filter with at least ten eligible answers. |
| S5 · next | SHACL validation for minCount, maxCount, datatype and class, offline and at transaction commit. | Test conforming and violating graphs, validate RDF reports including focus node and result path where applicable, and prove a failed validation rolls back the entire transaction. Publish the supported subset. |
| S6 · next | Shortest paths, neighborhoods bounded by predicate, direction and depth, and a lightweight graph workbench. | Verify path lengths and RDF evidence on ties, cycles and disconnected graphs. In the workbench, run SPARQL, view EXPLAIN, click to expand a node, and inspect the returned path statements. |

S1 implementation and acceptance tests. Bounded concurrent HTTP admission, serialized service writes, an overload counter and SDK regressions are present. Workers reuse resident engines and refresh v5 views on publication; tests cover external commits, deadlines, replacement of a dead worker and shutdown. The [16-reader, one-writer HTTP workload](benchmarks.md#http-readers-during-continuous-commits) verifies complete reads and post-commit visibility. The v1 client can also cancel queued and active reads while all query slots are occupied. These tests and the mixed workload run in CI.

S2 in progress. HTTP SELECT negotiates SPARQL Results JSON, including unbound, typed, language-tagged and blank-node bindings. RDF formats, managed graph HTTP and the RDF4J round trip are still open.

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
