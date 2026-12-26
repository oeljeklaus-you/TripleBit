# Restricted conditional aggregate EXISTS/NOT EXISTS

Unreleased source candidate based on public
`2d947568688fd55358180a0c4aa34e38f3fa4e4d`. This is a correctness
qualification, not a performance measurement, hosted CI, full SPARQL
conformance, released package or production claim.

## Intended scope and execution

The [SPARQL 1.1 aggregate algebra](https://www.w3.org/TR/sparql11-query/#sparqlAlgebra)
(§18.5.1) evaluates each aggregate expression on the original member
solutions and then applies the set function to the resulting values.
EXISTS depends on the current solution and active graph; it is not a
post-group boolean on an arbitrary representative member.

The new narrow profile supports SELECT-level non-DISTINCT COUNT and SUM
of `IF(EXISTS { ... }, term, term)` or IF with NOT EXISTS. Witnesses are
plain triples/GRAPH blocks; branches are terms (RDF constants, input
variables, or group alias bindings). Other conditional expression forms,
graph-bearing DISTINCT aggregate arguments, direct COUNT(EXISTS),
arbitrary witness algebra, other function/aggregate arguments and GROUP BY
EXISTS remain outside scope. Local witness variables are allowed in this
pre-group context, unlike the restricted post-group projection/order
witness profiles. Existing SELECT/HAVING/ORDER aggregate finalization is
unchanged.

Eager and implicit grouping paths evaluate qualifying witnesses using the
existing graph-aware expression evaluator on each complete input solution.
Explicit disk grouping evaluates before serializing the shortened group
sort row, so bindings used solely in a witness and the original blank
scope are not lost. Each typed optional result is a length-encoded field
in a separate fixed-count prefix immediately after the existing key,
never inserted into the ordinary Binding domain. Empty fields represent
unbound/error values (serialized RDF terms are nonempty). Sorted replay
feeds those values to the existing accumulator. Ordinary companions,
including COUNT(DISTINCT *), retain their original solution identity,
multiplicity and error behavior. Packed/batched/count-metadata/ID-count
group shortcuts do not consume these graph arguments. No existing shortcut
changes for ordinary queries. Native parser and programmatic algebra guards
check the same narrow shape. Nested cursor reservations, EXPLAIN,
cancellation and graph/touched CRC checks remain; conservative graph scope
fallback and explicit selector/credential restrictions are unchanged.

## Independent accepted-fixture oracle and inherited SUM limit

`tests/conditional_aggregate_exists_semantics.py` contains 25 fixed
typed independent result cases: explicit and implicit groups, witness-only
bindings and local variables, positive and negative witnesses, duplicate
inputs, multiple witnesses, two qualifying aggregate fields and ordinary
DISTINCT companions, empty input/unbound and wrong numeric types, group
alias, HAVING and ORDER aggregate references, active/named/variable graph
scope and separate blank identities. An explicit BIND group-alias rewrite
is included as an independent control. A native C++ fixture additionally
forces disk group and DISTINCT spill, using 2,400 synthetic items and
repeated VALUES inputs, requiring 7,200 witnessed input rows and the
exact per-group aggregate bags, plus bounded cursor/CRC/cancellation
and profile/EXPLAIN checks. These are synthetic correctness tests.

**Subsequent follow-up:** [SUM expression-error qualification](p1-sum-expression-errors.md)
repairs the two historical inherited SUM differences below for ordinary,
DISTINCT and supported conditional SUM. The original observed results and
the unrelated grouped alias reference divergence are retained.

During the first strict Jena 5.4.0 comparison, 11 cases matched before
SUM of a selected unbound branch differed: the existing native SUM
accumulator skips unbound expression values and produced integer zero;
Jena left the aggregate unbound. The [raw independent baseline diagnostic](p1-conditional-aggregate-exists-sum-diagnostic.txt)
(SHA-256 `8d766b154ddbac09ee40e3f12d8d79412c602c481421e70646ad499d172c20bb`)
compares prior native
`a7b3a51290fa8f90dfa2184d7ce21dd4763087143a2cea03c205ab83099ded70`,
candidate and Jena 5.4.0. Both native binaries return integer0 for
ordinary SUM(?missing) and the BIND(IF(EXISTS, ?missing, 0)) workaround,
versus Jena unbound; ordinary SUM on values {1, UNDEF} likewise returns
integer1 vs Jena unbound. The new conditional aggregate path has the
same inherited result on those input bags. The separate empty-input
case (no members) returns integer0 on candidate and Jena. An actual
invalid numeric term in SUM yields unbound in both; COUNT skips
unbound expression results as before. This change does not silently modify
the global SUM error policy or special-case conditional SUM. The inherited
SUM expression-error deviation is explicit, not a claim of full standard
semantics or reference parity. Its full error policy is a separate issue.
The [first strict failed reference output](p1-conditional-aggregate-exists-jena-initial-failure.txt)
is retained, with only the machine-local repository prefix replaced
(original SHA-256 `c384d6cca86fc8200419a130827f0d6a93d7e4c93a479d29796e3774bbb64152`;
retained SHA-256 `116d3a89d0a4e30f5d6321915876fbcbb3a6bbe0d505eb7d48e9c17f17b79206`).

The second reference run, after recording both inherited SUM error-policy
differences, hit a separate alias difference: Jena 5.4.0 evaluated
`GROUP BY (?line AS ?k)` with the conditional aggregate witness
referencing ?k as counts 1,1,1,1, whereas the independently derived
native output is 1,0,1,0. The [SPARQL GROUP BY definition, §11.2](https://www.w3.org/TR/sparql11-query/#groupby)
treats that alias form as equivalent to BIND before the grouping key.
The exact equivalent explicit BIND query produces 1,0,1,0 on native
and Jena; the fixture has positive witnesses only for l1 and l3.
[Raw explicit control and remaining named/blank references](p1-conditional-aggregate-exists-reference-controls.txt)
SHA-256 `ed8758626f2f57702f57c95188ecd1497a5efc09954feb24d4ead7f15139c3f7`.
The [second strict alias failure](p1-conditional-aggregate-exists-jena-alias-failure.txt)
is retained with the same repository-prefix normalization (original
SHA-256 `f66e30e7c702a6eae5fb6f4af92f00aa6c7c17329ff7a471dc573179e16fef33`;
retained SHA-256 `45cd96c76c5c13c1f1eeb22c540e33f0c31a8f727b066fac42084460d9ac5d81`).
Only the exact pinned reference outcomes are recognized; no native
expectation has been relaxed.

```sh
python3 tests/conditional_aggregate_exists_semantics.py build/triplebit
python3 tests/conditional_aggregate_exists_semantics.py build/triplebit --jena-bin /path/to/apache-jena-5.4.0/bin
```

## Observed local gates

Native binary SHA-256
`19177684dbccb6e51121b7889605a454094ee20d867a4fb16c3ad3fedaf91e8d`.
The final [qualified reference output](p1-conditional-aggregate-exists-qualification.txt)
records 25/25 expected native cases in both readers, 22/25 exact Jena
5.4.0 comparisons and three separately documented reference differences
(two inherited SUM error-policy differences and one grouped-alias
shorthand difference, with explicit BIND control exact). Its SHA-256 is
`c1b405021364e07a099839f32520005eb950749ac8ee20a94febe8c38dd5f06e`.
All native and reference assertions use exact typed result rows.

Local `make -j2 test` exited 0, including the forced grouping and DISTINCT
spill fixture (7,200 witness evaluations, 2,400 witnesses matched, exact
per-group conditional sums 1,200 and distinct solution counts 2,400),
CRC/cursor-budget/cancellation/EXPLAIN checks and all existing
checkpoint/recovery/checked-cursor/receipt/vacuum/admission/rank tests.
Full native log SHA-256
`0fed6e3df01ccfc0637f40ead5e70c7c2d80ce272ec9ffb5890abbedae57fdcd`.
Full native RDF semantics exit0, log SHA-256
`b848a6f5b37c520a9c8872919f05594d7c9736f799f9384f5be3f1f036bbd39f`.
Actual managed HTTP `scoped_exists_reads` with reuse off/on
and `api_bound_graph_query` exit0, testing cross-graph exclusions,
explicit selectors, fail-closed graph snapshot fallback and graph-bound
credential scope through aggregate results. Focused HTTP log SHA-256
`6e4277a987fd2ee80074fb47e64b9797e32d8c02ccecff536697745df1efb1ae`.
All 27 unaffected prior native/test object files remained byte-identical;
syntax, algebra and engine test were rebuilt with the same flags.

## Integrated post-release checkpoint source qualification

The accepted conditional aggregate change was then rebased onto exact
public `e99a854417fc93025eeca766c019e8fa19553e69` containing the separately
qualified buffered checkpoint replay. Integrated candidate source
`2983222e054e47d0dafd873c82b51e7b59fad6b5` tree
`86a49d4cc25346e8976b3660153dd0c395c727b9`. Only storage/snapshot.cpp and
tests/managed_recovery_rounds.cpp differed from the tested conditional
aggregate candidate. Both objects were compiled on the exact checkpoint
source tree `7f5b4ed7584f491eaaba83b0274b87fd5273975f` in the checkpoint
qualification. All 23 snapshot dependency files, all three recovery test
dependency files and the Makefile matched the integrated checkout
byte-for-byte. The actual compiler argument tokens (normalized shell
whitespace, not changed flags) were identical:
`g++ -Iinclude -pthread -Isrc -O2 -std=c++20 -Wall -Wextra -Wpedantic -MMD -MP`.
Imported snapshot object SHA-256
`c10141f5713f14c512914b30ebcacd85418b22b4200d0998f433203421de00a1`
and recovery test object SHA-256
`0427c8a76ca2bdd584985d370619bddf7faa4846f0eada667279a7819eb9add5`
were verified, and all targets relinked with these and the exact conditional
aggregate objects. Object provenance log SHA-256
`b8027cc27916472f0b1cd935f34e7d68a7b6d8922c2b7e6ecd6b5d284108bd88`.

Final integrated native SHA-256
`249ccfa3cc51429b7b7be7f337050e193b241bceb5b6a4088adca6dfbe462f9c`.
Full `make -j2 all test` exited 0, including all conditional aggregate
spill/DISTINCT guards, checked cursor and buffered checkpoint/recovery,
full log SHA-256
`4a09c3d11638d4eb78af449bc02075b171767196098a213c61b1e4ae9c47e63c`;
standalone RDF exact 25 cases per native reader and preceding fixtures
exited 0 with identical log SHA-256
`b848a6f5b37c520a9c8872919f05594d7c9736f799f9384f5be3f1f036bbd39f`.
Final focused Jena qualification ran again on the exact integrated binary:
native all 25 exact on both readers; Jena 22 exact plus the same three
documented differences, including the explicit group-alias BIND control.
Exit 0, raw output SHA-256
`c1b405021364e07a099839f32520005eb950749ac8ee20a94febe8c38dd5f06e`,
identical to the original qualification above.
Actual focused loopback scoped reads with reuse off/on and bound-graph credentials exited 0 on the final binary and current service. HTTP log SHA-256 `7cfd0a7a95b2a7cfd37df6b6517f0586b55b81001d237cc55bbe250d2c872bb5`. No new timing, hosted CI or release claim.
