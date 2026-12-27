# Query language and triple input

TripleBit queries one RDF graph stored in a snapshot. The CLI accepts the
supported SPARQL subset shown below. Embedded callers can include
`triplebit.hpp` and use `triplebit::parse_query(std::istream&)`.

SPARQL accepts single-quoted and double-quoted strings, including their
triple-quoted multiline forms. The lexer preserves language tags and datatypes
and normalizes the delimiters and escapes for RDF term lookup.

## Query forms

| Feature | Accepted form and behavior |
| --- | --- |
| `SELECT` | `SELECT ?s ?o WHERE { ?s <urn:p> ?o }`. Columns follow the projection list. An absent variable yields an unbound result column. Projection names must be unique. |
| `SELECT (expression AS ?variable)` | Projects an expression result under a fresh alias. Earlier aliases can be used by later expressions in the same SELECT list. An expression error leaves its result column unbound. |
| `SELECT *` | Includes each variable once in order of first appearance across the triple patterns. |
| `REDUCED` | Uses the same projected-row deduplication as DISTINCT. ORDER BY, OFFSET and LIMIT retain their usual result semantics. |
| `DISTINCT` | Deduplicates projected RDF bindings before applying `LIMIT`. Without it, different matches can produce duplicate projected rows. |
| `ASK` | Prints `true` for the first complete match and `false` if none exists. |
| `CONSTRUCT` | Builds a distinct RDF triple set from a template and writes it as N-Triples. |
| `DESCRIBE` | Writes direct outgoing triples for selected resources as N-Triples. |
| `WHERE` | Optional with both query forms. Braces are required. Separate patterns with a dot. A final dot is optional. |
| `PREFIX` | Basic prefixed names, including an empty prefix name. The declaration goes before the query form. Prefixes expand to lexical IRI tokens. |
| `BASE` | Resolves relative IRIs in query and update prologues, graph patterns, dataset clauses, and literal datatypes. |
| `a` | In predicate position, expands to the standard RDF type IRI. |
| `LIMIT` | An unsigned integer after the group or its solution modifiers. `LIMIT 0` returns no rows for SELECT and `false` for ASK. Without ORDER BY, the selected rows may depend on execution order. |
| `OFFSET` | An unsigned count of rows to skip after ordering and projection deduplication. May appear before or after `LIMIT`. ASK tests for a remaining solution. |

A triple pattern accepts variables in any of its three positions. The same
variable must bind to the same RDF term at every occurrence. A missing
constant yields no matches. An empty pattern `{}` has one empty binding, so
An initial `BASE` must be absolute. A subsequent relative `BASE` resolves
against the preceding one. Relative `PREFIX` namespaces use the base in
effect at declaration time. The CLI and C++ parser take the base from the
query text, without inferring it from the filename. Existing queries
without `BASE` retain lexical handling of relative terms.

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

## Filters, optional patterns and aggregation

```sparql
PREFIX ex: <urn:>
SELECT ?team (COUNT(?nickname) AS ?named) WHERE {
  ?person ex:team ?team .
  OPTIONAL { ?person ex:nickname ?nickname . }
  FILTER (?team != ex:archived)
}
GROUP BY ?team
ORDER BY DESC(?named) ?team
LIMIT 10
```

- `FILTER` supports term comparisons, `!`, `&&`, `||`, and
  `BOUND`, `isIRI`, `isBlank`, `isLiteral`, `isNumeric`, `sameTerm`,
  `LANG`, `LANGMATCHES`, `DATATYPE` and `STR`. Evaluation errors discard
  the solution unless a boolean short circuit produces a result.
- `FILTER EXISTS { … }` and `FILTER NOT EXISTS { … }` test the inner
  graph pattern using the current bindings and active graph. They stop at
  the first match and introduce no variables into the outer result.
  Both forms may be combined with other boolean terms in `FILTER` and are
  supported in default-graph SPARQL Update WHERE clauses.
- `IN` and `NOT IN` use the same RDF value comparison as `=`.
  A match takes precedence over any error in another list entry.
  If no entry matches and a comparison fails, the expression is an error.
- `IF(condition, yes, no)` evaluates only the selected branch.
  `COALESCE(...)` returns the first successful expression, including
  a bound boolean false or an empty string.
- REGEX and REPLACE match UTF-8 strings through PCRE2. They accept the
  case-insensitive, multiline, dot-all and extended flags (i, m, s, x).
  REPLACE expands numbered capture groups and retains the input language tag.
  Invalid patterns, flags and replacement templates produce expression errors.

- STRDT and STRLANG construct typed and language-tagged terms from strings.
  SUBSTR counts Unicode code points from one. ENCODE_FOR_URI percent-encodes
  UTF-8 bytes. ABS, CEIL, FLOOR and ROUND preserve the numeric type. Exact
  decimal rounding handles ties toward positive infinity.

- `CONCAT`, `STRLEN`, `CONTAINS`, `STRSTARTS`, `STRENDS`,
  `STRBEFORE`, `STRAFTER`, `LCASE` and `UCASE` accept string literals.
  Case conversion uses the Unicode 15.1 default mappings, including multi-code-point
  results and contextual Greek sigma. Language-tagged inputs retain their tag. `STRLEN`
  counts Unicode code points in UTF-8 strings. The two-argument search
  functions reject incompatible language tags. A successful
  `STRBEFORE` or `STRAFTER` preserves the first argument's tag.
  `CONCAT` preserves a tag when every argument has the same tag.
- Numeric expressions support unary `+` and `-` and binary `+`, `-`,
  `*`, and `/`, with multiplication and division evaluated before
  addition and subtraction. Integer and decimal addition, subtraction,
  and multiplication use exact digits. Integer division returns a decimal.
  Decimal division keeps leading fractional zeros and up to 64 further
  fractional places, truncating any remaining digits. Division by zero
  raises an expression error for integer and decimal operands. Float and
  double operations use their promoted floating-point type.
- `OPTIONAL` preserves unmatched left-side bindings. An unbound TSV
  column is empty, and a bound empty string is printed as `""`.
- `ORDER BY` accepts multiple keys, `ASC` and `DESC`. It can sort by
  variables outside the projection. Sorting precedes projection deduplication
  and LIMIT. Sort keys can use SELECT aliases and aggregate calls such as
  `ORDER BY DESC(SUM(?score))`. Ties can appear in any order.
- XSD constructor IRIs accept one expression. The supported targets are
  boolean, integer, decimal, float, double, string and dateTime. Numeric
  casts to integer truncate toward zero. Invalid lexical forms produce an
  expression error, so a projected failing cast leaves its variable unbound.

- Aggregates use `(FUNCTION(expression) AS ?name)`. Supported functions
  are `COUNT`, `SUM`, `AVG`, `MIN`, `MAX`, `SAMPLE` and
  `GROUP_CONCAT`. Aggregate DISTINCT and `COUNT(*)` are supported.
  On post-release main, a `SUM`, `AVG`, or their DISTINCT versions
  preserve expression errors (including an unbound input) as an unbound
  aggregate result; a genuinely empty implicit group still returns integer
  zero. This deliberately changes the former bound-only AVG policy for
  SPARQL 1.1 aggregate error compatibility. `COUNT` drops expression errors.
  Use `FILTER(BOUND(?v))` for a bound-only variable average, or
  `AVG(COALESCE(?v,0))` to include missing values as zero.
  The filter changes the input solutions of all companion aggregates;
  use a separate grouping query/subquery when those inputs must differ.
  Valid numeric promotion, RDF-term DISTINCT identity, and other
  aggregate error policies are unchanged. See the [AVG expression-error qualification](benchmarks/p1-avg-expression-error-qualification.md).
  `GROUP BY` accepts variables, parenthesized expressions, supported
  built-in calls, and aliases such as `GROUP BY (STR(?v) AS ?key)`.
  Grouped queries use explicit projections.
- `HAVING` evaluates conditions after grouping. Conditions can use the
  group keys and aggregate calls such as `HAVING (COUNT(*) > 1)`.
  SELECT aliases are out of scope at this stage.

For example, a grouped projection can compute a score from multiple
aggregates and order by an aggregate that is absent from the result.

```sparql
SELECT ?team (SUM(?score) + COUNT(*) AS ?adjusted) WHERE {
  ?team <urn:score> ?score .
}
GROUP BY ?team
HAVING (COUNT(*) > 1)
ORDER BY DESC(SUM(?score))
```

