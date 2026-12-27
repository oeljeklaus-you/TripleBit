# RDF retrieval

## Vector search

Store one embedding per resource under an application-chosen predicate. The
object is an RDF JSON literal containing a nonempty array of finite numbers.
All embeddings for that predicate must have the same dimension and a nonzero
norm.

```nt
<urn:document:a> <urn:embedding> "[1,0]"^^<http://www.w3.org/1999/02/22-rdf-syntax-ns#JSON> .
<urn:document:b> <urn:embedding> "[0,1]"^^<http://www.w3.org/1999/02/22-rdf-syntax-ns#JSON> .
```

```sh
triplebit vector-search graph.tb '<urn:embedding>' '[1,0]' --limit 2
```

The CLI prints a resource and its cosine similarity per row. The embedded
`triplebit::VectorIndex` in `triplebit_search.hpp` builds an in-memory index
from a captured Store view. Reuse it for multiple queries. Exact search scores
every vector with double-precision accumulation over float components.
Equal scores are ordered by RDF resource spelling. New views include
committed insertions and deletions. A previously built index continues to
answer against its captured view after checkpoint or restoration.

### Approximate nearest neighbors

Add `--candidates N` or call `nearest_approximate(query, k, N)` to limit the
number of scored vectors. The first approximate query builds a balanced
k-d tree over unit-vector coordinates. Each split uses the widest dimension.
Best-first traversal visits the near branch and queues the far branch using
its squared distance to the splitting plane. Both modes use the same cosine
scoring and tie ordering. The candidate budget must cover the requested
number of available hits. Index construction is shared across concurrent
queries on the same view.

Run `triplebit_vector_bench` to compare with exhaustive search on 4,096
vectors in 16 dimensions. It uses 160 held-out queries, one fifth drawn
independently of the 32 indexed clusters. Recall@10 is the fraction of the
exact top ten returned. This Linux run measured an 8.00 ms matrix build,
1.28 ms for the first approximate query including tree construction, and
75.59 µs exact query p95.

| Scored vectors | Recall@10 | Approximate p95 |
| ---: | ---: | ---: |
| 16 | 20.44% | 1.41 µs |
| 64 | 54.75% | 3.43 µs |
| 256 | 89.44% | 8.88 µs |
| 1,024 | 95.94% | 27.04 µs |
| 4,096 | 100% | 129.30 µs |

## Full-text search

`TextIndex` indexes literal-valued statements in a captured default graph.
Each hit retains the subject, predicate and original RDF literal. Choose one
predicate when constructing the index, or omit it to index all string and
language-tagged literals. Language ranges match tags case-insensitively by
subtag prefix. A wildcard selects all tagged statements.

```sh
triplebit text-search graph.tb '北京地铁' --predicate '<urn:label>' --lang zh --limit 5
```

The tokenizer lowercases Unicode text, indexes runs of letters, marks and
numbers, and emits both single characters and adjacent pairs for Han and kana.
BM25 ranks statements containing any query token, using k1=1.2 and b=0.75.
Equal scores use RDF term spellings for stable ordering. Captured indexes
stay isolated as later commits are applied. Rebuild on a new Store view
to see those changes.

The `triplebit_retrieval_bench` target runs eight fixed relevance judgments
in English, French, Chinese and Japanese over 1,008 statements, including
1,000 distractors. This Linux run measured nDCG@5 of 1.0, a 3.64 ms index
build and 45.59 µs warm query p95 across 160 requests.

## Hybrid search and graph evidence

```sh
triplebit hybrid-search graph.tb '<urn:embedding>' '[1,0]' 'train station' \
  --text-predicate '<urn:label>' --filter eligible.rq --expand '<urn:source>' \
  --candidates 32 --limit 5 --depth 2 --edges 8
```

