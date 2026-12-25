# Traverse a pinned single-graph path by RDF term IDs (2026-12-25)

## Scope and correctness

The bounded shortest-path search previously called the ordinary neighbor
API for every expanded resource. Before BFS could consume the first
matching goal edge, the neighbor API constructed complete public RDF
witness strings for every eligible edge in that vertex's scanned
adjacency prefix. This includes already-visited neighbors, literals
and any edges later in the prefix. Repeated frontier and predicate
dictionary lookups and repeated checked term reads were also necessary.

A query-local traversal in one pinned default or named graph retains
the graph-local IDs, predecessor triple and direction. Reuse the
existing cursor's last checked block and descriptor on reset. Resolve
the predicate subset once, preserving its exact normalized order and
absence behavior. For every examined edge, read and check each distinct
term's lexical value on first use, retaining only its resource/goal
classification. No persistent auxiliary index or surviving query cache
is built. The ordinary checked lexical reader materializes the actual
ordered witness when found. The edge limit bounds visited resources and
checked IDs; potentially large lexical strings are not retained in the
classification map. This is query-local scratch, not a reduction in the
Store's workspace limit or total RSS.

Keep the original lexical BFS for all-graph queries, zero-hop paths,
blank endpoints, and any blank or unexpected visible source identity
encountered by the new path. Both implementations retain the full
examined-prefix count, directional and predicate tie order, duplicate
self-loop handling, bounded hop/edge status, actual RDF witness values,
and named graph identity. In particular the new path continues to
check every term of every examined edge after it discovers the goal,
even if the edge will not be returned. It is not a global integrity
scan; unrelated bytes outside the ordinary examined prefix may remain
unchecked.

The native reference test independently performs the old lexical BFS
with the unchanged public neighbor API: 576 exact paths across two
storage modes, three scopes, three directions, four predicate variants,
eight endpoint pairs and varying bounds. Additional native tests
exercise high-fanout prefix accounting, pinned managed old/new WAL
versions, checkpoint and exact witness equality. A disk fixture damages
the dictionary payload of a discarded literal after a direct goal; a
one-edge cap returns the goal, while the full prefix refuses the
corrupted payload. All native engine tests, all 71 CLI command-surface
tests and the actual Python SDK shortest-path loopback HTTP suite
(resident and disk views, version pins, witness validation and search
bounds) passed. The entire HTTP and installed SDK suites were not
re-run in this isolated candidate.

## Experiment

Exact fresh source baseline `279a5cb52f1d554fabe91b55de6034f91e655bc4`,
CLI SHA-256 `7668506b9aa0f5e6fb553eca5e878cf4d500f95313e24fe072b758df90640997`.
Candidate CLI SHA-256
`196e357ca75ede76bc4f3a4d744921c45f66ad81cb4ef844fd9093887cc9812c`.
The only changed production object from the freshly integrated build
was `query/explore.o` (recompiled with the same GCC `-O2 -std=c++20`
flags); every other core and CLI object is byte-identical. Both native
timing workers use the same public Dataset API worker source and sorted
core object link order. An instrumented candidate diagnostic worker is
separate from timing.

- Baseline timing worker:
  `caa32f93093e9183ab5f43f55ddb23006fa3210993d9b304e40b6ff921233d5c`
- Candidate timing worker:
  `b8d8439f1be3e1e56a48e8a323e672cbc635d3241feb16aaa0c186f6943a0a88`
- Candidate diagnostic worker:
  `46e2043591d392f789dc4bd9897c6107dc8b220fbd28a2b9b83d4b8479f6c933`

The exact generator produces disjoint 256-resource clusters with two
p arcs (+1,+17 modulo the cluster), one q arc (+31), literal r leaves
and sparse p self-loops. An independent arithmetic oracle checks the
expected shortest length, status, graph identity, legal ordered witness
chain, bounded examined count and analytically determined complete
prefix counts; every result is additionally compared to the exact
baseline's ordered witness and examined count. It is a synthetic
read-only native query experiment, not a claim about general graph
workloads or a competing engine. 

Fixtures and hashes (identical bytes before and after both arms):

