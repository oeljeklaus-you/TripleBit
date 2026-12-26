# SUM expression-error semantics

Exact base public `9329d88baee112fb5e12a393585ecfbc63a8c41b` (same source
tree `436d1f012a50be8eab313d089ce1b1462a165307` as previously qualified
conditional-aggregate source `0851120`). This is a scoped correctness repair,
not a query-performance or broad SPARQL conformance claim.

SPARQL 1.1 [ListEval and set-function algebra, §18.5.1](https://www.w3.org/TR/sparql11-query/)
retains expression errors for aggregates; COUNT removes them while SUM
does not. A missing variable or another expression error therefore
invalidates the SUM of that group, including SUM(DISTINCT ...).
A group with an actual empty input sequence still has integer zero as SUM;
an explicitly grouped query with no matching input creates no group.

The repair marks only SUM failed on unresolved input:
scalar inputs before DISTINCT serialization, batched machine integer
arithmetic with missing operands, batched term and generic expression
evaluation, and the supported direct conditional witness in immediate or
group-spilled evaluation. Already-queued DISTINCT values can replay but
cannot change a failed accumulator. Pending numeric lanes retain their
existing per-group materialization/clearing; failed numeric aggregation
does not accrue values. Existing COUNT-only metadata/ID/packed paths,
COUNT expression errors, other groups, valid numeric promotion and
other aggregate error policies (including AVG) are unchanged.
Direct DISTINCT conditional EXISTS/SUM remains excluded; its existing
BIND expression plus ordinary SUM(DISTINCT variable) works correctly.
No new query shapes, value types, workspace allowances or spill format.

## Independent exact evidence

Candidate CLI SHA256
`dda94cc4269adb0991daca05b84b28f28829d55b59317027fa01b47b2e984509`,
baseline CLI SHA256
`249ccfa3cc51429b7b7be7f337050e193b241bceb5b6a4088adca6dfbe462f9c`.
Baseline new oracle passes the true-empty implicit/explicit cases, then
fails only-unbound (SUM0 vs required unbound, COUNT results correct).
The independent 31 cases now match native eager, disk, and Jena TDB2
5.4.0 exactly, including early/late 64-lane errors, missing narrow
operands, division and nonnumeric errors, DISTINCT-only and companion
count, optional input, hidden HAVING, COALESCE, valid decimal promotion,
conditional selected/unselected branches and paired BIND rewrite.
Actual managed HTTP JSON returns all 31 exact rows with scope and reuse
off/on (62 requests), preserving committed HEAD. Existing actual HTTP
variable aggregate scope, exclusions and catalog-fence regression
also passes with reuse off/on. The complete standalone native RDF
semantics suite passes. The prior 25-case conditional fixture now has
25/25 exact native answers, 24 Jena exact and the *existing unrelated*
group-alias witness difference only. Two historical SUM deviations
are no longer excepted; original logs remain in the conditional
qualification.

The C++ native tests retain the independent valid wide-integer arithmetic
and float promotion checks, add poisoned lane/group cases, verify
scalar nonbatched numeric profile at 64KiB, spill conditional witness
fields with group/DISTINCT counters, and verify ordinary group DISTINCT
or late poison with both distinct-input and replay-spill phases.

The initial full native test failed at the new combined BIND/group/DISTINCT
fixture because 64KiB workspace is insufficient for that shape. Focused
baseline/candidate probes confirmed both refuse it at 64KiB; at 128KiB
both complete and actually spill (candidate group79, distinct298,
replay71 runs, peak workspace23,054B). Baseline bad group SUM124750;
candidate unbound, bad COUNT DISTINCT499 / COUNT(*)1000; valid group
SUM12372750 / COUNT DISTINCT4500 / COUNT(*)9000 same in both.
The other late-error fixture initially used an illegal input alias
collision, corrected only the output alias. At 64KiB both spill distinct
1250 and replay313 runs; candidate SUM unbound and COUNT DISTINCT5000,
baseline SUM12497500 and same COUNT. No product budget relaxation.
After those fixture-only corrections, the complete native Make regression
passes exit0 (engine, recovery 3 rounds/9 interruptions, admission, rank,
cursor, checkpoint and existing tests). Full-regression measurements,
if any in test logs, are functional smoke only and not timed claims.

Run independently:

```sh
python3 tests/sum_error_semantics.py build/triplebit
python3 tests/sum_error_semantics.py build/triplebit --jena-bin /path/to/apache-jena-5.4.0/bin
PYTHONPATH=python python3 tests/sum_error_http.py build/triplebit
```

The new native and HTTP oracle tests are also registered in CTest. Recorded
raw logs below are local observations, not a hosted CI or release claim.

## Integrated SHACL follow-up gate

Exact combined source `5ec990337252e89d68433528e05df7d2b9d6d3cf`,
tree `4f34fa467148c519b4ba1a998e0161825591a9df`, integrates the SUM
repair on public SHACL source `deb801c3c43213f2cb804381a7e588de306c3674`.
Compared to the independently qualified SUM source, only the SHACL
product translation unit and combined engine test changed. The unchanged
SUM algebra object was reused with exact header/source/build-rule equality;
the SHACL and engine test TUs were recompiled. The SHACL object matched
the previously qualified SHACL object byte-for-byte. Native CLI SHA256
`944aa94367e671f254831d092d806972fa4b3a8e7147cc8a3bb7a0f5b4ceab29`.

Full native Make build and suite exit0. The 31 SUM cases matched native
eager/disk and Jena TDB2 5.4.0 again. The preceding conditional suite
passed 25 native cases, 24 Jena exact with the one previously documented
group alias witness difference. Actual managed HTTP SUM (62 exact JSON
queries), scoped/reused aggregates and operator SHACL validation/authorization/
deadline tests passed. SHACL floating reference also matched Jena's 47
violations and validated graph scope, rollback and 16MiB numeric budget.
No production performance or broad conformance claim.
