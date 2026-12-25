# Correlated ORDER BY EXISTS / NOT EXISTS qualification

Scope: non-grouped, non-aggregate SELECT order keys with correlated EXISTS and NOT EXISTS, including nested scalar expressions. Useful for sorting missing relationships first without projecting a helper column, e.g. `ORDER BY IF(EXISTS { ?order <urn:shipment> ?witness },1,0) ?order LIMIT 20`. Use an explicit tie key. No performance claim.

Source base `dd36230955a28f5d982385473848d65546c47aef`; prior native `bd8935ef2ef6497bb25b76026a5511f37d0a906a37300c839dfa7b723a10ab75`. Candidate `49c6097dad4ddc7b21e24f677a6724e3cba932a0d544c8c2268d826042d565e5` rebuilt syntax.cpp and algebra.cpp with the existing O2/C++20 Make flags; all other reused native objects compared byte-identical. No graph-selection optimizer, storage, auth or network source changes.

## Exact semantics

The parsed sort key uses the same hidden-variable scope, active graph and correlated evaluation as the existing non-aggregate SELECT projection. Each key evaluates once per candidate solution after trailing VALUES and projection extension; comparison uses the encoded RDF keys, without re-running existence probes. Existing sort/top-K, distinct, offset/limit, expression error and tie behavior remain. Inner cursor reservations are included at top-level and in subqueries using the same bounded workspace, and order expressions contribute exists/not-exists explain operators. Grouped/aggregate projection and ordering, aggregate arguments, GROUP/HAVING and direct EXISTS order keys in non-SELECT forms remain rejected. Programmatically constructed pattern-bearing ORDER expressions must retain an explicit Query::Group to avoid dropping a named graph via a basic-plan shortcut; parsed SELECT already does. No scope classifier widens its graph set; complex sort expressions take the existing conservative fallback. The graph-bound credential still receives only its one selected physical Store, not a named catalog.

## Ordered reference fixture

Fictional graph: default has p rows a,b,c; q witnesses a (two) and c (one); named g has p rows a,b; q witness b only. The reference test checks explicit expected row **sequences** in native eager and disk 1 MiB readers, not a sorted result bag. Where outer subquery results are multisets, LIMIT gives a single row before returning. For Jena use the already checksum-pinned local Apache Jena TDB2 5.4.0 distribution, archive SHA `290a0128f01eb4a237c925afb119f9cabb5fe53e657568aa286ad10caf0eff84`. No downloads or actual user data.

[Independent test](../../tests/order_exists_semantics.py) yields **18 exact ordered cases in each native reader, 16 exact Jena results and two explicit Jena divergences**. These cover numeric IF, direct ASC/DESC EXISTS/NOT EXISTS, duplicate/unbound solutions, nonprojected secondary order key, DISTINCT+OFFSET/LIMIT, trailing VALUES, SELECT * hidden locals, short circuit, nested witness, subquery, root active graph vs explicit named graph, absent graph, explicit/variable named-active subquery and BIND/projection/explicit named controls. Jena boolean control also requires exact datatype and canonical lexical value. The fixture is called from the existing RDF semantics runner, without a CI workflow change.

### Pinned Jena discrepancy: named-active subquery + direct ORDER/LIMIT

