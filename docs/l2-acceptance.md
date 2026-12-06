# L2 acceptance: RDF interchange and protocol

Tested feature revision:
[`0881cd4`](https://github.com/oeljeklaus-you/TripleBit/tree/0881cd4ba1621ef268b3328167aaf2c354c24d85).
Evidence: [CI for the feature revision](https://github.com/oeljeklaus-you/TripleBit/actions/runs/46847502371)
passed Linux (including the checksum-pinned Jena 5.4.0 comparison),
macOS, sanitizers and release-artifact validation.
[Full parent CI](https://github.com/oeljeklaus-you/TripleBit/actions/runs/46846589704)
passed Linux, macOS and sanitizers on `e9774a6`. The feature revision
changes only documentation and the Linux-only Jena comparison test.

| Gate | Verified behavior |
| --- | --- |
| RDF interchange | Default-graph N-Triples/Turtle; dataset N-Quads/TriG, with empty named graphs preserved where the format can represent them. The optional RDF adapter covers graph RDF/XML and JSON-LD, including typed lexical values, language tags and shared blank nodes. The round-trip suite does not equate a graph with a named-graph dataset. |
| SPARQL results and errors | CLI and HTTP agree on SELECT CSV/TSV/JSON/XML and ASK JSON/XML. Tests exercise Accept quality values, incompatible types and stable JSON errors, and prove failed or oversized graph writes leave the published data unchanged. |
| Bounded result export | The on-disk snapshot CLI emitted all 48,000 verified TSV rows (36.03 MiB) under a 1 MiB query workspace with peak process RSS below 32 MiB. HTTP returned `413 result_too_large` for that result and accepted the next request. The default managed query path materializes graph state in memory; [optional disk-indexed reads](operations.md#disk-indexed-reads-for-managed-datasets) are covered separately. |
| Standards and interoperability | All 7 W3C CSV/TSV and all 4 JSON entries pass. The in-scope manifests pass 16/34 SPARQL HTTP Protocol and 7/9 indirect Graph Store sequences, with explicit exclusions. The checksum-pinned Jena TDB2 5.4.0 comparison covers named-graph SELECT bags, true/false ASK, CONSTRUCT and graph formats; the stock RDF4J Java client remains an independent HTTP check. |

See the [test inventory and exclusions](sparql-conformance.md). This is not
full SPARQL Protocol or Graph Store conformance. Protocol dataset URI
selection, an implicit endpoint base IRI, direct graph URLs, multipart
merge, server-allocated graph IRIs and a bulk HTTP result endpoint are
not included. Remote network `LOAD` and unrestricted `SERVICE` are not
introduced. Keep the existing trusted-local deployment boundary.
