# Reuse checked upper degree-search records (2026-12-25)

## Scope

The earlier [large fixed-predicate joins](p2-large-managed-join-degrees.md)
showed thousands of predicate-degree or cursor probes but few actual
compressed chunk reads. The existing bounded exact degree cache avoids
repeated lookups of the *same* endpoint and predicate. A miss for a
different endpoint still binary-searches the posting table using
individual checked records. The first decisions in these searches
revisit the same index positions.

Keep the first five binary-tree decision levels (up to 31 entries for
each of outgoing and incoming postings), using the same pinned Graph
owner as the existing exact degree cache. The binary intervals depend
only on that direction's immutable table length and the preceding
decisions. The usual CRC-checked record reader is used the first time a
node is visited. Retain all three original 64-bit fields (endpoint,
predicate, row count) and take exactly the original comparison and
branch. No page overread, no approximation, no caching of a final
WAL-adjusted estimate, and no changes to persisted bytes or query scope.
Only existing fixed-predicate multi-pattern disk joins use the cache.
All deeper binary search nodes use the original exact reader. Cache
entries cannot survive a join or cross a Graph owner. Measured
`sizeof(Graph::DegreeCache) = 3560` bytes, within the existing 4 KiB
static assertion and fixed join reserve; no new heap allocation or
increased workspace limit.

The native regression covers the independent eager/disk result bag,
many distinct endpoint degree keys, bounded upper-node reads,
a 64 KiB workspace, old pinned views, committed inserts/deletes and
checkpoint reopen. The managed CLI test additionally damages just the
root comparison record CRC of each posting direction in a fresh view
and requires refusal before any output. It then verifies intact results,
WAL and checkpoint. Recovery/test observation hooks count only actual
first checked upper-record loads and reuse, not bytes read from disk.
The fresh candidate build, full native engine test, focused managed degree
CLI test, all 71 public CLI command-surface tests and selected real source
HTTP concurrency, bound comparison and OPTIONAL tests all passed. The
entire HTTP/installed SDK suite was not run in this isolated candidate.

## Experiment

Exact source baseline `6fc74400575ddc5b7acb553a37eabf27d19cbbde` (the
previous restart-anchor seek optimization is present in both arms).
Baseline CLI SHA-256
`d963ead811e10ff7d790f4e311ad3a052b8054a6eb11c62b1ab80502535c7a15`,
candidate CLI `5b9f07e24af9e8ddcb2e0576c0e95793f374a2fe85f2faa50a38773fe7a39bf1`.
The existing baseline source objects were verified by re-linking its
exact CLI (byte-identical SHA above); candidate was freshly compiled
with the same GCC `-O2 -std=c++20` settings. Both native timing workers
use the same public Store API worker source and sorted core object link
order; the candidate-only diagnostic worker is separate.

- Baseline timing worker:
  `d3f915bb52875150587fa0275a6822d52eabb05179b12def974c2b6b8637470f`
- Candidate timing worker:
  `be59b060192244e2248924be649c113562e28576b30cb1d57f42563ad10975f1`
- Candidate diagnostic worker:
  `57ea55556f0987222827b0e3a55002654203995b25413d508c7f5508acc3baa3`

Same synthetic reference fixtures as earlier: 294,912 triples
(source SHA-256 `de416501ed92596efed2b2668d46e467bb377f447af0e189ad32a7710d2b33df`,
snapshot SHA-256 `3283c53f13032868c19caa87dbdec5ab85725f391ccd481f4d2719eae5d2da04`)
and 999,999 triples
(source SHA-256 `567656dd02ec2379b465b3595049e004a86e46269a9a06ae0031284d6641eef0`,
snapshot SHA-256 `1235e6ed15aca3a8ec6b2205e6226c826187ebda9820469f128995463b4a7084`).
Distinct native process workers on the same shared Linux x86-64 host
(AMD EPYC, CPU affinity 4), both keeping a pinned read-only Store with
64 MiB workspace, /tmp tmpfs. Requests strictly serial, alternating first
arm, then reversed startup and request order. No concurrent project
builds or tests during measurement. The host is not exclusive.
The native steady-clock interval includes query execution, actual disk
reads and result collection; it excludes query parsing, store opening,
process creation, pipe transfer, and result presentation. No HTTP,
physical-device, write, or concurrent-throughput latency claim.

The two numeric range anchors (42 and 996) have different result sizes,
the unfiltered category join checks a broader 2-pattern projection,
and a selective three-hop chain and single-point scan are controls.
An independent generator computes every exact expected result bag
from item IDs, category and numeric values. Every one of 2,000 measured
results, 200 warmups, and 50 diagnostic results matched those bags;
both snapshot hashes remained identical. Fifty timed observations per
shape, arm, and order: p95 is nearest rank, no p99 claim. Five repeats
per shape in the untimed, instrumented diagnostic.

## Native query p50 / p95 (milliseconds)

