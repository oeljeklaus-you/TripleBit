# Roadmap

TripleBit is an embedded C++20 RDF store. Apache Jena TDB2 is the closest
comparison for RDF storage, SPARQL and transaction behavior. MonetDB is a
column-oriented SQL analytics reference for single-node execution and query
parallelism. Neo4j is a property-graph reference for query diagnostics and
graph execution. Their data models and query languages differ.

- [Apache Jena TDB2](https://jena.apache.org/documentation/tdb2/) and [TDB transaction behavior](https://jena.apache.org/documentation/tdb/tdb_transactions.html)
- [MonetDB execution thread configuration](https://www.monetdb.org/documentation-Aug2024/admin-guide/manpages/monetdb/) and [transaction management](https://www.monetdb.org/documentation-Dec2025/user-guide/sql-manual/transactions/)
- [Neo4j runtime concepts](https://neo4j.com/docs/cypher-manual/25/planning-and-tuning/runtimes/concepts/)

| Priority | Area | Current gap | Acceptance criterion |
| --- | --- | --- | --- |
| P0 | RDF correctness and query diagnostics | Canonical RDF term identity is shared across import, query and updates. `explain` and `profile` expose row estimates, actual row and chunk counts, and worker selection. The LUBM fixture checks explicit answers, with a Jena TDB2 comparison configured in Linux CI. | Run the selected RDF identity and LUBM differential cases in CI. Expand coverage with the SPARQL test manifests. |
| P0 | Backup and recovery | V5 supports persistent IDs, a durable WAL head and verified backup/restore. Engine tests stop real writer processes at both sides of WAL head publication and snapshot replacement, and reject missing committed segments. | Keep publication and missing-segment regressions in CI. |
| P1 | Query executor | Eager and disk algebra reuse the basic JOIN engine for adjacent triples. PROFILE reports row counts, workspace usage and exclusive wall-clock time by execution phase, including parallel scan and JOIN coordination. | Move advanced operators to typed batches. |
| P1 | Single-node storage and memory | Disk queries support top-K, external sorting, external projection DISTINCT, spillable GROUP BY and spillable aggregate DISTINCT keys within a group. Bounded bulk builds construct both v5 index orders from streamed N-Triples. Bounded writes probe v5 indexes, and bounded checkpoints merge WAL into a new v5 snapshot. | Add disk-backed deltas for larger transactions. Record peak RSS and cold-cache measurements with the [disk benchmark](benchmarks.md#bounded-disk-queries). |
| P1 | Transactions and recovery | WAL commits and checkpoints support explicit transactions, reader isolation, and recovery of published changes. Bounded writers share the WAL format and conflict detection, and support SPARQL Update with disk-backed template staging. Checkpoint retries verify the published base and reclaim retired WAL from the same database. | Spill effective transaction deltas and their replay state for larger transactions. |
| P1 | Parallel operators and resource control | A shared worker pool runs eligible scans and indexed joins. JOIN uses bounded batches. The CLI can request query cancellation after a timeout. | Verify result equivalence and measure latency, throughput and peak memory for 1, 2, 4 and 8 workers under uniform and skewed workloads. |
| P1 | SPARQL and RDF semantics | The engine supports SELECT, ASK, CONSTRUCT and outgoing-triple DESCRIBE, FILTER with correlated EXISTS and NOT EXISTS, OPTIONAL, UNION, MINUS, BIND, VALUES, expressions, grouping and HAVING, compound property paths, RDF merge of registered FROM sources with FROM NAMED selection, and default-graph SPARQL Update with USING and USING NAMED sources. Named writes support single-target WITH, fixed GRAPH templates and CLEAR GRAPH. Query and update prologues resolve relative IRIs using BASE. | Implement the [dataset commit head](architecture.md#cross-graph-transactions) for atomic updates across graph snapshots and expand SPARQL conformance coverage for graph patterns and solution modifiers. |
| P2 | Deployment and operations | The public interface is embedded C++ and the CLI. | Provide an optional SPARQL HTTP endpoint, client integration, operation metrics, backup and restore documentation, and versioned release artifacts. |
| P3 | Multi-node operation | The engine targets one machine. | Evaluate replication or partitioning against specific single-node capacity and availability limits. |

[Current architecture](architecture.md) · [Query language](query-language.md) · [Snapshot compatibility](snapshot-format.md)
