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

### Approximate nearest neighbors

Add `--candidates N` or call `nearest_approximate(query, k, N)` to limit the
number of scored vectors. The first approximate query builds a balanced
k-d tree over unit-vector coordinates. Each split uses the widest dimension.
Best-first traversal visits the near branch and queues the far branch using
its squared distance to the splitting plane. Both modes use the same cosine
scoring and tie ordering. The candidate budget must cover the requested
number of available hits. Index construction is shared across concurrent
queries on the same view.

Run `triplebit_vector_bench` to compare with exhaustive search on 4,096
vectors in 16 dimensions. It uses 160 held-out queries, one fifth drawn
independently of the 32 indexed clusters. Recall@10 is the fraction of the
exact top ten returned. This Linux run measured an 8.00 ms matrix build,
1.28 ms for the first approximate query including tree construction, and
75.59 µs exact query p95.

| Scored vectors | Recall@10 | Approximate p95 |
| ---: | ---: | ---: |
| 16 | 20.44% | 1.41 µs |
| 64 | 54.75% | 3.43 µs |
| 256 | 89.44% | 8.88 µs |
| 1,024 | 95.94% | 27.04 µs |
| 4,096 | 100% | 129.30 µs |
