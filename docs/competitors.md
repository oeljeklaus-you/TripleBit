# RDF database comparison

This is a living engineering comparison, not a ranking. The first baseline
was reviewed on 2026-12-02. Compare RDF semantics and performance with
Jena TDB2, RDF4J NativeStore, Virtuoso, Oxigraph and GraphDB only where
the tested interfaces and guarantees are comparable. Neo4j is a property
graph reference for workflows, developer tools and business packaging,
not a SPARQL correctness or performance baseline.

| System and primary sources | Storage, indexing and execution reference | Transactions, recovery and import reference | Deployment, client and product reference |
| --- | --- | --- | --- |
| Apache Jena [TDB2](https://jena.apache.org/documentation/tdb2/) and [tools](https://jena.apache.org/documentation/tdb2/tdb2_cmds.html) | Native single-machine RDF storage, SPARQL via ARQ. Inspect TDB2 index, optimizer statistics and cache settings at a pinned build before interpreting memory comparisons. | [TDB transactions](https://jena.apache.org/documentation/tdb/tdb_transactions.html) and TDB2 tooling provide a reference for reader visibility, transactions, load and compaction; compaction is not the same operation as a WAL checkpoint. | Embedded Java through Jena; Fuseki for service use. Primary SPARQL correctness and interoperable bulk-workflow reference. |
| Eclipse [RDF4J Repository API](https://rdf4j.org/documentation/programming/repository/) and [configuration](https://rdf4j.org/documentation/reference/configuration/) | Repository and Sail abstractions; MemoryStore is distinct from disk-backed NativeStore. Configuration exposes native triple-index permutations; pin them and the JVM heap. | Repository connections expose transactions and isolation options; available isolation and recovery behavior are backend-dependent. Exercise Rio/RDF4J standard parsing/import and named graphs. | Java Repository/Sail or HTTP endpoint. TripleBit passes a stock client test; it has a separate HTTP Java SDK, not an implementation of the RDF4J storage API. |
| OpenLink [Virtuoso index scheme](https://docs.openlinksw.com/virtuoso/rdfperfrdfscheme/) and [bulk loading](https://docs.openlinksw.com/virtuoso/fn_ld_dir/) | RDF quads and documented full/partial index layouts; default vs alternate schemes and buffer settings matter. Study operational tuning and cost plans rather than copying physical design. | Examine configured transaction logging and restore procedure plus the parallel bulk loader under pinned load settings. Do not compare reduced logging with fully durable writes. | Reference for RDF-scale deployment and [edition packaging](https://virtuoso.openlinksw.com/); compare SPARQL first, not unrelated SQL interfaces. |
| [Oxigraph Store](https://docs.rs/oxigraph/latest/oxigraph/store/struct.Store.html) and [project](https://github.com/oxigraph/oxigraph) | Rust RDF/SPARQL store backed on disk by RocksDB, with an in-memory alternative. Measure block cache and compaction effects and do not substitute a memory store for on-disk execution. | Documented repeatable reads, transactional updates, bulk-loading and storage backup APIs. Pin engine version and test visible commits and reopen; embedded backup and HTTP maintenance are separate operations. | Rust and Python interfaces plus server. Immediate same-host comparator for a compact RDF engine and data correctness. |
| Ontotext [GraphDB storage](https://graphdb.ontotext.com/documentation/11.2/storage.html) and [product documentation](https://graphdb.ontotext.com/documentation/11.2/) | RDF repositories, core and optional indexes, inference/rulesets and enterprise knowledge-graph workflow. Fix inference and import settings before comparing size, memory or counts. | Compare repository transaction and backup/restore procedures for the chosen edition. Include explicit vs inferred triples when validating import and recovery. | Reference for workbench, RDF quality and enterprise deployments; pin edition and configuration. |
| [Neo4j plans](https://neo4j.com/docs/cypher-manual/current/planning-and-tuning/execution-plans/), [operations](https://neo4j.com/docs/operations-manual/current/database-internals/checkpointing/) and [Community/AuraDB](https://neo4j.com/product/community-edition/) | Property graph and Cypher. Learn from access-path explanations, measured rows, graph exploration and keeping execution/plan diagnostics distinct. | Learn from transaction inspection/cancellation, operational checkpoints and documented recovery. Do not substitute a property-graph import for RDF interchange or conformance. | Client/Browser experience and community/self-managed/managed packaging, not a mandate to add Cypher, Bolt, clustering or an enterprise edition now. |

## Comparison protocol

1. Pin engine, edition, commit/artifact, dataset and query hashes. Record OS,
   CPU, available RAM, compiler/runtime, JVM heap, indexes, reasoning,
   durability, transport, threads, cache and import settings. Mark details
   not verified rather than guessing internals.
2. Validate result bags, term and graph identity, and full contents on reopen
   before timing. Keep default-graph semantics the same. Report unsupported
   queries; do not drop them silently or substitute a different workload.
3. Report engine vs HTTP separately, warm vs attempted cold explicitly, and
   report p50/p95/p99 with samples and raw data. Record total persistent and
   transient bytes, bytes per triple, per-process peak RSS, import time,
   query throughput and durability settings. Do not compare RSS with a
   working-memory budget or one engine’s checkpoint with another's backup.
4. Start from [the S3 reproducible comparison](s3-patents.md). Extend to
   multi-predicate LUBM/BSBM and checkpoint read tails as separate experiments.
   Keep citations to official references and add revisions and measurement
   artifacts as the project evolves. Benchmarking never implies copied code,
   format compatibility or a legal conclusion.
