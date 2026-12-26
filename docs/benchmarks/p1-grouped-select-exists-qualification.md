# Restricted grouped SELECT EXISTS projection

Source candidate based on `5986da50d9cf0bf97d22d7bbe4bd7a3dccb9d334`. This is
a local correctness qualification, not full grouped-projection support, a
performance result, hosted CI result, or production certification.

The supported profile is grouped/aggregate SELECT projection with
EXISTS/NOT EXISTS witnesses limited to plain triple patterns and GRAPH
blocks. Pattern variables must be a grouping key (including a GROUP BY
alias) or a preceding SELECT alias; ground RDF constants and empty patterns
are allowed. Existing grouped aggregate finalization, HAVING, VALUES join,
projection extension, distinct/sort/slice and the existing graph-aware
expression executor are unchanged. Trailing VALUES in this profile may
only constrain/fill existing group keys. Witness-local variables and
non-grouped member variables, self or later aliases, paths, filters,
anonymous patterns and other graph algebra remain excluded. Aggregate
argument, GROUP BY and grouped ORDER BY EXISTS support is unchanged
(unsupported). HAVING EXISTS retains its earlier broader group-pattern
profile. Non-grouped SELECT projection and direct ORDER BY support are
unchanged.

The scope checker is shared by parsing and algebra dispatch, including
programmatically constructed Query objects. No new query evaluator,
graph-view reuse or graph-scope classifier is introduced; the existing
projection expression guard retains the full visible dataset fallback and
explicit graph-bound credential restrictions. Existing nested cursor
budgeting, cancellation, EXPLAIN and touched-CRC paths apply.

## Why the narrow scope

The [SPARQL 1.1 algebra translation](https://www.w3.org/TR/sparql11-query/#sparqlAlgebra)
§18.2.4 processes grouping, aggregates, HAVING, final VALUES, then SELECT
extension pairs sequentially; §18.2.4.4 notes the variables visible after
grouping, including that variables appearing only in EXISTS do not become
visible projection variables. The [aggregate projection restrictions](https://www.w3.org/TR/sparql11-query/#aggregateRestrictions)
and graph-pattern-local variables require care, so this change does not claim
general grouped projection semantics.

Pinned Jena TDB2 5.4.0 preliminary queries rejected a witness-local
variable, including
`SELECT ?s (COUNT(*) AS ?n) (EXISTS { ?s <urn:q> ?w } AS ?f) WHERE { ?s <urn:p> ?v } GROUP BY ?s ORDER BY ?s`
(exit 2, non-group-key `?w`), and a non-group-key trailing VALUES
projection `?k` (exit 2). A witness referring to the preceding COUNT alias
`?n` was accepted and exactly typed. The concrete [reference-scope
preflight](p1-grouped-select-exists-reference-scope.txt.gz) is retained as
a deterministic gzip archive (uncompressed SHA-256 `f17472432ae29fa2a79155fec22229efaeb3daad3af9deea75444743c2009`).
Those rejected shapes were not converted into accepted implementation cases;
this deliberately conservative scope is an implementation boundary, not a
claim that every excluded expression violates the specification.

## Exact accepted-scope fixtures

`tests/grouped_select_exists_semantics.py` independently specifies 23
typed exact ordered results for group keys, positive and negative witnesses,
aggregate expressions and earlier aggregate/ordinary aliases, HAVING and
HAVING EXISTS, trailing group-key duplicate rows and distinct/slice,
unbound key, implicit/empty groups, key alias, expression error, short
circuit, explicit or missing named graph, root-active and named/variable
active subqueries, explicit witness control, and grouped variable GRAPH
key. The standalone native RDF regression invokes this suite as well.
All 23 expected cases were exact in each native reader, and all 23 were
exact on pinned Jena TDB2 5.4.0. No accepted-scope reference divergence.

```sh
python3 tests/grouped_select_exists_semantics.py build/triplebit
python3 tests/grouped_select_exists_semantics.py build/triplebit --jena-bin /path/to/apache-jena-5.4.0/bin
```

Final native binary SHA-256
`b4941a940449e53a1e37bcaf19b0b49a9f58e536a97f0c96b5858da97ef1d66d`.
The exact Jena output is retained [here](p1-grouped-select-exists-qualification.txt)
(SHA-256 `03cca23d21632cecef47f744b7bf0583b0b9f7c7f863366c8b35001603e04f2b`).
The final native standalone full RDF suite independently passed, including
all 23 new cases, after linking the final conservative dispatch guard. Actual
managed HTTP tests with and without scope/reuse and graph-bound read
credentials passed the added grouped cases: restricted named dataset,
conservative missing snapshot fallback and no inference of foreign graph
existence or payload.

Full local `make -j2 test` exited 0, including engine (grouped projection
scope rejections, budgets, cancellation and touched CRC vs short-circuit),
receipt, vacuum, managed recovery three rounds/nine interruptions,
contention/admission and bounded rank. The 26 unchanged object files are
byte-identical to the prior qualified same-native-source HAVING build; the
syntax, algebra and engine test translation units were recompiled with the
same Make flags. No speedup is inferred from those functional smoke runs.

## Integrated post-release source qualification

The isolated integration of grouped projection with the checked disk cursor
change and current published documentation was based on public
`314264517bced7cced2521cdabee1330030273e5`. Exact local integrated source
`68b261793fb7273b8bf15c0f9c4391f59ca50e6c` (tree
`58d06acb17dd42aa1f9c3184c2549f470324ffab`) has native binary SHA-256
`a40df749c87cd453d248c59b3a6f2feb9f74b823bd0b05cc820bb1b91157a5ef`.
Only storage/scan.cpp differed in product native source versus the earlier
grouped projection candidate; that unit and the new checked-cursor test
unit were compiled with the exact current Make flags. All 28 other
existing native/test objects remained byte-identical.

- `make -j2 all test` exited 0 (including grouped projection, checked
  cursor interior and recovery three rounds/nine interruptions); full log
  SHA-256 `3c07da936c2da1e1cab1540b50dfb595d12cd4edb00ee9bfa7e35334cc338e5b`.
- Standalone native RDF regression exited 0; log SHA-256
  `26596722f6cceeec2887851e4e934934701701a599736bb6be625a3ef89aa15d`.
- All 23 focused independent cases matched eager and disk native readers
  and Jena 5.4.0 on that exact integrated binary; exit 0. The output
  SHA-256 `03cca23d21632cecef47f744b7bf0583b0b9f7c7f863366c8b35001603e04f2b`
  is identical to the retained focused qualification output above.
- Actual loopback `scoped_exists_reads` with reuse off/on and
  `api_bound_graph_query` exited 0 on the integrated binary and service
  source; log SHA-256 `f7aed79dda391fd636977fbe97ce9a4f73abd590edf7a2975560bf5d00bae639`.
  These are focused HTTP checks, not a new full hosted HTTP suite.

No performance measurement, package or release is claimed for this
post-v0.14.0 source change.
