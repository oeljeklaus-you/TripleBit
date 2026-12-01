# RDF retrieval

## Vector search

Store one embedding per resource under an application-chosen predicate. The
object is an RDF JSON literal containing a nonempty array of finite numbers.
All embeddings for that predicate must have the same dimension and a nonzero
norm.

```nt
<urn:document:a> <urn:embedding> "[1,0]"^^<http://www.w3.org/1999/02/22-rdf-syntax-ns#JSON> .
<urn:document:b> <urn:embedding> "[0,1]"^^<http://www.w3.org/1999/02/22-rdf-syntax-ns#JSON> .
```

```sh
triplebit vector-search graph.tb '<urn:embedding>' '[1,0]' --limit 2
```

The CLI prints a resource and its cosine similarity per row. The embedded
`triplebit::VectorIndex` in `triplebit_search.hpp` builds an in-memory index
from a captured Store view. Reuse it for multiple queries. Exact search scores
every vector with double-precision accumulation over float components.
Equal scores are ordered by RDF resource spelling. New views include
committed insertions and deletions. A previously built index continues to
answer against its captured view after checkpoint or restoration.