|Vertices|Triples|NT SHA-256|Snapshot SHA-256|
|---:|---:|---|---|
|16,896|68,112|`51c750e8ee735011de4702d7662f6768d10d1db8bdbd6f79d677836c7df1c22c`|`4f0a9fb93d67c4a73bffc553d205210923fa6969f8b0ff48b627094dc04edcf1`|
|249,856|1,007,232|`0889a1e6b70828b6c0fbbefb9d318a7b7ff671c08bbee3364f1762e2ee4c77ef`|`4f271970307faa6c25127953253c9e7e3cd5cdd8641063a215263e156e188300`|

Same shared Linux x86-64 host (CPU affinity 4, /tmp tmpfs).
Two pinned Store processes per arm pair, each opened once in resident
mode or with a 64 MiB disk workspace. Requests are strictly serial,
alternate first arm, then reverse the full worker startup/order.
Project builds/tests were held during the paired timing interval,
but the host itself was not exclusively reserved. The native
steady-clock interval includes actual path execution and witness
construction, excludes input parsing, Store opening, process creation,
IPC and output formatting. 50 observations per mode, shape, arm and
order; p95 is nearest rank; no p99 claim. All 6,400 measured calls,
640 warmups and 320 diagnostic calls matched exact results. The raw
records contain a digest of the full exact result signature for each
pair. The one-hop and hop-limit cases are controls, not targeted
deep/large-prefix optimizations.

Five separately instrumented candidate diagnostics for each shape and
mode count ordinary checked lexical helper invocations on first
inspection, successfully reused classifications, and final witness
materializations. The baseline count is derived from its exact three
lexical helper calls per examined edge. Add candidate witness reads to
first inspections to compare with this count; it excludes unrelated
predicate/endpoint lexical index probes and is **not** physical I/O,
allocated bytes or a full query operation counter.

## Native path p50 / p95 (milliseconds)

### 16,896 resources, resident

|Shape|A/B base|A/B candidate|B/A base|B/A candidate|Checked lexical calls baseline→candidate (5 diagnostics)| Reuses |
|---|---:|---:|---:|---:|---:|---:|
|direct|0.014/0.055|0.015/0.060|0.015/0.037|0.015/0.164|33→35|13|
|five_hop|0.196/1.119|0.051/0.803|0.225/2.296|0.052/0.297|453→185|343|
|reverse_five_hop|0.060/0.342|0.033/0.060|0.062/0.358|0.033/1.084|405→173|307|
|hop_limit|0.011/0.070|0.009/0.016|0.013/0.065|0.010/0.242|93→35|58|
|edge_limit|0.108/0.766|0.053/0.582|0.106/0.666|0.052/0.465|960→190|770|
|disconnected|1.893/4.785|0.659/2.304|2.337/9.094|0.691/2.588|11,640→1,290|10,350|
|disconnected_both|3.480/6.683|1.238/3.332|4.044/8.262|1.552/5.084|23,160→1,290|21,870|
|disconnected_wildcard|2.393/5.062|1.052/2.868|2.795/11.124|0.935/3.552|15,480→1,380|14,100|

### 16,896 resources, disk

|Shape|A/B base|A/B candidate|B/A base|B/A candidate|Checked lexical calls baseline→candidate (5 diagnostics)| Reuses |
|---|---:|---:|---:|---:|---:|---:|
|direct|0.182/3.116|0.108/0.646|0.169/1.368|0.119/1.108|33→35|13|
|five_hop|1.487/6.843|0.238/1.288|1.032/3.248|0.225/1.296|453→185|343|
|reverse_five_hop|1.230/4.604|0.253/1.308|1.237/4.099|0.212/2.536|405→173|307|
|hop_limit|0.195/1.552|0.095/1.802|0.179/1.363|0.083/1.576|93→35|58|
|edge_limit|3.687/11.233|2.232/7.753|2.854/9.479|1.672/7.764|960→190|770|
|disconnected|43.782/139.159|22.852/51.868|40.216/77.129|18.853/43.996|11,640→1,290|10,350|
|disconnected_both|71.433/236.163|49.619/138.532|58.068/123.903|41.907/105.986|23,160→1,290|21,870|
|disconnected_wildcard|52.693/110.529|40.873/104.182|42.331/93.636|31.945/65.296|15,480→1,380|14,100|

### 249,856 resources, resident