For `SELECT ?s { GRAPH <urn:g> { { SELECT ?s { ?s <urn:p> <urn:o> } ORDER BY DESC(EXISTS { ?s <urn:q> ?local }) ?s LIMIT 1 } } }`, native returns b in both readers, while Jena 5.4.0 returned a. Same behavior for variable GRAPH. Independent result b follows the visible graph: only b has a q witness there. [SPARQL 1.1 §18.6](https://www.w3.org/TR/sparql11-query/#sparqlAlgebraEval) defines dataset evaluation with an active graph, evaluates the inner pattern of GRAPH against the selected named graph, evaluates correlated EXISTS on the active graph, and applies OrderBy then Slice to the inner solution sequence. [§15.1](https://www.w3.org/TR/sparql11-query/#modOrderBy) specifies expression sorting; a numeric IF condition also offers an explicit priority. Existing boolean ordering has false before true (descending reverses it). The expected active graph is independently specified, not inferred from candidate output.

[Raw reference-control output](p1-order-exists-jena-active.jsonl) records:

| Case | Native | Jena 5.4.0 |
|---|---|---|
| Graph g, direct order LIMIT 1 | b | a |
| Variable GRAPH, direct order LIMIT 1 | b | a |
| Explicit GRAPH g inside witness | b | b |
| BIND witness then alias order LIMIT 1 | b | b |
| SELECT projected witness then alias order LIMIT 1 | b,true | b,true |
| Direct order without LIMIT (diagnostic outer sequence, not an outer-order guarantee) | b,a observed | b,a observed |

This isolates a difference in the pinned reference's named-active direct sort/limit path; it is not a general Jena correctness claim. The test explicitly verifies exact a if either of these two named discrepancies occurs, still requires independent exact b for both native readers, and requires strict reference equality for every other case. No silent comparator relaxation and no change to native semantics to match the discrepancy.

## Other gates

- Native engine tests cover exact ordering, profile existence count (three tested candidate rows, two true), explain including nested order operators, scope, negative grouped/aggregate/other-form syntax, programmatic rejection, cancellation, bounded root/subquery cursor reservations and CRC rejection for accessed inner data versus short-circuit skips. Full `make -j2 test` exit0: receipt leaves, prepared vacuum, complete engine suite, repeated managed recovery (3 rounds/9 interruptions), both existing contention smoke profiles (exact verification), embedded admission and personalized rank all pass. Full log SHA `fbd440b91939889f07a3fbcaf1b49594b77a7832b7b3304a6f6f7fe2666abd86`; extracted exact new fixture also exit0, SHA `c78b26a4e4ab2a2f7e6688fc4ae06f242d15806fd5115728806e59f34dc01d1d`. Existing full native regression suite exercises ordinary spill sort. No timing comparison is claimed.
- Focused HTTP `scoped_exists_reads` with and without graph reuse and `api_bound_graph_query` passed (exit0). Ordered named witness vs root graph, explicit selectors including excluding witness graph, fallback on withheld unrelated component, immutable HEAD, graph-bound token hiding foreign witness through ordering; prior existing update rollback, scope/timeout and version checks unchanged.
- Existing RDF semantics runner, eager/disk (without Jena), exit0 including this new fixture. Jena focused 18-case version-gated run exit0 with two explicit known differences (log SHA `bf6c5a638dc0f61de2ff603cbcf735c3540d4246649dd4987a06c4e49d7459ed`); HTTP focused log SHA `18ce21c61dd147e6058ad882865b564232b569e49e7f770d2f621f19add5cc1a`, native full RDF semantics log SHA `e1993a032f7e1e8375d1c3dfefdcc86fdac91074f67f5b0df51a3773a035cbb0`. This is a local qualification, not a full new hosted W3C manifest/CI or release claim. Pinned W3C fixture directory is not in this isolated environment and was not downloaded.

## Initial fixture failures preserved

The initial test engine compile used a std::string where its assertion helper needs const char*, corrected only in test code (private original log SHA `afe117b3929cbd8875e95ba0579e3012619280d78120886aa3df34147996d8d9`). A later native run stopped at the BIND test's formerly required rejection of direct ORDER EXISTS; removed this obsolete negative case and retained all other exclusions (original private log SHA `8703357e9bfa7f04e1d810f240f0bc31083ebc7cd23bc3026bdaecf84cad4f5f`). A subsequent full native run reached the new programmatic invalid-query checks, which correctly raised std::invalid_argument while the assertion helper defaulted to std::runtime_error; corrected the two fixture exception types (original full log SHA `ff20009213cb68b3e18fb3aef52fa5d8808a70b5da559d7348d494dccfac863d`). First Jena run failed at named-active subquery after 13 exact cases (private original SHA `92b37462cd4e76902f77b25de06d2b60de29d7f7460e256cdeda135f6bef32d5`); raw controls linked above, SHA `91320bc477deb61aae1d887d160fc0a98d67015065aec52b533c4b9bc0ef1b90`. First focused HTTP run successfully qualified both managed scope modes but the new graph-bound fixture projected a caller-supplied protected graph IRI, correctly triggering the test's metadata guard (private original SHA `9b4f865dc1a6ad37661ba04572a52e0a0894eb16eb93372ca4a6f6918745f450`); changed the fixture to opaque output labels so foreign witness can change only row order. No authorization guard or product change in response to any of those test setup failures.

## Integrated three-SDK acceptance

The native candidate was then integrated onto `3ae7592`, which already
contains the independently qualified Python, Java and Node credential-bound
query clients. Their language-specific source files remained unchanged.
Focused Java (15 actual package invocations) and Node HTTP/verified HTTPS
v4 tests reran with the exact new native binary and passed. The portable
[combined test](../../tests/bound_order_exists_cross_sdk.py) and
[Java fixture](../../sdk/java/src/test/fixtures/InstalledBoundOrderExistsEvidence.java)
exercise two explicitly expected ORDER EXISTS result sequences through
native CLI, Python, Node and Java over verified TLS: a witness in the
authorized graph determines the order, and a witness available only in
the foreign graph cannot affect it. Both return identical lexical TSV
in every client, and the managed graph files are byte-identical after
the service closes. The Java JAR remained
`f1fb4976e57121a4ee1f5faf264e1f8d3ccc431b0c29255560ab488f84c9f5b5`
from JDK 21 source/target17 local qualification. This is not an actual
hosted Java 17, macOS or published package test.

The [focused cross-SDK log](p1-order-exists-cross-sdk.log.gz) (local
checkout prefixes redacted) has gzip SHA-256
`18ea971a88b21a1d46941979cba5de6e3f888a08892366faad1139529dad8316`,
decoded SHA-256
`58bdceb69b4d8e55fa96455dc943c26e70c10818520ddb7fcd073d5214677d1b`.
To reproduce with the validated Java client classpath, Node and Python:

```sh
python3 tests/bound_order_exists_cross_sdk.py "$NATIVE" "$JAVA_CLASSPATH"
```

The first integrated full HTTP run reached `scoped_ordered_disk_reads`
and stopped because the earlier fixture still required rejection of a
now-supported direct ORDER EXISTS expression. Original log SHA-256
`189e695679815274775d8ff9330a124d02d262d4e39be711986b9196d56003c0`.
The test-only correction explicitly requires correct b,c,d page order
when its witness graph exists; when that required graph is withheld,
both scoped and unscoped readers must refuse. It retains the grouped
ORDER EXISTS rejection and fixed version fences. Both scoped/reuse
modes passed the corrected dedicated test, with no engine changes.
Final full combined HTTP and SDK regression with the exact new native executable completed with exit 0, including the new Python bound-query suite and existing TLS/receipt/scope controls. Full local log SHA-256 `a1318c0d8f6b6f8564960fafad02a1808765146f72e52d2eda3580aec3692445`.