### 294,912 triples

| Shape | Rows | A/B baseline | A/B candidate | B/A baseline | B/A candidate | Five diagnostic reads / reuses |
|---|---:|---:|---:|---:|---:|---:|
|numeric_42|146|31.122/130.615|27.494/76.925|30.543/235.758|29.094/56.515|180 / 25,470|
|numeric_996|101|28.160/151.555|24.637/77.757|29.552/64.505|24.614/59.594|180 / 25,470|
|category_pair|1,024|34.231/143.704|24.278/57.272|32.262/85.629|29.624/104.403|180 / 25,445|
|three_hop|1|0.352/2.039|0.271/3.957|0.342/2.692|0.300/3.846|25 / 75|
|point_control|1|0.082/0.809|0.100/0.853|0.092/0.553|0.103/0.547|0 / 0|

### 999,999 triples

| Shape | Rows | A/B baseline | A/B candidate | B/A baseline | B/A candidate | Five diagnostic reads / reuses |
|---|---:|---:|---:|---:|---:|---:|
|numeric_42|494|66.585/96.495|63.463/110.503|76.083/118.167|64.886/97.876|180 / 86,670|
|numeric_996|345|67.251/131.855|61.464/100.786|70.821/98.673|66.780/115.311|180 / 86,670|
|category_pair|3,472|72.090/133.001|68.346/195.313|73.340/164.031|64.892/91.890|180 / 86,645|
|three_hop|1|0.239/1.006|0.263/1.304|0.268/1.380|0.257/1.211|25 / 75|
|point_control|1|0.080/0.468|0.072/0.290|0.079/0.323|0.080/0.235|0 / 0|

## Interpretation and acceptance

All twelve targeted numeric/category median comparisons improve
(4.7–29.1%). On 999,999 triples, numeric42 p50 changes
66.585→63.463 and 76.083→64.886 ms (-4.7%/-14.7%).
Its p95 changes 96.495→110.503 and 118.167→97.876 ms: mixed.
The broad category p50 changes 72.090→68.346 and 73.340→64.892 ms
(-5.2%/-11.5%), also mixed tails. Small numeric42 p95 improves in both
orders (130.615→76.925 and 235.758→56.515 ms), but shared-host tails are
noisy and not a uniform improvement. Selective three-hop results and
single-point control latencies vary; the point path reports zero cache
operations. This does not establish an improvement to general point
lookup or P95.

There are 180 actual checked upper records read over five million-triple
numeric diagnostic queries, and 86,670 reused: 36 actual checked
record loads and 17,334 reused per query. Because each reused upper
comparison uses the same record and branch the prior search would
have loaded, this avoids 99.8% of these upper-level record read calls,
**not 99.8% of all storage I/O or query time**. Lower search levels,
exact degree cache policy, block reads/validation and term reads remain
unchanged. Similar reductions are observed at the smaller scale.
The deterministic work reduction and repeated broad median improvements
justify retaining this narrow optimization despite mixed tails.
No general throughput, disk cache, operator, or competitor claim.

## Reproduction

Build exact baseline and candidate native sources with the same compiler
settings. Link the common timing worker to each core and link the separate
diagnostic worker to the candidate core. Example on Linux:

```sh
WORK=/tmp/tb-degree-prefix
mkdir -p "$WORK"
make -C "$BASE" BUILD="$WORK/base" "$WORK/base/triplebit"
make -C "$CAND" BUILD="$WORK/cand" "$WORK/cand/triplebit"
c++ -O2 -std=c++20 -I"$CAND/include" -c \
  "$CAND/tests/benchmark_restart_anchor_seek.cpp" -o "$WORK/worker.o"
for arm in base cand; do
  c++ -O2 -std=c++20 "$WORK/worker.o" \
    $(find "$WORK/$arm/src" -name '*.o' -not -path '*/cli/*' | sort) \
    -pthread -lcrypto -lpcre2-8 -o "$WORK/worker-$arm"
done
c++ -O2 -std=c++20 -I"$CAND/include" -I"$CAND/src" \
  "$CAND/tests/benchmark_degree_prefix_diagnostic.cpp" \
  $(find "$WORK/cand/src" -name '*.o' -not -path '*/cli/*' | sort) \
  -pthread -lcrypto -lpcre2-8 -o "$WORK/worker-diagnostic"
taskset -c 4 python3 "$CAND/tests/benchmark_degree_prefix_cache.py" \
  "$WORK/base/triplebit" "$WORK/worker-base" "$WORK/worker-cand" "$WORK/worker-diagnostic" \
  --items 65536 --items 222222 --samples 50 --warmup 5 --diagnostic-samples 5 \
  --output "$WORK/paired.jsonl"
```

Raw paired exact timing and diagnostic counters: [p2-degree-prefix-cache.jsonl.gz](p2-degree-prefix-cache.jsonl.gz).
