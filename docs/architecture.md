# Architecture

TripleBit is an embedded C++20 RDF engine. `Store` exposes immutable
reads and file-based batch writes on one graph. `DatasetStore` atomically
manages a default graph and IRI-named graphs. Operations default to the
calling thread; eligible scans and joins may use a bounded worker pool.
A CLI opens a view for the command; embedded callers can reuse a handle.
The optional Python service is a loopback interface, not a production
multi-tenant boundary. See [storage](storage.md) and [query execution](query-engine.md).

![TripleBit architecture showing RDF builds and edits, indexed SPARQL queries, and durable snapshots](architecture.svg)

The diagram source is editable in Graphviz. [architecture.dot](architecture.dot)

## Component boundaries

| Component | Owns | Contract |
| --- | --- | --- |
| [CLI](../src/cli/main.cpp) | Arguments, streams, exit status and output | Uses public query/storage APIs and shared RDF term helpers for CSV encoding. |
| [Public API](../include/triplebit.hpp) | `Store`, query syntax tree and result callback | Copies of a store share an immutable graph. A callback receives a reusable row of borrowed lexical views. |
| [Syntax](../src/sparql/syntax.cpp) | Tokenization, triple syntax, prefixes and query parsing | Emits a lexical triple or a `Query`. The parser has no dependency on dictionary IDs, indexes or file paths. |
| [RDF values](../src/rdf/rdf_value.cpp) | RDF term identity, typed comparisons and numeric expressions | Used by the parser, query operators and storage. |
| [SPARQL Update](../src/sparql/sparql_update.cpp) | Update templates and request execution | Stages modifications through the transaction API. |
| [Query execution](../src/query/execution.cpp) | Binding slots, cardinality-based pattern order, semi-join reduction, merge eligibility and result semantics | Reads through term lookup, estimates and `Graph::Cursor`. It cannot access the private buckets or postings. |
| [Query algebra](../src/query/algebra.cpp) | Advanced operators, projections and external sorting | Uses storage cursors and the basic-pattern executor. |
| [Graph storage](../src/storage/graph.hpp) | Dictionary, SO/OS chunks, membership and degree indexes | Encodes pairs in [storage.cpp](../src/storage/storage.cpp). [scan.cpp](../src/storage/scan.cpp) applies constraints and yields logical triples in subject–predicate–object order. |
| [Parallel scan](../src/query/parallel/parallel_scan.cpp) | Chunk scheduling, bounded buffers and worker lifetime | Decodes immutable SO chunks. The query executor keeps control of projection, deduplication and early termination. |
| [Snapshot I/O](../src/storage/snapshot.cpp) | Versioned records, physical validation, write locking and atomic publication | Serializes the graph's private chunk representation. Disk format changes must preserve the documented version rules. |

## Import and open

1. The parser emits complete lexical triples. The graph interns subject,
   predicate and object in one 32-bit ID space and groups endpoint pairs by
   predicate. ID zero denotes an unbound query position.
2. The graph sorts and deduplicates subject–object pairs, then builds a
   subject-first (SO) and an object-first (OS) ordering. A graph with one
   logical triple stores one encoded pair in each direction. Each direction
   packs up to 1,024 pairs per chunk and records sparse offsets every eight
   rows for random access.
3. The graph builds ID–Chunk bounds per direction and builds endpoint-to-predicate
   membership and degree data across all buckets. The posting sequences use
   increasing predicate IDs, so membership and enumeration agree in both
   sparse and compressed representations.
4. The snapshot stores the dictionary and physical pair orderings. A query
   open validates the encoded data and rebuilds derived lookup metadata and
   postings. A v1 open derives OS from SO. The eager reader accepts v1–v5.

## A two-hop query

