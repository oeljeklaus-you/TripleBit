# Bounded personalized PageRank (native preview)

Rank related IRIs around a seed using a small explicitly scoped RDF graph.
For example, rank connected inventory/product nodes by following only
`urn:compatibleWith` and `urn:belongsTo` links, without following price
literals or irrelevant predicates. This is a deterministic local ranking
primitive, not recommendation-quality evidence, weighted path support, global
PageRank, or a general graph-analytics engine.

```sh
triplebit dataset-personalized-rank data '<urn:part:42>' \
  --predicate '<urn:compatibleWith>' --predicate '<urn:belongsTo>' \
  --max-hops 3 --max-nodes 512 --max-edges 1000 --iterations 20 --top-k 20
```

CLI reads only the selected committed default graph (or an explicit
`--graph '<iri>'`) through the version-pinned disk reader, returning the
catalog `version`. It does not open every other graph. Pass
`--expect-version <token>` to reject a stale catalog before ranking
(exit 4, no JSON). This version works through the native CLI and embedded
`Dataset::personalized_rank()` only; there is no new HTTP or SDK endpoint.

## Exact local model

Start from a canonical IRI which must occur as a current subject or object
of at least one triple in the selected graph. A term found only as a predicate
or in an obsolete dictionary row is not a vertex. A known seed with no selected
outgoing links is a legitimate one-vertex graph; an unknown seed has no ranks.

Choose one to eight distinct predicate IRIs. Follow outgoing edges only.
Every distinct matching RDF triple between two IRIs is one unit-weight directed
edge; two different predicates joining the same pair count as two arcs.
An identical duplicate triple is one edge, and a self-loop is one edge.
Blank nodes and literals are excluded from transitions, even when linked by
an allowed predicate; the matching rows still consume the examined-edge budget.
No RDF reification, inferred numeric weights, blank-node path traversal,
cross-graph joins, or entailment is assumed.

Breadth-first discovery expands every reached IRI at depth less than
`max_hops`. Vertices at depth exactly `max_hops` are deliberately treated as
dangling: none of their outgoing edges is scanned. This is a radius-bounded
expanded directed subgraph, **not** the full induced subgraph or global graph.
A reached interior vertex with no allowed IRI outgoing links is also dangling.

Starting with all probability at the seed, perform exactly the requested
number of iterations at fixed damping factor 0.85:

- each interior vertex distributes 0.85 of its current score uniformly across
  its transition arcs;
- dangling mass is redirected to the seed with the same damping;
- the remaining 0.15 is personalized teleport mass to the seed.

Scores are finite-iteration visitation probabilities for this explicit local
model, not a claim of convergence or causal influence. The graph's vertices
and transition destinations are sorted by canonical lexical IRI contents
before accumulation, so eager and disk/WAL indexes use the same floating-point
addition order regardless of their dictionary IDs. Output is ordered by score
descending, then canonical IRI contents for equal computed scores. A reached
vertex may have score zero in early rounds. Output includes the seed when it
falls in top-k. `total_mass` describes all reached vertices (normally about
1 within floating-point precision), not just the displayed top-k rows.

## Limits and refusal semantics

| Bound | Default | Maximum |
| --- | ---: | ---: |
| Hops | 3 | 8 |
| Distinct reached IRI vertices, including seed | 512 | 4,096 |
| Examined matching outgoing RDF rows, including ignored leaves | 1,000 | 10,000 |
| Iterations | 20 | 64 |
| Top-k output | 20 | 100 |
| Per examined lexical term / input IRI | 4 KiB | 4 KiB |
| Retained vertex IRI bytes | 1 MiB | 1 MiB |
| Ranking PMR arena | 2 MiB | 2 MiB |
| CLI cooperative deadline | 30 seconds | explicit `--timeout-ms` |

The arena bounds ranking's local containers, not the already-open graph,
catalog/WAL replay, cursor buffers, small lexical scratch, returned results, or
total process RSS. A disk term read uses fixed 8 KiB scratch with a 4 KiB
lexical cap; an excluded giant literal must not be silently skipped without
the same integrity/bound check. Lexical dictionary and cursor operations
perform their ordinary checked reads; cancellation is cooperative between
storage calls and algorithm work, not an interruption of a blocking filesystem
read. The existing graph-open workspace is 1 MiB and can refuse a large WAL.

A successful result reports `complete`, canonical graph/seed/predicate scope,
requested limits, `examined_edges`, `transition_edges`, `discovered_nodes`,
`expanded_nodes`, actual iterations, full probability mass, version, and rank
rows with minimum discovery hop. At exactly the edge budget it completes only
if all interior scans are exhausted; the one-row look-ahead is not counted or
returned. Any node, edge, term, retained-label, or workspace limit returns the
corresponding explicit status with **empty ranks, zero iterations, zero mass**.
The first limit reached can depend on physical scan order if multiple limits
compete; no partial ranking is emitted. Unknown seed also returns empty ranks.
Malformed options, invalid/missing graph, cancelled reads and integrity errors
are command failures with no result JSON. A deadline is not a partially scored
response.

## Qualification

Native regression `triplebit_personalized_rank_test` compares a hand-derived
dense transition matrix to the graph result, tests one-iteration exact
probabilities, multi-predicate arcs, self-loops, boundaries, dangling seed,
canonical ties, missing terms, scope, exact and exceeded limits, long ignored
literal terms, retained-label budget, and cancellation during scanning and
iteration. It requires exact eager/disk equality across pinned old/new WAL
views and checkpoint. `tests/personalized_rank_cli.py` checks JSON scores,
scope, version/stale rejection, malformed flags and explicit empty-limit
responses. These gates do not establish commercial recommendation quality or
large-scale ranking throughput.