SELECT expressions are evaluated after HAVING and any trailing VALUES.
Grouped SELECT expressions can use group keys, aggregates, and earlier
SELECT aliases.

A grouping alias is available to later grouping assignments, aggregate
arguments, HAVING, projection and ORDER BY. A computed key without an
alias partitions rows without creating a result variable. If its
expression fails, that key position groups like an unbound value.
- Value comparisons cover integers and their bounded XSD subtypes, decimals,
  float, double, boolean, strings and supported calendar literals. Integers
  and decimals compare and sum using their digits. Decimal AVG generates
  up to 64 fractional digits beyond the input scale. Supported date and
  date-time literals use four-digit years. Zoned comparisons normalize
  offsets, and mixed zoned/unzoned comparisons produce a type error.
  Graph matching and `sameTerm` agree on implicit and explicit
  `xsd:string`, language tag case and equivalent escaped characters.
  Numeric typed literals retain their lexical forms. For example, the
  integers `"01"` and `"1"` have different term identities and equal values.

These queries use the serial algebra executor and appear as `algebra` in
EXPLAIN and PROFILE. Adjacent triples use the basic-pattern planner on
eager stores and the indexed JOIN engine on disk stores. Disk JOINs choose
the next pattern from the current bindings and decode terms after finding a match.
With `ORDER BY` and `LIMIT K`, the `top-k-sort` operator retains up to
K plus OFFSET rows in its buffer and evaluates ordering keys for every
candidate. Use `ORDER BY` with a tie-breaker for predictable pages.
Disk queries write sorted runs to temporary files when that buffer fills
and stream results from the final merge. Disk-backed `SELECT DISTINCT`
collects candidates and removes duplicate projected RDF bindings within
each run and across runs. With `ORDER BY`, it retains the earliest
candidate per projection under the requested order, then sorts the
survivors and applies `LIMIT`. Without `ORDER BY`, deduplication still
consumes the input before emitting results, and row order is unspecified.
Explicit `GROUP BY` in disk mode uses a sort by group key, then evaluates
one group at a time. The grouping sort can spill when its buffer fills.
Disk execution can spill aggregate DISTINCT keys within a group, including
the implicit group when there is no `GROUP BY`. Each aggregate keeps the
first occurrence of each RDF term. `COUNT` consumes unique keys directly.
`SUM`, `AVG`, `MIN`, `MAX`, and `GROUP_CONCAT` restore input order with
a second spillable sort before accumulating the surviving terms.
`SAMPLE(DISTINCT expression)` can use the first bound value directly.
Aggregates read only the bindings they need, with complete solutions
retained for `COUNT(DISTINCT *)`. The string built by `GROUP_CONCAT`
and the rest of the live aggregate state must still fit in memory.
Individual sort records, live merge records, and path traversal state
also use the query budget. Temporary sort files use the system
temporary directory (`TMPDIR` on Unix). They are unlinked on creation
and closed on success, errors and cancellation.
Algebra rows borrow their string views during each callback.

## Named graphs and property paths

A dataset supplies the default graph as the database argument and maps
named graphs to separate snapshots. Use C++ `Dataset::add_graph` or repeat
`--named-graph '<iri>' path.tb` on the CLI.

```sh
triplebit query default.tb query.rq --named-graph '<urn:people>' people.tb
```

`GRAPH <urn:people> { ... }` selects a named graph and
`GRAPH ?g { ... }` enumerates named graphs. Blank nodes are scoped to
their source graph. Patterns outside GRAPH evaluate against the default
graph. A dataset opens each snapshot independently.

Query dataset clauses select from the registered snapshot IRIs. One or more
`FROM <iri>` clauses supply the default graph, and each `FROM NAMED <iri>`
exposes that graph by name. With only `FROM NAMED`, the default graph is
empty. Repeated named IRIs are exposed once. An explicit dataset excludes
registered named graphs omitted from its `FROM NAMED` clauses.

```sparql
SELECT ?person ?name
FROM <urn:people>
FROM NAMED <urn:labels>
WHERE {
  ?person <urn:team> <urn:engineering> .
  GRAPH <urn:labels> { ?person <urn:name> ?name }
}
```

Register both IRIs with `--named-graph` or `Dataset::add_graph`.
IRI lookup is local. Unregistered IRIs produce an error. Multiple default
sources are merged into one RDF graph. Identical triples collapse and
blank nodes from different sources remain distinct. Joins and property
paths can cross source boundaries.

The merge is built per query. With a selected disk store, it uses a
temporary snapshot and requires at least 160 KiB of workspace.
`explain` shows dataset sources without building the merge, and `profile`
reports merge preparation separately as `dataset_merge_ns`. Queries using
these clauses run through the serial algebra executor.

Property paths accept sequence `/`, alternative `|`, inverse `^`,
parentheses, and repetition `*`, `+`, or `?` on a step or group.
For example, `?x (ex:parent|ex:guardian)+ ?y` follows either predicate
at each hop. A negated property set such as `!(ex:blocked|^ex:ignored)`
excludes the listed predicates in their respective directions.

Sequences and alternatives preserve the multiplicity of their matches.
Repetition reports each reachable endpoint once per start, even in a
cycle. A zero-length match with both ends unbound ranges over the
subjects and objects of the active graph. The same graph-node restriction
applies when both endpoints are variables, even if a prior VALUES row binds
one. A sequence introduces fresh intermediate variables: a fixed term
outside the node set may match a single zero-length path to a variable,
but a two-segment sequence from that term to a variable cannot introduce
it through the variable-to-variable segment. Two fixed ends can still
match the same outside term via two zero-length segments. IRIs used only
as predicates are not graph nodes unless they also occur as a subject or
object. Paths also work in a SPARQL Update `WHERE` clause.

## Alternative graph patterns

Use `{ … } UNION { … }` inside a group to match any of its branches.
Each branch evaluates its own filters. Duplicate solutions across branches
are preserved, and a projected variable absent from a branch is unbound
in its results. `UNION` also works inside `OPTIONAL` and SPARQL Update
`WHERE` groups.

## MINUS and assignments

```sparql
SELECT ?person ?name WHERE {
  ?person <urn:name> ?literal .
  BIND (STR(?literal) AS ?name)
  FILTER (?name IN ("Alice", "Bob"))
}
```

Prefixed names support percent-encoded sequences and SPARQL local-name escapes.
Variables accept either `?` or `$` and Unicode names. A label such as `_:a`
matches one term throughout a basic graph pattern, including across FILTER.
Reusing the label in a different basic graph pattern is a syntax error.

In triple patterns, `[]` matches an anonymous term and `[ p o ; q v ]`
requires the same term to satisfy both properties. Lists may be nested.
An RDF collection `(a b)` expands to an rdf:first/rdf:rest list ending at\nrdf:nil. An empty collection `()` denotes rdf:nil.\nTheir implicit variables stay outside SELECT projections and aggregate
bindings. In INSERT and CONSTRUCT templates each occurrence creates a fresh
blank node per solution. DELETE templates and DELETE WHERE reject blank nodes.

A nested `{ SELECT … }` evaluates its graph pattern, grouping, projection,
ordering and slice against the active graph. Only projected variables join the
outer solutions. Duplicate rows and unbound columns retain their usual join
semantics. A subquery inside `GRAPH ?g` takes its own slice for each graph.
Dataset clauses belong to the outer query. Disk execution shares the enclosing
workspace budget with its subqueries.

