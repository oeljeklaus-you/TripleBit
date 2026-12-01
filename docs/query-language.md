# Query language and triple input

TripleBit queries one RDF graph stored in a snapshot. The CLI accepts the
supported SPARQL subset shown below. Embedded callers can include
`triplebit.hpp` and use `triplebit::parse_query(std::istream&)`.

## Query forms

| Feature | Accepted form and behavior |
| --- | --- |
| `SELECT` | `SELECT ?s ?o WHERE { ?s <urn:p> ?o }`. Columns follow the projection list. Each projected variable must occur in the pattern, and projection names must be unique. |
| `SELECT *` | Includes each variable once in order of first appearance across the triple patterns. |
| `DISTINCT` | Deduplicates projected lexical bindings before applying `LIMIT`. Without it, different matches can produce duplicate projected rows. |
| `ASK` | Prints `true` for the first complete match and `false` if none exists. |
| `WHERE` | Optional with both query forms. Braces are required. Separate patterns with a dot. A final dot is optional. |
| `PREFIX` | Basic prefixed names, including an empty prefix name. The declaration goes before the query form. Prefixes expand to lexical IRI tokens. |
| `a` | In predicate position, expands to the standard RDF type IRI. |
| `LIMIT` | An unsigned integer after the closing brace. `LIMIT 0` returns no rows for SELECT and `false` for ASK. Result order is unspecified, including under LIMIT. |

A triple pattern accepts variables in any of its three positions. The same
variable must bind to the same lexical term at every occurrence. A missing
constant yields no matches. An empty pattern `{}` has one empty binding, so
`ASK {}` is true. Separate patterns with no shared variables form a Cartesian
product. CLI rows are tab-separated RDF term tokens without headers. A
matching constant-only `SELECT *` yields a blank line.

```sparql
PREFIX ex: <urn:>
SELECT DISTINCT ?person WHERE {
  ex:alice ex:knows ?friend .
  ?friend ex:knows ?person .
}
LIMIT 10
```

The supported subset covers fixed-length traversal written as explicit
triple patterns. `FILTER`, `OPTIONAL`, `UNION`, `ORDER BY`,
`OFFSET`, aggregation, property paths, named graphs and SPARQL Update
syntax are currently outside this subset. Query blank node labels are
rejected. Use the CLI's `insert`, `delete` and `update` commands for writes.

## Triple input

Bulk import and edits use the same N-Triples-style token stream. The examples
below illustrate IRIs, blank node labels, language tags, datatype IRIs and
comments.

```nt
# Terms are kept in lexical form.
<urn:alice> <urn:knows> _:person1 .
_:person1 <urn:name> "Caroline"@en .
_:person1 <urn:age> "34"^^<http://www.w3.org/2001/XMLSchema#integer> .
```

Every triple ends with a dot. An object may be a quoted literal. The
loader reports malformed delimiters, incomplete triples and variables in the
input. It keeps lexical spellings, including escapes and language-tag
spelling. Full RDF syntax validation and equivalence under datatype or
Unicode normalization are outside the current loader. Use graph-local
lexical blank node labels consistently across edit files.

## C++ result lifetime

`Store::select` calls the supplied callback for each result. The engine
reuses the row container between calls. The string views borrow terms from
the queried graph, so copy strings for use after the last handle to that
graph is released. `Store::ask` returns a boolean. Both functions check
that the supplied query has the expected form.

## Parallel scans and joins

The CLI accepts `--threads N` after the query input, and the library exposes
`Store::select_parallel(query, emit, N)`. The worker limit is 1 through 64.
One thread uses the ordinary serial query path.

Parallel decoding is eligible for a single `SELECT` triple pattern with
distinct subject and object variables, and either a constant predicate or a
third distinct variable. The scan must contain at least 8,192 candidate
triples and, when present, the limit must be at least 1,024. Single-pattern
ASK, bound endpoints, repeated variables and smaller scans use the serial path.

Workers decode disjoint SO chunk batches. Results are delivered from the
calling thread, which applies projection, `DISTINCT` and `LIMIT` across all
batches. Early completion and callback exceptions stop the scheduled work.

Parallel JOIN processes batches from the first indexed pattern. Each worker
probes the remaining patterns with its own bindings and cursors. This works
for stars, chains and cycles. The planner looks for at least 4,096 estimated
seed rows. Bounded disk queries use the serial executor.

