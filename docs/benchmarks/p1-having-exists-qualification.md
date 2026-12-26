# Grouped SELECT HAVING correlated EXISTS

Source-only candidate based on `4b7f88dbe75af122e3491b1eb15a2daa6ca31e60`.
This is a correctness qualification, not a latency benchmark or deployment
claim.

The supported scope is HAVING in explicit grouped or aggregate SELECT:
correlated EXISTS and NOT EXISTS may be whole constraints or part of existing
supported expressions, including conjunction with ordinary aggregate calls.
The existing grouping path finalizes hidden aggregate values before HAVING,
then evaluates the witness against that group binding and the query's active
graph. It does not inject arbitrary member-row variables, trailing VALUES or
projection aliases into the group. This follows the [SPARQL 1.1 algebra
translation](https://www.w3.org/TR/sparql11-query/#sparqlAlgebra) (§18.2.4)
and [EXISTS](https://www.w3.org/TR/sparql11-query/#exists) active-graph semantics.
No new aggregate argument, GROUP BY expression, grouped projection/order,
non-grouped HAVING or non-SELECT HAVING EXISTS support is implied.

The existing graph-aware expression evaluator supplies short-circuiting,
budgeted correlation, cancellation and touched record validation. HAVING
witness cursors are accounted for in top-level and nested-query reservations,
and its exists/not-exists patterns appear in EXPLAIN. The existing managed
graph scope classifiers still refuse to narrowly infer the scope of HAVING
queries; explicit dataset selection and graph-bound read credentials continue
to restrict what can be observed.

## Independent exact fixtures

`tests/having_exists_semantics.py` specifies 20 independent exact result
sequences including group-key positive/negative witnesses, hidden aggregate
thresholds, separate constraints, short circuit, dropped member-local
variables, duplicate/unbound group keys, explicit/implicit/empty grouping,
key aliases, nested witnesses, slice, missing/explicit named graph and
constant/variable named-active subqueries. All 20 matched eager and disk
native queries with typed integers and explicit unbound fields; the same
20 also matched Jena TDB2 5.4.0 (no divergence).

Reproduce with the already installed artifacts:

```sh
python3 tests/having_exists_semantics.py build/triplebit
python3 tests/having_exists_semantics.py build/triplebit --jena-bin /path/to/apache-jena-5.4.0/bin
```

The existing `rdf_semantics.py` test also calls this suite on the native
and optional reference binaries. The native C++ regression independently
checks exact grouped rows, profile counters and explain, constrained nested
cursor budgets, cancellation and CRC failure vs unvisited short-circuit
branch, and explicitly rejects excluded contexts. Focused actual HTTP
regressions in `scoped_exists_reads` (reuse off/on) and
`api_bound_graph_query` test named and root-active witnesses,
explicit catalog restriction, conservative fallback when a required graph
snapshot is withheld, and graph-bound credentials unable to infer foreign
graph existence or values from a HAVING result.

## Observed local gates

Native SHA-256
`f97d192b4ffc917b96c36e359645f3dec89e4ef636a244c4c67ede92746e9274`.
The 26 unchanged object files match those previously qualified against the
same native source; the two changed product translation units and engine
test translation unit were recompiled with the same Make flags. The full
`make -j2 test` native suite exited 0 (including engine, vacuum, receipt,
managed recovery three rounds/nine interruptions, contention and embedded
admission/rank). The existing standalone native RDF semantics suite and
focused actual HTTP scope/auth tests also exited 0. The independent
[Jena/CLI test output](p1-having-exists-qualification.txt) is retained as
observed, SHA-256
`1c24752d704373ddeb3bceac91ecc3d2b6a2f81dfb9c1e7d727581ef0f7cc00d`.

This is local source qualification only, not a released-artifact certification,
full SPARQL conformance claim, or hosted CI result.