`BIND` evaluates a supported expression for each current solution.
Its target must be new within the preceding elements of the same group.
On an expression error, the result row survives and the target remains
unbound at that point. `BIND` also works in SPARQL Update `WHERE`
groups. A BIND assignment may use correlated `EXISTS { … }` or
`NOT EXISTS { … }` to retain every input solution and assign a typed
boolean rather than remove rows. The inner pattern uses the active
graph, stops at its first match, and introduces no variables into the
outer projection. Explicit and variable GRAPH inside the expression
respect the visible dataset and existing update graph restrictions.
Short-circuiting and bounded workspace/cancellation apply as in FILTER.
For example, `BIND(EXISTS { ?order <urn:shipment> ?local } AS ?shipped)`
does not project `?local`, even with SELECT *. Direct non-aggregate
SELECT expressions can use the same correlation, for example
`SELECT ?order (EXISTS { ?order <urn:shipment> ?local } AS ?shipped) WHERE { ?order a <urn:Order> }`.
The projection uses the query's active graph (the containing GRAPH for a
subquery), not the last GRAPH clause visited in WHERE. Projection follows
trailing VALUES and precedes DISTINCT and ORDER/slice; an alias can be
a normal ordering key. Direct `ORDER BY` expressions in non-grouped,
non-aggregate SELECT also support correlated EXISTS/NOT EXISTS. For example,
`ORDER BY IF(EXISTS { ?order <urn:shipment> ?local },1,0) ?order LIMIT 20`
prioritizes orders without a shipment, with a deterministic tie key.
The sort expression evaluates once for each extended solution using the
query's active graph, after trailing VALUES and before DISTINCT/slice;
inner variables are not added to SELECT *. The configured cursor/workspace
limits and cancellation apply to nested order expressions as well as
projection expressions. Grouped or aggregate SELECT also supports correlated
EXISTS/NOT EXISTS in HAVING, for example
`SELECT ?supplier (COUNT(*) AS ?orders) WHERE { ?order <urn:supplier> ?supplier } GROUP BY ?supplier HAVING (COUNT(*) > 1 && EXISTS { ?supplier <urn:approved> true })`.
HAVING evaluates after grouping and hidden aggregate calculations, before
trailing VALUES and SELECT aliases. Only the group key bindings correlate the
witness pattern; variables local to member solutions are not injected into
the group row. The active graph is the same as for SELECT expressions, and
short-circuit, workspace and cancellation rules apply. The existing graph scope
fallback remains conservative. A post-v0.14.0 (unreleased main) narrow grouped/aggregate SELECT projection
profile also supports EXISTS/NOT EXISTS whose witness is made only of plain
triple patterns and GRAPH blocks, using RDF constants, grouping keys and
previously evaluated SELECT aliases. Example:

```sparql
SELECT ?supplier (COUNT(*) AS ?orders)
       (EXISTS { ?supplier <urn:approved> true } AS ?approved)
WHERE { ?order <urn:supplier> ?supplier }
GROUP BY ?supplier
```

These expressions operate after grouping, aggregate finalization, HAVING and
trailing VALUES constrained to existing group keys. Earlier aliases (including
aggregate outputs) can be used, but a self or later alias cannot correlate.
An unbound allowed key can match within the witness without binding the outer
row. General grouped projection witnesses introducing inner-only or
non-grouped member variables, paths, filters, OPTIONAL, subqueries and other
graph algebra remain rejected in this profile. This is a conservative scope,
not a statement that all excluded SPARQL expressions are invalid.
A post-release restricted grouped/aggregate SELECT ORDER BY profile uses
the same plain triple/GRAPH witness rules. For example:

```sparql
SELECT ?supplier (COUNT(*) AS ?orders)
WHERE { ?order <urn:supplier> ?supplier }
GROUP BY ?supplier
ORDER BY DESC(EXISTS { ?supplier <urn:approved> true }) ?supplier
```

ORDER evaluates against the extended group row after all SELECT aliases,
including aggregate outputs, are available, before projected-row DISTINCT
and LIMIT/OFFSET. The scalar part of a graph-bearing sort key may reference
group keys, SELECT aliases or aggregate results; witness predicates can
reference only constants, group keys or visible SELECT aliases. Trailing
VALUES may only constrain/fill existing group keys. The ordinary keys and
tie semantics are unchanged. General grouped projection and sort witnesses
with inner-only/member variables, paths, filters, OPTIONAL or other graph
algebra remain outside the profile. A post-release conditional aggregate profile permits
COUNT or SUM (optionally DISTINCT) of a direct `IF(EXISTS { ... }, branch, branch)` or
`IF(NOT EXISTS { ... }, branch, branch)` in SELECT-level aggregate expressions.
For example:

```sparql
SELECT ?supplier
       (SUM(IF(EXISTS { ?order <urn:status> <urn:shipped> },?qty * ?unitPrice,0)) AS ?sentValue)
       (COUNT(IF(EXISTS { ?order <urn:status> <urn:shipped> },?order,?missing)) AS ?shippedCount)
WHERE { ?order <urn:supplier> ?supplier ; <urn:quantity> ?qty ; <urn:unitPrice> ?unitPrice }
GROUP BY ?supplier
```

The plain triple/GRAPH witness sees the complete original input solution
and active graph before group materialization. Unlike grouped projection
or ordering, its local witness variables are permitted. Branches support
RDF terms and input/group-alias variables, and bounded deterministic binary
arithmetic trees built from addition, subtraction, multiplication and division.
Each branch permits at most eight nested binary-operator levels and sixteen
binary operators. Arbitrary scalar functions, unary operators and additional
graph-bearing expressions remain excluded. The existing scalar RDF arithmetic
rules apply, and the IF condition selects just one branch.
COUNT skips unbound or erroneous expression
inputs. SUM instead leaves its aggregate result unbound if any selected
input is unbound, an expression error or a nonnumeric term; a genuinely
empty implicit group still produces zero count/sum. Only the selected
branch contributes to this error policy. DISTINCT deduplicates the selected
bound RDF terms (including lexical form and datatype), not numeric values;
`"02"^^xsd:integer` and `"2"^^xsd:integer` are distinct terms and each
contributes to SUM(DISTINCT ...). Computed terms are deduplicated after
arithmetic evaluation, not by their input operands; two products yielding the
same typed RDF term contribute once. A selected error still poisons SUM.
See the [bounded arithmetic qualification](benchmarks/p1-conditional-arithmetic-qualification.md) for exact typed, spill and reference results.
Ordinary companion aggregates, including COUNT(DISTINCT *), retain their
original solution domain. General aggregate-argument witnesses, including
AVG/MIN/MAX/GROUP_CONCAT/SAMPLE witnesses, remain unsupported. A post-release narrow GROUP BY witness profile accepts one to four
independent direct aliased EXISTS or NOT EXISTS expressions, optionally with
simple variable group keys:

```sparql
SELECT ?supplier ?sent ?billed (COUNT(*) AS ?orders)
WHERE { ?order <urn:supplier> ?supplier }
GROUP BY ?supplier
         (EXISTS { GRAPH <urn:shipping> { ?order <urn:shipment> ?local } } AS ?sent)
         (EXISTS { GRAPH <urn:billing> { ?order <urn:invoice> ?local } } AS ?billed)
ORDER BY ?supplier ?sent ?billed
```