Load these triples using the [quickstart](../README.md#quickstart).

```nt
<urn:alice> <urn:knows> <urn:bob> .
<urn:bob> <urn:knows> <urn:carol> .
```

```sparql
SELECT ?person WHERE {
  <urn:alice> <urn:knows> ?friend .
  ?friend <urn:knows> ?person
}
```

The executor resolves constants to IDs and assigns a slot to each variable.
The SP count estimates one row for the first pattern. The second pattern has
a fixed predicate with two rows before `?friend` binds. A selective
semi-join prepass can seed the candidate domain for `?friend` with Bob and
verify that Bob has an outgoing `knows` edge.

The final join picks the first pattern. The cursor opens the `knows` SO bucket,
uses Alice's ID to locate the candidate chunks and finds the row range by
binary search. With Bob bound, the second pattern probes the same bucket
using Bob as its subject. It binds Carol, and the executor resolves Carol's
ID back to a lexical term for projection. Starting with a known object instead
would use OS. With both endpoints known, the cursor uses the lower-degree
direction. With a variable predicate and a bound endpoint, it enumerates
that endpoint's predicate postings. With both endpoints bound, it checks
their intersection.

When all patterns have fixed predicates and share an endpoint variable, the
executor can merge ordered inputs on that variable. A 16× estimate skew
favors indexed probing. The merge buffers at most 4,096 triples across
inputs and probes oversized groups. Other patterns use adaptive indexed
joins with an optional selective semi-join prepass. The prepass budgets
4,096 estimated seed rows and 8,192 existence probes. A probe can inspect
multiple rows. Result production streams by default. `DISTINCT` retains each
unique projected ID tuple until completion.

Eligible single-pattern scans may assign disjoint batches of up to four SO
chunks to workers. Each worker has one batch buffer, and the caller consumes
batches in scan order with an additional buffer. Pending decoded rows are
therefore bounded by the worker count, independent of graph size. The scan
also holds one descriptor per selected chunk. Joins and file I/O use the
calling thread.

## Updates and visibility

```mermaid
sequenceDiagram
    participant W as Writer
    participant L as Transaction WAL
    participant B as Base snapshot
    participant R as New reader
    W->>L: Sync and publish effective changes
    R->>B: Open base generation
    R->>L: Capture committed segments
    Note over R: Read a stable committed view
    W->>B: Checkpoint replays WAL and replaces base
    W->>L: Remove checkpointed segments
```

A writer applies batches to a private graph and encodes only effective
triple additions and removals in the WAL. Explicit transactions can
query that private graph before commit. A subsequent open replays the
committed segments or overlays them on the disk cursor. Existing readers
keep their original view. Checkpointing materializes committed changes
into a replacement v5 snapshot. V5 binds WAL segments to a persistent
database identity and uses a durable commit head to record visibility.

[Snapshot format and publication guarantees](snapshot-format.md)

## Cross-graph transactions

A managed dataset owns its graph files and one checksummed `HEAD` catalog.
The catalog has a unique commit ID and maps each graph to an immutable v5
base and an ordered list of immutable WAL segments. The component files
belong to the dataset API. Standalone commands should use independent
snapshot files.

1. Begin takes a shared lock on a vacuum-enabled dataset’s permanent `READERS` file, then reads one catalog. Edits lazily open the selected graph and record
   effective changes in a private workspace. A transaction view combines these
   staged graphs with the unchanged graphs from its captured catalog.
2. Commit takes the dataset directory lock and compares the captured commit ID
   with the current ID. A mismatch aborts with a retryable conflict. A writer
   with a matching ID writes and syncs one WAL segment per changed graph,
   then syncs the dataset directory.
3. Commit writes and syncs a temporary catalog and atomically replaces
   `HEAD`. This rename makes the entire change visible. Commit syncs the
   directory again before returning success.

Recovery follows only the published catalog. It validates base identities,
WAL sequence numbers and checksums. A crash before publication leaves the old
state visible and may leave unreferenced files. A crash after the final sync
leaves all graphs committed. A sync error after the rename gives an
indeterminate result. Reopen the dataset to establish its visible state
before retrying. Older catalog references stay valid because commits retain
all base and delta files.

`DatasetStore` currently supports creating a dataset at a new directory,
opening an eager read view, and applying N-Triples edits and SPARQL Update
requests in one transaction. CREATE GRAPH adds a new named graph and may be
followed by writes in the same transaction. INSERT creates a missing named
graph when it adds its first instantiated triple. Each operation sees earlier staged edits. The transaction publishes
all affected graphs through one catalog replacement. One DATA operation can
insert or delete triples in the default graph and several named graphs.

Run `triplebit dataset-checkpoint <dataset-dir> [--memory-mib <N>]` or call
`DatasetStore::checkpoint(directory, graph_workspace)` to consolidate the
WAL chains. The checkpoint holds the dataset writer lock while it prepares
one new base for each graph with committed deltas. It retains the snapshot
identity, advances its generation, and publishes all replacements with one
catalog rename. A repeated checkpoint with no deltas returns zero and
preserves the catalog. Writers that began before a catalog replacement
must retry if they have edits to commit.

The optional budget applies to one graph at a time. The catalog is resident
in addition to this budget. A budget or replay failure during preparation
leaves the prior catalog readable. Old bases and segments stay on disk for
transactions that captured an earlier catalog and may open its files lazily.

Run `triplebit dataset-vacuum <dataset-dir>` or call `DatasetStore::vacuum`
to reclaim disk space after checkpoints or interrupted writes. Vacuum takes
the writer lock, then tries to lock `READERS` exclusively. If a transaction
or backup holds a shared lock, vacuum reports `EWOULDBLOCK`. New readers
can resume when vacuum releases its lock. An eager view returned by
`DatasetStore::open` owns its data and can keep serving queries during vacuum.

Vacuum verifies all live bases, indexes and WAL chains, one graph at a time
in memory. It syncs the current catalog directory, removes unreferenced
regular files bearing a resident graph's ID and a recognized component or
temporary filename, and syncs the directory again. A successful call returns
the number of component files removed. On vacuum-enabled datasets, CREATE records new graph IDs
and DROP records retired IDs in a checksummed GRAPH-OWNERS file bound to the permanent default graph
before publishing the new catalog or graph bases. This lets vacuum reclaim retired and unpublished graphs
after an interruption. Vacuum removes this metadata after syncing component
cleanup. Rerun vacuum after an interruption.

New and restored datasets use a v3 catalog (TBDSET03). Each graph has a
stable namespace for local blank labels and an optional storage prefix for
blanks shared with other graphs. The first cross-graph insertion chooses a
prefix absent from the graph dictionary. Future local labels with that prefix
are escaped. Checkpoint, backup and restore retain both namespaces. The
portable archive (TBDBAK02) includes them alongside each graph identity.

Readers accept v1 and v2 catalogs and TBDBAK01 archives. Publishing a new
catalog upgrades its format, deriving existing local namespaces from the graph
identities. An upgraded v1 dataset retains its original vacuum restrictions.
Backup and restore to a new directory enables vacuum. Earlier implementations
cannot read these new catalogs or archives. Graph snapshots still use v5.

## Relationship to the paper

| Paper section | TripleBit design and implementation choices |
| --- | --- |
| §3.1 Dictionary | Shared endpoint IDs and bidirectional term lookup. The serialized dictionary uses prefix compression. Disk queries resolve lexical terms through a sorted on-disk index. |
| §§3.2–3.4 Triple Matrix | Predicate buckets, dual SO/OS orders, role-tagged 7-bit fields and signed endpoint deltas. TripleBit chunks are capped at 1,024 rows and use restart offsets. The paper's prototype used 64 KiB chunks. |
| §4.1 ID–Chunk | Piecewise least-squares estimates narrow the chunk search. Conservative error bounds cover gaps and repeated endpoint IDs, then exact header search resolves the range. Directions with fewer than eight chunks search headers directly. |
| §§4.2–4.3 Indexes | ID–Predicate membership and SP/OP degrees share posting records. Dense membership uses 7-bit literals and zero/one fills. Sparse membership uses sorted entries. |
| §§5.1–5.2 Execution | Selective scans, merge joins and semi-join reduction followed by full joins. A bounded domain prepass and adaptive probing implement a subset of the paper's dynamic planning algorithm. |

In bounded disk mode, the snapshot reader opens the footer and reads
dictionary lookups, predicate postings and chunk boundaries with positional
reads. Binary search on a bucket's persisted SO or OS boundaries chooses
candidate chunks. Each cursor can reuse its last chunk across probes.
Bulk build and edits materialize the graph in RAM.

[TripleBit paper](https://www.vldb.org/pvldb/vol6/p517-yuan.pdf) · [Roadmap](roadmap.md)
