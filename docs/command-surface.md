# Command and capability inventory

[简体中文](command-surface.zh-CN.md)

This inventory distinguishes the standalone snapshot file from the managed
dataset directory. It records public interfaces, not the private protocol
worker commands. **Supported** means an available interface in the stated
mode; **partial** means a workflow or format is available only through the
listed surface; **planned** is not supported today.

## Public CLI

Examples assume an installed `triplebit`. The inputs are local RDF, SPARQL or
transaction files as named; pass `-` for stdin where shown by `triplebit --help`.
Run the [automated example](../tests/command_surface.py) for a self-contained
fixture that exercises all the commands below.

| Command | Example | Supported scope |
| --- | --- | --- |
| `memory-session` | `triplebit memory-session --address-space-mib 256 --timeout-ms 5000` | Experimental Linux-only volatile default graph, framed stdin/stdout; SELECT/ASK and INSERT DATA/DELETE DATA only. No durability. See [preview protocol](#volatile-memory-session-preview). |
| `build` | `triplebit build graph.nt graph.tb --memory-mib 8` | Build a standalone snapshot from N-Triples. |
| `pack` | `triplebit pack graph.tb packed.tb` | Rewrite a standalone snapshot to the current format; use another file. |
| `insert` | `triplebit insert graph.tb additions.nt` | Commit N-Triples additions to a standalone snapshot. |
| `delete` | `triplebit delete graph.tb removals.nt` | Commit matching N-Triples deletions from a standalone snapshot. |
| `update` | `triplebit update graph.tb removals.nt additions.nt` | Commit deletes and inserts together; at most one input uses stdin. |
| `sparql-update` | `triplebit sparql-update graph.tb edit.ru` | Run an atomic SPARQL Update against one writable snapshot. |
| `transaction` | `triplebit transaction graph.tb changes.txn` | Standalone script: BEGIN, file-backed INSERT/DELETE/SPARQL, COMMIT or ROLLBACK; no SELECT command. |
| `checkpoint` | `triplebit checkpoint graph.tb` | Compact standalone WAL into the snapshot. Optional `--timing` emits a JSON phase breakdown. `--pin-inputs` lets the initial attempt prepare up to 64 WAL segments outside the shared lock. |
| `dataset-create` | `triplebit dataset-create data` | Create one managed catalog at a new path. |
| `dataset-write-receipts` | `triplebit dataset-write-receipts data` | Read the committed catalog version, used slots, capacity and remaining slots without changing the dataset. |
| `dataset-write-receipt-list` | `triplebit dataset-write-receipt-list data --limit 50` | List a bounded page of active receipt IDs and effects; continuation requires the original catalog version. |
| `dataset-backup-write-receipt` | `triplebit dataset-backup-write-receipt backup REQUEST_ID --expect-archive-id ID` | Inspect the exact archive catalog receipt (absence means not observed); graph components are not checked. |
| `dataset-write-receipt-segment-stage` | `triplebit dataset-write-receipt-segment-stage data backup candidate --expect-version TOKEN --expect-archive-id ID` | Stage a verified, unbound cold segment in a private separate directory; no HEAD or quota change. |
| `dataset-write-receipt-segment-verify` | `triplebit dataset-write-receipt-segment-verify data backup candidate --expect-version TOKEN --expect-archive-id ID --expect-segment-id SHA256` | Recheck exact receipt rows and archive components against a pinned protected catalog and candidate; no authorization to rotate. |
| `dataset-write-receipt-rotate` | `triplebit dataset-write-receipt-rotate data backup candidate --expect-version TOKEN --expect-archive-id ID --expect-segment-id SHA256` | Atomically bind the verified active set to an immutable cold segment and reset active usage; never delete receipt files. |
| `dataset-write-receipt-segment-status` | `triplebit dataset-write-receipt-segment-status data [--expect-version TOKEN]` | Fully verify receipts at one pinned catalog; report active usage, bound IDs, archived row count and cold segment headroom independently. |
| `dataset-write-receipt-segments-compact` | `triplebit dataset-write-receipt-segments-compact data --expect-version TOKEN` | Atomically merge compatible cold segments to reduce lookup amplification; active quota and every receipt remain unchanged. |
| `dataset-write-receipt-archive-preflight` | `triplebit dataset-write-receipt-archive-preflight data backup --expect-version TOKEN --expect-archive-id ID` | Verify all archive graph components and equality of the protected receipt sets, not RDF equivalence or original source provenance; no reclamation authorization. |
| `dataset-write-receipt-preflight` | `triplebit dataset-write-receipt-preflight data --expect-version TOKEN` | Verify receipt rows in the pinned catalog; does not authorize or perform reclamation. |
| `dataset-write-receipt-policy` | `triplebit dataset-write-receipt-policy data` | Read or explicitly enable the persistent fenced-receipt requirement. |
| `dataset-write-receipt-limit` | `triplebit dataset-write-receipt-limit data 4096 [--expect-version TOKEN]` | Set the receipt capacity to 1024 or 4096 without deleting receipts; optional exact reviewed catalog fence rejects stale requests even if the limit already matches. [Review compatibility before expanding](receipt-index-experiment.md). |
| `dataset-write-receipt` | `triplebit dataset-write-receipt data 0123456789abcdef0123456789abcdef` | Look up the committed receipt by ID. A `not_observed` result does not prove the write failed. |
| `dataset-list` | `triplebit dataset-list data --json --limit 50` | List graph names from the catalog only. Text mode retains the full listing; JSON mode [paginates one version](http.md#managed-graph-catalog), including empty named graphs. Both modes accept trailing `--timeout-ms N`. |
| `dataset-shortest-path` | `triplebit dataset-shortest-path data '<urn:start>' '<urn:end>' --max-hops 4` | Unweighted resource path with original RDF edges; reports search limits separately from unreachable. |
| `dataset-personalized-rank` | `triplebit dataset-personalized-rank data '<urn:start>' --predicate '<urn:linked>' --max-hops 3` | Bounded native personalized PageRank over one pinned graph and explicit predicates; no partial scores on resource limits. |
| `dataset-neighbors` | `triplebit dataset-neighbors data '<urn:node>' --direction both` | Bounded one-hop RDF edges from one committed managed view; filter by graph and predicate. Optional `--max-hops` selects versioned breadth-first discovery. |
| `dataset-health` | `triplebit dataset-health data` | Check snapshot metadata and WAL headers; JSON ready/not_ready. Optional `--graph` limits the component checks to one graph, with optional `--expect-version`. Both scopes accept trailing `--timeout-ms N`. Whole-catalog `--with-receipt-headroom` adds same-version active and cold reference counts (explicitly unverified archive metadata). Use dataset-verify for payload integrity. |
| `dataset-info` | `triplebit dataset-info data` | Report committed triple and WAL segment counts by graph as TSV. With `--graph DEFAULT` or `--graph '<iri>'`, open only that graph and return versioned JSON; `--expect-version <token>` is optional. Use `--with-version` or `--expect-version <token>` without a graph selector for whole-dataset JSON. |
| `dataset-analyze` | `triplebit dataset-analyze data` | Refresh planner statistics and report the sum of predicate counts. Optional `--graph DEFAULT` or `--graph '<iri>'` refreshes one graph and returns JSON; optional `--expect-version <token>` rejects a stale catalog. Does not publish a new catalog; waits for and blocks data writers. |
| `dataset-verify` | `triplebit dataset-verify data` | Verify committed snapshots, indexes and WAL one graph at a time. `--with-version` or `--expect-version TOKEN` returns a [whole-dataset receipt](operations.md#back-up-an-inspected-catalog-version). Use `--graph` with `DEFAULT` or an IRI for [a versioned JSON check of one graph](operations.md#managed-datasets). Add `--expect-version TOKEN --with-triple-count` to a scoped check for its exact post-WAL count. This does not mutate the dataset or check obsolete files. |
| `dataset-validate` | `triplebit dataset-validate data DEFAULT '<urn:shapes>'` | Read-only SHACL subset on the selected data and shapes graphs. `--with-version` records the catalog; `--expect-version` rejects changes. Does not enforce writes. |
| `dataset-append-graph` | `triplebit dataset-append-graph data urn:inventory --graph-memory-mib 1 < batch.nt` | Local ground-only insert into one registered named graph; no blanks, graph creation or update language. Optional `--expect-version` refuses a changed catalog before committing the append. With a version, `--dry-run` counts planned and existing triples without writing. `--with-receipt` returns the exact commit versions for a version-pinned append. With the original version, `--request-id` records a durable, replayable receipt for the exact batch; it is exclusive with preview and transient receipt. |
| `dataset-export` | `triplebit dataset-export data trig --graph-memory-mib 1` | Optional disk-backed reads with a per-graph workspace. Explicit Turtle scope (`--graph DEFAULT` or `--graph <absolute-IRI>`) can require `--expect-version <token>`; only TriG preserves empty named graphs in a dataset export. Optional `--output <file>` publishes a complete file atomically outside the dataset. |
| `dataset-query` | `triplebit dataset-query data query.rq` | Open one managed catalog in memory, or use `--graph-memory-mib <N>` for disk-indexed reads. SELECT accepts `--format csv` or `tsv`; SELECT/ASK accept `json` or `xml`. |
| `dataset-subclass-membership` | `triplebit dataset-subclass-membership data '<urn:data>' '<urn:schema>' --graph-memory-mib 8 --timeout-ms 5000` | Read direct and subclass-derived IRI membership from exactly two registered named graphs under one pin; versioned JSON, optional `--expect-version`, strict limits. Not general RDFS inference. |
| `dataset-domain-range-membership` | `triplebit dataset-domain-range-membership data '<urn:data>' '<urn:schema>' --graph-memory-mib 8 --timeout-ms 5000` | Explicit domain/range type derivation on ground property statements plus subclass closure; same bounded pinned output, no subproperty inference. |
| `dataset-subproperty-membership` | `triplebit dataset-subproperty-membership data '<urn:data>' '<urn:schema>' --graph-memory-mib 8 --timeout-ms 5000` | Type membership from explicit property statements and transitive subproperty domain/range inheritance, then subclass closure. Returns separate `subproperty_domain_range_subclass` profile; no generated property triples or OWL inference. |
| `dataset-equivalent-class-membership` | `triplebit dataset-equivalent-class-membership data '<urn:data>' '<urn:schema>' --graph-memory-mib 8 --timeout-ms 5000` | Independent explicit named-IRI type profile: symmetric OWL equivalentClass and directed RDFS subClassOf closure. Read-only; no anonymous class expressions, domain/range rules, materialization or general OWL reasoning. |
| `dataset-explain` | `triplebit dataset-explain data join.rq` | Plan against one committed catalog without running the SPARQL query; plan on stdout. |
| `dataset-profile` | `triplebit dataset-profile data join.rq --timeout-ms 5000` | Run once; results on stdout and measured diagnostics on stderr. |
| `dataset-update` | `triplebit dataset-update data edit.ru --load-source '<urn:source>' source.nt` | Atomic multi-graph update. LOAD uses an explicit local N-Triples mapping. Use `--validate` to guard a commit with supported SHACL checks. Version-pinned `--dry-run` accepts an explicit Linux `--address-space-mib` limit. Add `--request-id` with an exact version and validation scope for a durable guarded receipt; the recorded operation also accepts the Linux process limit. |
| `dataset-transaction` | `triplebit dataset-transaction data edits.txn [--expect-version TOKEN]` | Explicit BEGIN, file-backed SPARQL updates and staged queries, then COMMIT or ROLLBACK; reads through script EOF before publishing. Optional reviewed catalog fence checks BEGIN and COMMIT (unreleased source). Also supports [raw graph edits with an optional `--expect-version` guard and commit receipt](operations.md#concurrent-managed-graph-edits). |
| `dataset-checkpoint` | `triplebit dataset-checkpoint data --memory-mib 8` | Compact managed graphs; the limit is per-graph workspace. Optional `--progress` reports JSON lines to stderr; `--timing` emits phase timings as JSON to stdout. With `--no-locked-rebuild`, a conflict that would require encoding under the writer lock instead defers with exit 75; retry later. The normal publication lock may still wait. WAL-only mode accepts `--yield-to-writes` before the memory option and exits 75 when an active write prevents publication. A positive `--min-wal-segments <N>` restricts a full checkpoint to graphs at or above the pinned WAL depth. |
| `dataset-vacuum` | `triplebit dataset-vacuum data` | Reclaim obsolete catalog data; active readers can keep it busy. Optional `--progress` shows verification and reclamation; `--expect-version TOKEN` limits cleanup to the reviewed catalog; `--dry-run` previews candidates without deleting files; explicit `--reclaim-cold` with exact version also verifies/reclaims obsolete cold receipt objects. |
| `dataset-backup` | `triplebit dataset-backup data data.backup` | Copy a committed catalog to a new directory. Optional `--with-version` returns a receipt; `--expect-version TOKEN` rejects a changed source. [Back up an inspected catalog version](operations.md#back-up-an-inspected-catalog-version) Optional `--with-archive-id` also returns the archive ID. |
| `dataset-backup-list` | `triplebit dataset-backup-list data.backup` | Lists graphs and archive ID from the backup catalog only. Supports pinned pagination; does not verify graph files. |
| `dataset-backup-export` | `triplebit dataset-backup-export data.backup --graph DEFAULT` | Read and verify one graph from the archive, then export it as standalone Turtle without restoration. Supports archive ID checks and atomic file output. |
| `dataset-backup-compare-counts` | `triplebit dataset-backup-compare-counts data.backup restored --expect-archive-id ID --expect-version TOKEN` | Compare graph names and triple counts between a verified archive and a reviewed dataset view. This is not RDF equality. |
| `dataset-backup-compare-graph` | `triplebit dataset-backup-compare-graph data.backup restored --expect-archive-id ID --expect-version TOKEN --graph DEFAULT` | Compare exact RDF term sets for one verified graph without blank nodes, within the documented limits. |
| `dataset-backup-query` | `triplebit dataset-backup-query data.backup check.rq --graph DEFAULT` | Query a verified graph in the archive without restoring; the selected graph is the default for this query. |
| `dataset-backup-verify` | `triplebit dataset-backup-verify data.backup` | Read-only backup catalog, snapshot and index check before restore. Reports the graph count. Can show or match the archive ID. `--with-receipt-usage` reports capacity after restore without creating a dataset. `--restore-receipt-limit` explicitly selects 1024 or 4096. Use `--graph DEFAULT|'<iri>'` with optional `--expect-archive-id` to check only the selected graph; this never certifies the whole archive. |
| `dataset-restore` | `triplebit dataset-restore data.backup restored-data` | Verify and restore to a new managed directory. Optional `--expect-archive-id ID` refuses the wrong archive; `--with-receipt` reports the new catalog version. `--require-receipt-headroom N` refuses the restore if it would leave fewer than N free receipt slots. `--restore-receipt-limit` explicitly selects 1024 or 4096. |
| `analyze` | `triplebit analyze graph.tb` | Write predicate statistics for a standalone snapshot. |
| `hybrid-search` | `triplebit hybrid-search graph.tb '<urn:vec>' '[1,0]' alpha` | Rank lexical and vector hits on a captured single graph, with optional filtering and bounded expansion. |
| `dataset-hybrid-search` | `triplebit dataset-hybrid-search data labels.tbtext vectors.tbvec '[1,0]' alpha` | Reuse both sidecars, filter and return evidence from one managed catalog and graph. |
| `text-search` | `triplebit text-search graph.tb alpha --predicate '<urn:label>'` | BM25 over literal statements in a captured single graph. |
| `dataset-retrieve` | `triplebit dataset-retrieve data text.tbtext vec.tbvec - - "bearing"` | Return bounded read-only evidence and explicit document revision and source span. |
| `dataset-index-status` | `triplebit dataset-index-status data text labels.tbtext` | Verify an index file and inspect its graph, shape and freshness without serving it. |
| `dataset-text-index` | `triplebit dataset-text-index data index.tbtext --graph '<urn:g>'` | Build a new immutable text index for one committed managed graph. |
| `dataset-text-search` | `triplebit dataset-text-search data index.tbtext alpha` | Search the saved BM25 postings for the current dataset version. |
| `dataset-text-refresh` | `triplebit dataset-text-refresh data old.tbtext new.tbtext` | Refresh changed text subjects from an append-only WAL suffix. |
| `vector-search` | `triplebit vector-search graph.tb '<urn:vec>' '[1,0]'` | Exact cosine or candidate-budget retrieval on a captured single graph. |
| `dataset-vector-index` | `triplebit dataset-vector-index data vectors.tbvec '<urn:vec>'` | Build a reusable exact matrix and approximate tree for a committed managed graph. |
| `dataset-vector-refresh` | `triplebit dataset-vector-refresh data vectors.tbvec next.tbvec` | Refresh changed vectors from a verified WAL suffix; preserve the previous sidecar. |
| `dataset-vector-search` | `triplebit dataset-vector-search data vectors.tbvec '[1,0]'` | Use a generation-checked persisted cosine index. |
| `verify` | `triplebit verify graph.tb` | Check a standalone snapshot and committed state. |
| `backup` | `triplebit backup graph.tb graph.backup.tb` | Back up the committed standalone snapshot. |
| `restore` | `triplebit restore graph.backup.tb restored.tb` | Verify and restore to a new standalone path. |
| `query` | `triplebit query graph.tb query.rq` | Run SELECT, ASK, CONSTRUCT or outgoing DESCRIBE; supports explicit snapshot aliases. SELECT accepts `--format csv` or `tsv`; SELECT/ASK accept `json` or `xml`. |
| `explain` | `triplebit explain graph.tb query.rq` | Show the plan without running a standalone query. |
| `profile` | `triplebit profile graph.tb query.rq` | Run a standalone query and report execution metrics. |
| `info` | `triplebit info graph.tb` | Show committed triple count, not a catalog status command. |

Exit codes: 0 on success; 2 for missing/unknown command or unmatched
invocation printed as usage; 1 for an operation or option error prefixed
with `triplebit:`. Human error messages are not general machine codes.
Query results and exports go to stdout; ordinary write summaries and
PROFILE diagnostics may use stderr.

### Volatile memory session preview

This unreleased, Linux-only sequential local CLI starts with an empty graph and
prints `READY volatile-v1 <epoch> <effective-address-space-bytes>`. Send
`Q <byte-count>\n` followed by exactly that many UTF-8 SPARQL query bytes, or
`U <byte-count>\n` followed by a complete SPARQL Update request; no delimiter
is required after the body. Read the `OK <version> <media-type> <byte-count>`
or `ERR <version> <error-type> <byte-count>` line and then exactly the stated
number of response bytes. SELECT returns TSV and ASK returns JSON; successful
updates return inserted/deleted counts as JSON. A successful update with any
actual insertion or deletion advances the session version once; a no-op does not.
A rejected request does not publish a partial update.

Only default-graph SELECT/ASK and default-graph INSERT DATA/DELETE DATA are
supported; named graphs, dataset clauses, subqueries, other update forms and
graph queries are excluded. The address-space option is at least 64 MiB and
does not raise an inherited limit. Each input is limited to 1 MiB, generated
update staging to 4 MiB, and a result to 16 MiB. The 1–30000 ms timeout is
cooperative for request processing, not a hard wall-clock or pipe-I/O deadline.
Malformed framing terminates the session. The graph and session version are lost
when the process exits. A new process has a new epoch; a lost response may follow
publication, so do not automatically replay it. This is not a durable database,
HTTP endpoint, backup or receipt workflow, or a production performance claim.

## Surface differences and gaps

| Workflow | Available today | Partial, planned or out of scope |
| --- | --- | --- |
| Graph lifecycle and CRUD | SELECT/ASK/CONSTRUCT/outgoing DESCRIBE via CLI, C++ and HTTP/SDK. For managed CREATE/CLEAR/DROP/ADD/COPY/MOVE/LOAD and INSERT/DELETE/MODIFY use `dataset-update` or `DatasetStore::Transaction::apply_sparql()`. Use `dataset-list`, `dataset-info` and `dataset-verify` for graph discovery and committed-data checks. Published v0.14.0 includes [correlated EXISTS/NOT EXISTS](query-language.md#minus-and-assignments) in BIND group assignments and non-grouped, non-aggregate SELECT projections and ORDER BY. Post-release main adds grouped/aggregate SELECT HAVING and restricted grouped projection and ORDER BY (plain triple/GRAPH witnesses with constants, group keys and visible SELECT aliases), and COUNT/SUM conditional aggregate IF witnesses (optionally DISTINCT) with term-only branches, plus one direct aliased GROUP BY EXISTS/NOT EXISTS key with nonempty plain triples/fixed IRI GRAPH. | General grouped projection/ordering witnesses, other aggregate-argument witnesses and general graph-bearing GROUP BY expressions remain unsupported. LOAD is resolver-based; the CLI maps local input explicitly, not arbitrary remote fetching. See [SPARQL coverage](sparql-conformance.md) for what is tested. |
| HTTP dataset scope | Managed HTTP reads support [protocol graph selectors](http.md#protocol-v1) for locally registered default sources and named graphs. | No remote reads, standalone snapshot selection or update-side dataset selectors. |
| Transactions and operations | C++ `Store::begin()` and `DatasetStore::begin()` expose staged views, commit and rollback. Ordinary HTTP update submits one transaction. Current source adds opt-in [staged SPARQL Update across requests](http.md#staged-sparql-update-sessions-opt-in-loopback), Python/Node/Java explicit plans, and scoped operator readiness/integrity. | Managed CLI supports staged queries; HTTP staging has no read-your-writes, durable session, automatic retry or implicit commit. Backup/restore remain operator CLI workflows. Managed plan and profile commands do not accept snapshot overrides. |
| Formats | Native N-Triples build; managed CLI Turtle/N-Quads/TriG export and optional Python import of local TriG/N-Quads datasets or N-Triples/Turtle/RDF/XML/JSON-LD graphs with the RDF extra. See [import](query-language.md#import-rdf-documents). Managed Graph Store gives HTTP graph reads/writes. | HTTP SELECT offers TSV, standard JSON, XML or lossy CSV via Accept, ASK JSON/XML, and graph queries N-Triples. Graph Store writes accept N-Triples and selected extra parser formats. Do not equate this with full result-format/protocol conformance or a native bulk RDF importer. |
| Query control | Snapshot CLI `explain`/`profile`; managed CLI `dataset-explain`/`dataset-profile`; C++ `Dataset::explain()`/`profile()`. Local HTTP lists and cancels active SPARQL reads; Python exposes `client.list_queries()` and `client.cancel("my_query")`. | No cancellation of a committed write. Managed eager PROFILE reports access paths, actual rows and timings for graph-pattern nodes and candidate bounds for reached single-triple indexed scans. No general join estimates or projection/aggregate nodes. HTTP uses status and stable error codes, e.g. 403 `read_only`, 415 `content_type` and 409 `query_cancelled`. |
| Graph quality and AI | CLI and C++ `TextIndex`, `VectorIndex`, `HybridIndex`; scoped [SHACL and guarded writes](shacl.md), [bounded shortest paths](graph-exploration.md), local workbench and [versioned evidence retrieval](http.md#read-only-evidence-retrieval). Current source adds opt-in [bounded personalized rank](http.md#optional-authenticated-personalized-rank) in CLI and authenticated numeric-loopback HTTP or explicitly verified HTTPS, Python/Node/Java. | These are bounded, scoped profiles; full SHACL, general graph algorithms and remote serving are not claimed. Cypher, cluster operation and general OWL reasoning are out of this gate. |

Run `python3 tests/command_surface.py build/triplebit`. CTest also registers it
when a Python 3 interpreter is present. Existing CI runs engine, HTTP/SDK and
RDF round-trip tests. See [query language](query-language.md),
[HTTP/SDK](http.md), [operations](operations.md) and [retrieval](retrieval.md).
