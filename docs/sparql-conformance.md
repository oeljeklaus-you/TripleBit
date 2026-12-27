# SPARQL conformance coverage

CI uses revision `c68f23406f98e880073304552177a43836735e63` of
[w3c/rdf-tests](https://github.com/w3c/rdf-tests/tree/c68f23406f98e880073304552177a43836735e63/sparql/sparql11).
The identifiers below refer to entries in the corresponding upstream manifests.
Run the Python fixtures with the built CLI. The managed update fixtures use the
C++ engine test binary and reopen the published dataset before comparing it.

| Workstream | Manifest or fixture | Coverage and remaining cases |
| --- | --- | --- |
| Parser manifests | `syntax-query`, `syntax-update-1`, `syntax-update-2` | 97/97 query and 55/55 update entries match the required accept/reject verdict. CI checks every entry using `tests/w3c_syntax.py`. |
| Query syntax | `syntax-query` | 12 positive and 5 negative cases cover BIND scope, EXISTS, NOT EXISTS, MINUS and VALUES row width. Both readers must agree on returned rows or the parser error. See `tests/rdf_semantics.py`. |
| Duplicate reduction | SPARQL 1.0 `reduced` | Both entries exercise REDUCED with lax cardinality. The comparator maps plain and xsd:string literals to their RDF 1.1 term identity. TripleBit fully deduplicates projected rows before slicing. |
| Solution modifiers | `bindings` | All six trailing-VALUES modifier fixtures, including grouped ordering with LCASE and a subquery with OFFSET/LIMIT, match the official SRX results in both readers. See `tests/w3c_modifiers.py`. |
| Subqueries | `subquery` | All 16 manifest entries compare projected results or constructed graphs in both readers, including per-graph OFFSET/LIMIT and nested queries using blank node property lists. See `tests/w3c_subqueries.py`. |
| Existence and negation | `exists`, `negation` | All 6 EXISTS and 12 negation entries compare bindings by variable name and preserve row multiplicity. Both readers run each query with the manifest's active dataset and query base IRI. See `tests/w3c_query_results.py`. |
| CLEAR | `clear` | All four entries compare the reopened default graph, named graph contents and graph names with the official result. CI converts the original Turtle fixtures to N-Triples using Jena RIOT. |
| Update templates | `basic-update`, `delete-insert` | All 13 upstream basic-update entries compare the whole resulting dataset, including implicit graph creation, WITH, USING and nested aggregation after blank-node insertions. The runner reads request paths, default data and named graph mappings directly from the pinned manifests. Engine regressions also exercise multi-target DATA, multi-target DELETE/INSERT templates reading the default or WITH graph, USING, staged reads and rollback. Multi-graph DELETE WHERE is covered by joined default and named graph regressions. Variable write targets cover fixed/variable aliases, unbound and non-IRI values, per-solution template blanks and DELETE WHERE. Cross-graph joins and repeated inserts preserve a shared blank node. All 17 delete-insert manifest entries are checked (9 reopened dataset comparisons and 8 parser rejections). Both delete-data and delete-where compare all six reopened datasets with the upstream results. |
| Graph management | `drop`, `copy`, `move`, `add` | CLEAR preserves graph membership. CREATE and CREATE SILENT have catalog, crash and vacuum regressions. All four W3C DROP cases compare the complete reopened dataset. Regressions also cover crash boundaries, drop/recreate isolation, vacuum and portable backups. All 20 W3C ADD, COPY and MOVE entries compare reopened graphs and graph names. Regression tests cover repeated transfers, cross-graph deletion and preservation of shared blanks through checkpoint and restore. |

All ten bind and seven project-expression entries compare their bindings in
both readers.
 The focused `iri_percent_lexical` regression checks string
construction by `IRI()` and `URI()` against the percent-encoding grammar
in [RFC 3987 §2.2](https://www.rfc-editor.org/rfc/rfc3987#section-2.2) and
[SPARQL 1.1 §17.4.2.8](https://www.w3.org/TR/sparql11-query/#func-iri).
On the preceding runtime, six malformed absolute/relative inputs produced
bound IRIs on eager, disk and managed HTTP paths, whereas Jena TDB2 5.4.0
left them unbound; the six valid controls matched all four paths. The
regression includes that fixed 12-row query, `BOUND` and `COALESCE`, and
additional adjacent-escape/lexical-unescape controls. The
[bounded reference and candidate qualification](benchmarks/p1-iri-percent-lexical-qualification.md)
records the actual results and remaining limits. The change is scoped
to invalid percent triplets in string-to-IRI expressions, not a general
IRI validator, RDF parser change, percent decoding/normalization, or
claim of full RFC/SPARQL conformance.
 Additional BIND(EXISTS/NOT EXISTS) group-expression fixtures
compare explicit typed boolean bags with Jena and both native readers;
managed HTTP covers graph selection and graph-bound credential isolation.
Additional non-aggregate SELECT projection EXISTS/NOT EXISTS fixtures
compare exact typed bags with both native readers, including trailing
VALUES, DISTINCT/slice, named active and explicit GRAPH, and subquery
projection. Jena 5.4.0 differs on one trailing-VALUES projection fixture:
the native result uses the independent oracle following the
[W3C algebra translation order](https://www.w3.org/TR/sparql11-query/#sparqlAlgebra)
(§18.2.4.3–.4); the exact reference difference is recorded separately,
not counted as Jena parity. Additional [ordered EXISTS fixtures](benchmarks/p1-order-exists-qualification.md)
qualify direct ORDER BY in non-grouped, non-aggregate SELECT: 18 independent
ordered bags in each native reader, 16 exact Jena 5.4.0 cases and two documented
named-active subquery ORDER/LIMIT divergences, not counted as reference parity.
[HAVING qualification](benchmarks/p1-having-exists-qualification.md) extends
correlated exists conditions to grouped/aggregate SELECT. [Post-release grouped projection
qualification](benchmarks/p1-grouped-select-exists-qualification.md) extends
this to a restricted plain triple/GRAPH witness profile. [Post-release
grouped ordering qualification](benchmarks/p1-grouped-order-exists-qualification.md)
extends this limited profile to grouped SELECT sort keys. General grouped
projection and ordering witnesses, other aggregate-argument witnesses and
general graph-bearing GROUP BY expressions remain unsupported.
[Post-release aliased GROUP BY witness qualification](benchmarks/p1-group-key-exists-qualification.md)
adds one direct EXISTS/NOT EXISTS key with nonempty plain triples and fixed
IRI GRAPH, optional simple variables, 18 exact eager/disk/Jena direct/BIND
cases and real group/DISTINCT spill validation. [Post-release conditional aggregate
qualification](benchmarks/p1-conditional-aggregate-exists-qualification.md)
extends non-DISTINCT COUNT/SUM to IF witnesses with term-only branches.
[Restricted conditional DISTINCT aggregate qualification](benchmarks/p1-conditional-distinct-aggregate-qualification.md)
adds optional DISTINCT to that same COUNT/SUM witness shape using exact
RDF-term keys and the existing bounded deduplication/replay path; all 18
new ordered cases agree with native eager/disk and Jena TDB2 5.4.0.
[Post-release SUM expression-error qualification](benchmarks/p1-sum-expression-errors.md)
corrects ordinary and DISTINCT SUM (including supported conditional witnesses)
without changing other aggregate policies. The same 31 independent cases
match eager/disk execution and Jena TDB2 5.4.0; this does not establish
full SPARQL aggregate conformance.
The earlier grouping inventory covers four result sets and two negative syntax cases.
The 33 property-path entries cover inverse and negated paths, nested closures,
VALUES and zero-length paths. When both endpoints are variables, a tentative
binding must occur as a subject or object to yield a zero-length match.
The focused `sequence_zero_length_domain` test additionally checks 28
explicit typed cases and 21 fresh-variable expansions (49 variants) across
native managed memory/disk and real HTTP memory/disk, including predicate-only
and graph-local absence, fixed endpoints, nested inverse/alternative/closure,
OPTIONAL, duplicate VALUES/UNDEF, and correlated EXISTS. The primary oracle
is the [SPARQL 1.1 path translation and evaluation rules](https://www.w3.org/TR/sparql11-query/#sparqlAlgebra).
The [independent Linux result and exact Jena 5.4.0 observations](benchmarks/p1-sequence-zero-length-domain.md)
retain 21 matching and 28 differing variants, including expanded forms.
No independent-engine parity or general conformance claim is made.

## SPARQL 1.1 manifest inventory

The upstream manifest-all.ttl lists 13 required Update manifests. The two
syntax manifests contribute 55 parser verdicts. The other 11 contribute
94 evaluation cases that reopen the committed dataset and 8 required syntax
rejections. This includes all 19 DELETE cases (default, WITH and USING)
and all 13 SILENT cases (including unavailable LOAD sources).

All 13 required Query Language manifests run in CI: aggregates, bind, bindings,
cast, construct, exists, functions, grouping, negation, project-expression,
property-path, subquery and syntax-query. All 76 function entries compare
the expected results, including nondeterministic calls and blank-node scope.

The separate specifications for results formats (csv-tsv-res,
json-res), federation (syntax-fed, service), entailment, service-description,
protocol and graph-store-protocol have no full-manifest verdict here.

The six cast manifest queries compare all 31 input terms per query on both
readers. Numeric bindings compare by datatype and value, including the four
input floating-point spellings canonicalized by cast-decimal.srx. String
results, unbound cells and the result multiset are compared directly.

The complete bindings (30), aggregates (47) and construct (7) manifests run
on both readers for evaluations and once for negative syntax. The comparator
reads XML, JSON and RDF result sets, builds separate named graphs from TriG,
and compares CONSTRUCT graphs up to a bijection of blank nodes. Computed
numeric bindings retain datatype identity and compare by XSD value.

## Result formats (L2)

The CI job runs all 7 CSV/TSV and all 4 JSON manifest entries from the
[same pinned W3C revision](https://github.com/w3c/rdf-tests/tree/c68f23406f98e880073304552177a43836735e63/sparql/sparql11).
It compares expected bindings or ASK answers to actual CLI and HTTP bytes,
checks CSV record endings, and treats result-local blank labels as scoped.
For TSV it recognizes numeric shorthand in the expected fixtures; the engine
can emit explicit RDF datatypes for the same terms. XML has a separate
[HTTP/CLI regression](../tests/http_service.py) for typed/language/unbound
bindings, character escaping and both ASK outcomes. Neither group implies
full SPARQL HTTP Protocol, dataset selection, all RDF interchange formats
or full Graph Store Protocol conformance.

The [large-result fixture](../tests/bounded_result_export.py) separately
verifies complete bounded CLI export beyond the HTTP cap, one HTTP 413
response, and subsequent service availability. This does not add an HTTP
bulk endpoint or bounded managed-dataset execution.

## Graph Store Protocol (L2)

`tests/w3c_graph_store.py` runs all 9 sequences (25 HTTP requests) in
`graph-store-protocol/manifest-indirect.ttl` from the same pinned W3C
revision. Checks compare HTTP statuses, RDF graphs up to blank-node
renaming, empty HEAD responses, and one-pass percent decoding of graph
IRIs. The multipart sequence merges two Turtle documents into the selected
graph. The server-generated graph sequence obtains the actual Location from
the acknowledged POST and uses it as the selector for GET; the result is
isomorphic to the manifest's expected RDF. Additional regression tests
verify unique server-assigned UUID URNs, atomic strict CREATE on collisions,
independent blank nodes, empty graphs, incomplete or malformed RDF, limits,
permissions, fixed-catalog rejection, concurrent creation and reopen.
The separate direct-identification manifest is not applicable to the
query-parameter-only endpoint and is not counted in the 9/9 result.

## SPARQL HTTP Protocol (L2)

[The protocol runner](../tests/w3c_sparql_protocol.py) runs all 34
sequences in the pinned W3C `protocol/manifest.ttl`. It sends the original
HTTP methods, request parameters, media types and body encodings after
mapping the endpoint path. It checks status classes and parses the expected
boolean, tabular or RDF response. Covered cases include form and direct POST
queries and updates, plus rejection of invalid methods, duplicate operations,
missing or incorrect media types, non-UTF-8 bodies and bad syntax.
Eighteen sequences run with eager and disk-indexed managed reads, giving
62 requests across 34 distinct sequences, excluding fixture setup. Six
cases use the pinned N-Triples, and six use a registered empty `data0`
graph for data-independent ASK, constant SELECT/CONSTRUCT or DESCRIBE
media checks. Two probes set a fixed `--service-base`: CONSTRUCT emits
the resolved IRIs and the two-request update fixture is independently
checked against an exact persisted quad. No upstream data0 file is fetched.

The separate [HTTP regressions](../tests/http_service.py) also cover form
POST, repeated selectors, named-graph scope, and default-graph merging.
That merge removes duplicate ground triples while keeping blank nodes
from independently loaded documents distinct even when source labels match.

The four update dataset fixtures verify that `WHERE` sees the locally
selected default or named inputs, including staged graphs created earlier
in the same request. The fifth verifies the typed dataset conflict error
for a textual `WITH` clause with protocol selectors. The endpoint never
fetches RDF from selector or configured base IRIs. This coverage is for
the pinned protocol manifest, not a claim covering every SPARQL interface,
external dataset loading, federation, or Graph Store Protocol feature.

## Cross-engine format checks (L2)

The Linux CI comparison uses the checksum-pinned Apache Jena TDB2 5.4.0
distribution. [The test](../tests/jena_http_formats.py) loads the same
TriG dataset in both engines, then compares all four SELECT result
formats and both ASK encodings using the managed TripleBit CLI and HTTP.
The fixture includes duplicate solutions, an unbound variable, a
language-tagged multiline string and a custom typed lexical value. It
compares a named graph served as N-Triples, Turtle, RDF/XML and JSON-LD,
and an HTTP CONSTRUCT, with the Jena graph up to blank-node renaming.
Jena rejects the malformed query; TripleBit exposes that rejection as a
stable HTTP 400 error. This is a semantic comparison, not a claim that
the Jena CLI exposes the same HTTP status or media negotiation.

The same Linux fixture also connects Jena's actual `rsparql` and `rupdate`
clients to the loopback endpoint. It checks ordered SELECT bindings (including
duplicates and an unbound column), forced POST ASK in both managed read modes,
and a rejected update that leaves the catalog and RDF unchanged. For the
disposable write-enabled service it accepts one ground named-graph insert:
a restarted disk-backed reader sees it only in that graph, and an independent
CLI export verifies that no other quads changed. The check does not require a
new server option, and is not a shared-deployment or federation test.


[Jena's native Java RDFConnection client](../tests/JenaGraphStore.java) uses
the same checksum-pinned distribution to exercise Graph Store requests
against `/v1/data`. It reads default and named RDF in both managed modes,
including shared blank nodes, Unicode and typed literals. Read-only
mutations return 403 without changing the catalog or quads. On the
disposable writable service it creates a named graph with escaped selector
characters, appends, replaces, and creates then deletes a separate empty
graph. A disk-backed reopen and whole-dataset export verify the final graph
and unchanged bystander quads. This tests one real client, not all Graph
Store requests or direct graph URLs.

## Bounded managed RDF export

[The native CLI regression](../tests/bounded_dataset_export.py) compares eager
and disk-indexed Turtle, N-Quads and TriG across checkpointed and WAL terms,
checks shared blank identity, and retains named empty graphs in TriG only.
The [RDF adapter round trip](../tests/rdf_formats.py) reimports exports from
both readers. These are local CLI checks, not a change in HTTP limits.

On the tested Linux x86-64 host, a two-graph export with a 1 MiB workspace
per graph produced all 48,000 distinct quads (43.28 MiB). A paired run
on the same fixture measured about 10 MiB of process peak RSS with the disk
reader and about 114 MiB with the eager default. The verifier checks every
quad against an independent fixture, and CI uses a 32 MiB limit for the
disk reader on this specific Linux case. Reproduce the comparison with
`python3 tests/bounded_dataset_export.py build/triplebit --compare-eager`.
The workspace is not an RSS hard cap and the sample does not bound other
graphs, retained WAL histories or datasets.

## Local named-graph export

The [format round trip](../tests/rdf_formats.py) checks a selected local named
graph in Turtle, RDF/XML and JSON-LD against an independent RDF fixture. It
covers a Unicode IRI with a query and fragment, typed lexical values, language
tags, shared blanks, and WAL visibility. The CLI distinguishes an empty graph
from an absent graph and does not open unrelated graph payloads. A separate
[installed wheel check](../tests/installed_rdf_profiles.py) pairs the adapter
entry point with the packaged native CLI. RDF/XML and JSON-LD remain optional
single-graph formats and materialize that graph. No network access, dataset
serialization or HTTP protocol coverage is added by this selector.