`eligible.rq` can contain `SELECT ?resource { ?resource <urn:public> true }`.
`HybridIndex` searches one captured default graph. It takes the best matching
statement for each lexical resource and the top cosine results. When a
SPARQL filter is supplied, both channels restrict scoring to the projected
resources before truncating their candidate windows. BM25 keeps whole-index
term statistics. The approximate vector budget counts eligible vectors scored.
Each channel contributes 1/(60+rank) using its eligible-resource ranking.
Search returns up to the requested number of distinct matching resources.
Ties use RDF resource spelling.
Set a vector visit budget for approximate search, use `-` in place of a query
vector for lexical-only retrieval, or an empty search string for vector-only.

Each CLI hit lists the resource and fused score. Its text and vector records
include channel rank, score, source predicate and original RDF object.
Edge records carry the seed resource, hop count and full source triple.
Breadth-first expansion follows outgoing edges of the chosen predicate (all
predicates by default); each subject is visited once per seed. Both bounds
apply per seed. A zero depth or edge limit suppresses expansion.

The retrieval benchmark includes four labeled multilingual cases where the
best lexical and vector candidates disagree, and 1,000 distractors. It checks
source statements, the SPARQL intersection and two-hop provenance on every
run. This Linux run measured nDCG@2 of 1.0, an 8.77 ms index build and
16.96 µs end-to-end warm p95 over 160 requests. These are synthetic ranking
fixtures with one judged relevant resource per topic.

## Persisted managed text index

Build a reusable, immutable BM25 sidecar from one committed dataset
catalog and one graph, then search its stored terms and postings:

```sh
triplebit dataset-text-index data labels.tbtext --graph '<urn:docs>' --predicate '<urn:label>'
triplebit dataset-text-search data labels.tbtext 'turbine manual' --lang en --limit 10
```

Omit `--graph` for the default graph and `--predicate` for all indexed
literal statements in that graph. The build emits a catalog token, graph
and number of indexed documents, stages beside the target, and publishes
a new file without replacing one already present. Search checks the
file's checksum and committed catalog token without rebuilding from RDF.
It emits the ordinary lexical RDF terms and BM25 scores. The matched
file and catalog may still be used by an already-open C++ reader after
a later write. A new open with an outdated token exits 4 and returns no
hits. Publish a new sidecar and switch the caller's index path explicitly.

The index is an external, derived file. Fresh catalogs, including a
restore or checkpoint that replaced the catalog, conservatively require
a rebuild. The initial format caps serialized files at 512 MiB and
opens them in memory; it does not promise a fixed process memory budget.
### Incremental lexical refresh

```sh
triplebit dataset-text-refresh data labels.tbtext labels-next.tbtext
```

Refresh verifies the previous graph base and exact committed WAL prefix,
then inspects only the appended WAL to find affected IRI subjects.
It retokenizes those subjects in the new pinned view and reuses unchanged
documents and postings. It writes a complete new sidecar atomically:
no in-place changes, and no silent full rebuild. The output reports the
number of refreshed subjects, which can be zero if the commit affected
only a different graph or predicate. Legacy read-only indexes without
coverage, a changed WAL prefix (checkpoint or restore), and edits to
blank-node subjects in the indexed predicate scope require an explicit rebuild. The suffix
budget is 8 MiB and 10,000 subjects. A refresh needing the data view still
uses the existing 1 MiB workspace per graph; checkpoint and rebuild if
it cannot replay the current WAL within that budget. A writer racing the refresh can cause a stale
result or explicit conflict; search never uses the wrong version.

Text refresh is operator-invoked, not automatic. Vector refresh uses the
same coverage rules and is described below; the 100K S4 acceptance is separate.

## Persisted managed vector index

```sh
triplebit dataset-vector-index data vectors.tbvec '<urn:embedding>' --graph '<urn:docs>'
triplebit dataset-vector-search data vectors.tbvec '[1,0,0]' --limit 5
triplebit dataset-vector-search data vectors.tbvec '[1,0,0]' --limit 5 --candidates 64
triplebit dataset-vector-refresh data vectors.tbvec next.tbvec
```

