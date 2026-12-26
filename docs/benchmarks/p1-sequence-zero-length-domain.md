# Active graph node domain of zero-length sequence paths

This is a scoped query correctness repair, not a timing or blanket
SPARQL-conformance claim. Product algebra source remains byte-identical
to the independently qualified Mac candidate `d8ca0fa37e64e49a11e08c31e9372e991989d919`.
Mac tested its original 21 cases on four actual native/HTTP eager/disk
modes; the independent integrated Linux gate extends that set to 28,
with 21 explicit expanded pattern variants (49 total, 196 exact mode
comparisons including 98 actual managed HTTP query responses).

SPARQL 1.1 [§18.2.2.4 and §18.4](https://www.w3.org/TR/sparql11-query/#sparqlAlgebra)
define sequence translation and evaluation through a fresh intermediate
variable and join; the active graph node domain is terms used as subject
or object. A fixed outside term can have a zero-length path to a
variable, but a subsequent variable-to-variable segment cannot introduce
an absent node. For two fixed endpoints, the two nullable segments have
a common fixed-term identity through the intermediate join; with three
segments the middle variable-to-variable segment excludes it. ALP
one-or-more first evaluates the inner path from a fixed term to a
variable, so a nullable-looking sequence can nevertheless fail that step.
Alternatives retain valid multiplicities; repetition and optional
deduplicate their reachable endpoints. Prior ordinary VALUES mappings
are not syntax constants, whereas correlated EXISTS substitutes bound
outer terms. This explains the explicit normative expected bags and
why an independent implementation may differ.

## Actual Linux baseline and integrated candidate

Exact base public `6898e61fc5b23e996845d2ca0d2174b27e257346`
(licensed distribution and container metadata correction retained).
Integrated candidate `6928a4d022d83586c8b5a263641cd99d0d1da28b`, tree
`e1a1923782ad7dfc4043467d5f92f1c8322c566b`. Exact 28 unchanged
qualified objects/dependencies verified; changed algebra.cpp and engine
test translation units recompiled with the same Make g++ flags.
Baseline actual qualified checkpoint CLI SHA256
`396ddb700a8e4af37fcd1b26b7025c8da3d5f2e4828651379a8656afbcc49812`;
candidate native
`e53ed49be0125ff4ec1da4887b16725905ccb08831dbc733fe7d721dfcf9172b`;
engine test `871734b9af8a6036cb22b511d2c2e908f8b37deab7236cf042b4b871a8074c59`,
algebra object `ca320ee7efafd848ef80545130b51e539c049a6ddd546f741fc32730e14e6d83`.

Linux baseline first absent forward case actually failed all four modes:
expected no row, returned exactly one `?o=urn:abs`. The strict test
stops on this first error; do not infer the number of baseline failures
from it. [Baseline negative exit1](p1-sequence-zero-length-baseline-focused.log.gz).
Integrated candidate completed all 49 variants with exact typed result
bags or ASK booleans in all four modes; 98 actual HTTP POST responses.
[Focused gate exit0](p1-sequence-zero-length-candidate-focused.log.gz).
Complete native Make all/test exit0 including ordinary present-node
paths, pre-existing graph/overlay integrity tests and new deterministic
absent-node cancellation after one valid duplicate, and an UPDATE WHERE
that must not invent the absent identity.
[Native gate exit0](p1-sequence-zero-length-native.log.gz).

No storage changes, new graph schema or general path planner change.
The fix only checks subject/object membership for a bound identity
where the existing variable-domain test or a sequence requires it,
reevaluating the absent-only syntactic path rather than substituting
constant endpoints into fresh variables. Ordinary present-node edge
traversal remains as before; no new graph or cache. Added recursive
checks use existing cancellation, deadline and path parser limits
(256 operators/128 nesting), not a new global memory hard cap.

## Independent Jena 5.4.0 TDB2 observations

The optional [strict reference comparison](../../tests/sequence_zero_length_reference.py)
runs every same-fixture combined and expanded query separately against
Jena TDB2 (local generated N-Quads with the same default and two named
graphs). **21/49 variants matched; 28 differed**, including several
explicitly expanded variants. This is an actual completed reference
comparison with strict exit1, **not** a Jena parity pass. The full
[raw run](p1-sequence-zero-length-jena-first.log.gz) contains exact
queries, normative expected typed bags, observed typed bags, unbound
fields, multiplicities and all 21 exact variant names. No divergence
is hidden or used to relax TripleBit's expected result. The reproducible
reference command is `PYTHONPATH=python python3 tests/sequence_zero_length_reference.py --jena-home <local-jena-home>`;
strict exit1 is expected with these observed differences on 5.4.0.

The difference inventory below groups only variants whose actual
differences are identical. "Expanded" is literal independent fresh
intermediate graph pattern, not a rewrite inferred from Jena.

| Exact variant label(s) | Normative expected → Jena observed |
|---|---|
| absent forward; absent forward expanded | 0 → 1 `o=abs` |
| absent reverse | 0 → 1 `s=abs` |
| three fixed-end segments; three fixed-end segments expanded | ASK false → true |
| predicate-only term; predicate-only term expanded | 0 → 1 `o=p` |
| graph-local absence; graph-local absence expanded | 0 → 1 `o=abs` |
| nested inverse | 0 → 1 `o=abs` |
| alternative sequence; alternative sequence expanded | one → two identical `o=abs` |
| outer plus | 0 → 1 `o=abs` |
| optional duplicate and unbound; optional duplicate and unbound expanded | three rows remain three; two `n=a` plus one entirely unbound become those two `n=a,o=abs` plus one `o=abs` |
| values duplicate and undef; values duplicate and undef expanded | 7 → 8, one additional `s=abs,o=abs`; all other rows/multiplicities unchanged |
| correlation single substituted end; correlation single substituted end expanded | one `s=a` → `s=a` and `s=abs` |
| mixed nullable alternative bag; mixed nullable alternative bag expanded | two → three identical `o=abs` |
| mixed nullable reverse bag | two → three identical `s=abs` |
| mixed nullable inverse | one → two identical `o=abs` |
| fixed ends plus of sequence | ASK false → true |
| bound last remains variable; bound last remains variable expanded | 0 → 1 `o=abs` |
| both VALUES-bound remain variables; both VALUES-bound remain variables expanded | 0 → 1 `s=abs,o=abs` |

All compact terms in this table denote the exact corresponding `urn:`
URI. In particular reverse expanded, nested inverse expanded, reverse
alternative expanded, and mixed nullable inverse expanded matched the
normative oracle despite their combined forms differing. Genuine
single fixed-star identity and fixed two-end sequence, present subject
and named-graph presence, optional/star identities, viable alternative
inside plus, and both substituted fixed ends were among exact controls.
This mixed result is retained, not interpreted as a general assessment
of the reference engine.