Scans and joins share a reusable process-wide pool capped at the reported
hardware concurrency and at most 64 workers. A concurrent or nested query
can get fewer workers or run serially when the pool is busy. JOIN caps the
queued and active result payload at 2 MiB per query. The calling thread
applies projection deduplication, LIMIT and ASK to the combined stream.
Parallel results have unspecified order. Embedded callers can pass a
`std::stop_token` to `select_parallel`, `ask_parallel` or `profile`.

## Query plans and profiles

```sh
triplebit explain graph.tb query.rq --threads 4
triplebit profile graph.tb query.rq --threads 4
```

Both commands accept SELECT or ASK and support `-` for standard input.
The optional worker limit follows the rules for ordinary queries. `explain`
prints the selected strategy and initial pattern estimates to stdout without
executing the query operators. Opening the snapshot still follows the usual
validation path. `profile` runs the query with instrumentation, writes the
regular results to stdout, and prints the plan and counters to stderr.

| Field | Meaning |
| --- | --- |
| `estimated_rows` | Cardinality estimate for each triple pattern with its query constants. Estimates precede repeated-variable checks, domain filtering and bindings from other patterns. |
| `so_chunks`, `os_chunks` | Candidate chunks for that initial access, counted by direction. Runtime bindings can change the direction and candidate range. |
| `initial_pattern` | One-based choice for the first indexed probe before optional domain reduction. The join chooses subsequent patterns using current bindings. |
| `planned_workers`, `actual_workers` | Planned and reserved scan or JOIN workers. Serial execution counts as one and an empty plan counts as zero. The parallel caller is excluded. |
| `actual_strategy`, `join_active_workers` | Runtime strategy and workers that processed at least one JOIN seed batch. |
| `join_batches`, `join_seed_rows`, `join_produced_rows` | Seed batches, seed rows pulled, and complete bindings produced before caller-side deduplication or early completion. |
| `opens`, `actual_rows`, `chunks` | Per-phase cursor starts, candidate rows delivered to the consuming operator, and chunk visits. Repeated visits to a chunk are counted each time. |
| `parallel_decoded_rows` | Rows decoded by workers. With early termination, workers can decode more rows than the caller consumes. Parallel chunks count all decoded chunks. |
| `solutions`, `output_rows` | Complete bindings seen and rows emitted after projection deduplication. Both count up to early termination. ASK reports one on success and zero on failure. |

The runtime phases are `reduction` for semi-join scans and existence
probes, `merge` for ordered merge inputs, `probe` for indexed lookup,
`group` for buffered merge rows, and `parallel` for worker scans. Group
reads report zero chunk visits because their rows are already decoded.
The report lists phases that opened an input. Embedded callers can use
`Store::explain` and `Store::profile` to get the structured counters.

## Disk queries

`query`, `explain`, `profile` and `info` accept `--memory-mib N` for
v4 snapshots. The disk reader takes a file descriptor and reads indexed
metadata and candidate chunks on demand. `triplebit pack old.tb new.tb`
upgrades v1–v3 snapshots using the eager reader. New builds already write v4.

Embedded callers can use `Store::open_disk(path, bytes)` with at least
64 KiB. Disk queries run on one thread, using indexed scans and joins.
Each active scan cursor can retain one compressed chunk for reuse. Profile
`disk_reads` counts chunk payload fetches and `disk_hits` counts reuse of
the cursor's cached chunk. Metadata and dictionary reads are separate.

Committed WAL changes are merged with the base by a memory-budgeted
overlay. If the WAL exceeds the budget, increase the budget or run
`triplebit checkpoint graph.tb`. Chunk counts describe access to base
snapshot chunks. The returned row counts include changes from the overlay.

The per-query budget reserves workspace for the plan and cursors, and bounds
projection buffers and DISTINCT state. A query that exceeds it fails with a
budget error. A streaming query may already have emitted rows when that
happens. The query AST supplied by the caller, output retained by callbacks,
and the operating system file cache are outside this budget. Disk result
views remain valid during the callback. Copy rows that need to outlive it.

## Explicit transactions

```text
BEGIN
DELETE old.nt
INSERT new.nt
COMMIT
```

Run the script with `triplebit transaction graph.tb changes.txn`.
Paths are relative to the working directory. Use `ROLLBACK` to discard
the transaction. Each script contains one transaction, and the whole script
must be valid before publication.

In C++, call `Store::begin(path)`, then `apply(stream, edit)` for each
batch. `view()` creates a read-only Store that includes the pending changes.
`commit()` publishes them, and `rollback()` or destroying the transaction
discards uncommitted work. If another writer commits first, retry the
operation from a fresh transaction. The existing `insert`, `delete` and
`update` commands each run in one implicit transaction.
