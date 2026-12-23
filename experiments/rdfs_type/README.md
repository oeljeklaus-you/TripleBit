# Scoped subclass type membership (source experiment)

Use `type-membership.rq` to answer a specific question: which explicitly
typed IRI resources in one named data graph belong to which IRI classes
after following the subclass edges in one named schema graph? Include
direct types, even if absent from that schema. Emit each pair once, even
with multiple proofs or cycles. Only use a schema graph whose
`rdfs:subClassOf` edges join named classes (IRI to IRI); this recipe is
not a validator for arbitrary schema graphs or blank-node expressions.

The query implements the type-propagation idea in
[W3C RDF 1.1 Semantics, RDFS entailment patterns](https://www.w3.org/TR/rdf11-mt/#patterns-of-rdfs-entailment-informative)
(`rdfs9`, repeated over the subclass hierarchy). It is ordinary SPARQL
over explicit statements, **not** the RDFS entailment regime for SPARQL.
It does not infer domain, range, subproperties, axiomatic facts, OWL or
new stored triples. The same recipe does not silently apply to other
queries. Named sources are explicitly chosen: there is no union across
graphs, remote ontology fetch, or inference from the default graph. This
is query scoping, not an access-control mechanism.

To try it with a prepared local catalog whose two graph names match the
query, run:

    triplebit dataset-query /path/to/local/catalog \
      experiments/rdfs_type/type-membership.rq --format tsv

For an isolated source acceptance, use an installed Apache Jena 5.4.0 RIOT
(see [Jena's RDFS vocabulary option](https://jena.apache.org/documentation/rdfs/)):

    python3 experiments/rdfs_type/verify.py ./build/triplebit \
      --riot /path/to/apache-jena-5.4.0/bin/riot

The check creates and removes its own catalog; it never opens a
user-supplied catalog or fetches online data. It checks exact results via
the eager and disk CLI and a read-only, numeric-loopback HTTP service
pinned to the same committed catalog. Initially the fixture produces eight
pairs including a diamond, a class absent from the schema and a cycle.
A schema update removes two paths to the former ancestor and adds an
edge. The old HTTP pin rejects the changed catalog, and the fresh pin
returns the same six pairs as both CLI paths. Whole-catalog export and
version checks show the read query does not persist derived facts.
An unrelated named graph and a domain rule are explicit negative
controls. RIOT compares the subclass-only vocabulary; deliberately
passing it a domain rule gives an additional pair that the recipe
correctly never returns.

This small IRI-only fixture is not a performance result, general RDFS
conformance, an incremental materializer, new service functionality or a
claim that arbitrary schema files are safe. An opt-in engine feature, if
needed later, requires a separate design for supported rules, graph
identity, budgets, provenance and compatibility before implementation.

## Explicit bounded CLI profile

The engine also provides a read-only, named-graph-only membership command:

    triplebit dataset-subclass-membership /path/to/local/catalog '<urn:slice:data>' '<urn:slice:schema>' --graph-memory-mib 8 --timeout-ms 5000

Both graph names must be distinct, registered absolute IRIs. The command reads
only those graphs under one committed catalog pin, rejects schema
`rdfs:subClassOf` edges with non-IRI endpoints, and computes the same direct
and transitive membership as the query above. Only IRI entities and classes
are included; duplicate proofs and cycles do not repeat pairs. Domain, range,
OWL and inferred triples in storage are outside this profile.

The JSON result reports the exact catalog `version`, both selected RDF graph
terms, and sorted `pairs` with `entity` and `class` RDF IRI terms (angle
brackets retained). Supply `--expect-version` to reject a stale catalog.
The explicit per-graph query workspace (1–64 MiB) and deadline (1–30,000 ms)
are required; result size is limited to 10,000 pairs and 1 MiB JSON.
Errors, cancellation, missing selected graphs and exceeded limits return no
partial JSON. The workspace budget is not a process RSS limit. This command
does not perform inference for arbitrary queries, modify data, or grant
access control. The CLI regression independently verifies a diamond, cycle,
direct type, non-IRI rejection, missing/unrelated graph isolation, stale
catalog, deadline and oversized result; the original Jena experiment remains
a separate external-oracle recipe.

## Explicit domain/range and subclass profile

`dataset-domain-range-membership` is a separate, opt-in read-only command
with the same arguments, catalog pin, workspace, deadline and result bounds
as `dataset-subclass-membership`. It additionally derives an IRI subject's
type from an explicit property statement and its schema property's
`rdfs:domain`, and an IRI object's type from `rdfs:range`, then includes the
same subclass closure. It validates IRI endpoints of all three supported
schema predicates, never treats literal objects or blank resources as IRI
entities, and deduplicates multiple proofs and explicit types. Inferred
property statements, subproperty entailment, vocabulary axioms, OWL and
inference from unselected graphs are excluded.

The JSON report includes `profile:"domain_range_subclass"` to distinguish
this broader profile. The existing subclass command and HTTP/SDK endpoint
remain subclass-only; even a malformed irrelevant domain/range statement
does not change their behavior.
