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
ceiling: the managed CLI currently loads the dataset into memory.

## Unweighted shortest paths

```sh
triplebit dataset-shortest-path data '<urn:start>' '<urn:goal>' --all-graphs --max-hops 4 --max-edges 500
```

The C++ entry point is `Dataset::shortest_path()`. A breadth-first search
returns one minimum-hop path in the captured dataset. It accepts the same
direction, predicate and graph filters as neighbors, and `--max-hops` from
1 to 64 (default 8). The 1–10,000 edge budget is shared across the whole
search, not reset per vertex (default 1,000). `examined_edges` includes
rows collected for the current vertex; a single look-ahead row may tell
the scan that the budget ran out. Result edges are in traversal order and
preserve original subject, predicate, object, graph name and direction.
Equal-length paths favor the same index discovery order in this snapshot.
Revisiting a vertex is unnecessary and cycles cannot grow the frontier.

`found` means a shortest path, with no edges for an existing node to itself;
`unreachable` means the eligible frontier was exhausted. `hop_limit` and
`edge_limit` mean the search stopped before it could rule out a path, and
are not equivalent to unreachable. IRI and blank-node endpoints are
allowed; literals are not traversed. An existing node for a zero-edge path
is a subject or object in the chosen graph scope, regardless of predicate
and direction because no edge is taken. HTTP and workbench are S6b.
