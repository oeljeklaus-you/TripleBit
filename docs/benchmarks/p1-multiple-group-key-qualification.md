# P1 — independent multi-axis GROUP BY EXISTS

Scoped single-node SPARQL compatibility qualification; not full SPARQL
conformance, package acceptance, or a performance benchmark.

## Query scope

The previous direct aliased GROUP BY witness supported one expression.
The new profile permits one to four independent EXISTS/NOT EXISTS grouping
expressions alongside ordinary variable keys. Each witness sees the complete
original WHERE solution and active graph (or its own fixed-IRI GRAPH block),
not any sibling key's alias or solution. Only its typed boolean is extended
onto the input row before grouping. All key aliases must be distinct and fresh,
and none may occur inside any witness. Nonempty plain triple/fixed GRAPH
patterns remain the only supported witness bodies; arbitrary scalar mixtures,
dependent sibling aliases, other graph algebra, and unaliased or nested
witness expressions are still rejected by this profile.

A supplier's shipment and invoice status can be grouped together without
joining their separate proof variables:

    SELECT ?supplier ?sent ?billed (COUNT(*) AS ?orders)
    WHERE { ?order <urn:supplier> ?supplier }
    GROUP BY ?supplier
      (EXISTS { GRAPH <urn:shipping> { ?order <urn:shipment> ?local } } AS ?sent)
      (EXISTS { GRAPH <urn:billing> { ?order <urn:invoice> ?local } } AS ?billed)

[SPARQL 1.1 Query §11.2](https://www.w3.org/TR/sparql11-query/#groupby)
describes equivalence to preceding BIND assignments and grouping on their
aliases. The checked evaluator, cursor reserve, typed group keys, grouping
and DISTINCT/replay paths are reused; no layout, persistent format, or
parallel optimizer change accompanies this feature.

## Exact local qualification

Runtime/test source 4cde268522a5294fb221e6187b23919db650db72, parent
31243234aa9ca11dcb840e741710fb38664810bc. Fresh local GCC build, 22 core/CLI
objects plus eight native test objects. CLI SHA-256:
dbdf1bed3f8c2ab46fb4be3c3d87584a9673d707dedbd3fb35552c712cd52907.

- 14 exact ordered typed cases in native eager, native disk, managed HTTP
  eager, managed HTTP disk and independent Jena TDB2 5.4.0. All 28 HTTP
  requests returned 200 and the complete expected typed result bags.
  No new reference discrepancy in these cases. Direct, pre-BIND equivalent
  and reverse key order agree. Cases include four axes, NOT EXISTS, ordinary
  grouping keys, explicit empty input, independent local proof variables,
  duplicate input, UNDEF, named graph decoys, graph-local blanks, active
  named subqueries, post-group HAVING/SELECT/ORDER witnesses and an arithmetic
  conditional aggregate companion.
- On the small invented two-axis fixture, separate shipment and invoice
  graphs contain different proof values. The six input rows include a
  duplicated order and an unbound order. Expected typed group values:

| Sent | Billed | Count(*) | Count(order) | Count(DISTINCT *) | Sum(qty) |
| --- | --- | ---: | ---: | ---: | ---: |
| false | false | 1 | 1 | 1 | 5 |
| false | true | 1 | 1 | 1 | 4 |
| true | false | 1 | 1 | 1 | 3 |
| true | true | 3 | 2 | 2 | 10 |

The unbound order can match each witness independently. A coincident inner
variable name imposes no artificial join across those witnesses.

- Exact 256 KiB disk-workspace spill test over 6,600 fictional order IDs,
  each expanded by three VALUES occurrences, with two group witnesses:
  39,600 logical checks / 34,002 matches; 184 external grouping runs, 264
  DISTINCT runs, 20 SUM replay runs; tracked peak workspace 62,772 bytes.
  All 1,601 output groups agree with explicit expected typed rows, eager
  evaluation and the BIND equivalent (including distinct domain and sum).
  These are correctness counters, not latency. No assertion that total
  process RSS is bounded by the tracked workspace.
- Native tests reject fifth keys, duplicate/WHERE/aggregate/group collisions,
  self/sibling dependencies, mixed scalar expressions and unsupported graph
  algebra. The manually constructed malformed AST tests check shape and scope.
  A checked CRC error in the second witness is propagated before grouped
  output; a too-wide second witness is rejected by the cursor workspace guard.
  Pre-cancellation emits no row and output cancellation stops after one row.
- Full nine native and eleven functional gates passed locally, including
  the full RDF suite, earlier single GROUP witness tests, conditional
  aggregate arithmetic, HAVING, grouped SELECT/ORDER, SUM errors, zero-length
  native/HTTP and dataset CLI. Separate hosted CI remains needed.
