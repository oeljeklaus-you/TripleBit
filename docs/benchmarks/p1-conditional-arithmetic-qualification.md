# P1 — conditional COUNT/SUM with bounded arithmetic branches

This is single-node SPARQL compatibility evidence, not a performance test,
release package qualification, or a full SPARQL conformance claim.

## Scope

The previous conditional EXISTS aggregate profile accepted term-only branches.
The unreleased candidate extends COUNT/SUM, optionally DISTINCT, to a direct
IF(EXISTS/NOT EXISTS, branch, branch) where either branch can be a bounded
arithmetic expression with binary addition, subtraction, multiplication or
division. Maximum eight operator levels and sixteen binary operator nodes per
branch. Root witness scope, active graph, typed RDF arithmetic and IF
short-circuiting remain unchanged. Other aggregate kinds, unrelated scalar
functions, nested graph-bearing branch expressions and general witnesses remain
outside this profile.

For a shipment value by supplier, one can now use
SUM(IF(EXISTS { ?order ex:shipment ?shipment },?qty*?unitPrice,0)).
The same execution path evaluates each selected term on the original solution,
then applies the ordinary typed aggregate and spill/replay machinery. In
particular, count skips selected expression errors, sum is unbound on a
selected erroneous or nonnumeric input, and the unselected branch cannot poison
the result. Distinct keys are the resulting RDF terms, not the operands.

Normative references:
[SPARQL 1.1 Query §17.4.1.2 IF](https://www.w3.org/TR/sparql11-query/#func-if),
[§11 Aggregates](https://www.w3.org/TR/sparql11-query/#aggregates),
[§11.2 GROUP BY](https://www.w3.org/TR/sparql11-query/#groupby).

## Exact local evidence

Runtime source e9bd7790e9ebb95b8b26c087e1bf9ec7c4e6cc68, parent
b0a93749f6b622032ae45693315e403ceab57fbf; test source
919e28bc3f954f51f1d15605cdb7df7b45dea6ba. GCC-built native CLI SHA-256
84790d932d9fc7f2764a454ad86843564cfb8a2dbb44be602d33d26acf5982d9.
The test-only successor changed no runtime code.

- New independent fixture: 22 exact typed result cases each in native eager,
  native disk, HTTP managed eager and HTTP managed disk. Jena TDB2 5.4.0
  independently matches 21 cases; one direct group-alias case diverges as
  described below. All 44 managed HTTP requests returned 200 and exact results.
- The fictional shipment fixture includes duplicate source solutions, multiple
  witnesses for one order, two different operand pairs yielding the same exact
  typed result, a cross-graph decoy and two supplier groups. For the first
  group, computed amounts 6, 6, 6, 0, 8 yield sum 26, distinct sum 14, count 5
  and distinct count 3, with original COUNT(DISTINCT *) equal to 4. The
  second group yields sum 10, distinct sum 10, count 2, distinct count 2
  and original domain 2. Direct and explicit BIND arithmetic agree.
- Exact integer and decimal arithmetic, NOT EXISTS, graph scope, lexical
  identity, selected UNDEF/type/division errors, unselected erroneous
  branches, implicit and explicit empty input, hidden HAVING/ORDER aggregates,
  and original RDF term DISTINCT controls. No floating-point precision or
  cross-engine performance claim.
- The native engine suite ran the two qualifying conditional aggregates over
  10,000 input rows, with a 256 KiB disk workspace: 45 real grouping runs,
  75 distinct runs, 18 replay runs, 20,000 logical EXISTS checks and 4 matches;
  peak tracked workspace 66,550 bytes. Results were exact against eager and
  explicit expected groups: erroneous group's sum unbound / distinct
  count 499 / total rows 1,000; good group sum 24,745,500 / distinct count
  4,500 / total rows 9,000. Strict malformed AST, operator/depth limits,
  cooperative cancellation, and checked CRC rejection before output also pass.
- Nine native and eleven functional gates passed, including original
  conditional aggregate and DISTINCT profiles, grouped SELECT/ORDER/HAVING,
  zero-length path native+HTTP, SUM errors and dataset CLI. The two prior
  conditional aggregate Jena suites were re-run: 25 native exact with 24
  Jena matches and its previously documented GROUP alias witness discrepancy;
  18 DISTINCT native/Jena exact. This is not a hosted CI, package, or
  deployment certification.

## One explicit reference divergence

Jena 5.4.0 evaluates the following direct group alias case with the projected
group keys 2 and 3 but leaves both aggregate results unbound:

    SELECT ?k (SUM(IF(EXISTS {},?k*2,0)) AS ?s)
    { VALUES ?v { 1 2 } } GROUP BY (?v+1 AS ?k) ORDER BY ?k

TripleBit returns (2,4) and (3,6) in all four tested native/HTTP modes.
SPARQL 1.1 §11.2 defines an aliased GROUP BY expression as equivalent to
a preceding BIND followed by grouping on the alias. The explicit rewrite
using BIND(?v+1 AS ?k) inside WHERE and GROUP BY ?k returns the expected
typed result in TripleBit and Jena alike. The reference test records the
specific direct Jena discrepancy and independently requires exact rewritten
results, not a blanket Jena parity claim or a changed standard.
