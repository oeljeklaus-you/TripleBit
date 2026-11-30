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
| P0 | Correctness and query diagnostics | `explain` and `profile` expose row estimates, actual row and chunk counts, and worker selection. The LUBM fixture checks explicit answers, with a Jena TDB2 comparison configured in Linux CI. | Match result multisets and ASK outcomes against Jena TDB2 in the [LUBM test harness](benchmarks.md#lubm-query-correctness). |
| P0 | Single-node storage and memory | V4 supports bounded disk queries. Bulk build and edits still materialize the graph, and oversized DISTINCT reports a budget error. | Verify query equivalence above the budget and record peak RSS and cold-cache measurements with the [disk benchmark](benchmarks.md#bounded-disk-queries). |
| P1 | Transactions and recovery | Each effective batch atomically replaces the complete snapshot. There are no explicit multi-statement transactions or incremental recovery. | Provide begin, commit and rollback over an incremental persistence design. Verify reader isolation and process-crash recovery at each publication stage. |
| P1 | Parallel operators and resource control | An eligible SELECT scan can decode chunks in parallel. Query startup, joins and result processing remain serial. | Add reusable workers, parallel join work and cancellation. Verify result equivalence and publish latency, throughput and peak memory for 1, 2, 4 and 8 workers under both uniform and skewed workloads. |
| P1 | SPARQL and RDF semantics | The current subset covers basic graph patterns and simple projection. | Add and validate the highest-value operators first, including FILTER, OPTIONAL, ORDER BY and aggregation. Follow with typed values, named graphs, property paths and SPARQL Update as needed by target workloads. |
| P2 | Deployment and operations | The public interface is embedded C++ and the CLI. | Provide an optional SPARQL HTTP endpoint, client integration, operation metrics, backup and restore documentation, and versioned release artifacts. |
| P3 | Multi-node operation | The engine targets one machine. | Evaluate replication or partitioning against specific single-node capacity and availability limits. |

[Current architecture](architecture.md) · [Query language](query-language.md) · [Snapshot compatibility](snapshot-format.md)