|Shape|A/B base|A/B candidate|B/A base|B/A candidate|Checked lexical calls baseline→candidate (5 diagnostics)| Reuses |
|---|---:|---:|---:|---:|---:|---:|
|direct|0.011/0.038|0.011/0.052|0.014/0.024|0.016/0.023|33→35|13|
|five_hop|0.115/0.399|0.039/0.086|0.154/1.785|0.042/0.184|453→185|343|
|reverse_five_hop|0.051/0.212|0.028/0.114|0.053/0.304|0.032/0.149|405→173|307|
|hop_limit|0.010/0.020|0.007/0.019|0.013/0.051|0.009/0.025|93→35|58|
|edge_limit|0.083/0.486|0.050/0.269|0.111/1.796|0.052/0.871|960→190|770|
|disconnected|1.178/3.092|0.491/2.451|1.475/8.253|0.634/3.168|11,640→1,290|10,350|
|disconnected_both|2.077/5.240|1.184/2.967|3.617/11.411|1.534/10.131|23,160→1,290|21,870|
|disconnected_wildcard|1.408/3.168|0.654/1.609|2.395/12.211|1.090/6.997|15,480→1,380|14,100|

### 249,856 resources, disk

|Shape|A/B base|A/B candidate|B/A base|B/A candidate|Checked lexical calls baseline→candidate (5 diagnostics)| Reuses |
|---|---:|---:|---:|---:|---:|---:|
|direct|0.241/3.491|0.184/1.291|0.215/1.973|0.206/1.145|33→35|13|
|five_hop|1.382/7.622|0.306/0.917|1.573/3.765|0.374/2.936|453→185|343|
|reverse_five_hop|1.030/2.903|0.329/2.625|1.148/3.359|0.314/1.295|405→173|307|
|hop_limit|0.213/1.094|0.097/0.394|0.227/0.736|0.096/0.537|93→35|58|
|edge_limit|3.353/14.245|1.698/7.532|3.500/8.948|1.935/4.849|960→190|770|
|disconnected|45.350/162.815|22.868/61.735|46.538/106.086|23.242/66.175|11,640→1,290|10,350|
|disconnected_both|69.346/153.419|42.251/109.895|68.602/135.632|47.077/84.157|23,160→1,290|21,870|
|disconnected_wildcard|51.727/93.495|39.982/99.831|50.159/143.928|41.737/66.645|15,480→1,380|14,100|

## Interpretation and acceptance

All 48 targeted median comparisons (both five-hop directions, edge
limit, three disconnected shapes, both sizes and both modes/orders)
improved, ranging from 16.79% to 84.01%; 46/48 targeted p95 comparisons
improved. On the 1,007,232-triple disk fixture, forward five-hop medians
fell from 1.382 to 0.306 ms and 1.573 to 0.374 ms (77.9% and 76.2%);
p95 fell from 7.622 to 0.917 ms and 3.765 to 2.936 ms (88.0% and
22.0%). Disconnected predicate-subset outgoing medians roughly halved
(45.350→22.868 and 46.538→23.242 ms). The resident million-edge
forward-five-hop p95 changed 0.399→0.086 and 1.785→0.184 ms.
For the disconnected both-direction diagnostic, 23,160 baseline
checked term calls reduce to 1,290 candidate calls (~94.4% fewer);
this does not imply a 94.4% storage or latency improvement.

Tradeoffs: the direct resident control's median regressed 1.6–12.1%
(roughly 0.011–0.016 ms), while the direct disk median improved in
all four comparisons. The 68,112-triple resident reverse-five-hop
p95 regressed in one order (0.358→1.084 ms) and the million-edge disk
disconnected wildcard p95 regressed in one order (93.495→99.831 ms).
Hop-limit and direct resident p95s also varied. Shared-host scheduling
noise and short microsecond-scale control intervals contribute to tail
variation; no universal p95 improvement is claimed. We accept the
repeatable median benefit and most targeted tail reductions without
changing the lexical fallback, checked traversal prefix, result or
database format. These are read-only native single-graph shortest
paths, not SPARQL join, cross-graph search, HTTP end-to-end, concurrency
or cross-database throughput claims.

Raw paired observations: `p2-indexed-shortest-path.jsonl.gz`.

Raw gzip SHA-256: `7a3066e85be9eb558d70e04de87fec1730014a0da0901ae95261118892938288`.