The sidecar stores the float32 rows and the approximate k-d tree for one
graph, embedding predicate and exact committed catalog. The default is
exact cosine; an explicit candidate budget reuses the stored tree
without parsing RDF vectors or rebuilding that tree on open. The index
uses the same create-only publication, SHA-256 and stale behavior as the
text sidecar. It keeps the same 512 MiB serialized size bound and allows
up to 65,536 dimensions, not a process memory bound. Already-open C++
indexes own their rows. `TBVECT01` sidecars remain readable at their
exact version but need a full rebuild before incremental refresh.

Vector refresh replays the verified WAL suffix to find changed IRI
subjects for the original embedding predicate. It reuses unchanged
float32 rows and reads only the affected embeddings from the new view.
A subject that lost its embedding is removed; malformed, duplicate or
inconsistent embeddings abort without publishing. With changes, it
rebuilds the approximate tree over the resulting matrix, then writes a
complete immutable `TBVECT02` sidecar. With no relevant changes, it
keeps the previous tree and rebinds its coverage. This avoids RDF
re-extraction for unchanged rows, but does not update the tree in place
or bound memory by the change set. The CLI reports changed subject and
result row counts, dimension, and the published version.
Until both sidecars have caught up, hybrid queries reject a mixed
version. Automatic refresh and the judged 100K evaluation remain separate.

## Inspecting and verifying sidecars

```sh
triplebit dataset-index-status data text labels.tbtext
triplebit dataset-index-status data vector vectors.tbvec
```

The read-only command validates the entire sidecar checksum and format
before emitting JSON. `current` means it matches the catalog captured at
the start of inspection; `stale` is a valid file for a different catalog.
A missing, corrupt or wrong-kind file fails rather than looking stale.
The report shows both versions, graph, predicate, record count, optional
vector dimension and whether the file contains WAL coverage metadata.
That flag describes the format, not whether the present WAL still
permits a refresh. Inspection does not change anything and is not a
preflight authorization to search a stale file.

After a refresh or full rebuild to a fresh filename, check that both
sidecars are current for the same graph and compare a representative
query. Keep old files for readers already holding the old committed view.

## Persisted managed hybrid retrieval

```sh
triplebit dataset-hybrid-search data labels.tbtext vectors.tbvec '[1,0,0]' 'turbine manual' \
  --filter eligible.rq --limit 5 --candidates 16 --expand '<urn:source>'
```

Both sidecars must come from the same current catalog and the same
selected graph. The C++ `ManagedHybridIndex::open` captures one view
for loading both indexes, the optional SPARQL `?resource` filter,
and ranking evidence and expansion. A commit racing this read cannot
change the already-captured view; a new open with a stale file exits
4, and cross-graph pairs are rejected. The CLI prints the selected
catalog and graph on stderr; hit and original RDF evidence records
are on stdout. The filter runs in the selected graph before either
candidate window, not after top-k.

Sparse vector filters resolve eligible RDF names directly to vector rows
(up to 1,024 names and no more than one eighth of the vector index).
A filter may select resources with no embedding. If all eligible
vectors fit the candidate budget, score only those rows exactly. A tighter
budget still uses the persisted approximate tree with the same eligibility
predicate. Broad filters retain the full row scan for exact cosine. The
row lookup is reconstructed on open, not a change to the file format.

Use `-` instead of a query vector
for lexical-only ranking or an empty string for vector-only. Both
files are checked in both modes. Build-time predicates are not
overridden at search time. These are not cross-graph fusion, source
document/version provenance or automatic index refresh.

## S4 evaluation corpus

