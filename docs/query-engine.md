# Query engine

The parser builds typed RDF/SPARQL syntax independently of physical IDs.
A graph cursor uses bound terms and endpoint indexes to restrict the scan.
The basic-pattern planner considers cardinality estimates, starting order,
selective semi-join reduction, merge eligibility and indexed probes.
[EXPLAIN and PROFILE](query-language.md#query-plans-and-profiles) expose
the current planning/measurement boundary. Managed graphs have dedicated
commands, with [managed statistics and query controls](command-surface.md)
and the same RDF semantics.

The [algebra executor](../src/query/algebra.cpp) implements OPTIONAL, UNION,
MINUS, FILTER, subqueries, aggregation, property paths and result shaping.
Selected bounded paths spill sorts, groups or distinct sets. The execution
baseline is serial; eligible operations may use the shared worker pool
without changing result bags. Query budget and response limit are separate.
The [conformance inventory](sparql-conformance.md) identifies tested W3C
manifests and exclusions. [JOIN measurements](benchmarks.md#comparing-join-algorithms)
do not imply the physical planning algorithm is identical to the paper.
