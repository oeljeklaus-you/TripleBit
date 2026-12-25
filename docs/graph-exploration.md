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
Repeat `--predicate` to select up to eight distinct IRIs. No unselected edge
is followed. Within each graph and direction, selected predicates use
canonical lexical order; within a predicate they keep index order. Omitting
the filter keeps the existing wildcard order. In C++, set either the existing
single `predicate` or the new `predicates` collection, not both.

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
ceiling. The unversioned CLI uses the eager dataset reader; versioned
exploration uses disk indexes.

## Multi-hop neighborhood discovery

```sh
triplebit dataset-neighbors data '<urn:node>' --graph '<urn:graph:one>' \
  --predicate '<urn:contains>' --predicate '<urn:connects>' --max-hops 3 --max-edges 200
```

Adding `--max-hops` (1–64) selects a breadth-first neighborhood on a
single committed version. Each newly discovered term has one original
witness edge, annotated with its minimum discovered `hop`. Discovery
starts with the root already seen. It retains literal neighbors as leaves
but expands only resources. Cycles, self-links and alternate routes to
already discovered terms do not produce additional rows. This is a
discovery tree, not all statements in the subgraph; for all indexed
incident statements use the one-hop mode without `--max-hops`. Ties keep
the first witness in the existing graph, direction and index order.

The response adds `root`, `examined_edges`, a mandatory `version`, and
`hop` on each edge. Direction, predicate and graph scope use the same
filters as the one-hop scan. The edge budget covers the whole traversal,
including matching edges to already seen terms. `truncated` means the
scan found another eligible edge inside the requested hop range after
using its budget, even if that edge would not discover another node.
The requested hop limit alone does not set `truncated`. A full budget
with no further eligible edge is not truncated. The budget limits
examined edge rows, not bytes or total process memory.