Each witness is evaluated once against the same complete original WHERE
solution, on the active graph (or fixed IRI named GRAPH), before group key
calculation and aggregate evaluation. Witnesses are independent, even when
their inner variable names coincide. Witness-local variables do not extend
the outer solution; each fresh alias binds a typed boolean. Duplicates stay duplicates, and an
UNDEF correlation variable may match any witness. An empty input gives
no explicit groups. As in the
[SPARQL GROUP BY translation](https://www.w3.org/TR/sparql11-query/#groupby),
this is equivalent to preceding BINDs of the independent expressions
followed by grouping on the aliases. The profile requires nonempty plain
triple patterns and recursively nonempty fixed IRI GRAPH blocks, distinct
fresh aliases (not existing WHERE, GROUP, SELECT or aggregate aliases),
and excludes every group witness alias from every witness body, including
forward or backward sibling dependencies. Arbitrary mixtures with scalar
group expressions remain outside the profile. Other graph-bearing GROUP BY expressions, variable
GRAPH, anonymous/empty witnesses, paths, filters, OPTIONAL, MINUS, UNION,
subqueries and direct unaliased or nested scalar witnesses remain outside
this profile. Cursor budgets and spill/cancellation remain enforced
([single-key qualification](benchmarks/p1-group-key-exists-qualification.md),
[multiple-key qualification](benchmarks/p1-multiple-group-key-qualification.md)).
Non-grouped/non-aggregate HAVING with EXISTS and EXISTS in HAVING or
direct ordering in non-SELECT forms remain outside the supported scope.
The managed disk graph-selection optimizer conservatively falls back
for graph-bearing expressions rather than inferring a narrower graph scope.
See [ORDER EXISTS qualification](benchmarks/p1-order-exists-qualification.md)
for ordered result fixtures and two pinned Jena named-active subquery
ORDER/LIMIT differences.

`MINUS { … }` removes a left-side solution only when a right-side
solution has at least one shared bound variable and agrees on every
shared binding. Right-side filters evaluate within their own group, and
right-only variables do not appear in `SELECT *`.

```sparql
SELECT ?person WHERE {
  VALUES ?person { <urn:alice> <urn:bob> }
  ?person <urn:memberOf> <urn:team> .
  MINUS { ?person <urn:status> <urn:inactive> }
}
```

`VALUES` also accepts tuples such as `VALUES (?person ?role) {
(<urn:alice> UNDEF) (<urn:bob> <urn:reviewer>) }`. `UNDEF` leaves
the column unbound. Duplicate table rows contribute duplicate
solutions. Both operators work in SPARQL Update `WHERE` groups.

Query-level `VALUES` comes after the solution modifiers in the syntax.
Execution joins it after grouping and HAVING and before ordering,
deduplication, and pagination. Duplicate and unbound cells have the same
behavior as inline VALUES. Query blank node labels are outside this subset.

## CONSTRUCT

```sparql
CONSTRUCT { ?person <urn:displayName> ?name }
WHERE { ?person <urn:name> ?name }
ORDER BY ?person
LIMIT 10
```

The solution modifiers select the bindings to instantiate. If any term in
a candidate triple is unbound or invalid in its RDF position, that triple
is skipped. Labeled template blank nodes are fresh for each solution and
shared across uses of the same label within that solution. The result is
a graph, so its serialization order is unspecified. The short form
`CONSTRUCT WHERE { … }` accepts a basic triple pattern. Templates use the
same triple syntax as SPARQL Update templates, including labeled blank nodes.

In disk mode the constructed triples are deduplicated with an external
sort that can spill. `Store::construct` and `Dataset::construct` emit one
subject, predicate and object row per distinct triple through a callback.

## DESCRIBE

```sparql
DESCRIBE <urn:alice> ?person
WHERE { ?person <urn:team> <urn:engineering> }
ORDER BY ?person
LIMIT 10
```

Use IRIs, variables or `DESCRIBE *`. An explicit IRI is included
independently of the solution sequence. Ordering and pagination apply
to variable bindings. Unbound variables and literals do not select
resources.

TripleBit describes a resource with the triples whose subject is that
resource. The result combines the default and configured named graphs,
preserving the source graph scope of blank nodes. Traversal ends after
those direct triples, including when an object is a blank node.
Disk execution deduplicates resources before probing their outgoing
indexes, then deduplicates the final triples. Both sorts can spill.
Use `Store::describe` or `Dataset::describe` to receive triples in C++.

## SPARQL Update

```sh
triplebit sparql-update graph.tb request.ru
triplebit sparql-update graph.tb request.ru --memory-mib 8
```

Supported write forms are `INSERT DATA`, `DELETE DATA`,
`DELETE WHERE`, and `DELETE { ... } INSERT { ... } WHERE { ... }`
with either template permitted on its own. `CLEAR [SILENT] DEFAULT`
and `DROP [SILENT] DEFAULT` both empty the default graph.
A semicolon-separated request
runs in order and commits atomically through the WAL. Later operations
can see earlier operations in the same request. DATA blocks require ground
triples. INSERT allocates fresh blank nodes for template labels.
The request operates on the default graph of the selected snapshot.
Use a named graph's snapshot path to update that graph separately.

```sparql
INSERT { ?s <urn:imported> ?o }
USING NAMED <urn:source>
WHERE { GRAPH <urn:source> { ?s <urn:p> ?o } }
```

Register source snapshots with repeatable `--named-graph '<iri>' source.tb`
on `sparql-update` or `transaction`. The C++ transaction overload
`apply_sparql(request, sources)` reads from a `Dataset` populated with
`add_graph`. `USING` and `USING NAMED` select the read dataset like
`FROM` and `FROM NAMED`. Writes still target the transaction snapshot.
External blank bindings allocate fresh nodes per update operation on
insertion, and deletion templates containing them match no target triples.

Use `--write-graph '<iri>'` on `sparql-update` or `transaction` to bind
the database argument to one writable named graph. Use `WITH <iri>` for
unqualified templates, or place triples in a fixed `GRAPH <iri> { ... }`
block. Explicit GRAPH blocks override WITH for writes and also work with
INSERT DATA, DELETE DATA and DELETE WHERE. All write targets must match
the bound IRI, and variable write targets are outside this subset.
`CLEAR [SILENT] GRAPH <iri>` removes all triples from the bound named
snapshot while keeping it available for later operations. It sees earlier
writes in the same transaction. A graph IRI that differs from the transaction
binding is rejected even with `SILENT`. `CLEAR NAMED`, `CLEAR ALL` and
`DROP GRAPH` require dataset-level graph management.

Without USING, a matching WITH or a named DELETE WHERE reads the staged
target graph. A nonempty WHERE that would read a different default graph
requires USING or USING NAMED to select its read dataset. The transaction
commits through the WAL of its bound snapshot. For C++, use
`Transaction::apply_sparql_to_graph(request, iri, sources)`.

For a managed dataset, use `triplebit dataset-update <dataset-dir> <request.ru|->`
or `DatasetStore::Transaction::apply_sparql(request)`. Use
`dataset-update <dataset-dir> <request.ru|-> --expect-version <token>`
to apply the request only to the reviewed local catalog version from
`dataset-list --json`. It checks before evaluating the request and again
under the publication lock, even for a no-op. Exit 4 means no change was
published by this request; review the new version before retrying. The C++
equivalent is `DatasetStore::begin_at(directory, token)` with normal
`apply_sparql` and `commit`. The option is local to this CLI, not an HTTP
write precondition or a receipt. Add `--dry-run` with the reviewed token
to execute the request in a staged transaction, report JSON and roll back
without publishing. The staged insert/delete counts include intermediate
edits, not the net difference: inserting then deleting the same triple
can count once in each direction. Registered/removed arrays compare
named graph presence before and after staging. Combine with
`--validate DEFAULT|'<data-iri>' '<shapes-iri>'` to check the staged update
under the same SHACL rules as a real commit. Success includes
`"shacl_conforms":true`; violations emit the normal SHACL report to stderr
and exit 3, without producing a successful preview or publishing. Use the
same validation scope, request and mapped LOAD files when committing,
since the token pins the catalog, not the input files. On Linux, add
`--address-space-mib N` to a version-pinned dry run to cap the entire
eager preview process before it opens the input or catalog. This is a
virtual address-space ceiling, not an RSS guarantee or graph workspace;
it cannot raise an inherited lower limit. An allocation refusal exits
with an error, never a successful preview. The option is rejected for
ordinary writes, transactions, or non-Linux builds rather than silently
ignored. Only the explicitly guarded recorded write below also accepts
this limit. No local CLI time deadline is implied.

For a local guarded write with a durable receipt, use both the exact
reviewed catalog and the two SHACL graph selectors:

```sh
triplebit dataset-update data edit.ru --expect-version "$version" \
  --validate DEFAULT '<urn:rules>' --request-id "$request_id"
triplebit dataset-write-receipt data "$request_id"
```

Supply a dataset-scoped 32-digit lowercase hexadecimal request ID.
The first command publishes only a conforming staged transaction and
returns the same JSON receipt format as the second. It accepts up to
1 MiB of exact request bytes from a file or stdin, and rejects
`--dry-run` and `--load-source` with `--request-id`. Retain the original
request bytes, version, selectors and ID; resubmitting exactly those
values returns a recorded result without reapplying the update.
A changed request with that ID is refused. A new ID against the old
version fails with exit 4. A SHACL rejection exits 3 with a report on
stderr and no success receipt. If a command is interrupted or output is
lost, inspect its receipt; `not_observed` is not proof that an in-flight
write failed. This eager local operation has no HTTP write semantics.
On Linux, append `--address-space-mib N` to the guarded request to
limit the entire process, including eager validation and publication,
without raising inherited limits. This does not guarantee completion or
RSS, and an allocation or output failure around publication is not
proof of non-commit. Inspect the durable receipt and retain the original
request parameters. A retry with a larger limit and the same ID still
uses the original catalog fence; if already committed it only retrieves
the existing receipt. With `--request-id`, optionally supply
`--recorded-min-free-bytes N` (1..9223372036854775807). The native
capacity check runs before a fresh attempt applies changes. A reserve
refusal exits 5, a capacity-probe refusal exits 6, with no success
receipt. An existing receipt is replayed without the fresh capacity
check. Do not use this flag for an ordinary update or dry run.

A request may update several graphs. Write targets include the default graph,
a fixed GRAPH IRI, a WITH graph and a GRAPH variable bound by WHERE. An unqualified WHERE reads
the default graph, or the WITH graph when specified. An explicit template
GRAPH can direct writes to a different named graph. INSERT DATA and INSERT
templates create a missing graph when they produce a triple for it. Empty
blocks, unmatched solutions and unbound template triples leave it absent.
Deleting from a missing graph has no effect. Each read sees earlier
edits, including changes staged by the N-Triples API. An error rolls back the
whole transaction. CREATE GRAPH registers an empty named graph even if a
request writes zero triples. CREATE SILENT GRAPH skips an existing graph.
A request containing only whitespace, comments or a PREFIX/BASE prologue
does no work. A blank label can be repeated within one INSERT DATA block.
Reusing it in a second INSERT DATA block of the same request is a syntax error.
LOAD reads an RDF document through the embedding application's source resolver
and merges it into the default graph or INTO GRAPH. The CLI accepts a repeatable
`--load-source '<iri>' document.nt` mapping. Loading parses the document before
changing its destination. Each load gives source blank nodes fresh identities.
LOAD SILENT skips a source retrieval or parse error and continues the request.
DROP GRAPH and DROP NAMED remove named graph entries, including empty graphs.
DROP ALL also clears the permanent default graph. Recreating a dropped graph
in the same transaction gives it a fresh identity. ADD merges into the
destination, COPY replaces it, and MOVE replaces it and removes the source
(named) or clears it (default). They create missing destinations and see earlier
staged edits. Transfers preserve blank-node identity across graphs and repeated ADDs.
CLEAR NAMED clears all named graphs and CLEAR ALL clears
the default and named graphs. Both preserve the graph names. CLEAR SILENT
GRAPH skips missing graphs. Managed requests
support multiple fixed targets within a single INSERT DATA or DELETE DATA
block. All target graphs in one INSERT DATA operation share its template blank labels. DELETE and INSERT templates can name several fixed graphs in one operation.
The engine evaluates WHERE once, stages every target's changes, then applies
all deletions followed by all insertions. GRAPH patterns in WHERE read the
transaction's named graphs. DELETE WHERE can join the default graph and
several named graphs and delete only quads in matching solutions. Managed
templates and DELETE WHERE accept GRAPH ?g. Each solution writes to its bound
graph IRI; unbound and non-IRI graph terms contribute no quads. A solution can insert the same template blank into multiple graphs. USING and
USING NAMED select source graphs from the current transaction view. A blank
bound by WHERE retains its dataset identity in both DELETE and INSERT. The
N-Triples transaction API continues to interpret input labels locally to
the specified graph.

On v5 snapshots, `--memory-mib` also works with `SPARQL` statements
in explicit transaction scripts. The bounded path evaluates WHERE against
the transaction's current view or explicit sources and stages its instantiated
templates in temporary files before applying deletions and then insertions.
The parsed request must fit in the budget. Large sets of staged or replayed
changes use an ordered scratch index. A parsing, execution or budget error aborts the entire
transaction. The C++ entry points are `Store::sparql_update(path, request,
budget)` and `Store::begin_disk(path, budget)` with `apply_sparql(request)`.

## Triple input

Bulk import and edits use the same N-Triples-style token stream. The examples
below illustrate IRIs, blank node labels, language tags, datatype IRIs and
comments.

```nt
# Numeric and other typed literal lexical forms are preserved.
<urn:alice> <urn:knows> _:person1 .
_:person1 <urn:name> "Caroline"@en .
_:person1 <urn:age> "34"^^<http://www.w3.org/2001/XMLSchema#integer> .
```

Every triple ends with a dot. An object may be a quoted literal. The
loader reports malformed delimiters, incomplete triples and variables in the
input. The term dictionary normalizes RDF string identity, language tag
case and escaped characters. Full RDF syntax validation and Unicode
normalization are outside the current loader. Use graph-local blank node
labels consistently across edit files.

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

Both commands accept SELECT, ASK, CONSTRUCT or DESCRIBE and support `-` for standard input.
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
| `query_elapsed_ns`, `timing_phase=… elapsed_ns=…` | Total engine wall-clock time and exclusive phase times, in nanoseconds. Zero-duration phases are omitted. |
| `join_batches`, `join_seed_rows`, `join_produced_rows` | Seed batches, seed rows pulled, and complete bindings produced before caller-side deduplication or early completion. |
| `opens`, `actual_rows`, `chunks` | Per-phase cursor starts, candidate rows delivered to the consuming operator, and chunk visits. Repeated visits to a chunk are counted each time. |
| `parallel_decoded_rows` | Rows decoded by workers. With early termination, workers can decode more rows than the caller consumes. Parallel chunks count all decoded chunks. |
| `solutions`, `output_rows` | Complete bindings seen and rows emitted after projection deduplication. Both count up to early termination. ASK reports one on success and zero on failure. |
| `construct_candidates`, `construct_peak_triples`, `construct_spill_runs`, `construct_spill_bytes`, `construct_merge_passes` | Valid template triples before deduplication and external sort statistics for CONSTRUCT. For CONSTRUCT, `output_rows` counts distinct triples. |
| `describe_resources`, `describe_candidates`, `describe_resource_*`, `describe_graph_*` | Unique resources probed, outgoing triples before deduplication, and sort statistics for resources and result triples. For DESCRIBE, `output_rows` counts distinct triples. |
| `bgp_subplans`, `bgp_rows` | Algebra subplan invocations for adjacent triple patterns and complete bindings they emit. |
| `algebra_scan_*`, `algebra_disk_*` | Cursor opens, rows, chunk visits, disk reads and chunk reuse across triple scans, JOIN subplans and property-path traversal. |
| `filter_evaluations`, `filter_passes`, `optional_matches`, `optional_fallbacks`, `path_rows` | FILTER expression evaluations and passes, compatible OPTIONAL right-hand rows, OPTIONAL fallback rows, and path bindings emitted to the next operator. |
| `exists_checks`, `exists_matches` | Correlated existence checks actually evaluated and checks whose inner pattern found a match, before negating NOT EXISTS. |
| `union_branches`, `union_rows` | UNION branch invocations and branch rows that join successfully with the enclosing bindings. |
| `minus_excluded`, `values_rows` | Left-side rows discarded by MINUS and compatible rows produced by inline or trailing VALUES. |
| `bind_rows`, `bind_errors` | BIND assignments and expression errors that leave the target unbound. |
| `having_passes`, `having_rejections` | Solutions or groups accepted or rejected by HAVING. |
| `offset_rows` | Rows actually skipped by OFFSET after duplicate elimination, if requested. |
| `aggregate_input_rows`, `aggregate_groups`, `sort_input_rows`, `sort_peak_rows` | Solutions entering aggregation, groups formed before query completion, solutions entering result sorting, and the maximum number of rows in the result sort buffer. |
| `group_peak_rows`, `group_spill_runs`, `group_spill_bytes`, `group_merge_passes` | Peak buffered records, initial runs, cumulative writes, and merge passes in the disk grouping sort. A single non-DISTINCT COUNT(*) can coalesce duplicate group keys before sorting in a bounded top-level workspace; in that case buffered records can be partial counts rather than input rows. |
| `aggregate_distinct_peak_rows`, `aggregate_distinct_spill_runs`, `aggregate_distinct_spill_bytes`, `aggregate_distinct_merge_passes` | Peak buffered keys and total initial runs, bytes written, and merge passes for deduplicating aggregate inputs. |
| `aggregate_replay_peak_rows`, `aggregate_replay_spill_runs`, `aggregate_replay_spill_bytes`, `aggregate_replay_merge_passes` | Peak buffered keys and total initial runs, bytes written, and merge passes for restoring input order after aggregate deduplication. |
| `distinct_input_rows`, `distinct_unique_rows` | Candidates entering disk projection deduplication and unique rows forwarded to ORDER BY or the caller. With an unordered LIMIT, the latter counts only rows consumed before the limit. |
| `sort_spill_runs`, `sort_spill_bytes`, `sort_merge_passes` | Initial runs, cumulative temporary writes and merge passes across both ORDER BY and projection deduplication. |
| `peak_workspace_bytes` | High-water mark of allocations from the algebra memory resource. Cursor buffers, scratch file I/O buffers, eager subplans and process overhead are outside this measurement. |

The runtime phases are `reduction` for semi-join scans and existence
probes, `merge` for ordered merge inputs, `probe` for indexed lookup,
`group` for buffered merge rows, and `parallel` for worker scans. Group
reads report zero chunk visits because their rows are already decoded.
The report lists phases that opened an input. Embedded callers can use
`Store::explain` and `Store::profile` to get the structured counters.

Timing starts in the execution engine, after opening the snapshot and
parsing the query. It includes planning, execution, result callbacks,
and engine cleanup. The `output` phase includes the caller's result
callback. When a nested operator or output callback runs, its time
is attributed to that phase alone. Parallel scan and JOIN report elapsed
coordinator time, including waiting for workers. The `other` phase covers
uncategorized engine work. Use `QueryProfile::timing.nanoseconds(phase)`
for individual phase times in C++.

## Disk queries

`query`, `explain`, `profile` and `info` accept `--memory-mib N` for
v5 snapshots and compatible v4 snapshots. The disk reader takes a file descriptor and reads indexed
metadata and candidate chunks on demand. `triplebit pack old.tb new.tb`
upgrades v1–v4 snapshots using the eager reader. New builds write v5.

Embedded callers can use `Store::open_disk(path, bytes)` with at least
64 KiB. Disk queries run on one thread, using indexed scans and joins.
Each active scan cursor can retain one compressed chunk for reuse. Profile
`disk_reads` counts chunk payload fetches and `disk_hits` counts reuse of
the cursor's cached chunk. Metadata and dictionary reads are separate.

Committed WAL changes are merged with the base by a memory-budgeted
overlay. Larger overlays use a temporary B+ tree keyed by subject, predicate
and object. The segment catalogue and individual parser records must fit. Chunk counts describe access to base
snapshot chunks. The returned row counts include changes from the overlay.

The per-query budget reserves workspace for the plan and cursors, and bounds
projection and operator buffers. Sort and projection DISTINCT buffers can
spill to temporary files. A query whose live working set still exceeds
the budget fails with a budget error. A streaming query may already have emitted rows when that
happens. The query AST supplied by the caller, output retained by callbacks,
and the operating system file cache are outside this budget. Disk result
views remain valid during the callback. Copy rows that need to outlive it.

## Explicit transactions

```text
BEGIN
DELETE old.nt
INSERT new.nt
SPARQL maintenance.ru
COMMIT
```

Run the script with `triplebit transaction graph.tb changes.txn`.
Paths are relative to the working directory. Use `ROLLBACK` to discard
the transaction. Each script contains one transaction, and the whole script
must be valid before publication.

The `SPARQL` statement applies a request file to the same transaction,
and later statements see its changes. A failed request aborts the
transaction. Use it with in-memory transactions. The C++ equivalent is
`Transaction::apply_sparql(stream)`.

In C++, call `Store::begin(path)`, then `apply(stream, edit)` for each
batch. `view()` creates a read-only Store that includes the pending changes.
`commit()` publishes them, and `rollback()` or destroying the transaction
discards uncommitted work. If another writer commits first, retry the
operation from a fresh transaction. The existing `insert`, `delete` and
`update` commands each run in one implicit transaction.

## Query execution timeout

```sh
triplebit query graph.tb query.rq --timeout-ms 500 --memory-mib 8
```

`query` and `profile` accept a positive timeout in milliseconds. The
timer starts after opening the snapshots and parsing the query. On
expiry the engine requests cooperative cancellation. A timed-out
command reports an error and exits with status 1. A streaming SELECT
may already have emitted rows.

### Writes with a memory budget

Pass `--memory-mib N` to `insert`, `delete`, `update` or
`transaction` to use the disk indexes for an indexed v5 snapshot.

```sh
triplebit update graph.tb old.nt new.nt --memory-mib 8
triplebit transaction graph.tb changes.txn --memory-mib 8
```

Embedded clients can call `Store::begin_disk(path, bytes)` or pass the
budget in bytes to `edit_snapshot` and `update_snapshot`. The writer
checks triple membership against the disk snapshot, committed WAL
changes, and edits already staged by the current transaction. Each
successful commit publishes a single WAL segment.

The writer can spill both term indexes and effective triple changes to
temporary files. Parser workspace, the segment catalogue and batch descriptors
still count against the budget. Errors abort the transaction before publication.
Transaction views retain their original overlay when subsequent writes change it.

Use `triplebit checkpoint graph.tb --memory-mib 8` or
`Store::checkpoint(path, bytes)` to compact an indexed v5 snapshot
without opening the full graph in memory. Large checkpoints use external
sorting for the lexical term index, both predicate triple orders and both
endpoint posting indexes. Allow temporary disk space for the sort runs,
index records and replacement snapshot.

### Parallel COUNT profiles

A sufficiently large single-pattern COUNT can reduce compressed eager-reader
chunks directly. Repeated variables and eligible sameTerm filters select
matching IDs. GROUP BY can reduce those matches by predicate. EXPLAIN
labels the operator `count-id-scan`. PROFILE reports the admitted worker
count, scanned rows and bytes, aggregate input rows, and the number of
64-lane batches. Concurrent queries share the existing fixed-size pool.
A caller that receives no worker slots runs the same reduction locally.
Bounded readers use their query workspace and external grouping path.

## Append ground data to one named graph

Available from v0.6.0. An operator with local dataset access can
insert a ground N-Triples batch into one existing named graph. The graph
is selected by the operator, never by a data line:

~~~sh
bin/triplebit dataset-append-graph data urn:inventory --graph-memory-mib 1 < batch.nt
~~~

The request limit is 64 KiB. Blank-node subjects and objects are rejected.
The CLI validates the entire batch and then opens just the chosen graph
for a typed graph edit. It does not create missing graphs, write the
default graph, delete triples or execute SPARQL in this command. On success
the printed integer is the number of triples durably inserted. Repeating
the same ground batch against unchanged data returns zero without publishing
a new catalog version.

For an append reviewed against a specific catalog, pass
`--expect-version "$version"` (the version from `dataset-list --json`).
The same version must still be current at transaction start and at
commit, including for a no-op. A stale version exits with code 4 and
does not append anything. Omit the option for the ordinary graph-scoped
concurrent behavior.

To preview a batch, add `--dry-run` with the same `--expect-version`:

~~~sh
bin/triplebit dataset-append-graph data urn:inventory --graph-memory-mib 1 --expect-version "$version" --dry-run < batch.nt
~~~

The JSON identifies the reviewed version and graph, counts unique input
triples, and separates those already present from those that would be
inserted. It reports the pinned view without committing, publishing a WAL
segment, or changing the catalog. The version pins the catalog, not the
input file. Keep the exact reviewed batch and graph. To apply it, remove
`--dry-run` and use the same batch, graph, and version; an intervening
catalog change will be rejected.

For scripts, `--with-receipt` (requires `--expect-version`, not
`--dry-run`) replaces the plain inserted count with JSON containing the
graph, exact previous and committed catalog versions, and inserted count.
A successful no-op reports identical versions and zero inserts. This is
a response after commit, not a stored request ID or a replay guarantee.

The selected graph's identity and WAL chain are checked at commit. A
competing edit can cause a conflict. If completion is uncertain after the
catalog publication stage, verify the committed data before treating a
failed invocation as a rollback. This tool does not add a network listener
or an HTTP write credential.

### Native fenced recorded append

The local C++ API `DatasetStore::append_ground_recorded_at(directory, body,
graph, request_id, expected_version, graph_workspace)` is a separate,
bounded append operation. The graph is an existing absolute IRI in angle
brackets, request ID is 32 lowercase hex characters in the dataset-wide
receipt namespace, and the expected version is the original reviewed
catalog. The body is 1–65,536 bytes of ground N-Triples; normalized input
is capped at 256 KiB and the chosen graph opens with a bounded disk
workspace. Raw request, graph name and original version are
length-prefixed and hashed with an operation-specific digest. RDF is
never interpolated into an executable SPARQL update.

The append and its durable receipt publish together. Retry with the exact
original arguments to recover the same change count: different text,
scope or version cannot reuse that receipt. A new ID at a stale catalog
or a missing graph is rejected; an unrelated concurrent catalog change
also invalidates a new append. A zero-change append still records a
receipt, unlike the older `--with-receipt` command's ephemeral response.
An optional free-space reserve rejects fresh writes, not receipt replay.
Retain the exact original request; absence of a receipt is not proof of
rollback while an invocation is in flight. Restoring an older archive
creates a new catalog version, so it cannot admit an old request whose
receipt is missing.

Native regression covers malformed/blank/out-of-scope inputs, reserve
refusal, crashes immediately before and after publication, exact replay,
disjoint-writer publication races, no-op receipts, checkpoint/vacuum
and separate-target backup restore. The engine suite, 71 public CLI
checks, guarded HTTP/SDK and installed HTTP regression passed locally
on the final source; optional multipart RDF parsing was unavailable.

The recorded CLI mode uses the same operation. Unlike the ephemeral
`--with-receipt`, `--request-id` persists the receipt. Obtain and retain
the original version and exact file; do not refresh the version on a retry.

~~~sh
bin/triplebit dataset-append-graph data urn:inventory --graph-memory-mib 1 \
  --expect-version "$version" --request-id "$id" < batch.nt
bin/triplebit dataset-write-receipt data "$id"
~~~

The ID is 32 lowercase hex characters. Success emits the normal recorded
receipt JSON (inserted, deleted=0, previous and committed versions).
Re-run the same command after uncertain output to obtain the original
receipt. `--request-id` requires `--expect-version` and excludes
`--dry-run` and `--with-receipt`. Optional `--timeout-ms` bounds admission
(not publication), `--recorded-min-free-bytes` checks fresh write reserve,
and on Linux `--address-space-mib` bounds the process address space.
Typed refusal codes for this attempt are 2 invalid batch, 4 stale
catalog, 5 reserve reached, 6 storage probe unavailable, 7 request ID
conflict, 8 missing graph and 9 receipt capacity. Other failures
(including interrupted output) are not proof of rollback. The CLI regression
closes the acknowledgement pipe before publication, then verifies the
committed receipt and identical replay. It also checks invalid batches,
different IDs/versions, missing scope, reserve refusal and restored
full receipt capacity without a catalog change. Final engine, 71 CLI,
guarded HTTP/SDK and installed HTTP/SDK checks passed locally.

This API and CLI are for trusted local callers, not an authorization mechanism.
The existing graph-append-only HTTP route is unchanged; a future
transport must bind a credential's graph and principal identity to its
retry namespace, not expose dataset-wide receipt lookup.

## Query a managed dataset

Create a catalog with `triplebit dataset-create data`. The destination must
be new. Run a SPARQL Update request with `triplebit dataset-update data edits.ru`
and query its published generation with `triplebit dataset-query data join.rq`.
Both commands accept `-` for standard input. A managed query opens its default
and named graphs together in memory. It accepts `--threads` and `--timeout-ms`.
Graph names, including empty named graphs, remain in the catalog until dropped.

Use `--expect-version TOKEN` on `dataset-query`, `dataset-explain` or
`dataset-profile` to read the exact local catalog from `dataset-list --json`.
Both eager and `--graph-memory-mib` readers check the token using the same pin
as graph acquisition. An older token exits 4 before opening graph payloads,
parsing SPARQL or writing query output. On success the usual result or
diagnostic output is unchanged. The pin protects the selected read from later
commits; it does not wait for, or reopen, a different catalog version.

Use `--graph DEFAULT` or `--graph '<absolute-iri>'` on those three managed
commands to open just one physical graph, including its WAL. It becomes the
query's default graph; no other graphs are registered in that view, so use
a plain triple pattern instead of `GRAPH <iri> { ... }` to read the selected
triples. The option can be combined with `--expect-version` and
`--graph-memory-mib`. Without it the entire managed dataset remains visible.

Both `query` and `dataset-query` accept `--format csv` for SELECT.
This streams a UTF-8 header and CSV records with CRLF to stdout using the
[SPARQL CSV format](https://www.w3.org/TR/sparql11-results-csv-tsv/).
It matches the HTTP CSV encoding for the same result order. Use ORDER BY
when comparing order. CSV omits datatypes and language tags and cannot
distinguish an unbound cell from an empty literal; the existing default
output is unchanged. ASK, graph results and diagnostics do not take this
option. For SELECT and ASK, `--format xml` streams UTF-8
[SPARQL Results XML](https://www.w3.org/TR/rdf-sparql-XMLres/) with the same
bindings or boolean as HTTP XML. It preserves datatype and language tags.
An XML 1.0 unrepresentable value aborts with a nonzero exit; as with a
timeout, discard any partial CLI stream from a failed command.

Use `--format json` for [SPARQL Results JSON](https://www.w3.org/TR/sparql11-results-json/)
on SELECT or ASK, and `--format tsv` for SELECT with a question-mark variable
header and preserved RDF term syntax. Without a format flag the legacy CLI
output remains unchanged. Non-tabular graph results remain N-Triples.
On `dataset-query` or `dataset-backup-query`, add `--output FILE` to publish
the result to a regular file outside the source dataset or archive. The
file is replaced only after the complete result has been written and
closed. A stale version, query error or failed write preserves an existing
file, and success writes no result to stdout. This is atomic replacement,
not an fsync or power-loss guarantee. Without the flag, streaming is unchanged.

For diagnosis, use `triplebit dataset-explain data join.rq` for the plan
without executing the query, or `triplebit dataset-profile data join.rq`
to execute it once. Each command opens one committed catalog and its
selected graphs, in memory by default or with the chosen disk workspace.
PROFILE preserves ordinary query output on stdout and reports diagnostics
on stderr. `dataset_open_elapsed_ns` includes admission, catalog selection
and graph preparation (including WAL replay); `query_parse_elapsed_ns`
includes reading and parsing the supplied query. `query_elapsed_ns` is the
existing execution measurement, not process or request latency. The managed
query deadline also covers opening the dataset, with cooperative checks.
The algebra plan lists access paths.
The profile additionally emits numbered graph-pattern nodes with parent ID,
input bindings, output bindings and elapsed nanoseconds. A node's elapsed
time includes work in its nested graph pattern but excludes the continuation
after yielding a row, so do not sum parent and child times. Scans grouped
into one basic graph pattern count as one node.

For a reached single-triple indexed scan in the eager algebra profile,
`estimated_rows` sums index candidate upper bounds across the actual input
bindings. A bound term missing from the graph contributes zero. The
`estimate_kind=scan-candidate-upper-bound` label distinguishes this from a
predicted output cardinality: unbound repeated variables, an early LIMIT,
or other constraints can yield fewer `actual_rows`. The reported time
includes collecting this diagnostic. An unreached operator has an unavailable
estimate, not zero. Join, path and projection estimates, operator internals
for aggregates/subqueries/count scans, and detailed bounded/disk operator traces
are not reported. EXPLAIN does not run the query or produce these enhanced
estimates. Standalone profile and HTTP execution do not opt into them.
Snapshot overrides and forced join strategies are not supported.

Run `triplebit dataset-analyze data` to collect optional planner statistics
from committed triples, including WAL changes. It reads one graph at a time
and holds the shared catalog writer lock while analyzing. Schedule large
analyses outside write-heavy intervals. Each sidecar is bound to a graph base
and its committed WAL tail. Updates/compaction invalidate changed graphs
for new readers; corrupt statistics are ignored. Statistics are not part
of the backup, and can be regenerated after restore.

Use `triplebit dataset-export data trig` to stream the captured dataset to
standard output. TriG includes a block for each named graph, even an empty
one. Choose `nquads` for statements with explicit graph names (empty graphs
have no N-Quads statement), or `turtle` for the default graph alone. All
three use full RDF term spellings and keep shared blank node identities
across the managed graphs.

For larger native exports, opt in to disk-indexed reads:

```sh
triplebit dataset-export data nquads --graph-memory-mib 1 > data.nq
```

The CLI opens one committed catalog and its WAL before writing any graph
blocks, then writes statements directly to stdout. The requested workspace
is **per opened graph**; catalog overhead, process RSS, and OS cache are
separate. The default remains the eager reader. Output order is not a
contract. Check the command's exit code before reusing an export: an I/O or
workspace failure can leave a partial output file. This option does not
remove the HTTP response cap or change Python RDF/XML/JSON-LD exporters.

With the RDF extra installed, `triplebit-rdf-export data rdfxml` and
`triplebit-rdf-export data jsonld` serialize the default graph to stdout.
Add `--graph` with an absolute IRI (without angle brackets) to export one
existing named graph, or `--graph DEFAULT` to scope the default explicitly,
without starting HTTP:

```sh
triplebit-rdf-export data rdfxml --graph 'urn:example:quotes' > quotes.rdf
triplebit-rdf-export data jsonld --graph 'urn:example:quotes' > quotes.jsonld
triplebit dataset-export data turtle --graph 'urn:example:quotes' --graph-memory-mib 1 > quotes.ttl
```

Each scoped command reads only that graph's committed base and WAL. The IRI
is a local catalog key, not a URL to fetch. An existing empty graph gets a
valid empty document; a missing graph exits with an error. These are graph
documents: they do not carry a graph name or cross-graph blank-node identity.
The Python adapter materializes the selected graph to serialize it and needs a
matching native CLI for `--graph`. Use native TriG/N-Quads for a dataset.
Managed HTTP Graph Store can still negotiate formats for one graph.

To export exactly the catalog version you chose, copy the `version` field
from `triplebit dataset-list data --json` and pass it to the native Turtle
export or the Python RDF/XML and JSON-LD adapters. In both commands
`--expect-version` requires an explicit `--graph`.

```sh
triplebit dataset-export data turtle --graph 'urn:example:quotes' \
  --expect-version "$version" --graph-memory-mib 1 > quotes.ttl
triplebit dataset-export data turtle --graph DEFAULT --expect-version "$version" > default.ttl
triplebit-rdf-export data rdfxml --graph 'urn:example:quotes' --expect-version "$version" > quotes.rdf
triplebit-rdf-export data jsonld --graph DEFAULT --expect-version "$version" > default.jsonld
```

An intervening commit to any graph makes the token stale. That exits with
code 4 before opening a graph or emitting RDF. Obtain a new token to export
the new version, rather than retrying blindly. An unknown graph exits 1;
invalid arguments may exit 1 (native) or 2 (adapter usage). The adapter
checks the version in the matching native executable and only serializes
after that read succeeds. It never falls back to an unpinned read. Shell
redirection can still create or truncate a file; write to a temporary path
and replace the final file only on success. I/O errors during output may
leave partial files. Unscoped formats and HTTP do not use these flags.

### Run one explicit managed transaction

Write one statement per line; blank lines and whole-line comments are allowed:

```text
BEGIN
SPARQL edits.ru
QUERY staged-check.rq
COMMIT
```

Run `triplebit dataset-transaction data edits.txn --timeout-ms 5000`.
Use `-` as the script path for stdin. The SPARQL and QUERY operands
are local file paths relative to the current working directory, not stdin.
Use `--load-source '<iri>' triples.nt` to supply each explicitly mapped
LOAD source, as with `dataset-update`. The timeout is per QUERY evaluation
and does not cover building the staged in-memory view, updates or commit.

**Unreleased source:** use an optional exact local reviewed catalog
version with ordinary SPARQL transaction scripts:

```sh
triplebit dataset-list data --json
# Inspect the returned catalog version before starting the reviewed script.
triplebit dataset-transaction data edits.txn --expect-version REVIEWED_TOKEN
```

The precondition is checked before opening the staged view or processing
statements, and rechecked under the publication lock on COMMIT, including
a no-op commit and a validated final view. A stale BEGIN exits 4 before
staging or emitting query results. If the catalog changes while the script
runs, the final COMMIT exits 4 without publishing any of its writes;
previous staged QUERY output may already have streamed to stdout and is
not evidence of a commit. ROLLBACK still discards the staged view without
publishing. SHACL nonconformance before commit still returns its existing
rejection report; no general execution deadline is added. Existing
unversioned transactions retain their behavior. `--with-receipt` and
`--graph-memory-mib` remain restricted to `BEGIN GRAPH EDITS`; this
feature does not create a durable request-ID or HTTP transaction API. See the
[exact local qualification](benchmarks/p3-transaction-script-version-fence-qualification.md).

Queries see changes staged by earlier statements in default and named
graphs. Preview results stream to stdout even if the script later rolls
back or fails. Only a successful exit after COMMIT confirms publication;
ROLLBACK discards staged writes. Any error before commit, including a
trailing command after the terminal statement or an incomplete script,
aborts without publication. A conflicting writer aborts the stale
transaction; start a new transaction to retry.

### Import RDF documents

Install the optional RDF parser with `python3 -m pip install './python[rdf]'`.
Use `triplebit-rdf-import data trig example.trig --binary build/triplebit`.
Use `trig` or `nquads` for datasets, and `turtle`, `ntriples`, `rdfxml`
or `jsonld` for a local graph in the default graph. RDF/XML DTDs and
external JSON-LD contexts or context imports are rejected. Named JSON-LD
graphs are not supported by graph import; use TriG or N-Quads. A dash reads standard input;
`--base <absolute-iri>` sets the base for relative references. File imports
default to the file URI as their base.

The importer parses one document in memory and submits it as one dataset
transaction. It appends triples, preserves blank node identity throughout the
document, and creates empty named TriG graphs. Parse failures leave existing
data intact. Managed graph names must be IRIs. The native exporter has no
Python dependency.

For a reviewed migration into an existing dataset, use the **destination**
version from `triplebit dataset-list data --json`:

```sh
triplebit-rdf-import data trig transfer.trig --expect-version "$target_version" --dry-run
triplebit-rdf-import data trig transfer.trig --expect-version "$target_version" --expect-input-id "$input_id"
```

The first command returns the native staged change counts and an `input_id`
without committing. Use that ID from the preview in the second command to
guard the reviewed bytes, declared syntax and effective base IRI. A changed
input exits 5 before starting a write; a stale target version exits 4 without
publication. If relative IRIs are allowed, use the same explicit `--base` in
both calls when moving a file. The ID is an equality check, not proof of its
source or an authorization token. Verification copies the input once and
spills that copy to a private temporary file above 256 KiB; the parser still
builds its RDF graph in memory.
If temporary storage cannot hold the copy, the importer fails before
opening a destination transaction. After freeing scratch space, review
the error and confirm again using the same input ID and target version.

### Explicit named equivalent-class membership

The local command

```sh
triplebit dataset-equivalent-class-membership data '<urn:data>' '<urn:schema>' \
  --graph-memory-mib 8 --timeout-ms 5000 --expect-version VERSION
```

returns versioned JSON with the independent
`equivalent_class_subclass` profile. It starts with explicit IRI
`rdf:type` statements in the selected data graph and follows the directed
`rdfs:subClassOf` relation and both directions of explicit
`owl:equivalentClass` in the selected schema graph, interleaved to
closure. It includes direct memberships, deduplicates cycles and sorts
distinct entity/class pairs. It does not classify superclass instances
as their subclasses, infer from arbitrary properties, expand anonymous
class expressions, apply `owl:sameAs`, consult other graphs or modify
stored RDF. Non-IRI endpoints of either supported schema relation are
rejected rather than silently ignored. This validation covers the entire
selected schema graph, not just classes reachable from a particular entity.
An otherwise valid OWL restriction expressed as a blank node, even on an
unrelated class, can therefore make this profile reject the schema.

Before using an external vocabulary, capture the version from `dataset-list
data --json` and check the reviewed schema at that same version. With
`--graph` the selected named graph serves as the query's default graph;
do not add an inner `GRAPH` clause to this particular scoped query:

```sh
triplebit dataset-query data - --graph '<urn:schema>' \
  --graph-memory-mib 8 --timeout-ms 5000 --expect-version VERSION <<'SPARQL'
ASK {
  VALUES ?rule {
    <http://www.w3.org/2000/01/rdf-schema#subClassOf>
    <http://www.w3.org/2002/07/owl#equivalentClass>
  }
  ?a ?rule ?b .
  FILTER(!isIRI(?a) || !isIRI(?b))
}
SPARQL
```

`true` identifies an unsupported endpoint and predicts rejection by this
profile; `false` is only this structural check, not certification of OWL
semantics, graph registration, or sufficient resources. If the original graph
contains unsupported expressions, retain it unchanged and use a separately
named, explicitly reviewed graph containing the supported assertions. Review
which conclusions that subset permits before relying on it. A changed catalog
version requires a new review. For example, a synthetic data graph may state
`<urn:shipment:1> rdf:type <urn:local:DelayedShipment>`, with a reviewed schema
asserting `urn:local:DelayedShipment owl:equivalentClass
urn:partner:ShipmentException` and `urn:partner:ShipmentException
rdfs:subClassOf urn:partner:OperationalException` (all terms are IRIs).
The profile returns the three named types; it does not infer that every
operational exception is a delayed shipment.

This is a scoped read-only named-class profile, not an OWL reasoner or
an extension of the other three membership profiles. Two registered
distinct named graphs are opened at one catalog version; workspace
(1–64 MiB per graph) and deadline (1–30000 ms) are required, and output
is limited to 10,000 distinct pairs and 1 MiB. No partial JSON is returned
on a stale catalog, schema error, cancellation or result limit.
