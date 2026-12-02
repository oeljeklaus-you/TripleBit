# Read-only graph exploration

The S6a one-hop neighbor scan is available on managed datasets:

```sh
triplebit dataset-neighbors data '<urn:node>' --direction both --max-edges 50
triplebit dataset-neighbors data '<urn:node>' --graph '<urn:graph:one>' --predicate '<urn:connected>'
triplebit dataset-neighbors data '<urn:node>' --all-graphs --direction in
```

The seed is an IRI in angle brackets or a blank-node label in the captured
dataset's terms. Default direction is outgoing; default scope is only
the default graph. Select a named graph or explicitly opt in to all graphs.
Filtering happens before the edge budget. The default budget is 1,000; the
maximum is 10,000. The result contains `edges` and `truncated`. A result
at its exact limit is not truncated unless another matching edge exists.
Unknown resources have no edges; an explicitly selected graph must exist.

Each edge retains `graph` (JSON null for the default graph), original
`subject`, `predicate` and `object`, the `neighbor` term and the
traversal `direction`. Incoming edges are not rewritten. Both directions
emit a self-loop once, and identical triples in separate graphs stay
separate. Results follow index order within each graph, not a global sort.
Terms are RDF lexical tokens, including language tags and datatypes.

The C++ entry point is `Dataset::neighbors()`. An opened Dataset is
one immutable committed view, so several reads on the same object see the
same graph state. The scan uses bound endpoint indexes and stops once it
can prove truncation. The edge limit is a row limit, not a byte or memory
ceiling: the managed CLI currently loads the dataset into memory. Multi-hop
shortest paths remain the next S6a feature; HTTP and the workbench are S6b.
