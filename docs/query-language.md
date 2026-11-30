# Query language and triple input

TripBit queries one RDF graph stored in a snapshot. The CLI accepts the
supported SPARQL subset shown below. The same parser is available to embedded
callers as `tripbit::parse_query(std::istream&)`.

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

## Parallel scans

The CLI accepts `--threads N` after the query input, and the library exposes
`Store::select_parallel(query, emit, N)`. The worker limit is 1 through 64.
One thread uses the ordinary serial query path.

Parallel decoding is eligible for a single `SELECT` triple pattern with
distinct subject and object variables, and either a constant predicate or a
third distinct variable. The scan must contain at least 8,192 candidate
triples and, when present, the limit must be at least 1,024. ASK, joins,
bound endpoints, repeated variables and smaller scans use the serial path.

Workers decode disjoint SO chunk batches. Results are delivered from the
calling thread, which applies projection, `DISTINCT` and `LIMIT` across all
batches. Early completion and callback exceptions stop and join the workers.