Pass `--expect-version` to continue on the same committed view. Stale
versions exit 4 before emitting a result. The CLI always uses versioned
disk reads for this mode, opening only the selected graph unless
`--all-graphs` is explicit. The embedded entry point is
`Dataset::neighborhood()`; its already-open dataset is the captured
view. The local service exposes this behavior through
[`GET /v1/neighborhood` and the workbench](http.md#managed-graph-exploration).
The separate one-hop and shortest-path endpoints keep their response shapes.

## Bounded personalized ranking (native preview)

The native CLI and embedded C++ interface can rank nearby IRI vertices using
an explicit predicate subset, one graph and a bounded outgoing expansion.
See [bounded personalized PageRank](personalized-rank.md) for the exact local
model, resource caps and refusal semantics. This does not add global PageRank,
weighted paths, or an HTTP ranking endpoint.

## Unweighted shortest paths

```sh
triplebit dataset-shortest-path data '<urn:start>' '<urn:goal>' --all-graphs --max-hops 4 --max-edges 500
triplebit dataset-shortest-path data '<urn:start>' '<urn:goal>' --with-version \
  --predicate '<urn:linked>' --predicate '<urn:owned>'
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
and direction because no edge is taken. [Managed HTTP exploration and the local browser workbench](http.md#managed-graph-exploration) expose these operations.

### Read a shortest path from Python

The source Python SDK's `Client.shortest_path` reads the existing managed
endpoint through numeric loopback only, with an optional broad version 1
or 2 read credential. It does not use proxies or follow redirects.
Graph-bound credentials remain restricted by the service.

```python
from triplebit_http import Client

db = Client("http://127.0.0.1:7878")
route = db.shortest_path("urn:start", "urn:goal",
                         all_graphs=True, direction="both",
                         predicates=("urn:linked",), max_hops=4)
if route.status == "found":
    for edge in route.edges:
        print(edge.graph, edge.subject, edge.predicate, edge.object, edge.direction)
```

Omit `graph` and `all_graphs` for the default graph. The client accepts up
to eight predicate IRIs, 64 hops, 1,000 examined edges and a 1 MiB reply.
It checks the returned chain and its bounds, not global optimality. Use
the returned version to continue, especially with blank-node endpoints;
a stale response raises `ServiceError` with HTTP 409 and `stale_dataset`.
Restart with IRIs rather than reusing old blank-node labels. A bounded
result is distinct from one that cannot be reached.

### Continue exploration on one committed dataset

Both traversal commands accept optional `--with-version`, which adds a
`version` token to the JSON response. For a continuation, replace that
option with `--expect-version <token>`. Exit 4 means the token is stale;
the command returns no traversal result and the caller should restart
exploration, not retry with old blank-node labels. Existing CLI JSON is
unchanged when neither option is supplied.

The token and edges come from the same pinned catalog, and a mismatch
is rejected before opening its graphs. A new catalog (including a restored
dataset or a checkpoint that published a new catalog) invalidates old
tokens; tokens are opaque and not historical query handles. This opt-in
path uses disk indexes with a 1 MiB workspace per graph, not a 1 MiB
whole-process or traversal-output bound. The C++ entry point is
`DatasetStore::open_versioned_disk()`.

For HTTP and the CLI's versioned reads, a default-graph or named-graph
exploration opens only the selected graph's indexes and WAL, while still
pinning and validating the entire committed catalog. All-graph reads are
unchanged. This does not verify other graphs, change blank-node identity,
or alter the output and traversal caps.

## S6a acceptance evidence

- [Neighbor implementation](https://github.com/oeljeklaus-you/TripleBit/commit/4b0e9405048b73f0436cbb3e0ff1b7a6877472fa)
  and [shortest-path implementation](https://github.com/oeljeklaus-you/TripleBit/commit/f559c2eca69387e478ba5aae43ad8f1e019109cf).
- The [feature-revision Linux build and sanitizer checks](https://github.com/oeljeklaus-you/TripleBit/actions/runs/46854921493)
  passed. [macOS CTest](https://github.com/oeljeklaus-you/TripleBit/actions/runs/46855805794)
  passed on descendant `0d54f68`, including the same S6a traversal
  implementation and cases. This accepts the CLI/C++ scope, not S6b.
- [Command regressions](../tests/command_surface.py) cover default/named/all
  scope, direction and predicate filtering, lexical terms, loops, high
  degree, ties, cross-graph paths, unreachable nodes and both search limits.
  The [engine test](../tests/engine.cpp) also keeps an old dataset open
  across an atomic multi-graph write and checks that old and new reads
  use their respective RDF edges.

This gate covers read-only C++ and CLI on a single committed dataset.
It does not claim a disk-bounded managed loader, path enumeration, weighted
paths, HTTP/workbench integration or general graph analytics.

## S6b acceptance evidence

[Integrated installed-wheel Chrome test](https://github.com/oeljeklaus-you/TripleBit/actions/runs/47577410500/job/145853790736#step:12:1)
exercises the original workbench sequence on the loopback service:
run read-only SPARQL, inspect an EXPLAIN plan without execution, click a
resource to expand on the captured version, and inspect the original
statements and graph names on the ordered shortest path. A write makes
old blank-node handles stale; the browser clears those handles and old
edges before a user starts again. The browser also distinguishes a hop
limit from absence and renders RDF terms as text.

The [CLI regressions](../tests/command_surface.py) assert the length and
original statements for equal-length ties, cycles, disconnected resources
and a high-degree root; the [HTTP regressions](../tests/http_service.py)
cover cross-graph directions, predicate/scope filtering, both budgets,
timeout and stale responses. This accepts the local single-node S6 workflow.
It does not imply weighted paths, arbitrary graph algorithms, remote
multi-user serving or the same snapshot across independent SPARQL
requests and the traversal pane.

简体中文：S6 按单机范围验收。工作台可运行只读 SPARQL、查看不执行查询的计划、
点开相邻资源和查看最短路径的原始 RDF 边。写入后旧版本图探索会清空，避免混用新旧数据。

当前源码的 CLI 和 HTTP 可重复传入谓词参数（最多 8 个不同 IRI），让同一条路径跨越多个指定谓词。未选谓词不会参与，缺失谓词不会放宽为全量。源码构建的实验性内存辅助进程可加速一个图中与配置完全一致的谓词集合；通配、其他集合和其他图仍走磁盘。
