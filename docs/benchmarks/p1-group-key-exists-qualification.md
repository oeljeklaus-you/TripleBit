# Restricted aliased GROUP BY EXISTS qualification

Post-v0.14.0 source qualification (not a feature of the v0.14.0 downloads,
not full SPARQL 1.1 conformance and not a performance benchmark).

The accepted profile is one direct `EXISTS { … } AS ?key` or
`NOT EXISTS { … } AS ?key` inside a parenthesized GROUP BY expression
of SELECT, optionally alongside simple variable keys. Witnesses consist
of nonempty plain triple patterns and nonempty fixed IRI GRAPH blocks.
The alias must be fresh, not a WHERE, GROUP, aggregate or SELECT alias,
or a witness local variable. Variable GRAPH, paths, anonymous or empty
patterns, filters, OPTIONAL/UNION/MINUS/subqueries and non-direct, nested
or unaliased graph expressions remain rejected. The parser and native
algebra independently validate this profile, including hand-built ASTs.
Existing graphless group expressions remain unchanged.

Each WHERE solution (including duplicates and unbound variables) is
extended with a typed boolean before grouping. The witness uses the root
active graph, preserves the row's blank scope, and local witness
variables do not enter the solution mapping. Grouping and aggregate
DISTINCT domains are equivalent to the preceding BIND rewrite under the
[W3C GROUP BY rule](https://www.w3.org/TR/sparql11-query/#groupby).
Ordinary grouping keys and disk sort/spill consume the already bound
alias, not a re-evaluated witness. Cursor reservation includes nested
group probes. Managed graph-scoping remains conservative; no authorization
or scope behavior is widened.

## Exact independent qualification

The [CLI/reference fixtures](../../tests/group_key_exists_semantics.py)
use a synthetic three-hop named graph with duplicate paths to one order,
two identical WHERE rows, one unmatched order and one UNDEF order,
optionally bound note values, different default/named graphs, an empty
graph and separate blank-node scopes. COUNT(*), COUNT(?order),
COUNT(DISTINCT *), and COUNT(?note) for `false` are respectively
(1,1,1,1), and for `true` (3,2,2,2); NOT EXISTS swaps the bags.
Both direct GROUP BY and explicit preceding BIND formulations match all
18 ordered typed cases in each native reader and local Apache Jena 5.4.0.
No Jena discrepancy was observed in this fixture.

The C++ native suite adds mixed variable keys, active subqueries,
malformed/unsupported parser and programmatic AST refusal, exact touched
CRC and cursor-budget diagnostics, pre-cancel and cancellation at
external grouping output. It also forces real group and aggregate
DISTINCT spill at 256 KiB: 1600 distinct group variables and one
1200-input hot group, three repeated VALUES rows per input, 8400
pre-group witness checks, 5202 matches, both spill counters strictly
greater than zero, independent exact counts/sums, eager/disk and BIND
rewrite equality. No mid-witness asynchronous-cancellation latency
claim is made.

The initial distinct-spill test used only three rows per group and
failed the actual spill assertion; the recorded CLI profile confirmed
group spill but zero distinct spill at 1 MiB. Rather than weaken the
assertion, the additional hot group forces actual distinct spill.
The product native binary remained unchanged through the fixture-only
correction. Actual managed HTTP tests verify the typed keys, BIND rewrite,
explicit named/default dataset selection and conservative failure when
an unselected graph is deliberately unavailable without an explicit
scope, with scoped read reuse on/off.

Run the independent explicit oracle/reference:

```sh
python3 tests/group_key_exists_semantics.py build/triplebit
python3 tests/group_key_exists_semantics.py build/triplebit --jena-bin /path/to/jena/bin
```

The installed Java SDK fixture also checks typed direct/BIND and explicit
read scopes when run through the packaged SDK gate. The general SDK
query contract is unchanged.

## Local source qualification (functional, not timed)

The isolated native source tree `ffbe2c9a6bf296e3186c6a0b6133c2b360c708c2`
was compiled using dependency-checked objects from the previously qualified
sibling: 27 unchanged library/object dependencies were reused, the parser
and algebra translation units were rebuilt, and the engine test translation
unit was rebuilt. Relinking the unmodified sibling reproduced its exact
binary SHA-256. The candidate executable SHA-256 is
`68cc955205ab476daa4158c9db16a36917a70657a944dda5125b33c1ab33e8f0`.
The native and Python server source did not change during subsequent
test-fixture or documentation corrections.

Executed local gates (all final exit 0):

- Native engine (including the corrected real group and DISTINCT spill
  fixture), receipt, vacuum, recovery, contention admission and phase,
  embedded admission, personalized rank and checked cursor suites.
- Dataset CLI, full RDF semantics and focused 18 native eager/disk cases
  with independent Apache Jena 5.4.0 comparison.
- Full managed HTTP and Python SDK regression, focused explicit dataset
  scope/reuse checks, and full Node SDK regression.
- 28 exact existing zero-length path cases on native memory/disk and
  HTTP memory/disk.
- Actual packaged Java client, typed direct/BIND results and explicit
  managed named scopes including the empty graph (four successful
  requests). Local JDK 21 was compiled targeting Java 17 using available
  dependencies; this is not the canonical Maven or hosted Java 17 gate.

The earlier native fixture failure (no DISTINCT spill) is retained, and
the corrected fixture exercises both spill domains without changing
product source. No execution-time comparison or release-platform
qualification is inferred from these functional tests.
