# Restricted grouped SELECT ORDER BY EXISTS

Unreleased source candidate based on public
`c82923197c42b52704fa643bf9acfce728b00143`. This is a narrow local
correctness qualification, not a latency benchmark, complete SPARQL
conformance, hosted CI or released package.

## Profile and scope

The [SPARQL 1.1 algebra translation](https://www.w3.org/TR/sparql11-query/#sparqlAlgebra)
§18.2.4–18.2.5 processes grouping, aggregates, HAVING, trailing VALUES,
SELECT extensions, then ORDER BY, projection, DISTINCT/REDUCED and slicing.
The existing native sort-key path already evaluates a graph-bearing key
once per extended solution against the active graph and encodes the result
before comparison. This change admits a limited explicitly validated class
of grouped/aggregate SELECT keys through that path, without changing the
evaluation, ordering, projection, aggregation or distinct machinery.

Grouped ORDER BY witnesses must consist of plain triple patterns and
GRAPH blocks containing only RDF constants, grouping keys (including an
aliased group expression) and SELECT aliases. All SELECT aliases have
already been extended at ORDER time; actual aggregate values may appear in
the enclosing scalar expression of a graph-bearing key. No arbitrary
member binding is injected. Trailing VALUES may constrain/fill existing
group keys but not introduce new keys in this profile. Ungrouped SELECT
ORDER BY and restricted grouped projection retain their earlier behavior;
no aggregate-argument, GROUP BY, non-SELECT or general grouped witness scope
is added. The shared parser/algebra guard checks programmatic queries as
well, not just text input. Existing nested cursor reservations, cancellation,
EXPLAIN, graph selection fallback and touched record validation remain.

## Reference scope contrast

Pinned Jena TDB2 5.4.0 independently evaluated the five fixed preflight
queries on a tiny fictional graph. The prior integrated native binary
(`a40df749c87cd453d248c59b3a6f2feb9f74b823bd0b05cc820bb1b91157a5ef`)
matched the existing non-grouped sort result, but rejected the grouped
ground-witness query. Jena accepts that grouped query (b, a), and also
accepts the deliberately excluded inner-only, non-grouped member and
new trailing-key witness examples. The [raw preflight](p1-grouped-order-exists-reference-scope.txt)
records exact queries, statuses and rows (SHA-256
`29e307e37c997e21437920ef943083ab7b55d675fca0523cf8d4941b46a31739`).
These exclusions are a conservative implementation scope, not a statement
that the excluded query forms are invalid SPARQL. No general compatibility
claim is made from the accepted profile.

`tests/grouped_order_exists_semantics.py` specifies 23 independent exact
typed ordered results. The fixture covers positive/negative witnesses,
hidden aggregate formulas and previously projected aggregate/ordinary
aliases, composition with grouped projection or HAVING, duplicate trailing
key bindings, DISTINCT and slice, unbound/implicit/empty groups, aliased
group keys, short-circuiting and constant/variable graph scope. Native C++
checks add programmatic rejection, nested cursor budget, cancellation, CRC
failure vs untouched short-circuit witness, profile counters and EXPLAIN.

```sh
python3 tests/grouped_order_exists_semantics.py build/triplebit
python3 tests/grouped_order_exists_semantics.py build/triplebit --jena-bin /path/to/apache-jena-5.4.0/bin
```

## Exact native and reference results

All 23 cases exactly matched each native reader (eager and disk) with
native SHA-256
`a7b3a51290fa8f90dfa2184d7ce21dd4763087143a2cea03c205ab83099ded70`.
Jena 5.4.0 matched **21 of 23**. Two separately observed direct ORDER BY
named-active subqueries with LIMIT (constant GRAPH and variable GRAPH)
returned b/count 1 instead of the independently expected a/count 1,
matching the previously documented non-grouped ORDER/LIMIT reference
issue. The active named graph in this fixture contains only a as a
witness subject, whereas the default graph contains b and c. Under the
[SPARQL evaluation semantics](https://www.w3.org/TR/sparql11-query/#sparqlAlgebra)
(§18.2.5.1, §18.6), the subquery sort expression uses its enclosing
active graph; explicit GRAPH and projected-boolean alias controls return
the required a/count 1 on both native readers and Jena. No native assertion
is relaxed. The strict initial reference run exited 1 at the first
named-active difference (17 exact preceding cases). Its
[retained failure log](p1-grouped-order-exists-jena-initial-failure.txt)
has only the machine-local repository prefix replaced; original raw
SHA-256 `378c842358f94e582e3f2b4b9e8d80a5fa691127495066f8f9fa226a4000acfe`,
published SHA-256
`3493a288f6d7b836cefdbf1e8548f5da66aa84599490208c3a55cd51618eacef`.
The final distinct reference qualification records only exact pinned
Jena5.4 b/1 divergences in those two cases; all other reference cases,
including both controls, are exact. [Final qualification output](p1-grouped-order-exists-qualification.txt)
SHA-256 `cac4506ca6d3aa8c970748c82c1f85e9fc1d2e98dde5beb7afa43b28c194a40f`.

Local actual gates all exited 0: full `make -j2 test` (new grouped ORDER
scope, budget, profile, CRC and cancel cases, checkpoint cancellation
during bounded encoding and at publication boundary, recovery three
rounds/nine interruptions, checked cursor, receipt/vacuum/contended
admission and rank), full standalone native RDF semantics (all preceding
semantic suites plus 23 new), and focused actual HTTP
`scoped_exists_reads` with reuse off/on plus `api_bound_graph_query`.
The HTTP tests check direct grouped sort keys with root and explicit
named graph witnesses, explicit dataset restriction and conservative
fallback, and graph-bound credential isolation even through an opaque
ordering result. Native full log SHA-256
`5cd1c1b92279b0145e98ed32f02ae17542b3f0e0d6577af3f360ee416e63cbb8`;
native RDF log SHA-256
`273909dad09f8d5675a5055840fcc8b2f3df31f2ba7e151d1031819965950039`.
The 25 unchanged prior qualified objects were verified byte-identical;
only the syntax, algebra, current base's snapshot stop-fix translation
unit and the updated engine/recovery test translation units were
recompiled with the same Make flags. No timing or production claim.

Focused actual HTTP log SHA-256 `5e184e6e7d05db9201ded8da23dce56816c8e23e7eb98d057844010b71142ce1`.
