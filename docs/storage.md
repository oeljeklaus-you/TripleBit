# Storage engine

TripleBit interns RDF terms as integer IDs and groups pairs by predicate.
Each bucket has subject-first and object-first order; the dictionary and
ordered, role-tagged compressed pairs are persisted. The two layouts
support targeted scans in both directions. In-memory lookup uses fitted
chunk bounds and endpoint-to-predicate postings; the v5 disk reader uses
persisted dictionary, chunk-boundary and posting indexes. The disk cursor
only decodes candidate chunks. See [paper mapping](architecture.md#relationship-to-the-paper),
[the snapshot format](snapshot-format.md) and [the implementation](../src/storage).

An immutable base plus committed WAL is one snapshot's visible state.
A managed dataset publishes all changed graphs through one checksummed
catalog replacement; older readers keep their captured generation.
Checkpoint takes the committed chain into a new base; vacuum must not
remove data pinned by readers. Optional planner statistics follow the
committed base and WAL and are not required for recovery.

A disk view also keeps a bounded summary of changed predicates and
predicate/endpoint pairs during WAL replay. A noncolliding slot can prove
a key was never changed; scans can then bypass an exact WAL index probe
or an appended-overlay iterator for that key. Predicate and bound-endpoint
checks are performed at bucket admission; fully collided endpoint tables
are not probed on every row. Changed keys and collisions
still use the exact index. A zero net delta is not an absence proof, and
the summary follows the pinned view rather than a later catalog.

Bounded disk writes reuse exact positive term-ID lookups within a large
input batch. The small fixed cache starts after a few rows, stores only
canonical, already-encoded lexical keys, and is discarded with the
batch. A missing term, a collision, or a long term uses the existing
lookup; no negative results or transaction state are cached. The same
bounded, per-batch reserve can retain verified lexical-index midpoint
records during base dictionary searches for distinct terms when the
transaction starts from a compacted graph. Writes starting with live
WAL retain the earlier lookup path. The local
WAL dictionary is checked first; a fresh batch revalidates records and
does not reuse another view's cache.

[Bounded bulk build and query](snapshot-format.md#bounded-bulk-build) use
scratch files where appropriate. These workspace guarantees are not a
process RSS ceiling. Managed queries still open the complete dataset in
memory. See [operations](operations.md) for backup/restore and [benchmarks](benchmark.md)
for what has actually been measured.
