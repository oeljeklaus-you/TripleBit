# Changelog

## Unreleased

- The opt-in memory traversal helper rebuilds after managed WAL commits and
  switches versions without a restart. Current reads fall back to disk while
  warming; admitted old reads can finish and old helpers are reaped on idle.
- Bind the loopback HTTP endpoint without waiting for reverse DNS.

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