The S4 workload uses 100,000 real texts from the BEIR version of Touché 2020
and its official test relevance judgments. It retains every judged document
and fills the remaining positions by increasing SHA-256 of the source ID.
This deliberate oversampling of judged documents defines the evaluation
population. Document order in the output follows the source archive.
[BEIR dataset catalog](https://github.com/beir-cellar/beir#beir-datasets)
and [original shared task](https://webis.de/events/touche-20/shared-task-1.html). See the [S4 third-party data attribution and transformation notice](benchmarks/s4/NOTICE.md) for the publisher's license metadata, archive scope, and remaining provenance question.

```sh
curl -fLsS --retry 3 https://public.ukp.informatik.tu-darmstadt.de/thakur/BEIR/datasets/webis-touche2020.zip -o webis-touche2020.zip
python3 tests/s4_corpus.py webis-touche2020.zip s4-corpus
```

Run with Python 3.11 or later and a new output directory. The manifest
identifies the exact original and prepared bytes. The script also emits the
text and judgments for each query and fixes one shared restrictive filter.
Filter membership depends only on a token in the original document title.
Among title tokens in the corresponding query, the script selects the
smallest eligible set covering at least ten judged positives and at most
5% of the corpus. Ties use query ID then token. This case measures filtered
search separately from the complete judged query set.

The [verified corpus manifest, queries, judgments and filter](benchmarks/s4/5d0bcc23-corpus.zip)
from [5d0bcc23](https://github.com/oeljeklaus-you/TripleBit/actions/runs/46802520627)
cover 100,000 of 382,545 source texts, all 2,099 judged document IDs and 49
test queries. Query 43's `bottled` title filter selects 38 documents, including
13 judged relevant. The 100,000 ordered texts have SHA-256
`a8d609e54a62bb1f42e7e62ccff43b3c0617519d1d4bb86b6efe16f0d40c62cb`.

Generate the document and query vectors with Python 3.12 on an x86-64 AVX2 CPU:

```sh
python -m pip install numpy==1.26.4 onnxruntime==1.20.1 tokenizers==0.21.0
TOKENIZERS_PARALLELISM=false python tests/s4_embeddings.py s4-corpus s4-embeddings
```

The encoder uses the upstream AVX2-quantized DistilBERT weights from
[`multi-qa-distilbert-cos-v1` revision a5299a36](https://huggingface.co/sentence-transformers/multi-qa-distilbert-cos-v1/tree/a5299a36f46714eb4121563ea0178b51cf0d4b78).
Each document uses title followed by body, capped at 128 tokens, and every
query uses the same tokenizer and encoder. Attention-masked mean pooling
and L2 normalization produce 768 float32 components per text. The lexical
input retains the full title and body. The manifest binds both matrices
to the corpus and query bytes, row ordering, model revision and SHA-256.

### Managed 100K results

The [reproducer, raw timings, and rankings](benchmarks/s4/managed-100k-evidence.zip)
use the 49 judged topics above (see the [third-party data notice](benchmarks/s4/NOTICE.md)), a single committed 100,000-row dataset,
768 float32 dimensions, an exact cosine oracle independent of TripleBit,
and the same verified sidecars on both binaries. Warm full-set p95
uses 147 observations per mode (49 topics × 3) from the selective
candidate, excluding one warm-up. Retrieval includes graph eligibility
when applicable and original embedding evidence for dense hits. This
is a host-specific result, not a latency guarantee.

| Mode | Human Recall@10 | nDCG@10 | Warm p95 | Exact vector top-10 overlap |
| --- | ---: | ---: | ---: | ---: |
| BM25 | 31.50% | 0.520 | 37.55 ms | — |
| Exact vector | 20.53% | 0.289 | 94.17 ms | 100% |
| Vector, 2,048 candidates | 12.24% | 0.208 | 10.25 ms | 41.63% |
| Vector, 8,192 candidates | 16.70% | 0.256 | 15.36 ms | 63.67% |
| Hybrid, exact dense | 28.40% | 0.437 | 134.61 ms | — |
| Hybrid, 8,192 dense candidates | 25.48% | 0.407 | 60.23 ms | — |

Hybrid did not beat BM25 on this corpus. The exact vector rankings
matched independent float64 cosine for all 49 full topics and the strict
filtered topic. All 1,068 ranked lists from the same baseline and candidate
inputs matched, including warm-ups and filtered repeats. Full-set
latencies were measured in separate runs and are not compared as speedups.

For query 43, the title filter admits 38 of 100,000 documents, 13 judged
relevant. Every tested mode returned 10 eligible hits, so the highest
possible human Recall@10 is 10/13. The same-host strict test alternates
baseline, candidate, candidate, baseline (120 warm samples per variant
and mode). No text results were modified by this vector change; lexical
tail variation is shown as a negative control.

| Strict mode | Human Recall@10 | Baseline p95 | Selective p95 |
| --- | ---: | ---: | ---: |
| BM25 | 7/13 | 13.40 ms | 8.66 ms |
| Exact vector | 5/13 | 4.50 ms | 2.26 ms |
| Hybrid, exact dense | 7/13 | 15.77 ms | 10.05 ms |
| Vector, 16 candidates | 5/13 | 2.63 ms | 2.37 ms |

The 16-candidate row uses a candidate window of 10 and still traverses
the tree; the larger budgets in the full-set report can score all 38
eligible rows exactly. Low budgets are distinct from allowing fewer than
10 eligible results.

The text and vector sidecars are 293,563,710 and 310,247,955 bytes.
Independent full rebuilds at the same generation produced identical
bytes and passed read-only validation. A real add/remove transaction on
a separate copy of that dataset kept 100,000 indexed rows, rejected the
stale pair, and returned the new row with both refreshed indexes in a new
process. One local measurement took 15.15 s for the data commit (with
DELETE WHERE), 2.24 s for text refresh, 5.75 s for vector refresh, and
10.85 s post-commit to confirmed visibility including a stale-read check
and a fresh CLI process. These are one-operation timings, not percentiles.
A separate small controlled Linux process-interruption test killed each
refresh before the final link: it left the prior file unchanged and the
successor absent, then a retry produced a readable pair. A held older
C++ reader retained its original evidence across refresh and checkpoint.

## Versioned evidence retrieval (local C++ and CLI)

```sh
triplebit dataset-retrieve data text.tbtext vec.tbvec '<urn:docs>' '[1,0]' 'pump bearing' \
  --limit 5 --filter eligible.rq --expand '<urn:related>' --depth 2
```

Use `-` as the graph argument for the default graph, or provide the
exact named graph RDF IRI. Both sidecars must be for that graph and the
same captured committed catalog, including lexical-only (`-` vector)
or dense-only (empty text) calls. Empty or unmatched queries return no
hits. Local eligibility is a read-only SELECT of `?resource` applied
before ranking. Expansion is off without an explicit predicate; included
triples are original RDF terms scoped to the result graph. Each
`paths` entry gives a discovered RDF resource `target` and
`edge_indices`, zero-based offsets into this hit's `edges` array.
The ordered edges form a continuous outgoing witness rooted at the hit.
Witnesses use the first discovery within the bounded scan, with at
most one per target. Cycles and literal edges may appear in the raw
edge array but do not create witnesses to an already visited node or
literal. The output is not an enumeration of all graph paths or an
unbounded reachability guarantee. Limits:
32 results, 128 ranking candidates, 16 graph edges per result, depth 2,
8,192 query text bytes, 4,096 vector dimensions and 100,000 nonzero
approximate candidates. No query writes or third-party model calls.

Each hit may declare one `urn:triplebit:evidence:representation` IRI
and optional `...:start` and `...:end` nonnegative integer offsets.
Treat the representation IRI as immutable: use a new IRI for a new
document revision. Within the same graph, the representation declares
one `...:document` IRI, `...:revision` nonempty string, and `...:content`
string or language-tagged literal. Offsets count Unicode scalar values,
zero-based and end-exclusive; they are not UTF-8 bytes, UTF-16 code units
or grapheme clusters. The engine returns only the validated span as
`source.quote`. Inputs are limited to a 1 MiB encoded content literal
and 4,096 quoted scalars. No metadata is inferred from graph name,
embedding, or neighboring graphs. `source.state` distinguishes
`complete`, `partial`, `missing`, and `invalid`, with an explicit
reason for missing, ambiguous or inconsistent provenance. An unchanged
quote in a new representation still belongs to the new revision.

The [optional HTTP route](http.md#read-only-evidence-retrieval) uses this
same contract with server-owned graph and filter registration.
The [Python SDK](http.md#retrieve-with-python) exposes typed evidence.
